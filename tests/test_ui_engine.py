"""The page's choice between the two engines for guitar and bass, "New" and "The one from 0.5" (DESIGN.md 4.5): what the
server offers and why not, where a chart by the other engine goes, "Chart it differently" and Try again with either, the
0.5.1 state folder read as it is, and the page itself in a real browser (tests/test_ui_browser.py's). The charts are a
stand-in program's; no engine runs. Made-up names only."""
import json
import re
import shutil
import sys
import time
from pathlib import Path

import pytest

from songcharter import __version__, runtime
from songcharter.cli import _error_kind
from songcharter.engines import fretformer3 as F
from songcharter.ui import estimate, feedback, remembered
from songcharter.ui import jobs as J
from songcharter.ui import server as S

sys.path.insert(0, str(Path(__file__).parent))
from test_ui_feedback import (A, B, C, DRUMS, FIRST, V1, V2, by_id, chart, get, lib, post, report, song_upload,  # noqa: E402,F401
                              wait_idle)
from test_ui_browser import browser, library, made, page  # noqa: E402,F401

OLD, NEW = remembered.ENGINES
CREDIT = re.compile(r'<a class="credit" href="https://github\.com/dvar0/autochart" target="_blank" rel="noopener">'
                    r"Built with Autochart</a>")
# the stand-in chart: a song folder whose report says which engine made it, as pipeline.folder_record does. Beside
# the program, a file "fail" holds the words it fails with (a file "kind" the error's kind, else "input"), and it waits while a file "hold" is there
CHART = r'''
import json, os, sys, time
out = sys.argv[1]
args = dict(a[2:].split("=", 1) for a in sys.argv[2:] if a.startswith("--") and "=" in a)
def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n"); sys.stderr.flush()
ev(event="plan", stages=["guitar"])
fail, hold, kind = (os.path.join(os.path.dirname(sys.argv[0]), n) for n in ("fail", "hold", "kind"))
while os.path.exists(hold):
    time.sleep(0.02)
if os.path.exists(fail):
    ev(event="error", kind=open(kind).read() if os.path.exists(kind) else "input", exit=2, message=open(fail).read())
    sys.exit(2)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "notes.chart"), "w").write("[Song]\n{\n}\n// " + json.dumps(args) + "\n")
open(os.path.join(out, "song.ini"), "w").write("[song]\nname = First Song\nartist = Made-Up Band\ncharter = songcharter\n")
new = {"fretformer3": {"version": "made-up-3"}} if args.get("engine") == "fretformer3" else {}
asked = [i for i in ("guitar", "bass", "drums") if i in args["instruments"].split(",") + args.get("unheard", "").split(",")]
json.dump({"gate": {"ok": True}, "config": {"parts": [{"instrument": p} for p in args["instruments"].split(",")],
           "levels": ["expert"], "metadata": {"name": "First Song", "artist": "Made-Up Band"}},
           "audio": {"duration": 200.0}, "lead_in": {"pad_seconds": 2.5},
           "pipeline": {"seed": int(args.get("seed", "0")), "asked": {"instruments": asked, "solos": args.get("solos")}, **new}}, open(os.path.join(out, "report.json"), "w"))
ev(event="result", ok=True, exit=0, folder=out, work="/w", preview=None, summary="gate: OK")
'''


def new_report(**kw) -> dict:
    rec = report(**kw)
    rec["pipeline"] = {**rec["pipeline"], "takes": None, NEW: {"version": "made-up-3"}}
    return rec


def whole(monkeypatch, yes: bool = True) -> None:
    """The new engine is whole on this PC, or not."""
    def ready(parts=("guitar", "bass")):
        if not yes:
            raise F.EngineError("missing", "made up")
    monkeypatch.setattr(F, "ready", ready)


@pytest.fixture
def two(lib, monkeypatch):                                                                                 # noqa: F811
    """`lib` (First Song by the old engine as versions 1 and 2, a drums-only chart), its charts made by CHART, and the
    new engine whole."""
    whole(monkeypatch)
    (lib.tmp / "chart.py").write_text(CHART, encoding="utf-8")
    return lib


def send(ctx, engine=None, upload=A, **options):
    """A song sent from the form: (status, answer, its entry's options)."""
    options = {"instruments": ["guitar", "bass", "drums"], **({"engine": engine} if engine else {}), **options}
    status, answer = post(ctx, "/api/jobs", {"upload": upload, "options": options})
    entry = next((e for e in ctx.app.queue.snapshot_entries() if status == 202 and e["id"] == answer["entry"]), None)
    return status, answer, entry and entry["options"]


def told(cmd) -> str:
    """The engine a chart's command line names: always one, and only once."""
    [engine] = [a[len("--engine="):] for a in cmd if a.startswith("--engine")]
    return engine


def out_of(cmd) -> str:
    return next(a for a in cmd if a.startswith("--out="))[6:]


def engines(home: Path, upload: str = A) -> dict:
    """The song's charts: {version: the engine that made it}."""
    return {seed + 1: engine for seed, engine, _ in J.charts_of(home, upload)}


# ------------------------------------------------------------------------------------------------ what is offered

def test_a_pc_without_the_new_engine_says_what_to_do(tmp_path, monkeypatch):
    """The upload's `choices` say why "New" cannot be chosen and the one thing to do: the install's own words, which
    doctor shows too, when it wrote some (a download cut off, a full disk, a file its publisher took down, where there is
    nothing to do), else to paste the install line again; the remembered engine then is the old one (breaks: the page
    asking for the install line where the install says there is nothing to do; "New" offered without its files)."""
    home = tmp_path / "home"
    (home / "runtime").mkdir(parents=True)
    path = home / "runtime" / "runtime.json"
    app = S.App(home, report=lambda: {"device": {"chosen": "cpu"}, "guitar_device": "cpu"})
    remembered.keep(home, {"engine": NEW})
    whole(monkeypatch)
    assert app.choices(241.0)["no_new"] is None and app.offered() == {"how": ("quick",)}
    assert app.last()["values"]["engine"] == NEW
    whole(monkeypatch, False)
    assert app.choices(241.0)["no_new"] == S.NO_NEW + S.GET_NEW and "paste the install line again" in S.GET_NEW
    assert app.offered()["engine"] == (OLD,) and app.last()["values"]["engine"] == OLD
    for why, words in ((runtime.StepFailed("cut off"), "Paste the install line again: it fetches only these."),
                       (OSError(28, "No space left on device"), "Free some space, then paste the install line again"),
                       (runtime.Gone(), "There is nothing you need to do")):
        note = runtime.engine3_lost(["models3/f3-bass-1/made-up.onnx"], why)
        path.write_text(json.dumps({"songcharter": __version__, "engine3": {"ready": False}, "warnings": [
            "A made-up warning. Missing: something else.", note]}))
        said = app.choices(241.0)["no_new"]
        assert said.startswith(S.NO_NEW + "Missing: the ") and words in said and note.endswith(said[len(S.NO_NEW):])
    # an update that stopped, and an install that was whole and lost a file since: its old words are not about now
    path.write_text(json.dumps({"songcharter": "0.0.1", "engine3": {"ready": False}, "warnings": [note]}))
    assert app.choices(241.0)["no_new"] == S.NO_NEW + S.GET_NEW
    path.write_text(json.dumps({"songcharter": __version__, "engine3": {"ready": True}, "warnings": [note]}))
    assert app.choices(241.0)["no_new"] == S.NO_NEW + S.GET_NEW
    path.write_text("[1, 2]")
    assert app.choices(None)["no_new"] == S.NO_NEW + S.GET_NEW


def test_each_engine_has_its_own_time(tmp_path, monkeypatch):
    """The options screen's `new` is the new engine's estimate, `quick` the old one's as it was, and the job gets the one
    of its own engine (break: one engine's minutes under the other)."""
    whole(monkeypatch)
    app = S.App(tmp_path, report=lambda: {"device": {"chosen": "cuda"}, "guitar_device": "cuda"})
    c = app.choices(241.0)
    assert c["new"] == estimate.for_job(241.0, J.parse_options({"engine": NEW}), "cuda", "cuda")
    assert (c["new"]["new_parts"], c["new"]["device"], c["new"]["takes"]) == (2, "cpu", 0)
    assert c["quick"] == estimate.for_job(241.0, J.parse_options({}), "cuda", "cuda") and "new_parts" not in c["quick"]
    assert c["takes_engines"] == [OLD]


# ------------------------------------------------------------------------------------------------ where a chart goes

def test_the_other_engines_chart_is_another_chart(two):
    """First Song has versions 1 and 2 by the old engine; sent with the new one it is version 3, in v3/ under the same
    folder name, and the old ones stay; sent again with the new one it replaces version 3, with the old one version 1
    (breaks: the new chart over the old one; a new version each time; another folder name, so that Clone Hero has the
    song twice)."""
    was = (two.first / "notes.chart").read_text()
    status, answer, options = send(two, NEW)
    assert status == 202 and (options["seed"], options["name"], options["engine"]) == (2, FIRST, NEW), answer
    wait_idle(two.app)
    cmd = two.commands[-1]
    assert f"--engine={NEW}" in cmd and out_of(cmd) == str(two.home / "library" / A / "v3" / FIRST)
    assert (two.first / "notes.chart").read_text() == was and engines(two.home) == {1: OLD, 2: OLD, 3: NEW}
    assert send(two, NEW, levels=["expert", "hard"])[2]["seed"] == 2
    wait_idle(two.app)
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW}
    assert "seed" not in send(two, OLD)[2]
    wait_idle(two.app)
    assert out_of(two.commands[-1]) == str(two.first) and told(two.commands[-1]) == OLD
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW}
    # the number is kept as "Chart it differently" keeps its own: version 3 deleted in Windows is not made again
    shutil.rmtree(two.home / "library" / A / "v3")
    assert post(two, "/api/queue/clear")[0] == 200
    assert send(two, NEW)[2]["seed"] == 3
    wait_idle(two.app)


def test_a_song_first_charted_by_the_new_engine(two):
    """Nothing there yet: the new engine's chart is version 1, where a first chart goes; the old one's is version 2; a
    title he changed gives the second chart its own folder name (breaks: a first chart as version 2; his title
    lost)."""
    shutil.rmtree(two.home / "library" / A)
    options = send(two, NEW)[2]
    assert "seed" not in options and "name" not in options
    wait_idle(two.app)
    assert engines(two.home) == {1: NEW}
    options = send(two, OLD, title="First Song", artist="Made-Up Band")[2]
    assert (options["seed"], options["name"]) == (1, Path(out_of(two.commands[0])).name)
    wait_idle(two.app)
    assert engines(two.home) == {1: NEW, 2: OLD}
    assert "name" not in send(two, OLD, title="Another Made-Up Title")[2]
    wait_idle(two.app)


def test_both_engines_wait_side_by_side(two):
    """Two tabs, or two presses: the same song with each engine waits as two songs, each to its own folder; a second one
    with the same engine is already in the list; the list says of each song which one charts it, one that is there once
    too (breaks: the second engine refused as "already in the list"; both to one folder; a song nobody is named for)."""
    song_upload(two.home, B, "Other.wav")
    (two.tmp / "hold").write_text("")
    got = [send(two, e) for e in (OLD, NEW)]
    assert [g[0] for g in got] == [202, 202] and [J.entry_seed(g[2]) for g in got] == [0, 2]
    for engine in (OLD, NEW, None):   # None: a tab from before there were two
        status, answer, _ = send(two, engine)
        assert status == 400 and answer["error"].startswith("This song is already in the list"), engine
    assert send(two, NEW, upload=B)[0] == 202
    entries = get(two, "/api/queue")[1]["entries"]
    assert [e["engine"] for e in entries] == [OLD, NEW, NEW] and [e["version"] for e in entries] == [1, 3, 1]
    (two.tmp / "hold").unlink()
    wait_idle(two.app)
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW}


def test_the_drums_alone_have_no_engine_to_choose(two):
    """The drums alone, whatever engine came along: charted as ever, where a plain chart goes (breaks: refused; another
    version for an engine that charts nothing of it)."""
    status, answer, options = send(two, NEW, instruments=["drums"])
    assert status == 202 and "seed" not in options, answer
    wait_idle(two.app)
    assert J.charts_of(two.home, A)[0][1] is None or engines(two.home)[1] is None
    assert get(two, "/api/queue")[1]["entries"][0]["engine"] is None   # nobody's guitar or bass is in it


def test_an_old_tab_on_the_new_songcharter(two):
    """A page from 0.5.1 still open: its options name no engine, and get the old one and its 4 takes, whatever the form
    offers first; its "Chart it differently" sends nothing and gets the chart's own engine; what it reads has every
    field it had (breaks: an old tab's song charted by the new engine; a 400 for the missing field)."""
    page = {"title": "First Song", "artist": "Made-Up Band", "instruments": ["guitar", "bass", "drums"],
            "levels": ["expert"], "solos": "labels", "takes": 4, "device": "auto", "preview": True, "stems": False,
            "one_audio": False}
    status, answer = post(two, "/api/jobs", {"upload": A, "options": page})
    assert status == 202, answer
    wait_idle(two.app)
    assert "--takes=4" in two.commands[-1] and told(two.commands[-1]) == OLD
    send(two, NEW)
    wait_idle(two.app)
    for chart_id, engine in ((V1, OLD), (f"{A}:{FIRST}:v3", NEW)):
        assert post(two, by_id(chart_id, "/again"), {})[0] == 202
        wait_idle(two.app)
        assert told(two.commands[-1]) == engine
    entry = get(two, "/api/queue")[1]["entries"][0]
    assert {"id", "run", "name", "state", "version", "job", "estimate", "error", "lyrics", "lyrics_lost", "gpu"} <= set(entry)


@pytest.mark.parametrize("way", ["dropped again", "Chart it differently"])
def test_a_song_whose_only_chart_failed_its_check_is_charted_with_the_new_engine(two, way):
    """0.5.1 refused charts that were fine: its library can hold a song as <name>.failed alone. The new chart goes to the
    song's own folder, from the form and from the list (breaks: placed, or _again, gives the folder's name with its
    .failed, which parse_options refuses each time)."""
    shutil.rmtree(two.home / "library" / A / "v2")
    two.first.rename(two.first.with_name(FIRST + ".failed"))
    if way == "dropped again":
        status, answer, _ = send(two, NEW)
    else:
        status, answer = post(two, by_id(f"{A}:{FIRST}.failed", "/again"), {"engine": NEW})
    assert status == 202, answer
    wait_idle(two.app)
    assert Path(out_of(two.commands[-1])).name == FIRST


# ------------------------------------------------------------------------------------------------ afterwards

def test_the_library_says_which_engine_and_what_is_possible(two, monkeypatch):
    """Each chart's engine, and the engines it can be charted again with (its own first); the old engine only where a
    guitar makes a difference; without the new engine's files it is in no list (breaks: a chart with no engine named; the
    new one offered without its files; a drums-only chart charted again)."""
    chart(two.home, A, FIRST, 3000, version=3, rec=new_report(seed=2))
    chart(two.home, B, "Bass Song", 4000, rec=report(parts=("bass", "drums")))
    by = {c["id"]: (c["engine"], c["again"]) for c in get(two, "/api/library")[1]["charts"]}
    assert by == {V1: (OLD, [OLD, NEW]), V2: (OLD, [OLD, NEW]), f"{A}:{FIRST}:v3": (NEW, [NEW, OLD]),
                  f"{B}:Bass Song": (OLD, [NEW]), f"{B}:{DRUMS}": (None, [])}
    lib_ = get(two, by_id(V1, "/results"))[1]["library"]
    assert (lib_["engine"], lib_["again"]) == (OLD, [OLD, NEW])
    whole(monkeypatch, False)
    by = {c["id"]: c["again"] for c in get(two, "/api/library")[1]["charts"]}
    assert by == {V1: [OLD], V2: [OLD], f"{A}:{FIRST}:v3": [OLD], f"{B}:Bass Song": [], f"{B}:{DRUMS}": []}


def test_chart_it_differently_with_either_engine(two, monkeypatch):
    """A chart 0.5 made with 4 takes, again by the new engine: a new version with its options and no takes; and back by
    the old one, with its own number of takes; an engine nobody has, one without its files, and a chart without a guitar
    or a bass are refused in plain words, with no number used (breaks: --takes sent to an engine without takes; the
    engine asked for ignored)."""
    status, answer = post(two, by_id(V1, "/again"), {"engine": NEW})
    assert status == 202 and answer["version"] == 3, answer
    wait_idle(two.app)
    cmd = two.commands[-1]
    assert f"--engine={NEW}" in cmd and not any(a.startswith("--takes") for a in cmd) and "--levels=expert,hard" in cmd
    assert post(two, by_id(V1, "/again"), {"engine": OLD})[1]["version"] == 4
    wait_idle(two.app)
    assert "--takes=4" in two.commands[-1] and told(two.commands[-1]) == OLD
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW, 4: OLD}
    status, answer = post(two, by_id(V1, "/again"), {"engine": "kazoo"})
    assert status == 400 and "fretformer2 or fretformer3" in answer["error"]
    assert "no guitar part" in post(two, by_id(f"{B}:{DRUMS}", "/again"), {"engine": NEW})[1]["error"]
    whole(monkeypatch, False)
    status, answer = post(two, by_id(V1, "/again"), {"engine": NEW})
    assert (status, answer) == (400, {"error": S.NO_NEW + S.GET_NEW})
    assert post(two, by_id(f"{A}:{FIRST}:v3", "/again"), {})[1]["error"] == S.NO_NEW + S.GET_NEW
    assert json.loads((two.home / "state" / "versions.json").read_text()) == {A: 3}


def heard_by(engine, parts, asked, how) -> dict:
    """The report.json of a chart by `engine` that has `parts`, asked for `asked`, as its record says so. `how`: "asked",
    this version's own record of it; "ran", an older one's: the engines that ran (as 0.5.0 and 0.5.1 wrote it), and what the
    new one heard nothing in."""
    rec = (new_report if engine == NEW else report)(parts=parts)
    pipe, lost = rec["pipeline"], [p for p in ("guitar", "bass") if p in asked and p not in parts]
    if "guitar" not in parts:   # what the pipeline writes without a guitar's part, whatever was asked
        rec["config"]["solos"] = "off"
    if how == "asked":
        pipe["asked"] = {"instruments": list(asked), "solos": "off"}
    elif how == "ran" and engine == NEW:
        pipe[NEW]["empty"] = lost
    else:
        pipe["engines"] = {"separation": {}, "sections": {}, **{p: {"engine": "made-up"} for p in asked}}
    return rec


def again(two, chart_id, engine):
    """"Chart it differently" with this engine: (status, answer, the new song's options)."""
    status, answer = post(two, by_id(chart_id, "/again"), {"engine": engine})
    entry = next((e for e in two.app.queue.snapshot_entries() if status == 202 and e["id"] == answer["entry"]), None)
    wait_idle(two.app)
    return status, answer, entry and entry["options"]


ALL = ("guitar", "bass", "drums")


@pytest.mark.parametrize("how", ["asked", "ran"])
@pytest.mark.parametrize("first, second", [(NEW, OLD), (OLD, NEW)])
@pytest.mark.parametrize("parts", [("guitar", "drums"), ("bass", "drums"), ("drums",), ("guitar",)])
def test_the_other_engine_is_asked_for_what_the_first_heard_nothing_in(two, first, second, parts, how):
    """A song asked for with every part, in which the first engine heard no bass, no guitar, or neither: the other engine
    is offered and asked for them all; the same engine again only for what it found, and not offered where nothing would
    change (breaks: the other engine never asked for the part, with no word about it; a drums-only chart refused; the
    first engine asked for the part again)."""
    asked = ALL if "drums" in parts else ("guitar", "bass")
    chart(two.home, B, "Some Song", 4000, rec=heard_by(first, parts, asked, how))
    song_upload(two.home, B, "Some Song.wav")
    ref = f"{B}:Some Song"
    [row] = [c for c in get(two, "/api/library")[1]["charts"] if c["id"] == ref]
    same = "guitar" in parts or first == NEW and "bass" in parts
    assert row["again"] == [first] * same + [second]
    assert row["engine"] == (first if parts != ("drums",) else None)   # nobody's guitar or bass is in it
    status, answer, options = again(two, ref, second)
    assert status == 202 and options["instruments"] == list(asked), answer
    assert told(two.commands[-1]) == second and f"--instruments={','.join(asked)}" in two.commands[-1]
    # the solos: as asked for, or the page's default; not the "off" that every chart without a guitar has
    assert options.get("solos", "labels") == (["Solo 1"] if "guitar" in parts else "off" if how == "asked"
                                             else "labels")
    status, answer, options = again(two, ref, first)
    if same:
        assert status == 202 and options["instruments"] == list(parts), answer
    else:
        lost = " and no ".join(p for p in ("guitar", "bass") if p not in parts)
        assert status == 400 and answer["error"] == (
            f'"{remembered.NAMES[first]}" heard no {lost} in First Song, so charting it again with that one would come out '
            f'the same. Choose "{remembered.NAMES[second]}".')
    assert row["silent"] == [p for p in ("guitar", "bass") if p not in parts]


@pytest.mark.parametrize("how", ["asked", "ran"])
@pytest.mark.parametrize("first, second, parts", [(NEW, OLD, ("guitar", "drums")), (NEW, OLD, ("bass", "drums")),
                                                  (OLD, NEW, ("guitar", "drums"))])
def test_a_later_version_by_the_same_engine_still_knows_what_was_asked_for(two, first, second, parts, how):
    """Version 1's engine heard no bass (or no guitar), and versions 2 and 3 are its own again, of the parts it found: the
    panel on version 3 still names the missing part, and the other engine is asked for it, with the solos asked for at
    first (breaks: the part forgotten from version 2 on; the engine asked for it again)."""
    rec = heard_by(first, parts, ALL, how)
    if how == "asked":
        rec["pipeline"]["asked"]["solos"] = "stems"
    chart(two.home, B, "Some Song", 4000, rec=rec)
    song_upload(two.home, B, "Some Song.wav")
    lost = [p for p in ("guitar", "bass") if p not in parts]
    ref = f"{B}:Some Song"
    for version in (2, 3):
        status, answer, options = again(two, ref, first)
        assert status == 202 and options["instruments"] == list(parts), answer
        assert f"--instruments={','.join(parts)}" in two.commands[-1]
        ref = f"{B}:Some Song:v{version}"
        [row] = [c for c in get(two, "/api/library")[1]["charts"] if c["id"] == ref]
        assert (row["parts"], row["silent"], row["tried"]) == ([p for p in parts if p != "drums"], lost, first)
    status, answer, options = again(two, ref, second)
    assert status == 202 and options["instruments"] == list(ALL) and "unheard" not in options, answer
    assert f"--instruments={','.join(ALL)}" in two.commands[-1] and not [a for a in two.commands[-1] if "unheard" in a]
    if "guitar" in lost:
        assert options["solos"] == ("stems" if how == "asked" else "labels")


def made_as(two, version, rec, key=B) -> Path:
    """The song's version in the library, by this report (heard_by's), which has its seed."""
    rec["pipeline"]["seed"] = version - 1
    return chart(two.home, key, "Some Song", 4000 + version, version=version, rec=rec)


def row_of(two, chart_id) -> dict:
    return next(c for c in get(two, "/api/library")[1]["charts"] if c["id"] == chart_id)


def test_a_version_2_that_0_5_1_made_still_knows_the_part_nobody_heard(two):
    """0.5.1 asked for version 2 only with the parts that version 1 had, and did not record what was asked for: the bass that
    version 1's engine heard nothing in is version 2's missing part too, New is asked for it from there, and the engine
    from 0.5 again records it in version 3 (breaks: New asked for the guitar and drums alone, without a word; version 3
    forgets it)."""
    made_as(two, 1, heard_by(OLD, ("guitar", "drums"), ALL, "ran"))
    made_as(two, 2, heard_by(OLD, ("guitar", "drums"), ("guitar", "drums"), "ran"))
    song_upload(two.home, B, "Some Song.wav")
    second = f"{B}:Some Song:v2"
    assert (row_of(two, second)["silent"], row_of(two, second)["tried"]) == (["bass"], OLD)
    status, answer, options = again(two, second, NEW)
    assert status == 202 and options["instruments"] == list(ALL), answer
    status, answer, options = again(two, second, OLD)
    assert status == 202 and options["instruments"] == ["guitar", "drums"] and options["unheard"] == ["bass"], answer
    assert row_of(two, f"{B}:Some Song:v{answer['version']}")["silent"] == ["bass"]


@pytest.mark.parametrize("why, first, second, how", [
    ("its own record says what was asked for", (OLD, ALL, 1), 2, "asked"),
    ("the other engine heard nothing, not this one", (NEW, ALL, 1), 2, "ran"),
    ("a later version, not an earlier one", (OLD, ALL, 3), 2, "ran"),
    ("another song", (OLD, ALL, None), 2, "ran")])
def test_what_another_version_was_asked_for_is_not_always_this_ones(two, why, first, second, how):
    """A guitar and drums chart that was never asked for a bass stays one, whatever the song's other charts say (breaks:
    a chart with `pipeline.asked` not believed; the engine, the version or the song not looked at)."""
    engine, asked, version = first
    made_as(two, version or 1, heard_by(engine, ("guitar", "drums"), asked, "asked"), B if version else C)
    made_as(two, second, heard_by(OLD, ("guitar", "drums"), ("guitar", "drums"), how))
    row = row_of(two, f"{B}:Some Song:v{second}")
    assert row["silent"] == [] and row["parts"] == ["guitar"], why


@pytest.mark.parametrize("asked", [ALL, ("bass", "drums")])
def test_what_both_engines_heard_nothing_in_is_not_offered_again(two, asked):
    """New and the engine from 0.5 both left the drums alone: neither version is offered another try, one that still asks for
    it (a page open since before) is not refused, and with the second one gone the first is offered it again (breaks: the
    two offered in turn without end; the server refusing more than before)."""
    made_as(two, 1, heard_by(NEW, ("drums",), asked, "asked"))
    other = made_as(two, 2, heard_by(OLD, ("drums",), asked, "asked"))
    song_upload(two.home, B, "Some Song.wav")
    first, second = f"{B}:Some Song", f"{B}:Some Song:v2"
    assert [row_of(two, c)["again"] for c in (first, second)] == [[], []]
    assert row_of(two, first)["heard_none"] == {p: [OLD, NEW] for p in asked if p != "drums"}
    status, answer, options = again(two, second, NEW)
    assert status == 202 and options["instruments"] == list(asked), answer
    shutil.rmtree(two.home / "library" / B / "v3")
    shutil.rmtree(other)
    assert row_of(two, first)["again"] == [OLD]


def test_an_engine_that_heard_the_part_once_can_try_it_again(two):
    """The engine from 0.5 heard no guitar with one seed and one with another: version 1's missing guitar is offered to it
    (break: "neither engine heard a guitar" beside a chart that has one)."""
    asked = ("guitar", "drums")
    made_as(two, 1, heard_by(NEW, ("drums",), asked, "asked"))
    made_as(two, 2, heard_by(OLD, ("drums",), asked, "asked"))
    made_as(two, 3, heard_by(OLD, asked, asked, "asked"))
    assert row_of(two, f"{B}:Some Song")["again"] == [OLD] and row_of(two, f"{B}:Some Song:v2")["again"] == []
    assert row_of(two, f"{B}:Some Song:v2")["heard_none"] == {"guitar": [NEW]}


def test_the_way_on_from_a_failed_version_asks_for_what_was_not_heard(two):
    """Version 2 by the same engine fails, and its row's "Chart it with the one from 0.5" is pressed: every part asked for
    at first goes along, while a plain Try again asks for the same parts as before (break: the missing part lost)."""
    chart(two.home, B, "Some Song", 4000, rec=heard_by(NEW, ("bass", "drums"), ALL, "asked"))
    song_upload(two.home, B, "Some Song.wav")
    (two.tmp / "fail").write_text(str(ERRORS["failed"]))
    again(two, f"{B}:Some Song", NEW)
    [entry] = two.app.queue.snapshot()["entries"]
    assert entry["other"] == OLD
    assert post(two, "/api/queue/retry", {"entry": entry["id"]})[0] == 202
    wait_idle(two.app)
    assert "--instruments=bass,drums" in two.commands[-1] and "--unheard=guitar" in two.commands[-1]
    (two.tmp / "fail").unlink()
    assert post(two, "/api/queue/retry", {"entry": entry["id"], "engine": OLD})[0] == 202
    wait_idle(two.app)
    assert f"--instruments={','.join(ALL)}" in two.commands[-1] and told(two.commands[-1]) == OLD
    assert J.silent_parts(J.read_report(Path(out_of(two.commands[-1])))) == []


@pytest.mark.parametrize("parts", [("bass", "drums"), ("bass",)])
def test_a_refusal_never_says_an_engine_heard_nothing_where_it_did(two, parts):
    """A bass by the engine from 0.5, the guitar never asked for: that engine again, named or by a page that names none, is
    refused as there is no guitar, and New is offered (break: '"The one from 0.5" heard no  in First Song')."""
    chart(two.home, B, "Some Song", 4000, rec=heard_by(OLD, parts, parts, "asked"))
    song_upload(two.home, B, "Some Song.wav")
    for body in ({"engine": OLD}, {}):
        status, answer = post(two, by_id(f"{B}:Some Song", "/again"), body)
        assert (status, answer["error"]) == (400, "First Song has no guitar part: charting it again changes only the "
                                             "guitar, so it would come out the same")
    assert again(two, f"{B}:Some Song", NEW)[0] == 202


@pytest.mark.parametrize("how", ["asked", "ran"])
@pytest.mark.parametrize("first, second", [(NEW, OLD), (OLD, NEW)])
@pytest.mark.parametrize("parts", [("guitar", "drums"), ("bass", "drums"), ("guitar",), ("drums",)])
def test_a_part_never_asked_for_is_not_charted_by_the_other(two, first, second, parts, how):
    """A chart without the bass, or the guitar, because nobody asked for it: the other engine is not asked either, and
    drums alone, asked for so, have no engine to choose (break: a part that he left out is there all at once)."""
    rec = heard_by(first if parts != ("drums",) else OLD, parts, parts, how)
    chart(two.home, B, "Some Song", 4000, rec=rec)
    song_upload(two.home, B, "Some Song.wav")
    [row] = [c for c in get(two, "/api/library")[1]["charts"] if c["id"] == f"{B}:Some Song"]
    status, answer, options = again(two, f"{B}:Some Song", second)
    if parts == ("drums",):
        assert row["again"] == [] and status == 400
        assert "First Song has no guitar part" in answer["error"] and ("no bass part" in answer["error"]) == (second == NEW)
    else:
        assert status == 202 and options["instruments"] == list(parts)
    assert row["silent"] == []


ERRORS = {"missing": F._incomplete(["a"]), "no beat": F.NoBeatFound(), "no notes": F.NoNotesFound(["guitar", "bass"]),
          "failed": F.EngineError("failed", f"The new engine failed while it made the guitar, so there is no chart. "
                                            f"Choose {F.OLD_ENGINE} and chart the song again.", "guitar"),
          "disk": F._disk_full("guitar")}


@pytest.mark.parametrize("why, other", [("missing", True), ("no beat", True), ("no notes", True), ("failed", True),
                                        ("disk", False)])
def test_a_failed_song_can_go_to_the_other_engine(two, why, other):
    """The new engine's own error on the song's row, in its own words, and where they name the old engine as the way on,
    `other` says so; Try again with it charts the song in the same row, and where version 3 holds the new engine's chart
    from before it goes to the old one's own version instead (breaks: no way on; the good chart of the other engine
    overwritten; a way on offered for a full disk)."""
    (two.tmp / "fail").write_text(str(ERRORS[why]))
    send(two, NEW)
    entry = wait_idle(two.app)["entries"][0]
    assert entry["state"] == "not_finished" and entry["other"] == (OLD if other else None)
    assert entry["error"].startswith(str(ERRORS[why]).split("\n")[0][:60])
    (two.tmp / "fail").unlink()
    if not other:
        return
    status, answer = post(two, "/api/queue/retry", {"entry": entry["id"], "engine": "kazoo"})
    assert status == 400
    assert post(two, "/api/queue/retry", {"entry": entry["id"], "engine": OLD})[0] == 202
    [entry] = wait_idle(two.app)["entries"]
    assert (entry["state"], entry["other"], entry["version"]) == ("ready", None, 3)
    assert engines(two.home) == {1: OLD, 2: OLD, 3: OLD}


@pytest.mark.parametrize("why, paused", [("no beat", None), ("no notes", None), ("failed", "failures")])
def test_songs_it_hears_nothing_in_do_not_stop_the_list(two, why, paused):
    """Two songs in a row that the new engine finds no beat, or no notes, in are those songs' own fault: the third is
    still tried, and each row has the words and the way on. Two that failed for another reason pause the list (break: the
    list stopped for the night by two quiet recordings)."""
    (two.tmp / "hold").write_text("")
    (two.tmp / "fail").write_text(str(ERRORS[why]))
    (two.tmp / "kind").write_text(_error_kind(ERRORS[why]))   # what the chart itself says of this error
    for k in range(3):
        song_upload(two.home, f"{k:016x}", f"Quiet {k}.wav")
        assert send(two, NEW, f"{k:016x}")[0] == 202
    (two.tmp / "hold").unlink()
    deadline = time.monotonic() + 20
    while (q := two.app.queue.snapshot())["paused"] is None and any(e["state"] in ("charting", "waiting") for e in q["entries"]):
        assert time.monotonic() < deadline, q
        time.sleep(0.05)
    assert q["paused"] == paused
    ended = q["entries"][:2 if paused else 3]
    assert [(e["state"], e["other"], e["gpu"]) for e in ended] == [("not_finished", OLD, False)] * len(ended)
    assert all(e["error"].startswith(str(ERRORS[why]).split(". ")[0]) for e in ended)


def test_the_other_engine_never_replaces_a_good_chart(two):
    """Version 3 is the new engine's; charted again it fails, and the old one takes over: it goes to version 1, its own,
    and version 3 stays (break: the old engine's chart over the new one's)."""
    send(two, NEW)
    wait_idle(two.app)
    (two.tmp / "fail").write_text(str(ERRORS["no beat"]))
    send(two, NEW)
    entry = wait_idle(two.app)["entries"][-1]
    (two.tmp / "fail").unlink()
    assert post(two, "/api/queue/retry", {"entry": entry["id"], "engine": OLD})[0] == 202
    wait_idle(two.app)
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW} and out_of(two.commands[-1]) == str(two.first)


def charts_by(home: Path, upload: str = A) -> dict:
    """The song's charts with their ratings, as Your charts has them: {version: (engine, rating)}."""
    return {c["version"]: (c["engine"], c["rating"]) for c in S.App(home).library()["charts"] if c["upload"] == upload}


@pytest.mark.parametrize("first, second", [(NEW, OLD), (OLD, NEW)])
@pytest.mark.parametrize("ends", ["not_finished", "cancelled"])
def test_a_plain_try_again_never_replaces_the_other_engines_chart(two, ends, first, second):
    """The first try leaves no chart (it fails, or is cancelled), the song is sent with the other engine, and its chart
    rated; Try again on the first row, which names no engine, makes a chart of its own beside that one, in one folder of
    Clone Hero (breaks: the rated chart replaced, either way round)."""
    shutil.rmtree(two.home / "library" / A)
    stop = two.tmp / ("fail" if ends == "not_finished" else "hold")
    stop.write_text("A made-up full disk.")
    send(two, first)
    if ends == "cancelled":
        assert post(two, "/api/jobs/current/cancel")[0] in (200, 202)
    [entry] = wait_idle(two.app)["entries"]
    stop.unlink()
    assert entry["state"] == ends and J.charts_of(two.home, A) == []
    assert send(two, second)[0] == 202
    wait_idle(two.app)
    [(_, _, folder)] = J.charts_of(two.home, A)
    feedback.change(two.home, J.chart_id(folder), {"rating": 5}, 245.0, feedback.notes_id(folder), parts=["guitar"])
    was = (folder / "notes.chart").read_text()
    assert post(two, "/api/queue/retry", {"entry": entry["id"]})[0] == 202
    wait_idle(two.app)
    assert charts_by(two.home) == {1: (second, 5), 2: (first, None)} and (folder / "notes.chart").read_text() == was
    assert {f.name for _, _, f in J.charts_of(two.home, A)} == {folder.name}
    assert send(two, first)[0] == 202   # and from the form it goes to its own
    wait_idle(two.app)
    assert charts_by(two.home) == {1: (second, 5), 2: (first, None)}


def test_a_plain_try_again_while_the_other_engines_song_waits(two):
    """The other engine's song has the cancelled one's version while it charts, and while it waits: Try again is not
    refused as "already in the list", and gets a version of its own; the same engine's song is (breaks: the refusal; both
    to one folder)."""
    song_upload(two.home, B, "Other.wav")
    shutil.rmtree(two.home / "library" / A)
    hold = two.tmp / "hold"
    for busy in (False, True):   # the other engine's song charts; it waits behind another song
        hold.write_text("")
        send(two, NEW)
        entry = get(two, "/api/queue")[1]["entries"][-1]
        assert post(two, "/api/jobs/current/cancel")[0] in (200, 202)
        wait_idle(two.app)
        if busy:
            send(two, NEW, upload=B)
        assert send(two, OLD)[0] == 202
        status, answer = post(two, "/api/queue/retry", {"entry": entry["id"]})
        assert status == 202 and answer["state"] == "waiting", answer
        assert send(two, OLD)[0] == 400 and send(two, NEW)[0] == 400
        hold.unlink()
        wait_idle(two.app)
        assert engines(two.home) == {1: OLD, 2: NEW}, busy
        shutil.rmtree(two.home / "library" / A)
        assert post(two, "/api/queue/clear")[0] == 200
        (two.home / "state" / "versions.json").unlink()


def test_a_version_kept_on_purpose_is_never_replaced_from_the_form(two):
    """Version 1 deleted in Windows, version 2 ("Chart it differently") kept: the form's song is version 1 anew, as it was
    before there were two engines; the same with the new engine's own: a later version of its stays, whether its first one
    was deleted or it was asked for in "Chart it differently" alone (breaks: the chart he kept replaced)."""
    kept = J.find_chart(two.home, V2)
    was = (kept / "notes.chart").read_text()
    shutil.rmtree(two.first)
    assert "seed" not in send(two, OLD)[2]
    wait_idle(two.app)
    assert engines(two.home) == {1: OLD, 2: OLD} and (kept / "notes.chart").read_text() == was
    assert out_of(two.commands[-1]) == str(two.first)
    assert post(two, by_id(V1, "/again"), {"engine": NEW})[1]["version"] == 3
    wait_idle(two.app)
    assert send(two, NEW)[2]["seed"] == 3   # version 3 was asked for as another chart: the form's is version 4
    wait_idle(two.app)
    assert post(two, by_id(V1, "/again"), {"engine": NEW})[1]["version"] == 5
    wait_idle(two.app)
    shutil.rmtree(two.home / "library" / A / "v4")
    assert send(two, NEW)[2]["seed"] == 5
    wait_idle(two.app)
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW, 5: NEW, 6: NEW}
    assert send(two, NEW)[2]["seed"] == 5   # its own again, replaced
    wait_idle(two.app)


def test_a_folder_changed_by_hand_is_said_for_either_engine(two, monkeypatch):
    """The form's line "You changed files in this song's chart folder" is about the charts a song sent from it can
    replace: each engine's own from the form, not another version (breaks: silence for the new engine's chart; the line
    for a version nobody replaces)."""
    from songcharter import assemble
    chart(two.home, A, FIRST, 3000, version=3, rec=new_report(seed=2))
    changed = set()
    monkeypatch.setattr(assemble, "as_built", lambda folder: Path(folder).parent.name not in changed)
    assert J.edited_by_hand(two.home, A) is False
    changed.add("v2")
    assert J.edited_by_hand(two.home, A) is False
    changed.add("v3")
    assert J.edited_by_hand(two.home, A) is False   # so far "Chart it differently" made it, for all the server knows
    two.app.keep_seed(A, 2, form=NEW)
    assert J.edited_by_hand(two.home, A) is True


def test_the_state_folder_of_0_5_1_is_read_as_it_is(two, monkeypatch):
    """A home that 0.5.1 left, with a song still to chart on 4 takes and a rating, and the choices that the builds since
    kept: all there, the song charted by the engine and with the takes it was sent with, and its chart again by either
    (breaks: a waiting song given to the new engine, or its 4 takes lost)."""
    state = two.home / "state"
    state.mkdir(exist_ok=True)
    entry = {"id": "0123456789ab", "run": 1, "upload": {"id": A, "name": "First Song.wav", "seconds": 245.0},
             "options": {"instruments": ["guitar", "bass", "drums"], "levels": ["expert"], "solos": "labels", "takes": 4,
                         "device": "auto", "preview": True, "stems": False, "one_audio": False}, "estimate": None,
             "state": "waiting", "job": None, "lyrics": False, "job_state": None, "added": 1.0, "started": None,
             "ended": None, "closing": None}
    (state / "queue.json").write_text(json.dumps({"version": 1, "run": 1, "entries": [entry]}, indent=1))
    (state / "choices.json").write_text(json.dumps({"instruments": ["guitar", "bass"], "levels": ["expert"],
                                                    "one_audio": False, "stems": False, "how": "best"}))
    feedback.change(two.home, V1, {"rating": 4}, 245.0, feedback.notes_id(two.first), parts=["guitar"])
    app = S.App(two.home, jobs=two.app.jobs, log=S.Log(None, console=lambda t: None), report=lambda: {},
                cache_root=two.root)
    app.gpu = lambda: True
    assert app.last()["values"] == {"instruments": ["guitar", "bass"], "levels": ["expert"], "one_audio": False,
                                    "stems": False, "engine": remembered.FIRST_ENGINE, "how": "best"}
    assert next(c for c in app.library()["charts"] if c["id"] == V1)["rating"] == 4
    [shown] = app.queue.snapshot()["entries"]
    assert (shown["state"], shown["version"], shown["other"], shown["engine"]) == ("waiting", 1, None, OLD)
    app.queue.carry_on()
    wait_idle(app)
    assert "--takes=4" in two.commands[-1] and told(two.commands[-1]) == OLD
    assert next(c for c in app.library()["charts"] if c["id"] == V1)["again"] == [OLD, NEW]
    app.queue.shutdown()


# ------------------------------------------------------------------------------------------------ the credit

def test_the_credit_is_there():
    """The licence condition of the weights: "Built with Autochart", linked, beside the engine choice, at the page's foot
    and in README.md (break: any one of the three taken out, or hidden in the page as written)."""
    html = S.static_files()["index.html"].decode("utf-8")
    box = html[html.index('<fieldset id="engine">'):]
    assert CREDIT.search(box[:box.index("</fieldset>")]) and CREDIT.search(html[html.index("<footer>"):])
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    assert "[Built with Autochart](https://github.com/dvar0/autochart)" in readme


# ------------------------------------------------------------------------------------------------ the page, in a browser

BOX = "document.getElementById('options').elements.engine"
SHOWN = "(id) => document.getElementById(id).getClientRects().length > 0"
WIDE = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"


@pytest.fixture
def web(page, monkeypatch):                                                                                # noqa: F811
    """tests/test_ui_browser.py's page, on a PC with a graphics card, the new engine whole."""
    whole(monkeypatch)
    return page


def shown(b, *ids) -> list:
    return b.js(f"{json.dumps(ids)}.filter({SHOWN})")


def filled(web, *names):
    """The options form, open for these songs."""
    web.b.drag([web.song(n) for n in names], at=(200, 300))   # a point a narrow window has too
    web.b.wait("!document.getElementById('options-screen').hidden && state.up === null")


def tick(b, name, value):
    b.click(f'#options input[name="{name}"][value="{value}"]')


def sent(web, name) -> dict:
    entry = web.entry(name)
    return next(e["options"] for e in web.app.queue.snapshot_entries() if e["id"] == entry["id"])


@pytest.mark.parametrize("first", [OLD, NEW])
def test_the_form_offers_both_engines(web, monkeypatch, first):
    """The form starts with the engine the one constant names, said in one line, both names there; Quick or Best and the
    takes box go with the old one, a line with its time with the new one; what is chosen is sent, and is there for the
    next song, with "As last time" (breaks: the constant not read; Best sent with the new engine; the choice not sent or
    not remembered)."""
    from test_ui_remembered import first_engine
    first_engine(monkeypatch, first)
    other = NEW if first == OLD else OLD
    b = web.open()
    filled(web, "Glass Harbour")
    assert b.js(f"{BOX}.value") == first and b.js("[...document.querySelectorAll('#engine label')].map((l) => "
                                                 "l.innerText.trim())") == ["New", "The one from 0.5"]
    b.click("#more summary")

    def with_takes():
        return shown(b, "choice", "choice-cpu", "takes-label")

    takes = {OLD: ["choice", "takes-label"], NEW: ["choice-cpu"]}
    assert with_takes() == takes[first]
    tick(b, "engine", OLD)
    b.click('#choice input[value="best"]')
    tick(b, "engine", NEW)
    assert with_takes() == takes[NEW]
    assert b.js("[readOptions().engine, readOptions().takes || null]") == [NEW, None]   # Best was ticked just now
    assert re.fullmatch(r'"New" works on the CPU, not on the GPU: about \d+ to \d+ minutes for this song\. That is a first '
                        r"estimate, corrected while the song charts\.", b.text("#choice-cpu"))
    tick(b, "engine", other)
    assert with_takes() == takes[other]
    b.click("#chart-top")
    web.charting()
    options = sent(web, "Glass Harbour")
    assert (options.get("engine"), options.get("takes")) == ((NEW, None) if other == NEW else (None, 4))
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("!document.getElementById('done-screen').hidden")
    b.click("#again")
    filled(web, "Moth Parade")
    assert b.js(f"{BOX}.value") == other
    assert b.js("document.getElementById('options').elements.how.value") == ("best" if other == OLD else "quick")
    words = {NEW: "The new one for guitar and bass", OLD: "The one from 0.5 for guitar and bass, Best chart"}[other]
    assert b.text("#last-time").startswith(f"As last time: {words}. ")
    b.click("#to-defaults")
    assert b.js(f"{BOX}.value") == first and with_takes() == takes[first]


@pytest.mark.parametrize("first", [OLD, NEW])
def test_without_its_files_new_cannot_be_ticked(web, monkeypatch, first):
    """The new engine remembered, or first, and its files gone: the old one is ticked, "New" cannot be, the line says the
    one thing to do, and the song is charted by the old one; the files back, the next form has the choice as it was
    (breaks: neither ticked; "New" sent and the song failing; "New" gone for good)."""
    from test_ui_remembered import first_engine
    first_engine(monkeypatch, first)
    remembered.keep(web.home, {"engine": NEW})
    whole(monkeypatch, False)
    b = web.open()
    filled(web, "Glass Harbour")
    assert b.js(f"{BOX}.value") == OLD and b.js("document.getElementById('engine-new').disabled")
    assert b.text("#engine-lost") == S.NO_NEW + S.GET_NEW and shown(b, "choice", "last-time") == ["choice"]
    b.click("#chart-top")
    web.charting()
    assert "engine" not in sent(web, "Glass Harbour")
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("!document.getElementById('done-screen').hidden")
    whole(monkeypatch)
    b.click("#again")
    filled(web, "Moth Parade")
    assert b.js(f"{BOX}.value") == NEW and shown(b, "engine-lost") == []


def test_the_drums_alone_leave_the_choice_grey_and_in_place(web):
    """The guitar and the bass unticked: the choice goes grey where it is, so nothing moves under the pointer, and the
    song goes without an engine; one of them ticked again, the choice is as it was (breaks: the form refused; the page
    jumping as the box goes; "New" still said to take minutes; the engine lost)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    at = "document.querySelector('#options input[name=instruments]').getBoundingClientRect().top + scrollY"
    line = "document.getElementById('choice-cpu').checkVisibility({ visibilityProperty: true })"
    was = b.js(at)
    tick(b, "instruments", "guitar")
    assert not b.js("document.getElementById('engine').disabled") and b.js(line)   # the bass is still its own
    tick(b, "instruments", "bass")
    assert b.js("document.getElementById('engine').disabled") and b.js(at) == was and not b.js(line)
    b.click("#chart-top")
    web.charting()
    options = sent(web, "Glass Harbour")
    assert options["instruments"] == ["drums"] and "engine" not in options and "takes" not in options
    web.end("Glass Harbour")
    web.ended("Glass Harbour")


def test_the_page_shows_what_the_new_engine_is_doing(web):
    """Its `progress` events: what it is doing and how much is done, on the row (which names both parts) and in the tab's
    title; from a fifth on the time left, which the first estimate gives way to (breaks: the events not read; the row
    called "Guitar" for both; no time left, or one from the first second)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    assert "on the CPU. That is a first estimate, corrected while the song charts." in b.text("#progress-estimate")
    web.share("Glass Harbour", 0.08, "separating the instruments")
    row = "[...document.querySelectorAll('#stages .stage')].find((s) => s.innerText.includes('Guitar and bass'))"
    b.wait(f"{row} && {row}.querySelector('.takes').innerText === 'separating the instruments: 8 % done'")
    assert b.js("document.title").startswith("Guitar and bass: 8 %") and shown(b, "progress-remaining") == []
    web.share("Glass Harbour", 0.16, "finding the beat")
    b.wait(f"{row}.querySelector('.takes').innerText.includes('16 %')")
    time.sleep(3.2)   # estimate.JUMP_S: a share that came sooner counts as kept from before
    web.share("Glass Harbour", 0.4, "writing the notes for the guitar")
    b.wait(f"({SHOWN})('progress-remaining')")
    assert re.fullmatch(r"About \d+ to \d+ more minutes, from how fast it has gone so far\.", b.text("#progress-remaining"))
    assert b.js("document.getElementById('progress-estimate').classList.contains('struck')")
    web.end("Glass Harbour")
    web.ended("Glass Harbour")


def test_a_song_the_new_engine_cannot_chart_goes_on_with_the_other(web):
    """No beat found: the Done screen has the engine's own words and a button for the way on, which charts the song by
    the old one in the same row; a cancelled song has none (breaks: no button; a second row; the new engine tried
    again)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    web.end("Glass Harbour", str(F.NoBeatFound()))
    web.ended("Glass Harbour", "not_finished")
    button = "document.querySelector('#retry-row .retry-engine')"
    b.wait(button)
    assert b.js("[...document.querySelectorAll('#retry-row button')].map((x) => [x.innerText, x.className])") == [
        ["Chart it with the one from 0.5", "retry-engine"], ["Try again", "retry plain"]]   # the way on first
    assert "found no beat in this song" in b.text("#done-text")
    web.not_ended("Glass Harbour")
    b.click("#retry-row .retry-engine")
    web.charting()
    assert "engine" not in sent(web, "Glass Harbour") and len(web.app.queue.snapshot()["entries"]) == 1
    b.click("#cancel")
    web.ended("Glass Harbour", "cancelled")
    b.wait("document.querySelector('#retry-row .retry')")
    assert b.js(button) is None


def test_every_chart_says_who_made_it(web, monkeypatch):
    """The first chart of a song says which engine made it, on the Done screen, in Your charts and in the list; charted
    differently with the other one, asked for in the panel, each row says its own (breaks: a chart that names nobody;
    the panel sending the chart's own engine; two charts nobody can tell apart)."""
    from test_ui_remembered import first_engine
    first_engine(monkeypatch, OLD)   # whose chart is the first here
    b = web.open()
    web.chart("Glass Harbour")
    web.end("Glass Harbour")   # after it began: one that is over at once is shown twice, its panel gone the second time
    web.ended("Glass Harbour")
    b.wait("document.querySelector('#played .again-msg')")
    facts = "[...document.querySelectorAll('#charts-list .chart-facts')].map((f) => f.innerText)"
    b.wait(f"{facts}.length === 1")
    assert b.js(facts)[0].split(" · ")[1] == "guitar and bass: the one from 0.5"
    assert b.text("#done-version") == "Guitar and bass: the one from 0.5." and shown(b, "done-version") == ["done-version"]
    assert "(guitar and bass: the one from 0.5)" in b.text("#queue-list")
    b.js("void [...document.querySelectorAll('#played button')].find((x) => x.innerText === 'Chart it differently')"
         ".setAttribute('id', 'differently')")
    b.click("#differently")
    assert b.js("[...document.querySelectorAll('#played .chart-again button')].map((x) => x.innerText)") == [
        "The one from 0.5 (as now)", "New"]
    b.click("#played .chart-again button:last-child")
    b.wait("document.getElementById('done-version').innerText.startsWith('Version 2')")
    assert b.text("#done-version") == "Version 2: this song charted differently. Guitar and bass: New."
    b.wait(f"{facts}.length === 2")
    assert [x.split(" · ")[2] for x in b.js(facts)] == ["guitar and bass: New", "guitar and bass: the one from 0.5"]
    assert engines(web.home, web.app.queue.snapshot_entries()[0]["upload"]["id"]) == {1: OLD, 2: NEW}
    filled(web, "Glass Harbour")   # and sent once more from the form, with the engine it remembers
    b.click("#chart-top")
    b.wait("state.queue.entries.length === 3")
    named = b.js("[...document.querySelectorAll('#queue-list li, #queue-earlier-list li')].map((li) => li.textContent)")
    assert [("(guitar and bass: New)" in n, "(guitar and bass: the one from 0.5)" in n) for n in named] == [
        (False, True), (False, True), (True, False)], named
    web.ended("Glass Harbour")


def ask_differently(web, name):
    """"Chart it differently" pressed on the Done screen of this song's chart, and its panel open."""
    b = web.b
    b.wait("document.querySelector('#played .again-msg')")
    b.js("void [...document.querySelectorAll('#played button')].find((x) => x.innerText === 'Chart it differently')"
         ".setAttribute('id', 'differently')")
    b.click("#differently")
    b.wait("document.querySelector('#played .chart-again button')")


def pressed(b, box, words):
    """The button of `box` with these words, clicked."""
    b.js(f"void [...document.querySelectorAll('{box} button')].find((x) => x.innerText === {json.dumps(words)})"
         ".setAttribute('id', 'this-one')")
    b.click("#this-one")
    b.js("void document.querySelectorAll('#this-one').forEach((x) => x.removeAttribute('id'))")


def file_gone(web):
    """The song files are past their 7 days."""
    for upload in (web.home / "uploads").iterdir():
        if (upload / "upload.json").is_file():
            shutil.rmtree(upload)


@pytest.mark.parametrize("lyrics", [False, True])
def test_the_engine_chosen_in_the_panel_goes_all_the_way(web, monkeypatch, lyrics):
    """"New" chosen in "Chart it differently", then, for a chart with lyrics, "Without lyrics", then the song file asked
    for and dropped again: the chart is made by the new engine, and the panel says "New" in quotes (breaks: the engine lost
    at the lyrics, or at the file, so that the chart's own one charts it, with no word about it)."""
    from test_ui_remembered import first_engine
    first_engine(monkeypatch, OLD)
    b = web.open()
    web.chart("Glass Harbour")
    web.end("Glass Harbour")   # after it began: one that is over at once is shown twice, its panel gone the second time
    web.ended("Glass Harbour")
    if lyrics:
        [folder] = J.chart_folders(web.home)
        rec = J.read_report(folder)
        (folder / "report.json").write_text(json.dumps({**rec, "lyrics": {"lines": 2}}))
        b.wait("document.querySelector('#played .again-msg')")
        web.look("Glass Harbour")
    ask_differently(web, "Glass Harbour")
    assert b.text("#played .chart-again p").startswith('Which one this time? "New" charts the guitar anew; the one ')
    file_gone(web)
    pressed(b, "#played .chart-again", "New")
    if lyrics:
        b.wait("document.querySelector('#played .chart-again textarea')")
        pressed(b, "#played .chart-again", "Without lyrics")
    b.wait("!document.getElementById('again-drop').hidden")
    b.drag([web.song("Glass Harbour")])
    b.wait("state.queue.entries.length === 2")
    options = web.app.queue.snapshot_entries()[1]["options"]
    assert (options.get("engine"), options.get("seed")) == (NEW, 1)
    web.ended("Glass Harbour")


def test_a_chart_whose_engine_is_gone_offers_the_other(web, monkeypatch):
    """A chart by the new engine on a PC where its files are gone: "Chart it differently" still asks, with the one from
    0.5 alone, says why, and charts with it (breaks: the new one asked for at once, and refused each time; the bass said to
    stay)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    whole(monkeypatch, False)
    b.wait("document.querySelector('#played .again-msg')")
    web.look("Glass Harbour")
    ask_differently(web, "Glass Harbour")
    assert b.js("[...document.querySelectorAll('#played .chart-again button')].map((x) => x.innerText)") == [
        "The one from 0.5"]
    assert b.text("#played .chart-again p").startswith('"New" made this chart and cannot be chosen on this PC now, but the '
                                                       "one from 0.5 can chart its guitar and bass its own way. The drums")
    assert "The guitar and bass are charted again another way, as" in b.text("#played")
    pressed(b, "#played .chart-again", "The one from 0.5")
    b.wait("state.queue.entries.length === 2")
    options = web.app.queue.snapshot_entries()[1]["options"]
    assert options.get("engine") in (None, OLD) and options["seed"] == 1
    web.ended("Glass Harbour")


THE_REST = (". The drums and sections are found the same way, but changing to the other one can shift them a little. You get a "
            "new version beside this one.")


@pytest.mark.parametrize("first, parts, asked, buttons, words", [
    (NEW, "guitar drums", "guitar bass drums", ["New (as now)", "The one from 0.5"], 'Which one this time? "New" charts the '
     "guitar anew; the one from 0.5 charts it its own way and tries the bass, which is not in this chart"),
    (NEW, "bass drums", "guitar bass drums", ["New (as now)", "The one from 0.5"], 'Which one this time? "New" charts the '
     "bass anew; the one from 0.5 charts it its own way and tries the guitar, which is not in this chart"),
    (NEW, "drums", "guitar bass drums", ["The one from 0.5"],
     '"New" heard no guitar and no bass in this song, but the one from 0.5 can still try'),
    (NEW, "drums", "bass drums", ["The one from 0.5"],
     '"New" heard no bass in this song, but the one from 0.5 can still try'),
    (OLD, "guitar drums", "guitar bass drums", ["The one from 0.5 (as now)", "New"], 'Which one this time? "New" charts the '
     "guitar anew and tries the bass, which is not in this chart; the one from 0.5 charts only the guitar another way"),
    (OLD, "bass drums", "guitar bass drums", ["New"],
     '"New" charts the bass anew and tries the guitar, which is not in this chart'),
    (OLD, "drums", "guitar bass drums", ["New"],
     'The one from 0.5 heard no guitar and no bass in this song, but "New" can still try'),
    (NEW, "guitar bass drums", "guitar bass drums", ["New (as now)", "The one from 0.5"], 'Which one this time? "New" '
     "charts the guitar and bass anew; the one from 0.5 charts them its own way"),
    (NEW, "guitar drums", "guitar drums", ["New (as now)", "The one from 0.5"], 'Which one this time? "New" charts the '
     "guitar anew; the one from 0.5 charts it its own way"),
    (OLD, "bass", "bass", ["New"], '"New" charts the bass anew'),
    (OLD, "drums", "drums", None, None)])
def test_the_panel_says_what_each_engine_will_try(web, first, parts, asked, buttons, words):
    """"Chart it differently" in Your charts names only the parts that are in the chart, and those that its engine heard
    nothing in as what the other one tries (breaks: a bass that is not there "charted anew"; a part nobody hears of; drums
    asked for alone given a button)."""
    key = library(web, "Paper Lighthouse", ("drums",))
    folder = web.home / "library" / key / "The Placeholders - Paper Lighthouse"
    (folder / "report.json").write_text(json.dumps(heard_by(first, parts.split(), asked.split(), "asked")))
    b = web.open()
    b.wait("document.querySelector('#charts-list > li')")
    row = "[...document.querySelectorAll('#charts-list > li button')].map((x) => x.innerText)"
    assert ("Chart it differently" in b.js(row)) == bool(buttons)
    if buttons:
        pressed(b, "#charts-list > li", "Chart it differently")
        b.wait("document.querySelector('#charts-list .chart-again button')")
        assert b.js("[...document.querySelectorAll('#charts-list .chart-again button')].map((x) => x.innerText)") == buttons
        assert b.text("#charts-list .chart-again p") == words + THE_REST


def two_versions(web, first, second) -> None:
    """One song in Your charts as New's version 1 and the engine from 0.5's version 2, each (parts, asked)."""
    key = library(web, "Paper Lighthouse", ("drums",))
    name = "The Placeholders - Paper Lighthouse"
    there = web.home / "library" / key
    shutil.copytree(there / name, there / "v2" / name)
    for folder, engine, (parts, asked) in ((there / name, NEW, first), (there / "v2" / name, OLD, second)):
        (folder / "report.json").write_text(json.dumps(heard_by(engine, parts.split(), asked.split(), "asked")))


ALL_THREE = "guitar bass drums"


@pytest.mark.parametrize("first, second, panels", [
    (("drums", ALL_THREE), ("drums", ALL_THREE), ("Neither engine heard a guitar or a bass in this song.",) * 2),
    (("drums", "bass drums"), ("drums", "bass drums"), ("Neither engine heard a bass in this song.",) * 2),
    (("drums", ALL_THREE), ("drums", "bass drums"),   # the bass was tried by both, the guitar by New alone
     ('"New" heard no guitar and no bass in this song, but the one from 0.5 can still try the guitar' + THE_REST,
      "Neither engine heard a bass in this song.")),
    (("guitar drums", ALL_THREE), ("guitar drums", ALL_THREE),
     ('Which one this time? "New" charts the guitar anew; the one from 0.5 charts it its own way' + THE_REST,
      'Which one this time? "New" charts the guitar anew; the one from 0.5 charts only the guitar another way' + THE_REST)),
    (("drums", ALL_THREE), ("guitar drums", ALL_THREE),   # the one from 0.5 did hear a guitar
     ('"New" heard no guitar and no bass in this song, but the one from 0.5 can still try the guitar' + THE_REST,
      'Which one this time? "New" charts the guitar anew; the one from 0.5 charts only the guitar another way' + THE_REST))])
def test_the_page_offers_no_try_that_was_made_already(web, first, second, panels):
    """A song with a version by each engine: a part that both heard nothing in is no longer what the other one "tries", and
    where the drums are alone, and nothing is left to try, one sentence says so in place of the button (breaks: "can still
    try" where it did; the button in turns without end; a chart of drums with no word why)."""
    two_versions(web, first, second)
    b = web.open()
    b.wait("document.querySelectorAll('#charts-list > li').length === 2")
    for n, words in enumerate(panels, 1):
        li = f"[...document.querySelectorAll('#charts-list > li')].find((x) => x.innerText.includes('version {n}'))"
        button = f"[...{li}.querySelectorAll('button')].find((x) => x.innerText === 'Chart it differently')"
        if words.startswith("Neither"):
            assert words in b.js(f"{li}.innerText") and not b.js(f"!!{button}")
            continue
        assert "Neither engine" not in b.js(f"{li}.innerText")
        b.js(f"{button}.click()")
        b.wait(f"{li}.querySelector('.chart-again button')")
        assert b.js(f"{li}.querySelector('.chart-again p').innerText") == words


def test_a_chart_of_drums_alone_says_when_neither_engine_heard_more(web):
    """The Done screen of version 2, after New's version 1 had the drums alone too: the one sentence and no button (break:
    '"New" can still try the guitar and bass')."""
    two_versions(web, ("drums", ALL_THREE), ("drums", ALL_THREE))
    b = web.open()
    b.wait("document.querySelectorAll('#charts-list > li').length === 2")
    [ref] = [c["id"] for c in web.app.library()["charts"] if c["version"] == 2]
    b.js(f"look({json.dumps(ref)})")
    b.wait("!document.getElementById('played').hidden")
    assert "Neither engine heard a guitar or a bass in this song." in b.text("#played")
    assert "still try" not in b.text("#played") and "Chart it differently" not in b.text("#played")


@pytest.mark.parametrize("new_here", [True, False])
def test_neither_engine_is_not_said_before_new_has_tried(web, monkeypatch, new_here):
    """A drums-only chart by the engine from 0.5, and New never tried: the sentence is not there, and the button only where
    New is (break: "Neither engine heard a guitar or a bass" on every such chart; on a PC without New it stands alone)."""
    whole(monkeypatch, new_here)
    key = library(web, "Paper Lighthouse", ("drums",))
    folder = web.home / "library" / key / "The Placeholders - Paper Lighthouse"
    (folder / "report.json").write_text(json.dumps(heard_by(OLD, ("drums",), ALL, "asked")))
    b = web.open()
    b.wait("document.querySelector('#charts-list > li')")
    said = b.text("#charts-list > li")
    assert "Paper Lighthouse" in said and "Neither engine" not in said
    assert ("Chart it differently" in said) == new_here


def test_the_done_screen_names_only_what_is_left_to_try(web):
    """The Done screen of New's drums-only version 1, after the one from 0.5 heard no bass but was never asked for a guitar:
    its line and its panel name the guitar alone (breaks: "can still try the guitar and bass" on either)."""
    two_versions(web, ("drums", ALL_THREE), ("drums", "bass drums"))
    b = web.open()
    b.wait("document.querySelectorAll('#charts-list > li').length === 2")
    [ref] = [c["id"] for c in web.app.library()["charts"] if c["version"] == 1]
    b.js(f"look({json.dumps(ref)})")
    b.wait("document.querySelector('#played .again-msg')")
    assert ("Not as you like it? The one from 0.5 can still try the guitar, as a new version beside this one."
            in b.text("#played"))
    pressed(b, "#played", "Chart it differently")
    b.wait("document.querySelector('#played .chart-again button')")
    assert b.text("#played .chart-again p") == ('"New" heard no guitar and no bass in this song, but the one from 0.5 can '
                                                "still try the guitar" + THE_REST)


def test_a_pc_without_new_promises_no_second_try(web, monkeypatch):
    """New's guitar chart on a PC where New is gone, and the one from 0.5 has heard no bass either: the panel offers it for
    the guitar alone (break: "and try the bass")."""
    whole(monkeypatch, False)
    two_versions(web, ("guitar drums", ALL_THREE), ("guitar drums", ALL_THREE))
    b = web.open()
    b.wait("document.querySelectorAll('#charts-list > li').length === 2")
    first = "[...document.querySelectorAll('#charts-list > li')].find((x) => x.innerText.includes('version 1'))"
    b.js(f"[...{first}.querySelectorAll('button')].find((x) => x.innerText === 'Chart it differently').click()")
    b.wait("document.querySelector('.chart-again button')")
    assert b.text("#charts-list .chart-again p") == ('"New" made this chart and cannot be chosen on this PC now, but the one '
                                                     "from 0.5 can chart its guitar its own way" + THE_REST)


def test_a_chart_with_one_part_says_so_where_it_is_charted_again(web, monkeypatch):
    """A chart by New with the guitar alone, as it heard no bass: the Done screen names the guitar alone, and on a PC where
    New is gone the panel says that the one from 0.5 tries the bass (breaks: "The guitar and bass are charted again"; a
    bass that nobody hears of)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("document.querySelector('#played .again-msg')")
    [folder] = (web.home / "library").glob("*/*")
    (folder / "report.json").write_text(json.dumps(heard_by(NEW, ("guitar", "drums"), ALL, "asked")))
    whole(monkeypatch, False)
    web.look("Glass Harbour")
    b.wait("document.getElementById('played').innerText.includes('The guitar is charted')")
    assert ("Not as you like it? The guitar is charted again another way, as a new version beside this one."
            in b.text("#played"))
    ask_differently(web, "Glass Harbour")
    assert b.text("#played .chart-again p") == (
        '"New" made this chart and cannot be chosen on this PC now, but the one from 0.5 can chart its guitar its own way '
        "and try the bass, which is not in this chart" + THE_REST)


def test_drums_alone_are_charted_again_with_the_one_from_0_5(web):
    """The new engine heard no guitar and no bass: the Done screen says what the other one can do, and one press charts the
    song with it, every part asked for (breaks: no button; "The  is charted again"; the drums alone asked for)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("document.querySelector('#played .again-msg')")
    [folder] = (web.home / "library").glob("*/*")
    (folder / "report.json").write_text(json.dumps(heard_by(NEW, ("drums",), ALL, "asked")))
    web.look("Glass Harbour")
    b.wait("document.getElementById('played').innerText.includes('still try')")
    assert ("Not as you like it? The one from 0.5 can still try the guitar and bass, as a new version beside this one."
            in b.text("#played"))
    ask_differently(web, "Glass Harbour")
    pressed(b, "#played .chart-again", "The one from 0.5")
    b.wait("state.queue.entries.length === 2")
    options = web.app.queue.snapshot_entries()[1]["options"]
    assert options["instruments"] == list(ALL) and options.get("engine") in (None, OLD) and options["seed"] == 1
    web.ended("Glass Harbour")


def test_the_way_on_keeps_its_engine_when_the_file_is_asked_for(web):
    """"Chart it with the one from 0.5" after a failure, and the song file is past its 7 days: dropped again, the song is
    charted by the one from 0.5 (break: by the new engine, which fails again)."""
    b = web.open()
    filled(web, "Glass Harbour")
    tick(b, "engine", NEW)
    b.click("#chart-top")
    web.charting()
    web.end("Glass Harbour", str(F.NoBeatFound()))
    web.ended("Glass Harbour", "not_finished")
    b.wait("document.querySelector('#retry-row .retry-engine')")
    web.not_ended("Glass Harbour")
    file_gone(web)
    b.click("#retry-row .retry-engine")
    b.wait("!document.getElementById('again-drop').hidden")
    b.drag([web.song("Glass Harbour")])
    web.charting()
    assert sent(web, "Glass Harbour").get("engine") in (None, OLD) and len(web.app.queue.snapshot()["entries"]) == 1
    web.end("Glass Harbour")
    web.ended("Glass Harbour")


def test_best_is_back_with_the_one_from_0_5(web):
    """Best kept from a song by the one from 0.5, then a song by "New": the next form's line says nothing of Best, and
    with the one from 0.5 ticked again Best is ticked, sent, and still kept (break: Quick there, sent, and kept over it)."""
    remembered.keep(web.home, {"engine": OLD, "takes": 4})
    remembered.keep(web.home, {"engine": NEW})
    b = web.open()
    filled(web, "Glass Harbour")
    assert "Best" not in b.text("#last-time-words") and b.js("readOptions().takes || null") is None
    tick(b, "engine", OLD)
    assert b.js("document.getElementById('options').elements.how.value") == "best" and shown(b, "choice") == ["choice"]
    b.click("#chart-top")
    web.charting()
    assert sent(web, "Glass Harbour").get("takes") == 4
    assert remembered.form(web.home)["values"]["how"] == "best"
    web.end("Glass Harbour")
    web.ended("Glass Harbour")


# every credit in the page: its words, its link, and whether a person can see it: laid out, visible, not see-through (its
# own opacity and those around it), its colour apart from what is behind it, and inside the window's width
SEEN = """[...document.querySelectorAll('a.credit')].map((a) => {
  const rgb = (c) => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const light = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  let behind = null, clear = 1;
  for (let e = a; e; e = e.parentElement) {
    const s = getComputedStyle(e);
    clear *= Number(s.opacity);
    if (!behind && rgb(s.backgroundColor)[3] === 1) behind = rgb(s.backgroundColor);
  }
  const own = rgb(getComputedStyle(a).color), r = a.getBoundingClientRect();
  const [hi, lo] = [light(own), light(behind || [255, 255, 255])].sort((x, y) => y - x);
  return { words: a.innerText, link: a.href, contrast: (hi + 0.05) / (lo + 0.05),
    seen: a.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && clear === 1 && own[3] === 1 &&
      r.width > 50 && r.height > 8 && r.left >= 0 && r.right <= innerWidth }; })"""


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("width", [1280, 420])
def test_the_credit_is_seen_in_the_page(web, monkeypatch, width, dark):
    """"Built with Autochart" where a person can read it, beside the choice and at the page's foot, at both widths, light
    and dark, with either engine ticked, with the drums alone, and on a PC without the new engine's files; and nothing
    makes the page wider than its window (breaks: hidden, see-through or in the background's colour, in any of these; the
    page scrolling sideways on a narrow window)."""
    b = web.open(width=width, dark=dark)

    def seen(n):
        got = b.js(SEEN)
        assert len(got) == 2 and all((c["words"], c["link"]) == ("Built with Autochart", "https://github.com/dvar0/autochart")
                                     for c in got[-n:]), got
        assert [c["seen"] for c in got] == [False] * (2 - n) + [True] * n and all(c["contrast"] >= 4.5 for c in got[-n:]), got
        assert b.js(WIDE)

    seen(1)
    filled(web, "Glass Harbour")
    for engine in (OLD, NEW):
        tick(b, "engine", engine)
        seen(2)
    side = b.js("[...document.querySelectorAll('#engine a.credit, #engine legend')].map((x) => x.getBoundingClientRect().top)")
    assert 0 < side[1] - side[0] < 350
    for part in ("guitar", "bass"):
        tick(b, "instruments", part)
    seen(2)
    whole(monkeypatch, False)
    b = web.open(width=width, dark=dark)
    filled(web, "Moth Parade")
    assert shown(b, "engine-lost")
    seen(2)
