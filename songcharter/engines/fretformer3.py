"""Guitar and bass (and drums, if they are chosen) from Fretformer 3, dvar0/autochart's newer engine, run as a separate
program (DESIGN.md 2.7, "The new engine"). What charts them when nobody chooses, since 0.6.0
(ui/remembered.FIRST_ENGINE; `songcharter chart --engine fretformer3`, pipeline.py).

One `generate` call makes one song's parts: Python writes the job the engine's own app would write, runs the engine's own
command (`node engine/bin/autochart-engine.cjs generate --job ...`) once a part, and keeps what came out. No AGPL code is
imported; the one line of JavaScript of ours that runs beside it sets the thread count (fretformer3_threads.cjs).

  * **Where it is.** Beside today's engine, in the same folder ($SONGCHARTER_AUTOCHART): the app's files in `src3/`, the
    models in `models3/`, and the one `node_modules` both use. `needed(parts)` is the one list of the files a run needs;
    `find_install` says which of them are missing, and `ready` also asks the install, as names alone do not show an old
    program that an update left. An empty file, or a list (.json) that does not read, counts as missing: a power cut or a
    full disk leaves one, and pasting the install line again checks and replaces it. autochart.py, its driver and its
    folders are not touched: their hashes key the takes people have.
  * **Input.** The gapless decode, work/decode.wav, which today's engine reads too, so times are seconds of our decode.
  * **Settings.** fretformer3_settings.json: the values the engine's app builds at its defaults, as the fair test of
    2026-12-24 ran them; only the seed changes. The engine's answer must name the same ones, or the run is refused: the
    engine puts its own default in for a value it does not like, and another beat finder when one is not there. The
    app's seed 0 is the engine's seed 1, the test's (`engine_seed`).
  * **Device and threads.** The processor only (`DEVICES`), 3 threads a model, as in the test. Pinned, whatever the
    environment says ($AUTOCHART_ONNX_TRANSCRIBER_DEVICE).
  * **One separation and one beat run a song.** The parts run one after another against one engine cache, so the second
    part and another seed read the first one's stem tables and beats. The engine's own key for them has the audio and the
    settings, but no engine, model or device: so the cache's path carries ours (`install_key`, device, threads).
  * **What is kept.** In `out`, a folder a part and seed: notes.chart and timing.json as the engine wrote them, and
    take.json, written last, with the key they were made for and their hashes. The same call later is answered from
    them. They are the song's only copy: a fresh run gives the same bytes on one machine until it restarts, and after a
    restart some beats can move by a frame or two.
  * **The beats.** `beats.json` in `out` ({"beats", "downbeats", "source"}, seconds of the input), for assemble's grid.
    The beats are read off the tempo map of the engine's chart, one every Resolution ticks from tick 0, the clock its
    notes are written on; timing.json's own times differ from it by up to 5 ms. The downbeats are timing.json's: the
    chart has none. The list ends where the engine's does, up to 14 s before the song's end [measured, 24 songs].
    Parts of one song must have the same tempo map, line for line. Where a kept part's differs from one just made (the
    engine's cache was deleted between them), the kept ones are made again on the new beats; parts that still differ
    are refused.
  * **What can go wrong** ends as an error with one thing to do: `NoBeatFound` (an InputError), or `EngineError` (a
    ToolError) with its `reason`: "missing" (files of the engine), "stopped" (from outside, most likely for memory),
    "timeout", "disk" (full, for the engine's files or for ours), "beats" (parts with different ones) and
    "failed". Nothing falls back to another engine by itself.
    A part without notes (a song with no bass) is no error: it is in `Song.empty`, with a warning. `NoNotesFound` is for
    the caller that is left with no part at all. The words name the other engine as the page does; `for_terminal` says
    them for the command line.
"""
from __future__ import annotations

import contextlib
import copy
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Mapping, Sequence

from .. import audio as A
from ..errors import InputError, ToolError
from ..importers import _chart_sections, _Clock, _decode, _parse_chart, read_song
from ..launch import finished, load_runtime
from .autochart import REPO_INSTALL, sha256

SOURCE = "fretformer3"           # what beats.json and the record call this engine
LABEL = "Fretformer 3"
APP, MODELS = "src3", "models3"  # in the engine folder, beside today's src/ and models/
ENTRY = "engine/bin/autochart-engine.cjs"
SETTINGS = Path(__file__).with_name("fretformer3_settings.json")
PRELOAD = Path(__file__).with_name("fretformer3_threads.cjs")
PARTS = ("guitar", "bass", "drums")
DEVICES = ("cpu",)               # it has never been run on a graphics card
THREADS = 3                      # a model's, as in the fair test
TIMEOUT_S = 3600.0               # a part's: the longest measured took 8 minutes
FIRST_SEED = 1                   # the engine's seed for the app's seed 0
BEAT_DETECTOR = "md_beat_this_v1_onnx"   # timing.json's name for the beat finder the settings ask for
TAKE = "take.json"
OLD_ENGINE = '"The one from 0.5"'        # the page's name for today's engine
OLD_OPTION = "--engine fretformer2"      # and the command line's (for_terminal)

# The files a run on the processor needs, in the engine folder. The installer's list is checked against `needed`.
# (The beat finder loads its two _cpu files on the processor, but does not start without the other two beside them.
# The licence files are the installer's.)
# Of the program: what `generate` loads, from the entry on through every import, and the two lists it reads. The two
# package.json say how .js files are read and which file a folder stands for. tests/test_fretformer3.py follows the
# imports where the real program is there.
PROGRAM = {
    "config": "supported-targets.cjs supported-targets.json",
    "electron": "demucsWorkspace.cjs ffmpegPath.cjs fileSafety.cjs pathSafety.cjs runtimeDiagnostics.cjs",
    "engine/bin": "autochart-engine.cjs",
    "engine": "catalog.json manifest.json",
    "engine/lib": "chartTiming.mjs finishProcess.cjs generationStages.cjs transcriberSettings.mjs",
    "engine/lib/onnx":
        "audioDecode.cjs beatDetect.mjs beatDiffusion.mjs beatLanes.mjs buildBeatMel.mjs chartEventStream.mjs "
        "chartTokens.mjs decoderInPlace.mjs decoderLayerKv.mjs demucsSeparate.mjs drumTokens.mjs forceSolo.mjs "
        "fusedAttention.mjs index.cjs inpaint.mjs kvCacheGatherGraph.mjs kvCacheSliceGraph.mjs lyricsAlign.mjs "
        "manifest.mjs mdBeat.mjs melStems.mjs melTables.mjs modelsManifest.cjs onnxProto.mjs package.json pipeline.mjs "
        "prefixTables.mjs qwenTokenizer.mjs resample.mjs runtime.mjs sectionModel.mjs sessionLoader.cjs "
        "slidingWindow.mjs songMap.mjs stemRender.mjs stft.mjs stftTasks.mjs stftWorker.cjs transcribe.mjs "
        "vocalAlign.mjs vocalLm.mjs vocalLmAudio.mjs vocalTokens.mjs wavWrite.cjs workerPool.mjs",
    "": "package.json",
    "shared": "chartWriter.js starPowerRules.js",
}
APP_FILES = tuple("/".join(filter(None, (APP, folder, name))) for folder, names in PROGRAM.items() for name in names.split())
NATIVE = "node_modules/onnxruntime-node/package.json"
SHARED_MODELS = {
    "melsplit-1": ("manifest.json", "melsplit.onnx"),
    "mel-80-1": ("manifest.json", "transcriber_mel_fp32.onnx"),
    "md-beat-1": ("manifest.json", "md_beat_core.onnx", "md_beat_core_cpu.onnx", "md_beat_frontend.onnx",
                  "md_beat_frontend_cpu.onnx", "md_beat_mel.onnx"),
}
_NOTES = ("manifest.json", "beat_diffusion_audio_encoder.onnx", "beat_diffusion_beat_transformer.onnx",
          "beat_diffusion_content_encoder.onnx", "beat_diffusion_head_step.onnx", "beat_diffusion_tables.npz")
_WRITER = ("beat_diffusion_writer_memory.onnx", "beat_diffusion_writer_step.onnx")
PART_MODELS = {
    "guitar": ("f3-guitar-1", _NOTES + _WRITER + ("section_encoder.onnx", "section_pointer.onnx", "section_step.onnx")),
    "bass": ("f3-bass-1", _NOTES),
    "drums": ("f3-drums-1", _NOTES + _WRITER),
}
# the engine's stages (engine/lib/generationStages.cjs), as a person reads them
STAGES = {"audio": "reading the song", "demucs": "separating the instruments", "timing": "finding the beat",
          "smoothing": "finding the beat", "transcription": "writing the notes", "chart": "saving the notes",
          "finalization": "saving the notes"}


class EngineError(ToolError):
    """The new engine gave no chart. `reason`: the module docstring's; `part`: the one it was making, or None; `detail`:
    the engine's own words, without folders, or None."""

    def __init__(self, reason: str, message: str, part: str | None = None, detail: str | None = None):
        super().__init__(message + (f"\nThe engine's own words: {detail}" if detail else ""))
        self.reason, self.part, self.detail = reason, part, detail


class NoBeatFound(InputError):
    """A song the engine finds no beat in: silence, or a second of sound. The song's own fault, as an audio.SongError
    is (`kind`, cli._error_kind): the page's list goes on past it."""
    kind = "song"

    def __init__(self) -> None:
        super().__init__(f"The new engine found no beat in this song, so it cannot chart it. Choose {OLD_ENGINE} and "
                         "chart it again.")


class NoNotesFound(InputError):
    """A song in which the engine hears beats and writes no note for any part asked for, such as one long tone.
    The song's own fault too (`kind`)."""
    kind = "song"

    def __init__(self, parts: Sequence[str]) -> None:
        super().__init__(f"The new engine found no {' and no '.join(parts)} notes in this song, so there is nothing to "
                         f"chart. Choose {OLD_ENGINE} and chart it again.")


def for_terminal(text: str) -> str:
    """An error's words for somebody who typed the command: the page's choice by the option that makes it."""
    return text.replace(f"Choose {OLD_ENGINE}", f"Add {OLD_OPTION}").replace(f"choose {OLD_ENGINE}", f"add {OLD_OPTION}")


@dataclass(frozen=True)
class Install:
    node: str        # the node executable
    root: Path       # the engine folder

    @property
    def app(self) -> Path:
        return self.root / APP

    @property
    def models(self) -> Path:
        return self.root / MODELS


@dataclass(frozen=True)
class Part:
    part: str
    chart: Path                  # notes.chart as the engine wrote it: one Expert track
    timing: Path                 # the engine's timing.json
    onsets: int                  # note onsets in it
    cached: bool                 # answered from the kept files
    seconds: float               # wall time of the run (0 when cached)
    devices: dict                # each engine stage's device; None for one its cache answered
    cached_stages: list          # the engine's stages its own cache answered ("demucs", "timing")
    warnings: list[str]          # in plain words


@dataclass(frozen=True)
class Song:
    parts: dict[str, Part]       # the parts that have notes
    empty: list[str]             # the parts the engine found no notes for
    beats: Path                  # beats.json (the module docstring)
    beats_sha256: str
    seed: int                    # the app's; the engine's is `engine_seed` of it
    device: str
    threads: int
    versions: dict               # app_commit (the settings'), engineVersion and install (`install_key`)
    remade: list[str] = field(default_factory=list)   # kept parts made again, as their beats were not the new ones
    warnings: list[str] = field(default_factory=list)

    def record(self) -> dict:
        """What report.json keeps of it: no path."""
        return {"engine": LABEL, **self.versions, "seed": self.seed, "engine_seed": engine_seed(self.seed),
                "device": self.device, "threads": self.threads, "beats_sha256": self.beats_sha256,
                "parts": {k: {"onsets": p.onsets, "cached": p.cached, "devices": p.devices,
                              "cached_stages": p.cached_stages} for k, p in self.parts.items()},
                "empty": list(self.empty), "remade": list(self.remade)}


def engine_seed(seed: int) -> int:
    """The engine's seed for the app's `seed` (0 and up)."""
    return FIRST_SEED + seed


def settings() -> dict:
    return json.loads(SETTINGS.read_text(encoding="utf-8"))


def needed(parts: Sequence[str] = ("guitar", "bass")) -> tuple[str, ...]:
    """The files a run of `parts` needs, relative to the engine folder: the one list."""
    folders = [*SHARED_MODELS.items(), *(PART_MODELS[p] for p in PARTS if p in parts)]
    return (*APP_FILES, NATIVE, *(f"{MODELS}/{folder}/{name}" for folder, names in folders for name in names))


def _whole(path: Path) -> bool:
    """Whether the file is there and not cut short, as far as a quick look shows: not empty, and a list that reads. (The
    install checks every file's SHA-256; a gigabyte of them is too much before each chart.)"""
    try:
        if path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        return path.is_file() and path.stat().st_size > 0
    except (OSError, ValueError):
        return False


def _missing(root: Path, parts: Sequence[str]) -> list[str]:
    return [name for name in needed(parts) if not _whole(root / name)]


def _incomplete(missing: Sequence[str], part: str | None = None) -> EngineError:
    n = len(missing)
    error = EngineError("missing", f"The new engine is not complete on this computer: {n or 'some'} of its files "
                                   f"{'is' if n == 1 else 'are'} missing or damaged. Close songcharter and paste the "
                                   "install line again, which downloads them. To chart a song now, choose "
                                   f"{OLD_ENGINE}.", part)
    error.missing = list(missing)
    return error


def _disk_full(part: str, detail: str | None = None) -> EngineError:
    return EngineError("disk", f"The disk is full, so the new engine could not finish the {part}. Free some space and "
                               "chart the song again.", part, detail)


@contextlib.contextmanager
def _disk(part: str) -> Iterator[None]:
    """Our own files of `part` (its job, its log, what is kept) go onto the disk that the engine's go onto: when it is
    full, the same words."""
    try:
        yield
    except OSError as e:
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            raise _disk_full(part) from e
        raise


def find_install(root: Path | str | None = None, node: str | None = None,
                 parts: Sequence[str] = ("guitar", "bass")) -> Install:
    """The engine in `root` (default $SONGCHARTER_AUTOCHART, else eval/tools/autochart) with node ($SONGCHARTER_NODE,
    else PATH). An EngineError "missing" (its `missing` lists the files, "node" for a node that is not
    there) when `parts` cannot be made with it."""
    root = Path(root or os.environ.get("SONGCHARTER_AUTOCHART") or REPO_INSTALL)
    node = node or os.environ.get("SONGCHARTER_NODE") or shutil.which("node")
    missing = ([] if node and shutil.which(node) else ["node"]) + _missing(root, parts)
    if missing:
        raise _incomplete(missing)
    return Install(node, root.resolve())


def ready(parts: Sequence[str] = ("guitar", "bass")) -> Install:
    """`find_install`, and what the install says of itself: runtime.json's `engine3` ("ready"), when the engine folder is
    that install's ($SONGCHARTER_HOME, which the launcher sets). After an update whose last step gave way the files can
    all be there by name with the old program among them; the same goes for a runtime.json that another version wrote (an
    update that was stopped). Not from an install, or a folder of the person's own: the names decide."""
    home = os.environ.get("SONGCHARTER_HOME")
    runtime = load_runtime(Path(home)) if home else None
    root = Path(os.environ.get("SONGCHARTER_AUTOCHART") or REPO_INSTALL)
    if isinstance(runtime, dict) and runtime.get("autochart") and Path(runtime["autochart"]).resolve() == root.resolve():
        state = runtime.get("engine3")
        if isinstance(state, dict) and not state.get("ready"):
            raise _incomplete(list(state.get("missing") or []))
        if not finished(runtime):
            raise _incomplete([])
    return find_install(root, parts=parts)


def _text_sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def install_key(install: Install) -> dict:
    """What every part depends on in the install: engineVersion (a name that may stay the same across commits) and a
    SHA-256 over the program's code and lists as they are on disk (the catalog pins every model file's SHA-256), the
    shared models' manifests, onnxruntime-node's package.json, our settings and our preload. The code itself, not the
    commit our settings name: an update may bring the new settings and leave the old program. A missing file counts as
    absent."""
    tops = {folder.split("/")[0] for folder in PROGRAM} - {""}
    code = {p.relative_to(install.root).as_posix() for top in tops for p in (install.app / top).rglob("*")
            if p.suffix in (".cjs", ".mjs", ".js", ".json") and p.is_file()}   # in the list or not
    files = [*sorted(code.union(APP_FILES)), NATIVE, *(f"{MODELS}/{folder}/manifest.json" for folder in SHARED_MODELS)]
    h = hashlib.sha256()
    for name, path in [*((n, install.root / n) for n in files), ("threads", PRELOAD)]:
        h.update(f"{name}:{sha256(path) if path.is_file() else None}\n".encode())
    ours = settings()
    h.update(_text_sha({k: ours[k] for k in ("job", "parts")}).encode())
    try:
        version = json.loads((install.app / "engine" / "manifest.json").read_text(encoding="utf-8")).get("engineVersion")
    except (OSError, ValueError, AttributeError):
        version = None
    return {"engineVersion": version, "install": h.hexdigest()}


def part_key(input_sha: str, part: str, seed: int, device: str, threads: int, install: Install, installed: dict) -> dict:
    """What one part's kept files were made with (take.json): the input, the part, the engine's seed, the device, the
    threads, the install and the part's own model."""
    manifest = install.models / PART_MODELS[part][0] / "manifest.json"
    return {"inputSha256": input_sha, "part": part, "seed": engine_seed(seed), "device": device, "threads": threads,
            **installed, "model": sha256(manifest) if manifest.is_file() else None}


def cache_folder(scratch: Path, installed: dict, device: str, threads: int) -> Path:
    """The engine's own cache (stem tables and beats) under `scratch`: another install, device or thread count has one
    of its own (the module docstring). Short names: the files below it are as deep as Windows allows (cache.DEEPEST)."""
    return scratch / "f3" / f"{installed['install'][:8]}-{device}{threads}"


def job(install: Install, audio: Path, input_sha: str, part: str, seed: int, output: Path, cache: Path,
        device: str = "cpu", title: str | None = None, artist: str | None = None) -> dict:
    """The job file for one part: what the engine's app writes, with the settings file's values and `seed` (the app's)
    in both places the engine reads one from."""
    ours = settings()
    asked = copy.deepcopy(ours["parts"][part])
    generation = asked["generation"]
    generation["controls"]["seed"] = generation["resolved"]["seed"] = engine_seed(seed)
    manifest = _read_json(install.app / "engine" / "manifest.json")
    entry = next((g for g in manifest.get("generators") or [] if g.get("id") == asked["generatorId"]), None)
    if entry is None:
        raise EngineError("failed", f"The new engine on this computer has no model for the {part}. Close songcharter and "
                                    "paste the install line again.", part)
    features = cache / "features"
    return {**ours["job"], "jobId": f"{part}-seed{engine_seed(seed)}", "generatorId": entry["id"],
            "generatorLabel": entry.get("label"), "generator": entry, "engineVersion": manifest.get("engineVersion"),
            "audioPath": str(audio), "audioSha256": input_sha, "originalAudioSha256": input_sha,
            "outputDir": str(output), "cacheDir": str(cache), "title": title or "",
            "metadata": {"title": title or "", "artist": artist or ""}, "generation": generation,
            "hardwareMode": device, "demucsDevice": device, "timingDevice": device, "transcriberDevice": device,
            "demucsWorkspace": str(features / "fretformer_demucs_v1" / input_sha / "demucs_default"),
            "timingWorkspace": str(features / "fretformer_timing_v1" / input_sha),
            "engine": {"platform": "linux", "runtime": None, "modelsFolder": str(install.models),
                       "modelRoots": [str(install.models)]}}


def _environment(device: str, threads: int, ffmpeg: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    return {**env, "AUTOCHART_FFMPEG_PATH": ffmpeg, "AUTOCHART_ONNX_TRANSCRIBER_DEVICE": device,
            "SONGCHARTER_ENGINE_THREADS": str(threads)}


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _write_json(path: Path, value) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    os.replace(part, path)


def _plain(text: str, limit: int = 300) -> str:
    """An engine's message on one line, without folders (they name the person's home) and not too long. A folder's name
    may have spaces and an apostrophe in it, so of two paths with only words between them the first goes too."""
    line = re.sub(r"(?<![\w.])/(?:(?:[^/:'\"]|(?<=\w)'(?=\w))+/)*", "", " ".join(str(text).split()))
    return line if len(line) <= limit else line[:limit - 3] + "..."


def _run(install: Install, folder: Path, spec: dict, env: Mapping[str, str], timeout_s: float,
         heard: Callable[[dict], None], popen=subprocess.Popen) -> tuple[int, bool]:
    """The engine on the job `spec`, its files in `folder`: the exit code, and whether it was stopped for the time.
    `heard` gets each event as it comes. The engine stays in this process's group, so what stops songcharter stops it;
    whatever ends this function early (a Ctrl+C) stops it too."""
    (folder / "job.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    late = threading.Event()
    with open(folder / "stderr.log", "wb") as err, open(folder / "events.log", "wb") as log:
        try:
            process = popen([install.node, "--require", str(PRELOAD), str(install.app / ENTRY), "generate", "--job",
                             str(folder / "job.json")], cwd=str(install.app / "engine"), env=dict(env),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err)
        except (FileNotFoundError, PermissionError) as e:
            raise _incomplete(["node"]) from e

        def expire() -> None:
            late.set()
            process.kill()

        timer = threading.Timer(timeout_s, expire)
        timer.daemon = True
        timer.start()
        try:
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    log.write(line)
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("type") in ("stage", "log", "error", "runtime_fallback"):   # the rest is the live score
                    log.write(line)
                heard(event)
            code = process.wait()
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
    return code, late.is_set() and code != 0


def _failure(install: Install, part: str, folder: Path, code: int, late: bool, timeout_s: float,
             beats: int | None, told: str) -> Exception:
    """The error for a run that gave no chart (the module docstring's reasons). `told`: its last error event, which is
    all it says of a failure before the song's own stages."""
    result = _read_json(folder / "output" / "result.json")
    said = str(result.get("error") or told)
    if late:
        return EngineError("timeout", f"The new engine did not finish the {part} in {round(timeout_s / 60)} minutes, so "
                                      "it was stopped. Close other programs and chart the song again.", part)
    missing = _missing(install.root, (part,))
    if missing:
        return _incomplete(missing, part)
    if (beats is not None and beats < 2) or "No beat was found" in said:
        return NoBeatFound()
    if not said:   # it ended before it could say why
        try:
            lines = (folder / "stderr.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
        except OSError:
            lines = []
        said = next((x for x in lines if "Error" in x), lines[-1] if lines else "")
    if "ENOSPC" in said or "no space left" in said.lower():
        return _disk_full(part, _plain(said))
    if not result and (code < 0 or code in (134, 137)):   # a signal; 134: node's own abort when it has no memory
        return EngineError("stopped", f"The new engine was stopped while it made the {part}, most likely because the "
                                      "computer ran out of memory. Close other programs (a game, a browser) and chart "
                                      "the song again.", part, _plain(said) or None)
    stage = STAGES.get(result.get("failedStage"))
    return EngineError("failed", f"The new engine failed while it made the {part}{f' ({stage})' if stage else ''}, so "
                                 f"there is no chart. Choose {OLD_ENGINE} and chart the song again.", part,
                       _plain(said) or f"none (it ended with code {code})")


def _other_settings(asked: dict, result: dict, timing: dict, device: str) -> str | None:
    """What the engine did otherwise than asked, in words, or None. It replaces a value it does not take by its own
    default, and a beat finder that is not there by another, and only its log says so."""
    used = (result.get("generation") or {}).get("resolved") or {}
    for name in ("seed", "difficulty", "temperature", "topP", "timingDetector", "timingSmoothing", "guidanceScale", "solos"):
        want = asked["resolved"].get(name)
        if want is not None and used.get(name) != want:
            return f"{name} was {used.get(name)!r}, not {want!r}"
    if timing.get("detector") != BEAT_DETECTOR:
        return f"the beat finder was {timing.get('detector')!r}, not {BEAT_DETECTOR!r}"
    devices = ((result.get("provenance") or {}).get("runtime") or {}).get("devices") or {}
    moved = {k: v for k, v in devices.items() if v not in (None, device)}
    return f"it ran on {moved}, not on {device}" if moved else None


def _onsets(chart: Path, part: str) -> int:
    found = read_song(chart).parts.get((part, "expert"))
    return len({n.time for n in found.notes}) if found else 0


def _clock_text(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def _kept(folder: Path, key: dict) -> Part | None:
    """The part kept in `folder`, made with `key` and still the bytes the engine wrote, or None."""
    take = _read_json(folder / TAKE)
    chart, timing = folder / "notes.chart", folder / "timing.json"
    if take.get("key") != key or not (chart.is_file() and timing.is_file()):
        return None
    if take.get("chart_sha256") != sha256(chart) or take.get("timing_sha256") != sha256(timing):
        return None
    return Part(key["part"], chart, timing, take["onsets"], True, 0.0, take["devices"], take["cached_stages"],
                take["warnings"])


def _keep(folder: Path, key: dict, output: Path, part: str, seconds: float, result: dict) -> Part:
    """The engine's files moved from `output` to `folder`, take.json last: a run cut off here leaves no hit."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / TAKE).unlink(missing_ok=True)
    chart, timing = folder / "notes.chart", folder / "timing.json"
    shutil.copyfile(output / "chart" / "notes.chart", chart)
    shutil.copyfile(output / "timing.json", timing)
    runtime = (result.get("provenance") or {}).get("runtime") or {}
    validation = (result.get("metrics") or {}).get("chartValidation") or {}
    warnings = []
    if validation.get("warnings"):
        until = validation.get("charted_until_seconds")
        where = f"after {_clock_text(until)}" if isinstance(until, (int, float)) else "before the end of the song"
        warnings.append(f"The new engine stopped writing the {part} {where}: the rest of the song has no {part} notes.")
    made = Part(part, chart, timing, _onsets(chart, part), False, seconds, dict(runtime.get("devices") or {}),
                list(runtime.get("cachedStages") or []), warnings)
    _write_json(folder / TAKE, {"key": key, "chart_sha256": sha256(chart), "timing_sha256": sha256(timing),
                                "onsets": made.onsets, "devices": made.devices, "cached_stages": made.cached_stages,
                                "warnings": warnings, "seconds": seconds})
    return made


def tempo_lines(chart: Path) -> list[str]:
    """The [SyncTrack] of an engine's chart, line by line: two parts are on one tempo map when theirs are equal."""
    return _chart_sections(_decode(chart.read_bytes())).get("SyncTrack", [])


def chart_beats(chart: Path, count: int) -> list[float]:
    """`count` beats of the chart's own tempo map in seconds, one every Resolution ticks from tick 0: the clock
    importers.read_song gives its notes on."""
    raw = _parse_chart(_decode(chart.read_bytes()))
    clock = _Clock(raw.resolution, raw.tempos)
    return [clock.ms(k * raw.resolution) / 1000 + raw.offset for k in range(count)]


def _write_beats(path: Path, part: Part) -> None:
    timing = _read_json(part.timing)
    _write_json(path, {"source": SOURCE, "beats": chart_beats(part.chart, len(timing["beatTimes"])),
                       "downbeats": [float(t) for t in timing.get("downbeatTimes") or []]})


def generate(install: Install, audio: Path | str, out: Path | str, parts: Sequence[str] = ("guitar", "bass"), *,
             scratch: Path | str, seed: int = 0, device: str = "cpu", threads: int = THREADS,
             timeout_s: float = TIMEOUT_S, ffmpeg: str | None = None, title: str | None = None,
             artist: str | None = None, on_part: Callable[[int, int, str], None] | None = None,
             on_stage: Callable[[str, str, float | None], None] | None = None, popen=subprocess.Popen) -> Song:
    """The Expert charts of `parts` for `audio` (work/decode.wav), kept in `out`, and their one beat list. `scratch` is
    the engine's scratch folder for this song. `seed` is the app's. `on_part(index, count, part)` is called before each
    part that runs, not for one answered from the kept files; `on_stage(part, stage, share)` as the engine works, with a
    key of STAGES and the share of that stage done (None: not known). The module docstring says how it fails."""
    audio, out, scratch = Path(audio).resolve(), Path(out).resolve(), Path(scratch).resolve()
    if not audio.is_file():
        raise FileNotFoundError(f"the new engine's input {audio} does not exist")
    if not parts or len(set(parts)) != len(parts) or set(parts) - set(PARTS):
        raise ValueError(f"parts are distinct ones of {', '.join(PARTS)}, not {list(parts)}")
    if device not in DEVICES:
        raise ValueError(f"the new engine runs on {' or '.join(DEVICES)}, not {device!r}")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2 ** 31 - 2 - FIRST_SEED:
        raise ValueError(f"seed is a whole number from 0, not {seed!r}")
    if threads < 1:
        raise ValueError(f"threads is at least 1, not {threads}")
    parts = [p for p in PARTS if p in parts]
    missing = _missing(install.root, parts)
    if missing:
        raise _incomplete(missing)
    input_sha, installed = sha256(audio), install_key(install)
    cache = cache_folder(scratch, installed, device, threads)
    out.mkdir(parents=True, exist_ok=True)

    def place(part: str) -> Path:
        return out / f"{part}_seed{engine_seed(seed)}"

    def make(index: int, part: str) -> Part:
        if on_part is not None:
            on_part(index, len(parts), part)
        folder = cache / "jobs" / f"{part}_seed{engine_seed(seed)}"
        shutil.rmtree(folder, ignore_errors=True)
        output = folder / "output"
        spec = job(install, audio, input_sha, part, seed, output, cache, device, title, artist)
        for d in (output, Path(spec["demucsWorkspace"]), Path(spec["timingWorkspace"])):
            d.mkdir(parents=True, exist_ok=True)
        beats: list[int] = []
        told: list[str] = []

        def heard(event: dict) -> None:
            if event.get("type") == "error":
                told.append(str(event.get("message") or "").split("\n")[0])
            if event.get("type") != "stage" or event.get("stage") not in STAGES:
                return
            if event["stage"] == "timing" and event.get("status") == "completed" and isinstance(event.get("beats"), int):
                beats.append(event["beats"])
            if on_stage is not None and event.get("status") in ("running", "completed"):
                on_stage(part, event["stage"], 1.0 if event["status"] == "completed" else event.get("progress"))

        started = time.perf_counter()   # reported only
        code, late = _run(install, folder, spec, _environment(device, threads, ffmpeg or A.ffmpeg_exe()), timeout_s,
                          heard, popen)
        seconds = round(time.perf_counter() - started, 1)
        result, timing = _read_json(output / "result.json"), _read_json(output / "timing.json")
        done = code == 0 and result.get("status") == "completed" and (output / "chart" / "notes.chart").is_file()
        if not done:
            raise _failure(install, part, folder, code, late, timeout_s, beats[-1] if beats else None,
                           told[-1] if told else "")
        if len(timing.get("beatTimes") or []) < 2:
            raise NoBeatFound()
        other = _other_settings(spec["generation"], result, timing, device)
        if other:
            raise EngineError("failed", f"The new engine did not run as it should while it made the {part}, so its chart "
                                        "is not used. Close songcharter and paste the install line again.", part, other)
        made = _keep(place(part), part_key(input_sha, part, seed, device, threads, install, installed), output, part,
                     seconds, result)
        shutil.rmtree(folder, ignore_errors=True)
        return made

    made: dict[str, Part] = {}
    for index, part in enumerate(parts, 1):
        kept = _kept(place(part), part_key(input_sha, part, seed, device, threads, install, installed))
        with _disk(part):
            made[part] = kept or make(index, part)

    def differ() -> bool:
        maps = [tempo_lines(p.chart) for p in made.values()]
        return any(m != maps[0] for m in maps)

    remade = []
    if differ():   # kept from before the engine's cache was lost: again, on the beats it has now
        for index, part in enumerate(parts, 1):
            if made[part].cached:
                with _disk(part):
                    made[part] = make(index, part)
                remade.append(part)
    if differ():
        for part in parts:   # nothing of it is kept, so charting again starts from nothing
            (place(part) / TAKE).unlink(missing_ok=True)
        shutil.rmtree(cache / "features" / "fretformer_timing_v1" / input_sha, ignore_errors=True)
        raise EngineError("beats", f"The new engine heard different beats for the {' and the '.join(parts)}, so they "
                                   "cannot go into one chart. Chart the song again.")
    path = out / "beats.json"
    with _disk(parts[0]):
        _write_beats(path, made[parts[0]])
    empty = [p for p in parts if not made[p].onsets]
    return Song({p: made[p] for p in parts if p not in empty}, empty, path, sha256(path), seed, device, threads,
                {"app_commit": settings()["appCommit"], **installed}, remade,
                [w for p in parts for w in made[p].warnings]
                + [f"{p}: the engine found no notes (is the {p} silent?): the part is left out" for p in empty])
