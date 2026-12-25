#!/usr/bin/env python3
"""Does the app chart what Fretformer 3 was measured to write? (docs/reports/new-engine-fair-test.md; order 6 of the new
engine.) The fair test scored the engine's own files. The app puts them on its own tempo map, applies its own rules and adds
ADTOF's drums. This charts the same songs through `songcharter chart --engine fretformer3` with those very files in
the app's cache, and compares.

usage, from the repository's top:
  python -m eval.app_engine_check run --songs public6|fair24 --refs DIR --engine 'DIR/f3-s{seed}' --jobs 'DIR/f3-s{seed}'
                                      --old DIR --out DIR [--reading N --because TEXT] [--only LABEL,...]
  python -m eval.app_engine_check report --songs public6|fair24 --out DIR
  touch <out>/STOP          ends `run` after the song it is at; the same command goes on where it was

  --refs    <label>/input.wav and <label>/ref, the human's chart
  --engine  the fair test's charts, <part>/<label>/{notes.chart,run.json}; {seed} is the engine's, 1 and 2
  --jobs    the same runs' job folders, <part>/<label>/output/timing.json (the downbeats)
  --old     v0.5.0's charts, <label>/{notes.chart,report.json, the audio}
$SONGCHARTER_AUTOCHART (with src3/ and models3/), $SONGCHARTER_ALLIN1_PYTHON and $SONGCHARTER_SCAN_CHART as for a chart.

**The bars** (BARS, SILENCE) were fixed before any number, in the plan of the new engine, and are printed with every result.
Exit 0: every bar held, every song there, no chart refused by the app's own gate, no audio off its lead-in. 1: one of these
is not so (the report's first line says which). 2: could not run.

**One song at a time.** `run` starts a tools/heavy.sh job a song, so that others get the lock between songs. A finished song
is not made again. Under MIN_FREE_GB of disk it stops. A song's work folder (about 0.6 GB) is deleted when its charts are
kept; <out>/<label>/ keeps the charts, their report.json, the preview, the stems' levels and the numbers.

**How the app comes to use the test's files, and how we know that it did.** The song is decoded by the app's own code. The test's
notes.chart and timing.json go where the app keeps an engine's files (work/f3/<part>_seed<n>/), with a take.json under the
app's own key for this decode, install, seed and device. The files are first checked to be the test's of this very audio, part
and seed. Then:
  * the engine cannot run: $SONGCHARTER_NODE, which the app starts the engine with, is a stand-in that writes a file
    and fails. A chart that needed the engine ends with an error, and there is no result;
  * report.json must say that every part came from the kept files and none was made again, for the right engine seed;
  * the files in the cache must still be the test's, byte for byte, and no job folder of an engine run may be there.
Nor is a chart kept in which the app had to do without something (report.json's `fallbacks`, as sections without allin1).
**Nobody can take such a chart for a real one.** Its title says "engine check" and its artist "not a real chart"; each part's
`devices` in its report.json say that the engine did not run, as does a warning of the run; the folder holds
NOT-A-REAL-CHART.txt; and no audio is kept, so no game plays it. Nothing goes into the person's own cache ($SONGCHARTER_CACHE is in the
work folder).

**Check 1, same notes.** No human chart is read. Both charts are read by scan-chart, not by the app's importer. An engine's
onset and the app's are the same when they are within 5 ms once the lead-in of report.json is taken off. What differs is put down to
a named rule only when that rule, worked out by this script's own code (played, limited, game_state) from the engine's file and
the stem's levels, gives exactly that. The levels alone are assemble.frame_levels':
  trim      the onset lies outside the part of the song where its stem plays (30 dB under its P95). How many, and from when to
            when, stands beside the verdict: a stem that lost its instrument would explain a lost end
  clip      it starts in the audio's last millisecond or later
  spacing   it follows the note before it by less than 20 ms
  limits    the engine's chord breaks the Expert limits (3 notes, a span of 3, no open note in a chord), and the app's is what
            those limits make of it
  after     strum or HOPO only: the note before it was changed by one of these, and the state is the one the game gives
Everything else is unexplained; an onset of the app's without an engine's is added. How often each rule acted must also be
what report.json says ("books"): an app that removes a note for a reason of its own cannot hide behind a rule.
Sustains are not compared.

**Check 2, our rules cost nothing.** eval/scorer/feel.py's measures against the human chart, the seeds averaged, the songs
resampled. The app's charts and v0.5.0's are read where their audio is, by the scorer's own alignment, as in the fair test;
one whose audio lies over LAG_MS from its lead-in is named in the first line. The row on moved drum hits is report.json's
count in both; and the app's chart itself must agree with that count (`drums_apart`), or the row fails.

**Notes over silence.** assemble has two tests for a silent stem: active_span at 30 dB, which the trim uses, and
silent_onsets at 25 dB, which its warning uses ("onsets where the stem is silent"). This is the second. The count must be
report.json's. It is a measurement only.

The 24 songs are read once. A second reading needs --reading 2 and --because, and the report says so."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from eval.scorer import feel as F
from songcharter import assemble as ASM
from songcharter import audio as A
from songcharter import pipeline as P
from songcharter import quantize as Q
from songcharter.chart import OPEN, DrumHit, FretNote, Phrase, Track
from songcharter.engines import fretformer3 as E
from songcharter.errors import InputError, ToolError
from songcharter.importers import _chart_sections, _decode
from songcharter.reduce import reduce_track
from songcharter.tempo import Tempo, TempoMap, TimeSignature

S = F.S
ROOT = Path(__file__).resolve().parents[1]
SEEDS = (1, 2)                       # the engine's; the app's are one less (fretformer3.FIRST_SEED)
STRINGS = ("guitar", "bass")
MIN_FREE_GB = 8
STAND_IN_EXIT = 97
MARK = "engine check"                # in every title, and in the warning
WHOLE = ("decode and files", "seed 1", "seed 2")   # the seconds that make up a song's (made.json has each stage's too)
NOT_REAL = ("engine check: made by eval/app_engine_check.py from engine files of an earlier run, put into the cache. "
            "The engine did not run. Not a real chart.")

# The songs and the parts the human charted, so that one left out is seen. fair24: the fair test's.
_BASS = "f01 f04 f07 f08 f10 f13 f19 f21 f22".split()
_DRUMS = "f01 f02 f03 f07 f08 f10 f12 f13 f14 f15 f18 f21 f23".split()
_FIVE = "all_the_small_things creep kimochi_warui lucretia take_me_out".split()
SONGS = {
    "fair24": {"guitar": [f"f{k:02d}" for k in range(1, 25)], "bass": _BASS, "drums": _DRUMS},
    "public6": {"guitar": sorted([*_FIVE, "drunk_drivers"]), "bass": _FIVE, "drums": _FIVE},
}

# ---------------------------------------------------------------------------------------- the bars, fixed before any number
SAME_S = 0.005          # check 1: an onset is present within this
CHECK1 = ("every onset is present within 5 ms, with the same frets and strum/HOPO/tap state, except those a named rule "
          "removed or changed (silent-stem trim, clip, chord limits, 20 ms spacing), listed per song: 0 unexplained, 0 added")


@dataclass(frozen=True)
class Bar:
    key: str
    words: str
    part: str           # whose songs it is counted over
    bar: float
    above: bool         # the interval's lower end must be above the bar; else its upper end below it


BARS = (
    Bar("guitar_f1", "guitar F1@50, app minus F3's file (primary)", "guitar", -0.005, True),
    Bar("guitar_hand", "guitar hand, app minus F3's file", "guitar", -0.01, True),
    Bar("bass_f1", "bass F1@50, app minus F3's file", "bass", -0.005, True),
    Bar("drums_f1", "ADTOF drums F1@50, app minus v0.5.0", "drums", -0.01, True),
    Bar("drums_moved", "ADTOF hits moved over 25 ms from its own time, app minus v0.5.0", "drums", 0.03, False),
)
HAND_RULE = "if hand fails and the chord limits are the cause, the limits go off for F3's parts"
LINES_RULE = ("if the app's mean is below v0.5.0's, the bar-phase rule is looked into on the public songs and the reference "
              "set before order 8, and the owner hears it")
SILENCE = {"worth_mean": 0.005, "worth_low": 0.0, "not_high": 0.005}   # guitar F1@50 without the notes minus with them
DRAWS, DRAW_SEED = 10000, 1          # the 95 % interval: songs resampled
LAG_MS = 2.0                         # how far a chart's audio may lie from its lead-in (0.001 ms on all 24 of v0.5.0's; no bar)
TWICE = (1.8, 2.2)                   # the app's tempo over v0.5.0's on a song counted at twice the speed (no bar)
DRUMS_APART = 0.02                   # how far report.json's share of moved hits and the chart's own may differ (no bar)

# The named rules as they were when the bars were fixed. An app with others is not what the bars are about.
RULES_FIXED = {"trim dB": 30.0, "silent dB": 25.0, "silent window": (-0.05, 0.20), "level frame": 0.1, "clip margin": 0.001,
               "strum spacing": 0.020, "hopo spacing": 0.020, "hopo threshold": 65 / 192, "expert chord": (3, 3, 4)}
TRIM_SLACK_S = CLIP_SLACK_S = SAME_S  # an edge is compared on the engine's own time, which the app may have moved this far
SPACING_SLACK_S = 0.002              # two notes this near each other move together; a tick is under 2 ms


def rules_now() -> dict:
    c = Q.CHORD_LIMITS["expert"]
    return {"trim dB": ASM.TRIM_DB, "silent dB": ASM.SILENT_DB, "silent window": tuple(ASM.SILENT_WINDOW),
            "level frame": ASM.LEVEL_FRAME_S, "clip margin": ASM.CLIP_MARGIN_S, "strum spacing": Q.STRUM_SPACING_S,
            "hopo spacing": Q.HOPO_SPACING_S, "hopo threshold": Q.HOPO_THRESHOLD,
            "expert chord": (c.max_notes, c.max_span, c.top_lane)}


def check_rules() -> None:
    now = rules_now()
    other = [f"{k}: {now[k]}, not {v}" for k, v in RULES_FIXED.items() if now[k] != v]
    if other:
        raise InputError("the app's rules are not those the bars were fixed for (" + "; ".join(other) + ")")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    os.replace(part, path)


def parts_of(songs: str, label: str) -> list[str]:
    return [p for p in ("guitar", "bass", "drums") if label in SONGS[songs][p]]


def labels_of(songs: str) -> list[str]:
    return sorted({s for part in SONGS[songs].values() for s in part})


# ------------------------------------------------------------------------------------------------ the charts

@dataclass(frozen=True)
class Places:
    refs: Path
    engine: str      # with {seed}
    jobs: str
    old: Path
    out: Path

    def audio(self, label: str) -> Path:
        return self.refs / label / "input.wav"


def check_disk(folder: Path, least_gb: float = MIN_FREE_GB) -> None:
    free = shutil.disk_usage(folder).free / 2 ** 30
    if free < least_gb:
        raise DiskLow(f"{free:.1f} GB free, under {least_gb} GB: make room, then start again")


class DiskLow(InputError):
    """Too little disk: the whole run stops, not one song."""


def engine_files(places: Places, label: str, part: str, seed: int) -> tuple[Path, Path]:
    """The fair test's notes.chart and timing.json of one part and seed, checked to be of this song's audio."""
    chart = Path(places.engine.format(seed=seed)) / part / label / "notes.chart"
    job = Path(places.jobs.format(seed=seed)) / part / label / "output"
    run, what = read_json(chart.with_name("run.json")), f"{label} {part} seed {seed}"
    wrong = [name for name, ok in (
        ("the run failed", run.get("ok") is True), ("another song's", run.get("song") == label),
        ("another part's", run.get("part") == part), ("another seed's", (run.get("resolved") or {}).get("seed") == seed),
        ("made from other audio", run.get("audio_sha256") == sha256(places.audio(label))),
        ("not the chart the run wrote", run.get("chart_sha256") == sha256(chart)),
        ("beside another run's timing.json", sha256(job / "chart" / "notes.chart") == run.get("chart_sha256"))) if not ok]
    if wrong:
        raise InputError(f"the engine files for {what} are not the test's: {', '.join(wrong)}")
    return chart, job / "timing.json"


def place(work: Path, files: dict[str, tuple[Path, Path]], seed: int, install: E.Install) -> dict[str, str]:
    """`files` ({part: (notes.chart, timing.json)}) in the app's cache for work/decode.wav, as if the app had made them
    with the engine's `seed`; {part: the chart's SHA-256}."""
    maps = [E.tempo_lines(chart) for chart, _ in files.values()]
    if any(m != maps[0] for m in maps):
        raise InputError("the engine's parts are on different tempo maps, so the app would run it again")
    input_sha, installed, placed = sha256(work / "decode.wav"), E.install_key(install), {}
    for part, (chart, timing) in files.items():
        folder = work / "f3" / f"{part}_seed{seed}"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        shutil.copyfile(chart, folder / "notes.chart")
        shutil.copyfile(timing, folder / "timing.json")
        key = E.part_key(input_sha, part, seed - E.FIRST_SEED, "cpu", E.THREADS, install, installed)
        placed[part] = sha256(folder / "notes.chart")
        write_json(folder / E.TAKE, {
            "key": key, "chart_sha256": placed[part], "timing_sha256": sha256(folder / "timing.json"),
            "onsets": E._onsets(folder / "notes.chart", part), "devices": {"engine": f"did not run ({MARK})"},
            "cached_stages": [], "warnings": [NOT_REAL], "seconds": 0.0, "placed_by": NOT_REAL})
        if E._kept(folder, key) is None:
            raise ToolError(f"the app does not take the placed {part} files for its own")
    return placed


def stand_in(work: Path) -> Path:
    """What the app finds in place of the engine's node: it leaves a file and fails."""
    exe = work / "no-engine" / "node"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text('#!/bin/sh\n: > "$(dirname "$0")/ENGINE-WAS-STARTED"\n'
                   f'echo "the engine must not run in an {MARK}" >&2\nexit {STAND_IN_EXIT}\n')
    exe.chmod(0o755)
    return exe


def used_the_placed(report: dict, work: Path, placed: dict[str, str], seed: int) -> list[str]:
    """Why this chart was not made from the placed files alone; empty when it was."""
    bad, got = [], (report.get("pipeline") or {}).get("fretformer3") or {}
    if (work / "no-engine" / "ENGINE-WAS-STARTED").exists():
        bad.append("the engine was started")
    if got.get("engine_seed") != seed:
        bad.append(f"report.json names engine seed {got.get('engine_seed')}, not {seed}")
    if got.get("remade"):
        bad.append("parts were made again: " + ", ".join(got["remade"]))
    parts = got.get("parts") or {}
    for part, sha in placed.items():
        if part in (got.get("empty") or []):
            continue
        if not (parts.get(part) or {}).get("cached"):
            bad.append(f"{part}: not from the kept files")
        if ((report.get("parts") or {}).get(part) or {}).get("quantize") is None:
            bad.append(f"{part}: not in the chart")
    for part, sha in placed.items():
        file = work / "f3" / f"{part}_seed{seed}" / "notes.chart"
        if not file.is_file() or sha256(file) != sha:
            bad.append(f"{part}: the kept file is no longer the test's")
    scratch = work / "f3" / "work"
    if scratch.is_dir() and any(p.name == "jobs" for p in scratch.rglob("jobs")):
        bad.append("an engine's job folder is there")
    for f in (report.get("pipeline") or {}).get("fallbacks") or []:
        bad.append(f"{f.get('stage')} fell back from {f.get('from')} to {f.get('to')}, so this is not the app that is measured")
    if not any(MARK in w for w in report.get("warnings_of_the_run") or []):
        bad.append("the run does not say that it is an engine check")
    return bad


def chart_args(label: str, audio: Path, out: Path, work: Path, parts: Sequence[str], seed: int, preview: bool) -> list[str]:
    return ["-m", "songcharter.cli", "chart", str(audio), "--out", str(out), "--work", str(work), "--instruments",
            ",".join(parts), "--engine", "fretformer3", "--seed", str(seed - E.FIRST_SEED), "--device", "cpu", "--threads",
            "3", "--levels", "all", "--title", f"{label} {MARK} seed {seed}", "--artist", "not a real chart",
            *([] if preview else ["--no-preview"])]


def tree_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())


def make_charts(songs: str, label: str, places: Places, say: Callable[[str], None]) -> None:
    """The song's two charts, and what the measures need of them, into <out>/<label>/; made.json last."""
    kept, parts = places.out / label, parts_of(songs, label)
    room = places.out / "work" / label
    work = room / "app"                          # the app wants its work folder and the song's folder apart
    shutil.rmtree(kept, ignore_errors=True)
    shutil.rmtree(room, ignore_errors=True)
    work.mkdir(parents=True)
    kept.mkdir(parents=True)
    (kept / "NOT-A-REAL-CHART.txt").write_text(NOT_REAL + "\n")
    env = {k: v for k, v in os.environ.items() if k != "SONGCHARTER_HOME"}
    env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", SONGCHARTER_NODE=str(stand_in(work)),
               SONGCHARTER_CACHE=str(work / "cache"))
    install = E.find_install(node=env["SONGCHARTER_NODE"], parts=STRINGS)
    seconds, t0 = {}, time.perf_counter()
    files = {seed: {p: engine_files(places, label, p, seed) for p in parts if p in STRINGS} for seed in SEEDS}
    P._decode(places.audio(label), work)
    seconds["decode and files"] = round(time.perf_counter() - t0, 1)
    made: dict = {"label": label, "parts": parts, "app": app_code(), "seeds": {}, "seconds": seconds, "work_bytes": 0}
    for seed in SEEDS:
        check_disk(places.out)
        t0 = time.perf_counter()
        placed = place(work, files[seed], seed, install)
        built, into = room / f"song-seed{seed}", kept / f"seed{seed}"
        args = chart_args(label, places.audio(label), built, work, parts, seed, preview=seed == SEEDS[0])
        with open(kept / "log.txt", "a", encoding="utf-8") as log:
            code = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        failed = built.with_name(built.name + ".failed")
        folder = built if code == 0 else failed
        if code not in (0, 1) or not (folder / "report.json").is_file():
            tail = (kept / "log.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-4:]
            raise ToolError(f"{label} seed {seed}: the chart failed (exit {code}): " + " / ".join(tail))
        report, run = read_json(folder / "report.json"), read_json(work / "pipeline.json")
        report["warnings_of_the_run"] = run.get("warnings") or []
        bad = used_the_placed(report, work, placed, seed)
        if bad:
            raise ToolError(f"{label} seed {seed}: this chart was not made from the test's files alone: {'; '.join(bad)}")
        into.mkdir()
        for name in ("notes.chart", "song.ini"):
            shutil.copyfile(folder / name, into / name)
        write_json(into / "report.json", report)
        for part, (chart, _) in files[seed].items():
            (kept / f"engine-seed{seed}" / part).mkdir(parents=True)
            shutil.copyfile(chart, kept / f"engine-seed{seed}" / part / "notes.chart")
        warns: list[str] = []
        lag = F.audio_lag(str(places.audio(label)), str(folder), warns)
        made["seeds"][str(seed)] = {"lag_ms": lag, "gate_ok": code == 0, "gate": (report.get("gate") or {}).get("by_kind"),
                                    "warnings": warns, "placed": placed}
        made["work_bytes"] = max(made["work_bytes"], tree_size(room))
        for s in run.get("stages") or []:
            seconds[f"seed {seed} {s['stage']}"] = s["seconds"]
        seconds[f"seed {seed}"] = round(time.perf_counter() - t0, 1)
        if seed == SEEDS[0]:
            levels = {}
            for name in STRINGS:
                y, sr = A.read_wav(work / report["stems"][name]["path"])   # report.json names them from the work folder
                levels[name] = ASM.frame_levels(y, sr)
            np.savez(kept / "levels.npz", **levels)
            if "drums" in parts:
                (kept / "adtof").mkdir()
                shutil.copyfile(work / report["parts"]["drums"]["source"], kept / "adtof" / "notes.chart")
            if (work / "preview").is_dir():
                shutil.copytree(work / "preview", kept / "preview")
        shutil.rmtree(folder)
    shutil.rmtree(room)
    write_json(kept / "made.json", made)
    say(f"{label}: charted in {sum(seconds.get(k, 0) for k in WHOLE):.0f} s, "
        f"{made['work_bytes'] / 2 ** 30:.2f} GB of work")


# ------------------------------------------------------------------------------------------------ check 1: the same notes

LANE_NAMES = {v: k for k, v in S.GUITAR_LANE.items()}


@dataclass
class Onset:
    t: float                    # seconds of the input
    frets: tuple[int, ...]      # open is -1, as the scorer has it
    state: str                  # strum, hopo or tap
    tick: int = 0


def onsets(scan: dict, part: str, pad_s: float = 0.0) -> list[Onset]:
    """The part's Expert onsets as scan-chart reads them, `pad_s` (the lead-in) taken off."""
    if scan.get("parseError"):
        raise ToolError(f"scan-chart cannot read the chart: {scan['parseError']}")
    notes = S.tracks_by_key(scan).get((part, "expert")) or []
    groups: dict[int, list[dict]] = {}
    for n in notes:
        if n["type"] in S.GUITAR_LANE:
            groups.setdefault(n["tick"], []).append(n)
    late = S.chart_delay_ms(scan)[0]
    return [Onset((g[0]["ms"] + late) / 1000 - pad_s, tuple(sorted({S.GUITAR_LANE[n["type"]] for n in g})),
                  next((f for f in ("tap", "hopo", "strum") if f in g[0]["flags"]), "none"), tick)
            for tick, g in sorted(groups.items())]


def limited(frets: tuple[int, ...]) -> tuple[int, ...]:
    """What the Expert chord limits make of these frets: no open note in a chord, the two lowest and the highest of four or
    more, and none more than the span above the lowest."""
    most, span, _ = RULES_FIXED["expert chord"]
    fretted = sorted(set(frets) - {-1})
    if not fretted:
        return (-1,)
    if len(fretted) > most:
        fretted = fretted[:most - 1] + fretted[-1:]
    return tuple(sorted({min(f, fretted[0] + span) for f in fretted}))


def breaks_limits(frets: tuple[int, ...]) -> bool:
    notes, span, _ = RULES_FIXED["expert chord"]
    return len(frets) > notes or max(frets) - min(frets) > span or (len(frets) > 1 and -1 in frets)


def played(levels: np.ndarray) -> tuple[float, float] | None:
    """From when to when (seconds of the input) the trim leaves an onset: from the stem's first frame within 30 dB of its P95 to
    the end of the last, each edge wider by the window around an onset. None for an empty stem."""
    if not len(levels):
        return None
    before, after = RULES_FIXED["silent window"]
    frame, floor = RULES_FIXED["level frame"], np.percentile(levels, 95) - RULES_FIXED["trim dB"]
    loud = [k for k, level in enumerate(levels) if level >= floor]
    return loud[0] * frame - after, (loud[-1] + 1) * frame - before


def game_state(before: Onset | None, note: Onset, resolution: int) -> str:
    """How Clone Hero plays a note that carries no mark of its own, after `before`: a single note close behind another that
    is not the same single note is a HOPO."""
    close = before is not None and note.tick - before.tick <= math.floor(RULES_FIXED["hopo threshold"] * resolution)
    return "hopo" if close and len(note.frets) == 1 and note.frets != before.frets else "strum"


def same_notes(engine: list[Onset], app: list[Onset], *, span: tuple[float, float] | None, audio_end: float,
               resolution: int, said: dict[str, int] | None = None) -> dict:
    """Check 1 for one part: every engine onset against the app's (the module docstring). `span`: where the stem plays,
    `audio_end`: the song's length, both in seconds of the input; `resolution`: the app's chart's. `said`: how often
    report.json says each rule acted."""
    pairs = dict(S.pair([o.t for o in engine], [o.t for o in app], SAME_S))
    spaced, last = set(), None                 # the engine's onsets that the 20 ms rule takes
    for i, o in enumerate(engine):
        gap = math.inf if last is None else o.t - engine[last].t
        if gap < RULES_FIXED["strum spacing"] + SPACING_SLACK_S and i not in pairs:
            spaced.add(i)
        else:
            last = i
    rules = {k: [] for k in ("trim", "clip", "spacing", "limits", "after")}
    unexplained, touched = [], set()
    for i, o in enumerate(engine):
        at = round(o.t, 3)
        if i in pairs:
            continue
        if i in spaced:
            why = "spacing"
        elif span is not None and not span[0] + TRIM_SLACK_S <= o.t < span[1] - TRIM_SLACK_S:
            why = "trim"
        elif o.t > audio_end - RULES_FIXED["clip margin"] - CLIP_SLACK_S:
            why = "clip"
        else:
            unexplained.append([at, "gone", list(o.frets), None])
            continue
        rules[why].append(at)
        touched.add(i)
    for i, j in sorted(pairs.items()):
        o, a, at = engine[i], app[j], round(engine[i].t, 3)
        if a.frets != o.frets:
            if breaks_limits(o.frets) and a.frets == limited(o.frets):
                rules["limits"].append(at)
                touched.add(i)
            else:
                unexplained.append([at, "frets", list(o.frets), list(a.frets)])
        if a.state != o.state:
            changed = i in touched or i - 1 in touched
            if changed and "tap" not in (a.state, o.state) and a.state == game_state(app[j - 1] if j else None, a, resolution):
                rules["after"].append(at)
            else:
                unexplained.append([at, "state", o.state, a.state])
    used = set(pairs.values())
    added = [round(a.t, 3) for j, a in enumerate(app) if j not in used]
    apart = [abs(app[j].t - engine[i].t) * 1000 for i, j in pairs.items()]
    counts = {k: len(v) for k, v in rules.items()}
    # the limits act before the trim, so report.json's count has the chords that went later
    counts["limits (before the trim)"] = sum(breaks_limits(o.frets) for i, o in enumerate(engine) if i not in spaced)
    books = []
    for rule, here in (("trim", counts["trim"]), ("clip", counts["clip"]), ("spacing", counts["spacing"]),
                       ("limits", counts["limits (before the trim)"])):
        if said is not None and said.get(rule) != here:
            books.append(f"{rule}: {here} here, {said.get(rule)} in report.json")
    return {"onsets": len(engine), "app_onsets": len(app), "max_ms": round(max(apart, default=0.0), 2), "counts": counts,
            "rules": rules, "unexplained": sorted(unexplained, key=lambda x: x[0]), "added": added, "books": books}


def said_of(report: dict, part: str) -> dict[str, int]:
    """How often each named rule acted on the part's Expert, by report.json."""
    p = report["parts"][part]
    q = p["quantize"]["expert"]
    return {"trim": len((p.get("trimmed") or {}).get("onsets", {}).get("expert") or []),
            "clip": ((p.get("clipped") or {}).get("levels", {}).get("expert") or {}).get("onsets_dropped", 0),
            "spacing": q["dropped"], "limits": q["limited"]}


def check_song(kept: Path, made: dict) -> dict:
    """Check 1 on the song's charts: {"seed 1 guitar": same_notes's}. No human chart is opened."""
    levels, out = np.load(kept / "levels.npz"), {}
    for seed in SEEDS:
        report = read_json(kept / f"seed{seed}" / "report.json")
        app = S.scan(str(kept / f"seed{seed}"))
        pad = report["lead_in"]["pad_seconds"]
        for part in [p for p in made["parts"] if p in STRINGS]:
            engine = onsets(S.scan(str(kept / f"engine-seed{seed}" / part)), part)
            ours = onsets(app, part, pad)
            if part not in report["parts"]:      # the engine wrote nothing, and the part was left out
                said, span = {"trim": 0, "clip": 0, "spacing": 0, "limits": 0}, None
            else:
                said, span = said_of(report, part), played(levels[part])
            got = same_notes(engine, ours, span=span, audio_end=report["audio"]["samples"] / A.SAMPLE_RATE,
                             resolution=app["resolution"], said=said)
            stem = ((report["parts"].get(part) or {}).get("trimmed") or {}).get("stem", part)
            if stem != part:
                got["books"].append(f"the {part} was trimmed by the {stem} stem")
            out[f"seed {seed} {part}"] = got
    return out


# ------------------------------------------------------------------------------------------------ check 2 and the rest

def measures(rsc: dict, csc: dict, part: str, lag_ms: float, pad_s: float) -> dict | None:
    """What this check reads of feel.py's measures for one part; None when the human has not charted it."""
    m = F.part_measures(rsc, csc, part, lag_ms, pad_s)
    if m is None:
        return None
    return {"f1": m["f1_50"], "hand": m["hand"]["f1"] if "hand" in m else None, "metronome": m.get("metronome_50"),
            "late_ms": (m.get("lag") or {}).get("median_ms"), "missing": m["missing"]}


def lines_f1(rsc: dict, csc: dict, lag_ms: float) -> float | None:
    """The measure lines' F1 at 70 ms, as score.py's main() makes it."""
    rs, cs = S.chart_delay_ms(rsc)[0], S.chart_delay_ms(csc)[0] - lag_ms
    notes = [n for t in S.tracks_by_key(rsc).values() for n in t]
    span = ((min(n["ms"] for n in notes) + rs) / 1000, (max(n["ms"] + (n.get("msLength") or 0) for n in notes) + rs) / 1000)
    got = S.tempo_metrics(rsc, csc, span, rs, cs).get("downbeat_f1_70ms")
    return got and got["f1"]


def with_notes(scan: dict, part: str, change: Callable[[list[dict]], list[dict]]) -> dict:
    """The scan with the part's Expert notes replaced by change(notes)."""
    out = {**scan, "tracks": [dict(t) for t in scan["tracks"]]}
    for t in out["tracks"]:
        if (t["instrument"], t["difficulty"]) == (part, "expert"):
            t["notes"] = change(t["notes"])
    return out


def limits_only(notes: list[dict]) -> list[dict]:
    """The notes with the Expert chord limits applied and nothing else: the cause of a loss in hand, or not."""
    groups: dict[int, list[dict]] = {}
    for n in notes:
        groups.setdefault(n["tick"], []).append(n)
    out = []
    for g in groups.values():
        want = limited(tuple(sorted({S.GUITAR_LANE[n["type"]] for n in g if n["type"] in S.GUITAR_LANE})))
        out += [{**copy.copy(g[0]), "type": LANE_NAMES[f]} for f in want]
    return out


def silent_ticks(scan: dict, part: str, pad_s: float, levels: np.ndarray) -> set[int]:
    """The ticks of the part's Expert notes that stand where its stem is silent, by the test behind assemble's warning."""
    return {o.tick for o in onsets(scan, part, pad_s) if ASM.silent_onsets([o.t], levels, ASM.LEVEL_FRAME_S)}


def over_silence(rsc: dict, csc: dict, part: str, lag_ms: float, pad_s: float, silent: set[int]) -> dict:
    """The part with and without the notes at `silent`, against the human's."""
    key = (part, "expert")
    without = with_notes(csc, part, lambda notes: [n for n in notes if n["tick"] not in silent])
    a, b = (F.part_measures(rsc, x, part, lag_ms, pad_s) for x in (csc, without))
    rs, cs = S.chart_delay_ms(rsc)[0], S.chart_delay_ms(csc)[0] - lag_ms
    human = S.onsets(S.tracks_by_key(rsc)[key], rs, part)
    ours = sorted((n["ms"] + cs) / 1000 for n in {n["tick"]: n for n in S.tracks_by_key(csc)[key]}.values())
    quiet = {round((n["ms"] + cs) / 1000, 6) for n in S.tracks_by_key(csc)[key] if n["tick"] in silent}
    rt = [o["t"] for o in human]
    partnered = {j for _, j in S.pair(rt, ours)}
    inside = [j for j, t in enumerate(ours) if rt[0] - S.SPAN_MARGIN <= t <= rt[-1] + S.SPAN_MARGIN]
    over = [j for j in inside if round(ours[j], 6) in quiet]
    rest = [j for j in inside if round(ours[j], 6) not in quiet]
    return {"notes": len(ours), "silent": len(silent), "with": a["f1_50"], "without": b["f1_50"],
            "hand_with": a["hand"]["f1"], "hand_without": b["hand"]["f1"], "human": len(rt),
            "human_lost": sum(round(ours[j], 6) in quiet for j in partnered),
            "silent_partnered": [sum(j in partnered for j in over), len(over)],
            "other_partnered": [sum(j in partnered for j in rest), len(rest)]}


def moved_share(report: dict) -> float:
    """The share of ADTOF's hits that end over 25 ms from ADTOF's own time, by report.json."""
    q = report["parts"]["drums"]["quantize"]["expert"]
    return q["moved_25ms"] / q["notes_out"]


def moved_in_chart(app: dict, adtof: dict, pad_s: float, offset_s: float) -> float:
    """The same share read off the chart: the app's hits over 25 ms from the nearest of ADTOF's on that pad, ADTOF's times
    less the part's offset."""
    def hits(scan, shift):
        out: dict[int, list[float]] = {}
        for n in S.tracks_by_key(scan).get(("drums", "expert")) or []:
            lane = S.DRUM_LANE.get(n["type"])
            if lane is not None:
                out.setdefault(lane, []).append((n["ms"] + S.chart_delay_ms(scan)[0]) / 1000 + shift)
        return {k: np.sort(v) for k, v in out.items()}
    ours, theirs = hits(app, -pad_s), hits(adtof, -offset_s)
    far = total = 0
    for lane, times in ours.items():
        own = theirs.get(lane, np.array([math.inf]))
        gaps = np.abs(times[:, None] - own[None, :]).min(axis=1)
        far, total = far + int((gaps > 0.025).sum()), total + len(times)
    return far / total if total else 1.0


def expert_tracks(text: str) -> tuple[TempoMap, list[Track]]:
    """The tempo map and the Expert tracks of a chart that songcharter wrote, as it had them before it reduced them."""
    blocks = _chart_sections(text)
    res = int(next(m[1] for line in blocks["Song"] if (m := re.fullmatch(r"Resolution = (\d+)", line))))
    tempos, signatures = [], []
    for line in blocks["SyncTrack"]:
        tick, _, event = line.partition(" = ")
        kind, *values = event.split()
        if kind == "B":
            tempos.append(Tempo(int(tick), int(values[0])))
        elif kind == "TS":
            signatures.append(TimeSignature(int(tick), int(values[0]), 2 ** int(values[1]) if len(values) > 1 else 4))
    tracks = []
    for name in ("Single", "DoubleBass", "Drums"):
        codes: dict[int, dict[int, int]] = {}
        phrases, solos = [], []
        for line in blocks.get(f"Expert{name}", []):
            tick, _, event = line.partition(" = ")
            kind, *values = event.split()
            if kind == "N":
                codes.setdefault(int(tick), {})[int(values[0])] = int(values[1])
            elif kind == "S":
                phrases.append(Phrase(int(tick), int(values[1]), int(values[0])))
            elif values == ["solo"]:
                solos.append((int(tick), int(tick)))
            elif values == ["soloend"]:
                solos[-1] = (solos[-1][0], int(tick))
        notes: list = []
        for tick, c in sorted(codes.items()):
            if name == "Drums":
                notes += [DrumHit(tick, p, 64 + p in c, accent=33 + p in c and p > 0, ghost=39 + p in c and p > 0)
                          for p in range(5) if p in c] + ([DrumHit(tick, 0, double_kick=True)] if 32 in c else [])
            else:
                frets = tuple(f for f in (0, 1, 2, 3, 4, OPEN) if f in c)
                notes.append(FretNote(tick, frets, max(c[f] for f in frets), 5 in c, 6 in c))
        if notes:
            tracks.append(Track("Expert", name, notes, phrases, solos))
    return TempoMap(res, tempos, signatures or [TimeSignature(0, 4)]), tracks


def rates(scan: dict, seconds: float) -> dict[str, dict[str, float]]:
    """Onsets a second of the song, by part and level."""
    out: dict = {}
    for (part, level), notes in S.tracks_by_key(scan).items():
        out.setdefault(part, {})[level] = round(len({n["tick"] for n in notes}) / seconds, 3)
    return out


def old_rates(folder: Path, seconds: float, reduce: bool = False) -> dict[str, dict[str, float]]:
    """The same of v0.5.0's chart. The fair test had it write Expert only: the lower levels are then made from that Expert
    by the app's reductions, which have not changed since v0.5.0 (`reduce`: do so even when the chart has them)."""
    scan = S.scan(str(folder))
    out = rates(scan, seconds)
    if not reduce and all("easy" in v for v in out.values()):
        return out
    report = read_json(folder / "report.json")
    tempo, tracks = expert_tracks(_decode((folder / "notes.chart").read_bytes()))
    sections = [tick for _, tick, _ in report["sections"]["list"]]
    for t in tracks:
        part = ASM.PART_INSTRUMENT[t.instrument]
        for level in reduce_track(t, tempo, sections=sections,
                                  loudness=report.get("drum_section_loudness_db") if t.is_drums else None):
            out[part][ASM.LEVEL_KEY[level.difficulty]] = round(len({n.tick for n in level.notes}) / seconds, 3)
    return out


def lag_of(label: str, chart: str, lag_ms: float | None, pad_s: float, off: list[str]) -> float:
    """Where the chart's audio is, which is where the chart is read (the fair test's rule); `off` gains a line when that is not
    where its lead-in says. Without a measured place the song has no number."""
    if lag_ms is None:
        raise ToolError(f"{label}, {chart}: its audio cannot be aligned with the song's, so nothing can be scored")
    if abs(lag_ms - 1000 * pad_s) > LAG_MS:
        off.append(f"{chart}: the audio is {lag_ms:.1f} ms late, the lead-in {1000 * pad_s:.1f} ms; scored where the audio is")
    return lag_ms


def measure_song(songs: str, label: str, places: Places) -> dict:
    """Every number of one song: check 1 first, then the human chart."""
    kept = places.out / label
    made = read_json(kept / "made.json")
    out: dict = {"label": label, "parts": made["parts"], "check1": check_song(kept, made),
                 "gate_refused": [s for s, m in made["seeds"].items() if not m["gate_ok"]], "warnings": [], "audio_off": [],
                 "scores": {p: {"app": [], "f3": [], "limits": [], "old": None} for p in made["parts"]},
                 "lines": {"app": [], "old": None}, "silence": {p: [] for p in made["parts"] if p in STRINGS},
                 "rates": {"app": []}}
    ref, old = places.refs / label / "ref", places.old / label
    rsc, osc = S.scan(str(ref)), S.scan(str(old))
    old_report = read_json(old / "report.json")
    warns: list[str] = []
    old_pad = old_report["lead_in"]["pad_seconds"]
    old_lag = lag_of(label, "v0.5.0's chart", F.audio_lag(str(places.audio(label)), str(old), warns), old_pad, out["audio_off"])
    levels = np.load(kept / "levels.npz")
    for seed in SEEDS:
        csc, report = S.scan(str(kept / f"seed{seed}")), read_json(kept / f"seed{seed}" / "report.json")
        pad = report["lead_in"]["pad_seconds"]
        warns += made["seeds"][str(seed)]["warnings"]
        lag = lag_of(label, f"seed {seed}", made["seeds"][str(seed)]["lag_ms"], pad, out["audio_off"])
        for part in made["parts"]:
            row = out["scores"][part]
            row["app"].append(measures(rsc, csc, part, lag, pad))
            if part in STRINGS:
                esc = S.scan(str(kept / f"engine-seed{seed}" / part))
                row["f3"].append(measures(rsc, esc, part, 0.0, 0.0))
                row["limits"].append(measures(rsc, with_notes(esc, part, limits_only), part, 0.0, 0.0))
                if part in report["parts"]:
                    silent = silent_ticks(csc, part, pad, levels[part])
                    said = report["parts"][part]["silent_onsets"]
                    if (said["stem"], said["count"]) != (part, len(silent)):
                        raise ToolError(f"{label} seed {seed} {part}: {len(silent)} notes over silence here, "
                                        f"{said['count']} over the {said['stem']} stem in report.json")
                    out["silence"][part].append(over_silence(rsc, csc, part, lag, pad, silent))
        out["lines"]["app"].append(lines_f1(rsc, csc, lag))
        seconds = report["audio"]["duration"]
        out["rates"]["app"].append(rates(csc, seconds))
        if "drums" in made["parts"]:
            m = out.setdefault("moved", {"app": [], "chart": [], "old": moved_share(old_report)})
            m["app"].append(moved_share(report))
            offset = report["parts"]["drums"]["offset"]["applied"]
            m["chart"].append(moved_in_chart(csc, S.scan(str(kept / "adtof")), pad, offset))
    for part in made["parts"]:
        out["scores"][part]["old"] = measures(rsc, osc, part, old_lag, old_pad)
    out["lines"]["old"] = lines_f1(rsc, osc, old_lag)
    out["rates"].update(old=old_rates(old, seconds),
                        tempo_ratio=round(report["grid"]["bpm_median"] / old_report["grid"]["bpm_median"], 3))
    out["warnings"] = warns
    return out


# ------------------------------------------------------------------------------------------------ the summary

def interval(d: Sequence[float]) -> tuple[float, float] | None:
    """The 95 % interval of the mean of d, the songs drawn again DRAWS times; None under two songs."""
    if len(d) < 2:
        return None
    means = np.random.default_rng(DRAW_SEED).choice(np.asarray(d, float), (DRAWS, len(d))).mean(axis=1)
    return tuple(float(x) for x in np.percentile(means, [2.5, 97.5]))


def mean(values: Sequence[float | None]) -> float | None:
    return None if not len(values) or any(v is None for v in values) else float(np.mean(values))


def seeds_mean(rows: Sequence[dict | None] | None, key: str) -> float | None:
    """The seeds' mean; None unless every seed is there, so that a song with one is seen as missing."""
    if not rows or len(rows) != len(SEEDS) or any(r is None for r in rows):
        return None
    return mean([r[key] for r in rows])


def difference(song: dict, key: str) -> float | None:
    """One song's number in the row `key` of BARS, or None when it has none."""
    if key == "drums_moved":
        m = song.get("moved")
        return None if not m or len(m["app"]) != len(SEEDS) else mean(m["app"]) - m["old"]
    part, measure = key.split("_")
    row = (song.get("scores") or {}).get(part)
    if not row:
        return None
    ours = seeds_mean(row["app"], measure)
    other = seeds_mean(row["f3"], measure) if part in STRINGS else (row["old"] or {}).get(measure)
    return None if ours is None or other is None else ours - other


@dataclass
class Row:
    words: str
    bar: str
    verdict: str                 # HOLDS, FAILS, or NO VERDICT with why
    values: dict[str, float] = field(default_factory=dict)
    interval: tuple[float, float] | None = None
    why: str = ""


def count(values: dict[str, float | None], wanted: Sequence[str]) -> str:
    """What is wrong with the songs behind a row; "" when they are exactly those wanted."""
    missing = [s for s in wanted if values.get(s) is None]
    extra = [s for s in values if s not in wanted]
    return "; ".join(filter(None, ["no number for " + ", ".join(missing) if missing else "",
                                   "not in the set: " + ", ".join(extra) if extra else ""]))


def judge(bar: Bar, values: dict[str, float | None], wanted: Sequence[str]) -> Row:
    text = f"{'above' if bar.above else 'below'} {bar.bar:+.3f}"
    wrong = count(values, wanted)
    if wrong:
        return Row(bar.words, text, "NO VERDICT", {k: v for k, v in values.items() if v is not None}, None, wrong)
    ends = interval([values[s] for s in wanted])
    if ends is None:
        return Row(bar.words, text, "NO VERDICT", values, None, "one song has no interval")
    held = ends[0] > bar.bar if bar.above else ends[1] < bar.bar
    return Row(bar.words, text, "HOLDS" if held else "FAILS", values, ends)


def silence_verdict(values: dict[str, float | None], wanted: Sequence[str]) -> Row:
    words = "guitar F1@50 without the notes over silence minus with them"
    text = "worth building: mean at least +0.005 and low end above 0; not: high end below +0.005"
    wrong = count(values, wanted)
    ends = None if wrong else interval([values[s] for s in wanted])
    if ends is None:
        return Row(words, text, "NO VERDICT", {k: v for k, v in values.items() if v is not None}, None, wrong or "one song")
    m = float(np.mean([values[s] for s in wanted]))
    word = ("WORTH BUILDING" if m >= SILENCE["worth_mean"] and ends[0] > SILENCE["worth_low"] else
            "NOT WORTH IT" if ends[1] < SILENCE["not_high"] else "CANNOT TELL")
    return Row(words, text, word, values, ends)


def silence_change(song: dict, part: str) -> float | None:
    rows = (song.get("silence") or {}).get(part)
    a, b = seeds_mean(rows, "without"), seeds_mean(rows, "with")
    return None if a is None or b is None else a - b


def summarise(songs: str, results: dict[str, dict]) -> dict:
    """Every verdict over `results` ({label: measure_song's}); `ok` only when check 1 and every bar hold on every song and
    nothing is `beside` them: a chart the app's own gate refused, which a person would never get, or audio off its lead-in."""
    wanted = SONGS[songs]
    files = {f"{s} seed {seed} {part}": ((results.get(s) or {}).get("check1") or {}).get(f"seed {seed} {part}")
             for part in STRINGS for s in wanted[part] for seed in SEEDS}
    missing = [k for k, v in files.items() if v is None]
    strangers = sorted(set(results) - set(labels_of(songs)))
    there = {k: v for k, v in files.items() if v is not None}
    unexplained = [[k, *x] for k, v in there.items() for x in v["unexplained"]]
    added = [[k, t] for k, v in there.items() for t in v["added"]]
    books = [[k, b] for k, v in there.items() for b in v["books"]]
    check1 = {"files": len(there), "wanted": len(files), "missing": missing, "strangers": strangers,
              "onsets": sum(v["onsets"] for v in there.values()), "max_ms": max((v["max_ms"] for v in there.values()), default=0),
              "unexplained": unexplained, "added": added, "books": books}
    check1["verdict"] = ("FAILS" if unexplained or added or books else "NO VERDICT" if missing or strangers else "HOLDS")
    rows = []
    for bar in BARS:
        row = judge(bar, {s: difference(r, bar.key) for s, r in results.items() if bar.part in r["parts"]}, wanted[bar.part])
        if bar.key == "drums_moved":
            apart = [f"{s}: {100 * mean(r['moved']['chart']):.1f} % in the chart, {100 * mean(r['moved']['app']):.1f} % in "
                     "report.json" for s, r in results.items() if r.get("moved") and drums_apart(r["moved"])]
            if apart:
                row.verdict, row.why = "FAILS", "; ".join(filter(None, [row.why, "the chart's drums are not where report.json "
                                                                       "says: " + ", ".join(apart)]))
        rows.append(row)
    lines = {s: (mean(r["lines"]["app"]), r["lines"]["old"]) for s, r in results.items()}
    wrong = count({s: None if None in v else 1.0 for s, v in lines.items()}, labels_of(songs))
    app, old = (mean([v[k] for v in lines.values()]) for k in (0, 1))
    trigger = None if wrong or app is None or old is None else app < old
    silence = silence_verdict({s: silence_change(r, "guitar") for s, r in results.items()}, wanted["guitar"])
    held = check1["verdict"] == "HOLDS" and all(r.verdict == "HOLDS" for r in rows) and trigger is not None \
        and silence.verdict != "NO VERDICT"
    refused = [f"{s} seed {k}" for s, r in sorted(results.items()) for k in r["gate_refused"]]
    off = [f"{s}, {x}" for s, r in sorted(results.items()) for x in r["audio_off"]]
    beside = [f"{n} {what}" for n, what in ((len(refused), "of the charts refused by the app's own gate"),
                                            (len(off), "of the charts with audio off its lead-in")) if n]
    return {"check1": check1, "rows": rows, "lines": {"songs": lines, "app": app, "old": old, "trigger": trigger, "why": wrong},
            "silence": silence, "refused": refused, "audio_off": off, "ok": held and not beside,
            "headline": ("NOT everything held" if not held else "The bars held" if beside else "Everything held")
            + "".join(f", {x}" for x in beside) + "."}


def drums_apart(moved: dict) -> bool:
    """Whether the chart's own share of moved hits is not report.json's, in any seed."""
    return any(abs(a - c) > DRUMS_APART for a, c in zip(moved["app"], moved["chart"]))


def num(v: float | None, fmt: str = "%.4f") -> str:
    return "-" if v is None else fmt % v


def ends_of(row: Row) -> str:
    return "-" if row.interval is None else "[%+.4f, %+.4f]" % row.interval


def render(songs: str, results: dict[str, dict], readings: list[dict], costs: dict[str, dict]) -> tuple[str, bool]:
    """The report in Markdown, and whether everything held."""
    got = summarise(songs, results)
    c, out = got["check1"], [f"# The app against the engine's own files: {songs}", ""]
    last = readings[-1] if readings else {}
    because = f", because: {last['because']}" if last.get("because") else ""
    out += [f"Reading {last.get('reading', '?')} of these songs{because}. Songs by label. App at {str(last.get('app'))[:12]}. "
            f"**{got['headline']}**", ""]
    out += ["## Check 1, the same notes", "", f"Bar: {CHECK1}.", "",
            f"**{c['verdict']}**: {c['files']} of {c['wanted']} files, {c['onsets']} onsets, {len(c['unexplained'])} unexplained, "
            f"{len(c['added'])} added, at most {c['max_ms']} ms apart.", ""]
    cut = [(f"{s} {name}", v["rules"]["trim"]) for s, r in sorted(results.items()) for name, v in r["check1"].items()
           if v["counts"]["trim"]]
    out += ["Taken by the trim, to be looked at one by one: " + ("; ".join(
        f"{k} {len(at)}, from {min(at):.1f} s to {max(at):.1f} s" for k, at in cut) or "nothing") + ".", ""]
    out += [f"Missing: {', '.join(c['missing'])}", ""] if c["missing"] else []
    out += [f"Not in the set: {', '.join(c['strangers'])}", ""] if c["strangers"] else []
    out += [f"- unexplained: {k} at {t} s: {what}, {a} -> {b}" for k, t, what, a, b in c["unexplained"]]
    out += [f"- added: {k} at {t} s" for k, t in c["added"]] + [f"- the counts disagree: {k}: {b}" for k, b in c["books"]]
    out += ["", *head("song | file | onsets | trim | clip | 20 ms | limits | state after one | most ms")]
    for s, r in sorted(results.items()):
        for name, v in r["check1"].items():
            n = v["counts"]
            cells = [s, name, v["onsets"], *(n[k] for k in ("trim", "clip", "spacing", "limits", "after")), v["max_ms"]]
            out.append(f"| {' | '.join(map(str, cells))} |")
    out += ["", "Charts the app's own gate refused: " + (", ".join(got["refused"]) or "none") + ".",
            "Charts whose audio is not where their lead-in says: " + ("; ".join(got["audio_off"]) or "none") + ".", ""]
    out += ["## Check 2, our own rules cost nothing", "", "The seeds averaged; the bar is on the 95 % interval's worse end "
            f"({DRAWS} draws of songs, seed {DRAW_SEED}).", "", *head("measure | songs | mean | 95 % | bar | verdict")]
    for r in got["rows"]:
        out.append(f"| {r.words} | {len(r.values)} | {num(mean(list(r.values.values())), '%+.4f')} | {ends_of(r)} | {r.bar} | "
                   f"**{r.verdict}** {r.why} |")
    hand = {s: (difference(r, "guitar_hand"), None if (a := seeds_mean(r["scores"]["guitar"]["limits"], "hand")) is None
                else a - seeds_mean(r["scores"]["guitar"]["f3"], "hand")) for s, r in results.items()}
    known = [v for v in hand.values() if None not in v]
    out += ["", f"Hand: {HAND_RULE}. Our chord limits alone on F3's file change it by "
            f"{num(mean([v[1] for v in known]), '%+.4f')}, the whole app by {num(mean([v[0] for v in known]), '%+.4f')}.", ""]
    for part in ("guitar", "bass", "drums"):
        rows = [(s, r["scores"][part]) for s, r in sorted(results.items()) if part in r["scores"]]
        if not rows:
            continue
        string = part in STRINGS
        out += [f"### {part}", "", *head(
            "song | F1@50 app | F3's file | v0.5.0 | metronome | hand app | F3's file | v0.5.0 | late ms app | F3's file | v0.5.0"
            if string else "song | F1@50 app | v0.5.0 | metronome | moved over 25 ms app | v0.5.0 | late ms app | v0.5.0")]
        sums: list[list] = []
        for s, x in rows:
            old, m = x["old"] or {}, results[s].get("moved")
            cells = [seeds_mean(x["app"], "f1"), *([seeds_mean(x["f3"], "f1")] if string else []), old.get("f1"),
                     seeds_mean(x["app"], "metronome")]
            cells += ([seeds_mean(x["app"], "hand"), seeds_mean(x["f3"], "hand"), old.get("hand")] if string else
                      [mean(m["app"]) if m else None, m["old"] if m else None])
            late = [seeds_mean(x["app"], "late_ms"), *([seeds_mean(x["f3"], "late_ms")] if string else []), old.get("late_ms")]
            sums.append([*cells, *late])
            out.append(f"| {s} | " + " | ".join([num(v) for v in cells] + [num(v, "%+.1f") for v in late]) + " |")
        n = len(sums[0]) - (3 if string else 2)
        means = [num(mean([r[k] for r in sums]), "%.4f" if k < n else "%+.1f") for k in range(len(sums[0]))]
        out += [f"| mean | {' | '.join(means)} |", ""]
    ln = got["lines"]
    out += ["## Measure lines (no bar)", "", f"The trigger: {LINES_RULE}.", "", *head("song | app | v0.5.0"),
            *(f"| {s} | {num(a, '%.3f')} | {num(o, '%.3f')} |" for s, (a, o) in sorted(ln["songs"].items())),
            f"| mean | {num(ln['app'], '%.3f')} | {num(ln['old'], '%.3f')} |", "",
            "**Trigger: " + ("cannot tell" if ln["trigger"] is None else "HIT" if ln["trigger"] else "not hit") + f"** {ln['why']}", ""]
    q = got["silence"]
    out += ["## Notes over silence", "", f"Bar: {q.bar}. The test is the one behind assemble's warning (silent_onsets, "
            f"{ASM.SILENT_DB:.0f} dB under the stem's P95 from 50 ms before to 200 ms after the note).", "",
            f"**{q.verdict}** {q.why}: {q.words}: {num(mean(list(q.values.values())), '%+.4f')} {ends_of(q)}, {len(q.values)} songs.", ""]
    for part in STRINGS:
        rows = [(s, r["silence"][part]) for s, r in sorted(results.items()) if r["silence"].get(part)]
        if not rows:
            continue
        d = {s: silence_change(results[s], part) for s, _ in rows}
        wrong = count(d, SONGS[songs][part])
        ends = None if wrong else interval([d[s] for s in SONGS[songs][part]])
        out += [f"### {part}: {num(mean(list(d.values())), '%+.4f')} " + (f"[{ends[0]:+.4f}, {ends[1]:+.4f}]" if ends else f"({wrong})")
                + f", {len(d)} songs", "", *head("song | notes | over silence | F1@50 with | without | change | human's notes "
                                                 "lost | over silence with a partner | the others with one")]
        total = np.zeros(6)
        for s, two in rows:
            add = [sum(x["human_lost"] for x in two), sum(x["human"] for x in two),
                   *(sum(x[k][i] for x in two) for k in ("silent_partnered", "other_partnered") for i in (0, 1))]
            total += add
            out.append(f"| {s} | {'/'.join(str(x['notes']) for x in two)} | {'/'.join(str(x['silent']) for x in two)} | "
                       f"{num(seeds_mean(two, 'with'))} | {num(seeds_mean(two, 'without'))} | {num(d[s], '%+.4f')} | "
                       + " | ".join(share(*add[k:k + 2]) for k in (0, 2, 4)) + " |")
        ranked = sorted((s for s in d if d[s] is not None), key=lambda s: d[s])
        out += ["| all | | | | | | " + " | ".join(share(*total[k:k + 2]) for k in (0, 2, 4)) + " |", "",
                f"Largest changes: down {ranked[0]} ({d[ranked[0]]:+.4f}), up {ranked[-1]} ({d[ranked[-1]]:+.4f}).", ""]
    doubled = [s for s, r in sorted(results.items()) if TWICE[0] <= r["rates"]["tempo_ratio"] <= TWICE[1]]
    out += ["## Notes a second at the lower levels (no bar)", "", "The songs that the app counts at twice v0.5.0's tempo: "
            + (", ".join(doubled) or "none here, so every song is shown") + ".", "",
            *head("song | tempo app / v0.5.0 | part | hard app | v0.5.0 | medium app | v0.5.0 | easy app | v0.5.0")]
    for s in doubled or sorted(results):
        r = results[s]["rates"]
        for part in results[s]["parts"]:
            cells = []
            for level in ("hard", "medium", "easy"):
                cells += [mean([(x.get(part) or {}).get(level) for x in r["app"]]), (r["old"].get(part) or {}).get(level)]
            out.append(f"| {s} | {r['tempo_ratio']:.2f} | {part} | " + " | ".join(num(v, "%.2f") for v in cells) + " |")
    diffs = {s: difference(r, "guitar_f1") for s, r in results.items()}
    scores = {s: seeds_mean(r["scores"]["guitar"]["app"], "f1") for s, r in results.items() if "guitar" in r["scores"]}
    if diffs and None not in diffs.values():
        out += ["", "## The songs to look at in the preview", "", f"Most lost to the app's own rules: {min(diffs, key=diffs.get)} "
                f"({min(diffs.values()):+.4f}). Lowest guitar F1@50 in the app: {min(scores, key=scores.get)} ({min(scores.values()):.4f}). "
                "The pictures are in <out>/<label>/preview/ (seed 1).", ""]
    said = [f"- {s}: {w}" for s, r in sorted(results.items()) for w in r["warnings"]]
    out += ["## Warnings of the scorer", "", *(said or ["none"]), ""]
    if costs:
        total = [sum(v["seconds"].get(k, 0) for k in WHOLE) + v.get("measure_s", 0) for v in costs.values()]
        out += ["## What it took", "", f"{len(costs)} songs, {sum(total) / 60:.0f} minutes in the lock ({min(total):.0f} to "
                f"{max(total):.0f} s a song), "
                f"at most {max(v['work_bytes'] for v in costs.values()) / 2 ** 30:.2f} GB of work at a time.", ""]
    return "\n".join(out) + "\n", got["ok"]


def head(names: str) -> list[str]:
    """A table's first two lines."""
    return [f"| {names} |", "|" + "---|" * (names.count("|") + 1)]


def share(n: float, of: float) -> str:
    return f"{100 * n / of:.1f} % of {of:.0f}" if of else "none"


# ------------------------------------------------------------------------------------------------ the run

def app_code() -> str:
    """The app as it is on disk: its Python, its settings and its scripts."""
    h = hashlib.sha256()
    for p in sorted((ROOT / "songcharter").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(f"{p.relative_to(ROOT).as_posix()} {sha256(p)}\n".encode())
    return h.hexdigest()


def check_code() -> str:
    """This check and the scorer it uses."""
    scorer = ROOT / "eval" / "scorer"
    return hashlib.sha256("".join(sha256(p) for p in (Path(__file__), scorer / "feel.py", scorer / "score.py",
                                                      scorer / "scan_notes.cjs")).encode()).hexdigest()


def open_reading(songs: str, out: Path, reading: int | None, because: str | None) -> dict:
    """The reading this run belongs to (readings.json). The same code goes on with the last one. The 24 songs are read once:
    other code there is another reading, which has to be asked for with its number and a reason."""
    file = out / "readings.json"
    readings = read_json(file) if file.is_file() else []
    if readings and readings[-1]["songs"] != songs:
        raise InputError(f"{out} holds {readings[-1]['songs']}, not {songs}")
    code = {"app": app_code(), "check": check_code()}
    last = readings[-1] if readings else None
    if last and all(last[k] == v for k, v in code.items()) and reading in (None, last["reading"]):
        return last
    number = last["reading"] + 1 if last else 1
    if songs == "fair24":
        if reading != number:
            raise InputError(f"the 24 songs are read once: this would be reading {number} here (the code is not the last "
                             f"reading's, or there was none), so say --reading {number}" + (" --because WHY" if last else ""))
        if number > 1 and not (because or "").strip():
            raise InputError(f"reading {number} of the 24 songs needs --because: only a bug fix is a reason")
    entry = {"songs": songs, "reading": number, "because": because, **code}
    write_json(file, [*readings, entry])
    return entry


def do_song(songs: str, label: str, places: Places, entry: dict, say: Callable[[str], None]) -> None:
    """One song, inside the heavy lock: its charts, unless they are this app's already, then its numbers."""
    check_rules()
    check_disk(places.out)
    made = places.out / label / "made.json"
    if not made.is_file() or read_json(made)["app"] != entry["app"]:
        make_charts(songs, label, places, say)
    t0 = time.perf_counter()
    result = measure_song(songs, label, places)
    result.update({k: entry[k] for k in ("reading", "app", "check")}, measure_s=round(time.perf_counter() - t0, 1))
    write_json(places.out / label / "song.json", result)
    say(f"{label}: measured in {result['measure_s']} s")


def finished(out: Path, label: str, entry: dict) -> dict | None:
    """The song's numbers when they are this reading's by this code."""
    file = out / label / "song.json"
    if not file.is_file():
        return None
    got = read_json(file)
    return got if all(got.get(k) == entry[k] for k in ("reading", "app", "check")) else None


def write_report(songs: str, out: Path) -> tuple[bool, str]:
    """<out>/result.md; whether everything held, and its headline."""
    readings = read_json(out / "readings.json")
    results = {s: r for s in labels_of(songs) if (r := finished(out, s, readings[-1])) is not None}
    costs = {s: {**read_json(out / s / "made.json"), "measure_s": r["measure_s"]} for s, r in results.items()}
    text, ok = render(songs, results, readings, costs)
    (out / "result.md").write_text(text, encoding="utf-8")
    return ok, summarise(songs, results)["headline"]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.app_engine_check", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=("run", "song", "report"), help="song: one song, for `run`'s own use")
    ap.add_argument("--songs", choices=tuple(SONGS), required=True)
    ap.add_argument("--out", type=Path, required=True)
    for name in ("--refs", "--engine", "--jobs", "--old"):
        ap.add_argument(name)
    ap.add_argument("--only", help="labels, comma-separated: the rest is missing in the report, which then has no verdict")
    ap.add_argument("--reading", type=int)
    ap.add_argument("--because")
    a = ap.parse_args(argv)
    say = lambda text: print(time.strftime("%H:%M:%S", time.gmtime()), text, flush=True)   # noqa: E731
    out = a.out.resolve()
    try:
        if a.do == "report":
            ok, said = write_report(a.songs, out)
            print(f"{out / 'result.md'}: {said}")
            return 0 if ok else 1
        if None in (a.refs, a.engine, a.jobs, a.old):
            raise InputError("--refs, --engine, --jobs and --old are needed to chart")
        places = Places(Path(a.refs).resolve(), a.engine, a.jobs, Path(a.old).resolve(), out)
        labels = a.only.split(",") if a.only else labels_of(a.songs)
        if set(labels) - set(labels_of(a.songs)):
            raise InputError(f"not songs of {a.songs}: {', '.join(sorted(set(labels) - set(labels_of(a.songs))))}")
        if a.do == "run" and not os.environ.get("SONGCHARTER_ALLIN1_PYTHON"):
            raise InputError("set $SONGCHARTER_ALLIN1_PYTHON: without allin1 the app falls back, and no chart is kept")
        out.mkdir(parents=True, exist_ok=True)
        check_rules()
        entry = open_reading(a.songs, out, a.reading, a.because)
        if a.do == "song":
            for label in labels:
                do_song(a.songs, label, places, entry, say)
            return 0
        failed = []
        (out / "STOP").unlink(missing_ok=True)
        for label in labels:
            if (out / "STOP").exists():
                say("STOP: ended; the same command goes on")
                return 1
            if finished(out, label, entry):
                continue
            again = ["song", "--songs", a.songs, "--only", label, "--out", str(out), "--refs", a.refs, "--engine", a.engine,
                     "--jobs", a.jobs, "--old", a.old, "--reading", str(entry["reading"])]
            code = subprocess.run([str(ROOT / "tools" / "heavy.sh"), sys.executable, "-m", "eval.app_engine_check", *again],
                                  cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT),
                                                 "SONGCHARTER_HEAVY_MIN_FREE_GB": str(MIN_FREE_GB)}).returncode
            if code == 2:
                raise InputError(f"stopped at {label}: see above")
            if code or not finished(out, label, entry):
                say(f"{label}: FAILED (exit {code})")
                failed.append(label)
        ok, said = write_report(a.songs, out)
        say(f"{out / 'result.md'}: {said}" + (f" Failed: {', '.join(failed)}." if failed else ""))
        return 0 if ok else 1
    except ToolError as e:
        print(f"app_engine_check: {e}", file=sys.stderr)
        return 1
    except (InputError, OSError) as e:
        print(f"app_engine_check: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
