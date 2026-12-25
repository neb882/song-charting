"""eval/app_engine_check.py: that a chart which is not the engine's fails it, that a run in which the engine ran is
refused, and that no song can go missing unseen. Every chart is made up here; the engine's files are a stand-in's."""
import copy
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from test_fretformer3 import NODE, Stand
from test_pipeline import DURATION, SR, codec, own_cache, standins, stems  # noqa: F401

from eval import app_engine_check as C
from eval import golden as G
from songcharter import audio as A
from songcharter import pipeline as P
from songcharter import cli
from songcharter.chart import OPEN, Chart, DrumHit, FretNote, Phrase, SongInfo, Track, write_chart
from songcharter.errors import InputError, ToolError
from songcharter.reduce import reduce_chart
from songcharter.tempo import Tempo, TempoMap

MADE_BY = {"seed1", "seed2", "engine-seed1", "engine-seed2", "levels.npz", "adtof", "log.txt", "made.json", "NOT-A-REAL-CHART.txt"}
RES, PAD, END = 192, 2.5, 60.0       # 120 bpm: a beat is half a second
O = C.Onset


@pytest.fixture
def scan_chart(monkeypatch):
    try:
        monkeypatch.setenv("SONGCHARTER_SCAN_CHART", str(G.scan_chart_script()))
        G.node()
    except G.Refused as e:
        pytest.skip(f"scan-chart is not here ({e})")


# ------------------------------------------------------------------------------------------ check 1, on lists of onsets

def riff(n=40, start=5.0):
    """n onsets an eighth apart: singles up and down the neck, a chord every fifth, a tap every seventh."""
    out = []
    for k in range(n):
        frets = (k % 5,) if k % 5 != 4 else (0, 2)
        out.append(O(start + 0.25 * k, frets, "tap" if k % 7 == 6 else "strum", 960 + 96 * k))
    return out


NOTHING = {"clip": 0, "spacing": 0, "limits": 0}


def same(engine, app, said=NOTHING, end=END):
    return C.same_notes(engine, app, audio_end=end, resolution=RES, said=said)


def clean(got):
    return not (got["unexplained"] or got["added"] or got["books"])


def test_the_same_notes_a_few_milliseconds_off_pass():
    app = [O(o.t + 0.004 * (-1) ** k, o.frets, o.state, o.tick) for k, o in enumerate(riff())]
    got = same(riff(), app)
    assert clean(got) and got["max_ms"] == 4.0 and got["onsets"] == 40 and sum(got["counts"].values()) == 0


def edit(app, k, **change):
    app = copy.deepcopy(app)
    for name, value in change.items():
        setattr(app[k], name, value)
    return app


FAULTS = {
    "a dropped note": (lambda a: a[:12] + a[13:], [[8.0, "gone", [2], None]], []),
    "a note 10 ms late": (lambda a: edit(a, 12, t=8.010), [[8.0, "gone", [2], None]], [8.01]),
    "a changed fret": (lambda a: edit(a, 12, frets=(3,)), [[8.0, "frets", [2], [3]]], []),
    "a tap made a strum": (lambda a: edit(a, 13, state="strum"), [[8.25, "state", "tap", "strum"]], []),
    "a strum made a hammer-on": (lambda a: edit(a, 12, state="hopo"), [[8.0, "state", "strum", "hopo"]], []),
    "a chord's note lost": (lambda a: edit(a, 14, frets=(0,)), [[8.5, "frets", [0, 2], [0]]], []),
    "a note of its own": (lambda a: a[:13] + [O(8.1, (0,), "strum", 1)] + a[13:], [], [8.1]),
}


@pytest.mark.parametrize("name", FAULTS)
def test_a_planted_fault_in_the_notes_fails(name):
    plant, unexplained, added = FAULTS[name]
    got = same(riff(), plant(riff()))
    assert (got["unexplained"], got["added"]) == (unexplained, added)
    assert not any(got["counts"].values())


def test_a_named_rule_explains_only_what_it_does():
    engine = riff()
    # the clip: the audio ends as the last note starts
    assert clean(same(engine, engine[:-1], {**NOTHING, "clip": 1}, end=14.75))
    assert same(engine, engine[:-1], {**NOTHING, "clip": 1}, end=14.80)["unexplained"]
    # 20 ms: a second note 15 ms after another goes, one 30 ms after does not
    for gap, ok in ((0.015, True), (0.030, False)):
        double = sorted(engine + [O(8.0 + gap, (3,), "strum", 1500)], key=lambda o: o.t)
        assert clean(same(double, engine, {**NOTHING, "spacing": 1})) == ok


def test_the_chord_limits_explain_their_own_answer_and_the_state_after_it():
    engine = riff()
    engine[12] = O(8.0, (0, 1, 2, 4), "strum", engine[12].tick)
    app = copy.deepcopy(engine)
    app[12].frets = C.limited((0, 1, 2, 4))
    assert len(app[12].frets) == 3 and max(app[12].frets) == 3        # Expert: 3 notes, no green with orange
    said = {**NOTHING, "limits": 1}
    got = same(engine, app, said)
    assert clean(got) and got["counts"]["limits"] == 1
    assert same(engine, edit(app, 12, frets=(0, 1)), said)["unexplained"] == [[8.0, "frets", [0, 1, 2, 4], [0, 1]]]
    # the engine kept within the limits, so a changed chord is not theirs
    assert same(riff(), edit(riff(), 14, frets=(0, 1)))["unexplained"]
    # the note after it may turn into what the game makes of it there, and no other state
    engine[13] = O(8.0 + 0.1, (1,), "strum", engine[12].tick + 48)
    app[13] = O(8.1, (1,), "hopo", engine[13].tick)
    got = same(engine, app, said)
    assert clean(got) and got["counts"]["after"] == 1
    far = same(engine, edit(app, 13, tick=engine[12].tick + 96), said)   # an eighth on: the game strums it
    assert far["unexplained"] == [[8.1, "state", "strum", "hopo"]]
    assert same(engine, edit(app, 13, state="tap"), said)["unexplained"]
    engine[13].state = "tap"                                              # the app keeps a tap whatever is before it
    assert same(engine, app, said)["unexplained"] == [[8.1, "state", "tap", "hopo"]]


def test_a_removal_that_report_json_does_not_own_up_to_fails():
    engine = riff()
    got = same(engine, engine[:-1], NOTHING, end=14.75)        # past the audio's end, but no clip was recorded
    assert not got["unexplained"] and got["books"] == ["clip: 1 here, 0 in report.json"]
    assert same(engine, engine, {**NOTHING, "limits": 2})["books"] == ["limits: 0 here, 2 in report.json"]


def test_the_scripts_own_rules_are_what_the_app_does_today():
    """They are written twice on purpose: a slip in the app's must not explain itself."""
    frets = [f for k in range(1, 64) if (f := tuple(x for b, x in enumerate((-1, 0, 1, 2, 3, 4)) if k >> b & 1))]
    apps = lambda f: tuple(sorted(-1 if x == OPEN else x for x in C.Q.limit_chord([OPEN if x < 0 else x for x in f], "expert")))   # noqa: E731
    assert len(frets) == 63 and all(C.limited(f) == apps(f) for f in frets)
    assert all((C.limited(f) != f) == C.breaks_limits(f) for f in frets)
    for before in frets:
        for note in frets:
            for gap in (64, 65, 66):
                natural = C.Q._natural(before, gap, note, 65)
                assert C.game_state(O(0, before, "strum", 0), O(1, note, "strum", gap), RES) == ("hopo" if natural else "strum")
    assert C.game_state(None, O(1, (1,), "strum", 5), RES) == "strum"


def test_the_rules_are_those_the_bars_were_fixed_for(monkeypatch):
    C.check_rules()
    monkeypatch.setattr(C.ASM, "TRIM_DB", 10.0)
    with pytest.raises(InputError, match="trim dB: 10.0, not 30.0"):
        C.check_rules()


# ------------------------------------------------------------------------------------------ check 1, on chart files

def chart_file(folder, tracks, pad=0.0, bpm=120000):
    """notes.chart with `tracks` ({section: [(seconds, "N 1 0"), ...]}), every time `pad` later, at 120 bpm."""
    body = "".join("[%s]\n{\n%s}\n" % (name, "".join(f"  {round((t + pad) * 384)} = {e}\n" for t, e in events))
                   for name, events in tracks.items())
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "notes.chart").write_text("[Song]\n{\n  Offset = 0\n  Resolution = 192\n}\n[SyncTrack]\n{\n  0 = TS 4\n"
                                        f"  0 = B {bpm}\n}}\n[Events]\n{{\n}}\n" + body)
    return folder


def notes_of(onsets):
    return [(o.t, e) for o in onsets for e in [*(f"N {7 if f < 0 else f} 0" for f in o.frets),
                                               *(["N 6 0"] if o.state == "tap" else [])]]


LEVELS = np.full(600, -20.0)       # a stem that plays for the whole minute


def kept_song(folder, app=lambda onsets: onsets, seeds=C.SEEDS, said=None, levels=None, parts=("guitar",), trimmed=None):
    """A song's kept folder: the engine's part(s) twice, the app's 2.5 s later and, for `seeds`, changed by `app`; report.json
    says of `seeds` that the rules did what `said` has, and that the stem's silence took the onsets `trimmed` (None: that the app
    did not trim). `levels`: the stems'."""
    sections = {"guitar": "ExpertSingle", "bass": "ExpertDoubleBass"}
    for seed in C.SEEDS:
        does = {**NOTHING, **(said or {})} if seed in seeds else NOTHING
        for part in parts:
            chart_file(folder / f"engine-seed{seed}" / part, {sections[part]: notes_of(riff())})
        chart_file(folder / f"seed{seed}", {sections[p]: notes_of(app(riff()) if seed in seeds else riff()) for p in parts}, PAD)
        (folder / f"seed{seed}" / "report.json").write_text(json.dumps({
            "lead_in": {"pad_seconds": PAD}, "audio": {"samples": int(END * A.SAMPLE_RATE)},
            "parts": {p: {"quantize": {"expert": {"dropped": does["spacing"], "limited": does["limits"]}},
                          **({"trimmed": {"stem": p, "onsets": {"expert": trimmed} if trimmed else {}}}
                             if trimmed is not None and seed in seeds else {}),
                          "clipped": {"levels": {"expert": {"onsets_dropped": does["clip"]}}}} for p in parts}}))
    np.savez(folder / "levels.npz", **{"guitar": LEVELS, "bass": LEVELS, **(levels or {})})
    return C.check_song(folder, {"parts": list(parts)})


def test_the_charts_are_read_by_scan_chart_and_shifted_by_the_lead_in(scan_chart, tmp_path):
    got = kept_song(tmp_path)
    assert list(got) == ["seed 1 guitar", "seed 2 guitar"]
    assert all(clean(x) and x["onsets"] == x["app_onsets"] == 40 and x["max_ms"] < 0.1 for x in got.values())


@pytest.mark.parametrize("name", [x for x in FAULTS if x != "a strum made a hammer-on"])
def test_a_planted_fault_in_a_chart_file_fails(scan_chart, tmp_path, name):
    got = kept_song(tmp_path, FAULTS[name][0])
    result = {"public6": song_result("creep", parts=("guitar",), check1=got)}
    assert not clean(got["seed 1 guitar"])
    assert C.summarise("public6", {"creep": result["public6"]})["check1"]["verdict"] == "FAILS"


@pytest.mark.parametrize("seed", C.SEEDS)
def test_each_seed_is_held_against_its_own_files(scan_chart, tmp_path, seed):
    got = kept_song(tmp_path, FAULTS["a dropped note"][0], seeds=(seed,))
    assert {k for k, x in got.items() if not clean(x)} == {f"seed {seed} guitar"}


@pytest.mark.parametrize("rule", NOTHING)
def test_each_count_of_report_json_reaches_check_1(scan_chart, tmp_path, rule):
    got = kept_song(tmp_path, seeds=(2,), said={rule: 2})
    assert clean(got["seed 1 guitar"]) and got["seed 2 guitar"]["books"] == [f"{rule}: 0 here, 2 in report.json"]


def test_a_note_gone_in_a_silent_stem_is_unexplained(scan_chart, tmp_path):
    """The bass's stem comes in at 6 s, and the app leaves the bass's notes before that out: they are lost, whether report.json
    owns up to a trim or not, and the report's first line says that not everything held."""
    late = {"bass": np.where(np.arange(600) < 60, -80.0, -20.0)}
    cut = lambda onsets: [o for o in onsets if o.t >= 5.8]                # noqa: E731
    gone = [[5.0, "gone"], [5.25, "gone"], [5.5, "gone"], [5.75, "gone"]]
    for name, trimmed, books in (("a", None, []), ("b", [5.0, 5.25, 5.5, 5.75], [
            "the bass was trimmed by the bass stem (4 onsets), and the app does not trim the engine's parts"])):
        got = kept_song(tmp_path / name, cut, levels=late, parts=("bass",), trimmed=trimmed)
        assert all([u[:2] for u in x["unexplained"]] == gone and x["books"] == books for x in got.values()), name
        results = everything()
        results["creep"]["check1"].update(got)
        text, ok = C.render("public6", results, [], {})
        assert not ok and "**NOT everything held.**" in text and "- unexplained: creep seed 1 bass at 5.0 s: gone" in text
        assert ("- the counts disagree: creep seed 2 bass: the bass was trimmed by" in text) == bool(books)


def test_a_trim_of_the_engines_part_fails_even_where_it_took_nothing(scan_chart, tmp_path):
    got = kept_song(tmp_path, seeds=(2,), trimmed=[])
    assert clean(got["seed 1 guitar"]) and not got["seed 2 guitar"]["unexplained"]
    assert got["seed 2 guitar"]["books"] == [
        "the guitar was trimmed by the guitar stem (0 onsets), and the app does not trim the engine's parts"]
    results = everything()
    results["creep"]["check1"].update(got)
    said = C.summarise("public6", results)
    assert said["check1"]["unexplained"] == said["check1"]["added"] == [] and said["check1"]["verdict"] == "FAILS"
    text, ok = C.render("public6", results, [], {})
    assert not ok and "**NOT everything held.**" in text
    assert "- the counts disagree: creep seed 2 guitar: the guitar was trimmed by the guitar stem (0 onsets)" in text


def test_a_wrong_chord_limit_in_the_app_does_not_explain_itself(monkeypatch):
    monkeypatch.setattr(C.Q, "limit_chord", lambda frets, level: (min(frets),))
    assert C.limited((0, 1, 2, 4)) == (0, 1, 3)


# ------------------------------------------------------------------------------------------ the app used the test's files

@pytest.fixture
def placed(tmp_path):
    """The stand-in engine's own files for a song, placed in another work folder whose engine cannot start."""
    if NODE is None:
        pytest.skip("needs node")
    stand = Stand(tmp_path / "a")
    made = stand.make(seed=1)
    work = tmp_path / "b"
    work.mkdir()
    shutil.copyfile(stand.audio, work / "decode.wav")
    install = C.E.find_install(stand.root, str(C.stand_in(work)))
    files = {p: (x.chart, x.timing) for p, x in made.parts.items()}
    return stand, work, files, install, C.place(work, files, 2, install)


def generate(work, install, seed=1):
    return C.E.generate(install, work / "decode.wav", work / "f3", scratch=work / "f3" / "work", seed=seed, ffmpeg="ffmpeg")


def report_of(song):
    return {"pipeline": {"fretformer3": song.record()}, "parts": {p: {"quantize": {}} for p in song.parts},
            "warnings_of_the_run": song.warnings}


def test_the_app_answers_from_the_placed_files_and_the_run_says_what_it_is(placed):
    stand, work, files, install, shas = placed
    calls = len(stand.calls())
    song = generate(work, install)
    assert all(p.cached for p in song.parts.values()) and len(stand.calls()) == calls
    assert {p: x.chart.read_bytes() for p, x in song.parts.items()} == {p: c.read_bytes() for p, (c, _) in files.items()}
    assert C.used_the_placed(report_of(song), work, shas, 2) == []
    assert all("did not run" in p["devices"]["engine"] for p in song.record()["parts"].values())
    assert any("Not a real chart" in w for w in song.warnings)


@pytest.mark.parametrize("how", ["another decode", "another seed", "a changed file"])
def test_a_run_that_would_need_the_engine_stops(placed, how):
    _, work, _, install, shas = placed
    if how == "another decode":
        (work / "decode.wav").write_bytes(b"RIFF other samples")
    elif how == "a changed file":
        with open(work / "f3" / "guitar_seed2" / "notes.chart", "a") as f:
            f.write("\n")
    with pytest.raises(C.E.EngineError):
        generate(work, install, seed=0 if how == "another seed" else 1)
    assert (work / "no-engine" / "ENGINE-WAS-STARTED").exists()
    assert "the engine was started" in C.used_the_placed({}, work, shas, 2)


def test_a_report_of_another_run_is_refused(placed):
    _, work, _, install, shas = placed
    good = report_of(generate(work, install))

    def bad(change, seed=2):
        report = copy.deepcopy(good)
        change(report)
        return C.used_the_placed(report, work, shas, seed)
    record = lambda r: r["pipeline"]["fretformer3"]   # noqa: E731
    assert bad(lambda r: record(r).update(remade=["bass"])) == ["parts were made again: bass"]
    assert bad(lambda r: record(r)["parts"]["bass"].update(cached=False)) == ["bass: not from the kept files"]
    assert bad(lambda r: r["parts"].pop("bass")) == ["bass: not in the chart"]
    assert bad(lambda r: r.update(warnings_of_the_run=[])) == ["the run does not say that it is an engine check"]
    assert bad(lambda r: r.pop("pipeline"))
    assert "report.json names engine seed 2, not 1" in bad(lambda r: None, seed=1)
    assert bad(lambda r: r["pipeline"].update(fallbacks=[{"stage": "sections", "from": "allin1", "to": "librosa"}])) == [
        "sections fell back from allin1 to librosa, so this is not the app that is measured"]
    (work / "f3" / "work" / "x" / "jobs").mkdir(parents=True)
    assert bad(lambda r: None) == ["an engine's job folder is there"]
    (work / "f3" / "bass_seed2" / "notes.chart").write_text("")
    assert "bass: the kept file is no longer the test's" in bad(lambda r: None)


def test_parts_on_two_tempo_maps_are_not_placed(placed, tmp_path):
    _, work, files, install, _ = placed
    other = tmp_path / "other.chart"
    other.write_text(files["bass"][0].read_text().replace("B 120000", "B 120001"))
    with pytest.raises(InputError, match="different tempo maps"):
        C.place(work, {**files, "bass": (other, files["bass"][1])}, 2, install)


@pytest.mark.parametrize("field, value, says", [
    ("ok", False, "the run failed"), ("song", "f02", "another song's"), ("part", "bass", "another part's"),
    ("resolved", {"seed": 2}, "another seed's"), ("audio_sha256", "0" * 64, "made from other audio"),
    ("chart_sha256", "0" * 64, "not the chart the run wrote"), (None, None, "beside another run's timing.json")])
def test_engine_files_of_something_else_are_refused(tmp_path, field, value, says):
    places = C.Places(tmp_path / "refs", str(tmp_path / "f3-s{seed}"), str(tmp_path / "jobs-s{seed}"), tmp_path, tmp_path)
    chart = tmp_path / "f3-s1" / "guitar" / "f01" / "notes.chart"
    job = tmp_path / "jobs-s1" / "guitar" / "f01" / "output" / "chart" / "notes.chart"
    audio = tmp_path / "refs" / "f01" / "input.wav"
    for file, text in ((chart, "a chart"), (job, "a chart"), (audio, "sound")):
        file.parent.mkdir(parents=True)
        file.write_text(text)
    run = {"ok": True, "song": "f01", "part": "guitar", "resolved": {"seed": 1}, "audio_sha256": C.sha256(audio),
           "chart_sha256": C.sha256(chart)}
    chart.with_name("run.json").write_text(json.dumps(run))
    assert C.engine_files(places, "f01", "guitar", 1) == (chart, job.parents[1] / "timing.json")
    if field:
        chart.with_name("run.json").write_text(json.dumps({**run, field: value}))
    else:
        job.write_text("another chart")
    with pytest.raises(InputError, match=says):
        C.engine_files(places, "f01", "guitar", 1)


# ------------------------------------------------------------------------------------------ one whole song

BEATS = set(range(118))              # the stand-in engine's notes, one a beat of half a second from 0.0
LEFT_OUT = {                         # what each file lacks, so that no two of them give the same number
    ("engine 1", "guitar"): {20, 21}, ("engine 2", "guitar"): set(range(30, 50)),
    ("engine 1", "bass"): {25, 26, 27}, ("engine 2", "bass"): set(range(60, 90)),
    ("human", "guitar"): {15, 16, 17, 18}, ("human", "bass"): {100, 101}, ("human", "drums"): set(range(40, 47)),
    ("old", "guitar"): set(range(70, 110)), ("old", "bass"): set(range(9, 30)), ("old", "drums"): set(range(100, 160))}
NAMES = {"guitar": "ExpertSingle", "bass": "ExpertDoubleBass", "drums": "ExpertDrums"}


def leave_out(text, part, gone, first=0):
    """The chart's text without the onsets `gone` of its Expert part, counted from `first`."""
    top, rest = text.split(f"[{NAMES[part]}]", 1)
    block, end = rest.split("}", 1)
    ticks = sorted({int(line.split()[0]) for line in block.splitlines() if " = N " in line})
    out = {ticks[k - first] for k in gone if k >= first}
    lines = [line for line in block.splitlines() if " = N " not in line or int(line.split()[0]) not in out]
    return f"{top}[{NAMES[part]}]" + "\n".join(lines) + "\n}" + end


@pytest.fixture
def whole_song(tmp_path, monkeypatch, scan_chart, own_cache):                                               # noqa: F811
    """A made-up song with the stand-in engine's files where a fair test keeps them, charts of it that stand for v0.5.0's
    and the human's, and the app's own command run here with the pipeline tests' stand-in separation, drums and sections.
    LEFT_OUT makes every file another chart. The app's own gate is made to refuse the chart of seed 2."""
    if NODE is None:
        pytest.skip("needs node")
    label, stand = "creep", Stand(tmp_path / "it")
    stand.behave(beats=126, bpm=[120], notes=118)
    monkeypatch.setenv("SONGCHARTER_AUTOCHART", str(stand.root))
    monkeypatch.setenv("SONGCHARTER_NODE", NODE)
    monkeypatch.delenv("SONGCHARTER_HOME", raising=False)
    places = C.Places(tmp_path / "refs", str(tmp_path / "f3-s{seed}"), str(tmp_path / "jobs-s{seed}"), tmp_path / "old", tmp_path / "out")
    places.audio(label).parent.mkdir(parents=True)
    A.write_wav(np.sum(list(stems(int(DURATION * SR)).values()), axis=0), places.audio(label))
    engines, commands = standins()(), []
    monkeypatch.setattr(P, "Engines", lambda: engines)
    made = P.chart(places.audio(label), places.old / label, P.Options(engine="fretformer3", preview=False), engines=engines,
                   log=lambda line: None, sampler=None)
    assert made.ok
    human = places.refs / label / "ref"                              # the input's own time: the lead-in taken off
    human.mkdir()
    whole, report = (places.old / label / "notes.chart").read_text(), json.loads((places.old / label / "report.json").read_text())
    texts = {"human": whole, "old": whole}
    for (who, part), gone in LEFT_OUT.items():
        if who in texts:
            texts[who] = leave_out(texts[who], part, gone)
    (human / "notes.chart").write_text(texts["human"])
    assert texts["old"].count("  0 = TS 4\n") == 1                    # v0.5.0's lines are wrong, and it counts half as fast
    (places.old / label / "notes.chart").write_text(texts["old"].replace("  0 = TS 4\n", "  0 = TS 3\n"))
    report["parts"]["drums"]["quantize"]["expert"].update(moved_25ms=30, notes_out=300)
    report["grid"]["bpm_median"] = 60.3
    (places.old / label / "report.json").write_text(json.dumps(report))
    pad = report["lead_in"]["pad_seconds"]
    (human / "song.ini").write_text(f"[song]\nname = Made up\nartist = Nobody\ndelay = {-round(1000 * pad)}\n")
    for seed in C.SEEDS:
        song = C.E.generate(stand.install, made.work / "decode.wav", tmp_path / f"files{seed}", scratch=tmp_path / "scratch",
                            seed=seed - 1, ffmpeg="ffmpeg")
        for part, x in song.parts.items():
            chart = tmp_path / f"f3-s{seed}" / part / label / "notes.chart"
            job = tmp_path / f"jobs-s{seed}" / part / label / "output"
            chart.parent.mkdir(parents=True)
            (job / "chart").mkdir(parents=True)
            chart.write_text(leave_out(x.chart.read_text(), part, LEFT_OUT[f"engine {seed}", part]))
            shutil.copyfile(chart, job / "chart" / "notes.chart")
            shutil.copyfile(x.timing, job / "timing.json")
            chart.with_name("run.json").write_text(json.dumps({
                "ok": True, "song": label, "part": part, "resolved": {"seed": seed}, "chart_sha256": C.sha256(chart),
                "audio_sha256": C.sha256(places.audio(label))}))
    started = len(stand.calls())

    real = subprocess.run

    def run(args, *rest, env=None, stdout=None, **kw):
        if list(args[1:3]) != ["-m", "songcharter.cli"]:
            return real(args, *rest, env=env, stdout=stdout, **kw)      # ffmpeg, scan-chart
        commands.append(args)
        with pytest.MonkeyPatch.context() as mp:
            for k, v in env.items():
                mp.setenv(k, v)
            mp.setattr("sys.stderr", stdout)
            code, folder = cli.main(args[3:]), Path(args[args.index("--out") + 1])
        if code == 0 and folder.name.endswith("seed2"):                  # as when the app's own gate refuses it
            folder.rename(folder.with_name(folder.name + ".failed"))
            code = 1
        return subprocess.CompletedProcess(args, code)
    monkeypatch.setattr(C.subprocess, "run", run)
    yield places, label, commands
    assert len(stand.calls()) == started                             # the check's charts asked the engine for nothing


def test_a_whole_song_from_the_engines_files_to_its_numbers(whole_song):
    places, label, commands = whole_song
    with pytest.MonkeyPatch.context() as mp:                          # the files are not where the app looks: it stops, unkept
        mp.setattr(C, "place", lambda work, files, seed, install: {p: C.sha256(c) for p, (c, _) in files.items()})
        with pytest.raises(ToolError, match="creep seed 1"):
            C.make_charts("public6", label, places, lambda line: None)
    assert not (places.out / label / "made.json").exists()
    assert (places.out / "work" / label / "app" / "no-engine" / "ENGINE-WAS-STARTED").exists()
    with pytest.MonkeyPatch.context() as mp:                          # a chart is there, but not of these files alone
        mp.setattr(C, "used_the_placed", lambda *a: ["planted"])
        with pytest.raises(ToolError, match="not made from the test's files alone: planted"):
            C.make_charts("public6", label, places, lambda line: None)
    assert not (places.out / label / "made.json").exists()
    commands.clear()
    assert C.main(["song", "--songs", "public6", "--only", label, "--out", str(places.out), "--refs", str(places.refs), "--engine",
                   places.engine, "--jobs", places.jobs, "--old", str(places.old)]) == 0
    assert len(commands) == 2 and not (places.out / "work" / label).exists()
    kept, made = places.out / label, json.loads((places.out / label / "made.json").read_text())
    assert made["parts"] == ["guitar", "bass", "drums"] and made["work_bytes"] > 0 and "seed 1 separate" in made["seconds"]
    assert MADE_BY <= {p.name for p in kept.iterdir()} and not list(kept.rglob("*.ogg")) and not list(kept.rglob("*.wav"))
    assert "engine check" in (kept / "seed2" / "song.ini").read_text()
    assert {s: m["gate_ok"] for s, m in made["seeds"].items()} == {"1": True, "2": False}
    got = json.loads((kept / "song.json").read_text())
    assert set(got["check1"]) == {f"seed {s} {p}" for s in C.SEEDS for p in C.STRINGS}
    for what, x in got["check1"].items():                            # the strings' stems play from 4.5 s: all the notes stay
        assert clean(x) and x["app_onsets"] == x["onsets"], what
    for seed in C.SEEDS:                                             # each seed's own engine file
        for part in C.STRINGS:
            assert (kept / f"engine-seed{seed}" / part / "notes.chart").read_bytes() == Path(
                places.engine.format(seed=seed), part, label, "notes.chart").read_bytes()
    assert got["gate_refused"] == ["2"] and got["audio_off"] == []

    # every arm's number is that of its own chart, worked out here from what each lacks
    def f1(ours, theirs):
        return pytest.approx(2 * len(ours & theirs) / (len(ours) + len(theirs)), abs=2e-4)
    for part in C.STRINGS:
        human, old = (BEATS - LEFT_OUT[who, part] for who in ("human", "old"))
        engine = [BEATS - LEFT_OUT[f"engine {seed}", part] for seed in C.SEEDS]
        row = got["scores"][part]
        assert [x["f1"] for x in row["f3"]] == [f1(e, human) for e in engine], part
        assert [x["f1"] for x in row["app"]] == [f1(e, human) for e in engine], part       # the app lost nothing
        assert row["old"]["f1"] == f1(old, human), part
        numbers = [x["f1"] for x in [*row["f3"], row["old"]]]
        assert min(abs(a - b) for k, a in enumerate(numbers) for b in numbers[:k]) > 0.002, (part, numbers)
    hits = set(range(len({n["tick"] for n in C.S.tracks_by_key(C.S.scan(str(kept / "seed1")))["drums", "expert"]})))
    human, old = (hits - LEFT_OUT[who, "drums"] for who in ("human", "old"))
    assert [x["f1"] for x in got["scores"]["drums"]["app"]] == [f1(hits, human)] * 2
    assert got["scores"]["drums"]["old"]["f1"] == f1(old, human)
    assert got["moved"] == {"app": [0.0, 0.0], "chart": [0.0, 0.0], "old": 0.1}
    assert got["lines"]["app"] == [pytest.approx(1.0)] * 2 and got["lines"]["old"] < 0.6
    assert got["rates"]["tempo_ratio"] == pytest.approx(2.0, abs=0.02)
    assert C.summarise("public6", {label: got})["check1"]["verdict"] != "HOLDS"                # five songs are not there

    def measured(change, name="made.json"):
        def edited(text):
            new = json.loads(text)
            change(new)
            return json.dumps(new)
        return remeasured(name, edited)

    def remeasured(name, edited):
        text = (kept / name).read_text()
        (kept / name).write_text(edited(text))
        try:
            return C.measure_song("public6", label, places)
        finally:
            (kept / name).write_text(text)

    # the app's chart and the engine's file give the same number now, so each is changed alone: only its own arm moves
    human, engine = BEATS - LEFT_OUT["human", "guitar"], sorted(BEATS - LEFT_OUT["engine 1", "guitar"])
    less = f1(set(engine[:50] + engine[60:]), human)
    for name, arm, other in (("seed1/notes.chart", "app", "f3"), ("engine-seed1/guitar/notes.chart", "f3", "app")):
        new = remeasured(name, lambda text: leave_out(text, "guitar", range(50, 60)))
        assert new["scores"]["guitar"][arm][0]["f1"] == less != new["scores"]["guitar"][other][0]["f1"]
        assert new["scores"]["guitar"][other] == got["scores"]["guitar"][other], name
        assert not clean(new["check1"]["seed 1 guitar"]) and clean(new["check1"]["seed 2 guitar"])
    # the audio 200 ms from where the lead-in says: the chart is scored where its audio is, and that is said
    lag = made["seeds"]["1"]["lag_ms"]
    off = measured(lambda m: m["seeds"]["1"].update(lag_ms=lag - 200))
    assert off["scores"]["guitar"]["app"][0]["f1"] < 0.1 and off["lines"]["app"][0] < 0.1
    assert off["scores"]["guitar"]["app"][1] == got["scores"]["guitar"]["app"][1]
    assert len(off["audio_off"]) == 1 and off["audio_off"][0].startswith("seed 1: the audio is")
    with pytest.raises(ToolError, match="creep, seed 2: its audio cannot be aligned"):
        measured(lambda m: m["seeds"]["2"].update(lag_ms=None))
    with pytest.raises(ToolError, match="creep seed 2 bass: .* notes over silence here"):
        measured(lambda r: r["parts"]["bass"]["silent_onsets"].update(count=77), "seed2/report.json")


# ------------------------------------------------------------------------------------------ check 2 and the count of songs

SAME = {"onsets": 10, "app_onsets": 10, "max_ms": 1.0, "unexplained": [], "added": [], "books": [], "rules": {},
        "counts": {k: 0 for k in ("clip", "spacing", "limits", "after")}}


def song_result(label, parts=None, check1=None, **change):
    """What measure_song gives for a song on which the app lost nothing; `change`: {part_measure: the app's difference}."""
    parts = parts or C.parts_of("public6", label) or ["guitar"]
    nudge = 0.0001 * (sum(map(ord, label)) % 5 - 2)               # no two songs alike

    def m(f1, hand=0.5):
        return {"f1": f1, "hand": hand, "metronome": 0.6, "late_ms": 3.0, "missing": False}

    def d(key):
        return change.get(key, 0.0) + nudge
    scores = {p: {"app": [m(0.9 + d(f"{p}_f1"), 0.5 + d(f"{p}_hand"))] * 2, "f3": [m(0.9)] * 2, "limits": [m(0.9)] * 2, "old": m(0.9)}
              for p in parts}
    quiet = {"notes": 100, "silent": 5, "with": 0.9, "without": 0.9 + change.get("silence", 0.0) + nudge, "human": 100,
             "hand_with": 0.5, "hand_without": 0.5, "human_lost": 1, "silent_partnered": [1, 5], "other_partnered": [80, 95]}
    rates = {p: {"hard": 3.0, "medium": 2.0, "easy": 1.0} for p in parts}
    out = {"label": label, "parts": parts, "gate_refused": [], "audio_off": [], "warnings": [], "scores": scores,
           "check1": check1 or {f"seed {k} {p}": SAME for p in parts if p in C.STRINGS for k in C.SEEDS},
           "lines": {"app": [0.95 + change.get("lines", 0.0)] * 2, "old": 0.9},
           "silence": {p: [quiet] * 2 for p in parts if p in C.STRINGS}, "rates": {"app": [rates] * 2, "old": rates, "tempo_ratio": 1.0}}
    if "drums" in parts:
        share = 0.05 + d("drums_moved")
        out["moved"] = {"app": [share] * 2, "chart": [change.get("chart", share)] * 2, "old": 0.05}
    return out


def everything(**change):
    return {s: song_result(s, **change) for s in C.labels_of("public6")}


def verdicts(results):
    got = C.summarise("public6", results)
    return got, dict(zip((b.key for b in C.BARS), (r.verdict for r in got["rows"])))


def test_the_bars_are_the_plans():
    """Fixed before any number (the plan of the new engine, 3; the order's added measurement). They change by a new plan only."""
    assert [(b.key, b.part, b.bar, b.above) for b in C.BARS] == [
        ("guitar_f1", "guitar", -0.005, True), ("guitar_hand", "guitar", -0.01, True), ("bass_f1", "bass", -0.005, True),
        ("drums_f1", "drums", -0.01, True), ("drums_moved", "drums", 0.03, False)]
    assert C.SAME_S == 0.005 and C.SILENCE == {"worth_mean": 0.005, "worth_low": 0.0, "not_high": 0.005}
    assert (C.DRAWS, C.DRAW_SEED, C.SEEDS, C.MIN_FREE_GB) == (10000, 1, (1, 2), 8)


def test_an_app_that_loses_nothing_holds_every_bar():
    got, rows = verdicts(everything())
    assert got["ok"] and set(rows.values()) == {"HOLDS"} and got["check1"]["verdict"] == "HOLDS"
    assert got["check1"]["files"] == got["check1"]["wanted"] == 22      # 6 guitars and 5 basses, two seeds
    assert [len(r.values) for r in got["rows"]] == [6, 6, 5, 5, 5] and got["lines"]["trigger"] is False


def test_a_chart_the_apps_gate_refuses_is_in_the_first_line():
    results = everything()
    results["creep"]["gate_refused"], results["lucretia"]["gate_refused"] = ["1", "2"], ["2"]
    got, rows = verdicts(results)
    text, ok = C.render("public6", results, [], {})
    assert set(rows.values()) == {"HOLDS"} and not got["ok"] and not ok
    assert "**The bars held, 3 of the charts refused by the app's own gate.**" in text and "Everything held" not in text
    assert "gate refused: creep seed 1, creep seed 2, lucretia seed 2." in text
    results["creep"]["scores"]["guitar"]["app"] = [{**results["creep"]["scores"]["guitar"]["app"][0], "f1": 0.1}] * 2
    assert "**NOT everything held, 3 of the charts refused" in C.render("public6", results, [], {})[0]


def test_audio_off_its_lead_in_is_in_the_first_line():
    off = []
    assert C.lag_of("creep", "seed 1", 2501.9, PAD, off) == 2501.9 and off == []
    assert C.lag_of("creep", "seed 1", 2460.0, PAD, off) == 2460.0 and len(off) == 1
    results = everything()
    results["creep"]["audio_off"] = off
    text, ok = C.render("public6", results, [], {})
    assert not ok and "**The bars held, 1 of the charts with audio off its lead-in.**" in text
    assert "creep, seed 1: the audio is 2460.0 ms late, the lead-in 2500.0 ms" in text


def test_the_lower_levels_are_shown_of_songs_counted_twice_as_fast():
    results = everything()
    text = C.render("public6", results, [], {})[0]
    assert "tempo: none here" in text and "| creep | 1.00 | guitar |" in text
    results["lucretia"]["rates"]["tempo_ratio"] = 1.99
    text = C.render("public6", results, [], {})[0]
    assert "tempo: lucretia." in text and "| lucretia | 1.99 | guitar | 3.00" in text and "| creep | 1.00 |" not in text


@pytest.mark.parametrize("bar", C.BARS, ids=lambda b: b.key)
def test_each_bar_is_read_on_the_intervals_worse_end(bar):
    """The mean just inside its bar and the interval's end just outside fails; a little better holds."""
    into = 1 if bar.above else -1
    got, rows = verdicts(everything(**{bar.key: bar.bar + into * 0.00005}))
    row = next(r for r in got["rows"] if r.words == bar.words)
    assert (np.mean(list(row.values.values())) - bar.bar) * into > 0 and row.verdict == "FAILS"
    assert not got["ok"] and sum(v != "HOLDS" for v in rows.values()) == 1
    assert verdicts(everything(**{bar.key: bar.bar + into * 0.0005}))[1][bar.key] == "HOLDS"


def test_drums_moved_30_ms_fail_the_last_row(scan_chart, tmp_path):
    hits = [(1 + 0.25 * k, f"N {k % 5} 0") for k in range(100)]
    adtof = C.S.scan(str(chart_file(tmp_path / "adtof", {"ExpertDrums": hits})))
    share = {ms: C.moved_in_chart(C.S.scan(str(chart_file(tmp_path / f"app{ms}", {"ExpertDrums": [(t + ms / 1000, e) for t, e in hits]},
                                                          PAD))), adtof, PAD, 0.0) for ms in (0, 20, 30)}
    assert share == {0: 0.0, 20: 0.0, 30: 1.0}
    late = C.S.scan(str(tmp_path / "app30"))
    assert C.moved_in_chart(late, adtof, PAD, -0.030) == 0.0            # a part 30 ms early by its offset, put right
    # report.json counts them: the row's own bar
    got, rows = verdicts(everything(drums_moved=share[30] - 0.05))
    assert rows["drums_moved"] == "FAILS" and [k for k, v in rows.items() if v != "HOLDS"] == ["drums_moved"]
    # report.json does not know: the chart says otherwise, and the row fails all the same
    got, rows = verdicts(everything(chart=share[30]))
    assert rows["drums_moved"] == "FAILS" and "not where report.json says" in got["rows"][-1].why and not got["ok"]


def test_the_share_in_report_json_is_the_one_the_plan_names():
    report = {"parts": {"drums": {"quantize": {"expert": {"moved_25ms": 79, "notes_out": 1150}}}}}
    assert C.moved_share(report) == 79 / 1150


@pytest.mark.parametrize("plant, rows_hit", [
    (lambda r: r.pop("creep"), 5),                                                        # a whole song
    (lambda r: r["creep"]["scores"]["bass"].update(app=r["creep"]["scores"]["bass"]["app"][:1]), 1),   # one seed of a part
    (lambda r: r["creep"]["scores"]["drums"].update(old=None), 1),                        # v0.5.0's number
    (lambda r: r["creep"].pop("moved"), 1)])
def test_a_song_left_out_gives_no_verdict(plant, rows_hit):
    results = everything()
    plant(results)
    got, rows = verdicts(results)
    assert not got["ok"] and list(rows.values()).count("NO VERDICT") == rows_hit
    assert all("creep" in r.why for r in got["rows"] if r.verdict == "NO VERDICT")
    text, ok = C.render("public6", results, [], {})
    assert not ok and "NOT everything held" in text and "no number for creep" in text


def test_a_file_check_1_never_saw_is_missing():
    results = everything()
    del results["lucretia"]["check1"]["seed 2 bass"]
    got = C.summarise("public6", results)
    assert got["check1"]["verdict"] == "NO VERDICT" and got["check1"]["missing"] == ["lucretia seed 2 bass"] and not got["ok"]


def test_the_songs_are_the_fair_tests():
    assert {p: len(s) for p, s in C.SONGS["fair24"].items()} == {"guitar": 24, "bass": 9, "drums": 13}
    assert len(C.labels_of("fair24")) == 24 and {p: len(s) for p, s in C.SONGS["public6"].items()} == {"guitar": 6, "bass": 5, "drums": 5}


def test_the_interval_draws_songs_with_seed_1():
    d = [0.02 * np.sin(k * k) for k in range(24)]
    ends = {s: np.percentile([np.mean(x) for x in np.random.default_rng(s).choice(d, (10000, 24))], [2.5, 97.5]) for s in (0, 1)}
    assert C.interval(d) == pytest.approx(ends[1], abs=1e-12) != pytest.approx(ends[0], abs=1e-12)
    assert C.interval([1.0]) is None


@pytest.mark.parametrize("lines, hit", [(0.0, False), (-0.04, False), (-0.06, True)])
def test_the_measure_lines_trigger(lines, hit):
    results = everything(lines=lines)
    assert C.summarise("public6", results)["lines"]["trigger"] is hit
    assert ("**Trigger: HIT**" in C.render("public6", results, [], {})[0]) is hit
    results["creep"]["lines"]["old"] = None
    got = C.summarise("public6", results)
    assert got["lines"]["trigger"] is None and not got["ok"]


def test_measure_lines_a_beat_off_score_nothing(scan_chart, tmp_path):
    notes = {"ExpertSingle": [(1 + 0.5 * k, "N 1 0") for k in range(60)]}
    human, app = chart_file(tmp_path / "human", notes), chart_file(tmp_path / "app", notes, 2.0)
    assert C.lines_f1(C.S.scan(str(human)), C.S.scan(str(app)), 2000.0) == 1.0
    assert C.lines_f1(C.S.scan(str(human)), C.S.scan(str(app)), 1500.0) == 0.0


def test_the_limits_alone_are_measured_on_the_engines_file(scan_chart, tmp_path):
    scan = C.S.scan(str(chart_file(tmp_path / "e", {"ExpertSingle": [(1.0, "N 0 0"), (1.0, "N 4 0"), (2.0, "N 7 0"), (3.0, "N 2 0")]})))
    got = C.with_notes(scan, "guitar", C.limits_only)
    assert [(n["tick"], n["type"]) for n in got["tracks"][0]["notes"]] == [(384, "green"), (384, "blue"), (768, "open"), (1152, "yellow")]
    assert len(scan["tracks"][0]["notes"]) == 4 and scan["tracks"][0]["notes"][1]["type"] == "orange"   # untouched


# ------------------------------------------------------------------------------------------ notes over silence

@pytest.mark.parametrize("change, word", [(0.02, "WORTH BUILDING"), (-0.02, "NOT WORTH IT"), (0.0, "NOT WORTH IT")])
def test_the_silence_verdict(change, word):
    assert C.summarise("public6", everything(silence=change))["silence"].verdict == word


def test_the_silence_verdict_needs_both_the_mean_and_the_low_end():
    songs = list("abcd")
    def verdict(*d):   # noqa: E306
        return C.silence_verdict(dict(zip(songs, d)), songs).verdict
    assert verdict(0.03, 0.001, -0.002, 0.001) == "CANNOT TELL"        # the mean is over +0.005, the low end under 0
    assert verdict(0.004, 0.006, 0.003, 0.0049) == "CANNOT TELL"       # above 0 for sure, but the mean is under +0.005
    assert verdict(0.004, 0.006, 0.006, 0.0049) == "WORTH BUILDING"
    assert C.silence_verdict({"a": 0.1, "b": None}, ["a", "b"]).verdict == "NO VERDICT"


def test_silence_is_the_test_behind_the_count(scan_chart, tmp_path):
    """27 dB under the stem's P95 is silent for report.json's count (25 dB) and not for the trim of other parts (30 dB)."""
    levels = np.full(600, -20.0)
    levels[100:200], levels[300:310] = -47.0, -44.0
    scan = C.S.scan(str(chart_file(tmp_path / "a", {"ExpertSingle": [(t, "N 1 0") for t in (5.0, 9.0, 12.0, 18.5, 30.5)]}, PAD)))
    ticks = C.silent_ticks(scan, "guitar", PAD, levels)
    assert ticks == {round((t + PAD) * 384) for t in (12.0, 18.5)}
    assert C.ASM.active_span(levels) == (-0.2, 60.05)


def test_the_notes_over_silence_by_hand(scan_chart, tmp_path):
    human = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    ours = [1.0, 2.0, 3.0, 4.0, 4.5, 5.5]           # over silence: 4.0, which the human has, and 4.5 and 5.5, which he has not
    rsc, csc = (C.S.scan(str(chart_file(tmp_path / name, {"ExpertSingle": [(t, f"N {k % 5} 0") for k, t in enumerate(at)]}, pad)))
                for name, at, pad in (("human", human, 0.0), ("app", ours, PAD)))
    got = C.over_silence(rsc, csc, "guitar", 1000 * PAD, PAD, {round((t + PAD) * 384) for t in (4.0, 4.5, 5.5)})
    assert (got["notes"], got["silent"], got["human"], got["human_lost"]) == (6, 3, 6, 1)
    assert got["silent_partnered"] == [1, 3] and got["other_partnered"] == [3, 3]
    assert got["with"] == pytest.approx(8 / 12, abs=1e-3) and got["without"] == pytest.approx(6 / 9, abs=1e-3)


# ------------------------------------------------------------------------------------------ the lower levels

def test_v050s_lower_levels_come_from_its_expert(scan_chart, tmp_path):
    tempo = TempoMap(RES, [Tempo(0, 120000), Tempo(768, 125000)])
    frets = [FretNote(96 * k, ((k * 3) % 5,) if k % 6 else (0, 2), 72 if k % 8 == 7 else 0, k % 9 == 4, k % 11 == 5) for k in range(400)]
    frets[50] = FretNote(4800, (OPEN,))
    drums = [DrumHit(96 * k, (0, 2, 1, 2)[k % 4], k % 2 == 1) for k in range(400)] + [DrumHit(96 * k, 4, True) for k in range(0, 400, 32)]
    chart = Chart(SongInfo("A Song", "A Band"), tempo, [(0, "A"), (15360, "B")], [
        Track("Expert", "Single", frets, [Phrase(1536, 768)], [(3072, 6143)]), Track("Expert", "Drums", drums, [Phrase(1536, 768)])])
    loud, full = [-20.0, -12.0], tmp_path / "full"
    full.mkdir()
    (full / "notes.chart").write_text(write_chart(reduce_chart(chart, drum_loudness=loud)))
    (full / "report.json").write_text(json.dumps({"sections": {"list": [[0, 0, "A"], [40, 15360, "B"]]}, "drum_section_loudness_db": loud}))
    _, tracks = C.expert_tracks((full / "notes.chart").read_text())
    assert [(t.phrases, t.solos) for t in tracks] == [(t.phrases, t.solos) for t in chart.tracks]
    assert [len(t.notes) for t in tracks] == [400, 413]
    own, again = C.old_rates(full, 60.0), C.old_rates(full, 60.0, reduce=True)
    assert own == again and own["guitar"]["easy"] < own["guitar"]["medium"] < own["guitar"]["hard"] < own["guitar"]["expert"]
    assert own["drums"]["easy"] < own["drums"]["expert"]


# ------------------------------------------------------------------------------------------ the run

def test_the_24_songs_are_read_once(tmp_path, monkeypatch):
    with pytest.raises(InputError, match="--reading 1"):
        C.open_reading("fair24", tmp_path, None, None)
    first = C.open_reading("fair24", tmp_path, 1, None)
    assert C.open_reading("fair24", tmp_path, None, None) == C.open_reading("fair24", tmp_path, 1, None) == first   # goes on
    monkeypatch.setattr(C, "check_code", lambda: "mended")
    with pytest.raises(InputError, match="this would be reading 2"):
        C.open_reading("fair24", tmp_path, 1, None)
    with pytest.raises(InputError, match="needs --because"):
        C.open_reading("fair24", tmp_path, 2, " ")
    again = C.open_reading("fair24", tmp_path, 2, "a bug in the pairs")
    assert again["reading"] == 2 and len(json.loads((tmp_path / "readings.json").read_text())) == 2
    text, _ = C.render("fair24", {}, [first, again], {})
    assert "Reading 2 of these songs, because: a bug in the pairs" in text
    with pytest.raises(InputError, match="holds fair24"):
        C.open_reading("public6", tmp_path, None, None)


def runner(tmp_path, monkeypatch, code=lambda label: 0):
    """main() with the heavy jobs replaced: the labels started, each with its whole command."""
    started = []

    def run(args, **kw):
        label = args[args.index("--only") + 1]
        started.append((label, args, kw["env"]))
        if not code(label):
            entry = json.loads((tmp_path / "out" / "readings.json").read_text())[-1]
            (tmp_path / "out" / label).mkdir(exist_ok=True)
            (tmp_path / "out" / label / "song.json").write_text(json.dumps({**song_result(label), "measure_s": 1.0, **{
                k: entry[k] for k in ("reading", "app", "check")}}))
            (tmp_path / "out" / label / "made.json").write_text(json.dumps({"seconds": {"seed 1": 60}, "work_bytes": 2 ** 29}))
        return subprocess.CompletedProcess(args, code(label))
    monkeypatch.setattr(C.subprocess, "run", run)
    monkeypatch.setenv("SONGCHARTER_ALLIN1_PYTHON", "allin1's python")
    return started, ["run", "--songs", "public6", "--out", str(tmp_path / "out"), "--refs", "r", "--engine", "e", "--jobs", "j", "--old", "o"]


def test_each_song_is_a_heavy_job_of_its_own_and_a_stopped_run_goes_on(tmp_path, monkeypatch, capsys):
    broken = {"creep"}
    started, args = runner(tmp_path, monkeypatch, lambda label: int(label in broken))
    assert C.main(args) == 1 and [s for s, _, _ in started] == C.labels_of("public6")      # one that fails stops no other
    assert "Failed: creep." in capsys.readouterr().out
    for label, command, env in started:
        assert Path(command[0]).name == "heavy.sh" and command.count("--only") == 1 and env["SONGCHARTER_HEAVY_MIN_FREE_GB"] == "8"
    broken.clear()
    assert C.main(args) == 0 and [s for s, _, _ in started[6:]] == ["creep"]               # only what was missing
    text = (tmp_path / "out" / "result.md").read_text()
    assert "**Everything held.**" in text and "6 songs, 6 minutes in the lock" in text
    assert C.main(["report", "--songs", "public6", "--out", str(tmp_path / "out")]) == 0


def test_stop_ends_the_run_after_the_song_it_is_at(tmp_path, monkeypatch, capsys):
    def code(label):
        if label == "creep":
            (tmp_path / "out" / "STOP").touch()
        return 0
    started, args = runner(tmp_path, monkeypatch, code)
    assert C.main(args) == 1 and [s for s, _, _ in started] == ["all_the_small_things", "creep"]
    assert "the same command goes on" in capsys.readouterr().out
    assert C.main(args) == 0 and [s for s, _, _ in started[2:]] == C.labels_of("public6")[2:]


def test_without_allin1_nothing_is_charted(tmp_path, monkeypatch, capsys):
    started, args = runner(tmp_path, monkeypatch)
    monkeypatch.delenv("SONGCHARTER_ALLIN1_PYTHON")
    assert C.main(args) == 2 and not started and "SONGCHARTER_ALLIN1_PYTHON" in capsys.readouterr().err


def test_charts_of_another_app_are_made_again(tmp_path, monkeypatch):
    did = []
    monkeypatch.setattr(C, "make_charts", lambda songs, label, places, say: did.append("charted"))
    monkeypatch.setattr(C, "measure_song", lambda songs, label, places: did.append("measured") or {})
    monkeypatch.setattr(C, "check_disk", lambda folder: None)
    places, entry = C.Places(tmp_path, "e", "j", tmp_path, tmp_path), {"reading": 1, "app": "this one", "check": "c"}
    (tmp_path / "creep").mkdir()
    for app, does in ((None, ["charted", "measured"]), ("another", ["charted", "measured"]), ("this one", ["measured"])):
        if app:
            (tmp_path / "creep" / "made.json").write_text(json.dumps({"app": app}))
        did.clear()
        C.do_song("public6", "creep", places, entry, lambda text: None)
        assert did == does, app
        assert C.finished(tmp_path, "creep", entry) and C.finished(tmp_path, "creep", {**entry, "check": "mended"}) is None


def test_a_full_disk_stops_the_run(tmp_path, monkeypatch, capsys):
    started, args = runner(tmp_path, monkeypatch, lambda label: 2)
    assert C.main(args) == 2 and len(started) == 1 and "stopped at all_the_small_things" in capsys.readouterr().err
    with pytest.raises(C.DiskLow, match="make room"):
        C.check_disk(tmp_path, 1e9)


def test_a_song_that_is_not_in_the_set_is_not_charted(tmp_path, monkeypatch, capsys):
    started, args = runner(tmp_path, monkeypatch)
    assert C.main([*args, "--only", "f01"]) == 2 and not started and "not songs of public6: f01" in capsys.readouterr().err


def test_the_chart_is_the_apps_own_command_and_names_itself():
    args = C.chart_args("f01", Path("in.wav"), Path("o"), Path("w"), ["guitar", "drums"], 2, False)
    said = dict(zip(args[4::2], args[5::2]))
    assert args[:4] == ["-m", "songcharter.cli", "chart", "in.wav"] and said["--engine"] == "fretformer3"
    assert (said["--seed"], said["--instruments"], said["--levels"]) == ("1", "guitar,drums", "all")
    assert "engine check" in said["--title"] and said["--artist"] == "not a real chart"
    with pytest.raises(ToolError, match="scan-chart cannot read"):
        C.onsets({"parseError": "no"}, "guitar")
