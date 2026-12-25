"""`songcharter chart --engine fretformer3` (pipeline.py, "The new engine"): the whole command over test_pipeline's song and
its stand-in separation, drums and sections, with the real module (engines/fretformer3.py) running test_fretformer3's
stand-in engine: a node program that writes the files the real one writes. Decode, assembly, the gate and the readers are
the real ones. Every name and tune is made up."""
import gc
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import weakref
import zipfile
from pathlib import Path

import pytest

import songcharter.pipeline as P
from songcharter import __version__, cache, diagnostics, proc
from songcharter import device as D
from songcharter.assemble import load_config
from songcharter.chart import DrumHit, FretNote, Track
from songcharter.cli import main
from songcharter.engines import fretformer3 as F
from songcharter.errors import InputError
from songcharter.importers import read_song
from songcharter.ui import estimate, feedback
from songcharter.ui import jobs as J
from songcharter.ui.remembered import FIRST_ENGINE
from test_fretformer3 import NODE, Stand
from test_lyrics import TEXT, WORDS, with_lyrics
from test_pipeline import (DURATION, bass_times, codec, default_work, drum_times, guitar_times, kept_codec,  # noqa: F401
                           own_cache, standins, tick, write_song)
from test_pipeline import _write as write

pytestmark = pytest.mark.skipif(NODE is None, reason="needs node")
TESTS = Path(__file__).resolve().parent
TUNE = {"beats": 126, "bpm": [120], "notes": 118}    # the song's own beats, half a second apart from its start
SECRET = "Zebra Quartz"                              # the song's file name, which no record may hold


@pytest.fixture(scope="module")
def flac(tmp_path_factory) -> bytes:
    path = tmp_path_factory.mktemp("flac") / "song.flac"
    write_song(path)
    return path.read_bytes()


@pytest.fixture
def new(tmp_path, monkeypatch, own_cache, flac):                                                           # noqa: F811
    """The new engine's folder with the stand-in in it, as $SONGCHARTER_AUTOCHART, and the song: `new.chart(...)`."""
    return ready(tmp_path, monkeypatch, flac)


def ready(tmp_path, monkeypatch, flac):
    stand = Stand(tmp_path / "it")
    stand.behave(**TUNE)
    monkeypatch.setenv("SONGCHARTER_AUTOCHART", str(stand.root))
    monkeypatch.delenv("SONGCHARTER_HOME", raising=False)
    monkeypatch.setenv("SONGCHARTER_NODE", NODE)
    stand.song = tmp_path / f"{SECRET}.flac"
    stand.song.write_bytes(flac)
    stand.engines, stand.events, stand.said = standins()(), [], []

    def chart(name="Song", engines=None, **options):
        options = {"engine": "fretformer3", "preview": False, "one_audio": True, **options}
        stand.events.clear()
        return P.chart(stand.song, tmp_path / "out" / name, P.Options(**options), engines=engines or stand.engines,
                       log=stand.said.append, sampler=None, events=stand.events.append)
    stand.chart = chart
    return stand


@pytest.fixture(scope="module")
def whole(tmp_path_factory, flac):
    """Guitar, bass and drums on every level, with the preview and the stems: one chart, which the tests below only read."""
    root = tmp_path_factory.mktemp("whole")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SONGCHARTER_CACHE", str(root / "cache"))
        stand = ready(root, mp, flac)
        stand.result = stand.chart(levels=("expert", "hard", "medium", "easy"), preview=True, stems=True, one_audio=False)
        yield stand


def names(calls) -> list[str]:
    return [c[0] for c in calls if c[0] != "threads"]


def json_of(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ a whole chart

def test_the_new_engine_makes_guitar_and_bass_and_the_drums_stay(whole):
    result = whole.result
    assert result.ok, [i for i in result.assembled.issues if i.error]
    song = read_song(result.folder)
    assert {i for i, _ in song.parts} == {"guitar", "bass", "drums"}
    assert all({d for i, d in song.parts if i == part} == {"expert", "hard", "medium", "easy"}
               for part in ("guitar", "bass", "drums"))
    assert [c["part"] for c in whole.calls()] == ["guitar", "bass"]
    assert names(whole.engines.calls) == ["separate", "drums", "sections", "preview"]      # no old guitar, no bass rules
    assert str(result.work / "decode.wav") in json.dumps(whole.calls()[0]["job"])
    assert [e["stages"] for e in whole.events if e["event"] == "plan"] == [
        ["decode", "separate", "drums", "sections", "guitar", "assemble", "stems", "preview"]]
    assert [s.name for s in result.stages] == ["decode", "separate", "drums", "sections", "guitar", "assemble", "stems",
                                               "preview"]


def test_its_beats_are_the_grid_and_its_notes_keep_their_places(whole):
    result = whole.result
    config = json_of(result.work / "assemble.json")
    assert Path(config["beats"]) == result.work / "f3" / "beats.json" and config["beat_hints"] is None
    assert {p["instrument"]: p.get("place") for p in config["parts"]} == {"guitar": "given", "bass": "given",
                                                                         "drums": None}
    assert load_config(result.config).beats is not None
    report = result.assembled.report
    assert "fretformer3" in json.dumps(report["grid"])
    # each note at its beat, half a second apart: the lead-in moves them all by the same
    for part in ("guitar", "bass"):
        times = [n.time for n in read_song(result.folder).parts[(part, "expert")].notes]
        made = [n.time for n in read_song(result.work / "f3" / f"{part}_seed1" / "notes.chart").parts[(part, "expert")].notes]
        assert len(times) > 100 and len(made) == len(times)    # with those before 4.5 s, where the strings are silent
        moved = [a - b for a, b in zip(times, made)]
        assert max(moved) - min(moved) < 0.002, part
    drums = {round(n.time - moved[0], 2) for n in read_song(result.folder).parts[("drums", "expert")].notes}
    assert drums <= {round(t, 2) for t, _, _ in drum_times()} | {round(t + d, 2) for t, _, _ in drum_times()
                                                                 for d in (-0.01, 0.01)}


STRAYS = {"guitar": [1.0, 62.5], "bass": [1.0, 62.5], "drums": [0.1, 63.5]}    # seconds of the song, each part's stem silent


def with_strays():
    """The stand-ins of test_pipeline whose own charts (today's guitar and bass, ADTOF's drums) also have notes at STRAYS,
    before each stem first plays and after it stops."""
    class Strays(standins()):
        def drums(self, mix, drums, out, device):
            run = super().drums(mix, drums, out, device)
            write(run.path, Track("Expert", "Drums", sorted(
                [DrumHit(tick(t), p, c) for t, p, c in drum_times()] + [DrumHit(tick(t), 1) for t in STRAYS["drums"]],
                key=lambda h: h.tick)))
            return run

        def bass(self, mix, bass, out):
            run = super().bass(mix, bass, out)
            write(run.path, strings("DoubleBass", bass_times() + [(t, 0) for t in STRAYS["bass"]]))
            return run

        def guitar(self, *args, **kwargs):
            runs = super().guitar(*args, **kwargs)
            for run in runs:                           # takes 2 and 3 miss a note each, or they would be no other takes
                lost = {"seed_101": 40, "seed_202": 80}.get(run.path.parent.name)
                played = [x for j, x in enumerate(guitar_times()) if j != lost]
                write(run.path, strings("Single", played + [(t, 0) for t in STRAYS["guitar"]]))
            return runs

    def strings(name, notes):
        return Track("Expert", name, [FretNote(tick(t), (lane,)) for t, lane in sorted(notes)])
    return Strays()


@pytest.mark.parametrize("engine, takes", [("fretformer2", 1), ("fretformer2", 3), ("fretformer3", None)])
def test_each_part_is_trimmed_by_its_stem_unless_the_new_engine_wrote_it(new, engine, takes):
    """Each engine's rule on its own part, in one chart. Today's engine, the bass rules and ADTOF lose the notes before their
    stem first plays and after it stops, whichever engine has the strings; the new engine's guitar and bass lose none, are
    counted in report.json, and nobody is warned of them. Today's engine's config has no word for it, with one take or several."""
    result = new.chart(engine=engine, engines=with_strays(), takes=takes)
    assert result.ok
    config, report = json_of(result.work / "assemble.json"), json_of(result.folder / "report.json")
    strings = {"guitar", "bass"} if engine == "fretformer3" else set()
    assert [len(p.get("takes", [])) for p in config["parts"] if p["instrument"] == "guitar"] == [(takes or 1) - 1]
    assert {p["instrument"]: p["trim_silence"] for p in config["parts"] if "trim_silence" in p} == dict.fromkeys(strings, False)
    for part, x in report["parts"].items():
        if part in strings:
            early = [n.time for n in read_song(result.work / "f3" / f"{part}_seed1" / "notes.chart").parts[(part, "expert")].notes]
            assert "trimmed" not in x and x["silent_onsets"]["count"] >= sum(t < 4.2 for t in early) > 5
            assert report["tracks"][part]["expert"]["onsets"] == len(early)
        else:
            assert x["trimmed"]["onsets"]["expert"] == pytest.approx(STRAYS[part], abs=0.15), part
            assert x["silent_onsets"]["count"] == 0
    assert set(report["parts"]) == set(STRAYS)
    assert not [w for w in [*report["warnings"], *result.warnings] if "silent" in w]


def test_the_preview_takes_report_jsons_word_for_it(whole, tmp_path):
    """The strings have notes from 0 s, and their stems play from 4.5 s: no flag, as report.json says who wrote them. The
    same folder with a report that does not say it is flagged as ever."""
    pytest.importorskip("librosa")
    from songcharter import preview
    folder = tmp_path / "Song"
    shutil.copytree(whole.result.folder, folder)
    [stems] = [p.parent for p in whole.result.work.rglob("piano.wav")]

    def silent():
        pv = preview.load(folder, stems={p.stem: p for p in stems.glob("*.wav")})
        return {f.instrument for f in preview.flags(pv) if f.kind == "notes in silence"}
    assert silent() == set()
    report = json_of(folder / "report.json")
    for part in report["config"]["parts"]:
        part["trim_silence"] = True
    (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    assert silent() == {"guitar", "bass"}


def test_the_record_says_what_made_it_and_holds_no_path(whole):
    result = whole.result
    record = json_of(result.folder / "report.json")["pipeline"]
    made = record["fretformer3"]
    assert (made["seed"], made["engine_seed"], made["device"], made["threads"]) == (0, 1, "cpu", F.THREADS)
    assert made["beats_sha256"] == F.sha256(result.work / "f3" / "beats.json")
    assert made["app_commit"] == F.settings()["appCommit"] and set(made["parts"]) == {"guitar", "bass"}
    assert record["takes"] is None and [f["stage"] for f in record["fallbacks"]] == ["device"]   # the stand-ins' "auto"
    assert record["engines"]["guitar"] == record["engines"]["bass"] == {
        "name": "fretformer3", "engine": "stand-in", "install": made["install"][:P.SHORT],
        "commit": made["app_commit"][:P.SHORT]}
    text = json.dumps(record)
    assert "/" not in text.replace("n/a", "") and "\\" not in text and SECRET not in text
    kept = json_of(result.work / "pipeline.json")
    assert kept["options"]["engine"] == "fretformer3" and kept["fretformer3"] == made


def test_nothing_of_the_engine_is_in_the_song_folder(whole):
    result = whole.result
    assert sorted(p.name for p in result.folder.rglob("*")) == [
        "bass.ogg", "drums.ogg", "guitar.ogg", "notes.chart", "report.json", "song.ini", "song.ogg"]
    for path in result.folder.glob("*.*"):
        assert b"stand-in guitar" not in path.read_bytes().lower() or path.name == "report.json"
    assert {p.name for p in (result.work / "f3").iterdir()} == {"guitar_seed1", "bass_seed1", "beats.json"}


def test_its_scratch_is_counted(whole):
    result = whole.result
    inside = [p for p in (result.scratch / "f3").rglob("*") if p.is_file()]
    assert inside and cache.tree_size(result.scratch) > 0      # pipeline.json is written after the count
    assert 0 <= cache.tree_size(result.work) + cache.tree_size(result.scratch) - result.work_bytes < 20_000
    assert "the new engine's scratch folder" in P.summary(result)
    [folder] = (result.scratch / "f3").iterdir()
    assert folder.name.endswith("-cpu3") and len(folder.name) == 8 + len("-cpu3")


def test_the_progress_lines(whole):
    told = [e for e in whole.events if e["event"] == "progress"]
    assert {e["stage"] for e in told} == {"guitar"} and [e["part"] for e in told if e["index"] == 2][0] == "bass"
    shares = [e["share"] for e in told]
    assert shares == sorted(shares) and 0 < shares[0] and shares[-1] <= 1 and all(e["count"] == 2 for e in told)
    for event in whole.events:   # as the page reads it from the job's output
        assert J.parse_line("@@songcharter " + json.dumps(event)) == event
    kinds = [e["event"] for e in whole.events]
    start = next(i for i, e in enumerate(whole.events) if e["event"] == "stage_start" and e["stage"] == "guitar")
    end = next(i for i, e in enumerate(whole.events) if e["event"] == "stage_end" and e["stage"] == "guitar")
    assert start < kinds.index("progress") < end and "take" not in kinds
    est = {"takes": 1, "seconds": DURATION, "device": "cpu", "low_s": 1.0, "high_s": 2.0}
    estimate.remaining(est, whole.events[:end + 1])    # what the page asks for then: no error


def test_who_reads_a_report_reads_this_one(whole, tmp_path):
    """The library, "Chart it differently", the feedback and the diagnostics zip take a report whose `takes` is None."""
    home = tmp_path / "home"
    folder = home / "library" / "0123456789abcdef" / "The Testers - Click Song"
    shutil.copytree(whole.result.folder, folder)
    [listed] = J.library(home, None)
    assert (listed["ok"], listed["guitar"], listed["seed"], listed["version"]) == (True, True, 0, 1)
    assert J.Charted(folder, None).result()["ok"]
    report = J.read_report(folder)
    again = J.parse_options(J.rechart(report))       # by the engine that made it
    assert again.instruments == ("guitar", "bass", "drums") and again.takes is None and again.engine == "fretformer3"
    est = estimate.for_job(DURATION, again, "cpu", None)
    assert (est["takes"], est["new_parts"]) == (0, 2) and listed["engine"] == "fretformer3"
    feedback.change(home, listed["id"], {"add": {"at": "0:20", "part": "guitar", "reasons": ["missing_notes"]}}, 60.0,
                    feedback.notes_id(folder), parts=feedback.chart_parts(report))
    [spot] = feedback.for_diagnostics(home, J.find_chart)["charts"][0]["spots"]
    assert "notes" in spot["around"] and spot["around"]["notes"]
    with zipfile.ZipFile(diagnostics.bundle(home, tmp_path / "it.zip")) as z:
        inside = {n: z.read(n).decode("utf-8", "replace") for n in z.namelist()}
    assert not any(n.endswith((".chart", ".onnx", ".bin", "beats.json")) for n in inside)
    [text] = [x for n, x in inside.items() if n.endswith("feedback.json")]
    assert '"fretformer3"' in text and SECRET not in text and str(whole.result.work) not in text


def test_an_old_work_folder_goes_with_its_scratch(new):
    """cache.prune counts and deletes the engine's files as it does the others."""
    result = new.chart(instruments=("bass",))
    size = cache.tree_size(result.work) + cache.tree_size(result.scratch)
    report = cache.prune(cache.cache_root(), 0, now=time.time() + 30 * 86400)
    assert report["bytes_before"] == size and [d["bytes"] for d in report["deleted"]] == [size]
    assert not result.work.exists() and not result.scratch.exists()


# ------------------------------------------------------------------------------------------------ which parts

@pytest.mark.parametrize("instruments, ran, stage, old", [
    (("guitar",), ["guitar"], "guitar", []), (("bass",), ["bass"], "bass", []),
    (("drums",), [], None, ["drums"]), (("bass", "drums"), ["bass"], "bass", ["drums"])])
def test_which_engine_runs_and_whose_beats(new, monkeypatch, instruments, ran, stage, old):
    if not ran:   # no part of the new engine's: today's path, and nobody asks for its files
        monkeypatch.setenv("SONGCHARTER_AUTOCHART", str(new.root / "nowhere"))
    result = new.chart(instruments=instruments)
    assert result.ok and [c["part"] for c in new.calls()] == ran
    assert {i for i, _ in read_song(result.folder).parts} == set(instruments)
    assert names(new.engines.calls) == ["separate", *old, "sections"]
    config, record = json_of(result.work / "assemble.json"), json_of(result.work / "pipeline.json")
    assert ("beats" in config) == bool(ran) and ("fretformer3" in record) == bool(ran)
    assert [s.name for s in result.stages] == ["decode", "separate", *old, "sections", *([stage] if stage else []),
                                               "assemble"]
    if not ran:
        assert result.engine == "fretformer2" and not (result.work / "f3").exists()


def test_a_second_run_is_answered_from_the_kept_files(new):
    first = new.chart()
    again = new.chart("Again")
    assert len(new.calls()) == 2 and [s.cached for s in again.stages if s.name == "guitar"] == [True]
    assert (first.folder / "notes.chart").read_bytes() == (again.folder / "notes.chart").read_bytes()
    assert not any(e["event"] == "progress" for e in new.events)


def test_one_part_made_again_is_not_a_cached_stage(new):
    """Golden runs trust the stage's word that the engine did not run (eval/golden.py, `_ran`)."""
    first = new.chart(instruments=("guitar", "bass"))
    (first.work / "f3" / "bass_seed1" / "take.json").unlink()
    again = new.chart("Again", instruments=("guitar", "bass"))
    assert [c["part"] for c in new.calls()] == ["guitar", "bass", "bass"]
    assert [s.cached for s in again.stages if s.name == "guitar"] == [False]
    assert [s["cached"] for s in json_of(again.work / "pipeline.json")["stages"] if s["stage"] == "guitar"] == [False]


def test_a_work_folder_of_the_persons_own_holds_the_engines_scratch(new, tmp_path):
    """--work, as the golden runs give it: the scratch goes inside it, nothing beside the song, and a second run is fed."""
    work, beside = tmp_path / "mine", sorted(new.song.parent.iterdir())
    first = new.chart(work=work, instruments=("guitar", "bass"))
    [folder] = (work / "f3" / "work" / "f3").iterdir()
    assert first.ok and first.scratch is None and folder.name.endswith("-cpu3") and list(folder.rglob("*"))
    assert all(c["job"]["cacheDir"] == str(folder) for c in new.calls())
    assert set(new.song.parent.iterdir()) - set(beside) <= {work, tmp_path / "out", cache.cache_root()}
    again = new.chart("Again", work=work, instruments=("guitar", "bass"))
    assert len(new.calls()) == 2 and [s.cached for s in again.stages if s.name == "guitar"] == [True]
    assert (first.folder / "notes.chart").read_bytes() == (again.folder / "notes.chart").read_bytes()


def test_the_lyrics_are_in_a_chart_of_the_new_engine(new):
    """Aligned as with today's engine, and in the chart alone: no word in the records or among the engine's files."""
    engines = with_lyrics()()
    result = new.chart(engines=engines, instruments=("bass",), lyrics=TEXT)
    assert result.ok and names(engines.calls) == ["separate", "sections", "lyrics"]
    assert len(re.findall(r'E "lyric ', (result.folder / "notes.chart").read_text(encoding="utf-8"))) >= len(WORDS)
    assert result.lyrics["added"] and json_of(result.work / "pipeline.json")["lyrics"]["added"]
    said = json.dumps([new.calls(), new.events, new.said])
    texts = [p for top in (result.folder, result.work, result.scratch) for p in top.rglob("*")
             if p.is_file() and p.name != "notes.chart" and p.suffix in (".json", ".log", ".ini")]
    said += "".join(p.read_text(encoding="utf-8") for p in texts)
    assert texts and not [w for w in WORDS if re.search(rf"\b{re.escape(w)}\b", said)]


def test_the_songs_arrays_are_let_go_before_the_engine_runs(new, monkeypatch):
    """The engine needs the memory, about 1.5 GB of them on a song of 10 minutes."""
    read, held = [], []
    real = P._reload

    def reload(*a):
        mix, stems = real(*a)
        read.extend(weakref.ref(y) for y in (mix, *stems.values()))
        return mix, stems
    monkeypatch.setattr(P, "_reload", reload)

    class Counts(standins()):
        def fretformer3(self, *a, **k):
            gc.collect()
            held.append(sum(r() is not None for r in read))
            return super().fretformer3(*a, **k)
    engines = Counts()
    assert new.chart(engines=engines, instruments=("bass",)).ok
    assert len(read) == 7 and engines.alive == [0] and held == [0]


def test_a_seed_is_one_other_chart(new):
    first, other = new.chart(), new.chart("Other", seed=3)
    assert [c["job"]["generation"]["resolved"]["seed"] for c in new.calls()] == [1, 1, 4, 4]
    assert (first.folder / "notes.chart").read_bytes() != (other.folder / "notes.chart").read_bytes()
    record = json_of(other.folder / "report.json")["pipeline"]
    assert record["seed"] == 3 and record["fretformer3"]["engine_seed"] == 4
    assert new.calls()[2]["job"]["demucsWorkspace"] == new.calls()[0]["job"]["demucsWorkspace"]   # its stems, once


def test_on_a_graphics_card_the_engine_stays_on_the_processor(new):
    """No fallback: it is where the engine runs. Its stage does not ask torch for a peak that is another stage's."""
    engines = standins(auto="cuda")()
    engines.gpu_calls.clear()
    result = new.chart(engines=engines, instruments=("guitar",))
    record = json_of(result.folder / "report.json")["pipeline"]
    assert record["device"]["chosen"] == "cuda" and record["fretformer3"]["device"] == "cpu" and record["fallbacks"] == []
    [stage] = [s for s in json_of(result.work / "pipeline.json")["stages"] if s["stage"] == "guitar"]
    assert "torch_peak_vram_mb" not in stage


# ------------------------------------------------------------------------------------------------ parts without notes

def asked_again(result, parts, solos):
    """"Chart it differently" of this chart: the engine from 0.5 is asked for every part and the solos asked for (`solos`:
    without the record of them, by a chart from before it), the same one for `parts`, the ones it has."""
    report = J.read_report(result.folder)
    older = {**report, "pipeline": {k: v for k, v in report["pipeline"].items() if k != "asked"}}
    for rec, wanted in ((report, "off"), (older, solos)):
        there = J.rechart(rec, "fretformer2")
        assert there["instruments"] == list(report["pipeline"]["asked"]["instruments"]) and "engine" not in there
        assert there.get("solos", "labels") == wanted
        assert J.rechart(rec, "fretformer3")["instruments"] == J.rechart(rec)["instruments"] == parts


def test_a_part_without_notes_is_left_out_and_the_other_goes_on(new):
    new.behave(**TUNE, bass={"empty": True})
    result = new.chart(instruments=("guitar", "bass"), solos="off")
    assert result.ok and {i for i, _ in read_song(result.folder).parts} == {"guitar"}
    assert any("bass" in w and "left out" in w for w in result.warnings)
    asked_again(result, ["guitar"], "off")


def test_no_guitar_and_no_bass_leaves_the_drums(new):
    new.behave(**TUNE, empty=True)
    result = new.chart(solos="off")
    assert result.ok and {i for i, _ in read_song(result.folder).parts} == {"drums"}
    said = "The new engine found no guitar and no bass notes in this song, so only the drums are charted."
    assert said in result.warnings
    asked_again(result, ["drums"], "labels")


def test_the_library_knows_what_the_songs_other_versions_were_asked_for(new):
    """Two versions of a song by the real pipeline, in the library's folders. The engine from 0.5 heard no bass, and version
    2 was asked for the parts version 1 had, as 0.5.1 did it and recorded it (without `song` and `asked`: its report's own
    fields): the bass is missing from both. Then each engine left the drums alone: neither can try the other's (breaks: the
    earlier version not looked at; an engine's try in another version not counted)."""
    def library(second, *versions):
        home = new.song.parent / "out" / second
        for n, options in enumerate(versions, 1):
            engines = standins(empty=options.pop("empty", ()))()
            new.chart(f"{second}/library/{'a' * 16}/{f'v{n}/' if n > 1 else ''}Song", engines=engines, **options)
        return home, lambda: {c["version"]: c for c in J.library(home, None)}

    old = {"engine": "fretformer2", "solos": "off"}
    home, rows = library("old", {**old, "empty": ("bass",)}, {**old, "instruments": ("guitar", "drums"), "seed": 1})
    for folder in J.chart_folders(home):
        report = J.read_report(folder)
        for later in ("song", "asked"):
            del report["pipeline"][later]
        assert sorted(report["pipeline"]) == ["device", "engines", "fallbacks", "seed", "takes", "threads"]
        (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    assert {n: (c["parts"], c["silent"]) for n, c in rows().items()} == {1: (["guitar"], ["bass"]), 2: (["guitar"], ["bass"])}
    new.behave(**TUNE, empty=True)
    _, rows = library("both", {"solos": "off"}, {**old, "empty": ("guitar", "bass"), "seed": 2})   # seed 1's take is cached
    both = ["fretformer2", "fretformer3"]
    assert {n: (c["parts"], c["heard_none"]) for n, c in rows().items()} == {
        n: ([], {"guitar": both, "bass": both}) for n in (1, 2)}
    assert [J.offered_engines(c, True) for c in rows().values()] == [[], []]


def test_the_same_engines_next_version_keeps_what_was_asked_for(new, monkeypatch):
    """The page's options for "New" again on a chart in which it heard no guitar, through the real command line: the bass
    alone is charted, and the new chart's record has the guitar, with its solos, as the first one's did, so the
    engine from 0.5 gets both from there too (breaks: the part gone from version 2's record; charted again; solos "stems"
    refused, as no guitar is charted)."""
    new.behave(**TUNE, guitar={"empty": True})
    first = J.read_report(new.chart(instruments=("guitar", "bass"), solos="stems").folder)
    options = J.parse_options({**J.rechart(first, "fretformer3"), "seed": 1})
    assert (options.instruments, options.unheard, options.solos) == (("bass",), ("guitar",), "stems")
    out = new.song.parent / "Second"
    monkeypatch.setattr(P, "Engines", standins())
    assert main(J.chart_command(new.song, out, options, None)[3:]) == 0
    second = J.read_report(out)
    assert [p["instrument"] for p in second["config"]["parts"]] == ["bass"] and second["config"]["solos"] == "off"
    assert second["pipeline"]["asked"] == first["pipeline"]["asked"] == {"instruments": ["guitar", "bass"], "solos": "stems"}
    there = J.rechart(second, "fretformer2")
    assert (there["instruments"], there["solos"]) == (["guitar", "bass"], "stems") and "unheard" not in there
    with pytest.raises(InputError, match="not charted now"):
        P.Options(instruments=("bass",), unheard=("bass",)).check()


@pytest.mark.parametrize("instruments, words", [("guitar,bass", "no guitar and no bass notes"),
                                                ("bass", "no bass notes")])
def test_no_notes_at_all_has_its_own_sentence(new, monkeypatch, capsys, tmp_path, instruments, words):
    new.behave(**TUNE, empty=True)
    monkeypatch.setattr(P, "Engines", standins())
    assert run(new, tmp_path, "--instruments", instruments) == 2
    said = last(capsys)
    assert said == (f"songcharter: error: The new engine found {words} in this song, so there is nothing to chart. Add "
                    "--engine fretformer2 and chart it again.")
    assert run(new, tmp_path, "--instruments", instruments, "--events") == 2
    [error] = [e for e in map(J.parse_line, capsys.readouterr().err.splitlines()) if e and e["event"] == "error"]
    assert error["kind"] == "song"   # not the machine's: it does not stop the list


# ------------------------------------------------------------------------------------------------ what a person reads

def run(new, tmp_path, *more) -> int:
    return main(["chart", str(new.song), "--out", str(tmp_path / "Out"), "--engine", "fretformer3", "--no-preview",
                 "--one-audio", *more])


def last(capsys) -> str:
    err = capsys.readouterr().err
    assert "Traceback" not in err
    return next(line for line in err.splitlines() if line.startswith("songcharter: error:"))


FAILS = {
    "no beat": ({"beats": 0, "error": "No beat was found"}, "song", "found no beat", True),
    "failed": ({**TUNE, "error": "it broke", "failedStage": "transcription"}, "tool", "failed while it made the guitar",
               True),
    "stopped": ({**TUNE, "kill": "SIGKILL"}, "tool", "ran out of memory", False),
    "disk": ({**TUNE, "error": "ENOSPC: no space left"}, "tool", "The disk is full", False)}


@pytest.mark.parametrize("how, kind, words, other", FAILS.values(), ids=FAILS)
def test_a_failure_reads_as_the_module_words_it(new, monkeypatch, capsys, tmp_path, how, kind, words, other):
    """On the command line with the option that makes the choice, in the page's job with the page's words for it. No
    traceback, exit 2, and no song folder."""
    new.behave(**how)
    monkeypatch.setattr(P, "Engines", standins())
    assert run(new, tmp_path) == 2
    said = last(capsys)
    assert words in said and ("--engine fretformer2" in said) == other and "The one from 0.5" not in said
    assert run(new, tmp_path, "--events") == 2
    out = capsys.readouterr()
    [error] = [e for e in map(J.parse_line, (out.out + out.err).splitlines()) if e and e["event"] == "error"]
    assert error["kind"] == kind and words in error["message"]
    assert ('Choose "The one from 0.5"' in error["message"]) == other and "--engine" not in error["message"]
    assert "Traceback" not in out.err and not (tmp_path / "Out").exists()


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
def test_a_disk_that_stays_full_says_so(new, monkeypatch, capsys, tmp_path):
    """The run's record cannot be written either, onto the same disk: the module's words still reach the person, and no
    empty record is left."""
    new.behave(**FAILS["disk"][0])
    monkeypatch.setattr(P, "Engines", standins())
    work = tmp_path / "work"
    work.mkdir()
    (work / "pipeline.json").symlink_to("/dev/full")
    assert run(new, tmp_path, "--work", str(work)) == 2
    err = capsys.readouterr().err
    assert ("songcharter: error: The disk is full, so the new engine could not finish the guitar. Free some space and chart "
            "the song again.") in err
    assert "record of this run could not be saved" in err and "Traceback" not in err
    assert not (work / "pipeline.json").is_symlink() and not (work / "pipeline.json").exists()


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
@pytest.mark.parametrize("engine", P.ENGINES)
def test_a_finished_chart_stands_without_its_record(new, tmp_path, engine):
    work = tmp_path / "work"
    work.mkdir()
    (work / "pipeline.json").symlink_to("/dev/full")
    result = new.chart(engine=engine, work=work, instruments=("guitar",))
    assert result.ok and read_song(result.folder).parts and not (work / "pipeline.json").is_symlink()
    assert [w for w in result.warnings if "record of this run could not be saved" in w] == result.warnings[-1:]


def test_for_terminal_leaves_other_words_alone():
    assert F.for_terminal("Free some space and chart the song again.") == "Free some space and chart the song again."
    assert F.for_terminal('To chart now, choose "The one from 0.5".') == "To chart now, add --engine fretformer2."


# ------------------------------------------------------------------------------------------------ files that are not there

def _file_gone(new, home, monkeypatch):
    (new.root / "models3/f3-bass-1" / Path(F.needed(("bass",))[-1]).name).unlink()


def _cut_short(new, home, monkeypatch):
    (new.root / "src3/engine/manifest.json").write_bytes(b"")


def _node_gone(new, home, monkeypatch):
    monkeypatch.setenv("SONGCHARTER_NODE", str(home / "gone" / "node"))


def _runtime(**says):
    def state(new, home, monkeypatch):
        (home / "runtime").mkdir(parents=True)
        (home / "runtime" / "runtime.json").write_text(json.dumps({"songcharter": __version__, "autochart": str(new.root),
                                                                   **says}))
        monkeypatch.setenv("SONGCHARTER_HOME", str(home))
    return state


NOT_READY = {
    "a file gone": (_file_gone, "1 of its files is missing"),
    "a list cut short": (_cut_short, "1 of its files is missing or damaged"),
    "node gone": (_node_gone, "1 of its files is missing"),
    "the install says so": (_runtime(engine3={"ready": False, "missing": ["a", "b"]}), "2 of its files are missing"),
    "it says so and cannot say what": (_runtime(engine3={"ready": False}), "some of its files are missing"),
    "an update that stopped": (_runtime(songcharter="0.0.1", engine3={"ready": True}), "some of its files are missing")}


@pytest.mark.parametrize("state, words", NOT_READY.values(), ids=NOT_READY)
def test_a_new_engine_that_is_not_whole_stops_before_anything_runs(new, monkeypatch, capsys, tmp_path, state, words):
    state(new, tmp_path / "home", monkeypatch)
    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    assert run(new, tmp_path) == 2
    said = last(capsys)
    assert words in said and "paste the install line again" in said and "add --engine fretformer2" in said   # both ways on
    assert names(engines.calls) == [] and new.calls() == []
    assert not list(cache.cache_root().rglob("decode.wav")) and not (tmp_path / "Out").exists()


@pytest.mark.parametrize("state", [_runtime(engine3={"ready": True}), _runtime(),
                                   _runtime(autochart="/another/engine", engine3={"ready": False})],
                         ids=["ready", "a runtime.json from before", "a folder of the person's own"])
def test_an_install_that_is_ready_or_not_this_one_goes_by_the_files(new, monkeypatch, tmp_path, state):
    state(new, tmp_path / "home", monkeypatch)
    assert F.ready(("guitar", "bass")).root == new.root.resolve()


def test_doctor_looks_at_the_files_and_not_only_the_chart_command(new, monkeypatch, capsys, tmp_path):
    """`songcharter doctor` on real files: ready while they are all there, and with one gone the same words that stop
    `songcharter chart` (break: "ready" whatever is there)."""
    monkeypatch.setattr(D, "components", lambda full=True, models=True: {})   # the other engines are not what is asked

    def says() -> str:
        main(["doctor", "--quick"])
        [line] = [x for x in capsys.readouterr().out.splitlines() if x.startswith("the new engine:")]
        return line
    assert says() == "the new engine: ready, guitar and bass on the CPU"
    _file_gone(new, tmp_path / "home", monkeypatch)
    said = says()
    assert "not whole here, so the page charts with the one from 0.5" in said and "1 of its files is missing" in said


def test_what_the_new_engine_does_not_need_is_not_asked_for(monkeypatch):
    """Not today's engine and not librosa for the bass; both still asked for with today's."""
    def none():
        raise FileNotFoundError("no engine")
    monkeypatch.setattr(P, "_has", lambda name: name != "librosa")
    monkeypatch.setattr("songcharter.engines.autochart.find_install", none)
    say = {e: " ".join(P.Engines().missing(P.Options(engine=e, device="cpu"))) for e in P.ENGINES}
    assert "no engine" in say["fretformer2"] and "the bass engine needs librosa" in say["fretformer2"]
    assert "no engine" not in say["fretformer3"] and "the bass engine needs librosa" not in say["fretformer3"]


# ------------------------------------------------------------------------------------------------ the options

def test_takes_with_the_new_engine_are_refused_when_typed(new, monkeypatch, capsys, tmp_path):
    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    assert run(new, tmp_path, "--takes", "4") == 2
    assert "the new engine makes one chart of the guitar" in last(capsys) and engines.calls == []
    P.Options(engine="fretformer3", takes=1).check()
    P.Options(engine="fretformer2", takes=4).check()
    with pytest.raises(InputError, match="engine is fretformer2 or fretformer3"):
        P.Options(engine="fretformer4").check()


def test_the_command_line_names_both_words(capsys):
    with pytest.raises(SystemExit):
        main(["chart", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--engine {fretformer2,fretformer3}" in text
    # nothing on it gives a tempo or a first beat, which the new engine's own beats would not go with
    assert "--bpm" not in text and "--beat" not in text and "--tempo" not in text


def test_the_new_engine_charts_unless_the_other_word_is_typed(new, monkeypatch, tmp_path):
    """`songcharter chart` with nothing chosen charts with the new engine, the form's first too (remembered.FIRST_ENGINE);
    the one from 0.5 only when its word is typed (break: the command line's default left at the old engine)."""
    asked = []

    def chart(song, out, options, events=None):
        asked.append(options.engine)
        raise InputError("enough")
    monkeypatch.setattr(P, "chart", chart)
    args = ["chart", str(new.song), "--out", str(tmp_path / "Out")]
    assert [main(args), main([*args, "--engine", "fretformer3"]), main([*args, "--engine", "fretformer2"])] == [2, 2, 2]
    assert asked == ["fretformer3", "fretformer3", "fretformer2"] and FIRST_ENGINE == "fretformer3"


@pytest.mark.parametrize("state, words", NOT_READY.values(), ids=NOT_READY)
def test_nothing_chosen_and_a_file_gone_never_leads_to_the_other_engine(new, monkeypatch, capsys, tmp_path, state, words):
    """The default engine is not whole and nobody typed one: the command stops before anything runs, with both ways on,
    and no chart is made (break: the old engine charting in its place, with no word). The drums alone need neither."""
    state(new, tmp_path / "home", monkeypatch)
    engines = standins()
    monkeypatch.setattr(P, "Engines", engines)
    args = ["chart", str(new.song), "--out", str(tmp_path / "Out"), "--no-preview", "--one-audio"]
    assert main(args) == 2
    said = last(capsys)
    assert words in said and "paste the install line again" in said and "add --engine fretformer2" in said
    assert names(engines.calls) == [] and not (tmp_path / "Out").exists()
    assert main([*args, "--instruments", "drums"]) == 0
    assert "guitar and bass by" not in capsys.readouterr().out


def test_a_finished_chart_says_who_made_it(new, monkeypatch, capsys, tmp_path):
    """The command's last lines name the engine, whichever it was and whoever chose it (break: a chart nobody is named
    for, which its reader takes for the other engine's)."""
    monkeypatch.setattr(P, "Engines", standins())
    args = ["chart", str(new.song), "--no-preview", "--one-audio"]
    for n, (more, words) in enumerate((([], "guitar and bass by: the new engine (fretformer3)"),
                                       (["--engine", "fretformer2"], "guitar and bass by: the engine from 0.5 (fretformer2)"))):
        assert main([*args, "--out", str(tmp_path / f"Out{n}"), *more]) == 0
        said = capsys.readouterr()
        assert words in said.out + said.err


def test_the_page_drops_a_number_of_takes_that_the_engine_has_not():
    """From an old chart or an old queue, whose form had it; and what was kept before there were two engines is as it was."""
    assert J.parse_options({"engine": "fretformer3", "takes": 4}).takes is None
    assert J.parse_options({"takes": 4}).takes == 4
    old = J.parse_options({"instruments": ["guitar"], "takes": 4, "seed": 2})
    assert old.engine == "fretformer2" and "engine" not in old.as_dict()
    command = J.chart_command(Path("a.flac"), Path("out"), old, None)
    assert "--takes=4" in command and "--engine=fretformer2" in command   # named: left out, it is the new one's
    new = J.parse_options({"engine": "fretformer3", "takes": 4, "seed": 2})
    command = J.chart_command(Path("a.flac"), Path("out"), new, None)
    assert "--engine=fretformer3" in command and "--seed=2" in command and not any("--takes" in c for c in command)
    assert J.parse_options({k: v for k, v in new.as_dict().items() if v is not None and k in J.OPTION_KEYS
                            and k not in ("lyrics", "album_art", "background")}) == new        # the queue keeps it
    with pytest.raises(InputError):
        J.parse_options({"engine": "another"})


# ------------------------------------------------------------------------------------------------ the share

def heard(*steps, count=2):
    told = []
    progress = P._Progress("guitar", told.append, lambda line: None)
    for step in steps:
        progress.part(*step) if len(step) == 3 and isinstance(step[0], int) else progress.heard(*step)
    return [e["share"] for e in told]


def test_the_share_never_goes_back():
    both = heard((1, 2, "guitar"), ("guitar", "demucs", 0.5), ("guitar", "demucs", 0.2), ("guitar", "demucs", None),
                 ("guitar", "demucs", 1.0), ("guitar", "timing", 0.0), ("guitar", "timing", 1.0),
                 ("guitar", "transcription", 1.0), (2, 2, "bass"), ("bass", "demucs", 1.0), ("bass", "timing", 1.0),
                 ("bass", "transcription", 0.5), ("bass", "transcription", 1.0))
    assert both == sorted(both) and both[0] > 0 and both[-1] == 1.0
    assert both[-2] < 1.0 and max(both) <= 1.0
    one = heard((2, 2, "bass"), ("bass", "demucs", 1.0), ("bass", "transcription", 1.0))    # the guitar was kept
    assert one == sorted(one) and one[-1] == 1.0
    again = heard((2, 2, "bass"), ("bass", "transcription", 1.0), (1, 2, "guitar"), ("guitar", "demucs", 0.1),
                  ("guitar", "transcription", 1.0))                                         # a kept part made again
    assert again == sorted(again) and max(again) <= 1.0


# ------------------------------------------------------------------------------------------------ stopped in the middle

CHILD = """
import sys
sys.path.insert(0, sys.argv[1])
import songcharter.pipeline as P
import test_pipeline as T
from songcharter.cli import main
P.Engines = T.standins()
sys.exit(main(sys.argv[2:]))
"""


def engine_pid(new, n=1, timeout=90.0) -> int:
    deadline = time.monotonic() + timeout
    while len(new.calls()) < n:
        assert time.monotonic() < deadline, "the engine did not start"
        time.sleep(0.05)
    return new.calls()[n - 1]["pid"]


def gone(pid: int, timeout=10.0) -> bool:
    deadline = time.monotonic() + timeout
    while proc.alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not proc.alive(pid)


def clean_after(new, tmp_path):
    """The next run: a whole chart, its engine run from the start."""
    new.behave(**TUNE)
    before = len(new.calls())
    result = new.chart("After", instruments=("guitar", "bass"))
    assert result.ok and [c["part"] for c in new.calls()[before:]] == ["guitar", "bass"]
    assert not list((result.scratch / "f3").glob("*/jobs/*"))


@pytest.mark.parametrize("sign", [signal.SIGINT, signal.SIGTERM], ids=["Ctrl+C", "the page's cancel"])
def test_stopping_the_chart_stops_the_engine(new, tmp_path, sign):
    """A signal to the whole group, as a terminal's Ctrl+C and the page's cancel (proc.Tree) send it."""
    new.behave(**TUNE, hang=True)
    child = tmp_path / "child.py"
    child.write_text(CHILD)
    p = subprocess.Popen([sys.executable, str(child), str(TESTS), "chart", str(new.song), "--out", str(tmp_path / "Out"),
                          "--engine", "fretformer3", "--no-preview", "--one-audio", "--instruments", "guitar,bass"],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                         env={**os.environ, "PYTHONPATH": str(TESTS.parent)})
    try:
        pid = engine_pid(new)
        os.killpg(p.pid, sign)
        err = p.communicate(timeout=30)[1].decode()
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
    assert gone(pid) and not proc.group_alive(p.pid) and not (tmp_path / "Out").exists()
    if sign == signal.SIGINT:
        assert p.returncode == 130 and "songcharter: interrupted" in err and "Traceback" not in err
    clean_after(new, tmp_path)


def page_job(new, tmp_path, **options):
    """A job of the page's own (its command, its process, its events), with the stand-ins in the child: (jobs, job)."""
    child = tmp_path / "child.py"
    child.write_text(CHILD)

    def command(*a):
        cmd = J.chart_command(*a)
        return [cmd[0], str(child), str(TESTS), *cmd[3:]]
    home = tmp_path / "home"
    song = home / "uploads" / "0123456789abcdef" / "song.flac"
    song.parent.mkdir(parents=True)
    song.write_bytes(new.song.read_bytes())
    jobs = J.Jobs(home, command=command, env={**os.environ, "PYTHONPATH": str(TESTS.parent)})
    return jobs, jobs.start({"id": "0123456789abcdef", "name": "song.flac", "metadata": {}, "path": str(song)},
                            {"engine": "fretformer3", "takes": 4, "instruments": ["guitar"], "preview": False, **options})


def test_cancel_in_the_page_stops_the_engine(new, tmp_path):
    new.behave(**TUNE, hang=True)
    jobs, job = page_job(new, tmp_path)
    pid = engine_pid(new)
    jobs.cancel(job.id)
    assert job.wait_end(30) and job.state == "cancelled" and gone(pid)
    assert any(e["event"] == "stage_start" and e["stage"] == "guitar" for e in job.events)


def test_a_failed_job_in_the_page_says_what_the_module_says(new, tmp_path):
    new.behave(beats=0, error="No beat was found")
    _, job = page_job(new, tmp_path)
    assert job.wait_end(120) and job.state == "failed"
    [error] = [e for e in job.events if e["event"] == "error"]
    assert error["kind"] == "song" and error["message"] == str(F.NoBeatFound())
