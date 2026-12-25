"""The pipeline (songcharter.pipeline) and `songcharter chart`, with stand-ins for the heavy stages: a synthetic
song (click drums, a bass line, a guitar line, a sung part) in a tagged FLAC, a separation that returns the stems it
was mixed from (cached by a hash of the mix), and engines that write what each engine writes (a chart on a constant
120 BPM map, a song.ini for drums, segments.json) at the song's own note times and record the arrays they get. The
decode, the tags, the work folder, the assemble config, assemble and the gate run for real. No model runs here, and
none is downloaded.

Nearly every test charts the same 64-s song, whose sections and solos need the length, and most of the time went into
encoding the same stems and decoding the same files again. So the codec's results are kept (`kept_codec`): the same
samples give the same .ogg (BITEXACT), and the same file the same samples. The end-to-end chart (`charted`, which the
gate's and the split audio's tests read) and the second song's test (`real_codec`) run the codec for real."""
import errno
import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import weakref
from collections import OrderedDict
from pathlib import Path

import numpy as np
import pytest

import songcharter.assemble as assemble_module
from songcharter import audio as A
from songcharter import device as D
from songcharter import pipeline as P
from songcharter.assemble import find_scan_chart
from songcharter.chart import Chart, DrumHit, FretNote, SongInfo, Track, write_chart
from songcharter.cli import main as cli
from songcharter.engines import autochart as AC
from songcharter.engines.autochart import DEFAULT_SEED
from songcharter.errors import InputError, ToolError
from songcharter.importers import read_song
from songcharter.pipeline import Engines, Options, Run, chart, parse_ffmetadata, read_tags, song_metadata
from songcharter.tempo import Tempo, TempoMap

SR = A.SAMPLE_RATE
FIRST, PERIOD, DURATION = 0.5, 0.5, 64.0     # 120 BPM from 0.5 s: 2-s measures
BEATS = int((DURATION - 1.0 - FIRST) / PERIOD)
TAGS = {"title": "Click Song", "artist": "The Testers", "album": "Synthetic", "date": "2026-05-01", "track": "3/9"}
SEGMENTS = [[0.0, 0.5, "start"], [0.5, 16.5, "intro"], [16.5, 32.5, "verse"], [32.5, 48.5, "chorus"],
            [48.5, 62.5, "verse"], [62.5, DURATION, "end"]]


def beat(k: float) -> float:
    return FIRST + k * PERIOD


# ------------------------------------------------------------------------------------------------ the song

def drum_times():
    """(time, pad, cymbal): a hi-hat on every 8th, a kick on beat 1 and a snare on beat 3 of each bar."""
    out = []
    for k in range(BEATS):
        out += [(beat(k), 2, True), (beat(k + 0.5), 2, True)]
        if k % 4 in (0, 2):
            out.append((beat(k), 0 if k % 4 == 0 else 1, False))
    return out


def bass_times():
    return [(beat(k), (0, 2, 3, 1)[k % 4]) for k in range(8, BEATS - 4)]


def guitar_times():
    return [(beat(k / 2), (0, 1, 2, 1, 0, 1, 2, 3)[k % 8]) for k in range(16, 2 * BEATS - 8)]


def stems(n: int) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(0)
    t = np.arange(int(0.25 * SR)) / SR
    hit = {0: np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.08),
           1: (0.5 * np.sin(2 * np.pi * 190 * t) + 0.6 * rng.standard_normal(len(t))) * np.exp(-t / 0.06),
           2: np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t / 0.015) * 0.15}
    out = {name: np.zeros(n) for name in ("drums", "bass", "guitar", "other", "vocals", "piano")}

    def add(name, at, y, gain):
        i = int(round(at * SR))
        y = y[:max(0, n - i)]
        out[name][i:i + len(y)] += gain * y

    for at, pad, _ in drum_times():
        add("drums", at, hit[pad], 0.4)
    for at, lane in bass_times():
        add("bass", at, np.sin(2 * np.pi * (41.2, 49.0, 55.0, 61.7)[lane] * t * 2) * np.exp(-t / 0.2), 0.3)
    for at, lane in guitar_times():
        add("guitar", at, np.sin(2 * np.pi * (330, 370, 415, 440, 494)[lane] * t[:6000]) * np.exp(-t[:6000] / 0.05),
            0.08)
    for a, b in ((16.5, 32.5), (48.5, 62.0)):
        i, j = int(a * SR), int(b * SR)
        out["vocals"][i:j] = 0.05 * np.sin(2 * np.pi * 220 * np.arange(j - i) / SR)
    out["other"] += 1e-3 * rng.standard_normal(n)
    return {k: np.stack([v, v]).astype(np.float32) for k, v in out.items()}


def write_song(path: Path, tags=TAGS, gain: float = 1.0) -> dict[str, np.ndarray]:
    """The song as a tagged FLAC (lossless, so the decode is the mix to 24 bits), and its stems."""
    n = int(DURATION * SR)
    parts = stems(n)
    mix = gain * np.sum(list(parts.values()), axis=0)
    wav = path.with_suffix(".src.wav")
    A.write_wav(mix, wav)
    meta = [x for k, v in tags.items() for x in ("-metadata", f"{k}={v}")]
    subprocess.run([A.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), *meta,
                    "-c:a", "flac", "-sample_fmt", "s32", str(path)], check=True)
    wav.unlink()
    return parts


# ------------------------------------------------------------------------------------------------ the codec, kept

class Kept:
    """songcharter.audio's encode_ogg and decode, each result kept: the .ogg's bytes by the samples, their shape and
    the options; the samples by the file's bytes and the options (the newest DECODES, 23 MB each). A failure is never
    kept, and every caller gets samples of its own, as from the real decode."""

    DECODES = 10

    def __init__(self):
        self.encode, self.decode = A.encode_ogg, A.decode
        self.files: dict[tuple, bytes] = {}
        self.samples: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self.ran = {"encode": 0, "decode": 0}

    def encode_ogg(self, audio, path, sample_rate=SR, quality=7.0):
        key = (hashlib.sha256(np.ascontiguousarray(audio)).digest(), audio.shape, audio.dtype.str, sample_rate, quality,
               A.ffmpeg_exe())
        if key not in self.files:
            self.ran["encode"] += 1
            self.encode(audio, path, sample_rate, quality)
            self.files[key] = Path(path).read_bytes()
        else:
            Path(path).write_bytes(self.files[key])

    def decode_file(self, path, sample_rate=SR, channels=2):
        if not Path(path).is_file():
            return self.decode(path, sample_rate, channels)   # its own error
        key = (hashlib.sha256(Path(path).read_bytes()).digest(), sample_rate, channels, A.ffmpeg_exe())
        if key not in self.samples:
            self.ran["decode"] += 1
            self.samples[key] = self.decode(path, sample_rate, channels)
            while len(self.samples) > self.DECODES:
                self.samples.popitem(last=False)
        self.samples.move_to_end(key)
        return self.samples[key].copy()


@pytest.fixture(scope="module")
def codec():
    return Kept()


@pytest.fixture(autouse=True)
def kept_codec(request, codec, monkeypatch):
    """The kept codec for every test but one that asks for `real_codec`. (A module's fixture is made before this one, so
    `charted` has the real codec.)"""
    if "real_codec" not in request.fixturenames:
        monkeypatch.setattr(A, "encode_ogg", codec.encode_ogg)
        monkeypatch.setattr(A, "decode", codec.decode_file)


@pytest.fixture
def real_codec():
    """For a test that must run the codec itself: `kept_codec` leaves it alone."""


# ------------------------------------------------------------------------------------------------ stand-ins

def _write(path: Path, track: Track) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    chart = Chart(SongInfo("stand-in", "songcharter"), TempoMap(480, [Tempo(0, 120000)]), [], [track])
    path.write_text(write_chart(chart), encoding="utf-8", newline="")


def main(argv: list[str]) -> int:
    """The command line with "The one from 0.5" for a chart that names no engine: its takes, its bass and its cache are
    what this file tests. The default, the new one, has tests/test_pipeline_fretformer3.py and test_new_default.py."""
    named = argv[:1] != ["chart"] or any(a.split("=")[0] == "--engine" for a in argv)
    return cli(argv if named else [*argv, "--engine", "fretformer2"])


def tick(t: float) -> int:
    return int(round(t * 960))   # the engines' constant map: 120 BPM at resolution 480


def standin_key(mix: np.ndarray) -> str:
    """The stand-in separation's cache key: a hash of the mix, as separate.cache_key's."""
    return "standin-" + hashlib.sha256(np.ascontiguousarray(mix, dtype="<f4").tobytes()).hexdigest()[:12]


SCRATCH_BYTES = 3_000_000   # what the stand-in guitar keeps in autochart's scratch folder (its engine cache)


def standins(empty: tuple[str, ...] = (), bug: str | None = None, error: BaseException | None = None,
             cuda_error: str | None = None, allin1_device: str | None = None, repeat: bool = False,
             auto: str = "cpu", moved: str | None = None, no_preview: str | None = None, segments=None,
             devices="summary", reason: str | None = None, separation_fallback: str | None = None,
             sections_why: str = "backend librosa asked for", sections_plain: str | None = None):
    """Engines that write what the real ones write, and record each call (with the arrays it got) in `calls`.
    `empty`: engines that find no notes; `bug`: a stage that raises `error` (by default a KeyError: a bug);
    `cuda_error`: device "auto" finds CUDA that does not run; `reason`: why "auto" took the CPU (by default "no
    NVIDIA GPU found", or CUDA that did not run when `cuda_error` is given); `separation_fallback`: the separation
    moved to the CPU, saying this; `allin1_device`: the sections come from allin1 on this device; `repeat`: the guitar take of seed 101 repeats the first take's notes; `auto`: the device "auto"
    resolves to; `moved`: the device autochart reports for every guitar take whatever it was asked for (its own
    fallback); `devices`: the devices every guitar take reports, by default as autochart's summary has them
    ({"demucs": None, "timing": None, "transcriber": the device}: None for a stage its cache answered);
    `no_preview`: why the preview cannot run (its libraries do not import); `segments`: the sections engine's
    segments instead of SEGMENTS (written over different ones already there). The guitar keeps SCRATCH_BYTES in
    its scratch folder, as autochart keeps its engine cache there. The GPU memory calls (free_gpu, vram_reset,
    vram_peak_mb) go to `gpu_calls`, and torch's peak on CUDA is 100 MB more for each reset. The sections come
    from librosa as asked for (no fallback) unless `allin1_device` is given, or `sections_why` says why allin1 did
    not run (`sections_plain`: the page's words for it); the sections engine lets the song's arrays go, as allin1's
    run does, and records in `alive` how many of them anything still held (the pipeline must hold none). The engines
    record copies of the arrays they get, so that their records hold none."""
    segments = SEGMENTS if segments is None else segments
    why = reason or (None if auto == "cuda" else
                     f"CUDA did not run on the GPU: {cuda_error}" if cuda_error else D.NO_GPU)

    class StandIns(Engines):
        calls: list[tuple] = []
        gpu_calls: list[tuple] = []
        alive: list[int] = []

        def missing(self, options):
            return []

        def device(self, asked):
            return (auto, why, cuda_error) if asked == "auto" else (asked, D.ASKED_CPU if asked == "cpu" else None,
                                                                    None)

        def free_gpu(self, device):
            self.gpu_calls.append(("free_gpu", device))

        def vram_reset(self, device):
            self.gpu_calls.append(("vram_reset", device))

        def vram_peak_mb(self, device):
            return 100.0 * sum(c[0] == "vram_reset" for c in self.gpu_calls) if device == "cuda" else None

        def threads(self, n):
            self.calls.append(("threads", n))

        def _bug(self, stage):
            if bug == stage:
                raise error or KeyError(f"a bug in {stage}")

        def separate(self, mix, cache_dir, device):
            self._bug("separate")
            key = standin_key(mix)
            folder = cache_dir / key
            cached = (folder / "info.json").is_file()
            if cached:
                out = {s: A.read_wav(folder / f"{s}.wav")[0] for s in json.loads((folder / "info.json").read_text())}
            else:
                out = stems(mix.shape[1])
                folder.mkdir(parents=True)
                for s, y in out.items():
                    A.write_wav(y, folder / f"{s}.wav")
                (folder / "info.json").write_text(json.dumps(list(out)))
            self.calls.append(("separate", mix.shape, cache_dir, device))
            if separation_fallback:
                return out, folder, {"device": "cpu", "cached": cached, "key": key, "fallback": separation_fallback}
            return out, folder, {"device": device, "cached": cached, "key": key, "fallback": None}

        def drums(self, mix, drums, out, device):
            self._bug("drums")
            self.calls.append(("drums", mix.copy(), drums.copy(), out, device))
            cached = (out / "notes.chart").is_file()
            if not cached:
                hits = [] if "drums" in empty else [DrumHit(tick(t), p, c) for t, p, c in drum_times()]
                _write(out / "notes.chart", Track("Expert", "Drums", hits))
                (out / "song.ini").write_text("[song]\r\nname = ADTOF drums\r\npro_drums = True\r\n")
            return Run(out / "notes.chart", cached, {"notes": len(drum_times())})

        def bass(self, mix, bass, out):
            self._bug("bass")
            self.calls.append(("bass", mix.copy(), bass.copy(), out))
            cached = (out / "notes.chart").is_file()
            if not cached:
                notes = [] if "bass" in empty else [FretNote(tick(t), (lane,)) for t, lane in bass_times()]
                _write(out / "notes.chart", Track("Expert", "DoubleBass", notes))
            return Run(out / "notes.chart", cached, {})

        def sections(self, song, out, device, threads):
            self._bug("sections")
            mix, stems = song.arrays()
            self.calls.append(("sections", {k: v.copy() for k, v in stems.items()}, out, device, threads))
            refs = [weakref.ref(mix)] + [weakref.ref(y) for y in stems.values()]
            del mix, stems
            if song.release():   # as allin1's run does: the pipeline reads the arrays again after
                gc.collect()
                self.alive.append(sum(r() is not None for r in refs))
            path = out / "segments.json"
            cached = path.is_file() and json.loads(path.read_text()) == {"segments": segments}
            if not cached:
                out.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"segments": segments}))
            if allin1_device:
                return Run(path, cached, {"backend": "allin1", "segments": len(segments), "allin1": {
                    "model": "harmonix-fold0", "device": allin1_device, "fallback": None, "peak_rss_mb": 512.0}})
            return Run(path, cached, {"backend": "librosa", "why": sections_why,
                                      **({"plain": sections_plain} if sections_plain else {}),
                                      "segments": len(segments)})

        def preview_missing(self):
            return no_preview

        def preview(self, folder, out, stems):
            self._bug("preview")
            self.calls.append(("preview", folder, out, dict(stems)))
            out.mkdir(parents=True, exist_ok=True)
            (out / "overview.png").write_bytes(b"stand-in")
            return {"folder": str(folder), "overview": str(out / "overview.png"), "pages": [str(out / "page_01.png")],
                    "stems": {}, "flags": ["guitar: gap 0:10.0-0:12.0 (1 measures)"], "flags_by_kind": {"gap": 1},
                    "remarks": []}

        def guitar(self, audio, out, seeds, device, title, artist, scratch=None, on_take=None):
            self._bug("guitar")
            self.calls.append(("guitar", audio, out, tuple(seeds), device, title, artist, scratch))
            if scratch is not None and not (scratch / "engine-cache.bin").is_file():
                scratch.mkdir(parents=True, exist_ok=True)
                (scratch / "engine-cache.bin").write_bytes(b"\0" * SCRATCH_BYTES)
            runs = []
            for k, seed in enumerate(seeds, 1):
                path = out / f"seed_{seed}" / "notes.chart"
                cached = path.is_file()
                if not cached and on_take is not None:   # as autochart.generate: before each take that runs
                    on_take(k, len(seeds), seed)
                if not cached:  # each take after the first misses one note, in a section of its own
                    miss = 0 if seed == DEFAULT_SEED or repeat and seed == 101 else seed // 101
                    notes = [FretNote(tick(t), (lane,)) for j, (t, lane) in enumerate(guitar_times())
                             if not (miss and j == 40 * miss) and "guitar" not in empty]
                    _write(path, Track("Expert", "Single", notes))
                shown = ({"demucs": None, "timing": None, "transcriber": moved or device} if devices == "summary"
                         else devices)
                runs.append(Run(path, cached, {"devices": shown}))
            return runs

    StandIns.calls = []
    StandIns.gpu_calls = []
    return StandIns


def default_work(cache_dir: Path, song: Path) -> Path:
    """The default work folder of a song file: <cache>/work/<stem>-<16 hex of its SHA-256> (a plain stem)."""
    return cache_dir / "work" / f"{song.stem}-{hashlib.sha256(song.read_bytes()).hexdigest()[:16]}"


@pytest.fixture
def own_cache(tmp_path, monkeypatch) -> Path:
    """A cache of the test's own, deleted with its other temporary folders when it passes."""
    monkeypatch.setenv("SONGCHARTER_CACHE", str(tmp_path / "cache"))
    return tmp_path / "cache"


@pytest.fixture(scope="module")
def charted(tmp_path_factory):
    """The song charted with the default work folder, in a cache of this module's (root/cache)."""
    root = tmp_path_factory.mktemp("pipeline")
    write_song(root / "song.flac")
    engines = standins()()
    lines = []
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SONGCHARTER_CACHE", str(root / "cache"))
        result = chart(root / "song.flac", root / "out" / "Click Song", Options(takes=3, threads=2,
                                                                              metadata={"genre": "Test"}),
                       engines=engines, log=lines.append, sampler=None)
        yield root, result, engines, lines


# ------------------------------------------------------------------------------------------------ end to end

def test_the_song_folder_passes_the_gate(charted):
    root, result, _, _ = charted
    assert result.ok, [i for i in result.assembled.issues if i.error]
    assert result.folder == root / "out" / "Click Song"
    assert sorted(p.name for p in result.folder.iterdir()) == ["bass.ogg", "drums.ogg", "guitar.ogg", "notes.chart",
                                                               "report.json", "song.ini", "song.ogg"]  # split: M8-12
    assert sorted(p.name for p in (root / "out").iterdir()) == ["Click Song"]  # the work folder is in the cache
    report = result.assembled.report
    assert report["gate"]["ok"] and report["sync"]["ok"] and abs(report["grid"]["bpm_median"] - 120) < 0.05
    if find_scan_chart()[0] is not None:
        scan = report["gate"]["scan_chart"]
        assert scan["ran"] and scan["playable"] and scan["chart_issues"] == 0 and scan["metadata_issues"] == []
    song = read_song(result.folder)
    assert {i for i, _ in song.parts} == {"guitar", "bass", "drums"}
    assert report["sections"]["count"] >= 4 and report["parts"]["guitar"]["takes"]
    # Expert only by default, with a rating for every instrument in song.ini
    assert {d for _, d in song.parts} == {"expert"} and all(t.keys() == {"expert"} for t in report["tracks"].values())
    ini = (result.folder / "song.ini").read_text(encoding="utf-8").splitlines()
    for key in ("diff_guitar", "diff_bass", "diff_drums", "diff_drums_real"):
        assert any(line.startswith(f"{key} = ") and line.split(" = ")[1].isdigit() for line in ini), key


def test_the_default_engine_leaves_no_word_of_there_being_two(charted):
    """`engine` is fretformer2 unless asked otherwise, and what such a chart writes has no field for it: the configs, the
    records and the cache's folders of every earlier version."""
    _, result, _, _ = charted
    assert Options().engine == "fretformer2" and Options().new_engine == ()
    record = json.loads((result.work / "pipeline.json").read_text())
    assert "engine" not in record["options"] and record["takes"]["seeds"]
    assert not {"beats", "place"} & {*json.loads(result.config.read_text()), *(k for p in json.loads(
        result.config.read_text())["parts"] for k in p)}
    for path in (result.config, result.work / "pipeline.json", result.folder / "report.json"):
        assert "fretformer3" not in path.read_text(encoding="utf-8"), path.name
    assert "f3" not in [p.name for p in result.work.iterdir()] and "autochart's scratch folder" in P.summary(result)


def test_the_kept_codec_gives_what_the_real_one_gives(charted, codec, tmp_path):
    """The tests below stand on this: the chart made with the real codec, its files encoded and decoded again through
    the kept one, the first time and the second, byte for byte; a caller's changes to its samples stay its own; other
    samples, or the same ones with another option, are another result; a failure is the real one's, and not kept."""
    _, result, _, _ = charted
    assert A.decode == codec.decode_file and A.encode_ogg == codec.encode_ogg and codec.decode != A.decode
    song = result.folder / "guitar.ogg"
    real = codec.decode(song)
    for _ in range(2):
        got = A.decode(song)
        assert np.array_equal(got, real) and got.dtype == real.dtype and got.flags.c_contiguous and got.flags.writeable
        got[:] = 0.0
    own = 0.5 * real[:, 20 * SR:21 * SR]
    codec.encode(own, tmp_path / "real.ogg")
    want = (tmp_path / "real.ogg").read_bytes()
    before = dict(codec.ran)
    for name in ("a.ogg", "b.ogg"):
        A.encode_ogg(own, tmp_path / name)
        assert (tmp_path / name).read_bytes() == want, name
    assert codec.ran["encode"] == before["encode"] + 1
    A.encode_ogg(own, tmp_path / "small.ogg", quality=2.0)
    A.encode_ogg(-own, tmp_path / "other.ogg")
    assert len({want, (tmp_path / "small.ogg").read_bytes(), (tmp_path / "other.ogg").read_bytes()}) == 3
    assert A.decode(tmp_path / "a.ogg", channels=1).shape[0] == 1 and A.decode(tmp_path / "a.ogg").shape[0] == 2
    (tmp_path / "words.ogg").write_text("not audio", encoding="utf-8")
    for bad in ("words.ogg", "none.ogg"):
        for _ in range(2):
            with pytest.raises(InputError, match="ffmpeg could not read"):
                A.decode(tmp_path / bad)


def test_metadata_comes_from_the_tags_and_the_caller(charted):
    _, result, _, _ = charted
    ini = (result.folder / "song.ini").read_text(encoding="utf-8")
    for line in ("name = Click Song", "artist = The Testers", "album = Synthetic", "year = 2026", "genre = Test",
                 "charter = songcharter", "album_track = 3"):
        assert line in ini.splitlines(), line
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    assert report["metadata_from"] == {"name": "tag title", "artist": "tag artist", "album": "tag album",
                                       "genre": "given", "year": "tag date", "album_track": "tag track",
                                       "charter": "default"}


def test_the_work_folder_and_the_assemble_config(charted):
    root, result, _, _ = charted
    key = hashlib.sha256((root / "song.flac").read_bytes()).hexdigest()
    work, scratch = root / "cache" / "work" / f"song-{key[:16]}", root / "cache" / "ac" / key[:8]
    assert result.work == work and result.config == work / "assemble.json" and result.scratch == scratch
    marker = json.loads((work / "songcharter-work.json").read_text(encoding="utf-8"))
    assert marker["key"] == key[:16] and marker["scratch"] == str(scratch) and marker["input"] == str(root / "song.flac")
    assert not marker["pinned"] and marker["used"] > 0
    # no path a run makes here is deeper than cache.DEEPEST says (the Windows length budget rests on it)
    assert max(len(str(f.relative_to(work))) for f in work.rglob("*")) <= len(P.cache.DEEPEST["work"])
    cfg = json.loads(result.config.read_text(encoding="utf-8"))
    assert cfg["audio"] == str(work / "decode.wav") and cfg["output"] == str(result.folder)
    key = standin_key(A.decode(root / "song.flac"))
    assert cfg["stems"] == {s: str(work / "stems" / key / f"{s}.wav")
                            for s in ("drums", "bass", "guitar", "other", "vocals")}
    assert cfg["sections"] == str(work / "sections" / "segments.json") and cfg["solos"] == "labels"
    assert cfg["levels"] == ["expert"]
    assert [p["instrument"] for p in cfg["parts"]] == ["guitar", "bass", "drums"]
    guitar, bass, drums = cfg["parts"]
    assert guitar["source"] == str(work / "guitar" / f"seed_{DEFAULT_SEED}" / "notes.chart")
    assert guitar["takes"] == [str(work / "guitar" / f"seed_{s}" / "notes.chart") for s in (101, 202)]
    assert bass == {"instrument": "bass", "source": str(work / "bass" / "notes.chart"), "hopo": "forced"}
    assert drums == {"instrument": "drums", "source": str(work / "drums" / "notes.chart")}
    # the decode is the FLAC's samples, written once as float32
    mix, sr = A.read_wav(work / "decode.wav")
    assert sr == SR and mix.shape == (2, int(DURATION * SR)) and mix.dtype == np.float32
    assert np.array_equal(mix, A.decode(root / "song.flac"))
    report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
    assert [s["stage"] for s in report["stages"]] == ["decode", "separate", "drums", "bass", "sections", "guitar",
                                                      "assemble", "preview"]
    assert all(s["seconds"] >= 0 and not s["cached"] for s in report["stages"])
    assert report["assemble"]["ok"] and report["options"]["takes"] == 3 and "error" not in report
    assert report["options"]["levels"] == ["expert"]
    assert report["stages"][1]["key"] == key and report["stages"][1]["cuda_error"] is None
    # no GPU at all: "auto" took the CPU, recorded as a fallback without a warning; torch's peak only on CUDA, and
    # no memory samples without a sampler
    assert report["device"] == {"asked": "auto", "chosen": "cpu", "reason": "no NVIDIA GPU found"}
    assert report["fallbacks"] == [{"stage": "device", "from": "cuda", "to": "cpu", "reason": "no NVIDIA GPU found"}]
    assert result.fallbacks == report["fallbacks"] and not any("CUDA" in w for w in report["warnings"])
    assert all(s["torch_peak_vram_mb"] is None for s in report["stages"] if s["stage"] != "guitar")
    guitar = next(s for s in report["stages"] if s["stage"] == "guitar")
    assert "torch_peak_vram_mb" not in guitar and not any("min_available_ram_mb" in s for s in report["stages"])
    if sys.platform != "win32":  # this process's own peak only: RUSAGE_CHILDREN is at least its size, not a child's
        assert report["peak_rss_mb"]["self"] > 0 and set(report["peak_rss_mb"]) == {"self"}
        assert all(set(s["peak_rss_mb"]) == {"self"} for s in report["stages"])
    sections = next(s for s in report["stages"] if s["stage"] == "sections")
    assert sections["backend"] == "librosa" and sections["child_peak_rss_mb"] is None


def test_the_engines_get_the_decode_its_stems_and_the_options(charted):
    """Each engine gets the decode and exactly its own stem (a slip that hands the drums the bass stem, or the bass
    the mix, would chart the wrong instrument through a gate that still passes)."""
    root, result, engines, lines = charted
    work = result.work
    calls = {c[0]: c[1:] for c in engines.calls}
    shape = (2, int(DURATION * SR))
    mix, own = A.decode(root / "song.flac"), stems(shape[1])
    assert calls["threads"] == (2,)
    assert calls["separate"] == (shape, work / "stems", "cpu")
    assert np.array_equal(calls["drums"][0], mix) and np.array_equal(calls["drums"][1], own["drums"])
    assert calls["drums"][2:] == (work / "drums", "cpu")
    assert np.array_equal(calls["bass"][0], mix) and np.array_equal(calls["bass"][1], own["bass"])
    assert calls["bass"][2] == work / "bass"
    got, *rest = calls["sections"]
    assert sorted(got) == sorted(own) and all(np.array_equal(got[s], own[s]) for s in own)
    assert rest == [work / "sections", "auto", 2]
    guitar = [c[1:] for c in engines.calls if c[0] == "guitar"]   # a call per take
    assert guitar == [(work / "decode.wav", work / "guitar", (seed,), "cpu", "Click Song", "The Testers",
                       result.scratch) for seed in (DEFAULT_SEED, 101, 202)]  # autochart's scratch: short, in the cache
    assert lines[0] == "[1/8] decode: song.flac" and lines[-3].startswith("[7/8] assemble: gate OK")
    assert lines[-1].startswith(f"[8/8] preview: {work / 'preview' / 'overview.png'} and 1 pages, 1 flags, ")
    assert any(line.startswith("[6/8] guitar: autochart, 3 takes (seeds 20260609, 101, 202) on cpu") for line in lines)
    # the preview: of the song folder, into the work folder, against every stem of the separation (piano too)
    key = standin_key(mix)
    assert calls["preview"] == (result.folder, work / "preview", {s: work / "stems" / key / f"{s}.wav" for s in own})
    assert result.preview["overview"] == str(work / "preview" / "overview.png")
    assert any("sections: the librosa fallback (backend librosa asked for)" in line for line in lines)


def test_a_rerun_reuses_every_stage(charted, monkeypatch, capsys):
    """The command line on the same song and output: every stage before assemble answers from its cache, the
    decode is not rewritten, and the chart is byte-identical."""
    root, result, _, _ = charted
    monkeypatch.setattr(P, "Engines", standins())
    wav = result.work / "decode.wav"
    before = (wav.stat().st_mtime_ns, (result.folder / "notes.chart").read_bytes())
    code = main(["chart", str(root / "song.flac"), "--out", str(result.folder), "--takes", "3", "--genre", "Test"])
    out, err = capsys.readouterr()
    assert code == 0, err
    for stage in ("decode", "separate", "drums", "bass", "sections", "guitar"):
        assert any(f"] {stage}: " in line and "(cached)" in line for line in err.splitlines()), stage
    assert "gate: OK" in out and out.splitlines()[-1].startswith("stages: decode ")
    assert out.splitlines()[-4:-2] == [f"preview: {result.work / 'preview' / 'overview.png'} and 1 pages (flagged: "
                                       "gap 1)", "guitar and bass by: the engine from 0.5 (fretformer2)"]
    # the work folder's size counts autochart's scratch folder, which holds its engine cache
    assert P.cache.tree_size(result.scratch) == SCRATCH_BYTES
    size = P.cache.tree_size(result.work) + SCRATCH_BYTES
    assert out.splitlines()[-2] == (f"work folder: {result.work} ({P.cache.size_text(size)}; autochart's scratch "
                                    f"folder {result.scratch})")
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    assert abs(size - report["work_bytes"]) < 100_000  # but for pipeline.json, which holds it and is written last
    assert any(line.startswith("guitar: onsets E ") for line in out.splitlines())  # Expert only, labelled so
    assert (wav.stat().st_mtime_ns, (result.folder / "notes.chart").read_bytes()) == before
    if Path("/proc/meminfo").is_file():  # the command line samples the memory (device.Sampler), stage by stage
        assert all(isinstance(s["min_available_ram_mb"], int) and isinstance(s["max_swap_used_mb"], int)
                   and "max_gpu_used_mb" in s for s in report["stages"]), report["stages"]


def test_an_engine_without_notes_leaves_its_part_out(tmp_path, own_cache, monkeypatch, capsys):
    write_song(tmp_path / "song.flac", tags={})
    monkeypatch.setattr(P, "Engines", standins(empty=("bass",)))
    code = main(["chart", str(tmp_path / "song.flac"), "--out", str(tmp_path / "Song"), "--instruments",
                 "drums,bass", "--album", "A", "--year", "2001", "--artist", "  "])
    out, err = capsys.readouterr()
    assert code == 0, err
    from songcharter.ui.server import left_out   # the page's words for it, read from this very line
    said = [x.split("warning: ", 1)[1] for x in err.splitlines() if "bass: the engine found no notes" in x]
    assert left_out(said) == ["The bass part is not in this chart: songcharter heard no bass in the song."]
    assert "bass: the engine found no notes" in err and "[6/7] assemble" in err and "] guitar:" not in err
    work = default_work(own_cache, tmp_path / "song.flac")
    cfg = json.loads((work / "assemble.json").read_text(encoding="utf-8"))
    assert [p["instrument"] for p in cfg["parts"]] == ["drums"] and cfg["solos"] == "off"
    from songcharter.ui import jobs as J   # "Chart it differently" asks the other engine for the bass too
    report = J.read_report(tmp_path / "Song")
    assert report["pipeline"]["asked"] == {"instruments": ["bass", "drums"], "solos": "labels"}
    older = {**report, "pipeline": {k: v for k, v in report["pipeline"].items() if k != "asked"}}
    for rec in (report, older):   # and for a chart from before `asked`, by the engines that ran
        assert J.silent_parts(rec) == ["bass"] and J.rechart(rec)["instruments"] == ["drums"]
        assert J.rechart(rec, "fretformer3")["instruments"] == ["bass", "drums"]
    # no guitar, so no autochart scratch folder: the summary names none (pipeline.json and the marker keep its path,
    # for a later run with the guitar)
    scratch = own_cache / "ac" / work.name[-16:-8]
    line = next(x for x in out.splitlines() if x.startswith("work folder: "))
    assert line.startswith(f"work folder: {work} (") and "scratch" not in line and not scratch.exists()
    assert P.cache.read_marker(work)["scratch"] == str(scratch)
    ini = (tmp_path / "Song" / "song.ini").read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("diff_drums = ") for line in ini)
    assert not any(line.startswith("diff_bass") for line in ini)
    # no tags: the file's name, and placeholders scan-chart does not take for missing values
    assert {"name = song", "artist = Unknown", "album = A", "year = 2001", "genre = Unknown"} <= set(ini)
    shutil.rmtree(default_work(own_cache, tmp_path / "song.flac") / "stems")  # 135 MB of stand-in stems
    # every engine empty: nothing to chart, before assemble (a work folder of its own: the song's in the cache
    # holds the first run's drums)
    monkeypatch.setattr(P, "Engines", standins(empty=("bass", "drums")))
    assert main(["chart", str(tmp_path / "song.flac"), "--out", str(tmp_path / "Other"), "--instruments",
                 "drums,bass", "--work", str(tmp_path / "w")]) == 2
    assert "nothing to chart" in capsys.readouterr().err and not (tmp_path / "Other").exists()


def test_cli_exit_codes(charted, tmp_path, monkeypatch, capsys):
    """1 for a failed gate (the build in <out>.failed), 2 for a bad input or option, found before any audio work,
    3 with the traceback for a bug, 130 for Ctrl+C."""
    root, result, _, _ = charted
    song = str(root / "song.flac")
    monkeypatch.setattr(P, "Engines", standins())
    real = assemble_module.verify_folder
    monkeypatch.setattr(assemble_module, "verify_folder", lambda *a, **k: real(*a, **k) + [
        assemble_module.GateIssue(None, None, "fake", "a gate error")])
    out = tmp_path / "Gate"
    work = ["--work", str(result.work)]  # the first build's caches
    assert main(["chart", song, "--out", str(out), *work, "--takes", "3", "--genre", "Test"]) == 1
    printed = capsys.readouterr().out
    assert "gate: FAILED" in printed and (tmp_path / "Gate.failed" / "notes.chart").is_file() and not out.exists()
    monkeypatch.setattr(assemble_module, "verify_folder", real)

    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    for busy in ("Busy", "Busy2.failed"):  # an output, or the .failed beside one, holding someone's file
        (tmp_path / busy).mkdir()
        (tmp_path / busy / "keep.txt").write_text("mine")
    (tmp_path / "not audio.mp3").write_text("hello")
    used = P.cache.read_marker(result.work)["used"]
    new = tmp_path / "new.flac"  # a song the cache has not seen: a run refused on it makes it no folder
    write_song(new, gain=0.5)
    folders = sorted(p.name for p in result.work.parent.iterdir())
    for args, message in (([str(tmp_path / "missing.mp3")], "does not exist"),
                          ([song, "--takes", "2"], "takes is 1, or 3 or more"),
                          ([song, "--instruments", "guitar,piano"], "instruments are guitar, bass, drums"),
                          ([song, "--instruments", ""], "no instruments"),
                          ([song, "--instruments", "bass", "--takes", "3"], "takes are guitar takes"),
                          ([song, "--instruments", "drums,bass", "--solos", "Solo 1,Solo 2"], "solos are guitar solos"),
                          ([song, "--instruments", "drums", "--solos", "stems"], "solos are guitar solos"),
                          ([song, "--threads", "0"], "threads must be"),
                          ([song, "--levels", "hard"], "expert among them"),
                          ([song, "--levels", "expert,extreme"], "levels are expert, hard, medium, easy"),
                          ([song, "--levels", "expert,Expert"], "each once"),
                          ([song, "--levels", ","], "not none"),
                          ([song, "--out", str(tmp_path / "Busy")], "holds what a build does not write"),
                          ([song, "--out", str(tmp_path / "Busy2")], "Busy2.failed holds what a build does not write"),
                          ([str(new), "--out", str(tmp_path / "Busy")], "holds what a build does not write"),
                          ([str(new), "--out", str(tmp_path / "Busy2")],
                           "Busy2.failed holds what a build does not write"),
                          ([song, "--work", str(tmp_path / "X" / "w")], "must be apart"),
                          ([str(tmp_path / "not audio.mp3")], "ffmpeg could not read")):
        argv = ["chart", *args] + ([] if "--out" in args else ["--out", str(tmp_path / "X")])
        assert main(argv) == 2, args
        assert message in capsys.readouterr().err, args
    assert (tmp_path / "Busy" / "keep.txt").read_text() == "mine" and not (tmp_path / "X").exists()
    assert (tmp_path / "Busy2.failed" / "keep.txt").read_text() == "mine"
    # refused before any audio work, not by assemble at the end: no engine run, no work folder made in the cache
    # (the new song's would stay there for good: prune counts only marked folders), and the charted song's folder
    # not even marked as used; only the file ffmpeg cannot read, found by the decode, has a folder (marked)
    unread = default_work(result.work.parent.parent, tmp_path / "not audio.mp3")
    assert sorted(p.name for p in result.work.parent.iterdir()) == sorted(folders + [unread.name])
    assert P.cache.read_marker(unread) is not None and engines.calls == []
    assert not default_work(result.work.parent.parent, new).exists()
    assert P.cache.read_marker(result.work)["used"] == used

    class Missing(standins()):
        def missing(self, options):
            return ["the guitar needs autochart (set SONGCHARTER_AUTOCHART)"]

    monkeypatch.setattr(P, "Engines", Missing)
    for audio in (song, str(new)):
        assert main(["chart", audio, "--out", str(tmp_path / "Y")]) == 2
        assert "cannot chart: the guitar needs autochart (set SONGCHARTER_AUTOCHART)" in capsys.readouterr().err
    assert sorted(p.name for p in result.work.parent.iterdir()) == sorted(folders + [unread.name])
    assert P.cache.read_marker(result.work)["used"] == used

    monkeypatch.setattr(P, "Engines", standins(bug="drums"))
    assert main(["chart", song, "--out", str(tmp_path / "Z"), *work]) == 3
    err = capsys.readouterr().err
    assert "Traceback" in err and "KeyError: 'a bug in drums'" in err and "internal error" in err
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    assert report["error"] == "KeyError: 'a bug in drums'" and [s["stage"] for s in report["stages"]] == [
        "decode", "separate"]
    assert "Traceback" in report["traceback"] and "KeyError: 'a bug in drums'" in report["traceback"]
    # numpy's and torch's own ValueError and RuntimeError are bugs too, not a bad input (exit 2)
    for e in (ValueError("operands could not be broadcast together with shapes (52,) (172,) "),
              RuntimeError("The size of tensor a (2049) must match the size of tensor b (2048)")):
        monkeypatch.setattr(P, "Engines", standins(bug="drums", error=e))
        assert main(["chart", song, "--out", str(tmp_path / "Z"), *work]) == 3, e
        err = capsys.readouterr().err
        assert "Traceback" in err and f"{type(e).__name__}: {e}" in err and "internal error" in err
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        assert report["error"] == f"{type(e).__name__}: {e}" and "in _bug" in report["traceback"]
    # a component that fails is the user's to fix: one line, and the traceback kept in pipeline.json
    monkeypatch.setattr(P, "Engines", standins(bug="guitar", error=ToolError("autochart seed 1 failed (exit 1)")))
    assert main(["chart", song, "--out", str(tmp_path / "Z"), *work]) == 2
    err = capsys.readouterr().err
    assert "songcharter: error: autochart seed 1 failed (exit 1)" in err and "Traceback" not in err
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    assert report["error"] == "ToolError: autochart seed 1 failed (exit 1)" and "in _bug" in report["traceback"]

    def interrupted(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(P, "chart", interrupted)
    assert main(["chart", song, "--out", str(tmp_path / "Z")]) == 130
    assert "interrupted" in capsys.readouterr().err


def test_the_cli_options_reach_the_engines(charted, tmp_path, monkeypatch, capsys):
    """--device cuda reaches separation, the drums and the guitar, and the sections engine as "auto": allin1 runs in
    a Python of its own, whose CUDA is not checked up front, so it takes CUDA when that Python has it and the CPU
    when not, which is warned about. --threads reaches torch. With --takes 4, a take that repeats an earlier one's
    notes is left out and the other three go to assemble."""
    root, _, _, _ = charted
    engines = standins(allin1_device="cpu", repeat=True)
    monkeypatch.setattr(P, "Engines", engines)
    work = tmp_path / "work"
    code = main(["chart", str(root / "song.flac"), "--out", str(tmp_path / "Song"), "--work", str(work),
                 "--device", "cuda", "--threads", "3", "--takes", "4", "--levels", "hard,expert"])
    out, err = capsys.readouterr()
    assert code == 0, err
    calls = {c[0]: c[1:] for c in engines.calls}
    assert calls["threads"] == (3,) and calls["separate"][2] == "cuda" and calls["drums"][3] == "cuda"
    per_take = [c[3:5] for c in engines.calls if c[0] == "guitar"]   # a call per take
    assert per_take == [((s,), "cuda") for s in (DEFAULT_SEED, 101, 202, 303)]
    assert calls["sections"][2:] == ("auto", 3)
    assert "songcharter: warning: sections: allin1 ran on the CPU (its Python has no working CUDA)" in err
    assert "songcharter: warning: guitar take seed_101 repeats an earlier take's notes: left out" in err
    cfg = json.loads((work / "assemble.json").read_text(encoding="utf-8"))
    guitar = next(p for p in cfg["parts"] if p["instrument"] == "guitar")
    assert guitar["source"] == str(work / "guitar" / f"seed_{DEFAULT_SEED}" / "notes.chart")
    assert guitar["takes"] == [str(work / "guitar" / f"seed_{s}" / "notes.chart") for s in (202, 303)]
    report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
    sections = next(s for s in report["stages"] if s["stage"] == "sections")
    assert sections["backend"] == "allin1" and sections["child_peak_rss_mb"] == 512.0
    assert cfg["levels"] == ["expert", "hard"] and report["options"]["levels"] == ["hard", "expert"]
    assert {d for _, d in read_song(tmp_path / "Song").parts} == {"expert", "hard"}
    assert any(line.startswith("drums: onsets E/H ") for line in out.splitlines())


def test_auto_runs_on_the_cpu_when_cuda_does_not_run(charted, tmp_path, monkeypatch, capsys):
    """Device "auto" on CUDA that is there but does not run (a GPU the torch build has no kernels for): every
    engine gets the CPU, and the run says why."""
    root, result, _, _ = charted
    why = "AcceleratorError: CUDA error: no kernel image is available for execution on the device"
    engines = standins(cuda_error=why)
    monkeypatch.setattr(P, "Engines", engines)
    code = main(["chart", str(root / "song.flac"), "--out", str(tmp_path / "Song"), "--work", str(result.work),
                 "--takes", "3", "--genre", "Test", "--levels", "all"])
    out, err = capsys.readouterr()
    assert code == 0, err
    assert f"songcharter: warning: CUDA does not run here ({why}): the models run on the CPU" in err
    assert {d for _, d in read_song(tmp_path / "Song").parts} == {"expert", "hard", "medium", "easy"}
    assert any(line.startswith("guitar: onsets E/H/M/Ez ") for line in out.splitlines())
    calls = {c[0]: c[1:] for c in engines.calls}
    assert calls["separate"][2] == calls["drums"][3] == calls["guitar"][3] == "cpu"
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    assert report["stages"][1]["cuda_error"] == why and why in report["warnings"][0]
    assert report["fallbacks"] == [{"stage": "device", "from": "cuda", "to": "cpu",
                                    "reason": f"CUDA did not run on the GPU: {why}"}]
    assert report["device"] == {"asked": "auto", "chosen": "cpu", "reason": f"CUDA did not run on the GPU: {why}"}


def test_a_second_song_in_the_same_folders_is_decoded_and_separated_anew(charted, tmp_path, monkeypatch, capsys,
                                                                         real_codec):
    """Another song charted into the same output and the same --work folder: its decode is written over the
    first song's (decode.wav is autochart's input and assemble's audio) and its stems are its own."""
    root, _, _, _ = charted
    write_song(tmp_path / "b.flac", gain=0.7)
    monkeypatch.setattr(P, "Engines", standins())
    work = tmp_path / "Song.work"
    args = ["--out", str(tmp_path / "Song"), "--work", str(work), "--instruments", "drums"]
    assert main(["chart", str(root / "song.flac"), *args]) == 0
    first = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))["stages"]
    shutil.rmtree(work / "stems")  # disk: the stand-in keys its stems by the mix, so the next song misses anyway
    code = main(["chart", str(tmp_path / "b.flac"), *args])
    assert code == 0, capsys.readouterr().err
    decode, separate = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))["stages"][:2]
    mix = A.decode(tmp_path / "b.flac")
    assert not decode["cached"] and not separate["cached"]
    assert separate["key"] == standin_key(mix) != first[1]["key"]
    assert np.array_equal(A.read_wav(work / "decode.wav")[0], mix)


def test_solos_on_named_sections(charted, monkeypatch, capsys):
    """--solos with section names (one argument, names with spaces kept) reaches assemble as a list, which puts a
    solo on the named section and warns about a name no section has; a mode word is the mode, in any case; a list
    with no name is refused before any audio work."""
    from songcharter.cli import _solos
    assert _solos(" Solo 1, Solo  2 ,") == ("Solo 1", "Solo 2") and _solos(" LABELS ") == "labels"
    assert _solos("Off") == "off" and _solos(",") == ()
    root, result, _, _ = charted
    names = [n for _, _, n in result.assembled.report["sections"]["list"]]
    pick = names[2]  # a mid-song section full of guitar notes
    monkeypatch.setattr(P, "Engines", standins())
    args = ["chart", str(root / "song.flac"), "--work", str(result.work), "--takes", "3", "--genre", "Test"]
    code = main([*args, "--out", str(root / "Solos"), "--solos", f"{pick}, Nowhere Land"])
    out, err = capsys.readouterr()
    assert code == 0, err
    cfg = json.loads(result.config.read_text(encoding="utf-8"))
    assert cfg["solos"] == [pick, "Nowhere Land"]
    report = json.loads((root / "Solos" / "report.json").read_text(encoding="utf-8"))
    (a, _, _), (b, _, _) = (report["sections"]["list"][i] for i in (2, 3))
    solos = report["phrases"]["guitar"]["solos"]
    assert len(solos) == 1 and a - 0.01 <= solos[0][0] and solos[0][1] <= b + 0.01, (solos, a, b)
    assert "warning: solos: no section is named 'Nowhere Land'" in out
    assert main([*args, "--out", str(root / "Solos"), "--solos", "labels"]) == 0
    assert json.loads(result.config.read_text(encoding="utf-8"))["solos"] == "labels"
    capsys.readouterr()
    assert main([*args, "--out", str(root / "Solos"), "--solos", " , "]) == 2
    assert "solos as section names needs one name or more" in capsys.readouterr().err


def test_by_default_solos_go_on_the_sections_named_solo(charted, monkeypatch, capsys):
    """By default ("labels") a section the sections engine labels "solo" gets a solo even where the vocals stem is
    busy, as the stem test finds the test song's confirmed solos; "stems" places none there, and says nothing."""
    root, result, _, _ = charted
    sung = [[a, b, "solo" if a == 16.5 else label] for a, b, label in SEGMENTS]  # the vocals sing all through it
    args = ["chart", str(root / "song.flac"), "--work", str(result.work), "--instruments", "guitar", "--genre", "Test"]
    for extra, count in (([], 1), (["--solos", "stems"], 0)):
        monkeypatch.setattr(P, "Engines", standins(segments=sung))
        code = main([*args, "--out", str(root / "Sung"), *extra])
        out, err = capsys.readouterr()
        assert code == 0, err
        report = json.loads((root / "Sung" / "report.json").read_text(encoding="utf-8"))
        assert json.loads(result.config.read_text(encoding="utf-8"))["solos"] == (extra[1] if extra else "labels")
        (a, _, name), (b, _, _) = (report["sections"]["list"][i] for i in (1, 2))
        assert name.startswith("Solo") and abs(a - 16.5) < 0.6 and abs(b - 32.5) < 0.6, report["sections"]["list"]
        solos = report["phrases"]["guitar"]["solos"]
        assert len(solos) == count and all(a - 0.01 <= s and e <= b + 0.01 for s, e in solos), (solos, a, b)
        assert "warning: solos" not in out + err
        line = next(x for x in out.splitlines() if x.startswith("guitar: onsets E "))  # where the trackers went
        assert (f", 1 solo ({solos[0][0]:.1f}-{solos[0][1]:.1f} s), rating " if count else ", no solo, rating ") in line


def test_the_default_work_folder_is_the_songs_whatever_the_output(charted, tmp_path, own_cache, monkeypatch,
                                                                    capsys):
    """The same song charted into two outputs uses one work folder in the cache, whose caches answer the second
    run; another song gets a folder of its own; the outputs stay free of work folders; --work is used as given,
    with autochart's scratch folder inside it, no marker written and nothing in the cache."""
    root, _, _, _ = charted
    song = tmp_path / "Songs Folder" / "My Song.flac"
    song.parent.mkdir()
    shutil.copy(root / "song.flac", song)
    work = default_work(own_cache, song)
    args = ["--instruments", "drums,guitar", "--genre", "Test"]
    for out in ("A", "B"):
        engines = standins()
        monkeypatch.setattr(P, "Engines", engines)
        assert main(["chart", str(song), "--out", str(tmp_path / "Songs Folder" / out), *args]) == 0
        report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
        assert report["output"] == str(tmp_path / "Songs Folder" / out) and report["work"] == str(work)
    err = capsys.readouterr().err
    assert all(s["cached"] for s in report["stages"] if s["stage"] not in ("assemble", "preview")), report["stages"]
    assert sorted(p.name for p in (tmp_path / "Songs Folder").iterdir()) == ["A", "B", "My Song.flac"]
    assert [p.name for p in (own_cache / "work").iterdir()] == [work.name] and "warning: the old" not in err
    guitar = next(c for c in engines.calls if c[0] == "guitar")
    assert guitar[2] == work / "guitar" and guitar[-1] == own_cache / "ac" / work.name[-16:-8]
    shutil.rmtree(work / "stems")  # disk
    write_song(tmp_path / "other.flac", gain=0.5)
    assert main(["chart", str(tmp_path / "other.flac"), "--out", str(tmp_path / "C"), "--instruments", "drums"]) == 0
    assert sorted(p.name for p in (own_cache / "work").iterdir()) == sorted([work.name,
                                                                              default_work(own_cache, tmp_path / "other.flac").name])
    shutil.rmtree(default_work(own_cache, tmp_path / "other.flac") / "stems")
    # --work: today's behaviour
    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    mine = tmp_path / "my work"
    assert main(["chart", str(song), "--out", str(tmp_path / "D"), "--work", str(mine), *args]) == 0
    guitar = next(c for c in engines.calls if c[0] == "guitar")
    assert guitar[2] == mine / "guitar" and guitar[-1] is None  # autochart's scratch: mine/guitar/work, as before
    assert not (mine / "songcharter-work.json").exists() and (mine / "pipeline.json").is_file()
    report = json.loads((mine / "pipeline.json").read_text(encoding="utf-8"))
    assert report["work"] == str(mine) and report["scratch"] is None and report["cache_key"] is None
    assert len(list((own_cache / "work").iterdir())) == 2


def test_a_v01_work_folder_of_a_long_named_song_is_reused(charted, tmp_path, own_cache, monkeypatch, capsys):
    """A song whose stem v0.1 cut inside a word (M5-06 cuts at a space now): its v0.1 work folder, found by the key
    in its marker, answers the chart from its caches, and no folder of the new name is made (M5-12)."""
    root, _, _, _ = charted
    song = tmp_path / "Imaginary Band Name - A Made Up Song Title (Live).flac"
    shutil.copy(root / "song.flac", song)
    key = hashlib.sha256(song.read_bytes()).hexdigest()[:16]
    today = own_cache / "work" / f"Imaginary Band Name - A Made Up Song-{key}"
    old = own_cache / "work" / f"Imaginary Band Name - A Made Up Song Tit-{key}"   # v0.1.0's name for it
    args = ["--instruments", "drums,guitar", "--genre", "Test", "--no-preview"]
    monkeypatch.setattr(P, "Engines", standins())
    assert main(["chart", str(song), "--out", str(tmp_path / "A"), *args]) == 0
    assert [p.name for p in (own_cache / "work").iterdir()] == [today.name]
    today.rename(old)   # as v0.1 left it: its marker holds the key
    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    capsys.readouterr()
    assert main(["chart", str(song), "--out", str(tmp_path / "B"), *args]) == 0
    err = capsys.readouterr().err
    report = json.loads((old / "pipeline.json").read_text(encoding="utf-8"))
    assert report["work"] == str(old) and report["output"] == str(tmp_path / "B")
    assert [p.name for p in (own_cache / "work").iterdir()] == [old.name]
    assert all(s["cached"] for s in report["stages"] if s["stage"] != "assemble"), report["stages"]
    for stage in ("separate", "drums", "sections", "guitar"):
        assert re.search(rf"^\[\d+/\d+\] {stage}: .* \(cached\), [0-9.]+ s$", err, re.M), stage
    assert next(c for c in engines.calls if c[0] == "guitar")[2] == old / "guitar"


def test_each_run_prunes_the_cache(charted, tmp_path, own_cache, monkeypatch, capsys):
    """After a run, the least recently used work folders in the cache go until the rest fit
    $SONGCHARTER_CACHE_GB: not the run's own, not one used in the last 24 hours, not a --work run's. A folder that
    cannot be deleted gives one warning and the exit code stays 0. A budget that is not a number is refused before
    any work."""
    import time
    root, _, _, _ = charted
    song = tmp_path / "song.flac"
    shutil.copy(root / "song.flac", song)
    now = time.time()
    old = {}
    for name, age in (("old-1111111111111111", 3), ("older-2222222222222222", 5), ("recent-3333333333333333", 0.5)):
        f = own_cache / "work" / name
        f.mkdir(parents=True)
        (f / "decode.wav").write_bytes(b"\0" * 200_000)
        scratch = own_cache / "ac" / name[-16:-8]
        scratch.mkdir(parents=True)
        (scratch / "x.bin").write_bytes(b"\0" * 1000)
        P.cache.mark(f, Path(f"{name}.flac"), name[-16:], scratch, now=now - age * 24 * 3600)
        old[name] = f
    monkeypatch.setattr(P, "Engines", standins())
    monkeypatch.setenv("SONGCHARTER_CACHE_GB", "nope")
    assert main(["chart", str(song), "--out", str(tmp_path / "A"), "--instruments", "drums"]) == 2
    assert "SONGCHARTER_CACHE_GB is the work folders' budget" in capsys.readouterr().err
    assert not default_work(own_cache, song).exists()
    monkeypatch.setenv("SONGCHARTER_CACHE_GB", "0.0001")  # 100 kB: every folder that may go goes
    real = P.cache.os.rename

    def rename(src, dst, *a, **k):  # a file in the oldest folder's autochart scratch is in use: as on Windows, the
        if Path(src) == own_cache / "ac" / "22222222":  # folder holding it cannot be moved (nor the file deleted)
            raise PermissionError(13, "in use", str(src))
        return real(src, dst, *a, **k)

    monkeypatch.setattr(P.cache.os, "rename", rename)
    code = main(["chart", str(song), "--out", str(tmp_path / "A"), "--instruments", "drums"])
    out, err = capsys.readouterr()
    assert code == 0, err
    work = default_work(own_cache, song)
    report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
    assert [Path(d["folder"]).name for d in report["cache"]["deleted"]] == ["old-1111111111111111"]
    assert not old["old-1111111111111111"].exists() and not (own_cache / "ac" / "11111111").exists()
    assert old["recent-3333333333333333"].exists() and (own_cache / "ac" / "33333333").exists() and work.exists()
    assert [f["folder"] for f in report["cache"]["failed"]] == [str(old["older-2222222222222222"])]
    assert err.count("could not be deleted") == 1 and "the next run tries again" in err
    # it stays whole, scratch folder and marker and all, and nothing went to the trash but what was deleted
    assert (old["older-2222222222222222"] / "decode.wav").is_file()
    assert (own_cache / "ac" / "22222222" / "x.bin").is_file()
    assert P.cache.read_marker(old["older-2222222222222222"]) is not None
    assert [p.name for p in (own_cache / "trash").iterdir()] == [P.cache.TRASH_MARKER]
    assert report["cache"]["kept"] == {"current": 1, "recent": 1, "pinned": 0}
    assert f"work folder: {work} (" in out  # its size before pipeline.json, which holds it, is written last
    assert 0 <= P.cache.tree_size(work) - report["work_bytes"] < 100_000
    # a --work run prunes too, and a cache folder it uses is the person's from then on, its scratch folder still its
    monkeypatch.setattr(P.cache.os, "rename", real)
    assert main(["chart", str(song), "--out", str(tmp_path / "B"), "--instruments", "drums", "--work", str(work)]) == 0
    marker = P.cache.read_marker(work)
    assert marker["pinned"] and not old["older-2222222222222222"].exists()
    assert marker["key"] == work.name[-16:] and marker["scratch"] == str(own_cache / "ac" / work.name[-16:-8])
    assert sorted(p.name for p in (own_cache / "work").iterdir()) == sorted([work.name, "recent-3333333333333333"])
    # the run's own folder stays even when nothing counts as recent: it is kept by name, not only by its time; and a
    # default run on it later leaves it pinned
    monkeypatch.setattr(P.cache, "RECENT_S", 0)
    assert main(["chart", str(song), "--out", str(tmp_path / "C"), "--instruments", "drums"]) == 0
    assert [p.name for p in (own_cache / "work").iterdir()] == [work.name] and (work / "pipeline.json").is_file()
    assert P.cache.read_marker(work)["pinned"]
    assert json.loads((work / "pipeline.json").read_text(encoding="utf-8"))["cache"]["kept"]["current"] == 1


def test_the_preview_never_fails_a_chart(charted, tmp_path, monkeypatch, capsys):
    """Without matplotlib or librosa, or with a preview that raises or is cut short by Ctrl+C, the run gives one
    warning and keeps its exit code (0, or 1 for a failed gate, whose .failed folder is the one previewed), with its
    summary and the cache pruned; --no-preview runs none and says nothing. pipeline.json records each case."""
    root, result, _, _ = charted
    args = ["chart", str(root / "song.flac"), "--work", str(result.work), "--takes", "3", "--genre", "Test"]

    def run(name, *extra, code=0, **kw):
        engines = standins(**kw)
        monkeypatch.setattr(P, "Engines", engines)
        assert main([*args, "--out", str(tmp_path / name), *extra]) == code
        out, err = capsys.readouterr()
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        return [c for c in engines.calls if c[0] == "preview"], out, err, report

    calls, out, err, report = run("Absent", no_preview="ModuleNotFoundError: No module named 'matplotlib'")
    assert calls == [] and "] preview:" not in err and "preview:" not in out
    assert [line for line in err.splitlines() if "warning: no preview" in line] == [
        "songcharter: warning: no preview: it needs matplotlib and librosa (ModuleNotFoundError: No module named "
        "'matplotlib'): pip install songcharter[preview]"]
    assert report["preview"] == {"ok": False, "skipped": "ModuleNotFoundError: No module named 'matplotlib'"}
    assert "error" not in report and report["assemble"]["ok"]
    calls, out, err, report = run("Fails", bug="preview")
    assert [line for line in err.splitlines() if "warning: no preview" in line] == [
        "songcharter: warning: no preview: it failed (KeyError: 'a bug in preview')"]
    assert "Traceback" not in err and "preview:" not in out and "error" not in report
    assert not report["preview"]["ok"] and "in _bug" in report["preview"]["traceback"]
    calls, out, err, report = run("Off", "--no-preview")
    assert calls == [] and "no preview" not in err and "] preview:" not in err
    assert report["preview"] == {"ok": False, "skipped": "turned off"}
    # Ctrl+C while the preview runs: the song folder is in place, so the preview alone stops (not exit 130)
    calls, out, err, report = run("Stopped", bug="preview", error=KeyboardInterrupt())
    assert [line for line in err.splitlines() if "warning: no preview" in line] == [
        "songcharter: warning: no preview: interrupted"]
    assert "interrupted" not in err.replace("warning: no preview: interrupted", "") and "gate: OK" in out
    assert report["preview"] == {"ok": False, "skipped": "interrupted"} and "error" not in report
    assert "cache" in report and out.splitlines()[-1].startswith("stages: ")
    assert (tmp_path / "Stopped" / "notes.chart").is_file()
    real = assemble_module.verify_folder
    monkeypatch.setattr(assemble_module, "verify_folder", lambda *a, **k: real(*a, **k) + [
        assemble_module.GateIssue(None, None, "fake", "a gate error")])
    calls, out, err, report = run("Gate", code=1, bug="preview")
    assert "no preview: it failed (KeyError: 'a bug in preview')" in err and "gate: FAILED" in out
    calls, out, err, report = run("Gate2", code=1)
    assert calls[0][1:3] == (tmp_path / "Gate2.failed", result.work / "preview") and report["preview"]["ok"]
    calls, out, err, report = run("Gate3", code=1, bug="preview", error=KeyboardInterrupt())
    assert "no preview: interrupted" in err and "gate: FAILED" in out
    assert f"the build is in {tmp_path / 'Gate3.failed'} for inspection" in out
    assert "cache" in report and "error" not in report


def test_a_prune_that_fails_or_is_interrupted_never_fails_a_chart(charted, tmp_path, own_cache, monkeypatch, capsys):
    """Pruning comes after the build is in place: a cache that cannot be listed, or a Ctrl+C while it prunes, gives
    one warning, and the run ends as the gate says, with its summary and without an error in pipeline.json."""
    root, result, _, _ = charted
    args = ["chart", str(root / "song.flac"), "--work", str(result.work), "--instruments", "drums", "--no-preview"]
    monkeypatch.setattr(P, "Engines", standins())
    for name, error, why in (("Unlisted", PermissionError(13, "Access is denied", str(own_cache / "work")),
                              f"PermissionError: [Errno 13] Access is denied: '{own_cache / 'work'}'"),
                             ("Stopped", KeyboardInterrupt(), "interrupted")):
        def prune(*a, **k):
            raise error

        monkeypatch.setattr(P.cache, "prune", prune)
        assert main([*args, "--out", str(tmp_path / name)]) == 0, name
        out, err = capsys.readouterr()
        assert [line for line in err.splitlines() if "was not pruned" in line] == [
            f"songcharter: warning: the cache in {own_cache} was not pruned ({why})"], err
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        assert "error" not in report and "cache" not in report and report["assemble"]["ok"]
        assert (tmp_path / name / "notes.chart").is_file() and "gate: OK" in out and "work folder: " in out


def test_the_real_preview_of_an_expert_only_folder(charted, tmp_path):
    """Engines.preview (preview.py itself) on the charted song folder, Expert only, with the work folder's six
    stems: an overview and a page per minute, every instrument judged against its stem (guitar against guitar, other
    and piano), an earlier run's pages removed first."""
    pytest.importorskip("matplotlib")
    pytest.importorskip("librosa")
    _, result, _, _ = charted
    assert Engines().preview_missing() is None
    out = tmp_path / "preview"
    out.mkdir()
    (out / "page_09.png").write_bytes(b"an earlier run's")
    folder = Path(result.config.read_text(encoding="utf-8") and json.loads(result.config.read_text())["stems"]["drums"]
                  ).parent
    info = Engines().preview(result.folder, out, {p.stem: p for p in folder.glob("*.wav")})
    assert info["overview"] == str(out / "overview.png") and (out / "overview.png").stat().st_size > 10000
    assert info["pages"] == [str(out / "page_01.png"), str(out / "page_02.png")] and not (out / "page_09.png").exists()
    assert info["stems"] == {"guitar": "guitar+other+piano", "bass": "bass", "drums": "drums"}
    assert info["remarks"] == [] and isinstance(info["flags"], list)
    assert sum(info["flags_by_kind"].values()) == len(info["flags"])


def test_a_matplotlib_that_fails_on_import_is_one_warning(charted, tmp_path, monkeypatch, capsys):
    """The real Engines.preview_missing on a matplotlib that is installed but raises on import, and not an
    ImportError (as matplotlib raises a ValueError for a $MPLBACKEND it does not know): no preview, one warning
    before any stage, and the exit code kept; it is not taken for a bug (exit 3) before any work."""
    pytest.importorskip("librosa")  # imported now, before matplotlib is replaced
    fake = tmp_path / "site"
    (fake / "matplotlib").mkdir(parents=True)
    (fake / "matplotlib" / "__init__.py").write_text("raise RuntimeError('Could not find a writable config dir')\n")
    for name in [m for m in sys.modules if m == "matplotlib" or m.startswith("matplotlib.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.syspath_prepend(str(fake))
    assert Engines().preview_missing() == "RuntimeError: Could not find a writable config dir"
    root, result, _, _ = charted

    class Real(standins()):
        preview_missing = Engines.preview_missing

    monkeypatch.setattr(P, "Engines", Real)
    code = main(["chart", str(root / "song.flac"), "--out", str(tmp_path / "Song"), "--work", str(result.work),
                 "--instruments", "drums"])
    out, err = capsys.readouterr()
    assert code == 0, err
    assert [line for line in err.splitlines() if "warning: no preview" in line] == [
        "songcharter: warning: no preview: it needs matplotlib and librosa (RuntimeError: Could not find a writable "
        "config dir): pip install songcharter[preview]"]
    assert "] preview:" not in err and [c[0] for c in Real.calls if c[0] != "threads"] == ["separate", "drums",
                                                                                         "sections"]


def test_takes_follow_the_guitar_stages_device(charted, monkeypatch, capsys):
    """By default 1 take on either device (the owner's decision, 2026-11-09: 4 on CUDA before; break: the default
    back to 4). Several takes on CUDA (the page's "Best chart", --takes 4) run the first alone first, each take a call
    of its own; when autochart moved its transcriber off CUDA by itself for that first take, the take alone, with one
    warning (the transcriber's device decides, not the other stages', and a take that reports none counts as on
    CUDA). On the CPU a number asked for runs as asked. pipeline.json says how many, whether by default, and why."""
    root, result, _, _ = charted
    args = ["chart", str(root / "song.flac"), "--work", str(result.work), "--instruments", "guitar", "--genre", "Test"]

    def run(name, *extra, **kw):
        engines = standins(**kw)
        monkeypatch.setattr(P, "Engines", engines)
        code = main([*args, "--out", str(root / name), *extra])
        out, err = capsys.readouterr()
        assert code == 0, err
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        part = json.loads(result.config.read_text(encoding="utf-8"))["parts"][0]
        calls = [c for c in engines.calls if c[0] == "guitar"]
        guitar = next(s for s in report["stages"] if s["stage"] == "guitar")
        assert guitar["chosen"] == report["takes"]
        return report["takes"], [c[3] for c in calls], {c[4] for c in calls}, part.get("takes", []), err

    others = [str(result.work / "guitar" / f"seed_{s}" / "notes.chart") for s in (101, 202, 303)]
    takes, calls, devices, part, err = run("Cpu")
    assert takes == {"asked": None, "planned": 1, "takes": 1, "auto": True, "seeds": [DEFAULT_SEED],
                     "transcriber_moved_to": None,
                     "why": "the default on the cpu: 1 take (each one more is another transcription there, about "
                            "3.6 min for a 7-min song)", "devices": ["cpu"], "cpu_retries": [],
                     "stage_devices": [{"demucs": None, "timing": None, "transcriber": "cpu"}], "cached_stages": [None],
                     "cut_short": [None], "pieces": [0], "last_note_s": [None]}   # no take cut short (M5-02)
    assert calls == [(DEFAULT_SEED,)] and devices == {"cpu"} and part == []
    takes, calls, devices, part, err = run("Cuda", auto="cuda")
    assert takes["takes"] == 1 and takes["auto"] and takes["why"].startswith("the default on cuda: 1 take")
    assert calls == [(DEFAULT_SEED,)] and devices == {"cuda"} and part == []
    assert "the first alone first" not in err and "warning: guitar" not in err
    takes, calls, devices, part, err = run("Best", "--takes", "4", auto="cuda")
    assert takes["takes"] == 4 and not takes["auto"] and takes["why"] == "4 asked for"
    assert calls == [(DEFAULT_SEED,), (101,), (202,), (303,)] and devices == {"cuda"} and part == others
    assert "on cuda, the first alone first" in err and "warning: guitar" not in err
    assert (takes["devices"], takes["cpu_retries"]) == (["cuda"] * 4, [])
    takes, calls, devices, part, err = run("Moved", "--takes", "4", auto="cuda", moved="cpu")
    assert takes["takes"] == 1 and not takes["auto"] and takes["transcriber_moved_to"] == "cpu"
    assert "but autochart's transcriber ran on cpu for the first take, so that take alone" in takes["why"]
    assert calls == [(DEFAULT_SEED,)] and part == [] and err.count("warning: guitar") == 1
    assert (takes["devices"], takes["cpu_retries"]) == (["cpu"], [])
    assert "warning: guitar: autochart's transcriber ran on cpu, not cuda, for the first take" in err
    # the transcriber's device alone decides, as a real summary reports it (the demucs and timing stages None when
    # their cache answered): demucs on the CPU still makes 4 takes, and so does a take that reports no devices
    for name, shown in (("Demucs", {"demucs": "cpu", "timing": "cuda", "transcriber": "cuda"}), ("None", None),
                        ("Empty", {})):
        takes, calls, devices, part, err = run(name, "--takes", "4", auto="cuda", devices=shown)
        assert takes["takes"] == 4 and takes["transcriber_moved_to"] is None, name
        assert takes["stage_devices"] == [shown] * 4, name   # every stage's, as reported (the gate advisor's 6)
        assert calls == [(DEFAULT_SEED,), (101,), (202,), (303,)] and part == others, name
        assert "warning: guitar: autochart's transcriber" not in err, name
    takes, calls, devices, part, err = run("Asked", "--takes", "3", auto="cuda")
    assert takes == {"asked": 3, "planned": 3, "takes": 3, "auto": False, "why": "3 asked for",
                     "seeds": [DEFAULT_SEED, 101, 202], "transcriber_moved_to": None, "devices": ["cuda"] * 3,
                     "cpu_retries": [],
                     "stage_devices": [{"demucs": None, "timing": None, "transcriber": "cuda"}] * 3,
                     "cached_stages": [None] * 3,
                     "cut_short": [None] * 3, "pieces": [0] * 3, "last_note_s": [None] * 3}
    assert calls == [(DEFAULT_SEED,), (101,), (202,)] and devices == {"cuda"} and part == others[:2]
    takes, calls, devices, part, err = run("One", "--takes", "1", auto="cuda", moved="cpu")
    assert (takes["takes"], takes["auto"], calls) == (1, False, [(DEFAULT_SEED,)])
    assert "autochart ran on the CPU" in err  # the take's own report of the fallback, as before
    takes, calls, devices, part, err = run("Cpu4", "--takes", "4")
    assert calls == [(DEFAULT_SEED,), (101,), (202,), (303,)] and devices == {"cpu"} and part == others
    assert not takes["auto"] and takes["devices"] == ["cpu"] * 4


EVENT = "@@songcharter "


def events_in(err: str) -> list[dict]:
    """The `@@songcharter <json>` lines of `chart --events`' stderr, in order."""
    lines = [x for x in err.splitlines() if x.startswith(EVENT)]
    assert all(x.isascii() for x in lines)   # ensure_ascii: a song's name never breaks a reader's decoding
    return [json.loads(x[len(EVENT):]) for x in lines]


def warm_work(result, tmp_path, name: str = "w") -> Path:
    """A work folder holding the charted song's decode and stems (hard-linked), and no engine's output."""
    work = tmp_path / name
    work.mkdir()
    for name in ("decode.wav", "decode.json"):
        os.link(result.work / name, work / name)
    shutil.copytree(result.work / "stems", work / "stems", copy_function=os.link)
    return work


def test_chart_events(charted, tmp_path, monkeypatch, capsys):
    """`chart --events` writes the run's events to stderr, a line each, in the order of the log: the plan, each
    stage's start and end, a take before each guitar take that runs (4 takes on CUDA, "Best chart": the first take
    alone, then the other three: 1 to 4 of 4), every fallback and every warning as recorded, then after the summary
    the result.
    Without --events nothing of that is written, and the rest of the output is the same."""
    root, result, _, _ = charted
    oom = "CUDA ran out of memory; separated on the CPU"
    monkeypatch.setattr(P, "Engines", standins(auto="cuda", separation_fallback=oom, allin1_device="cpu"))
    work = warm_work(result, tmp_path)
    args = ["chart", str(root / "song.flac"), "--work", str(work), "--genre", "Test", "--takes", "4"]
    assert main([*args, "--out", str(tmp_path / "Sóng ♫"), "--events"]) == 0
    out, err = capsys.readouterr()
    events = events_in(err)
    report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
    order = ["decode", "separate", "drums", "bass", "sections", "guitar", "assemble", "preview"]
    assert events[0] == {"event": "plan", "stages": order}
    starts = [e for e in events if e["event"] == "stage_start"]
    ends = [e for e in events if e["event"] == "stage_end"]
    assert [(e["stage"], e["index"], e["count"]) for e in starts] == [(s, k, 8) for k, s in enumerate(order, 1)]
    assert [e["stage"] for e in ends] == order
    for e, s in zip(ends, report["stages"], strict=True):
        assert e == {"event": "stage_end", "stage": s["stage"], "seconds": s["seconds"], "cached": s["cached"],
                     "detail": s["detail"]}
    assert starts[0]["detail"] == "song.flac" and starts[5]["detail"].endswith("on cuda, the first alone first")
    kinds = [e["event"] if e["event"] not in ("stage_start", "stage_end") else f"{e['event']}:{e['stage']}"
             for e in events]
    takes = [e for e in events if e["event"] == "take"]
    assert [(e["index"], e["count"], e["seed"]) for e in takes] == [(1, 4, DEFAULT_SEED), (2, 4, 101), (3, 4, 202),
                                                                    (4, 4, 303)]
    g0, g1 = kinds.index("stage_start:guitar"), kinds.index("stage_end:guitar")
    assert [k for k in kinds[g0:g1] if k != "warning"] == ["stage_start:guitar"] + ["take"] * 4
    assert [{k: v for k, v in e.items() if k != "event"} for e in events if e["event"] == "fallback"] == \
        report["fallbacks"] and len(report["fallbacks"]) == 2
    assert [e["text"] for e in events if e["event"] == "warning"] == report["warnings"]
    assert kinds.index("fallback") < kinds.index("stage_end:separate")   # as it happens
    assert events[-1] == {"event": "result", "ok": True, "exit": 0, "folder": str(tmp_path / "Sóng ♫"),
                          "title": report["metadata"]["name"], "artist": report["metadata"]["artist"],
                          "work": str(work), "preview": str(work / "preview"), "stems": None, "earlier": None,
                          "summary": out.rstrip("\n")}
    assert EVENT not in out and "Sóng ♫" in out
    # the same run without --events (in a work folder of its own, as warm): no event line, and the same lines
    # otherwise, but for the times and the work folder's name
    monkeypatch.setattr(P, "Engines", standins(auto="cuda", separation_fallback=oom, allin1_device="cpu"))
    second = warm_work(result, tmp_path, "v")
    assert main([*args[:3], str(second), *args[4:], "--out", str(tmp_path / "Sóng ♫")]) == 0
    out2, err2 = capsys.readouterr()

    def untimed(text):
        return [re.sub(r"\d+\.\d s", "N s", x).replace(str(second), str(work)) for x in text.splitlines()]

    assert EVENT not in err2 and untimed(err2) == untimed("\n".join(x for x in err.splitlines()
                                                                    if not x.startswith(EVENT)))
    assert untimed(out2) == untimed(out)


def test_chart_events_when_the_first_take_moved_and_without_a_preview(charted, tmp_path, monkeypatch, capsys):
    root, result, _, _ = charted
    monkeypatch.setattr(P, "Engines", standins(auto="cuda", moved="cpu"))
    work = warm_work(result, tmp_path)
    assert main(["chart", str(root / "song.flac"), "--work", str(work), "--out", str(tmp_path / "S"), "--events",
                 "--instruments", "guitar", "--no-preview", "--takes", "4"]) == 0   # "Best chart"
    events = events_in(capsys.readouterr().err)
    assert events[0]["stages"] == ["decode", "separate", "sections", "guitar", "assemble"]
    assert [(e["index"], e["count"]) for e in events if e["event"] == "take"] == [(1, 4)]
    assert [e["stage"] for e in events if e["event"] == "fallback"] == ["guitar"]
    assert events[-1]["event"] == "result" and events[-1]["preview"] is None
    # "auto" on a machine with no GPU: a fallback only recorded, not warned about, is sent all the same
    monkeypatch.setattr(P, "Engines", standins())
    assert main(["chart", str(root / "song.flac"), "--work", str(warm_work(result, tmp_path, "v")), "--out",
                 str(tmp_path / "T"), "--events", "--instruments", "drums", "--no-preview"]) == 0
    events = events_in(capsys.readouterr().err)
    assert [e for e in events if e["event"] == "fallback"] == [
        {"event": "fallback", "stage": "device", "from": "cuda", "to": "cpu", "reason": D.NO_GPU}]
    assert not any(D.NO_GPU in e["text"] for e in events if e["event"] == "warning")


def test_chart_events_when_the_gate_fails(charted, tmp_path, monkeypatch, capsys):
    """A build the gate fails: the result says so (ok false, exit 1, the folder <out>.failed), and the command
    exits 1; the UI's job is `done` either way, so the page's verdict comes from this event alone."""
    root, result, _, _ = charted
    monkeypatch.setattr(P, "Engines", standins())
    real = assemble_module.verify_folder
    monkeypatch.setattr(assemble_module, "verify_folder", lambda *a, **k: real(*a, **k) + [
        assemble_module.GateIssue(None, None, "fake", "a gate error")])
    out = tmp_path / "Gate"
    assert main(["chart", str(root / "song.flac"), "--out", str(out), "--work", str(result.work), "--takes", "3",
                 "--genre", "Test", "--events"]) == 1
    printed, err = capsys.readouterr()
    last = events_in(err)[-1]
    assert {k: last[k] for k in ("event", "ok", "exit", "folder")} == {
        "event": "result", "ok": False, "exit": 1, "folder": str(tmp_path / "Gate.failed")}
    assert "gate: FAILED" in last["summary"] and last["summary"] == printed.rstrip("\n")


def test_chart_events_on_errors(charted, tmp_path, monkeypatch, capsys):
    """Before exit 2, 3 or 130, `error` with its kind and message, as the last event; never a result."""
    root, result, _, _ = charted
    song = str(root / "song.flac")
    work = ["--work", str(result.work)]
    cases = [(["--takes", "2"], standins(), 2, "input", "takes is 1, or 3 or more (takes are spliced by agreement, "
                                                         "and two cannot outvote each other), not 2"),
             ([], standins(bug="guitar", error=ToolError("autochart seed 1 failed (exit 1)")), 2, "tool",
              "autochart seed 1 failed (exit 1)"),
             ([], standins(bug="drums"), 3, "bug", "KeyError: 'a bug in drums'")]
    for extra, engines, code, kind, message in cases:
        monkeypatch.setattr(P, "Engines", engines)
        assert main(["chart", song, "--out", str(tmp_path / "E"), *work, "--events", *extra]) == code
        events = events_in(capsys.readouterr().err)
        assert events[-1] == {"event": "error", "kind": kind, "message": message}, events[-1]
        assert not any(e["event"] == "result" for e in events)
    assert main(["chart", str(tmp_path / "missing.mp3"), "--out", str(tmp_path / "E"), "--events"]) == 2
    error = events_in(capsys.readouterr().err)
    assert error[-1]["kind"] == "input" and "does not exist" in error[-1]["message"] and len(error) == 1

    def interrupted(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(P, "chart", interrupted)
    assert main(["chart", song, "--out", str(tmp_path / "E"), "--events"]) == 130
    assert events_in(capsys.readouterr().err) == [{"event": "error", "kind": "interrupted", "message": "interrupted"}]
    assert main(["chart", song, "--out", str(tmp_path / "E")]) == 130
    assert EVENT not in capsys.readouterr().err


OOM = ("[autochart] expert: engine job\n[autochart] FAILED: expert: engine failed (exit 1) transcription Non-zero "
       "status code returned while running MatMul node. Failed to allocate memory for requested buffer of size "
       "268435456")
# the driver's real last lines when it fails otherwise (ac_headless.cjs; seen by M5-05's skeptic with the real driver,
# engine and models): it exits 1 every time. The engine killed from outside (the OOM killer), the driver's wall-clock
# timeout, its stall kill and its token cap, then failures of the driver's own (the paths made up)
KILLED = "[autochart] expert: engine job\n[autochart] FAILED: expert: engine failed (exit null SIGKILL) transcription"
TIMEOUT = ("[autochart] expert: killing engine: wall-clock timeout 3600s\n"
           "[autochart] FAILED: expert: wall-clock timeout 3600s")
STALL = ("[autochart] expert: killing engine: no decoder progress for 900s\n"
         "[autochart] FAILED: expert: no decoder progress for 900s")
TOKENS = ("[autochart] expert: killing engine: token cap 8192 exceeded (8193)\n"
          "[autochart] FAILED: expert: token cap 8192 exceeded (8193)")
MODELS = "[autochart] FAILED: models missing under /opt/ac/models; run fetch_models.sh"
BEAT_MAP = "[autochart] FAILED: takes do not share one beat map (expert)"


class Autochart:
    """autochart's driver as autochart.generate runs it (its `run`): each seed's take as the stand-in guitar writes it,
    with the summary autochart writes; for the seed `fail`, by `how`, a run that ends as one short of GPU memory would
    (1: exit 1, onnxruntime's allocation error last, as in the skeptic's probe of the release candidate), one killed
    by a signal (-9, as the OOM killer would, with nothing on stderr), one that never ends ("timeout"), one that exits
    0 without writing its take (0), a bug in the driver ("bug", a KeyError), or the driver's exit 1 with that
    stderr (any other text: the driver's real lines, KILLED, TIMEOUT, ...). `fail` may also be several seeds,
    and `how` a dict {device: how}: those seeds fail so on those devices only, and succeed on the others. `stops`
    {seed: [s, ...]} cuts that seed's takes short as the engine's budget does (M5-02): its whole-song run (0) and
    then each piece of its continuation (k, its --out piece_<k>: the decode's tail, its start the decode's length
    less its own) chart the song's notes from their audio's start up to stops[k] (absolute seconds; past the list,
    to the end), and report nTokens 8192 when that is before the last note (-s: notes to s, under the budget: the
    engine found nothing more). `piece`: the piece of the `fail` seeds
    that fails (by `how`) instead of their whole-song run. `ran`: the seeds it ran; `on`: the (seed, device) of
    each run; `pieces`: the (seed, device, k) of each run."""

    def __init__(self, fail: int | tuple[int, ...] | None = None, how: int | str | dict = 1,
                 stops: dict[int, list[float]] | None = None, piece: int = 0):
        self.fail = () if fail is None else (fail,) if isinstance(fail, int) else tuple(fail)
        self.how, self.ran, self.on, self.pieces = how, [], [], []
        self.stops, self.piece = stops or {}, piece

    def __call__(self, cmd, env, cwd, capture_output, text, timeout):
        import soundfile as sf
        seed, device = int(env["AC_SEED"]), env["AC_DEVICE"]
        out = Path(cmd[cmd.index("--out") + 1])
        k = int(out.name.split("_")[1]) if out.name.startswith("piece_") else 0
        self.ran.append(seed)
        self.on.append((seed, device))
        self.pieces.append((seed, device, k))
        how = self.how.get(device) if isinstance(self.how, dict) else self.how
        if seed in self.fail and how is not None and k == self.piece:
            if how == "timeout":
                raise subprocess.TimeoutExpired(cmd, timeout)
            if how == "bug":
                raise KeyError("a bug in the driver")
            if isinstance(how, str):
                return subprocess.CompletedProcess(cmd, 1, "", how + "\n")
            return subprocess.CompletedProcess(cmd, how, "", OOM + "\n" if how > 0 else "")
        folder, audio = Path(cmd[cmd.index("--out") + 1]), Path(cmd[cmd.index("--audio") + 1])
        miss = 0 if seed == DEFAULT_SEED else seed // 101   # as the stand-in guitar: each later take misses a note
        info = sf.info(str(audio))
        start = round(DURATION - info.frames / info.samplerate, 6)
        stops = self.stops.get(seed) or []
        stop = stops[k] if k < len(stops) else None
        notes = [(t, lane) for j, (t, lane) in enumerate(guitar_times())
                 if j != 40 * miss and t >= start - 1e-9 and (stop is None or t <= abs(stop) + 1e-9)]
        _write(folder / "notes.chart", Track("Expert", "Single", [FretNote(tick(t - start), (lane,))
                                                                   for t, lane in notes]))
        cut = stop is not None and 0 < stop < guitar_times()[-1][0]   # a stop below 0: its notes end there, uncut
        (folder / "autochart_run").mkdir(parents=True, exist_ok=True)
        (folder / "autochart_run" / "summary.json").write_text(json.dumps({
            "inputSha256": AC.sha256(audio), "seed": seed, "difficulties": ["expert"],
            "temperature": float(env["AC_TEMPERATURE"]), "topP": float(env["AC_TOP_P"]), "maxTokens": 8192,
            "runs": [{"status": "completed", "devices": {"demucs": env["AC_DEVICE"], "transcriber": env["AC_DEVICE"]},
                      # the engine's features made by the first take, reused by the others (its own cache)
                      "cachedStages": [] if seed == DEFAULT_SEED else ["demucs", "timing"],
                      **({"nTokens": 8192 if cut else 3000, "nBeats": 200} if self.stops else {})}]}),
            encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def real_guitar(root: Path, tmp_path: Path, monkeypatch, capsys):
    """`songcharter chart --instruments guitar --events` of the charted song with the real Engines.guitar and
    autochart.generate and the stand-in driver: chart_it(work, fail, *flags, auto=, how=, stops=, piece=) runs it
    with Autochart(fail, how, stops, piece) and returns (exit code, the last event, pipeline.json, the seeds the
    driver ran, the take events' (index, count)); `driver` keeps that run's driver ("run"), its stderr ("err"), its
    events ("events") and the guitar stage's calls ("calls": (seeds, device) each). `devices=False`: the takes
    report no devices, as a summary without them."""
    driver, runs = {}, iter(range(99))
    generate = AC.generate
    ac = tmp_path / "ac"
    monkeypatch.setattr(AC, "find_install", lambda *a, **k: AC.Install("node", ac / "ac_headless.cjs", ac / "src",
                                                                       ac / "models"))
    monkeypatch.setattr(AC, "generate", lambda *a, **k: generate(*a, **k, run=driver["run"]))

    def chart_it(work, fail=None, *extra, auto="cuda", how=1, devices=True, stops=None, piece=0):
        driver["run"], driver["calls"] = Autochart(fail, how, stops, piece), []

        class Real(standins(auto=auto)):
            def guitar(self, audio, out, seeds, device, *a, **k):
                driver["calls"].append((tuple(seeds), device))
                runs = Engines.guitar(self, audio, out, seeds, device, *a, **k)
                return runs if devices else [Run(r.path, r.cached, {**r.info, "devices": None}) for r in runs]

        monkeypatch.setattr(P, "Engines", Real)
        if auto == "cuda" and "--takes" not in extra and "--device" not in extra:
            extra = ("--takes", "4", *extra)   # "Best chart": the CUDA default until 2026-11-09, now 1 take
        code = main(["chart", str(root / "song.flac"), "--out", str(tmp_path / f"Out{next(runs)}"), "--work",
                     str(work), "--instruments", "guitar", "--events", *extra])
        driver["err"] = capsys.readouterr().err
        events = driver["events"] = events_in(driver["err"])
        report = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
        takes = [(e["index"], e["count"]) for e in events if e["event"] == "take"]
        return code, events[-1], report, driver["run"].ran, takes

    return chart_it, driver


def test_a_guitar_take_that_fails_on_cuda_says_what_to_do(charted, tmp_path, monkeypatch, capsys):
    """The advisor's finding 1 on the release candidate: autochart failing in a take on CUDA (the real Engines.guitar
    and autochart.generate, a stand-in driver) with the CPU retry off (--no-cpu-retry: v0.1's behaviour) ends the
    chart with exit 2 and an error that leads with what to try, in the page's words, then autochart's own lines;
    nothing is recorded as a fallback. What it says holds: after take 2 of 4 failed, Guitar takes 1 runs no take (the
    first finished) and the same chart again runs only the takes left; after take 1 failed, Device CPU charts the
    guitar on the CPU. With one take asked for, it does not suggest one. On the CPU a failing take keeps autochart's
    message alone, as before, with the retry on. The review's F1 and F5, with the retry on (none of them is retried):
    an engine killed by a signal (SIGKILL: WSL's memory limit) says it was stopped, for memory, without the GPU advice;
    a timeout and an exit 0 with no take keep autochart's message; a bug on CUDA is still a bug (exit 3, its
    traceback)."""
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)

    advice = ("Close programs that use the GPU (games, Clone Hero, video) and chart it again, or set Guitar takes to 1 "
              "(it uses the first take if that one finished). If it fails again, set Device to CPU.")
    first = f"autochart seed {DEFAULT_SEED} failed (exit 1):\n{OOM}"
    a, b = warm_work(result, tmp_path, "a"), warm_work(result, tmp_path, "b")
    code, last, report, ran, takes = chart_it(a, 101, "--no-cpu-retry")
    message = f"The guitar's GPU run failed in take 2 of 4; the takes that finished are kept. {advice}\n\n" \
              f"autochart seed 101 failed (exit 1):\n{OOM}"
    assert (code, ran, takes) == (2, [DEFAULT_SEED, 101], [(1, 4), (2, 4)])
    assert last == {"event": "error", "kind": "gpu", "message": message}   # Device CPU is still to try
    assert report["error"] == f"GpuError: {message}" and report["fallbacks"] == []
    assert report["options"]["cpu_retry"] is False   # the flag reaches Options
    code, last, report, ran, takes = chart_it(a, None, "--takes", "1")
    assert (code, ran, last["event"], last["ok"]) == (0, [], "result", True)
    code, last, report, ran, takes = chart_it(a)
    assert (code, ran, takes, report["fallbacks"]) == (0, [101, 202, 303], [(2, 4), (3, 4), (4, 4)], [])
    # take 1 fails: no take finished to keep; Device CPU makes it again on the CPU
    code, last, report, ran, takes = chart_it(b, DEFAULT_SEED, "--no-cpu-retry")
    assert (code, ran, report["fallbacks"]) == (2, [DEFAULT_SEED], [])
    assert last["message"] == f"The guitar's GPU run failed in take 1 of 4. {advice}\n\n{first}"
    code, last, report, ran, takes = chart_it(b, None, "--device", "cpu")
    assert (code, ran, last["ok"]) == (0, [DEFAULT_SEED], True)
    # one take asked for on CUDA (the CPU's take is not reused there): no "set Guitar takes to 1"
    code, last, report, ran, takes = chart_it(b, DEFAULT_SEED, "--takes", "1", "--no-cpu-retry")
    assert (code, ran) == (2, [DEFAULT_SEED])
    assert last["message"] == ("The guitar's GPU run failed in take 1 of 1. Close programs that use the GPU (games, "
                               "Clone Hero, video) and chart it again. If it fails again, set Device to CPU.\n\n"
                               + first)
    # on the CPU: autochart's message, unchanged, and no guitar fallback (take 1 runs again: its CUDA run just failed)
    code, last, report, ran, takes = chart_it(b, 101, "--takes", "3", auto="cpu")
    assert (code, ran, takes) == (2, [DEFAULT_SEED, 101], [(1, 3), (2, 3)]) and report["options"]["cpu_retry"]
    assert last == {"event": "error", "kind": "tool", "message": f"autochart seed 101 failed (exit 1):\n{OOM}"}
    assert [f["stage"] for f in report["fallbacks"]] == ["device"]   # "auto" took the CPU: no GPU here
    # the engine killed by a signal (the OOM killer at WSL's memory limit): stopped, for memory, not the GPU
    c = warm_work(result, tmp_path, "c")
    code, last, report, ran, takes = chart_it(c, 101, how=-9)
    assert (code, driver["run"].on, report["fallbacks"]) == (2, [(DEFAULT_SEED, "cuda"), (101, "cuda")], [])
    assert last == {"event": "error", "kind": "tool", "message": (
        "The guitar's run was stopped in take 2 of 4 (signal 9, SIGKILL), which usually means WSL ran out of memory; "
        "the takes that finished are kept. Close other programs (browsers, games, Clone Hero) and chart it again, or "
        "set Guitar takes to 1 (it uses the first take if that one finished).\n\n"
        "autochart seed 101 failed (exit -9):\n")}
    # a timeout, and an exit 0 with no take: autochart's message alone, as before
    code, last, report, ran, takes = chart_it(c, 101, how="timeout")
    assert (code, ran, last["kind"], report["fallbacks"]) == (2, [101], "tool", [])
    assert last["message"] == f"autochart seed 101 did not finish within {3600 + 600} s"
    code, last, report, ran, takes = chart_it(c, 101, how=0)
    assert (code, ran, last["message"]) == (2, [101], "autochart seed 101 failed (exit 0):\n")
    assert report["fallbacks"] == []
    # a bug on CUDA is a bug: exit 3 with its traceback, no advice
    code, last, report, ran, takes = chart_it(c, 101, how="bug")
    assert (code, ran) == (3, [101]) and last == {"event": "error", "kind": "bug",
                                                  "message": "KeyError: 'a bug in the driver'"}
    assert "Traceback" in driver["err"] and "GPU" not in driver["err"]


def test_a_guitar_take_that_fails_on_cuda_is_run_again_on_the_cpu(charted, tmp_path, monkeypatch, capsys):
    """M5-05: a take whose engine fails inside on CUDA (exit 1, onnxruntime's allocation error) is run again on the
    CPU into the same folder, once a chart. Each take is a call of its own: take 3 on CUDA, then on the CPU, and take
    4 back on CUDA; the move is a fallback with its warning, quoting the engine's error line (at most 120
    characters); pipeline.json's takes gives each take's device and the seed retried; the take events give take 3
    of 4 twice, the second with device cpu; the chart finishes with 4 takes. A later chart on CUDA does not reuse
    the CPU's take: it runs that take on CUDA again. A second CUDA failure in the same chart ends it with
    gpu_failed's advice and that one take was run again already; a retry that fails says so, naming the CPU (killed
    by a signal: the CPU's run was stopped; a timeout: autochart's message). The first take of the CUDA default run
    again on the CPU is used alone, with a warning in the page's words that says so, and is not recorded twice; with
    takes asked for, the others still run on CUDA. The song folder's report.json says how many takes were planned
    and made, on which device, and every fallback, with no path or reason (v0.5.0's advisor, finding 2), so a chart
    of one CPU take can be told from a good one once the work folder is gone."""
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)

    def guitar_warnings(report):
        return [w for w in report["warnings"] if w.startswith(("guitar", "The GPU"))]

    def in_folder(report):   # the song folder's report.json, its record of the run
        record = json.loads((Path(report["assemble"]["folder"]) / "report.json").read_text(encoding="utf-8"))
        text = json.dumps(record["pipeline"])
        assert "/" not in text and "\\" not in text and "seed_" not in text, text   # no path, no reason
        # M8-14's recorded configuration (tests/test_seed.py): the seed, each take's seed and the engines
        rec = {k: v for k, v in record["pipeline"].items() if k not in ("song", "seed", "engines")}
        rec["takes"] = {k: v for k, v in rec["takes"].items() if k != "seeds"}
        assert record["pipeline"]["seed"] == 0 and record["pipeline"]["takes"]["seeds"] == report["takes"]["seeds"]
        assert list(record["pipeline"]["engines"]) == ["separation", "sections", "guitar"]
        return rec

    def run_record(planned, made, devices, retries, fallbacks, asked=4):   # chart_it's "Best chart" (--takes 4)
        # the gate advisor's 6: the threads asked for (none), and each take's engine stages and its cached stages
        return {"asked": {"instruments": ["guitar"], "solos": "labels"},   # what the other engine is asked for too
                "threads": None, "device": {"asked": "auto", "chosen": "cuda"},
                "takes": {"asked": asked, "planned": planned, "made": made, "devices": devices, "cpu_retries": retries,
                          "stage_devices": [{"demucs": d, "transcriber": d} for d in devices],
                          "cached_stages": [[]] + [["demucs", "timing"]] * (len(devices) - 1)},
                "fallbacks": [{"stage": "guitar", "from": "cuda", "to": "cpu"}] * fallbacks}

    def take_events():
        return [(e["index"], e["count"], e["seed"], e.get("device")) for e in driver["events"] if e["event"] == "take"]

    line = ("[autochart] FAILED: expert: engine failed (exit 1) transcription Non-zero status code returned while "
            "running MatMul n...")
    assert len(line) == 120 and P.engine_line(ToolError(f"autochart seed 202 failed (exit 1):\n{OOM}")) == line
    retry = {"stage": "guitar", "from": "cuda", "to": "cpu",
             "reason": f"take seed_202: the CUDA run failed ({line}); run again on the CPU"}
    warning = f"guitar take seed 202: the GPU run failed ({line}): run again on the CPU, about one transcription's time"
    a = warm_work(result, tmp_path, "a")
    code, last, report, ran, takes = chart_it(a, 202, how={"cuda": 1})
    assert (code, last["event"], last["ok"]) == (0, "result", True), driver["err"]
    assert driver["calls"] == [((DEFAULT_SEED,), "cuda"), ((101,), "cuda"), ((202,), "cuda"), ((202,), "cpu"),
                               ((303,), "cuda")]
    assert driver["run"].on == [(s, d) for (s,), d in driver["calls"]]
    assert report["fallbacks"] == [retry] and guitar_warnings(report) == [warning]
    assert take_events() == [(1, 4, DEFAULT_SEED, None), (2, 4, 101, None), (3, 4, 202, None), (3, 4, 202, "cpu"),
                             (4, 4, 303, None)]
    kinds = [(e["event"], e.get("device")) for e in driver["events"]]
    assert kinds.index(("fallback", None)) < kinds.index(("take", "cpu"))   # the banner before the CPU's take
    chosen = report["takes"]
    assert (chosen["takes"], chosen["seeds"], chosen["transcriber_moved_to"]) == (4, [DEFAULT_SEED, 101, 202, 303],
                                                                                  None)
    assert (chosen["devices"], chosen["cpu_retries"]) == (["cuda", "cuda", "cpu", "cuda"], [202])
    assert in_folder(report) == run_record(4, 4, ["cuda", "cuda", "cpu", "cuda"], [202], 1)
    part = json.loads((a / "assemble.json").read_text(encoding="utf-8"))["parts"][0]
    assert part["takes"] == [str(a / "guitar" / f"seed_{s}" / "notes.chart") for s in (101, 202, 303)]
    guitar = next(s for s in report["stages"] if s["stage"] == "guitar")
    assert guitar["detail"].startswith("4 takes") and report["options"]["cpu_retry"] is True
    # the next chart on CUDA: the CPU's take is not reused (autochart's device rule), so it runs on CUDA again
    code, last, report, ran, takes = chart_it(a)
    assert (code, driver["run"].on, takes, report["fallbacks"]) == (0, [(202, "cuda")], [(3, 4)], [])
    assert (report["takes"]["devices"], report["takes"]["cpu_retries"]) == (["cuda"] * 4, [])
    assert in_folder(report) == run_record(4, 4, ["cuda"] * 4, [], 0)   # a good chart says so too
    # a second CUDA failure in the same chart: not retried, gpu_failed's advice and the retry already spent
    b = warm_work(result, tmp_path, "b")
    code, last, report, ran, takes = chart_it(b, (202, 303), how={"cuda": 1})
    assert (code, driver["run"].on[2:]) == (2, [(202, "cuda"), (202, "cpu"), (303, "cuda")])
    assert last == {"event": "error", "kind": "gpu", "message": (
        "The guitar's GPU run failed in take 4 of 4 (one take was already run again on the CPU); the takes that "
        "finished are kept. Close programs that use the GPU (games, Clone Hero, video) and chart it again, or set "
        "Guitar takes to 1 (it uses the first take if that one finished). If it fails again, set Device to CPU.\n\n"
        f"autochart seed 303 failed (exit 1):\n{OOM}")}
    assert report["fallbacks"] == [retry]
    # the retry fails too: through take_failed, the CPU named
    c = warm_work(result, tmp_path, "c")
    code, last, report, ran, takes = chart_it(c, 202)
    assert (code, driver["run"].on[2:], takes[2:]) == (2, [(202, "cuda"), (202, "cpu")], [(3, 4), (3, 4)])
    assert last == {"event": "error", "kind": "tool", "message": (
        "The guitar's run failed in take 3 of 4 on the GPU and again on the CPU; the takes that finished are kept. "
        "Close programs that use the GPU (games, Clone Hero, video) and chart it again, or set Guitar takes to 1 (it "
        f"uses the first take if that one finished).\n\nautochart seed 202 failed (exit 1):\n{OOM}")}
    assert report["fallbacks"] == [retry]
    code, last, report, ran, takes = chart_it(c, 202, how={"cuda": 1, "cpu": -9})
    assert (code, driver["run"].on) == (2, [(202, "cuda"), (202, "cpu")])
    assert last["message"] == (
        "The guitar's CPU run was stopped in take 3 of 4 (signal 9, SIGKILL), which usually means WSL ran out of "
        "memory; the takes that finished are kept. Close other programs (browsers, games, Clone Hero) and chart it "
        "again, or set Guitar takes to 1 (it uses the first take if that one finished).\n\n"
        "autochart seed 202 failed (exit -9):\n")
    code, last, report, ran, takes = chart_it(c, 202, how={"cuda": 1, "cpu": "timeout"})
    assert (code, ran, last["message"]) == (2, [202, 202], f"autochart seed 202 did not finish within {3600 + 600} s")
    # the first take of the CUDA default run again on the CPU: the probe keeps it alone, saying why
    d = warm_work(result, tmp_path, "d")
    code, last, report, ran, takes = chart_it(d, DEFAULT_SEED, how={"cuda": 1})
    assert (code, last["ok"], driver["calls"]) == (0, True, [((DEFAULT_SEED,), "cuda"), ((DEFAULT_SEED,), "cpu")])
    first = f"take seed_{DEFAULT_SEED}: the CUDA run failed ({line}); run again on the CPU"
    assert report["fallbacks"] == [{**retry, "reason": first}]
    assert guitar_warnings(report) == [warning.replace("seed 202", f"seed {DEFAULT_SEED}"),
                                       "The GPU failed on the guitar's first take (most likely out of memory: a game, "
                                       "Clone Hero or a video can take it), so this chart has 1 take, made on the "
                                       "CPU, instead of 4. Chart the song again later, with those closed, for the "
                                       "best result."]
    assert take_events() == [(1, 4, DEFAULT_SEED, None), (1, 4, DEFAULT_SEED, "cpu")]
    chosen = report["takes"]
    assert (chosen["takes"], chosen["seeds"], chosen["transcriber_moved_to"]) == (1, [DEFAULT_SEED], "cpu")
    assert (chosen["devices"], chosen["cpu_retries"]) == (["cpu"], [DEFAULT_SEED])
    assert chosen["why"].endswith("; but the first take was run again on the CPU (its GPU run failed), so that take "
                                  "alone")
    assert "takes" not in json.loads((d / "assemble.json").read_text(encoding="utf-8"))["parts"][0]
    assert in_folder(report) == run_record(4, 1, ["cpu"], [DEFAULT_SEED], 1)   # one CPU take of the 4 planned
    # the same when the CPU's take reports no devices (taken as on CUDA otherwise): it was run again on the CPU
    code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, "d2"), DEFAULT_SEED, how={"cuda": 1},
                                              devices=False)
    assert (code, driver["run"].on) == (0, [(DEFAULT_SEED, "cuda"), (DEFAULT_SEED, "cpu")])
    assert (report["takes"]["takes"], report["takes"]["devices"], report["takes"]["transcriber_moved_to"]) == \
        (1, [None], "cpu")
    # since 2026-11-09 (1 take by default; "Best chart" asks for 4) takes asked for on CUDA run the first alone first
    # too, so after it was run again on the CPU it is used alone, as the CUDA default's was (break: the probe only for
    # takes=None: the takes after it go on, on CUDA, with the one retry spent)
    e = warm_work(result, tmp_path, "e")
    code, last, report, ran, takes = chart_it(e, DEFAULT_SEED, "--takes", "3", how={"cuda": 1})
    assert (code, driver["run"].on) == (0, [(DEFAULT_SEED, "cuda"), (DEFAULT_SEED, "cpu")])
    assert (report["takes"]["takes"], report["takes"]["devices"], report["takes"]["cpu_retries"]) == \
        (1, ["cpu"], [DEFAULT_SEED])
    assert report["fallbacks"] == [{**retry, "reason": first}]


def test_the_drivers_failed_line_says_what_failed(charted, tmp_path, monkeypatch, capsys):
    """M5-05's review F1: the driver exits 1 whatever failed, so its FAILED line decides (pipeline.failure): only
    "engine failed (exit <int>)" is a GPU failure, run again on the CPU; the engine killed by a signal ("exit null
    SIGKILL": the OOM killer) is stopped's, for memory; the driver's own kills (wall-clock timeout, no decoder
    progress, token cap) and failures (models missing, no shared beat map) are not the GPU's: its own line is the
    reason, and neither is run again. With no FAILED line the exit code decides, as in v0.1. On the CPU, a take run
    again there that fails so says the same, the CPU's run named."""
    exit1 = "autochart seed 202 failed (exit {}):\n{}"
    for tail, code, want in ((OOM, 1, ("engine", 0)), (KILLED, 1, ("signal", 9)), (TIMEOUT, 1, ("driver", 0)),
                             (STALL, 1, ("driver", 0)), (TOKENS, 1, ("driver", 0)), (MODELS, 1, ("driver", 0)),
                             (BEAT_MAP, 1, ("driver", 0)),
                             (KILLED.replace("SIGKILL", "SIGNOPE"), 1, ("driver", 0)),   # not a signal Python knows
                             ("[autochart] expert: engine job", 1, ("engine", 0)),    # no FAILED line: the exit code
                             ("", -9, ("signal", 9)), ("", 0, ("", 0))):
        assert P.failure(ToolError(exit1.format(code, tail)))[:2] == want, tail
    assert P.failure(ToolError(exit1.format(1, TIMEOUT)))[2] == "expert: wall-clock timeout 3600s"
    assert P.failure(ToolError("autochart seed 202 did not finish within 4200 s")) == ("", 0, "")
    assert str(P.driver_failed(2, 4, "x" * 200, ToolError("e"))).startswith(f"The guitar's run failed in take 2 of 4 "
                                                                        f"({'x' * 117}...);")   # at most 120 quoted
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)
    kept = "; the takes that finished are kept"
    one = ", or set Guitar takes to 1 (it uses the first take if that one finished)"
    work = warm_work(result, tmp_path, "w")
    # on CUDA: none of them is run again on the CPU, and none is called the GPU's
    for tail, lead in ((KILLED, "The guitar's run was stopped in take 3 of 4 (signal 9, SIGKILL), which usually means "
                                f"WSL ran out of memory{kept}. Close other programs (browsers, games, Clone Hero) and "
                                f"chart it again{one}."),
                       (TIMEOUT, f"The guitar's run failed in take 3 of 4 (expert: wall-clock timeout 3600s){kept}."),
                       (STALL, f"The guitar's run failed in take 3 of 4 (expert: no decoder progress for 900s){kept}."),
                       (TOKENS, "The guitar's run failed in take 3 of 4 (expert: token cap 8192 exceeded "
                                f"(8193)){kept}."),
                       (MODELS, "The guitar's run failed in take 3 of 4 (models missing under /opt/ac/models; run "
                                f"fetch_models.sh){kept}."),
                       (BEAT_MAP, "The guitar's run failed in take 3 of 4 (takes do not share one beat map "
                                  f"(expert)){kept}.")):
        code, last, report, ran, takes = chart_it(work, 202, how={"cuda": tail})
        assert (code, driver["run"].on[-1], report["fallbacks"]) == (2, (202, "cuda"), []), tail
        assert last == {"event": "error", "kind": "tool", "message": f"{lead}\n\n{exit1.format(1, tail)}"}, tail
        assert "GPU" not in last["message"]
    # run again on the CPU after a GPU failure, and failing there: the CPU's run named
    for tail, lead in ((KILLED, "The guitar's CPU run was stopped in take 3 of 4 (signal 9, SIGKILL), which usually "
                                f"means WSL ran out of memory{kept}. Close other programs (browsers, games, Clone "
                                f"Hero) and chart it again{one}."),
                       (TIMEOUT, "The guitar's CPU run failed in take 3 of 4 (expert: wall-clock timeout "
                                 f"3600s){kept}."),
                       (MODELS, "The guitar's CPU run failed in take 3 of 4 (models missing under /opt/ac/models; run "
                                f"fetch_models.sh){kept}.")):
        code, last, report, ran, takes = chart_it(work, 202, how={"cuda": 1, "cpu": tail})
        assert (code, driver["run"].on) == (2, [(202, "cuda"), (202, "cpu")]), tail
        assert last["message"] == f"{lead}\n\n{exit1.format(1, tail)}", tail
        assert [f["to"] for f in report["fallbacks"]] == ["cpu"]
    # an engine failure with no FAILED line quoted: the exit code, as in v0.1: run again on the CPU
    code, last, report, ran, takes = chart_it(work, 202, how={"cuda": "[autochart] expert: engine job"})
    assert (code, driver["run"].on) == (0, [(202, "cuda"), (202, "cpu"), (303, "cuda")])


def test_a_guitar_take_cut_short_is_warned_about_and_recorded(charted, tmp_path, monkeypatch, capsys):
    """M5-02: a take the engine's budget cut short at 38 s of the 64-s song, continued in one piece to its last note
    at 60.75 s: the budget's warning, a log line for the piece, pipeline.json's takes with each take's cut_short,
    pieces and last_note_s, and the whole guitar in the chart. A take under the budget: none of it."""
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)
    a = warm_work(result, tmp_path, "a")
    code, last, report, ran, takes = chart_it(a, auto="cpu", stops={DEFAULT_SEED: [38.0]})
    assert (code, last["ok"], driver["run"].pieces) == (0, True, [(DEFAULT_SEED, "cpu", 0), (DEFAULT_SEED, "cpu", 1)])
    warning = (f"guitar take seed {DEFAULT_SEED}: the engine's budget ran out at 0:38 of 1:04 (8192 tokens); the rest "
               "was transcribed in 1 more piece, to 1:00")
    assert [w for w in report["warnings"] if w.startswith("guitar")] == [warning]
    assert f"songcharter: warning: {warning}" in driver["err"]
    assert re.search(rf"(?m)^guitar take seed {DEFAULT_SEED}: piece 1 of 1: audio from 0:29, kept from 0:37, last "
                     r"note at 1:00 \(3000 tokens, 200 beats, \d+ s\)$", driver["err"])
    chosen = report["takes"]
    assert (chosen["cut_short"], chosen["pieces"], chosen["last_note_s"]) == (["tokens"], [1], [60.75])
    guitar = next(s for s in report["stages"] if s["stage"] == "guitar")
    assert guitar["onsets"] == len(guitar_times()) - 1   # the whole guitar, stitched (the stand-in's lacks its first)
    assert (a / "guitar" / f"seed_{DEFAULT_SEED}" / AC.CUT / "notes.chart").is_file()
    # the next chart reuses the stitched take, and warns again
    code, last, report, ran, takes = chart_it(a, auto="cpu", stops={DEFAULT_SEED: [38.0]})
    assert (code, ran, [w for w in report["warnings"] if w.startswith("guitar")]) == (0, [], [warning])
    # under the budget: nothing of the above
    b = warm_work(result, tmp_path, "b")
    code, last, report, ran, takes = chart_it(b, auto="cpu", stops={DEFAULT_SEED: []})
    assert (code, ran, report["warnings"]) == (0, [DEFAULT_SEED], [w for w in report["warnings"]
                                                                   if not w.startswith("guitar")])
    chosen = report["takes"]
    assert (chosen["cut_short"], chosen["pieces"], chosen["last_note_s"]) == ([None], [0], [None])
    assert "piece 1" not in driver["err"]
    assert next(s for s in report["stages"] if s["stage"] == "guitar")["onsets"] == len(guitar_times()) - 1


def test_a_continuation_that_stops_short_says_where_the_guitar_ends(charted, tmp_path, monkeypatch, capsys):
    """M5-02: a piece cut short again 15 s on ends the continuation (the 20-s rule) at 45 s while the guitar stem
    plays to about 61 s: "the guitar ends at 0:45". Not when the stitched take ends within 10 s of the stem's end,
    nor when the last piece ran to the end of the song (in two pieces), nor when it was not cut short but found
    nothing after 40 s (the engine's own end of the guitar)."""
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)
    assert P.playing_until(next((result.work / "stems").rglob("guitar.wav"))) == pytest.approx(60.9, abs=0.15)
    ends = (f"guitar take seed {DEFAULT_SEED}: the guitar ends at 0:45 (the engine found nothing after that): check "
            "the end of the chart")
    code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, "a"), auto="cpu",
                                              stops={DEFAULT_SEED: [30.0, 45.0]})
    guitar = [w for w in report["warnings"] if w.startswith("guitar")]
    assert (code, len(ran), guitar[1:]) == (0, 2, [ends])
    assert guitar[0].endswith("(8192 tokens); the rest was transcribed in 1 more piece, to 0:45")
    assert report["takes"]["last_note_s"] == [45.0]
    for stops in ([30.0, -40.0], [45.0, 55.0], [30.0, 55.0]):   # not cut short; stalled 6 s before the stem stops;
                                                                    # or on to the end in 2 pieces
        code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, f"b{stops}"), auto="cpu",
                                                  stops={DEFAULT_SEED: stops})
        guitar = [w for w in report["warnings"] if w.startswith("guitar")]
        assert (code, len(guitar)) == (0, 1) and "the guitar ends" not in driver["err"], stops
    assert report["takes"]["pieces"] == [2] and guitar[0].endswith("in 2 more pieces, to 1:00")


def test_where_a_stem_stops_playing(tmp_path):
    """playing_until: the end of the last 0.1-s frame within 15 dB of the stem's P95 level (preview's playing): a
    loud part to 30 s, then 30 dB down to 50 s, then silence, plays until 30 s; a silent stem or none, None."""
    rate = 8000
    t = np.arange(60 * rate) / rate
    y = np.sin(2 * np.pi * 220 * t) * np.where(t < 30, 1.0, np.where(t < 50, 10 ** (-30 / 20), 0.0))
    A.write_wav(np.stack([y, y]).astype(np.float32), tmp_path / "guitar.wav", rate)
    assert P.playing_until(tmp_path / "guitar.wav") == pytest.approx(30.0)
    A.write_wav(np.zeros((2, rate), dtype=np.float32), tmp_path / "silent.wav", rate)
    assert P.playing_until(tmp_path / "silent.wav") is None and P.playing_until(tmp_path / "none.wav") is None


def test_the_guitar_ends_at_warning_follows_how_the_continuation_ended():
    """stitch_lines: "the guitar ends at" when the loop stopped short, on the 20-s rule ("stalled") or with the
    sixth piece still cut short ("max_pieces"), and the last note is 10 s or more before the stem stops playing;
    never when the last piece ran to the end, and the stem is read only when it matters."""
    info = {"runs": [{"nTokens": 8193, "nBeats": 900}], "stitch": {
        "cut_short": "tokens", "cut_at_s": 100.0, "last_note_s": 230.0, "pieces": [
            {"start_s": 91.0 + 21 * k, "keep_from_s": 99.0 + 21 * k, "last_note_s": 121.0 + 21 * k, "nTokens": 8193,
             "nBeats": 500, "seconds": 60.0, "cut_short": "tokens"} for k in range(6)]}}
    asked = []

    def playing():
        asked.append(1)
        return 280.0

    ends = "guitar take seed 7: the guitar ends at 3:50 (the engine found nothing after that): check the end of the chart"
    for ended, warned in (("max_pieces", True), ("stalled", True), ("end", False)):
        info["stitch"]["ended"] = ended
        lines, told = P.stitch_lines(7, info, 300.0, playing)
        assert len(lines) == 6 and told[0] == ("guitar take seed 7: the engine's budget ran out at 1:40 of 5:00 (8193 "
                                               "tokens); the rest was transcribed in 6 more pieces, to 3:50"), ended
        assert (ends in told) == warned, ended
    assert len(asked) == 2
    info["stitch"]["ended"] = "max_pieces"
    assert len(P.stitch_lines(7, info, 300.0, lambda: 239.0)[1]) == 1   # within 10 s of the stem's end


def test_a_piece_that_fails_on_cuda_takes_the_charts_cpu_retry(charted, tmp_path, monkeypatch, capsys):
    """M5-02 with M5-05: a piece of a continued take whose engine fails inside on CUDA ("engine failed (exit 1)")
    gets the chart's one CPU retry: the take runs again on the CPU, whole and continued; that spends CPU_RETRIES, so
    a later take failing on CUDA is not run again. A piece killed (SIGKILL), timed out, or failing in the driver is
    raised as M5-05 says, never run again."""
    root, result, _, _ = charted
    chart_it, driver = real_guitar(root, tmp_path, monkeypatch, capsys)
    cut = {DEFAULT_SEED: [38.0], 101: [38.0], 202: [38.0]}
    code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, "a"), DEFAULT_SEED, "--takes", "1",
                                              how={"cuda": 1}, stops=cut, piece=1)
    assert (code, last["ok"]) == (0, True), driver["err"]
    assert driver["run"].pieces == [(DEFAULT_SEED, "cuda", 0), (DEFAULT_SEED, "cuda", 1), (DEFAULT_SEED, "cpu", 0),
                                    (DEFAULT_SEED, "cpu", 1)]
    line = P.engine_line(ToolError(f"autochart seed {DEFAULT_SEED} failed (exit 1) in piece 1:\n{OOM}"))
    assert report["fallbacks"] == [{"stage": "guitar", "from": "cuda", "to": "cpu", "reason": (
        f"take seed_{DEFAULT_SEED}: the CUDA run failed ({line}); run again on the CPU")}]
    chosen = report["takes"]
    assert (chosen["cpu_retries"], chosen["devices"], chosen["pieces"]) == ([DEFAULT_SEED], ["cpu"], [1])
    # the retry spent: seed 101's piece fails on CUDA and is run again on the CPU; seed 202's then is not
    code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, "b"), (101, 202), "--takes", "3",
                                              how={"cuda": 1}, stops=cut, piece=1)
    assert (code, driver["run"].pieces[-3:]) == (2, [(101, "cpu", 1), (202, "cuda", 0), (202, "cuda", 1)])
    assert last["message"].startswith("The guitar's GPU run failed in take 3 of 3 (one take was already run again "
                                      "on the CPU); the takes that finished are kept.")
    assert last["message"].endswith(f"autochart seed 202 failed (exit 1) in piece 1 (its audio from 0:29):\n{OOM}")
    # killed, timed out, or the driver's own failure: raised as M5-05 says, no CPU run
    for how, lead in ((KILLED, "The guitar's run was stopped in take 1 of 1 (signal 9, SIGKILL), which usually means "
                               "WSL ran out of memory."),
                      (TOKENS, "The guitar's run failed in take 1 of 1 (expert: token cap 8192 exceeded (8193))."),
                      ("timeout", f"autochart seed {DEFAULT_SEED} did not finish within 4200 s in piece 1 (its "
                                  "audio from 0:29)")):
        code, last, report, ran, takes = chart_it(warm_work(result, tmp_path, f"c{len(lead)}"), DEFAULT_SEED,
                                                  "--takes", "1", how={"cuda": how}, stops=cut, piece=1)
        assert (code, driver["run"].pieces, report["fallbacks"]) == (
            2, [(DEFAULT_SEED, "cuda", 0), (DEFAULT_SEED, "cuda", 1)], []), how
        assert last["message"].startswith(lead), (how, last["message"])


def test_every_fallback_is_recorded_and_warned(charted, tmp_path):
    """Each move to the CPU goes into pipeline.json's fallbacks and ChartResult.fallbacks (stage, from, to, reason)
    and is warned about as before: separation's own fallback, allin1 on the CPU while torch here runs on CUDA (found
    by "auto", not only asked for), the first CUDA take whose transcriber autochart moved to the CPU, a take asked for
    on CUDA whose transcriber ran on the CPU, and "auto" on the cpu lane of a machine with a GPU. A take whose other
    stages alone ran on the CPU is warned about, not recorded. On CUDA, torch's cache is emptied after the separation
    and after the drums, and every stage in this process records torch's peak since it began (not the guitar's, a
    child process's)."""
    root, result, _, _ = charted

    def run(name, options, **kw):
        engines = standins(**kw)()
        lines = []
        done = chart(root / "song.flac", tmp_path / name, Options(work=result.work, metadata={"genre": "Test"},
                                                                  **options),
                     engines=engines, log=lines.append, sampler=None)
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        assert done.ok and done.fallbacks == report["fallbacks"]
        warned = [x.removeprefix("songcharter: warning: ") for x in lines if "warning: " in x]
        return report, [w for w in warned if not w.startswith("sections: the librosa fallback")], engines

    oom = "CUDA ran out of memory (CUDA out of memory. Tried to allocate 2.00 GiB); separated on the CPU"
    shown = {"demucs": None, "timing": None, "transcriber": "cpu"}
    moved = f"autochart's transcriber ran on cpu, not cuda, for the first take ({shown}): that take is used alone"
    report, warned, engines = run("Cuda", {"takes": 4}, auto="cuda", separation_fallback=oom, allin1_device="cpu",
                                  moved="cpu")   # "Best chart": 4 takes on CUDA, the first alone first
    assert report["device"] == {"asked": "auto", "chosen": "cuda", "reason": None}
    assert report["fallbacks"] == [
        {"stage": "separate", "from": "cuda", "to": "cpu", "reason": oom},
        {"stage": "sections", "from": "cuda", "to": "cpu", "reason": "allin1 ran on the CPU (its Python has no "
                                                                     "working CUDA)"},
        {"stage": "guitar", "from": "cuda", "to": "cpu", "reason": moved}]
    for text in (f"separation: {oom}", "sections: allin1 ran on the CPU (its Python has no working CUDA)",
                 f"guitar: {moved}"):
        assert warned.count(text) == 1, (text, warned)
    calls = engines.gpu_calls
    assert calls[:5] == [("vram_reset", "cpu"), ("vram_reset", "cuda"), ("free_gpu", "cuda"), ("vram_reset", "cuda"),
                         ("free_gpu", "cuda")]   # decode before the device is chosen; separate; drums
    assert calls.count(("free_gpu", "cuda")) == 2 and len(calls) == 9   # 7 stages reset: not the guitar
    peaks = {s["stage"]: s.get("torch_peak_vram_mb", "none") for s in report["stages"]}
    assert peaks == {"decode": None, "separate": 200.0, "drums": 300.0, "bass": 400.0, "sections": 500.0,
                     "guitar": "none", "assemble": 600.0, "preview": 700.0}

    report, warned, _ = run("Lane", {"instruments": ("drums",)}, reason=D.CPU_LANE)
    assert report["fallbacks"] == [{"stage": "device", "from": "cuda", "to": "cpu", "reason": D.CPU_LANE}]
    assert warned == [f"CUDA does not run here ({D.CPU_LANE}): the models run on the CPU"]
    report, warned, engines = run("One", {"instruments": ("guitar",), "takes": 1}, auto="cuda", moved="cpu")
    take = f"take seed_{DEFAULT_SEED}: autochart ran on the CPU ({shown})"
    assert report["fallbacks"] == [{"stage": "guitar", "from": "cuda", "to": "cpu", "reason": take}]
    assert warned == [f"guitar take seed_{DEFAULT_SEED}: autochart ran on the CPU ({shown})"]
    other = {"demucs": "cpu", "timing": "cuda", "transcriber": "cuda"}
    report, warned, _ = run("Other", {"instruments": ("guitar",), "takes": 1}, auto="cuda", devices=other)
    assert report["fallbacks"] == [] and warned == [f"guitar take seed_{DEFAULT_SEED}: autochart ran on the CPU "
                                                    f"({other})"]


def test_a_failing_nvidia_smi_is_warned_about(charted, tmp_path, monkeypatch):
    """The real Engines.device with CUDA not available: an nvidia-smi that is there but fails (WSL's after a driver
    or Windows update: exit 255) is a GPU out of reach, so "auto" taking the CPU is warned about and pipeline.json
    records nvidia-smi's error; with no nvidia-smi at all it is "no NVIDIA GPU found", recorded without a warning."""
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    smi = tmp_path / "bin" / "nvidia-smi"
    smi.parent.mkdir()
    smi.write_text('#!/bin/sh\necho "Failed to initialize NVML: GPU access blocked by the operating system"\nexit 255\n')
    smi.chmod(0o755)
    root, result, _, _ = charted

    class Real(standins()):
        device = Engines.device

    error = "nvidia-smi failed (exit 255): Failed to initialize NVML: GPU access blocked by the operating system"
    for path, reason, warning in (
            (str(smi), f"nvidia-smi failed, so CUDA cannot run: {error}",
             f"CUDA does not run here ({error}): the models run on the CPU"),
            (None, "no NVIDIA GPU found", None)):
        monkeypatch.setattr(D, "nvidia_smi_path", lambda: path)
        lines = []
        chart(root / "song.flac", tmp_path / f"Song{len(reason)}", Options(work=result.work, instruments=("drums",),
                                                                          metadata={"genre": "Test"}),
              engines=Real(), log=lines.append, sampler=None)
        report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
        assert report["device"] == {"asked": "auto", "chosen": "cpu", "reason": reason}
        assert report["fallbacks"] == [{"stage": "device", "from": "cuda", "to": "cpu", "reason": reason}]
        warned = [x for x in report["warnings"] if "CUDA" in x]
        assert warned == ([warning] if warning else []), warned
        assert (f"songcharter: warning: {warning}" in lines) == bool(warning)


def test_the_sampler_records_each_stage(charted, tmp_path):
    """chart starts the sampler, gives it each stage as it begins and ends, puts what it saw into the stage's record
    in pipeline.json, and stops it in its finally, also when a stage raises."""
    root, result, _, _ = charted

    class Stand:
        def __init__(self):
            self.events = []

        def start(self):
            self.events.append("start")

        def stop(self):
            self.events.append("stop")

        def begin(self, stage):
            self.events.append(("begin", stage))

        def end(self, stage):
            self.events.append(("end", stage))
            return {"min_available_ram_mb": 1000 + len(self.events), "max_swap_used_mb": 7, "max_gpu_used_mb": None}

    stand = Stand()
    options = Options(work=result.work, instruments=("drums",), metadata={"genre": "Test"})
    chart(root / "song.flac", tmp_path / "Song", options, engines=standins()(), log=lambda line: None,
          sampler=lambda: stand)
    report = json.loads((result.work / "pipeline.json").read_text(encoding="utf-8"))
    stages = [s["stage"] for s in report["stages"]]
    assert stages == ["decode", "separate", "drums", "sections", "assemble", "preview"]
    assert stand.events == ["start", *[e for st in stages for e in (("begin", st), ("end", st))], "stop"]
    for i, s in enumerate(report["stages"]):
        assert (s["min_available_ram_mb"], s["max_swap_used_mb"], s["max_gpu_used_mb"]) == (1000 + 3 + 2 * i, 7, None)
    stand = Stand()
    with pytest.raises(KeyError, match="a bug in drums"):
        chart(root / "song.flac", tmp_path / "Bug", options, engines=standins(bug="drums")(), log=lambda line: None,
              sampler=lambda: stand)
    assert stand.events[0] == "start" and stand.events[-2:] == [("begin", "drums"), "stop"]


# ------------------------------------------------------------------------------------------------ the parts

def test_ffmetadata_is_parsed_with_its_escapes():
    text = (";FFMETADATA1\ntitle=Ogg Title \\= x\\; y\nARTIST=A\\\\B\ncomment=one\\\ntwo\n#note\n\nalbum=First\n"
            "album=Second\nempty=\n[CHAPTER]\ntitle=a chapter\n")
    assert parse_ffmetadata(text) == {"title": "Ogg Title = x; y", "artist": "A\\B", "comment": "one\ntwo",
                                      "album": "First", "empty": ""}


def test_tags_are_read_from_the_container_and_the_stream(tmp_path):
    """FLAC and MP3 tags are the container's; Ogg keeps its comments on the audio stream."""
    y = (0.1 * np.sin(2 * np.pi * 440 * np.arange(SR) / SR)).astype(np.float32)
    A.write_wav(np.stack([y, y]), tmp_path / "a.wav")
    for ext, codec in (("flac", "flac"), ("ogg", "libvorbis")):
        path = tmp_path / f"a.{ext}"
        subprocess.run([A.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(tmp_path / "a.wav"),
                        "-metadata", "title=Song = One", "-metadata", "artist=Band", "-metadata", "date=1999-03",
                        "-metadata", "track=7/12", "-c:a", codec, str(path)], check=True)
        tags = read_tags(path)
        assert {k: tags.get(k) for k in ("title", "artist", "date", "track")} == {
            "title": "Song = One", "artist": "Band", "date": "1999-03", "track": "7/12"}, ext
    assert read_tags(tmp_path / "nothing.ogg") == {}


def test_metadata_rules():
    meta, origin = song_metadata(Path("x/My Song.mp3"), {"title": " Real  Title ", "album_artist": "Group",
                                                         "date": "Released 1987", "track": "B2"},
                                 {"name": None, "year": "  ", "genre": "Rock"})
    assert meta == {"name": "Real Title", "artist": "Group", "album": "Real Title - (Single)", "genre": "Rock",
                    "year": "1987", "charter": "songcharter"}
    assert origin["artist"] == "tag album_artist" and origin["year"] == "tag date" and origin["album"] == "default"
    meta, origin = song_metadata(Path("x/My Song.mp3"), {}, {})
    assert meta["name"] == "My Song" and origin["name"] == "file name"
    # scan-chart counts its own defaults as missing (missingValue): ours differ from every one of them
    scan_defaults = {"name": "Unknown Name", "artist": "Unknown Artist", "album": "Unknown Album",
                     "genre": "Unknown Genre", "year": "Unknown Year", "charter": "Unknown Charter"}
    assert all(meta[k] != v and meta[k] for k, v in scan_defaults.items())


@pytest.mark.parametrize("stem,artist,name", [
    ("Made-Up Band - Some Song", "Made-Up Band", "Some Song"),     # a hyphen inside a word is no separator
    ("01 - Made-Up Band - Some Song", "Made-Up Band", "Some Song"),   # a track number, then a separator
    ("01. Made-Up Band – Some Song", "Made-Up Band", "Some Song"),   # a track number and a dot; an en dash
    ("7 Made-Up Band — Some Song", "Made-Up Band", "Some Song"),     # a track number and a space; an em dash
    ("Made-Up Band - Some Album - Some Song", "Made-Up Band", "Some Song"),   # the artist first, the title last
    ("  Made-Up   Band  -  Some  Song ", "Made-Up Band", "Some Song"),       # white space as one space, trimmed
    ("311 - Some Song", "311", "Some Song"),     # a number before the only separator is the artist
    ("1984 Band - Some Song", "1984 Band", "Some Song"),   # four digits are no track number
    ("1984 - Made-Up Band - Some Song", "1984", "Some Song"),   # not before a separator either: the artist
    ("Some Song", None, "Some Song"),            # no separator: the stem is the title, as before
    ("Made-Up Band-Some Song", None, "Made-Up Band-Some Song"),   # no space around the hyphen: no separator
    ("- Some Song", None, "Some Song"),          # a separator first: a blank artist, so none
    ("\u2013 Some Song", None, "Some Song"),
    ("-Some Song", None, "-Some Song"),          # no space after the dash: no separator
    ("01. - Some Song", None, "Some Song"),      # the artist's part blank once the track number goes: no artist
])
def test_the_file_name_gives_the_artist_and_the_title(stem, artist, name):
    """With no tags, "[<track number><sep>]<artist><sep><title>" (a hyphen, en dash or em dash with a space on
    each side) gives the artist and the title, from the file name; the album's placeholder is the title's single."""
    meta, origin = song_metadata(Path(f"x/{stem}.mp3"), {}, {})
    assert (meta["name"], origin["name"]) == (name, "file name"), stem
    assert (meta["artist"], origin["artist"]) == ((artist, "file name") if artist else ("Unknown", "default")), stem
    assert (meta["album"], origin["album"]) == (f"{name} - (Single)", "default"), stem
    assert (meta["genre"], meta["year"]) == ("Unknown", "Unknown")


def test_the_tags_and_the_caller_win_over_the_file_name():
    path = Path("x/01 - Made-Up Band - Some Song.flac")
    # a tagged artist: the file's name is not read for "Artist - Title", and its stem is the title, as before
    for tag in ("artist", "album_artist", "albumartist"):
        meta, origin = song_metadata(path, {tag: "Tagged Band"}, {})
        assert (meta["artist"], origin["artist"]) == ("Tagged Band", f"tag {tag}"), tag
        assert (meta["name"], origin["name"]) == ("01 - Made-Up Band - Some Song", "file name"), tag
    # a tagged title with the file name's artist
    meta, origin = song_metadata(path, {"title": "Tagged Song", "artist": "  "}, {})
    assert (meta["name"], origin["name"], meta["artist"], origin["artist"]) == (
        "Tagged Song", "tag title", "Made-Up Band", "file name")
    assert (meta["album"], origin["album"]) == ("Tagged Song - (Single)", "default")
    # the caller's values win over the file name's, and the album's placeholder follows the title given
    meta, origin = song_metadata(path, {}, {"artist": "Given Band", "name": " "})
    assert (meta["artist"], origin["artist"], meta["name"], origin["name"]) == (
        "Given Band", "given", "Some Song", "file name")
    meta, origin = song_metadata(path, {}, {"name": "Given Song"})
    assert (meta["name"], origin["name"], meta["artist"], origin["artist"]) == (
        "Given Song", "given", "Made-Up Band", "file name")
    assert meta["album"] == "Given Song - (Single)"
    # a tagged or given album: no placeholder
    assert song_metadata(path, {"album": "Tagged Album"}, {})[0]["album"] == "Tagged Album"
    assert song_metadata(path, {}, {"album": "Given Album"})[1]["album"] == "given"


def test_a_song_too_short_or_silent_is_an_input_error():
    """Under MIN_SONG_S (10 s), or its peak under MIN_PEAK_DBFS (-60 dBFS, 0.001): the file named, and which."""
    loud = np.full((2, int(P.MIN_SONG_S * SR)), 0.0011, dtype=np.float32)   # -59.2 dBFS
    P.check_song("song.wav", loud)
    quiet = loud.copy()
    quiet[1, 7] = -0.5   # the peak is the loudest sample either way up
    P.check_song("song.wav", quiet * 0.5)
    with pytest.raises(InputError) as e:
        P.check_song("song.wav", loud[:, :int(9.99 * SR)])
    assert str(e.value) == "song.wav is 9.99 s long: songcharter charts songs of 10 s or more"
    with pytest.raises(InputError, match=r"^song\.wav is 0\.00 s long"):
        P.check_song("song.wav", np.zeros((2, 0), np.float32))
    with pytest.raises(InputError) as e:
        P.check_song("song.wav", loud * 0.82)
    assert str(e.value) == "song.wav is silent (its peak is -60.9 dBFS, under -60 dBFS): there is nothing to chart"
    with pytest.raises(InputError, match=r"^song\.wav is silent \(every sample is 0\): there is nothing to chart$"):
        P.check_song("song.wav", np.zeros((2, 12 * SR), np.float32))


def test_a_song_too_short_or_silent_is_refused_before_the_separation(tmp_path, own_cache, monkeypatch, capsys):
    """Right after the decode, through chart() (an InputError) and the command line (exit 2), with nothing built:
    the PROGRESS finding of a 1-s, 4-s or silent song that exited 3 when the librosa sections fallback raised."""
    t = np.arange(4 * SR) / SR
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    A.write_wav(np.stack([tone, tone]), tmp_path / "short.wav")
    A.write_wav(np.zeros((2, 12 * SR), np.float32), tmp_path / "silent.wav")
    for name, words in (("short.wav", "short.wav is 4.00 s long: songcharter charts songs of 10 s or more"),
                        ("silent.wav", "silent.wav is silent (every sample is 0): there is nothing to chart")):
        engines = standins()()
        with pytest.raises(InputError) as e:
            chart(tmp_path / name, tmp_path / "Song", Options(takes=1), engines=engines, log=lambda line: None,
                  sampler=None)
        assert str(e.value).startswith(words), str(e.value)
        assert [c[0] for c in engines.calls] == [] and not (tmp_path / "Song").exists()
        report = json.loads((default_work(own_cache, tmp_path / name) / "pipeline.json").read_text(encoding="utf-8"))
        assert [s["stage"] for s in report["stages"]] == ["decode"] and report["error"] == f"SongError: {e.value}"
    monkeypatch.setattr(P, "Engines", standins())
    assert main(["chart", str(tmp_path / "short.wav"), "--out", str(tmp_path / "Cli")]) == 2
    err = capsys.readouterr().err
    assert "songcharter: error: short.wav is 4.00 s long" in err and "Traceback" not in err
    assert P.Engines.calls == [] and not (tmp_path / "Cli").exists()


def test_the_song_files_own_errors_have_a_kind_of_their_own(tmp_path, own_cache, monkeypatch, capsys, real_codec):
    """An unreadable, a short and a silent file: "song" on the event, which the page's list does not hold against the
    machine. A disk that fails under the decode, a PC with no memory left for it, a disk that cannot take it and an
    ffmpeg that is killed stay "input" and "tool"."""
    A.write_wav(np.full((2, 4 * SR), 0.3, np.float32), tmp_path / "short.wav")
    A.write_wav(np.zeros((2, 12 * SR), np.float32), tmp_path / "silent.wav")
    A.write_wav(np.full((2, 12 * SR), 0.3, np.float32), tmp_path / "good.wav")
    (tmp_path / "broken.mp3").write_bytes(b"zog blim" * 400)
    monkeypatch.setattr(P, "Engines", standins())

    def last(name):
        assert main(["chart", str(tmp_path / name), "--out", str(tmp_path / "Out"), "--events"]) == 2
        e = events_in(capsys.readouterr().err)[-1]
        assert e["event"] == "error"
        return e["kind"], e["message"].split("\n")

    kind, lines = last("broken.mp3")
    assert (kind, lines[0]) == ("song", "songcharter cannot read broken.mp3: it may be damaged or copy-protected. "
                                        "Try another copy of it.")
    assert lines[1].startswith("ffmpeg could not read ") and "tmp" not in lines[0]
    assert last("short.wav") == ("song", ["short.wav is 4.00 s long: songcharter charts songs of 10 s or more"])
    assert last("silent.wav")[0] == "song"
    real = A.subprocess.run

    def fails(code, stderr):
        def run(cmd, **k):
            if "-map" in cmd:
                raise subprocess.CalledProcessError(code, cmd, b"", stderr)
            return real(cmd, **k)
        monkeypatch.setattr(A.subprocess, "run", run)

    for why in ("Input/output error", "Cannot allocate memory", "Permission denied", "Too many open files"):
        fails(1, f"Error opening input: {why}\nError opening input files\n".encode())
        kind, lines = last("good.wav")
        assert kind == "input" and lines[0].startswith("ffmpeg could not read ")
    fails(-9, b"")
    kind, lines = last("good.wav")
    assert kind == "tool" and lines[0].startswith("ffmpeg was stopped (signal 9)")
    monkeypatch.setattr(A.subprocess, "run", real)

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(A, "write_wav", full)
    assert last("good.wav")[0] == "input"


def imageio_ffmpeg() -> str:
    """The ffmpeg that songcharter uses on a PC with none on its PATH, newer than most."""
    return pytest.importorskip("imageio_ffmpeg").get_ffmpeg_exe()


@pytest.mark.parametrize("which", ["the one found", "imageio's"])
def test_the_head_of_a_song_file_tells_whether_it_can_be_read(tmp_path, monkeypatch, which):
    """head_seconds: the seconds that decode of the first 10; 0.0 for a file that does not, whatever its header says;
    None without an ffmpeg to ask. A few damaged frames are no reason to refuse a song, nor is a damaged opening that
    ffmpeg plays after (ffmpeg 9 exits 69 on it, 6 exits 0)."""
    if which == "imageio's":
        monkeypatch.setenv("FFMPEG", imageio_ffmpeg())
    rng = np.random.default_rng(1)
    A.write_wav(rng.uniform(-0.3, 0.3, (2, 20 * SR)).astype(np.float32), tmp_path / "a.wav")
    for name, codec in (("a.mp3", "libmp3lame"), ("a.m4a", "aac")):
        subprocess.run([A.ffmpeg_exe(), "-loglevel", "error", "-i", str(tmp_path / "a.wav"), "-c:a", codec,
                        str(tmp_path / name)], check=True)
    A.write_wav(np.zeros((2, SR // 2), np.float32), tmp_path / "half.wav")
    data = bytearray((tmp_path / "a.mp3").read_bytes())
    for at in rng.integers(4000, len(data) // 3, 6):
        data[at:at + 20] = rng.bytes(20)
    (tmp_path / "scratched.mp3").write_bytes(data)
    # as a protected file: the header reads (its length is there), the sound does not decode
    data = bytearray((tmp_path / "a.m4a").read_bytes())
    at, size = data.find(b"mdat") + 4, int.from_bytes(data[data.find(b"mdat") - 4:data.find(b"mdat")], "big") - 8
    data[at:at + size] = rng.bytes(size)
    (tmp_path / "protected.m4a").write_bytes(data)
    data = bytearray((tmp_path / "a.m4a").read_bytes())
    data[at:at + size * 8 // 20] = bytes(size * 8 // 20)   # its first 8 s
    (tmp_path / "opening.m4a").write_bytes(data)
    (tmp_path / "text.mp3").write_bytes(b"zog blim" * 400)
    (tmp_path / "empty.wav").write_bytes(b"")
    got = {n: A.head_seconds(tmp_path / n) for n in ("a.wav", "a.mp3", "a.m4a", "scratched.mp3", "half.wav",
                                                     "protected.m4a", "text.mp3", "empty.wav", "opening.m4a")}
    assert all(9.5 < got[n] <= 10.0 for n in ("a.wav", "a.mp3", "a.m4a")) and got["scratched.mp3"] > 9
    assert got["half.wav"] == 0.5 and got["protected.m4a"] == got["text.mp3"] == got["empty.wav"] == 0.0
    assert 1 < got["opening.m4a"] < 3
    from songcharter.ui.estimate import duration
    assert duration(tmp_path / "protected.m4a") == pytest.approx(20, abs=0.2)   # the header alone would pass it
    monkeypatch.setattr(A, "ffmpeg_exe", lambda: str(tmp_path / "no-such-ffmpeg"))
    assert A.head_seconds(tmp_path / "text.mp3") is None


def test_the_head_check_tells_nothing_when_the_pc_fails_under_it(tmp_path, monkeypatch):
    """A disk error or no memory left, as ffmpeg says it, is None: the file is taken, not called damaged and deleted.
    A song named so, and a file cut off inside its header (an "Input/output error" to ffmpeg 6), are still the
    file's."""
    good = tmp_path / "Input/output error.mp3"
    good.parent.mkdir()
    for path in (tmp_path / "a.mp3", good):
        path.write_bytes(b"zog blim" * 600)
    said = []
    monkeypatch.setattr(A.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 1, b"", said[-1]))
    for why, got in ((b"Input/output error", None), (b"Cannot allocate memory", None), (b"Permission denied", None),
                     (b"Too many open files", None), (b"Invalid data found when processing input", 0.0)):
        said.append(b"Error opening input: " + why + b"\nError opening input files\n")
        assert A.head_seconds(tmp_path / "a.mp3") == got, why
    said.append(f"Error opening input file {good}.\n".encode())
    assert A.head_seconds(good) == 0.0
    (tmp_path / "cut.flac").write_bytes(b"fLaC\0\0\0\x22")
    said.append(b"Error opening input: Input/output error\n")
    assert A.head_seconds(tmp_path / "cut.flac") == 0.0


def test_options_and_seeds():
    Options().check()
    Options(instruments=("drums",), takes=1, device="cpu", threads=3, solos="off").check()
    assert Options().levels == ("expert",) and Options().solos == "labels"
    for solos in ("stems", "labels", "off", ("Solo 1",), ["Solo 1", "Solo 2"]):
        Options(solos=solos).check()
    Options(levels=("easy", "expert", "medium", "hard")).check()
    for bad, message in (({"instruments": ()}, "no instruments"),
                         ({"instruments": ("drums", "drums")}, "each once"),
                         ({"takes": 2}, "two cannot outvote"), ({"takes": 0}, "takes is 1"),
                         ({"takes": True}, "takes is 1"), ({"takes": 3.0}, "takes is 1"),
                         ({"instruments": ("bass",), "takes": 4}, "takes are guitar takes"),
                         ({"device": "tpu"}, "device is"),
                         ({"threads": 1.5}, "threads must"), ({"solos": "Stems"}, "solos is"),
                         ({"solos": 5}, "solos is"), ({"solos": ()}, "one name or more"),
                         ({"solos": ("Solo 1", " ")}, "none of them blank"),
                         ({"instruments": ("drums", "bass"), "solos": "stems"}, "solos are guitar solos"),
                         ({"instruments": ("bass",), "solos": ("Solo 1",)}, "solos are guitar solos"),
                         ({"levels": ("hard",)}, "expert among them"), ({"levels": "expert"}, "not 'expert'"),
                         ({"levels": ("expert", "insane")}, "levels are"), ({"levels": ()}, "not none"),
                         ({"metadata": {"title": "x"}}, "unknown metadata")):
        with pytest.raises(ValueError, match=message):
            Options(**bad).check()
    assert P.take_seeds(1) == (DEFAULT_SEED,) and P.take_seeds(4) == (DEFAULT_SEED, 101, 202, 303)
    assert Options().takes is None and Options().cpu_retry is True
    Options(cpu_retry=False).check()
    with pytest.raises(InputError, match="cpu_retry is true or false, not 1"):
        Options(cpu_retry=1).check()
    Options(instruments=("bass",)).check()  # the defaults need no guitar: takes, and solos by the label
    Options(instruments=("bass",), solos="labels").check()
    assert [P.guitar_takes(None, d)[0] for d in ("cuda", "cpu")] == [1, 1]   # the owner, 2026-11-09
    assert [P.guitar_takes(n, d)[0] for n in (1, 3, 5) for d in ("cuda", "cpu")] == [1, 1, 3, 3, 5, 5]


def test_a_missing_component_is_named_with_its_fix(monkeypatch):
    import songcharter.engines.autochart as AC
    import songcharter.engines.sections as SE
    monkeypatch.setattr(P, "_has", lambda module: False)
    monkeypatch.setattr(SE, "allin1_python", lambda settings: None)

    def no_install():
        raise FileNotFoundError("autochart engine not ready: node (install Node.js, or set SONGCHARTER_NODE)")

    monkeypatch.setattr(AC, "find_install", no_install)
    problems = Engines().missing(Options())
    text = "\n".join(problems)
    for needle in ("pip install songcharter[separate]", "pip install songcharter[bass]",
                   "pip install songcharter[sections]", "install Node.js", "SONGCHARTER_AUTOCHART",
                   "--instruments bass,drums"):
        assert needle in text, needle
    drums = Engines().missing(Options(instruments=("drums",)))
    assert len(drums) == 2 and "sections need librosa" in drums[1]  # separation and sections only
    # allin1 does not serve sections alone: librosa is its fallback when it fails (a failed run, a moved Python)
    monkeypatch.setattr(SE, "allin1_python", lambda settings: "/opt/allin1/python")
    assert Engines().missing(Options(instruments=("drums",))) == drums


def test_auto_means_cuda_only_when_a_cuda_kernel_runs(monkeypatch):
    """torch.cuda.is_available() is also true on a GPU the torch build has no kernels for: "auto" takes CUDA only
    when a kernel runs, and "cuda" asked for on such a GPU is named before any audio work."""
    torch = pytest.importorskip("torch")
    real = torch.ones

    class Ran:
        def add_(self, x):
            return self

        def item(self):
            return 2.0

    def ones(*a, device=None, **k):
        if str(device).startswith("cuda"):
            if works:
                return Ran()
            raise RuntimeError("CUDA error: no kernel image is available for execution on the device\nCUDA kernel "
                               "errors might be asynchronously reported")
        return real(*a, **k) if device is None else real(*a, device=device, **k)

    monkeypatch.setattr(torch, "ones", ones)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(D, "nvidia_smi", lambda: ({"name": "NVIDIA GeForce RTX 5070", "driver": "599.10",
                                                   "vram_mb": 12227, "compute_cap": "12.0"}, None))
    works = False
    why = "RuntimeError: CUDA error: no kernel image is available for execution on the device"
    assert Engines().device("auto") == ("cpu", f"CUDA did not run on NVIDIA GeForce RTX 5070: {why}", why)
    assert Engines().device("cpu") == ("cpu", "asked for the CPU", None)
    assert Engines().device("cuda") == ("cuda", None, None)  # asked for: missing() has named the problem already

    def cuda_problems():
        return [p for p in Engines().missing(Options(instruments=("drums",), device="cuda")) if "device cuda" in p]

    assert cuda_problems() == [f"device cuda asked for, but torch {torch.__version__} here has no working CUDA "
                               f"({why}): use --device auto or cpu"]
    works = True
    assert Engines().device("auto") == ("cuda", None, None) and cuda_problems() == []
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    # CUDA not available on a GPU nvidia-smi sees: the cpu lane's torch, or a CUDA build that cannot use it (an old
    # driver: torch.cuda.init's error); with no GPU at all, no GPU, whatever torch's build
    monkeypatch.setattr(D, "_unavailable_why", lambda: "RuntimeError: The NVIDIA driver on your system is too old")
    assert Engines().device("auto") == (("cpu", "this install's torch has no CUDA (the cpu lane)", None)
                                        if torch.version.cuda is None else
                                        ("cpu", "CUDA did not run on NVIDIA GeForce RTX 5070: RuntimeError: The NVIDIA "
                                         "driver on your system is too old",
                                         "RuntimeError: The NVIDIA driver on your system is too old"))
    monkeypatch.setattr(D, "nvidia_smi", lambda: (None, "nvidia-smi not found"))
    assert Engines().device("auto") == ("cpu", "no NVIDIA GPU found", None)


def test_the_real_engines_are_called_with_the_pipelines_settings(tmp_path, monkeypatch):
    """Each Engines method hands its arguments to its engine module as that module expects (the engines
    themselves are replaced by recorders)."""
    import songcharter.engines.adtof as AD
    import songcharter.engines.autochart as AC
    import songcharter.engines.bass as BA
    import songcharter.engines.sections as SE
    import songcharter.separate as SP
    from types import SimpleNamespace as NS
    seen = {}
    mix = np.zeros((2, 100), np.float32)
    monkeypatch.setattr(SP, "separate", lambda m, **k: (seen.setdefault("separate", k) and None) or (
        {"drums": m}, SP.SeparationInfo("htdemucs_6s", "r", "cpu", None, 1.0, False, "abc", 0, 1, 0.25)))
    stems, folder, info = Engines().separate(mix, tmp_path / "stems", "cpu")
    assert seen["separate"] == {"device": "cpu", "cache_dir": tmp_path / "stems"}
    assert folder == tmp_path / "stems" / "abc" and info["key"] == "abc" and list(stems) == ["drums"]

    def result(**k):
        return NS(chart=tmp_path / "c", path=tmp_path / "s", cached=True, info={"k": 1}, **k)

    monkeypatch.setattr(AD, "generate", lambda m, d, out, device: seen.setdefault("adtof", (out, device)) and result())
    monkeypatch.setattr(BA, "generate", lambda m, b, out: seen.setdefault("bass", out) and result())
    monkeypatch.setattr(SE, "find_sections", lambda song, s, out, settings: seen.setdefault(
        "sections", (song.names, s, out, settings)) and result())
    assert Engines().drums(mix, mix, tmp_path / "d", "cuda") == Run(tmp_path / "c", True, {"k": 1})
    assert Engines().bass(mix, mix, tmp_path / "b").path == tmp_path / "c"
    assert Engines().sections(SE.SongArrays(mix, {"drums": mix}), tmp_path / "x", "auto", 3).path == tmp_path / "s"
    assert seen["adtof"] == (tmp_path / "d", "cuda") and seen["bass"] == tmp_path / "b"
    assert seen["sections"] == (("drums",), None, tmp_path / "x", SE.Settings(device="auto", threads=3))

    monkeypatch.setattr(AC, "find_install", lambda: "the install")
    take = AC.Take(101, tmp_path / "seed_101" / "notes.chart", {"runs": [{"devices": {"x": "cpu"}}]}, False, 9.5)
    monkeypatch.setattr(AC, "generate", lambda inst, audio, out, seeds, **k: seen.setdefault(
        "guitar", (inst, audio, out, tuple(seeds), k)) and [take])
    runs = Engines().guitar(tmp_path / "decode.wav", tmp_path / "g", (DEFAULT_SEED, 101), "cpu", "T", "A")
    assert seen["guitar"] == ("the install", tmp_path / "decode.wav", tmp_path / "g", (DEFAULT_SEED, 101),
                              {"device": "cpu", "title": "T", "artist": "A", "work": None,   # --work: out/work
                               "on_take": None})
    seen.pop("guitar")
    heard = []
    Engines().guitar(tmp_path / "decode.wav", tmp_path / "g", (DEFAULT_SEED,), "cuda", "T", "A", scratch=tmp_path / "s",
                     on_take=heard.append)
    assert seen["guitar"][4] == {"device": "cuda", "title": "T", "artist": "A", "work": tmp_path / "s",
                                 "on_take": heard.append}
    assert runs == [Run(take.chart, False, {"runs": [{"devices": {"x": "cpu"}}], "seconds": 9.5,
                                            "devices": {"x": "cpu"}, "install": None})]   # no take.json: M8-14


# ------------------------------------------------------------------------------------------- the sections (M8-05)

def test_the_sections_falling_back_to_librosa_is_a_banner(charted, tmp_path):
    """When allin1 failed, was stopped or was left out, the sections' move to librosa is a fallback (from "allin1",
    to "librosa"): in pipeline.json's fallbacks and ChartResult.fallbacks, a `fallback` event (the page's banner)
    whose reason is the engine's plain words (else FAILED_PLAIN) and what the simpler analysis costs, with no path,
    command or exception text, which stay in the warning; librosa asked for is warned about only."""
    import songcharter.engines.sections as SE
    root, result, _, _ = charted
    stopped = "allin1 was stopped, most likely for memory (a song of 9:09 needs about 9.7 GiB for it on the CPU)"
    failed = "allin1 failed (exit 1):\nTraceback ...\nRuntimeError: shapes in /opt/made-up/allin1_runner.py"
    for name, why, plain, cause in (("stopped", stopped, stopped, stopped),
                                    ("timeout", "allin1 did not finish (TimeoutExpired: Command '['/x/python']')",
                                     SE.TIMEOUT_PLAIN, SE.TIMEOUT_PLAIN),
                                    ("failed", failed, None, SE.FAILED_PLAIN),
                                    ("asked", "backend librosa asked for", None, None)):
        events = []
        done = chart(root / "song.flac", tmp_path / "out" / name, Options(work=warm_work(result, tmp_path, name),
                                                                  metadata={"genre": "Test"}),
                     engines=standins(sections_why=why, sections_plain=plain)(), log=lambda line: None, sampler=None,
                     events=events.append)
        moved = [f for f in done.fallbacks if f["stage"] == "sections"]
        warned = [e["text"] for e in events if e["event"] == "warning"]
        assert f"sections: the librosa fallback ({why})" in warned
        if cause is None:
            assert moved == [] and not any(e["event"] == "fallback" and e["stage"] == "sections" for e in events)
            continue
        record = {"stage": "sections", "from": "allin1", "to": "librosa", "reason": f"{cause}. {P.SIMPLER}"}
        assert moved == [record] and {"event": "fallback", **record} in events
        assert not re.search(r"/|\\|Error|Traceback|exit|Expired|SONGCHARTER|python|\.py", record["reason"])
        report = json.loads((done.work / "pipeline.json").read_text(encoding="utf-8"))
        assert record in report["fallbacks"]


def test_the_arrays_the_sections_let_go_are_read_again_the_same(charted, tmp_path, monkeypatch):
    """The sections engine gets the song's arrays alone and lets them go (as allin1's run does); the stage after
    gets them read again from decode.wav and the stem WAVs, the separation's own arrays, float32 sample for sample."""
    root, result, _, _ = charted
    seen, reads = {}, []
    real = P._reload
    monkeypatch.setattr(P, "_reload", lambda *a: reads.append(a) or real(*a))
    monkeypatch.setattr(P, "_lyrics_stage", lambda options, engines, stems, *rest: seen.update(stems))
    work = warm_work(result, tmp_path)
    engines = standins()()
    done = chart(root / "song.flac", tmp_path / "out", Options(work=work, metadata={"genre": "Test"}),
                 engines=engines, log=lambda line: None, sampler=None)
    assert engines.alive == [0]   # while the sections engine had let them go, nothing held them
    own = stems(int(DURATION * SR))
    assert done.ok and len(reads) == 1 and reads[0][0] == work / "decode.wav"
    assert sorted(seen) == sorted(own)
    assert all(seen[s].dtype == np.float32 and np.array_equal(seen[s], own[s]) for s in own)


def test_the_record_says_the_threads_and_each_takes_engine_stages(charted, tmp_path, monkeypatch, capsys):
    """The gate advisor's 6: report.json's `pipeline` records the threads asked for (None for the default) and, per
    take, the engine's stage devices and its cached stages as the driver reports them, short names only: a path or a
    message the driver might put there is dropped (breaks: threads not recorded; only the transcriber's device; a
    path kept)."""
    root, result, _, _ = charted
    monkeypatch.setattr(P, "Engines", standins())
    for name, extra, threads in (("Threads", ["--threads", "3"], 3), ("Default", [], None)):
        code = main(["chart", str(root / "song.flac"), "--work", str(result.work), "--instruments", "guitar",
                     "--takes", "3", "--out", str(tmp_path / name), *extra])
        assert code == 0, capsys.readouterr().err
        rec = json.loads((tmp_path / name / "report.json").read_text(encoding="utf-8"))["pipeline"]
        assert rec["threads"] == threads, name
        assert rec["takes"]["stage_devices"] == [{"demucs": None, "timing": None, "transcriber": "cpu"}] * 3
        assert rec["takes"]["cached_stages"] == [None] * 3   # the stand-in reports none
    assert P.folder_record({"options": {"threads": None}})["threads"] is None
    run = Run(Path("x"), False, {"devices": {"demucs": "cuda", "timing": "/made/up/path", "transcriber": None,
                                             "a/b": "cpu"},
                                 "runs": [{"cachedStages": ["demucs", "timing", "/made/up/cache", 7, "x" * 41]}]})
    assert P._take_stages(run) == ({"demucs": "cuda", "transcriber": None}, ["demucs", "timing"])
    assert P._take_stages(Run(Path("x"), False, {"runs": "no"})) == (None, None)
