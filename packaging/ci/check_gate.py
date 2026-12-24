#!/usr/bin/env python3
"""check_gate.py: did `songcharter chart` build a playable song folder that passed its own gate?

    python packaging/ci/check_gate.py SONG_FOLDER [ANSWER.json]

It passes when:
- the folder holds notes.chart, song.ini, song.ogg and report.json;
- report.json's gate.ok is true;
- scan-chart ran on the folder (gate.scan_chart.ran), found it playable, and found 0 chart issues;
- guitar, bass and drums each have Expert onsets (report.json's tracks.<part>.expert.onsets above 0). The planning run
  of make_clip.py's 30-s clip had 23, 120 and 119;
- there is no SONG_FOLDER.failed beside it;
- with ANSWER.json, make_clip.py's own answer for the clip that was charted, the chart is that music: at its tempo, its
  drums, kicks, snares and bass notes where the clip has them (F1 at 50 ms, 0.95 or more, after report.json's lead-in),
  not 30 ms or more early or late as a whole, and on the 30-s clip exactly 23 guitar onsets. The guitar's number is a
  tripwire, not a mark: the engine hears 23 of the 104 chords, on every machine so far, so another number means that
  something changed. When that was meant, change GUITAR_ONSETS.

A build the gate fails is written to SONG_FOLDER.failed instead (songcharter.assemble.FAILED_SUFFIX), and SONG_FOLDER
keeps what an earlier build left there, which may pass. A build that passes deletes the .failed folder
(assemble.assemble), so a .failed beside the folder always means the latest build into it failed: that fails the
check, with the .failed report's own failures listed, so the log says why. No report times are compared: none are
needed, and the mtimes of folders that CI copies or restores would not be safe to compare.
Exit 0: pass, with one summary line. Exit 1: each failure listed. Exit 2: bad usage. Standard library only, so any
Python runs it.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

FILES = ("notes.chart", "song.ini", "song.ogg", "report.json")
PARTS = ("guitar", "bass", "drums")
GUITAR_ONSETS = {30: 23}    # the clip's seconds: the Expert guitar onsets its chart has had since 2026-11-03
MIN_F1, TOLERANCE_S, MAX_OFF_MS, MAX_OFF_BPM = 0.95, 0.050, 30.0, 0.5
# what is held against the clip: its Expert section in notes.chart, and the note numbers (None: any)
HEARD = {"drums": ("ExpertDrums", None), "kick": ("ExpertDrums", {0}), "snare": ("ExpertDrums", {1}),
         "bass": ("ExpertDoubleBass", None)}
FAILED_SUFFIX = ".failed"   # songcharter.assemble.FAILED_SUFFIX


def check(folder: Path) -> tuple[list[str], dict]:
    """The failures of one song folder, and what the summary line shows."""
    failures = [f"no {name}" for name in FILES if not (folder / name).is_file()]
    if "no report.json" in failures:
        return failures, {}
    try:
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return failures + [f"report.json cannot be read: {e}"], {}
    if not isinstance(report, dict):
        return failures + ["report.json is not an object"], {}

    gate = report.get("gate") if isinstance(report.get("gate"), dict) else {}
    if gate.get("ok") is not True:
        failures.append(f"gate.ok is {gate.get('ok')!r}, with {gate.get('errors')!r} errors: "
                        + "; ".join(f"{i.get('kind')}: {i.get('message')}" for i in gate.get("issues") or []
                                    if isinstance(i, dict) and i.get("error"))[:2000])
    scan = gate.get("scan_chart") if isinstance(gate.get("scan_chart"), dict) else {}
    if scan.get("ran") is not True:
        failures.append(f"scan-chart did not run ({scan.get('reason', 'no gate.scan_chart')})")
    else:
        if scan.get("playable") is not True:
            failures.append(f"scan-chart: playable is {scan.get('playable')!r}")
        if scan.get("chart_issues") != 0:
            failures.append(f"scan-chart: {scan.get('chart_issues')!r} chart issues, not 0")

    tracks = report.get("tracks") if isinstance(report.get("tracks"), dict) else {}
    onsets = {}
    for part in PARTS:
        expert = (tracks.get(part) or {}).get("expert") if isinstance(tracks.get(part), dict) else None
        onsets[part] = n = expert.get("onsets") if isinstance(expert, dict) else None
        if not isinstance(n, int) or n <= 0:
            failures.append(f"{part}: no Expert onsets ({'no Expert track' if n is None else n})")
    return failures, {"scan": scan, "onsets": onsets}


def read_chart(text: str) -> tuple[list[float], dict[str, list[tuple[float, int]]]]:
    """A notes.chart's tempos (BPM), and each section's notes as (second, note number)."""
    sections = {name: re.findall(r"^\s*(\d+) = (.+?)\s*$", body, re.M)
                for name, body in re.findall(r"^\[(\w+)\]\s*\{(.*?)^\}", text, re.M | re.S)}
    resolution = int(re.search(r"^\s*Resolution = (\d+)", text, re.M)[1])
    tempos = [(int(tick), int(e[2:]) / 1000) for tick, e in sections["SyncTrack"] if e.startswith("B ")]

    def second(tick: int) -> float:
        at = 0.0
        for (start, bpm), (end, _) in zip(tempos, tempos[1:] + [(tick, 0.0)]):
            at += max(0, min(end, tick) - start) * 60 / (bpm * resolution)
        return at
    return [bpm for _, bpm in tempos], {
        name: [(second(int(tick)), int(e.split()[1])) for tick, e in events if e.startswith("N ")]
        for name, events in sections.items()}


def paired(want: list[float], got: list[float]) -> list[float]:
    """got minus want of each pair, one to one within 50 ms (both sorted)."""
    out, j = [], 0
    for t in want:
        while j < len(got) and got[j] < t - TOLERANCE_S:
            j += 1
        if j < len(got) and got[j] <= t + TOLERANCE_S:
            out.append(got[j] - t)
            j += 1
    return out


def against(folder: Path, answer: dict, onsets: dict) -> tuple[list[str], list[str]]:
    """The chart against the clip it was made from: the failures, and what was measured."""
    pad = (json.loads((folder / "report.json").read_text(encoding="utf-8")).get("lead_in") or {}).get("pad_seconds")
    if not isinstance(pad, (int, float)):
        return ["report.json does not say the lead-in (lead_in.pad_seconds)"], []
    tempos, notes = read_chart((folder / "notes.chart").read_text(encoding="utf-8-sig"))
    failures, seen = [], [f"{tempos[0]:.2f} BPM"]
    if max(abs(bpm - answer["bpm"]) for bpm in tempos) > MAX_OFF_BPM:
        failures.append(f"the tempo is {', '.join(f'{b:.2f}' for b in tempos[:6])} BPM, not {answer['bpm']:g}")
    for name, (section, kinds) in HEARD.items():
        want = answer["times"][name]
        got = sorted({t - pad for t, n in notes.get(section, []) if kinds is None or n in kinds})
        off = paired(want, got)
        f1 = 2 * len(off) / (len(want) + len(got))
        late = 1000 * statistics.median(off) if off else 0.0
        seen.append(f"{name} F1 {f1:.3f}, {late:+.1f} ms")
        if f1 < MIN_F1:
            failures.append(f"{name}: F1 {f1:.3f} against the clip, under {MIN_F1} ({len(off)} of {len(want)} in place, "
                            f"{len(got)} charted)")
        if abs(late) >= MAX_OFF_MS:
            failures.append(f"{name}: {abs(late):.1f} ms {'late' if late > 0 else 'early'} as a whole")
    guitar = GUITAR_ONSETS.get(answer["seconds"])
    if guitar is not None and onsets["guitar"] != guitar:
        failures.append(f"guitar: {onsets['guitar']} onsets, not {guitar} as in every chart of this clip before: "
                        f"something changed what the guitar engine hears (check_gate.py's GUITAR_ONSETS)")
    return failures, seen


def main(argv: list[str]) -> int:
    if argv in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if len(argv) not in (1, 2):
        print("usage: check_gate.py SONG_FOLDER [ANSWER.json]", file=sys.stderr)
        return 2
    try:
        answer = json.loads(Path(argv[1]).read_text(encoding="utf-8")) if len(argv) > 1 else None
    except (OSError, ValueError) as e:
        print(f"check_gate: the clip's answer cannot be read: {e}", file=sys.stderr)
        return 2
    folder = Path(argv[0])
    failed = folder.with_name(folder.name + FAILED_SUFFIX)
    if failed.exists():
        failures, _ = check(failed)
        old = " (the song folder beside it holds an earlier build)" if folder.is_dir() else ""
        print(f"check_gate: FAIL, the latest build went to {failed}: the gate failed it{old}",
              *(f"  {f}" for f in failures), sep="\n")
        return 1
    if not folder.is_dir():
        print(f"check_gate: FAIL, no song folder at {folder} (nor {failed.name})")
        return 1
    failures, seen = check(folder)
    heard = []
    if answer is not None and not failures:
        failures, heard = against(folder, answer, seen["onsets"])
    if failures:
        print(f"check_gate: FAIL, {folder}:", *(f"  {f}" for f in failures), sep="\n")
        return 1
    counts = ", ".join(f"{part} {n}" for part, n in seen["onsets"].items())
    print(f"check_gate: ok, {folder}: gate ok, scan-chart {seen['scan'].get('version')} playable with 0 chart issues; "
          f"Expert onsets {counts}" + (f"; against the clip: {'; '.join(heard)}" if heard else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
