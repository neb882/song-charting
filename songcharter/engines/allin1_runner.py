"""The allin1 side of the sections engine (engines/sections.py): a script run by the Python that has allin1, never
imported by songcharter, so All-In-One's code and dependencies stay behind a process boundary.

    <allin1 python> -c <RUNNER_BOOT> allin1_runner.py probe <out.json>   # the package, its versions, CUDA, ...
    <allin1 python> -c <RUNNER_BOOT> allin1_runner.py run <job.json>     # segments of the stems on stdin

sections.RUNNER_BOOT runs this file as __main__ under that Python's own import rules (its user site and PYTHONPATH
count, as for a plain `python -c "import allin1_infer"`), with neither the current folder nor this file's folder on
sys.path. `-I` would drop the user site and PYTHONPATH too, and `-P` needs Python 3.11.

Either package that carries All-In-One's code works: all-in-one-infer (`allin1_infer`: pure-PyTorch neighbourhood
attention and madmom-infer, so nothing to compile; 3.1.0 imports torchaudio but declares it only in its `natten`
extra, so install torchaudio with it) first, then the original allin1 (`allin1` 1.x, which needs madmom and NATTEN
0.17.4 or older: 0.17.5 dropped the natten*d{qk,qkrpb,av} ops that allin1 1.1.0 imports, there is no 0.18 or
0.19, and 0.20 removed that API and CPU support). Both have the same pieces, and only these are used:

  * the spectrogram chain of its `spectrogram` module (frames of 2048 at 100 fps, STFT, 12 bands per octave from
    30 Hz to 17 kHz, log(1 + x)), run on the four stems it is sent;
  * `models.allinone.AllInOne` and `models.ensemble.Ensemble`, built from the checkpoint files the job names. The
    caller has checked them against their pinned SHA-256; they are pickles, and that check is what makes loading
    them safe;
  * `postprocessing`: allin1's own decoding of the network's output into segments, beats and downbeats (what its
    `helpers.run_inference` does after the forward pass). Its beat decoder is madmom's Viterbi over 11,157 and
    14,876 states a frame; madmom-infer 0.2.0's keeps two frames x states tables, 17 MiB a second of audio. With
    exactly that version `viterbi` below runs in its place: the same path and log probability from far less memory
    and time. Any other version, and the original allin1's madmom, keep their own. The probe and the result say
    which decoder it is (`decoder`: "songcharter", or the library's name and version).

The stems come on stdin, not as files: bass, drums, other and vocals, each the mono int16 array madmom reads from
a stem WAV that Demucs wrote for allin1 (the caller makes them), little-endian, one after the other. Nothing is
written but the result, which also reports the runner's own peak memory (`peak_rss_mb`). `analyze()` is not
used: it would separate the song again with its own Demucs and download unpinned weights. Only the standard
library, numpy, torch, omegaconf and the package are imported here, never songcharter.

A run uses the job's device only. CUDA running out of memory is not retried here on the CPU: the run ends with
torch's OutOfMemoryError (exit 1), and the caller runs the job again on the CPU in a fresh process, after
checking that the song fits this PC's memory there (sections.py, CUDA and Memory). A CPU run in this process
would be checked by nothing and would keep the CUDA run's host memory.
"""
from __future__ import annotations

import importlib
import importlib.metadata as md
import json
import os
import sys
import time
from pathlib import Path

PACKAGES = (("allin1_infer", "all-in-one-infer"), ("allin1", "allin1"))  # (module, distribution), in order
PARTS = ("spectrogram", "postprocessing", "models.allinone", "models.ensemble")
STEMS = ("bass", "drums", "other", "vocals")   # the order on stdin, and the order allin1 stacks them
DECODER, DECODER_FOR = "songcharter", "0.2.0"  # this file's viterbi, and the one madmom-infer it stands in for


def load_package() -> tuple[str, str]:
    """The first All-In-One package that imports with every part used here: (module, distribution)."""
    errors = []
    for module, dist in PACKAGES:
        try:
            for part in ("",) + PARTS:
                importlib.import_module(module + ("." + part if part else ""))
            return module, dist
        except Exception as e:  # noqa: BLE001 - any import failure means "try the next one"; the caller is told
            errors.append(f"{module}: {type(e).__name__}: {e}")
    raise ImportError("no All-In-One package imports here (" + "; ".join(errors) + ")")


def _version(dist: str) -> str | None:
    try:
        return md.version(dist)
    except md.PackageNotFoundError:
        return None


def attention(module: str) -> str:
    """The neighbourhood attention the model runs on: "torch" (all-in-one-infer's own), or NATTEN and its version
    (a shim reports itself in its version string)."""
    if module == "allin1_infer":
        backend = getattr(importlib.import_module("allin1_infer.models.dinat"), "NA_BACKEND", "torch")
        if backend == "torch":
            return "torch"
    natten = sys.modules.get("natten")
    return f"natten {getattr(natten, '__version__', '?')}"


def viterbi(hmm, observations):
    """madmom-infer 0.2.0's HiddenMarkovModel.viterbi, exactly: (path, log probability), and its two guards.

    Its tables of every state's density and back pointer at every frame are not kept. The densities are looked up a
    frame at a time, and a back pointer is kept only for the states with several predecessors (240 of 14,876: the
    first of each beat): for the others it is always the same state. The scores are the library's own sums in its
    order, so they are equal to the last bit; on a tie the first predecessor wins, as there.

    The guards: a score that comes out NaN counts as -inf at every frame, so a NaN never wins; and when no path is
    possible the path is empty, with a RuntimeWarning. What the back pointers of unreachable states say can differ
    from the library's, but no path that is returned goes through one: a path through an infinite score ends in one,
    and an infinite last score returns the empty path. (Not kept: a transition of probability 0 out of a
    state whose score is +inf. The DBN has no such transition, nor activations of infinity.)"""
    import warnings
    import numpy as np
    tm, om = hmm.transition_model, hmm.observation_model
    n, frames = tm.num_states, len(observations)
    states, pointers = np.asarray(tm.states, dtype=np.int64), np.asarray(tm.pointers, dtype=np.int64)
    logp = np.asarray(tm.log_probabilities, dtype=float)
    densities = np.asarray(om.log_densities(observations), dtype=float)   # frames x 3 columns, not x states
    column = np.asarray(om.pointers, dtype=np.int64)
    count = np.diff(pointers)
    # every state's first predecessor (none: -inf from state 0), and the states with several as rows of a rectangle,
    # padded with -inf after their last one
    some, many = np.flatnonzero(count), np.flatnonzero(count > 1)
    first, first_logp = np.zeros(n, np.int64), np.full(n, -np.inf)
    first[some], first_logp[some] = states[pointers[some]], logp[pointers[some]]
    width = int(count[many].max()) if many.size else 1
    preds, preds_logp = np.zeros((many.size, width), np.int64), np.full((many.size, width), -np.inf)
    for row, state in enumerate(many):
        a, b = pointers[state], pointers[state + 1]
        preds[row, :b - a], preds_logp[row, :b - a] = states[a:b], logp[a:b]
    rows = np.arange(many.size)
    back = np.zeros((frames, many.size), np.min_scalar_type(width - 1))   # which predecessor, by its place in the row

    score = np.log(hmm.initial_distribution).astype(float)
    new, density = np.empty(n), np.empty(n)
    for t in range(frames):
        np.take(score, first, out=new, mode="clip")   # "clip" only spares numpy a buffer: every index is valid
        new += first_logp
        candidates = score[preds]
        candidates += preds_logp
        best = candidates.argmax(axis=1)   # the first of equal ones
        back[t] = best
        new[many] = candidates[rows, best]
        np.take(densities[t], column, out=density, mode="clip")
        new += density
        new[np.isnan(new)] = -np.inf
        score, new = new, score

    state = int(np.argmax(score))
    log_probability = float(score[state])
    if np.isinf(log_probability):
        warnings.warn("-inf log probability during Viterbi decoding cannot find a valid path", RuntimeWarning)
        return np.empty(0, dtype=np.uint32), log_probability
    row_of = np.full(n, -1, np.int64)
    row_of[many] = rows
    path = np.empty(frames, dtype=np.uint32)
    for t in range(frames - 1, -1, -1):
        path[t] = state
        row = row_of[state]
        state = int(first[state] if row < 0 else preds[row, back[t, row]])
    return path, log_probability


def use_decoder(module: str) -> str:
    """Put `viterbi` in the place of the decoder it was written against, and say which decoder the package has now:
    DECODER, or its library's own by name and version."""
    if module != "allin1_infer":
        return f"madmom {_version('madmom') or '?'}"
    version = getattr(sys.modules.get("madmom_infer"), "__version__", None)
    if version != DECODER_FOR:
        return f"madmom-infer {version or '?'}"
    importlib.import_module("madmom_infer.ml.hmm").HiddenMarkovModel.viterbi = viterbi
    return DECODER


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def peak_rss_mb() -> float | None:
    """This process's own peak resident memory in MB: VmHWM on Linux, PeakWorkingSetSize on Windows, else None. Not
    ru_maxrss, which in a spawned process starts from its parent's peak at the time of the spawn."""
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/self/status", encoding="ascii", errors="replace") as f:
                for line in f:
                    if line.startswith("VmHWM:"):
                        return round(int(line.split()[1]) / 1024, 1)
        elif sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (name, ctypes.c_size_t) for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                        "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            c = Counters()
            c.cb = ctypes.sizeof(c)
            if kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb):
                return round(c.PeakWorkingSetSize / 2 ** 20, 1)
    except (OSError, ValueError, AttributeError):  # a peak is reported only; none is no error
        pass
    return None


def cuda_check() -> tuple[bool, str | None]:
    """Whether a CUDA kernel runs here, and the error when it does not. torch.cuda.is_available() alone is also true
    on a GPU this torch build has no kernels for ("no kernel image is available")."""
    import torch
    if not torch.cuda.is_available():
        return False, None
    try:
        x = torch.ones(8, device="cuda") @ torch.ones(8, 8, device="cuda")
        torch.cuda.synchronize()
        float(x.sum())
        return True, None
    except Exception as e:  # noqa: BLE001 - any failure means "not on this GPU"; the caller is told why
        return False, f"{type(e).__name__}: {(str(e).strip().splitlines() or [''])[0][:200]}"


def probe(out: Path) -> None:
    import torch
    module, dist = load_package()
    decoder = use_decoder(module)   # what a run will decode with: the caller's memory check depends on it
    cuda, cuda_error = cuda_check()
    _write(out, {"package": dist, "module": module, "version": _version(dist), "torch": torch.__version__,
                 "cuda": cuda, "cuda_error": cuda_error, "attention": attention(module), "decoder": decoder,
                 "python": sys.version.split()[0], "platform": sys.platform})


def _model(module: str, checkpoints: list[str], device: str):
    import torch
    from omegaconf import OmegaConf
    allinone = importlib.import_module(f"{module}.models.allinone")
    models = []
    for path in checkpoints:
        ckpt = torch.load(path, map_location=device, weights_only=False)  # hash-checked by the caller
        model = allinone.AllInOne(OmegaConf.create(ckpt["config"])).to(device)
        model.load_state_dict(ckpt["state_dict"])
        models.append(model.eval())
    if len(models) == 1:
        return models[0]
    return importlib.import_module(f"{module}.models.ensemble").Ensemble(models).to(device).eval()


def spectrogram(module: str, stems: dict) -> "np.ndarray":
    """allin1's input, (4, frames, bins) float32: its spectrogram chain on each mono int16 stem, as its
    `extract_spectrograms` runs it on stem WAVs (all-in-one-infer's `build_spec_processor`, or the same chain
    built from allin1's own imports)."""
    import numpy as np
    sp = importlib.import_module(f"{module}.spectrogram")
    if hasattr(sp, "build_spec_processor"):
        processor = sp.build_spec_processor()
    else:  # allin1 1.x builds it inside extract_spectrograms, from these names
        processor = sp.SequentialProcessor([
            sp.FramedSignalProcessor(frame_size=2048, fps=int(44100 / 441)), sp.ShortTimeFourierTransformProcessor(),
            sp.FilteredSpectrogramProcessor(num_bands=12, fmin=30, fmax=17000, norm_filters=True),
            sp.LogarithmicSpectrogramProcessor(mul=1, add=1)])
    return np.stack([processor(sp.Signal(stems[name], sample_rate=44100)) for name in STEMS])


def _infer(module: str, checkpoints: list[str], spec, device: str) -> tuple[dict, float, float]:
    import torch
    post = importlib.import_module(f"{module}.postprocessing")
    t0 = time.perf_counter()
    model = _model(module, checkpoints, device)
    t1 = time.perf_counter()
    with torch.no_grad():
        logits = model(torch.from_numpy(spec).unsqueeze(0).to(device))
        metrical = post.postprocess_metrical_structure(logits, model.cfg)
        segments = post.postprocess_functional_structure(logits, model.cfg)
    out = {"segments": [[float(s.start), float(s.end), str(s.label)] for s in segments],
           "bpm": post.estimate_tempo_from_beats(metrical["beats"]),
           "beats": [float(b) for b in metrical["beats"]], "downbeats": [float(b) for b in metrical["downbeats"]]}
    out["bpm"] = None if out["bpm"] is None else float(out["bpm"])
    return out, round(t1 - t0, 2), round(time.perf_counter() - t1, 2)


def read_stems(stream, samples: int) -> dict:
    """The four mono int16 stems from a binary stream."""
    import numpy as np
    data = stream.read()
    if len(data) != 2 * samples * len(STEMS):
        raise ValueError(f"expected {len(STEMS)} stems of {samples} int16 samples on stdin, got {len(data)} bytes")
    a = np.frombuffer(data, dtype="<i2").reshape(len(STEMS), samples).astype(np.int16)
    return dict(zip(STEMS, a))


def run(job_path: Path, stream=None) -> None:
    import torch
    job = json.loads(job_path.read_text(encoding="utf-8"))
    if job.get("stems", list(STEMS)) != list(STEMS):  # the caller's order on stdin must be this one
        raise ValueError(f"the job's stems come as {job['stems']}, but this runner reads {list(STEMS)}")
    module, dist = load_package()
    decoder = use_decoder(module)
    if job.get("threads"):
        torch.set_num_threads(int(job["threads"]))
    torch.manual_seed(int(job.get("seed", 0)))
    t0 = time.perf_counter()  # timings are reported only
    spec = spectrogram(module, read_stems(stream or sys.stdin.buffer, int(job["samples"])))
    t_spec = round(time.perf_counter() - t0, 2)
    device = job["device"]   # only this one: a CUDA out-of-memory ends the run (the module docstring)
    result, t_load, t_infer = _infer(module, job["checkpoints"], spec, device)
    _write(Path(job["out"]), {
        **result, "package": dist, "version": _version(dist), "torch": torch.__version__,
        "attention": attention(module), "decoder": decoder, "device": device, "threads": torch.get_num_threads(),
        "frames": int(spec.shape[1]), "peak_rss_mb": peak_rss_mb(),
        "seconds": {"spectrogram": t_spec, "load": t_load, "inference": t_infer,
                    "total": round(time.perf_counter() - t0, 2)}})


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("probe", "run"):
        print("usage: allin1_runner.py probe <out.json> | run <job.json>", file=sys.stderr)
        return 2
    (probe if argv[0] == "probe" else run)(Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
