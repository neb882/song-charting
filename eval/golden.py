"""Golden charts: the reference set built before and after a change, so a change that moves a chart it was not meant
to touch is seen (DESIGN.md 3.6). Run from the root of a checkout (Linux or WSL):

    python -m eval.golden run --out DIR [--code CHECKOUT] [--rerun drums,bass,sections,guitar] [--songs id,id]
                              [--refs DIR] [--work DIR] [--stems DIR] [--threads N]
                              [--engine fretformer2 | --engine-files DIR [--make-engine-files]]
    python -m eval.golden diff OLD NEW --expect PARTS [--accept-drop PART=SIZE,...] [--out DIR]
    python -m eval.golden rescore DIR [--refs DIR]

**run** builds every song of the reference set with `songcharter chart` from the checkout `--code` (default: this
one): every level (--levels all), one guitar take, no preview, on the CPU. It writes the song folders to <out>/<id>/
(<id>.failed when the gate fails) and <out>/summary.json:
  * `songs`: for each song, its build's exit status and gate (`gate_kinds`: its issues counted per kind, warnings
    too, report.json's gate.by_kind), and for each part and difficulty the number of onsets (a chord is one), of
    notes and the track's hash as Clone Hero reads the folder (scan-chart through
    eval/scorer/scan_notes.cjs: its calculateTrackHash, which covers the tempo map, the star power, solos and drum
    fills and every note's tick, length, type and flags); for the songs with a human chart, eval/scorer/score.py's
    F1@50 and F1@100 of every part and difficulty both charts have, and the beat F1;
  * `code` and `options`: the commit that built the charts (and the tracked files it had changed) and how;
  * `run`: everything else, which differs from run to run: the time per song and per stage, the engines that ran,
    the paths. Two runs of one commit give the same summary but for `run`.
Logs go to <out>/logs/, score.py's full output to <out>/scores/.

  * **The kept work folders.** The heavy stages run once per song, into <work>/<id> (a `songcharter chart --work`
    folder kept outside the repository; default $SONGCHARTER_GOLDEN/work, else <user cache>/golden/work), when a run
    first finds it missing or
    unfinished ("cold"). Its stems are first hard-linked (never copied) from `--stems`, a separation cache of
    separate.py (<key>/<stem>.wav and info.json), when that holds the stems of this decode under the key the build
    will look for; else the build separates. autochart's scratch folder goes once the take is built (the take stays
    cached by its take.json). golden.json, written last, marks the folder finished.
  * **Each build has a work folder of its own,** <work>/.runs/<run>/<id>, made from the kept one: the decode and the
    stems hard-linked (the build only reads them), every engine's folder copied (an engine whose cache misses writes
    its files in place, which must never reach the kept ones). So two runs, from one checkout or two, at once or one
    after the other, never write into a kept folder; a lock per song orders them while a kept folder is made or read.
    Every file of the kept folder is checked unchanged after the build (an error otherwise), and the run's folder is
    deleted. The build's per-user cache is an empty folder of the run's, so its pruning touches nothing.
  * **--rerun** runs the named engines again for this run (their folders are left out of the run's folder), because
    the engines' caches are keyed by their inputs and settings, not by their code: a change to an engine's code shows
    only with it, and only when both runs rerun it (otherwise one side's output is the kept folders' commit's, which
    `diff` flags). The kept folders stay as they are. An engine whose kept cache does not answer (this commit changed
    its inputs or settings) also runs, in the run's folder, and `run` says so. For every engine not rerun, `run`
    checks with git whether its files (ENGINE_FILES) differ between the commit that made the kept folder and the
    code it builds; when they do, its output is not this code's: `run` says so loudly and `diff` flags it.
  * **The sections backend** of every build must be the kept folder's (allin1, or librosa when allin1's Python is
    not found): a build whose sections came from another one stops the run (exit 2), because every star power phrase
    and solo would move.
  * **--engine**: who charts guitar and bass, as `songcharter chart`'s own option, and each engine's golden charts are a
    run of their own. The build is always told which, whatever the checkout's default is.
  * **fretformer3, the new engine** (the default, as songcharter's since 0.6.0): guitar and bass are its, on its beats;
    the drums, the sections and the stems are the kept folders' as ever. Its own output is kept apart, in
    --engine-files (default: beside --work, its name with "-fretformer3" after it), <id>/f3/ there with a golden.json, as
    a machine that was restarted need not write the same bytes again. So a run never starts the engine by itself: a song
    without kept files stops it before anything is built (exit 2), but with --make-engine-files the engine runs for
    such a song and what it wrote is kept. Every run is fed from the kept files, through the module that reads them,
    which takes them only for the same decode, program, models and settings. So the engine folder ($SONGCHARTER_AUTOCHART) has to be the one that made
    them. `run` says which engine files it read (`engine_files`, a hash), and `diff` flags two runs that read different
    ones, or that were made with different engines. Its stage is called guitar: `--rerun guitar` runs it again, for this
    run only, and there is no bass to rerun.
  * **fretformer2, the engine from 0.5**: its guitar take and bass are in the kept work folders, which it makes. A
    checkout from before there were two has no --engine: it is built without, and only as this engine.
  * **The output folder** is locked first and cleared of what an earlier run or diff left there (summary.json,
    report.md, report.json, logs/, scores/, the song folders its summary names) before anything else is checked, so a
    run that is refused, fails or is killed leaves no summary for a diff to read.
  * **One heavy job at a time:** once its checks pass, a run waits for the dev machine's heavy-job lock (heavy()),
    the one tools/heavy.sh takes for the suite, an install or a real chart, and says who holds it.
  * Exit status: 0 every song built (a failed gate is recorded, not an error); 1 a song's build failed or a kept
    folder changed; 2 bad input or environment (a missing reference set, scan-chart or node, an output folder in use
    or that is a file, another sections backend); 3 a bug (with its traceback); 130 interrupted.

**The stress set** (eval/stress.py, DESIGN.md 3.3) runs the same way: `run --refs $EVAL_DATA/stress` builds its songs
(each one's primary human chart is the one scored here; eval/stress.py score scores the others), with its kept
folders in $SONGCHARTER_GOLDEN/stress-work (the default when --refs is a folder named `stress`), apart from the
golden set's.

**diff** compares two summaries (files, or the folders holding them). `--expect` names the parts the change was
meant to touch: `guitar`, `bass:hard`, ... (comma-separated), or `none`. A part and difficulty whose hash changed (or
that appeared or vanished, or whose song's chart delay changed) is "changed" when expected, else UNEXPECTED; so is a
song missing from either, or scored against its human chart in one run only (WORSE then says nothing of it), or whose
build's exit status or gate changed, or whose gate finds a kind of issue it did not find in the old run
(`warning:ladder`, ...: a chart with one passes the gate, so it shows here; an old summary that does not record the
kinds is only noted). So are, for the runs as a whole, an engine rerun in one run and not the other, an engine that
answered from a kept folder its code no longer matches, and a sections backend that differs between the runs (named
above the verdict). Writes report.md and report.json (default:
beside NEW's summary): a table per song (status, onsets old -> new, F1@50 old -> new) and the F1 pooled over the
songs per part and difficulty (2 x matched onsets over reference plus candidate onsets), each beside the metronome's
(score.py's: a note on every 8th or 16th of the human's tempo map).

  * **WORSE** is apart from UNEXPECTED: a part and difficulty whose pooled F1@50, or the pooled beat F1, fell by more
    than 0.002, whether --expect names it or not. A part one song lost counts there as nothing matched where the
    human charted it. Where no human did, no F1 falls: every part that is gone is named beside the verdict, for the
    reader to judge whether it was meant to go. When no song was scored in both runs, that is said too. A fall that is
    meant is let through with `--accept-drop guitar:expert=0.01` (a part, a part:difficulty or `beat`, and the most it
    may fall; report.json keeps who was let through and how far). What an expected change did to the pooled F1s is
    printed even when all is well.
  * Notes that did not change (one hash) whose F1 moved are noted: the scorer or the alignment moved it.

Exit 0, or 1 when anything is UNEXPECTED or WORSE, 2 when the summaries cannot be compared.

**rescore** reads and scores the song folders of an earlier run again with this checkout's scorer, building nothing, and
writes its scores/ and summary.json anew: for a base made with an older scorer, whose numbers diff could not compare.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import inspect
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

FORMAT = 1                                  # summary.json's format: bump it when a field's meaning changes
KEPT_FORMAT = 1                             # a kept folder's layout (its KEPT marker): bump it to make them again
PARTS = ("guitar", "bass", "drums")
LEVELS = ("expert", "hard", "medium", "easy")
WORSE = 0.002                               # diff: a pooled F1 that fell by more than this is WORSE
ENGINES = ("drums", "bass", "sections", "guitar")   # what --rerun may name
# the files each engine's output depends on, besides its inputs and settings (which its cache key holds): when they
# differ between the commit that made a kept folder and the code a run builds, the kept output is not that code's
ENGINE_FILES = {
    "drums": ("songcharter/engines/adtof.py", "songcharter/engines/drumlanes.py", "songcharter/beatgrid.py",
              "songcharter/chart.py", "songcharter/tempo.py", "songcharter/ini.py"),
    "bass": ("songcharter/engines/bass.py", "songcharter/chart.py", "songcharter/tempo.py", "songcharter/timed.py"),
    "sections": ("songcharter/engines/sections.py", "songcharter/engines/allin1_runner.py", "songcharter/sections.py"),
    "guitar": ("songcharter/engines/autochart.py", "songcharter/engines/stitch.py"),   # autochart's install and
                                                                                       # driver: in the take's key
}
NEW_ENGINE = "fretformer3"                  # run --engine: songcharter chart's own words (pipeline.ENGINES)
OLD_ENGINE = "fretformer2"
RUN_ENGINES = (OLD_ENGINE, NEW_ENGINE)
NEW_ENGINE_FILES = ("songcharter/engines/fretformer3.py", "songcharter/engines/fretformer3_settings.json",
                    "songcharter/engines/fretformer3_threads.cjs")   # as ENGINE_FILES; its program and models: in its key
TEST_SONG = "test_song"                     # the reference set's song with no human chart
KEPT = "golden.json"                        # in a kept work folder: it is finished, and who made it
RUNS = ".runs"                              # <work>/.runs/<run>/: each run's own work folders
SCAN_NOTES = HERE / "scorer" / "scan_notes.cjs"
SCORE = HERE / "scorer" / "score.py"
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS")
HEAVY_LOCK = "/dev/shm/songcharter-heavy.lock"    # tools/heavy.sh's: one heavy job at a time on a dev machine


class Refused(Exception):
    """Bad input or environment: exit 2."""


# ------------------------------------------------------------------------------------------------ the reference set

@dataclass(frozen=True)
class Song:
    id: str
    folder: Path       # <refs>/<id>: input.wav, and ref/ (the human chart) where there is one
    title: str
    artist: str
    has_ref: bool

    @property
    def input(self) -> Path:
        return self.folder / "input.wav"


def reference_set(refs: Path, only: tuple[str, ...] = ()) -> list[Song]:
    """The songs of refs/songs.json (those with a human chart), then the test song when refs/test_song/input.wav
    exists; only the ids in `only` when given."""
    try:
        listed = json.loads((refs / "songs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"no reference set in {refs} ({type(e).__name__}: {e}): give --refs, or set EVAL_DATA") from e
    songs = [Song(s["id"], refs / s["id"], s.get("title") or s["id"], s.get("artist") or "Unknown",
                  (refs / s["id"] / "ref").is_dir()) for s in listed]
    if (refs / TEST_SONG / "input.wav").is_file():
        songs.append(Song(TEST_SONG, refs / TEST_SONG, TEST_SONG, "Unknown", False))
    if only:
        unknown = sorted(set(only) - {s.id for s in songs})
        if unknown:
            raise Refused(f"not in the reference set: {', '.join(unknown)}")
        songs = [s for s in songs if s.id in only]
    missing = [str(s.input) for s in songs if not s.input.is_file()]
    if missing:
        raise Refused(f"missing: {', '.join(missing)}")
    return songs


def default_work(refs: Path) -> str:
    """The kept folders' folder under $SONGCHARTER_GOLDEN for a set: `stress-work` for the stress set (a --refs folder
    named stress), else `work`, so the two sets' kept folders never mix."""
    return "stress-work" if refs.name == "stress" else "work"


def checkout(code: Path) -> dict:
    """The checkout's commit, branch (None when detached) and the tracked files it has changed (git's view; None
    outside git)."""
    def git(*args: str) -> str | None:
        p = subprocess.run(["git", "-C", str(code), *args], capture_output=True, text=True)
        return p.stdout if p.returncode == 0 else None
    status = git("status", "--porcelain", "--untracked-files=no") or ""  # "XY path": not stripped, X may be a space
    branch = (git("rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    return {"commit": (git("rev-parse", "HEAD") or "").strip() or None,
            "branch": None if branch in ("", "HEAD") else branch,
            "dirty": [line[3:] for line in status.splitlines() if line.strip()]}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ files and locks

@contextmanager
def locked(path: Path, wait: bool = True) -> Iterator[None]:
    """An exclusive lock on the file `path` (made if missing) while the block runs; with wait False, Refused when
    another process holds it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as e:
            raise Refused(f"{path} is locked: another run is using this output folder") from e
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


@contextmanager
def heavy(what: str) -> Iterator[None]:
    """One heavy job at a time on a dev machine that several agents share (docs/PIPELINE.md, Long runs): tools/heavy.sh's
    lock ($SONGCHARTER_HEAVY_LOCK, default /dev/shm/songcharter-heavy.lock) while the block runs, waiting for it and
    naming its holder (<lock>.who) when another job has it. Not taken when tools/heavy.sh already holds it for this
    job ($SONGCHARTER_HEAVY_HELD), or when $SONGCHARTER_HEAVY_LOCK is "off"."""
    where = os.environ.get("SONGCHARTER_HEAVY_LOCK") or HEAVY_LOCK
    if where == "off" or os.environ.get("SONGCHARTER_HEAVY_HELD"):
        yield
        return
    path = Path(where)
    who = path.with_name(path.name + ".who")
    with open(path, "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            try:
                holder = who.read_text(encoding="utf-8").strip() or "?"
            except OSError:
                holder = "?"
            print(f"golden: waiting for the heavy-job lock {path}, held by: {holder}", file=sys.stderr, flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        who.write_text(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {what}\n",
                       encoding="utf-8")
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def manifest(folder: Path) -> dict[str, tuple[int, int, int]]:
    """Every file under `folder`: relative path -> (size, mtime in ns, inode). Any write or replacement shows."""
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not p.is_symlink():
            st = p.stat()
            out[p.relative_to(folder).as_posix()] = (st.st_size, st.st_mtime_ns, st.st_ino)
    return out


def write_json(path: Path, data) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------------------------------------ the kept folders

def seed_stems(song: Song, kept: Path, stems: Path) -> dict:
    """Hard-link the stems of this song's decode from the separation cache `stems` into kept/stems/<key>/, the folder
    the build's separation looks in, when `stems` has them under the key the build will compute (separate.py's
    cache_key of the decode with separate()'s defaults), its info.json says they were made on the CPU (the build's
    device: stems made on CUDA would be separated again, over the links) and every stem there is whole. What was done,
    and why not."""
    import soundfile as sf

    from songcharter import audio as A
    from songcharter import separate as SEP
    mix = A.decode(song.input)
    p = inspect.signature(SEP.separate).parameters
    model = p["model"].default
    key = SEP.cache_key(mix, model, SEP.MODELS[model].revision, p["seed"].default, p["shifts"].default,
                        p["overlap"].default)
    frames, src, dst = mix.shape[1], stems / key, kept / "stems" / key
    del mix
    info = read_json(src / "info.json")
    if not info or not info.get("stems"):
        return {"key": key, "linked": [], "why": f"no stems for key {key} in {stems}"}
    made = (info.get("info") or {}).get("device") if isinstance(info.get("info"), dict) else None
    if made != "cpu":   # the CPU build would not take them, and would separate again over the links (re-review R2)
        return {"key": key, "linked": [], "why": f"the stems in {src} were made on {made or 'an unknown device'}, "
                                                 "not the CPU the build runs on"}
    names = list(info["stems"])
    for n in names:
        f = src / f"{n}.wav"
        if not f.is_file() or sf.info(str(f)).frames != frames:
            return {"key": key, "linked": [], "why": f"{f} is missing or not as long as the decode"}
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "info.json").unlink(missing_ok=True)
    for n in names:
        target = dst / f"{n}.wav"
        if target.exists() and os.path.samefile(target, src / f"{n}.wav"):
            continue
        target.unlink(missing_ok=True)
        try:
            os.link(src / f"{n}.wav", target)
        except OSError as e:  # another file system: a copy would cost the disk the links save
            raise Refused(f"cannot hard-link {src / f'{n}.wav'} into {dst} ({e}): keep --work on the file system of "
                          f"--stems, or leave --stems out") from e
    shutil.copyfile(src / "info.json", dst / "info.json")  # last: separate() takes info.json as the hit
    return {"key": key, "linked": names, "from": str(src)}


def finished(kept: Path) -> dict | None:
    """The kept folder's KEPT marker when it is finished (the marker and the decode there), else None."""
    m = read_json(kept / KEPT)
    return m if m is not None and m.get("golden") == KEPT_FORMAT and (kept / "decode.wav").is_file() else None


def private_folder(kept: Path, folder: Path, rerun: tuple[str, ...]) -> None:
    """The build's own work folder, from the kept one: the decode and the stems (WAV) hard-linked, which the build
    only reads; the rest copied, every engine's folder but those to rerun and autochart's scratch folder."""
    folder.mkdir(parents=True)
    for p in sorted(kept.iterdir()):
        if p.name in (KEPT, "pipeline.json", "assemble.json") or p.name in rerun or p.name.startswith("."):
            continue
        if p.is_dir():
            if p.name == "stems":
                for src in sorted(p.rglob("*")):
                    dst = folder / "stems" / src.relative_to(p)
                    if src.is_dir():
                        dst.mkdir(parents=True, exist_ok=True)
                    elif src.suffix == ".wav":
                        os.link(src, dst)
                    else:
                        shutil.copy2(src, dst)
            else:
                shutil.copytree(p, folder / p.name,
                                ignore=lambda d, names: ["work"] if Path(d).name == "guitar" else [])
        elif p.name == "decode.wav":
            os.link(p, folder / p.name)
        else:
            shutil.copy2(p, folder / p.name)


# ------------------------------------------------------------------------------------------------ scan and score

def node() -> str:
    exe = os.environ.get("SONGCHARTER_NODE") or shutil.which("node")
    if not exe:
        raise Refused("node is not on PATH (or set SONGCHARTER_NODE): scan-chart runs under it")
    return exe


def scan_chart_script() -> Path:
    """The scan.cjs whose folder holds scan-chart: $SONGCHARTER_SCAN_CHART, else this checkout's tools/scan-chart."""
    script = Path(os.environ.get("SONGCHARTER_SCAN_CHART") or ROOT / "tools" / "scan-chart" / "scan.cjs").resolve()
    if not (script.parent / "node_modules" / "scan-chart").is_dir():
        raise Refused(f"scan-chart is not installed beside {script}: run `npm ci` in tools/scan-chart, or set "
                      "SONGCHARTER_SCAN_CHART to a scan.cjs that has it")
    return script


def scan(folder: Path, env: dict | None = None) -> dict:
    """scan_notes.cjs's reading of a song folder (scan-chart, as Clone Hero reads it)."""
    p = subprocess.run([node(), str(SCAN_NOTES), str(folder)], capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"scan_notes.cjs failed on {folder}: {p.stderr.strip()[-2000:]}")
    return json.loads(p.stdout)


def parts(scanned: dict) -> dict[str, dict[str, dict]]:
    """part -> difficulty -> onsets (distinct ticks: a chord is one), notes and the track's hash, for every guitar,
    bass and drums track that has notes."""
    out: dict[str, dict[str, dict]] = {}
    for t in scanned.get("tracks") or []:
        if t["instrument"] in PARTS and t["difficulty"] in LEVELS and t["notes"]:
            out.setdefault(t["instrument"], {})[t["difficulty"]] = {
                "onsets": len({n["tick"] for n in t["notes"]}), "notes": len(t["notes"]), "hash": t["hash"]}
    return {p: {d: out[p][d] for d in LEVELS if d in out[p]} for p in PARTS if p in out}


def song_entry(scanned: dict) -> dict:
    """What a song's scan holds besides its parts: the chart's delay (song.ini delay, else the chart's Offset, as
    score.py applies them), whether it is playable and its scan-chart issues."""
    return {"delay": scanned.get("delay") or 0, "chart_offset": scanned.get("chart_offset") or 0,
            "playable": scanned.get("playable"), "chart_issues": len(scanned.get("chartIssues") or []),
            "parse_error": scanned.get("parseError"), "parts": parts(scanned)}


def _prf(d: dict) -> dict:
    return {k: d[k] for k in ("f1", "precision", "recall", "matched", "n_ref", "n_cand")}


def score(song: Song, folder: Path, out_json: Path, env: dict | None = None) -> dict:
    """score.py against the song's human chart: F1@50 and F1@100 per part and difficulty both charts have, the
    metronome's beside them, the beat F1 and the audio alignment's lag."""
    p = subprocess.run([sys.executable, str(SCORE), "--ref", str(song.folder), "--cand", str(folder), "--input",
                        str(song.input), "--out", str(out_json)], capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise RuntimeError(f"score.py failed on {song.id}: {p.stderr.strip()[-2000:]}")
    d = json.loads(out_json.read_text(encoding="utf-8"))
    tracks: dict[str, dict[str, dict]] = {}
    for key, t in sorted(d["tracks"].items()):
        part, level = key.split("/")
        beside = t.get("metronome") or {}
        tracks.setdefault(part, {})[level] = {"f1_50": _prf(t["onset_50ms"]), "f1_100": _prf(t["onset_100ms"]), **{
            f"metronome_{ms}": _prf(beside[k]) for ms in (50, 100) if beside.get(k := f"onset_{ms}ms")}}
    beat = (d.get("tempo_map") or {}).get("beat_f1_70ms")
    return {"tracks": tracks, "beat_f1": _prf(beat) if beat else None, "lag_ms": d["alignment"]["lag_ms"],
            "warnings": d.get("warnings") or []}


# ------------------------------------------------------------------------------------------------ run

@dataclass
class Context:
    """One run's settings, and the three steps tests stand in for: the build (`chart`: songcharter chart's argv
    after the Python, the environment, a log; its exit status), `scan` and `score`."""
    out: Path
    work: Path
    code: Path
    refs: Path
    stems: Path | None = None
    rerun: tuple[str, ...] = ()
    engine: str = OLD_ENGINE
    engine_files: Path | None = None   # the new engine's kept files, <id>/f3 (default: beside `work`)
    make_engine_files: bool = False    # the engine runs for a song that has none, and what it wrote is kept
    threads: int | None = None
    env: dict = field(default_factory=dict)
    runs: Path | None = None     # <work>/.runs/<this run>
    checked: dict = field(default_factory=dict)  # kept commits -> stale(), so each is checked once a run
    say: Callable[[str], None] = lambda line: print(line, file=sys.stderr, flush=True)
    chart: Callable[..., int] | None = None
    scan: Callable[..., dict] = scan
    score: Callable[..., dict] = score

    def __post_init__(self) -> None:
        if self.engine_files is None:
            self.engine_files = self.work.with_name(f"{self.work.name}-{NEW_ENGINE}")

    @property
    def new_engine(self) -> bool:
        return self.engine == NEW_ENGINE

    def build(self, args: list[str], log: Path) -> int:
        if self.chart is not None:
            return self.chart(args, self.env, log)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"$ {sys.executable} {' '.join(args)}\n")
            f.flush()
            return subprocess.run([sys.executable, *args], cwd=str(self.code), env=self.env, stdout=f,
                                  stderr=subprocess.STDOUT).returncode


def engine_args(code: Path, engine: str) -> list[str]:
    """The checkout's own words for `engine`: always named, as its default may be either; a checkout from before there
    were two engines (its cli.py has no --engine) is the old one's, with nothing to say."""
    try:
        knows = '"--engine"' in (code / "songcharter" / "cli.py").read_text(encoding="utf-8")
    except OSError:
        knows = True
    if not knows and engine == NEW_ENGINE:
        raise Refused(f"{code} has no --engine: it is from before there were two, so give --engine {OLD_ENGINE}")
    return ["--engine", engine] if knows else []


def chart_args(song: Song, out: Path, work: Path, every_level: bool, threads: int | None,
               engine: Sequence[str]) -> list[str]:
    """`songcharter chart` for golden: one take, no preview, the CPU, and every level for the summary's builds;
    `engine` is engine_args'."""
    args = ["-m", "songcharter.cli", "chart", str(song.input), "--out", str(out), "--work", str(work),
            "--takes", "1", "--device", "cpu", "--no-preview", "--title", song.title, "--artist", song.artist]
    args += ["--levels", "all"] if every_level else []
    args += ["--threads", str(threads)] if threads else []
    return [*args, *engine]


def _stages(pipeline: dict | None) -> list[dict]:
    return [{"stage": s["stage"], "seconds": s["seconds"], "cached": s["cached"],
             **({"backend": s["backend"]} if s.get("backend") else {})} for s in (pipeline or {}).get("stages") or []]


def _backend(stages: list[dict]) -> str | None:
    """The sections stage's backend (allin1 or librosa), if it ran."""
    return next((s.get("backend") for s in stages if s["stage"] == "sections"), None)


def stale_engines(code: Path, kept: str | None, rerun: tuple[str, ...]) -> dict[str, str]:
    """For every engine not rerun: "changed" when its ENGINE_FILES differ between the commit `kept` (which made the
    kept folder) and the checkout `code` as it is (uncommitted changes included), "unchanged", or "unknown" (no
    commit, or git cannot tell)."""
    return {engine: _files_since(code, kept, files) for engine, files in ENGINE_FILES.items() if engine not in rerun}


def _files_since(code: Path, kept: str | None, files: tuple[str, ...]) -> str:
    if not kept:
        return "unknown"
    p = subprocess.run(["git", "-C", str(code), "diff", "--quiet", kept, "--", *files], capture_output=True)
    return {0: "unchanged", 1: "changed"}.get(p.returncode, "unknown")


def stale(ctx: Context, kept: str | None, engine_kept: str | None) -> dict[str, str]:
    """stale_engines for the engines this run reads: with the new engine its files, made by the commit `engine_kept`,
    stand for the guitar's, and today's guitar and bass are not read."""
    out = stale_engines(ctx.code, kept, ctx.rerun)
    if ctx.new_engine:
        out = {e: v for e, v in out.items() if e not in ("guitar", "bass")}
        if "guitar" not in ctx.rerun:
            out["guitar"] = _files_since(ctx.code, engine_kept, NEW_ENGINE_FILES)
    return out


def _ran(stages: list[dict]) -> list[str]:
    """The heavy stages that ran rather than answering from their cache."""
    return [s["stage"] for s in stages if s["stage"] in ("decode", "separate", *ENGINES) and not s["cached"]]


def _why(engine: str, backend: str | None, kept_backend: str | None, env: dict, new: bool = False) -> str:
    """Why an engine's kept output did not answer, and what to do: for `run`'s refusal."""
    if engine == "sections" and backend == "librosa" and kept_backend != "librosa":
        where = env.get("SONGCHARTER_ALLIN1_PYTHON")
        return (f"the sections fell back to librosa (the kept folder's came from {kept_backend or 'allin1'}): "
                + (f"SONGCHARTER_ALLIN1_PYTHON={where} has no working allin1" if where
                   else "SONGCHARTER_ALLIN1_PYTHON is not set") + "; set it as when the kept folders were made")
    if engine == "guitar" and new:
        return (f"the new engine's kept files did not answer (another program, model or setting: SONGCHARTER_AUTOCHART="
                f"{env.get('SONGCHARTER_AUTOCHART')}); point SONGCHARTER_AUTOCHART at the engine folder that made them, "
                "give another --engine-files, or pass --rerun guitar to both runs")
    if engine == "guitar":
        return (f"autochart's kept take did not answer (another install, driver or setting: SONGCHARTER_AUTOCHART="
                f"{env.get('SONGCHARTER_AUTOCHART')}); point SONGCHARTER_AUTOCHART at the install that made the kept "
                "takes, or pass --rerun guitar to both runs")
    if engine in ("decode", "separate"):
        return (f"the {engine} did not answer from the kept folder (the decode's samples or the separation's settings "
                "differ): the kept stems do not fit this code; delete the kept folders to make them again")
    return (f"the {engine} engine's kept output did not answer (its settings, version, weights or libraries differ "
            f"from the kept folder's): pass --rerun {engine} to both runs if this code changed it on purpose")


def _tail(log: Path, n: int = 6) -> str:
    try:
        return "\n".join(log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-n:])
    except OSError:
        return ""


def prepare(song: Song, kept: Path, ctx: Context, log: Path) -> dict:
    """Make the kept folder of a song: stems from --stems where they fit, then a build into it (Expert only, its
    output thrown away), autochart's scratch folder deleted, the KEPT marker written last. The caller holds the
    song's lock."""
    t0 = time.perf_counter()
    kept.mkdir(parents=True, exist_ok=True)
    (kept / KEPT).unlink(missing_ok=True)
    seeded = seed_stems(song, kept, ctx.stems) if ctx.stems else None
    if seeded is not None:
        ctx.say(f"  {song.id}: stems " + (f"hard-linked from {seeded['from']}" if seeded["linked"]
                                          else f"not seeded ({seeded['why']}): the build separates"))
    out = ctx.runs / f"prepare-{song.id}"
    code = ctx.build(chart_args(song, out, kept, False, ctx.threads, engine_args(ctx.code, OLD_ENGINE)), log)
    for f in (out, out.with_name(out.name + ".failed")):
        shutil.rmtree(f, ignore_errors=True)
    if code not in (0, 1):
        raise RuntimeError(f"{song.id}: songcharter chart exited {code} making the kept folder {kept} (see {log}):\n"
                           f"{_tail(log)}")
    stages = _stages(read_json(kept / "pipeline.json"))
    scratch = kept / "guitar" / "work"
    if scratch.is_dir():
        shutil.rmtree(scratch)
    marker = {"golden": KEPT_FORMAT, "song": song.id, "code": checkout(ctx.code),
              "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.perf_counter() - t0, 1),
              "stems": seeded, "stages": stages}
    write_json(kept / KEPT, marker)
    return marker


def engine_finished(kept: Path) -> dict | None:
    """The new engine's kept files' marker when they are whole, else None."""
    m = read_json(kept / KEPT)
    return m if m is not None and m.get("golden") == KEPT_FORMAT and (kept / "f3" / "beats.json").is_file() else None


def keep_engine_files(song: Song, made: Path, kept: Path, ctx: Context, stages: list[dict]) -> dict:
    """What the new engine wrote into a build's work folder (`made`: its f3/, without its scratch) kept for later runs;
    the marker last. The caller holds the song's lock."""
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir(parents=True)
    shutil.copytree(made, kept / "f3", ignore=lambda d, names: ["work"] if Path(d) == made else [])
    marker = {"golden": KEPT_FORMAT, "song": song.id, "engine": NEW_ENGINE, "code": checkout(ctx.code),
              "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "seconds": next((s["seconds"] for s in stages if s["stage"] == "guitar"), None)}
    write_json(kept / KEPT, marker)
    return marker


def engine_hash(kept: Path) -> str:
    """One hash over the notes and beats the new engine wrote for a song (not take.json, which has the seconds, nor its
    scratch)."""
    files = sorted(p for p in (kept / "f3").rglob("*") if p.is_file() and p.name != "take.json"
                   and kept / "f3" / "work" not in p.parents)
    text = "".join(f"{p.relative_to(kept).as_posix()} {sha256(p)}\n" for p in files)
    return hashlib.sha256(text.encode()).hexdigest()


def build_song(song: Song, ctx: Context, logs: Path) -> tuple[dict, dict]:
    """Build one song into ctx.out/<id> from its own work folder, then scan and score it: (its `songs` entry, its
    `run` entry)."""
    t0 = time.perf_counter()
    kept, log = ctx.work / song.id, logs / f"{song.id}.log"
    log.unlink(missing_ok=True)
    timing: dict = {"cold": None}
    with locked(ctx.work / f"{song.id}.lock"):
        marker = finished(kept)
        if marker is None:
            ctx.say(f"  {song.id}: no finished kept folder in {kept}: making it (the heavy stages run)")
            marker = timing["cold"] = prepare(song, kept, ctx, log)
        private = ctx.runs / song.id
        private_folder(kept, private, (*ctx.rerun, "guitar", "bass") if ctx.new_engine else ctx.rerun)
        before = manifest(kept)
        engine_kept = ctx.engine_files / song.id
        engine_marker = engine_finished(engine_kept) if ctx.new_engine else None
        engine_before = manifest(engine_kept) if engine_marker else None
        if engine_marker and "guitar" not in ctx.rerun:
            shutil.copytree(engine_kept / "f3", private / "f3")
        kept_backend = _backend(_stages(read_json(kept / "pipeline.json")))
    kept_from = (marker.get("code") or {}).get("commit")
    engine_cold = ctx.new_engine and ctx.make_engine_files and engine_marker is None
    if engine_cold:
        ctx.say(f"  {song.id}: none of the new engine's files in {engine_kept}: it runs, and they are kept")
    # files this very run makes are this code's
    engine_from = ((engine_marker or {"code": checkout(ctx.code)}).get("code") or {}).get("commit") if ctx.new_engine else None
    made_by = (kept_from, engine_from, engine_cold)
    if made_by not in ctx.checked:
        ctx.checked[made_by] = stale(ctx, kept_from, engine_from)
        if engine_cold and "guitar" in ctx.checked[made_by]:
            ctx.checked[made_by]["guitar"] = "unchanged"
        changed = [e for e, v in ctx.checked[made_by].items() if v == "changed"]
        if changed:
            k = _short(engine_from if changed == ["guitar"] and ctx.new_engine else kept_from)
            ctx.say(f"  WARNING: {', '.join(changed)}: the code here differs from {k}'s, which made the kept folders, "
                    f"and is not rerun: its output is {k}'s. Pass --rerun {','.join(changed)} to both runs (diff flags "
                    "this)")
    out = ctx.out / song.id
    failed = out.with_name(out.name + ".failed")
    for f in (out, failed):
        shutil.rmtree(f, ignore_errors=True)
    t1 = time.perf_counter()
    code = ctx.build(chart_args(song, out, private, True, ctx.threads, engine_args(ctx.code, ctx.engine)), log)
    timing["build_seconds"] = round(time.perf_counter() - t1, 1)
    pipeline = read_json(private / "pipeline.json")
    if pipeline is not None:
        write_json(logs / f"{song.id}.pipeline.json", pipeline)
    stages = _stages(pipeline)
    ran = _ran(stages)
    backend = _backend(stages)
    timing.update(stages=stages, ran=ran, unasked=[e for e in ran if e not in ctx.rerun and not (engine_cold and e == "guitar")],
                  kept_from=kept_from, kept_at=marker.get("at"), stale=ctx.checked[made_by], sections_backend=backend)
    unasked = timing["unasked"]
    if unasked:
        raise Refused(f"{song.id}: {', '.join(unasked)} ran without being asked: "
                      + "; ".join(_why(e, backend, kept_backend, ctx.env, ctx.new_engine) for e in unasked)
                      + ". Its output would not be the kept folder's, so the charts would differ for that reason "
                      "alone; the run stops here, with no summary")
    if backend and kept_backend and backend != kept_backend:  # sections rerun: asked for, but say so
        ctx.say(f"  WARNING: {song.id}: the sections came from {backend}, the kept folder's from {kept_backend}")
    elif backend == "librosa":
        ctx.say(f"  WARNING: {song.id}: the sections came from the librosa fallback, not allin1")
    after = manifest(kept)
    if after != before:
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        raise RuntimeError(f"{song.id}: the kept folder {kept} changed during the build: {', '.join(changed[:8])}")
    if ctx.new_engine:
        if engine_marker and manifest(engine_kept) != engine_before:
            raise RuntimeError(f"{song.id}: the new engine's kept files in {engine_kept} changed during the build")
        if engine_cold and code in (0, 1):
            with locked(ctx.work / f"{song.id}.lock"):
                if engine_finished(engine_kept) is None:   # another run may have kept them meanwhile
                    keep_engine_files(song, private / "f3", engine_kept, ctx, stages)
        timing.update(engine_cold=engine_cold, engine_from=engine_from)
        if (private / "f3" / "beats.json").is_file():
            timing["engine_files"] = engine_hash(private)
    shutil.rmtree(private)
    entry: dict = {"has_ref": song.has_ref, "exit": code, "gate_ok": None, "folder": None}
    folder = out if out.is_dir() else failed if failed.is_dir() else None
    if code in (0, 1) and folder is not None:
        entry.update(gate_ok=code == 0, folder=folder.name,
                     gate_kinds=((read_json(folder / "report.json") or {}).get("gate") or {}).get("by_kind"))
        t1 = time.perf_counter()
        entry.update(song_entry(ctx.scan(folder, ctx.env)))
        timing["scan_seconds"] = round(time.perf_counter() - t1, 1)
        if song.has_ref:
            t1 = time.perf_counter()
            (ctx.out / "scores").mkdir(exist_ok=True)
            got = ctx.score(song, folder, ctx.out / "scores" / f"{song.id}.score.json", ctx.env)
            entry.update(scores=got["tracks"], beat_f1=got["beat_f1"], lag_ms=got["lag_ms"])
            timing["score_seconds"] = round(time.perf_counter() - t1, 1)
    else:
        entry["error"] = _tail(log)
    timing["seconds"] = round(time.perf_counter() - t0, 1)
    return entry, timing


def rescore(folder: Path, refs: Path | None = None, env: dict | None = None, scanner=scan, scorer=score,
            say: Callable[[str], None] = print) -> dict:
    """The run in `folder` read and scored again from its song folders by this checkout's scorer; its new summary."""
    summary, file = load_summary(folder)
    refs = refs or Path((summary.get("run") or {}).get("refs") or "")
    kept = [(sid, folder / e["folder"]) for sid, e in summary["songs"].items() if e.get("folder")]
    gone = [str(f) for sid, f in kept if not f.is_dir()] + [
        str(refs / sid / "ref") for sid, _ in kept if summary["songs"][sid].get("has_ref")
        and not (refs / sid / "ref").is_dir()]
    if gone:
        raise Refused(f"nothing was scored again: no {', no '.join(gone)}")
    (folder / "scores").mkdir(exist_ok=True)
    for sid, f in kept:
        entry = summary["songs"][sid]
        entry.update(song_entry(scanner(f, env)))
        if entry.get("has_ref"):
            got = scorer(Song(sid, refs / sid, sid, "", True), f, folder / "scores" / f"{sid}.score.json", env)
            entry.update(scores=got["tracks"], beat_f1=got["beat_f1"], lag_ms=got["lag_ms"])
        say(f"  {sid}: scored again")
    summary["tools"] = tools()
    summary.setdefault("run", {})["rescored"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **checkout(ROOT)}
    write_json(file, summary)
    return summary


def cmd_rescore(a: argparse.Namespace) -> int:
    folder = Path(a.folder).resolve()
    load_summary(folder)                    # refused before the lock file is made
    env = {**os.environ, "SONGCHARTER_SCAN_CHART": str(scan_chart_script())}
    with locked(folder / ".golden.lock", wait=False), heavy(f"golden rescore {folder}"):
        summary = rescore(folder, Path(a.refs).resolve() if a.refs else None, env)
    print(f"golden rescore: {len(summary['songs'])} songs; summary: {folder / 'summary.json'}")
    return 0


def tools() -> dict:
    """What read and scored the charts."""
    return {"scan_chart": _scan_chart_version(), "scan_notes_sha256": sha256(SCAN_NOTES), "score_sha256": sha256(SCORE)}


def _clear_stale_runs(runs: Path) -> None:
    """Remove the run folders a killed run left (<pid>-<hex>, its process gone)."""
    for d in sorted(runs.iterdir()) if runs.is_dir() else []:
        try:
            os.kill(int(d.name.split("-")[0]), 0)
        except (ValueError, ProcessLookupError):
            shutil.rmtree(d, ignore_errors=True)
        except PermissionError:  # alive, another user's
            pass


def _apart(a: Path, b: Path) -> bool:
    return a != b and a not in b.parents and b not in a.parents


def clear_out(out: Path) -> list[str]:
    """Delete what an earlier run or diff left in the output folder: summary.json, report.md and report.json, logs/,
    scores/ and the song folders (and their .failed) the summary names; only when the folder is golden's (its lock
    file, a golden summary or a golden report is there), so a folder of the person's loses nothing. What went."""
    summary, report = read_json(out / "summary.json"), read_json(out / "report.json")
    ours = (out / ".golden.lock").exists() or (isinstance(summary, dict) and "golden" in summary) or (
        isinstance(report, dict) and "golden" in report and "unexpected" in report)
    if not ours:
        return []
    songs = list((summary or {}).get("songs") or {}) if isinstance(summary, dict) else []
    gone = []
    for name in ["summary.json", "summary.json.part", "report.md", "report.json", "logs", "scores",
                 *(f"{sid}{x}" for sid in songs for x in ("", ".failed"))]:
        f = out / name
        if f.is_dir() and not f.is_symlink():
            shutil.rmtree(f)
        elif f.exists() or f.is_symlink():
            f.unlink()
        else:
            continue
        gone.append(name)
    return gone


def run(songs: list[Song], ctx: Context, *, holding: bool = False) -> tuple[dict, int]:
    """Build, scan and score every song (the module docstring): the summary, and the exit status. The output folder
    is locked and cleared first (clear_out), unless the caller `holding` its lock has done both."""
    if not holding:
        ctx.out.mkdir(parents=True, exist_ok=True)
        with locked(ctx.out / ".golden.lock", wait=False):
            clear_out(ctx.out)
            return run(songs, ctx, holding=True)
    for a, b, what in ((ctx.out, ctx.work, "--work"), (ctx.out, ctx.refs, "--refs"), (ctx.out, ctx.code, "--code"),
                       *([(ctx.out, ctx.engine_files, "--engine-files"), (ctx.work, ctx.engine_files, "--engine-files")]
                         if ctx.new_engine else [])):
        if not _apart(a.resolve(), b.resolve()):
            raise Refused(f"{'--out' if a == ctx.out else '--work'} {a} and {what} {b} must be apart, neither inside the "
                          "other")
    engine_args(ctx.code, ctx.engine)
    if ctx.new_engine and not ctx.make_engine_files and "guitar" not in ctx.rerun:
        none = [s.id for s in songs if engine_finished(ctx.engine_files / s.id) is None]
        if none:
            raise Refused(f"no kept files of the new engine for {', '.join(none)} in {ctx.engine_files}, and a golden run "
                          "is made from kept ones: give their folder with --engine-files, or let the engine run once for "
                          "these songs and keep what it writes with --make-engine-files (3 to 6 minutes a song). The "
                          f"engine from 0.5 has golden charts of its own: --engine {OLD_ENGINE}")
    logs = ctx.out / "logs"
    logs.mkdir(exist_ok=True)
    ctx.work.mkdir(parents=True, exist_ok=True)
    _clear_stale_runs(ctx.work / RUNS)
    ctx.runs = ctx.work / RUNS / f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
    ctx.runs.mkdir(parents=True)
    ctx.env["SONGCHARTER_CACHE"] = str(ctx.runs / "cache")  # an empty cache: the build prunes nothing
    started, t0 = time.strftime("%Y-%m-%dT%H:%M:%S"), time.perf_counter()
    code, tool = checkout(ctx.code), checkout(ROOT)  # as the run starts
    results, timings, failures = {}, {}, 0
    try:
        for i, song in enumerate(songs, 1):
            ctx.say(f"[{i}/{len(songs)}] {song.id}")
            try:
                results[song.id], timings[song.id] = build_song(song, ctx, logs)
            except RuntimeError as e:
                failures += 1
                results[song.id] = {"has_ref": song.has_ref, "exit": None, "gate_ok": None, "folder": None,
                                    "error": str(e)}
                timings[song.id] = {"error": str(e)}
                ctx.say(f"  {song.id}: FAILED: {e}")
                continue
            r, t = results[song.id], timings[song.id]
            failures += r["exit"] not in (0, 1)
            ctx.say(f"  {song.id}: {_line(r, t)}")
    finally:
        shutil.rmtree(ctx.runs, ignore_errors=True)
    summary = {
        "golden": FORMAT,
        "about": "python -m eval.golden run (eval/golden.py). Everything but `run` is the same for two runs of "
                 "one commit.",
        "code": {"commit": code["commit"], "dirty": code["dirty"]},
        "options": {"levels": "all", "takes": 1, "device": "cpu", "preview": False, "rerun": list(ctx.rerun),
                    "songs": [s.id for s in songs], **({"engine": ctx.engine} if ctx.new_engine else {})},
        "tools": tools(),
        "songs": results,
        "run": {"code": {"path": str(ctx.code), "branch": code["branch"]}, "golden": {"path": str(ROOT),
                **tool}, "out": str(ctx.out), "work": str(ctx.work), "refs": str(ctx.refs),
                "stems": str(ctx.stems) if ctx.stems else None, "threads": ctx.threads,
                **({"engine_files": str(ctx.engine_files)} if ctx.new_engine else {}),
                "python": sys.executable, "started": started, "finished": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "seconds": round(time.perf_counter() - t0, 1), "songs": timings},
    }
    write_json(ctx.out / "summary.json", summary)
    return summary, 1 if failures else 0


def _line(r: dict, t: dict) -> str:
    cold = t.get("cold")
    head = (f"cold: kept folder made in {cold['seconds']:.0f} s, then " if cold else "warm: ")
    gate = {0: "gate OK", 1: "gate FAILED"}.get(r["exit"], f"exit {r['exit']}")
    ran = f"; ran {', '.join(t['ran'])}" if t.get("ran") else "; every engine cached"
    ran += ", the new engine, its files kept" if t.get("engine_cold") else ""
    unasked = f" (NOT asked: {', '.join(t['unasked'])})" if t.get("unasked") else ""
    f1 = ""
    if r.get("scores"):
        f1 = "; Expert F1@50 " + ", ".join(f"{p} {lv['expert']['f1_50']['f1']:.3f}" for p, lv in r["scores"].items()
                                          if "expert" in lv)
    return f"{head}built in {t.get('build_seconds', 0):.0f} s, {gate}{ran}{unasked}{f1}; {t['seconds']:.0f} s in all"


def _scan_chart_version() -> str | None:
    try:
        pkg = read_json(scan_chart_script().parent / "node_modules" / "scan-chart" / "package.json")
    except Refused:
        return None
    return pkg.get("version") if pkg else None


def _words(text: str) -> tuple[str, ...]:
    return tuple(w.strip().lower() for w in text.split(",") if w.strip())


def cmd_run(a: argparse.Namespace) -> int:
    """`run`: the output folder locked and cleared before anything can refuse (so no earlier summary survives a
    refused, failed or killed run), then the checks, then the run."""
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)  # a file there: FileExistsError, exit 2
    with locked(out / ".golden.lock", wait=False):
        gone = clear_out(out)
        if gone:
            print(f"golden: cleared {out} of an earlier run's {', '.join(gone[:6])}{', ...' if len(gone) > 6 else ''}",
                  file=sys.stderr)
        return _cmd_run(a, out)


def _cmd_run(a: argparse.Namespace, out: Path) -> int:
    from songcharter import cache
    if a.threads is not None and a.threads < 1:
        raise Refused(f"--threads is 1 or more, not {a.threads}")
    refs = Path(a.refs or Path(os.environ.get("EVAL_DATA") or HERE / "data") / "refs").resolve()
    rerun = _words(a.rerun or "")
    unknown = [e for e in rerun if e not in ENGINES]
    if unknown:
        raise Refused(f"--rerun takes {', '.join(ENGINES)}, not {', '.join(unknown)}")
    new = a.engine == NEW_ENGINE
    if new and "bass" in rerun:
        raise Refused(f"--rerun bass: with --engine {NEW_ENGINE} one engine makes the guitar and the bass: --rerun guitar "
                      "runs it again")
    if a.engine_files and not new:
        raise Refused(f"--engine-files are the new engine's: leave --engine {OLD_ENGINE} out")
    if a.make_engine_files and not new:
        raise Refused(f"--make-engine-files are the new engine's: leave --engine {OLD_ENGINE} out")
    code = Path(a.code or ROOT).resolve()
    if not (code / "songcharter" / "cli.py").is_file():
        raise Refused(f"--code {code} is not a songcharter checkout")
    stems = Path(a.stems).resolve() if a.stems else None
    if stems is not None and not stems.is_dir():
        raise Refused(f"--stems {stems} is not a folder")
    songs = reference_set(refs, _words(a.songs or ""))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(code)] + [p for p in [env.get("PYTHONPATH")] if p])
    env["SONGCHARTER_SCAN_CHART"] = str(scan_chart_script())  # one scan-chart for the gate, scan and score
    env.setdefault("SONGCHARTER_AUTOCHART", str(ROOT / "eval" / "tools" / "autochart"))  # one install for both runs
    for v in THREAD_VARS if a.threads else ():
        env.setdefault(v, str(a.threads))
    node()
    probe = subprocess.run([sys.executable, "-c", "import songcharter; print(songcharter.__file__)"], cwd=str(code),
                           env=env, capture_output=True, text=True)
    if probe.returncode != 0 or code not in Path(probe.stdout.strip()).resolve().parents:
        raise Refused(f"the build would not import songcharter from {code} ({probe.stdout.strip() or probe.stderr})")
    golden = os.environ.get("SONGCHARTER_GOLDEN")
    work = Path(a.work or (Path(golden) if golden else cache.user_cache() / "golden") / default_work(refs)).resolve()
    ctx = Context(out=out, work=work, code=code, refs=refs, stems=stems, rerun=rerun, threads=a.threads, env=env,
                  engine=a.engine, engine_files=Path(a.engine_files).resolve() if a.engine_files else None,
                  make_engine_files=a.make_engine_files)
    head = checkout(code)
    ctx.say(f"golden run: {len(songs)} songs from {code} ({(head['commit'] or '?')[:12]}"
            f"{', with changes' if head['dirty'] else ''}); rerun {', '.join(rerun) or 'none'}; kept folders in {work}"
            + (f"; the new engine, its files in {ctx.engine_files}" if new else ""))
    with heavy(f"golden run --out {out}"):
        summary, status = run(songs, ctx, holding=True)
    ctx.say(f"summary: {ctx.out / 'summary.json'} ({summary['run']['seconds']:.0f} s)")
    return status


# ------------------------------------------------------------------------------------------------ diff

def parse_expect(text: str) -> frozenset[tuple[str, str | None]]:
    """--expect: "none", or parts and part:difficulty pairs, comma-separated: {(part, difficulty or None)}."""
    words = _words(text)
    if words == ("none",):
        return frozenset()
    if not words:
        raise Refused(f"--expect is none, or parts and part:difficulty pairs such as guitar,bass:hard, not {text!r}")
    out = set()
    for w in words:
        part, _, level = w.partition(":")
        if part not in PARTS or (level and level not in LEVELS):
            raise Refused(f"--expect: {w!r} is not a part ({', '.join(PARTS)}) with an optional difficulty "
                          f"({', '.join(LEVELS)})")
        out.add((part, level or None))
    return frozenset(out)


def parse_accept(text: str | None) -> dict[tuple[str, str | None], float]:
    """--accept-drop: part, part:difficulty or beat, each with the most its pooled F1 may fall: {(part or "beat F1",
    difficulty or None): size}."""
    out = {}
    for w in _words(text or ""):
        name, _, size = w.partition("=")
        try:
            most = float(size)
        except ValueError:
            most = 0.0
        if not 0 < most < 1:
            raise Refused(f"--accept-drop: {w!r} does not say how far: write it as guitar:expert=0.01")
        out[("beat F1", None) if name == "beat" else next(iter(parse_expect(name)), None)] = most
    if None in out or (text is not None and not out):
        raise Refused(f"--accept-drop takes a part, part:difficulty or beat with a size, not {text!r}")
    return out


def expected(expect: frozenset[tuple[str, str | None]], part: str, level: str) -> bool:
    return (part, None) in expect or (part, level) in expect


def load_summary(path: Path) -> tuple[dict, Path]:
    file = path / "summary.json" if path.is_dir() else path
    data = read_json(file)
    if not isinstance(data, dict) or "songs" not in data:
        raise Refused(f"{file} is not a golden summary")
    if data.get("golden") != FORMAT:
        raise Refused(f"{file} is format {data.get('golden')}, not {FORMAT}: build it again with this golden.py")
    return data, file


def _f1(entry: dict | None, part: str, level: str, which: str = "f1_50") -> dict | None:
    return (((entry or {}).get("scores") or {}).get(part) or {}).get(level, {}).get(which)


def _nothing(prf: dict) -> dict:
    """The F1 of a part one of the two charts does not have: the human's notes, and none of ours."""
    return {"matched": 0, "n_ref": prf["n_ref"], "n_cand": 0, "f1": 0.0}


def _pool(prfs: list[dict]) -> float | None:
    m, r, c = (sum(p[k] for p in prfs) for k in ("matched", "n_ref", "n_cand"))
    return 2 * m / (r + c) if r + c else None


def results(summary: dict) -> str:
    """The summary without its `run` section, canonical: two runs of one commit give the same text."""
    return json.dumps({k: v for k, v in summary.items() if k != "run"}, sort_keys=True)


def _short(commit: str | None) -> str:
    return (commit or "?")[:12]


def run_findings(old: dict, new: dict) -> list[dict]:
    """What makes the two runs' outputs not each its own code's, for the runs as a whole: an engine rerun in one run
    only (the other's came from the kept folders), an engine that answered from a kept folder its code no longer
    matches (`run`'s stale check), sections from different backends. {"text", "unexpected"} each."""
    out: list[dict] = []

    def songs(s: dict) -> dict:
        return (s.get("run") or {}).get("songs") or {}

    def kept(s: dict, engine: str | None = None) -> str:
        by = "engine_from" if engine == "guitar" and made(s) == NEW_ENGINE else "kept_from"
        return ", ".join(sorted({_short(t[by]) for t in songs(s).values() if t.get(by)})) or "?"

    def made(s: dict) -> str:
        return (s.get("options") or {}).get("engine") or OLD_ENGINE   # a run by the new one says so

    def commit(s: dict) -> str:
        return _short((s.get("code") or {}).get("commit"))

    sides = {"old": old, "new": new}
    if made(old) != made(new):
        out.append({"text": f"the old run's guitar and bass are {made(old)}'s and the new run's are {made(new)}'s (run "
                            "--engine): every part can differ for that reason alone", "unexpected": True})
    differ = sorted(i for i, t in songs(new).items() if t.get("engine_files") and (songs(old).get(i) or {}).get(
        "engine_files") not in (None, t["engine_files"]))
    if differ:
        out.append({"text": f"the new engine's kept files are not the same in the two runs for {', '.join(differ)}: the "
                            "charts can differ for that reason alone; give both runs one --engine-files",
                    "unexpected": True})
    rerun = {k: set((v.get("options") or {}).get("rerun") or []) for k, v in sides.items()}
    for e in sorted(rerun["old"] ^ rerun["new"]):
        side = "new" if e in rerun["new"] else "old"
        other = "old" if side == "new" else "new"
        out.append({"text": f"{e} was rerun in the {side} run only: the {other} run's {e} came from the kept folders "
                            f"(made by {kept(sides[other])}), not from its own code ({commit(sides[other])}); pass "
                            f"the same --rerun to both runs", "unexpected": True})
    for name, s in sides.items():
        status: dict[str, set] = {}
        for t in songs(s).values():
            for e, v in (t.get("stale") or {}).items():
                status.setdefault(e, set()).add(v)
        for e in ENGINES:
            if "changed" in status.get(e, ()):
                out.append({"text": f"the {name} run's {e} answered from the kept folders (made by {kept(s, e)}), but "
                                    f"{e}'s files differ in its code ({commit(s)}): its {e} output is not its own; "
                                    f"pass --rerun {e} to both runs", "unexpected": True})
        unknown = [e for e in ENGINES if "unknown" in status.get(e, ()) and "changed" not in status[e]]
        if unknown:
            out.append({"text": f"could not tell with git whether the {name} run's {', '.join(unknown)} still match "
                                f"the code that made the kept folders ({kept(s)})", "unexpected": False})
    backends = {k: sorted({t["sections_backend"] for t in songs(v).values() if t.get("sections_backend")})
                for k, v in sides.items()}
    if backends["old"] and backends["new"] and backends["old"] != backends["new"]:
        out.append({"text": f"the sections came from {', '.join(backends['old'])} in the old run and from "
                            f"{', '.join(backends['new'])} in the new one (SONGCHARTER_ALLIN1_PYTHON): every star "
                            "power phrase and solo can move for that reason alone", "unexpected": True})
    return out


def compare(old: dict, new: dict, expect: frozenset[tuple[str, str | None]],
            accept: dict[tuple[str, str | None], float] | None = None) -> dict:
    """The diff (the module docstring): per song its rows and song-level findings, the pooled F1, what is
    UNEXPECTED and what is WORSE."""
    order = list(old["songs"]) + [s for s in new["songs"] if s not in old["songs"]]
    findings = run_findings(old, new)
    songs, gone, unexpected = [], [], [f"runs: {f['text']}" for f in findings if f["unexpected"]]
    touched: set[tuple[str, str]] = set()
    for sid in order:
        o, n = old["songs"].get(sid), new["songs"].get(sid)
        song: dict = {"id": sid, "findings": [], "rows": [],
                      "gate": [None if o is None else o.get("gate_ok"), None if n is None else n.get("gate_ok")],
                      "beat_f1": [((x or {}).get("beat_f1") or {}).get("f1") for x in (o, n)]}
        songs.append(song)

        def find(text: str, bad: bool = True) -> None:
            song["findings"].append({"text": text, "unexpected": bad})
            if bad:
                unexpected.append(f"{sid}: {text}")

        if o is None or n is None:
            find(f"only in the {'new' if o is None else 'old'} summary")
            continue
        if (o.get("exit"), o.get("gate_ok")) != (n.get("exit"), n.get("gate_ok")):
            find(f"the build changed: exit {o.get('exit')} -> {n.get('exit')}, gate {_gate(o.get('gate_ok'))} -> "
                 f"{_gate(n.get('gate_ok'))}")
        elif o.get("exit") not in (0, 1):
            find(f"not compared: the build failed in both runs (exit {o.get('exit')})")
        if n.get("gate_kinds") is not None and o.get("gate_kinds") is None:
            find("the old summary does not record the gate's kinds of issue: not compared", bad=False)
        else:
            kinds = sorted(set(n.get("gate_kinds") or {}) - set(o.get("gate_kinds") or {}))
            if kinds:
                find(f"the gate finds a new kind of issue: {', '.join(kinds)}")
        if (o.get("scores") is None) != (n.get("scores") is None):
            find(f"scored against its human chart in the {'new' if o.get('scores') is None else 'old'} run only: "
                 "its F1s were not compared")
        moved = (o.get("delay"), o.get("chart_offset")) != (n.get("delay"), n.get("chart_offset"))
        if moved:
            find(f"the chart's delay changed ({o.get('delay')} / {o.get('chart_offset')} -> {n.get('delay')} / "
                 f"{n.get('chart_offset')}): every part moves", bad=False)
        for part in PARTS:
            lost = [lv for lv in LEVELS if lv in ((o.get("parts") or {}).get(part) or {})
                    and lv not in ((n.get("parts") or {}).get(part) or {})]
            if lost:
                gone.append(f"{sid} {part} {'/'.join(lost)}")
            for level in LEVELS:
                a = ((o.get("parts") or {}).get(part) or {}).get(level)
                b = ((n.get("parts") or {}).get(part) or {}).get(level)
                if a is None and b is None:
                    continue
                changed = moved or a is None or b is None or a["hash"] != b["hash"]
                status = "unchanged" if not changed else "changed" if expected(expect, part, level) else "UNEXPECTED"
                fa, fb = _f1(o, part, level), _f1(n, part, level)
                song["rows"].append({"part": part, "level": level, "status": status,
                                     "onsets": [a and a["onsets"], b and b["onsets"]],
                                     "f1_50": [fa and fa["f1"], fb and fb["f1"]],
                                     "metronome": (_f1(n, part, level, "metronome_50") or {}).get("f1"),
                                     "hash": [a and a["hash"], b and b["hash"]],
                                     "note": "only in the new build" if a is None else "only in the old build"
                                     if b is None else "the same notes, another F1: the scorer or the alignment moved it"
                                     if not changed and fa and fb and fa["f1"] != fb["f1"] else None})
                if changed:
                    touched.add((part, level))
                if status == "UNEXPECTED":
                    unexpected.append(f"{sid}: {part} {level}")
    accept = accept or {}
    pooled, worse, accepted = [], [], []

    def pool(part: str, level: str | None, pairs: list[tuple], beside: list) -> None:
        pairs = [(a or _nothing(b), b or _nothing(a)) for a, b in pairs if a or b]
        if not pairs:
            return
        po, pn = _pool([a for a, _ in pairs]), _pool([b for _, b in pairs])
        change = None if po is None or pn is None else pn - po
        pooled.append({"part": part, "level": level, "songs": len(pairs), "old": po, "new": pn, "change": change,
                       "metronome": _pool(beside) if len(beside) == len(pairs) else None})
        if change is None or change >= -WORSE - 1e-9:
            return
        name = part if level is None else f"{part} {level} pooled F1@50"
        most = accept.get((part, level), accept.get((part, None)))
        if most is not None and change >= -most - 1e-9:
            accepted.append(f"{name} {po:.4f} -> {pn:.4f}, up to {most:g} accepted")
        else:
            worse.append(f"{name} {po:.4f} -> {pn:.4f}" + ("" if most is None else f", more than the {most:g} accepted"))

    scored = [(old["songs"][s], new["songs"][s]) for s in order if s in old["songs"] and s in new["songs"]]
    scored = [(o, n) for o, n in scored if o.get("scores") is not None and n.get("scores") is not None]
    for part in PARTS:
        for level in LEVELS:
            pool(part, level, [(_f1(o, part, level), _f1(n, part, level)) for o, n in scored],
                 [m for _, n in scored if (m := _f1(n, part, level, "metronome_50"))])
    pool("beat F1", None, [(o.get("beat_f1"), n.get("beat_f1")) for o, n in scored], [])
    quiet = sorted(f"{p}:{lv}" if lv else p for p, lv in expect
                   if not any(tp == p and (lv is None or tl == lv) for tp, tl in touched))
    return {"golden": FORMAT, "expect": sorted(f"{p}:{lv}" if lv else p for p, lv in expect) or ["none"],
            "unexpected": unexpected, "worse": worse, "accepted": accepted, "gone": gone,
            "accept_drop": {f"{p}:{lv}" if lv else p: size for (p, lv), size in accept.items()},
            "exit": 1 if unexpected or worse else 0,
            "identical": json.dumps(old["songs"], sort_keys=True) == json.dumps(new["songs"], sort_keys=True),
            "expected_but_unchanged": quiet, "pooled": pooled, "songs": songs, "run_findings": findings,
            "tools_differ": old.get("tools") != new.get("tools")}


def _gate(ok) -> str:
    return "OK" if ok else "FAILED" if ok is False else "none"


def _num(x, nd: int = 3) -> str:
    return "—" if x is None else f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def _pair(a, b, nd: int = 3) -> str:
    return f"{_num(a, nd)} → {_num(b, nd)}"


def _side(s: dict) -> dict:
    run_ = s.get("run") or {}
    timings = run_.get("songs") or {}
    ran: dict[str, int] = {}
    made: dict[str, int] = {}
    for t in timings.values():
        for e in t.get("ran") or []:
            ran[e] = ran.get(e, 0) + 1
        if t.get("kept_from"):
            made[t["kept_from"][:12]] = made.get(t["kept_from"][:12], 0) + 1
    return {"commit": (s.get("code") or {}).get("commit"), "dirty": (s.get("code") or {}).get("dirty") or [],
            "branch": (run_.get("code") or {}).get("branch"), "rerun": (s.get("options") or {}).get("rerun") or [],
            "ran": ran, "kept_from": made, "cold": sorted(k for k, t in timings.items() if t.get("cold")),
            "started": run_.get("started"),
            "seconds": run_.get("seconds")}


def render(report: dict, old_file: Path, new_file: Path) -> str:
    """report.md."""
    o, n = report["old"], report["new"]

    def commit(x):
        c = (x["commit"] or "?")[:12]
        return f"`{c}`" + (f" ({x['branch']})" if x["branch"] else "") + (" with changes" if x["dirty"] else "")

    def made(x):
        return ", ".join(f"`{c}` ({k} song{'s' * (k > 1)})" for c, k in x["kept_from"].items()) or "—"

    def engines(x):
        if not x["ran"]:
            return "none (every engine's cache answered)"
        return ", ".join(f"{e} on {k} song{'s' * (k > 1)}" for e, k in x["ran"].items())

    lines = [f"# Golden charts: {commit(o)} → {commit(n)}", "",
             "| | old | new |", "|---|---|---|",
             f"| summary | `{old_file}` | `{new_file}` |",
             f"| commit | {commit(o)} | {commit(n)} |",
             f"| engines asked to rerun | {', '.join(o['rerun']) or 'none'} | {', '.join(n['rerun']) or 'none'} |",
             f"| engines that ran | {engines(o)} | {engines(n)} |",
             f"| kept folders made in this run (cold) | {', '.join(o['cold']) or 'none'} | "
             f"{', '.join(n['cold']) or 'none'} |",
             f"| kept folders made by | {made(o)} | {made(n)} |",
             f"| started, seconds | {o['started'] or '—'}, {_num(o['seconds'], 0)} | {n['started'] or '—'}, "
             f"{_num(n['seconds'], 0)} |",
             "", f"Expected to change: {', '.join(report['expect'])}.", ""]
    for f in report.get("run_findings") or []:
        lines.append(f"**UNEXPECTED: {f['text']}.**" if f["unexpected"] else f"Warning: {f['text']}.")
    if report["unexpected"]:
        lines.append(f"**UNEXPECTED: {len(report['unexpected'])}** ({'; '.join(report['unexpected'][:12])}"
                     f"{'; ...' if len(report['unexpected']) > 12 else ''}).")
    else:
        lines.append("**No UNEXPECTED change.**")
    if report["worse"]:
        lines.append(f"**WORSE: {'; '.join(report['worse'])}.**")
    if report["accepted"]:
        lines.append(f"Worse, and let through by --accept-drop: {'; '.join(report['accepted'])}.")
    if report["gone"]:
        lines.append(f"**Gone from the new run: {'; '.join(report['gone'])}.**")
    if not report["pooled"]:
        lines.append(f"**{UNSCORED}.**")
    changed = sum(r["status"] == "changed" for s in report["songs"] for r in s["rows"])
    lines.append(f"Parts changed as expected: {changed}. Every song's results (hashes, counts, scores) identical: "
                 f"{'yes' if report['identical'] else 'no'}.")
    if report["expected_but_unchanged"]:
        lines.append(f"Expected but unchanged on every song: {', '.join(report['expected_but_unchanged'])}.")
    if report["tools_differ"]:
        lines.append("Warning: the two summaries were made with different scorers (scan-chart, scan_notes.cjs or "
                     f"score.py): hashes and F1 may differ for that reason alone. {RESCORE}")
    lines += ["", "## F1@50 pooled over the songs with a human chart", "",
              "Metronome: the same F1 for a note on every 8th or 16th of the human's tempo map, the best case for a "
              "chart that hears nothing (no such number for the beat F1: that grid is the human's own).", "",
              "| part | level | songs | old | new | change | metronome |", "|---|---|---|---|---|---|---|"]
    for p in report["pooled"]:
        ch = "—" if p["change"] is None else f"{p['change']:+.4f}"
        lines.append(f"| {p['part']} | {p['level'] or ''} | {p['songs']} | {_num(p['old'], 4)} | {_num(p['new'], 4)} | "
                     f"{ch} | {_num(p['metronome'], 4)} |")
    lines += ["", "## Per song"]
    for s in report["songs"]:
        lines += ["", f"### {s['id']}", "",
                  f"Gate {_gate(s['gate'][0])} → {_gate(s['gate'][1])}; beat F1 {_pair(*s['beat_f1'])}."]
        lines += [f"**UNEXPECTED: {f['text']}.**" if f["unexpected"] else f"{f['text'][0].upper()}{f['text'][1:]}."
                  for f in s["findings"]]
        if s["rows"]:
            lines += ["", "| part | level | status | onsets | F1@50 | metronome |", "|---|---|---|---|---|---|"]
            for r in s["rows"]:
                status = f"**{r['status']}**" if r["status"] == "UNEXPECTED" else r["status"]
                note = f" ({r['note']})" if r["note"] else ""
                lines.append(f"| {r['part']} | {r['level']} | {status}{note} | {_pair(*r['onsets'])} | "
                             f"{_pair(*r['f1_50'])} | {_num(r['metronome'])} |")
    return "\n".join(lines) + "\n"


UNSCORED = "No F1 was compared: no song was scored against a human chart in both runs"
RESCORE = "Score the old run again first: python -m eval.golden rescore OLD."


def _moves(report: dict) -> str:
    """The pooled F1 of what --expect names, old -> new, for the console: a pass that says what the change did."""
    expect = parse_expect(",".join(report["expect"]))
    got = [f"{p['part']} {p['level']} {p['old']:.4f} -> {p['new']:.4f}" for p in report["pooled"]
           if p["level"] and expected(expect, p["part"], p["level"]) and p["change"] is not None]
    return f"; pooled F1@50: {', '.join(got)}" if got else ""


def cmd_diff(a: argparse.Namespace) -> int:
    expect, accept = parse_expect(a.expect), parse_accept(a.accept_drop)
    old, old_file = load_summary(Path(a.old).resolve())
    new, new_file = load_summary(Path(a.new).resolve())
    report = compare(old, new, expect, accept)
    report.update(old={**_side(old), "summary": str(old_file)}, new={**_side(new), "summary": str(new_file)})
    out = Path(a.out).resolve() if a.out else new_file.parent
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "report.json", report)
    (out / "report.md").write_text(render(report, old_file, new_file), encoding="utf-8")
    bad = report["unexpected"]
    verdict = (f"UNEXPECTED: {len(bad)} ({'; '.join(bad[:6])}{'; ...' if len(bad) > 6 else ''})" if bad
               else "no UNEXPECTED change")
    if report["worse"]:
        verdict += f"; WORSE: {'; '.join(report['worse'])}"
    if report["accepted"]:
        verdict += f"; let through: {'; '.join(report['accepted'])}"
    if report["gone"]:
        verdict += f"; gone from the new run: {'; '.join(report['gone'])}"
    if not report["pooled"]:
        verdict += f"; {UNSCORED}"
    print(f"golden diff: {verdict}{_moves(report)}; report: {out / 'report.md'}")
    if report["tools_differ"]:
        print(f"golden diff: the two runs were scored by different tools, so an F1 may have moved for that alone. "
              f"{RESCORE}")
    return report["exit"]


# ------------------------------------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.golden", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="build the reference set and write <out>/summary.json")
    r.add_argument("--out", required=True, help="the folder for the song folders, summary.json, logs/ and scores/")
    r.add_argument("--code", help="the songcharter checkout that builds the charts (default: this one)")
    r.add_argument("--refs", help="the reference set (default: $EVAL_DATA/refs, else eval/data/refs)")
    r.add_argument("--work", help="the kept work folders, outside the repository (default: $SONGCHARTER_GOLDEN/work, "
                                  "else <user cache>/golden/work; stress-work for the stress set)")
    r.add_argument("--stems", help="a separation cache (separate.py's <key>/ folders) to hard-link stems from when a "
                                   "kept folder is made")
    r.add_argument("--rerun", metavar="ENGINES", help=f"engines to run again for this run ({','.join(ENGINES)})")
    r.add_argument("--engine", choices=RUN_ENGINES, default=NEW_ENGINE,
                   help="who charts guitar and bass, as songcharter chart's --engine (default: %(default)s)")
    r.add_argument("--engine-files", metavar="DIR", help="fretformer3's: where its output is kept, outside the "
                   "repository (default: beside --work, its name with -fretformer3 after it)")
    r.add_argument("--make-engine-files", action="store_true", help="fretformer3's: let the engine run for a song without "
                   "kept files, and keep what it writes (else such a song stops the run)")
    r.add_argument("--songs", metavar="IDS", help="only these songs (comma-separated ids)")
    r.add_argument("--threads", type=int, metavar="N", help="threads for the models and BLAS (default: theirs)")
    d = sub.add_parser("diff", help="compare two summaries and write report.md and report.json")
    d.add_argument("old", help="the old summary.json, or its folder")
    d.add_argument("new", help="the new summary.json, or its folder")
    d.add_argument("--expect", required=True, metavar="PARTS",
                   help="the parts the change was meant to touch: none, or guitar, bass:hard, ... comma-separated")
    d.add_argument("--accept-drop", metavar="PART=SIZE", help="a fall of the pooled F1 that is meant, and the most it "
                   "may be: guitar:expert=0.01, bass=0.005, beat=0.01, comma-separated")
    d.add_argument("--out", help="where report.md and report.json go (default: beside the new summary)")
    s = sub.add_parser("rescore", help="score an earlier run's song folders again with this checkout's scorer")
    s.add_argument("folder", help="the run's --out folder")
    s.add_argument("--refs", help="the reference set (default: the run's)")
    a = ap.parse_args(argv)
    try:
        return {"run": cmd_run, "diff": cmd_diff, "rescore": cmd_rescore}[a.command](a)
    except (Refused, OSError) as e:  # bad input or environment: a folder that is a file, a missing file, ...
        print(f"golden: error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("golden: interrupted", file=sys.stderr)
        return 130
    except Exception:  # noqa: BLE001  a bug: not to be mistaken for a failed build (1) or bad input (2)
        traceback.print_exc()
        print("golden: internal error (a bug: the traceback is above)", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
