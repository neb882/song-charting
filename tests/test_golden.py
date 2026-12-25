"""eval/golden.py: the track hash, --expect, the diff's statuses, tables and exit codes, and run's kept and private
work folders (with stand-ins for the build, the scan and the scorer). Synthetic song folders and summaries only: no
audio, reference charts or stems in the repository (the one WAV is a second of sine written into a test folder)."""
import json
import os
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from eval import golden as G
from songcharter import audio as A
from songcharter.chart import STAR_POWER, Chart, FretNote, Phrase, SongInfo, Track, write_chart
from songcharter.ini import write_ini
from songcharter.tempo import Tempo, TempoMap


# ------------------------------------------------------------------------------------------------ the hash

@pytest.fixture(scope="module")
def scan_env():
    try:
        script = G.scan_chart_script()
        G.node()
    except G.Refused as e:
        pytest.skip(f"scan-chart is not here ({e})")
    return {**os.environ, "SONGCHARTER_SCAN_CHART": str(script)}


def _notes(n, step=480, start=1920):
    return [FretNote(start + k * step, (k % 5,)) for k in range(n)]


def song_folder(path: Path, guitar=None, hard=None, bass=None, phrases=()) -> Path:
    """A song folder of notes.chart and song.ini (no audio): guitar Expert and Hard, bass Expert."""
    guitar = _notes(8) if guitar is None else guitar
    hard = _notes(8, step=960) if hard is None else hard
    bass = _notes(6, step=640) if bass is None else bass
    tracks = [Track("Expert", "Single", guitar, list(phrases)), Track("Hard", "Single", hard),
              Track("Expert", "DoubleBass", bass)]
    chart = Chart(SongInfo("Golden", "Tests", charter="songcharter"), TempoMap(480, [Tempo(0, 120000)]), [], tracks)
    path.mkdir(parents=True)
    (path / "notes.chart").write_text(write_chart(chart), encoding="utf-8", newline="")
    (path / "song.ini").write_text(write_ini(chart), encoding="utf-8", newline="")
    return path


def hashes(folder, env):
    return {(p, d): e["hash"] for p, lv in G.parts(G.scan(folder, env)).items() for d, e in lv.items()}


def test_the_same_notes_give_the_same_hash(tmp_path, scan_env):
    a = G.song_entry(G.scan(song_folder(tmp_path / "a"), scan_env))
    b = G.song_entry(G.scan(song_folder(tmp_path / "b"), scan_env))
    assert a == b
    assert set(a["parts"]) == {"guitar", "bass"} and list(a["parts"]["guitar"]) == ["expert", "hard"]
    assert a["parts"]["guitar"]["expert"]["onsets"] == 8 and len(a["parts"]["guitar"]["expert"]["hash"]) > 20


@pytest.mark.parametrize("change", ["fret", "tick", "sustain", "star power"])
def test_one_changed_note_changes_its_tracks_hash_only(tmp_path, scan_env, change):
    base = hashes(song_folder(tmp_path / "base"), scan_env)
    notes = _notes(8)
    phrases = ()
    if change == "fret":
        notes[3] = FretNote(notes[3].tick, (4,))
    elif change == "tick":
        notes[3] = FretNote(notes[3].tick + 120, notes[3].frets)
    elif change == "sustain":
        notes[3] = FretNote(notes[3].tick, notes[3].frets, length=240)
    else:
        phrases = (Phrase(notes[2].tick, 960, STAR_POWER),)
    got = hashes(song_folder(tmp_path / "changed", guitar=notes, phrases=phrases), scan_env)
    assert got.keys() == base.keys()
    assert [k for k in base if got[k] != base[k]] == [("guitar", "expert")]


def test_a_chord_is_one_onset(tmp_path, scan_env):
    notes = _notes(4) + [FretNote(1920, (2,))]  # a second fret on the first note: a chord
    e = G.parts(G.scan(song_folder(tmp_path / "chord", guitar=notes), scan_env))["guitar"]["expert"]
    assert (e["onsets"], e["notes"]) == (4, 5)


def test_parts_keeps_the_three_parts_with_notes_in_order():
    scanned = {"tracks": [
        {"instrument": "drums", "difficulty": "hard", "hash": "d", "notes": [{"tick": 0}]},
        {"instrument": "keys", "difficulty": "expert", "hash": "k", "notes": [{"tick": 0}]},
        {"instrument": "bass", "difficulty": "expert", "hash": "b", "notes": []},
        {"instrument": "guitar", "difficulty": "easy", "hash": "ge", "notes": [{"tick": 0}, {"tick": 0}, {"tick": 9}]},
        {"instrument": "guitar", "difficulty": "expert", "hash": "gx", "notes": [{"tick": 5}]}]}
    got = G.parts(scanned)
    assert list(got) == ["guitar", "drums"] and list(got["guitar"]) == ["expert", "easy"]
    assert got["guitar"]["easy"] == {"onsets": 2, "notes": 3, "hash": "ge"}


# ------------------------------------------------------------------------------------------------ --expect

def test_expect_parses_parts_and_difficulties():
    assert G.parse_expect("none") == frozenset()
    assert G.parse_expect(" Guitar, bass:Hard ") == {("guitar", None), ("bass", "hard")}
    for bad in ("", "none,guitar", "keys", "bass:expertplus", ","):
        with pytest.raises(G.Refused):
            G.parse_expect(bad)


def test_expected_matches_a_part_on_every_level_and_a_pair_on_its_own():
    e = G.parse_expect("guitar,bass:hard")
    assert all(G.expected(e, "guitar", d) for d in G.LEVELS)
    assert G.expected(e, "bass", "hard")
    assert not any(G.expected(e, "bass", d) for d in ("expert", "medium", "easy"))
    assert not G.expected(e, "drums", "hard")
    assert not G.expected(G.parse_expect("none"), "guitar", "expert")


# ------------------------------------------------------------------------------------------------ diff

def prf(m, r, c):
    return {"f1": round(2 * m / (r + c), 4), "precision": round(m / c, 4), "recall": round(m / r, 4), "matched": m,
            "n_ref": r, "n_cand": c}


def entry(bass_hard=("h", 540), f1=(80, 100, 100), exit=0, delay=0, ref=True):
    """A song's summary entry: guitar Expert, bass Expert and Hard (hash and onsets of bass Hard given)."""
    e = {"has_ref": ref, "exit": exit, "gate_ok": {0: True, 1: False}.get(exit), "folder": "x", "delay": delay,
         "chart_offset": 0, "playable": True, "chart_issues": 0,
         "parts": {"guitar": {"expert": {"onsets": 868, "notes": 900, "hash": "g"}},
                   "bass": {"expert": {"onsets": 645, "notes": 645, "hash": "b"}}}}
    if bass_hard:
        e["parts"]["bass"]["hard"] = {"onsets": bass_hard[1], "notes": bass_hard[1], "hash": bass_hard[0]}
    if exit not in (0, 1):
        e["parts"] = {}
    if ref:
        e["scores"] = {"guitar": {"expert": {"f1_50": prf(*f1), "f1_100": prf(*f1)}}}
        if bass_hard:
            e["scores"]["bass"] = {"hard": {"f1_50": prf(40, 50, 60), "f1_100": prf(40, 50, 60)}}
        e["beat_f1"] = prf(90, 100, 100)
    return e


def summary(songs, commit="a" * 40, rerun=(), ran=None, stale=None, backend=None, kept="k" * 40):
    return {"golden": G.FORMAT, "code": {"commit": commit, "dirty": []}, "options": {"rerun": list(rerun)},
            "tools": {"scan_chart": "8.0.1"}, "songs": songs,
            "run": {"started": "2026-11-03T12:00:00", "seconds": 60.0, "code": {"branch": "main"},
                    "songs": {s: {"ran": list(ran or []), "cold": None, "kept_from": kept,
                                  **({"stale": stale} if stale is not None else {}),
                                  **({"sections_backend": backend} if backend else {})} for s in songs}}}


def diff(tmp_path, old, new, expect, *extra):
    (tmp_path / "old").mkdir(exist_ok=True)
    (tmp_path / "new").mkdir(exist_ok=True)
    (tmp_path / "old" / "summary.json").write_text(json.dumps(old))
    (tmp_path / "new" / "summary.json").write_text(json.dumps(new))
    code = G.main(["diff", str(tmp_path / "old"), str(tmp_path / "new"), "--expect", expect, *extra])
    out = tmp_path / "new"
    md = (out / "report.md").read_text() if (out / "report.md").exists() else None
    js = json.loads((out / "report.json").read_text()) if (out / "report.json").exists() else None
    return code, md, js


def test_identical_summaries_exit_0_with_every_part_unchanged(tmp_path):
    s = summary({"a": entry(), "t": entry(ref=False)})
    code, md, js = diff(tmp_path, s, s, "none")
    assert code == 0 and js["unexpected"] == [] and js["identical"]
    assert {r["status"] for x in js["songs"] for r in x["rows"]} == {"unchanged"}
    assert "**No UNEXPECTED change.**" in md and "identical: yes" in md
    assert "| guitar | expert | unchanged | 868 → 868 | 0.800 → 0.800 |" in md
    assert "| bass | hard | unchanged | 540 → 540 | 0.727 → 0.727 |" in md
    assert "| guitar | expert | unchanged | 868 → 868 | — → — |" in md  # the test song: no scores


def test_an_expected_change_exits_0_and_an_unexpected_one_exits_1(tmp_path):
    old = summary({"a": entry()}, rerun=("bass",), ran=["bass"])
    new = summary({"a": entry(bass_hard=("h2", 530))}, commit="b" * 40, rerun=("bass",), ran=["bass"])
    code, md, js = diff(tmp_path, old, new, "bass:hard")
    assert code == 0 and js["exit"] == 0 and js["unexpected"] == [] and not js["identical"]
    rows = {(r["part"], r["level"]): r for r in js["songs"][0]["rows"]}
    assert rows["bass", "hard"]["status"] == "changed" and rows["bass", "hard"]["onsets"] == [540, 530]
    assert rows["bass", "hard"]["hash"] == ["h", "h2"]
    assert {k: r["status"] for k, r in rows.items() if k != ("bass", "hard")} == {
        ("guitar", "expert"): "unchanged", ("bass", "expert"): "unchanged"}
    assert "| bass | hard | changed | 540 → 530 | 0.727 → 0.727 |" in md
    assert "| engines that ran | bass on 1 song | bass on 1 song |" in md
    assert "| engines asked to rerun | bass | bass |" in md

    code, md, js = diff(tmp_path, old, new, "guitar")
    assert code == 1 and js["unexpected"] == ["a: bass hard"]
    assert "| bass | hard | **UNEXPECTED** | 540 → 530 | 0.727 → 0.727 |" in md
    assert "**UNEXPECTED: 1** (a: bass hard)." in md
    assert js["expected_but_unchanged"] == ["guitar"] and "Expected but unchanged on every song: guitar." in md
    assert diff(tmp_path, old, new, "none")[0] == 1
    assert diff(tmp_path, old, new, "bass")[0] == 0
    assert diff(tmp_path, old, new, "bass:expert")[0] == 1


def test_pooled_f1_is_over_every_songs_onsets(tmp_path):
    old = summary({"a": entry(f1=(80, 100, 100)), "b": entry(f1=(40, 50, 60)), "t": entry(ref=False)})
    new = summary({"a": entry(f1=(90, 100, 100)), "b": entry(f1=(40, 50, 60)), "t": entry(ref=False)})
    code, md, js = diff(tmp_path, old, new, "guitar")
    pooled = {(p["part"], p["level"]): p for p in js["pooled"]}
    g = pooled["guitar", "expert"]
    assert g["songs"] == 2
    assert g["old"] == pytest.approx(2 * 120 / 310) and g["new"] == pytest.approx(2 * 130 / 310)
    assert g["change"] == pytest.approx(20 / 310)
    assert pooled["beat F1", None]["old"] == pytest.approx(0.9)
    assert "| guitar | expert | 2 | 0.7742 | 0.8387 | +0.0645 |" in md
    assert "| beat F1 |  | 2 | 0.9000 | 0.9000 | +0.0000 |" in md
    assert code == 0  # the F1 moved, the hashes did not


def test_a_part_that_got_worse_exits_1_though_it_was_expected_to_change(tmp_path, capsys):
    """Half the guitar's notes gone: every hash that moved was expected, and the F1 went from 0.80 to 0.53."""
    old = summary({"a": entry(), "b": entry()})
    half = summary({k: entry(f1=(40, 100, 50)) for k in "ab"})
    code, md, js = diff(tmp_path, old, half, "guitar")
    assert code == 1 and js["exit"] == 1 and js["unexpected"] == []
    assert js["worse"] == ["guitar expert pooled F1@50 0.8000 -> 0.5333"] and js["accept_drop"] == {}
    assert "**WORSE: guitar expert pooled F1@50 0.8000 -> 0.5333.**" in md and "**No UNEXPECTED change.**" in md
    printed = capsys.readouterr().out
    assert "no UNEXPECTED change; WORSE: guitar expert pooled F1@50 0.8000 -> 0.5333; pooled F1@50: guitar" in printed
    assert diff(tmp_path, old, half, "bass")[0] == 1            # named by --expect or not
    assert diff(tmp_path, half, old, "guitar")[0] == 0          # better is no fault
    assert diff(tmp_path, old, old, "none")[2]["worse"] == []


@pytest.mark.parametrize("matched, code", [(1000, 0), (998, 0), (997, 1)])
def test_worse_begins_past_two_thousandths(tmp_path, matched, code):
    """0.002 is 2 of 1,000 notes on both sides."""
    old, new = (summary({"a": entry(f1=(m, 1000, 1000))}) for m in (1000, matched))
    assert diff(tmp_path, old, new, "guitar")[0] == code


def test_a_part_a_song_lost_counts_as_nothing_matched(tmp_path):
    """The songs that kept the part score as before; the pooled F1 has the lost one's 50 human notes in it."""
    old = summary({"a": entry(), "b": entry()})
    new = summary({"a": entry(), "b": entry(bass_hard=None)})
    code, md, js = diff(tmp_path, old, new, "bass")
    assert code == 1 and js["unexpected"] == [] and js["worse"] == ["bass hard pooled F1@50 0.7273 -> 0.5000"]
    assert "| bass | hard | 2 | 0.7273 | 0.5000 | -0.2273 |" in md         # 2 x 40 / (100 + 60)


def test_a_song_scored_in_one_run_only_is_unexpected(tmp_path, capsys):
    """Its F1s are not compared, so a pass would say nothing of it: a reference folder without ref/ does it silently."""
    old = summary({"a": entry(), "b": entry(), "t": entry(ref=False)})
    new = summary({"a": entry(), "b": entry(ref=False), "t": entry(ref=False)})
    for one, two, side in ((old, new, "old"), (new, old, "new")):
        code, md, js = diff(tmp_path, one, two, "guitar,bass,drums")
        said = f"scored against its human chart in the {side} run only: its F1s were not compared"
        assert code == 1 and js["unexpected"] == [f"b: {said}"] and f"**UNEXPECTED: {said}.**" in md
    assert "No F1 was compared" not in md + capsys.readouterr().out
    none = summary({"a": entry(ref=False)})                     # scored in neither: nothing to flag, and it is said
    code, md, js = diff(tmp_path, none, none, "none")
    assert code == 0 and "**No F1 was compared: no song was scored against a human chart in both runs.**" in md
    assert "; No F1 was compared: no song was scored" in capsys.readouterr().out


def test_a_part_that_is_gone_is_named_though_no_human_charted_it(tmp_path, capsys):
    """bass Expert has no F1 here: nothing is WORSE without it, so the console says that it is gone."""
    old, new = summary({"a": entry(), "b": entry()}), summary({"a": entry(), "b": entry()})
    del new["songs"]["b"]["parts"]["bass"]["expert"]
    code, md, js = diff(tmp_path, old, new, "bass")
    assert code == 0 and js["worse"] == [] and js["gone"] == ["b bass expert"]
    assert "**Gone from the new run: b bass expert.**" in md
    assert "no UNEXPECTED change; gone from the new run: b bass expert; pooled" in capsys.readouterr().out
    assert diff(tmp_path, new, old, "bass")[2]["gone"] == [] and "one from the new run" not in capsys.readouterr().out


def test_worse_holds_on_every_level_and_for_a_part_no_song_has_any_more(tmp_path):
    def at(level, *songs):
        return summary({k: {**entry(bass_hard=None), "scores": {"guitar": {level: {"f1_50": prf(*f1)}} if f1 else {}}}
                        for k, f1 in zip("ab", songs)})
    for level in G.LEVELS:
        old = at(level, (80, 100, 100), (80, 100, 100))
        code, _, js = diff(tmp_path, old, at(level, (40, 100, 50), (40, 100, 50)), "guitar")
        assert code == 1 and js["worse"] == [f"guitar {level} pooled F1@50 0.8000 -> 0.5333"]
        code, _, js = diff(tmp_path, old, at(level, None, None), "guitar")
        assert code == 1 and js["worse"] == [f"guitar {level} pooled F1@50 0.8000 -> 0.0000"]


def test_worse_beat_lines_are_worse(tmp_path):
    old = summary({"a": entry()})
    new = summary({"a": {**entry(), "beat_f1": prf(80, 100, 100)}})
    code, _, js = diff(tmp_path, old, new, "guitar,bass,drums")
    assert code == 1 and js["worse"] == ["beat F1 0.9000 -> 0.8000"]
    code, _, js = diff(tmp_path, old, new, "guitar,bass,drums", "--accept-drop", "beat=0.1")
    assert code == 0 and js["accept_drop"] == {"beat F1": 0.1}


def test_a_meant_fall_is_let_through_up_to_its_size_and_written_down(tmp_path, capsys):
    old, new = summary({"a": entry()}), summary({"a": entry(f1=(79, 100, 100))})
    # a part's level goes before the whole part
    for accept, code in (("guitar:expert=0.01", 0), ("guitar=0.01", 0), ("guitar:expert=0.009", 1),
                         ("guitar:hard=0.5", 1), ("bass=0.5,beat=0.5", 1),
                         ("guitar=0.5,guitar:expert=0.009", 1), ("guitar=0.009,guitar:expert=0.01", 0)):
        got, md, js = diff(tmp_path, old, new, "guitar", "--accept-drop", accept)
        assert got == code, accept
    code, md, js = diff(tmp_path, old, new, "guitar", "--accept-drop", " Guitar:Expert=0.02 ")
    assert js["accept_drop"] == {"guitar:expert": 0.02} and js["worse"] == []
    assert js["accepted"] == ["guitar expert pooled F1@50 0.8000 -> 0.7900, up to 0.02 accepted"]
    assert "let through by --accept-drop: guitar expert pooled F1@50 0.8000 -> 0.7900" in md
    capsys.readouterr()
    for bad in ("guitar", "guitar=", "guitar=0", "guitar=-0.1", "keys=0.1", "none=0.1", "", "guitar=2"):
        assert diff(tmp_path, old, new, "guitar", "--accept-drop", bad)[0] == 2, bad


def test_a_pass_says_what_the_change_did_to_the_pooled_f1(tmp_path, capsys):
    old, new = summary({"a": entry()}), summary({"a": entry(f1=(81, 100, 100))})
    assert diff(tmp_path, old, new, "guitar")[0] == 0
    assert "no UNEXPECTED change; pooled F1@50: guitar expert 0.8000 -> 0.8100; report:" in capsys.readouterr().out


def test_an_f1_that_moves_under_the_same_notes_is_the_scorers_doing(tmp_path, capsys):
    old, new = summary({"a": entry()}), summary({"a": entry(f1=(81, 100, 100))})
    code, md, js = diff(tmp_path, old, new, "none")
    assert code == 0 and "| guitar | expert | unchanged (the same notes, another F1: the scorer or the" in md
    assert [r["note"] for r in js["songs"][0]["rows"]].count(None) == 2 and not js["tools_differ"]
    assert "rescore" not in capsys.readouterr().out
    code, md, js = diff(tmp_path, old, {**new, "tools": {"scan_chart": "8.0.3"}}, "none")
    assert js["tools_differ"] and "python -m eval.golden rescore OLD" in md
    assert "scored by different tools" in capsys.readouterr().out


def test_the_metronome_stands_beside_the_f1s(tmp_path):
    def with_floor(m):
        e = entry(f1=(80, 100, 100))
        e["scores"]["guitar"]["expert"]["metronome_50"] = prf(m, 100, 100)
        return e
    s = summary({"a": with_floor(70), "b": with_floor(60)})
    _, md, _ = diff(tmp_path, s, s, "none")
    assert "| guitar | expert | 2 | 0.8000 | 0.8000 | +0.0000 | 0.6500 |" in md
    assert "| guitar | expert | unchanged | 868 → 868 | 0.800 → 0.800 | 0.700 |" in md
    assert "| bass | hard | 2 | 0.7273 | 0.7273 | +0.0000 | — |" in md     # a summary from before the metronome


def test_song_level_changes_are_unexpected_whatever_is_expected(tmp_path):
    every = "guitar,bass,drums"
    base = summary({"a": entry(), "b": entry()})
    code, md, js = diff(tmp_path, base, summary({"a": entry()}), every)
    assert code == 1 and js["unexpected"] == ["b: only in the old summary"]
    assert "**UNEXPECTED: only in the old summary.**" in md
    code, _, js = diff(tmp_path, base, summary({"a": entry(), "b": entry(exit=1)}), every)
    assert code == 1 and js["unexpected"] == ["b: the build changed: exit 0 -> 1, gate OK -> FAILED"]
    broken = summary({"a": entry(), "b": entry(exit=3)})
    code, _, js = diff(tmp_path, broken, broken, every)
    assert code == 1 and js["unexpected"] == ["b: not compared: the build failed in both runs (exit 3)"]


def test_a_new_kind_of_gate_issue_is_unexpected(tmp_path):
    """A chart that warns passes the gate, so diff is where a new kind shows. More of a kind the old run had, and one
    that went, are not flagged; an old summary that never recorded them is noted."""
    def with_kinds(kinds):
        return summary({"a": {**entry(), **({} if kinds is None else {"gate_kinds": kinds})}})

    old = with_kinds({"warning:share": 1, "warning:ladder": 1})
    code, md, js = diff(tmp_path, old, with_kinds({"warning:isDefaultBPM": 1, "warning:share": 3}), "guitar,bass,drums")
    assert code == 1 and js["unexpected"] == ["a: the gate finds a new kind of issue: warning:isDefaultBPM"]
    assert "**UNEXPECTED: the gate finds a new kind of issue: warning:isDefaultBPM.**" in md
    assert diff(tmp_path, old, with_kinds({"warning:share": 3}), "none")[0] == 0
    code, md, js = diff(tmp_path, with_kinds({}), with_kinds({"warning:share": 1}), "none")   # recorded: it had none
    assert code == 1 and js["unexpected"] == ["a: the gate finds a new kind of issue: warning:share"]
    assert "not compared" not in md
    code, md, js = diff(tmp_path, with_kinds(None), old, "none")
    assert code == 0 and "The old summary does not record the gate's kinds of issue: not compared." in md


def test_a_delay_change_moves_every_part_and_a_new_part_is_a_change(tmp_path):
    old = summary({"a": entry()})
    code, md, js = diff(tmp_path, old, summary({"a": entry(delay=25)}), "bass")
    assert code == 1 and js["unexpected"] == ["a: guitar expert"]
    assert "The chart's delay changed (0 / 0 -> 25 / 0): every part moves." in md
    code, md, js = diff(tmp_path, summary({"a": entry(bass_hard=None)}), old, "guitar")
    assert code == 1 and js["unexpected"] == ["a: bass hard"]
    assert "| bass | hard | **UNEXPECTED** (only in the new build) | — → 540 | — → 0.727 |" in md


def test_diff_refuses_what_it_cannot_compare(tmp_path, capsys):
    s = summary({"a": entry()})
    assert diff(tmp_path, s, s, "keys")[0] == 2
    assert diff(tmp_path, s, {**s, "golden": G.FORMAT + 1}, "none")[0] == 2
    assert G.main(["diff", str(tmp_path / "nowhere"), str(tmp_path / "new"), "--expect", "none"]) == 2
    assert "not a golden summary" in capsys.readouterr().err


def test_report_goes_where_asked(tmp_path):
    s = summary({"a": entry()})
    code, _, _ = diff(tmp_path, s, s, "none", "--out", str(tmp_path / "elsewhere"))
    assert code == 0 and (tmp_path / "elsewhere" / "report.md").is_file()
    assert (tmp_path / "elsewhere" / "report.json").is_file()


# ------------------------------------------------------------------------------------------------ run

class FakeChart:
    """`songcharter chart` standing in: each heavy stage writes its file into --work unless it is there (a cache
    hit), pipeline.json says which ran, and --out gets a notes.chart made of what the stages wrote. `inplace`, a
    relative path, is appended to in the work folder on each build that is not a kept folder's (a stage writing in
    place)."""

    FILES = {"decode": "decode.wav", "separate": "stems/k/guitar.wav", "drums": "drums/notes.chart",
             "bass": "bass/notes.chart", "sections": "sections/segments.json", "guitar": "guitar/seed_1/notes.chart"}

    def __init__(self, inplace=None, delay=0.0):
        self.calls, self.inplace, self.delay, self.lock = [], inplace, delay, threading.Lock()

    def __call__(self, args, env, log):
        work, out = Path(args[args.index("--work") + 1]), Path(args[args.index("--out") + 1])
        kept = G.RUNS not in work.parts
        with self.lock:  # what it was, where its per-user cache was, its levels, and the run folder's other folders
            self.calls.append(("kept" if kept else "private", work.name, env.get("SONGCHARTER_CACHE"),
                               args[args.index("--levels") + 1] if "--levels" in args else "expert",
                               sorted(p.name for p in work.parent.iterdir() if p != work and p.name != "cache")))
        time.sleep(self.delay)
        stages = []
        for stage, rel in self.FILES.items():
            f = work / rel
            cached = f.is_file()
            if not cached:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(f"{stage} of {args[3]}\n")
            stages.append({"stage": stage, "seconds": 0.0, "cached": cached})
        (work / "guitar" / "work").mkdir(exist_ok=True)
        (work / "guitar" / "work" / "scratch.bin").write_bytes(b"autochart")
        if self.inplace and not kept:
            with open(work / self.inplace, "a") as f:
                f.write("written in place\n")
        (work / "pipeline.json").write_text(json.dumps({"stages": stages}))
        out.mkdir(parents=True)
        text = "".join((work / rel).read_text() for rel in self.FILES.values())
        (out / "notes.chart").write_text(text + ("all levels\n" if "--levels" in args else ""))
        (out / "report.json").write_text(json.dumps({"gate": {"ok": True, "by_kind": {"warning:share": 2}}}))
        return 0


def fake_scan(folder, env):
    text = (Path(folder) / "notes.chart").read_text()
    return {"delay": 0, "chart_offset": 0, "playable": True, "chartIssues": [], "tracks": [
        {"instrument": "guitar", "difficulty": "expert", "hash": G.hashlib.sha256(text.encode()).hexdigest(),
         "notes": [{"tick": 0}, {"tick": 0}, {"tick": 480}]}]}


def fake_score(song, folder, out_json, env):
    return {"tracks": {"guitar": {"expert": {"f1_50": prf(8, 10, 10), "f1_100": prf(9, 10, 10)}}},
            "beat_f1": prf(9, 10, 10), "lag_ms": 0.0}


def test_score_takes_each_number_from_its_place_in_score_pys_result(tmp_path, monkeypatch):
    """The real score(), with a score.py in whose result no two numbers are alike."""
    def at(m):
        return prf(m, 100, 100)
    result = {"tracks": {f"guitar/{level}": {"onset_50ms": at(k + 1), "onset_100ms": at(k + 2), "metronome": {
        "onset_50ms": {**at(k + 3), "grid": "8ths"}, "onset_100ms": {**at(k + 4), "grid": "16ths"}}}
        for level, k in (("expert", 10), ("easy", 20))},
        "tempo_map": {"beat_f1_70ms": at(31), "downbeat_f1_70ms": at(32)}, "alignment": {"lag_ms": 1.5}}
    script = tmp_path / "score.py"
    script.write_text("import json, sys\nargs = dict(zip(sys.argv[1::2], sys.argv[2::2]))\n"
                      f"json.dump({{**{result!r}, 'warnings': [args]}}, open(args['--out'], 'w'))\n")
    monkeypatch.setattr(G, "SCORE", script)
    song = G.Song("song_a", tmp_path / "refs" / "song_a", "Song A", "Band", True)
    got = G.score(song, tmp_path / "cand", tmp_path / "out.json")
    assert got["tracks"] == {"guitar": {level: {
        "f1_50": at(k + 1), "f1_100": at(k + 2), "metronome_50": at(k + 3), "metronome_100": at(k + 4)}
        for level, k in (("expert", 10), ("easy", 20))}}
    assert (got["beat_f1"], got["lag_ms"]) == (at(31), 1.5)
    assert got["warnings"] == [{"--ref": str(song.folder), "--cand": str(tmp_path / "cand"),
                                "--input": str(song.input), "--out": str(tmp_path / "out.json")}]


@pytest.fixture
def refs(tmp_path):
    root = tmp_path / "refs"
    for sid in ("song_a", G.TEST_SONG):
        (root / sid).mkdir(parents=True)
        (root / sid / "input.wav").write_bytes(b"not audio: the build is a stand-in")
    (root / "song_a" / "ref").mkdir()
    (root / "songs.json").write_text(json.dumps([{"id": "song_a", "title": "Song A", "artist": "Band"}]))
    return root


def context(tmp_path, refs, out="out", chart=None, **kw):
    return G.Context(out=tmp_path / out, work=tmp_path / "work", code=tmp_path / "code", refs=refs,
                     chart=chart or FakeChart(), scan=fake_scan, score=fake_score, say=lambda line: None, **kw)


def kept_state(work):
    return {sid: G.manifest(work / sid) for sid in ("song_a", G.TEST_SONG)}


def test_run_makes_each_kept_folder_once_and_never_writes_into_it(tmp_path, refs):
    songs = G.reference_set(refs)
    assert [(s.id, s.has_ref, s.title) for s in songs] == [("song_a", True, "Song A"),
                                                           (G.TEST_SONG, False, "test_song")]
    chart = FakeChart()
    first, code = G.run(songs, context(tmp_path, refs, chart=chart, env={"SONGCHARTER_CACHE": str(tmp_path / "mine")}))
    assert code == 0
    work = tmp_path / "work"
    for sid in ("song_a", G.TEST_SONG):
        t = first["run"]["songs"][sid]
        assert t["cold"] is not None and t["ran"] == [] and t["unasked"] == []
        assert (work / sid / G.KEPT).is_file() and not (work / sid / "guitar" / "work").exists()  # scratch gone
    kept = kept_state(work)
    second, code = G.run(songs, context(tmp_path, refs, out="out2", chart=chart))
    third, _ = G.run(songs, context(tmp_path, refs, out="out3", chart=chart, rerun=("bass",)))
    assert code == 0 and kept_state(work) == kept
    assert [c[0] for c in chart.calls] == ["kept", "private", "kept", "private"] + ["private"] * 4
    assert all(c[2] and G.RUNS in c[2] for c in chart.calls)  # the build's own empty per-user cache, never mine
    assert [c[3] for c in chart.calls[:4]] == ["expert", "all", "expert", "all"]  # a kept folder's build: Expert
    assert [c[4] for c in chart.calls if c[0] == "private"] == [[]] * 6  # one song's build folder at a time
    assert all(second["run"]["songs"][s]["cold"] is None and second["run"]["songs"][s]["ran"] == [] for s in kept)
    assert all(third["run"]["songs"][s]["ran"] == ["bass"] and third["run"]["songs"][s]["unasked"] == [] for s in kept)
    assert G.results(first) == G.results(second)
    assert first["songs"] == third["songs"] and third["options"]["rerun"] == ["bass"]
    assert list((work / G.RUNS).iterdir()) == []
    a = first["songs"]["song_a"]
    assert a["gate_kinds"] == {"warning:share": 2}   # report.json's gate.by_kind
    assert a["exit"] == 0 and a["gate_ok"] and a["folder"] == "song_a" and a["scores"]["guitar"]["expert"]["f1_50"]
    assert a["parts"]["guitar"]["expert"]["onsets"] == 2 and "scores" not in first["songs"][G.TEST_SONG]
    on_disk = json.loads((tmp_path / "out" / "summary.json").read_text())
    assert G.results(on_disk) == G.results(first)
    assert (tmp_path / "out" / "logs" / "song_a.pipeline.json").is_file()


def test_the_build_folder_links_the_stems_and_copies_the_engines(tmp_path, refs):
    G.run(G.reference_set(refs, ("song_a",)), context(tmp_path, refs))
    kept, private = tmp_path / "work" / "song_a", tmp_path / "private"
    G.private_folder(kept, private, ("guitar",))
    assert os.path.samefile(private / "decode.wav", kept / "decode.wav")
    assert os.path.samefile(private / "stems" / "k" / "guitar.wav", kept / "stems" / "k" / "guitar.wav")
    assert (private / "bass" / "notes.chart").read_text() == (kept / "bass" / "notes.chart").read_text()
    assert not os.path.samefile(private / "bass" / "notes.chart", kept / "bass" / "notes.chart")
    assert not (private / "guitar").exists() and not (private / G.KEPT).exists()


def test_a_build_that_writes_into_a_copied_engine_folder_leaves_the_kept_one(tmp_path, refs):
    songs = G.reference_set(refs, ("song_a",))
    G.run(songs, context(tmp_path, refs))
    kept = kept_state(tmp_path / "work")
    summary, code = G.run(songs, context(tmp_path, refs, out="out2", chart=FakeChart(inplace="drums/notes.chart")))
    assert code == 0 and kept_state(tmp_path / "work") == kept


def test_a_build_that_writes_into_a_linked_stem_is_caught(tmp_path, refs):
    songs = G.reference_set(refs, ("song_a",))
    G.run(songs, context(tmp_path, refs))
    summary, code = G.run(songs, context(tmp_path, refs, out="out2", chart=FakeChart(inplace="stems/k/guitar.wav")))
    assert code == 1 and "the kept folder" in summary["songs"]["song_a"]["error"]
    assert "stems/k/guitar.wav" in summary["songs"]["song_a"]["error"]
    assert list((tmp_path / "work" / G.RUNS).iterdir()) == []


def test_two_runs_at_once_make_a_kept_folder_once(tmp_path, refs):
    songs = G.reference_set(refs)
    chart, got = FakeChart(delay=0.3), {}

    def go(name):
        got[name] = G.run(songs, context(tmp_path, refs, out=name, chart=chart))

    threads = [threading.Thread(target=go, args=(n,)) for n in ("x", "y")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got["x"][1] == got["y"][1] == 0
    assert sorted(c[0] for c in chart.calls) == ["kept", "kept", "private", "private", "private", "private"]
    assert G.results(got["x"][0]) == G.results(got["y"][0])
    colds = [s for name in "xy" for s, t in got[name][0]["run"]["songs"].items() if t["cold"]]
    assert sorted(colds) == ["song_a", G.TEST_SONG]


def test_run_refuses_an_output_in_use_or_inside_the_work_folder(tmp_path, refs):
    songs = G.reference_set(refs)
    with G.locked(tmp_path / "out" / ".golden.lock"):
        with pytest.raises(G.Refused, match="another run"):
            G.run(songs, context(tmp_path, refs))
    with pytest.raises(G.Refused, match="apart"):
        G.run(songs, context(tmp_path, refs, out="work/out"))
    with pytest.raises(G.Refused, match="not in the reference set"):
        G.reference_set(refs, ("nope",))


def test_rescore_reads_the_charts_again_and_leaves_the_rest_of_the_run(tmp_path, refs):
    summary, _ = G.run(G.reference_set(refs), context(tmp_path, refs))
    out = tmp_path / "out"
    file = out / "summary.json"
    old = json.loads(file.read_text())
    old["songs"]["song_a"].update(scores={}, beat_f1=None, parts={})
    file.write_text(json.dumps({**old, "tools": {"score_sha256": "an older one"}}))
    charts = {p: p.read_bytes() for p in out.glob("*/notes.chart")}
    asked = []

    def scorer(song, folder, out_json, env):
        asked.append((song.id, song.folder, folder, out_json))
        return fake_score(song, folder, out_json, env)
    G.rescore(out, scanner=fake_scan, scorer=scorer, say=lambda line: None)
    new = json.loads(file.read_text())
    assert asked == [("song_a", refs / "song_a", out / "song_a", out / "scores" / "song_a.score.json")]
    assert new["songs"] == summary["songs"] and new["tools"] == summary["tools"] and new["code"] == summary["code"]
    assert new["run"].pop("rescored")["commit"] == G.checkout(G.ROOT)["commit"] and new["run"] == summary["run"]
    assert len(charts) == 2 and all(p.read_bytes() == was for p, was in charts.items())
    before = file.read_text()
    shutil.rmtree(out / "song_a")
    with pytest.raises(G.Refused, match="nothing was scored again: no .*song_a"):
        G.rescore(out, scanner=fake_scan, scorer=scorer, say=lambda line: None)
    assert file.read_text() == before


def test_checkout_names_the_commit_and_the_changed_files(tmp_path):
    import subprocess
    repo = tmp_path / "repo"
    (repo / ".claude").mkdir(parents=True)
    for f in (".claude/a.md", "b.py"):
        (repo / f).write_text("x\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-qm", "c"], check=True)
    head = subprocess.run(git[:3] + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert G.checkout(repo)["commit"] == head and G.checkout(repo)["branch"] not in (None, "HEAD")
    subprocess.run(git[:3] + ["checkout", "-q", "--detach"], check=True)
    assert G.checkout(repo) == {"commit": head, "branch": None, "dirty": []}
    (repo / ".claude" / "a.md").write_text("y\n")
    (repo / "new.txt").write_text("untracked\n")
    assert G.checkout(repo)["dirty"] == [".claude/a.md"]
    assert G.checkout(tmp_path / "not-git") == {"commit": None, "branch": None, "dirty": []}


def test_stems_are_hard_linked_from_a_separation_cache_when_the_key_fits(tmp_path):
    from songcharter import separate as SEP
    folder = tmp_path / "refs" / "s"
    folder.mkdir(parents=True)
    t = np.arange(A.SAMPLE_RATE) / A.SAMPLE_RATE
    A.write_wav(np.stack([np.sin(2 * np.pi * 220 * t)] * 2).astype(np.float32) * 0.3, folder / "input.wav")
    mix = A.decode(folder / "input.wav")
    key = SEP.cache_key(mix, "htdemucs_6s", SEP.MODELS["htdemucs_6s"].revision, 0, 1, 0.25)
    cache = tmp_path / "sepcache"
    (cache / key).mkdir(parents=True)
    for s in ("drums", "bass"):
        A.write_wav(np.zeros_like(mix), cache / key / f"{s}.wav")
    (cache / key / "info.json").write_text(json.dumps({"stems": ["drums", "bass"], "info": {"device": "cuda"}}))
    song = G.Song("s", folder, "s", "x", False)
    # stems made on CUDA: the CPU build would separate again, writing over the links (the v0.5.0 re-review's R2;
    # break: the device not read, so they are linked)
    cuda = G.seed_stems(song, tmp_path / "kept0", cache)
    assert cuda["linked"] == [] and "made on cuda, not the CPU" in cuda["why"]
    assert not (tmp_path / "kept0" / "stems" / key).exists()
    (cache / key / "info.json").write_text(json.dumps({"stems": ["drums", "bass"], "info": {"device": "cpu"}}))
    got = G.seed_stems(song, tmp_path / "kept", cache)
    assert got["key"] == key and got["linked"] == ["drums", "bass"]
    for s in ("drums", "bass"):
        assert os.path.samefile(tmp_path / "kept" / "stems" / key / f"{s}.wav", cache / key / f"{s}.wav")
    assert (tmp_path / "kept" / "stems" / key / "info.json").read_text() == (cache / key / "info.json").read_text()
    assert G.seed_stems(song, tmp_path / "kept", cache)["linked"] == ["drums", "bass"]  # again: nothing to do
    A.write_wav(np.zeros((2, 100), dtype=np.float32), cache / key / "bass.wav")  # not as long as the decode
    short = G.seed_stems(song, tmp_path / "kept2", cache)
    assert short["linked"] == [] and "not as long" in short["why"]
    assert G.seed_stems(song, tmp_path / "kept3", tmp_path / "empty")["linked"] == []


# ------------------------------------------------------------------------------------------------ the review's fixes

def test_a_rerun_in_one_run_only_is_unexpected_and_named_above_the_verdict(tmp_path):
    """G1: the old run's bass answered from the kept folders, the new one's from its own code: not comparable."""
    same = summary({"a": entry()})
    code, md, js = diff(tmp_path, same, summary({"a": entry()}, commit="b" * 40, rerun=("bass",), ran=["bass"]),
                        "none")
    text = ("bass was rerun in the new run only: the old run's bass came from the kept folders (made by kkkkkkkkkkkk), "
            "not from its own code (aaaaaaaaaaaa); pass the same --rerun to both runs")
    assert code == 1 and js["unexpected"] == [f"runs: {text}"] and js["identical"]
    assert md.index(f"**UNEXPECTED: {text}.**") < md.index("**UNEXPECTED: 1**")
    assert diff(tmp_path, summary({"a": entry()}, rerun=("bass",)), same, "bass")[0] == 1  # either way round


def test_an_engine_whose_kept_output_is_another_codes_is_unexpected(tmp_path):
    """G1 (3): the run found bass's files changed since the kept folders were made and bass was not rerun."""
    ok = {"drums": "unchanged", "bass": "unchanged", "sections": "unchanged", "guitar": "unchanged"}
    old = summary({"a": entry()}, stale=ok)
    code, md, js = diff(tmp_path, old, summary({"a": entry()}, stale={**ok, "bass": "changed"}), "bass")
    assert code == 1 and len(js["unexpected"]) == 1
    assert ("the new run's bass answered from the kept folders (made by kkkkkkkkkkkk), but bass's files differ in its "
            "code (aaaaaaaaaaaa)") in js["unexpected"][0] and "pass --rerun bass to both runs" in md
    code, md, js = diff(tmp_path, old, summary({"a": entry()}, stale={**ok, "guitar": "unknown"}), "none")
    assert code == 0 and "Warning: could not tell with git whether the new run's guitar still match" in md


def test_sections_from_another_backend_between_the_runs_are_unexpected(tmp_path):
    """G3: allin1 in one run, the librosa fallback in the other."""
    code, md, js = diff(tmp_path, summary({"a": entry()}, backend="allin1"),
                        summary({"a": entry()}, backend="librosa"), "guitar,bass,drums")
    assert code == 1 and "the sections came from allin1 in the old run and from librosa in the new one" in md
    assert diff(tmp_path, summary({"a": entry()}, backend="allin1"), summary({"a": entry()}), "none")[0] == 0


def test_stale_engines_compares_each_engines_files_with_the_kept_commit(tmp_path):
    import subprocess
    repo = tmp_path / "code"
    for f in ("songcharter/engines/bass.py", "songcharter/engines/adtof.py", "songcharter/reduce.py"):
        (repo / f).parent.mkdir(parents=True, exist_ok=True)
        (repo / f).write_text("x = 1\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "-qm", "kept"], check=True)
    kept = G.checkout(repo)["commit"]
    assert set(G.stale_engines(repo, kept, ()).values()) == {"unchanged"}
    (repo / "songcharter" / "reduce.py").write_text("x = 2\n")  # no engine's file: nothing is stale
    assert set(G.stale_engines(repo, kept, ()).values()) == {"unchanged"}
    (repo / "songcharter" / "engines" / "bass.py").write_text("x = 2\n")  # uncommitted counts too
    assert G.stale_engines(repo, kept, ()) == {"drums": "unchanged", "bass": "changed", "sections": "unchanged",
                                               "guitar": "unchanged"}
    assert "bass" not in G.stale_engines(repo, kept, ("bass",))
    assert set(G.stale_engines(repo, "f" * 40, ()).values()) == {"unknown"}
    assert set(G.stale_engines(repo, None, ("drums",)).values()) == {"unknown"}


class BackendChart(FakeChart):
    """FakeChart whose sections stage reports its backend: allin1 when SONGCHARTER_ALLIN1_PYTHON is set, else
    librosa; a kept sections file of the other backend is a miss (as the real engine's key holds the backend)."""

    def __call__(self, args, env, log):
        work = Path(args[args.index("--work") + 1])
        backend = "allin1" if env.get("SONGCHARTER_ALLIN1_PYTHON") else "librosa"
        f = work / "sections" / "segments.json"
        if f.is_file() and not f.read_text().endswith(f" via {backend}\n"):
            f.unlink()
        hit = f.is_file()
        if not hit:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"sections of {args[3]} via {backend}\n")
        code = super().__call__(args, env, log)
        p = json.loads((work / "pipeline.json").read_text())
        for st in p["stages"]:
            if st["stage"] == "sections":
                st.update(backend=backend, cached=hit)
        (work / "pipeline.json").write_text(json.dumps(p))
        return code


def test_a_librosa_fallback_stops_the_run_with_exit_2_and_names_the_variable(tmp_path, refs):
    """G3: the kept folders' sections came from allin1; a run without SONGCHARTER_ALLIN1_PYTHON falls back to librosa,
    which must not pass as a warm build."""
    songs = G.reference_set(refs)
    first, code = G.run(songs, context(tmp_path, refs, chart=BackendChart(),
                                       env={"SONGCHARTER_ALLIN1_PYTHON": "/allin1/python"}))
    assert code == 0 and {t["sections_backend"] for t in first["run"]["songs"].values()} == {"allin1"}
    kept = kept_state(tmp_path / "work")
    with pytest.raises(G.Refused) as e:
        G.run(songs, context(tmp_path, refs, out="out2", chart=BackendChart()))
    assert "sections ran without being asked" in str(e.value)
    assert "the sections fell back to librosa (the kept folder's came from allin1)" in str(e.value)
    assert "SONGCHARTER_ALLIN1_PYTHON is not set" in str(e.value)
    assert not (tmp_path / "out2" / "summary.json").exists() and kept_state(tmp_path / "work") == kept
    rerun, code = G.run(songs, context(tmp_path, refs, out="out3", chart=BackendChart(), rerun=("sections",)))
    assert code == 0 and {t["sections_backend"] for t in rerun["run"]["songs"].values()} == {"librosa"}
    assert kept_state(tmp_path / "work") == kept


class MissChart(FakeChart):
    """FakeChart whose bass misses its cache in every build of a run folder (a bass VERSION bump, say)."""

    def __call__(self, args, env, log):
        work = Path(args[args.index("--work") + 1])
        if G.RUNS in work.parts:
            (work / "bass" / "notes.chart").unlink(missing_ok=True)
        return super().__call__(args, env, log)


def test_an_engine_that_runs_unasked_stops_the_run(tmp_path, refs):
    songs = G.reference_set(refs, ("song_a",))
    G.run(songs, context(tmp_path, refs))
    with pytest.raises(G.Refused, match="bass ran without being asked: the bass engine's kept output did not answer"):
        G.run(songs, context(tmp_path, refs, out="out2", chart=MissChart()))
    assert not (tmp_path / "out2" / "summary.json").exists()
    summary, code = G.run(songs, context(tmp_path, refs, out="out3", chart=MissChart(), rerun=("bass",)))
    assert code == 0 and summary["run"]["songs"]["song_a"]["ran"] == ["bass"]


class NewEngineChart(FakeChart):
    """FakeChart that also knows `--engine fretformer3`: one stage named guitar, whose files are in f3/ (a hit when they
    are there and `program` made them), its scratch beside them, and no bass."""

    def __init__(self, program="p1", **kw):
        super().__init__(**kw)
        self.program = program

    def __call__(self, args, env, log):
        if args[args.index("--engine") + 1] == "fretformer2":
            return super().__call__(args, env, log)
        assert args[args.index("--engine") + 1] == "fretformer3"
        work, out = Path(args[args.index("--work") + 1]), Path(args[args.index("--out") + 1])
        self.calls.append(("new", work.name, None, None, sorted(p.name for p in work.iterdir())))
        stages = [{"stage": s, "seconds": 0.0, "cached": (work / self.FILES[s]).is_file()}
                  for s in ("decode", "separate", "drums", "sections")]
        for s in ("drums", "sections"):
            (work / self.FILES[s]).parent.mkdir(exist_ok=True)
            (work / self.FILES[s]).write_text(f"{s} of {args[3]}\n")
        take = work / "f3" / "guitar_seed1" / "take.json"
        hit = take.is_file() and json.loads(take.read_text())["key"] == self.program
        if not hit:
            take.parent.mkdir(parents=True, exist_ok=True)
            (take.parent / "notes.chart").write_text(f"{self.program} plays {work.name}\n")
            take.write_text(json.dumps({"key": self.program, "seconds": time.time()}))
            (work / "f3" / "work").mkdir(exist_ok=True)
            (work / "f3" / "work" / "stems.bin").write_bytes(b"big")
        (work / "f3" / "beats.json").write_text("[0, 1]")
        stages.append({"stage": "guitar", "seconds": 7.0, "cached": hit})
        (work / "pipeline.json").write_text(json.dumps({"stages": stages}))
        out.mkdir(parents=True)
        (out / "notes.chart").write_text((take.parent / "notes.chart").read_text() + (work / "drums" / "notes.chart").read_text())
        (out / "report.json").write_text(json.dumps({"gate": {"ok": True, "by_kind": {}}}))
        return 0


def test_the_new_engines_output_is_kept_once_and_fed_to_every_later_run(tmp_path, refs):
    songs, chart = G.reference_set(refs), NewEngineChart()
    today, _ = G.run(songs, context(tmp_path, refs, chart=chart))
    base = kept_state(tmp_path / "work")
    first, code = G.run(songs, context(tmp_path, refs, out="f1", chart=chart, engine="fretformer3", make_engine_files=True))
    kept = tmp_path / "work-fretformer3"                                              # beside --work, as documented
    was = {s: G.manifest(kept / s) for s in base}
    assert code == 0 and all(t["engine_cold"] and t["ran"] == ["guitar"] and t["unasked"] == []
                             for t in first["run"]["songs"].values())
    assert set(was["song_a"]) == {"golden.json", "f3/beats.json", "f3/guitar_seed1/notes.chart", "f3/guitar_seed1/take.json"}
    second, code = G.run(songs, context(tmp_path, refs, out="f2", chart=chart, engine="fretformer3"))
    assert code == 0 and all(t["ran"] == [] and not t["engine_cold"] for t in second["run"]["songs"].values())
    assert {s: G.manifest(kept / s) for s in base} == was and kept_state(tmp_path / "work") == base
    assert G.results(first) == G.results(second) and first["options"]["engine"] == "fretformer3"
    assert "engine" not in today["options"] and "engine_files" not in today["run"]["songs"]["song_a"]
    # today's guitar and bass are not in its work folder; the drums and the sections are the kept ones
    assert all("guitar" not in c[4] and "bass" not in c[4] and {"drums", "sections"} <= set(c[4])
               for c in chart.calls if c[0] == "new")
    third, code = G.run(songs, context(tmp_path, refs, out="f3", chart=chart, engine="fretformer3", rerun=("guitar",)))
    assert code == 0 and all(t["ran"] == ["guitar"] for t in third["run"]["songs"].values())
    assert {s: G.manifest(kept / s) for s in base} == was
    assert G.main(["diff", str(tmp_path / "f1"), str(tmp_path / "f2"), "--expect", "none"]) == 0


def test_kept_files_of_another_program_stop_the_run(tmp_path, refs):
    songs = G.reference_set(refs, ("song_a",))
    G.run(songs, context(tmp_path, refs, chart=NewEngineChart(), engine="fretformer3", make_engine_files=True))
    with pytest.raises(G.Refused, match="the new engine's kept files did not answer"):
        G.run(songs, context(tmp_path, refs, out="out2", chart=NewEngineChart("p2"), engine="fretformer3"))
    assert not (tmp_path / "out2" / "summary.json").exists()
    # kept apart, they are kept too; the diff of the two says that the engine's files are not the same
    other = context(tmp_path, refs, out="out3", chart=NewEngineChart("p2"), engine="fretformer3",
                    engine_files=tmp_path / "other", make_engine_files=True)
    assert G.run(songs, other)[1] == 0 and (tmp_path / "other" / "song_a" / "f3" / "beats.json").is_file()
    code, md, js = diff(tmp_path, *(json.loads((tmp_path / o / "summary.json").read_text()) for o in ("out", "out3")),
                        "guitar,bass,drums")
    assert code == 1 and "the new engine's kept files are not the same in the two runs for song_a" in md


def test_a_diff_of_two_engines_is_flagged(tmp_path):
    new = summary({"a": entry()})
    new["options"]["engine"] = "fretformer3"
    code, md, js = diff(tmp_path, summary({"a": entry()}), new, "guitar")
    assert code == 1 and "the old run's guitar and bass are fretformer2's and the new run's are fretformer3's" in md


def test_the_new_engines_module_is_what_its_kept_files_can_be_stale_for(tmp_path, refs, monkeypatch):
    """Not today's guitar and bass, which such a run does not read."""
    asked = []
    monkeypatch.setattr(G, "_files_since", lambda code, kept, files: asked.append((kept, files)) or (
        "changed" if files == G.NEW_ENGINE_FILES else "unchanged"))
    ctx = context(tmp_path, refs, engine="fretformer3")
    assert G.stale(ctx, "a" * 40, "b" * 40) == {"drums": "unchanged", "sections": "unchanged", "guitar": "changed"}
    assert ("b" * 40, G.NEW_ENGINE_FILES) in asked
    assert "guitar" not in G.stale(context(tmp_path, refs, engine="fretformer3", rerun=("guitar",)), "a" * 40, "b" * 40)
    assert G.stale(context(tmp_path, refs), "a" * 40, None).keys() == G.ENGINE_FILES.keys()
    assert all((G.ROOT / f).is_file() for f in G.NEW_ENGINE_FILES)


def test_what_cannot_go_with_the_new_engine_is_refused(tmp_path, refs, capsys):
    base = ["run", "--out", str(tmp_path / "out"), "--refs", str(refs), "--work", str(tmp_path / "work")]
    assert G.main([*base, "--engine", "fretformer3", "--rerun", "bass"]) == 2
    assert "--rerun guitar runs it again" in capsys.readouterr().err
    assert G.main([*base, "--engine", "fretformer2", "--engine-files", str(tmp_path / "x")]) == 2
    assert "leave --engine fretformer2 out" in capsys.readouterr().err
    assert G.main([*base, "--engine", "fretformer2", "--make-engine-files"]) == 2


def test_a_golden_run_never_starts_the_new_engine_by_itself(tmp_path, refs, capsys):
    """0.6.0's default engine is golden's too, and a run of it is made from the kept output: a song without it stops
    the run before anything is built, and says both ways on; the old engine's golden charts are a run of their own."""
    songs, chart = G.reference_set(refs), NewEngineChart()
    with pytest.raises(G.Refused, match="no kept files of the new engine for song_a, test_song in .*--engine-files.*"
                                        "--make-engine-files.*--engine fretformer2"):
        G.run(songs, context(tmp_path, refs, chart=chart, engine="fretformer3"))
    assert chart.calls == [] and not (tmp_path / "work-fretformer3").exists()
    G.run(songs[:1], context(tmp_path, refs, chart=chart, engine="fretformer3", make_engine_files=True))
    with pytest.raises(G.Refused, match="for test_song in"):   # one song's files are not another's
        G.run(songs, context(tmp_path, refs, chart=chart, engine="fretformer3"))
    # the command's own default, with nothing said: refused for the same reason, not another engine
    assert G.main(["run", "--out", str(tmp_path / "o"), "--refs", str(refs), "--work", str(tmp_path / "w")]) == 2
    err = capsys.readouterr().err
    assert "no kept files of the new engine" in err or "scan-chart" in err or "node" in err, err


def test_a_build_is_always_told_its_engine(tmp_path, refs):
    """Whatever a checkout's own default is, so one that has two is told which; one from before there were two has no
    such option, and is the old engine's."""
    def code(name, text):
        (tmp_path / name / "songcharter").mkdir(parents=True)
        (tmp_path / name / "songcharter" / "cli.py").write_text(text)
        return tmp_path / name
    two, one = code("two", 'c.add_argument("--engine")'), code("one", 'c.add_argument("--takes")')
    assert [G.engine_args(two, e) for e in G.RUN_ENGINES] == [["--engine", "fretformer2"], ["--engine", "fretformer3"]]
    assert G.engine_args(one, "fretformer2") == []
    with pytest.raises(G.Refused, match="has no --engine.*give --engine fretformer2"):
        G.engine_args(one, "fretformer3")
    assert '"--engine"' in (G.ROOT / "songcharter" / "cli.py").read_text()   # what it looks for is what is there
    seen = []

    class Told(FakeChart):
        def __call__(self, args, env, log):
            seen.append(args[args.index("--engine") + 1])
            return super().__call__(args, env, log)
    G.run(G.reference_set(refs)[:1], context(tmp_path, refs, chart=Told()))
    assert seen == ["fretformer2"] * 2   # the kept folder's build, and the golden chart's


def test_a_refused_or_killed_run_leaves_no_summary_for_a_diff(tmp_path, refs, monkeypatch):
    """G2: an earlier summary (and the diff's report beside it) must not survive a run that does not finish."""
    songs = G.reference_set(refs)
    out = tmp_path / "out"
    G.run(songs, context(tmp_path, refs))
    (out / "report.md").write_text("an earlier diff's report\n")
    (out / "report.json").write_text(json.dumps({"golden": 1, "unexpected": []}))
    assert (out / "summary.json").is_file() and (out / "song_a").is_dir() and (out / "scores").is_dir()
    code = G.main(["run", "--out", str(out), "--refs", str(tmp_path / "no-refs")])  # refused: no reference set
    assert code == 2
    assert not any((out / f).exists() for f in ("summary.json", "report.md", "report.json", "song_a", "scores", "logs"))
    assert G.main(["diff", str(out), str(out), "--expect", "none"]) == 2

    class Killed(FakeChart):
        def __call__(self, args, env, log):
            if G.TEST_SONG in args[3]:
                raise KeyboardInterrupt  # killed while building the second song
            return super().__call__(args, env, log)

    G.run(songs, context(tmp_path, refs))
    with pytest.raises(KeyboardInterrupt):
        G.run(songs, context(tmp_path, refs, chart=Killed()))
    assert not (out / "summary.json").exists() and list((tmp_path / "work" / G.RUNS).iterdir()) == []


def test_a_folder_of_the_persons_loses_nothing(tmp_path):
    mine = tmp_path / "mine"
    mine.mkdir()
    for f in ("summary.json", "report.md"):
        (mine / f).write_text("{}" if f.endswith("json") else "notes\n")
    assert G.clear_out(mine) == [] and (mine / "summary.json").is_file() and (mine / "report.md").is_file()


def test_bad_input_exits_2_and_a_bug_exits_3(tmp_path, monkeypatch, capsys):
    """G4: neither may pass for a failed build (1) or an UNEXPECTED diff (1)."""
    (tmp_path / "a-file").write_text("not a folder\n")
    assert G.main(["run", "--out", str(tmp_path / "a-file")]) == 2
    assert "golden: error:" in capsys.readouterr().err
    assert G.main(["run", "--out", str(tmp_path / "o"), "--threads", "0"]) == 2
    assert "--threads is 1 or more" in capsys.readouterr().err

    def boom(a, out):
        raise KeyError("a bug")

    monkeypatch.setattr(G, "_cmd_run", boom)
    assert G.main(["run", "--out", str(tmp_path / "o2")]) == 3
    assert "internal error" in capsys.readouterr().err


def test_the_stress_sets_kept_folders_default_apart_from_the_golden_sets(tmp_path):
    assert G.default_work(tmp_path / "data" / "stress") == "stress-work"
    assert G.default_work(tmp_path / "data" / "refs") == "work"
