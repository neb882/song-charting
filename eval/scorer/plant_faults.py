#!/usr/bin/env python3
"""Do the measuring tools' tests catch a wrong measure? One fault at a time is planted in a copy of the checkout, and the
tests of that file are run there: they must fail.

    python eval/scorer/plant_faults.py [NAME ...]      # default: every fault; a NAME is any part of a fault's name
    python eval/scorer/plant_faults.py --list

Run it after a change to a measuring tool or to its tests, and give the change's own faults a line in FAULTS. The copy
holds the tracked files as they are now, uncommitted changes included; the checkout itself is never touched.
SONGCHARTER_SCAN_CHART names the scan.cjs whose folder has scan-chart, when this checkout's tools/scan-chart has none.
All of them take minutes: through tools/heavy.sh on a shared machine. Exit 0: every fault was caught; 1: one was not;
2: the tests do not pass (or do not run) without a fault, so they prove nothing."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
SCORE = "eval/scorer/score.py"
SCAN = "eval/scorer/scan_notes.cjs"
SCORER_TESTS = ("tests/test_scorer.py",)
GOLDEN = "eval/golden.py"
GOLDEN_TESTS = ("tests/test_golden.py",)
CLIP = "packaging/ci/check_gate.py"
CLIP_TESTS = tuple(f"packaging/ci/test_ci.py::test_{t}" for t in (
    "a_chart_of_the_clip_passes_against_its_answer", "a_chart_that_is_not_the_clip_fails_though_its_gate_passed"))


class Fault(NamedTuple):
    name: str
    file: str
    old: str                 # exactly once in the file
    new: str
    tests: tuple[str, ...] = SCORER_TESTS


FAULTS = [
    # the audit's of 2026-12-23: all but the first passed every test there was
    Fault("extra notes cost no precision", SCORE,
          "return len(mj) + sum(1 for j, t in enumerate(ct) if j not in mj and span[0] <= t <= span[1])",
          "return len(mj)"),
    Fault("the audio's lag added, not taken off", SCORE, "cand_shift = cdel - lag_ms", "cand_shift = cdel + lag_ms"),
    Fault("song.ini's delay ignored", SCORE, "    d = sc.get('delay') or 0\n", "    d = 0\n"),
    Fault("F1@50 matched at 100 ms", SCORE, "        pairs = match(rt, ct, tol)\n",
          "        pairs = match(rt, ct, 0.100)\n"),
    Fault("exact lanes always agree", SCORE,
          "exact = [frozenset(ro[i]['lanes']) == frozenset(co[j]['lanes']) for i, j in pairs]",
          "exact = [True for i, j in pairs]"),
    Fault("lane direction always agrees", SCORE, "agree += sr_ == sc_", "agree += True"),
    Fault("green and red lanes swapped", SCORE, "'green': 0, 'red': 1,", "'green': 1, 'red': 0,"),
    Fault("kick and snare swapped", SCORE, "DRUM_LANE = {'kick': 0, 'redDrum': 1,",
          "DRUM_LANE = {'kick': 1, 'redDrum': 0,"),
    Fault("cymbals always agree", SCORE, "ag = sum(rc[i] == cc[j] for i, j in near)", "ag = len(near)"),
    Fault("pads matched at 200 ms", SCORE, "pp = match(rp, cp, 0.050)", "pp = match(rp, cp, 0.200)"),
    Fault("beats matched at 200 ms", SCORE, "BEAT_TOL = 0.070", "BEAT_TOL = 0.200"),
    # which note is compared with which
    Fault("notes compared with the first within 100 ms", SCORE, "    pairs = pair(rt, on_time)\n",
          "    pairs = match(rt, on_time, 0.100)\n"),
    Fault("the constant offset not taken off", SCORE, "    on_time = ct - (late or 0.0)\n", "    on_time = ct\n"),
    Fault("the constant offset added", SCORE, "    on_time = ct - (late or 0.0)\n", "    on_time = ct + (late or 0.0)\n"),
    Fault("cymbals compared with the offset left on", SCORE, "near = pair(rp, cp - (late or 0.0))", "near = pair(rp, cp)"),
    Fault("an offset found where there is none", SCORE, "    if 2 * max(counts) < min(len(rt), len(ct)) or",
          "    if"),
    Fault("the offset kept to 5-ms steps", SCORE,
          "return best + float(np.median([ct[j] - best - rt[i] for i, j in pair(rt, ct - best, OFFSET_TOL)]))",
          "return best"),
    Fault("pairs may cross", SCORE,
          "if (k == 0 or pairs[k - 1][1] < j) and (k == len(pairs) or (pairs[k][0] > i and pairs[k][1] > j)):",
          "if all(i != a and j != b for a, b in pairs):", (*SCORER_TESTS, "tests/test_feel.py")),
    # the metronome beside each F1
    Fault("the metronome plays 8ths alone", SCORE, "GRIDS = {'8ths': 2, '16ths': 4}", "GRIDS = {'8ths': 2}"),
    Fault("the metronome plays 16ths alone", SCORE, "GRIDS = {'8ths': 2, '16ths': 4}", "GRIDS = {'16ths': 4}"),
    Fault("the worse grid is the metronome's", SCORE, "m['metronome'] = {'onset_%dms' % int(tol * 1000): max(",
          "m['metronome'] = {'onset_%dms' % int(tol * 1000): min("),
    Fault("a window's metronome is the worst", SCORE, "row['metronome'] = max(", "row['metronome'] = min("),
    Fault("the metronome plays the chart's own tempo map", SCORE, "tempo=(rsc, ref_shift))",
          "tempo=(csc, cand_shift))"),
    # the timing numbers
    Fault("the offset is looked for within 60 ms", SCORE, "OFFSET_TOL = 0.120, ", "OFFSET_TOL = 0.060, "),
    Fault("the spread is always 0", SCORE, "float(np.median([abs((ct[j]", "float(np.median([0 * abs((ct[j]"),
    # fast runs
    Fault("placement in fast runs at 50 ms", SCORE, "FAST_GAP, FAST_NOTES, FAST_TOL = 0.125, 8, 0.025",
          "FAST_GAP, FAST_NOTES, FAST_TOL = 0.125, 8, 0.050"),
    Fault("fast runs judged with the offset left on", SCORE, "fast_runs([o['t'] for o in ro], on_time)",
          "fast_runs([o['t'] for o in ro], [o['t'] for o in co])"),
    Fault("a fast run may have a gap", SCORE, "rt[i] - rt[i - 1] > FAST_GAP + EPS:", "rt[i] - rt[i - 1] > 0.130:"),
    Fault("the even spread starts in one place", SCORE, "FAST_PHASES = 20 ", "FAST_PHASES = 1 "),
    Fault("the ratio is the human's over ours", SCORE, "'ratio_cand_ref': ratio(nc, nr)}",
          "'ratio_cand_ref': ratio(nr, nc)}"),
    # disco flips
    Fault("a disco flip left as written", SCAN,
          "if (!n.flags.includes('disco') || !swap[n.type]) return n;", "return n;"),
    Fault("a noflip section flipped too", SCAN,
          "!n.flags.includes('disco')", "!n.flags.some(f => /^disco/.test(f))"),
    Fault("a flipped hi-hat is a tom", SCAN, "['yellowDrum', ['cymbal']]", "['yellowDrum', ['tom']]"),
    # golden diff
    Fault("a worse F1 passes", GOLDEN, '"exit": 1 if unexpected or worse else 0,', '"exit": 1 if unexpected else 0,',
          GOLDEN_TESTS),
    Fault("WORSE begins at any fall", GOLDEN, "change >= -WORSE - 1e-9", "change >= -1e-9", GOLDEN_TESTS),
    Fault("a part that is gone is left out of the pool", GOLDEN, "for a, b in pairs if a or b]",
          "for a, b in pairs if a and b]", GOLDEN_TESTS),
    Fault("--accept-drop takes any fall", GOLDEN, "if most is not None and change >= -most - 1e-9:",
          "if most is not None:", GOLDEN_TESTS),
    Fault("a moved F1 on the same notes is not noted", GOLDEN, "if not changed and fa and fb and fa[\"f1\"] != fb[\"f1\"]",
          "if False", GOLDEN_TESTS),
    Fault("golden's F1@50 is the one at 100 ms", GOLDEN, '"f1_50": _prf(t["onset_50ms"])',
          '"f1_50": _prf(t["onset_100ms"])', GOLDEN_TESTS),
    Fault("golden's metronome at 50 ms is the one at 100 ms", GOLDEN, 'beside.get(k := f"onset_{ms}ms")',
          'beside.get(k := "onset_100ms")', GOLDEN_TESTS),
    Fault("Medium and Easy are never WORSE", GOLDEN, "if change is None or change >=",
          'if level in ("medium", "easy") or change is None or change >=', GOLDEN_TESTS),
    Fault("a part no song has any more is left out of the pool", GOLDEN, "        if not pairs:\n",
          '        if not any(b["n_cand"] for _, b in pairs):\n', GOLDEN_TESTS),
    Fault("a part's --accept-drop beats its level's", GOLDEN,
          "accept.get((part, level), accept.get((part, None)))", "accept.get((part, None), accept.get((part, level)))",
          GOLDEN_TESTS),
    Fault("a song scored in one run only passes", GOLDEN,
          'if (o.get("scores") is None) != (n.get("scores") is None):', "if False:", GOLDEN_TESTS),
    Fault("a part that is gone is not named", GOLDEN, "            if lost:\n", "            if False:\n",
          GOLDEN_TESTS),
    Fault("two runs without a score pass in silence", GOLDEN, "        verdict += f\"; {UNSCORED}\"\n",
          "        pass\n", GOLDEN_TESTS),
    # CI's clip against its own answer
    Fault("the clip's lead-in left on", CLIP, "sorted({t - pad for t, n", "sorted({t for t, n", CLIP_TESTS),
    Fault("the clip's F1 has no bar", CLIP, "if f1 < MIN_F1:", "if f1 < 0:", CLIP_TESTS),
    Fault("the clip's kick may be any drum", CLIP, '"kick": ("ExpertDrums", {0})', '"kick": ("ExpertDrums", {0, 1, 2})',
          CLIP_TESTS),
    Fault("a chart early as a whole passes", CLIP, "if abs(late) >= MAX_OFF_MS:", "if late >= MAX_OFF_MS:", CLIP_TESTS),
    Fault("the clip's tempo is not checked", CLIP, "for bpm in tempos) > MAX_OFF_BPM:", "for bpm in tempos) > 1000:",
          CLIP_TESTS),
    Fault("the clip's extra notes cost nothing", CLIP, "(len(want) + len(got))", "(len(want) + len(off))",
          CLIP_TESTS),
    Fault("the clip's first tempo alone is checked", CLIP, "for bpm in tempos) >", "for bpm in tempos[:1]) >",
          CLIP_TESTS),
    Fault("the clip's tempo may be 5 BPM off", CLIP, "MAX_OFF_BPM = 0.95, 0.050, 30.0, 0.5",
          "MAX_OFF_BPM = 0.95, 0.050, 30.0, 5.0", CLIP_TESTS),
    Fault("the clip's tempo changes move no note", CLIP, "zip(tempos, tempos[1:] + [(tick, 0.0)])",
          "zip(tempos[:1], [(tick, 0.0)])", CLIP_TESTS),
    Fault("the clip's guitar count is not checked", CLIP, 'onsets["guitar"] != guitar:', 'onsets["guitar"] < 1:',
          CLIP_TESTS),
]


def copy(to: Path) -> None:
    """The tracked files, as they are in the checkout."""
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
    for name in names.decode().split("\0"):
        if name and (ROOT / name).is_file():
            (to / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, to / name)


def run_tests(tree: Path, tests: tuple[str, ...]) -> tuple[int, str]:
    """pytest's exit status in the copy and its last line."""
    scan = os.environ.get("SONGCHARTER_SCAN_CHART") or ROOT / "tools" / "scan-chart" / "scan.cjs"
    env = {**os.environ, "PYTHONPATH": str(tree), "PYTHONDONTWRITEBYTECODE": "1", "SONGCHARTER_SCAN_CHART": str(scan)}
    p = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                        f"--basetemp={tree.parent / 'pytest'}", "-k", "not can_still_be_planted", *tests],
                       cwd=tree, env=env, capture_output=True, text=True)
    return p.returncode, (p.stdout.strip().splitlines() or [p.stderr.strip()[-300:]])[-1]


def main(argv: list[str]) -> int:
    if argv == ["--list"]:
        print("\n".join(f"{f.name}  [{f.file}]" for f in FAULTS))
        return 0
    faults = [f for f in FAULTS if not argv or any(a.lower() in f.name.lower() for a in argv)]
    if not faults:
        print(f"plant_faults: no fault is named like {' '.join(argv)}: see --list", file=sys.stderr)
        return 2
    missed = []
    with tempfile.TemporaryDirectory(prefix="plant-faults-") as tmp:
        tree = Path(tmp) / "tree"
        copy(tree)
        for tests in dict.fromkeys(f.tests for f in faults):
            code, last = run_tests(tree, tests)
            print(f"no fault: {' '.join(tests)}: {last}", flush=True)
            if code or "skipped" in last:
                print("plant_faults: the tests must all run and pass without a fault first", file=sys.stderr)
                return 2
        for f in faults:
            file = tree / f.file
            whole = file.read_text(encoding="utf-8")
            if whole.count(f.old) != 1:
                print(f"plant_faults: {f.name}: its text is in {f.file} {whole.count(f.old)} times, not once",
                      file=sys.stderr)
                return 2
            file.write_text(whole.replace(f.old, f.new), encoding="utf-8")
            code, last = run_tests(tree, f.tests)
            file.write_text(whole, encoding="utf-8")
            caught = code == 1                      # pytest: 1 is a failed test; anything else is no proof
            missed += [] if caught else [f.name]
            print(f"{'caught    ' if caught else 'NOT CAUGHT'} {f.name}: {last}", flush=True)
    print(f"plant_faults: {len(faults) - len(missed)} of {len(faults)} caught"
          + (f"; NOT caught: {'; '.join(missed)}" if missed else ""))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
