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
from songcharter.engines import fretformer3 as F
from songcharter.ui import estimate, feedback, remembered
from songcharter.ui import jobs as J
from songcharter.ui import server as S

sys.path.insert(0, str(Path(__file__).parent))
from test_ui_feedback import (A, B, DRUMS, FIRST, V1, V2, by_id, chart, get, lib, post, report, song_upload,  # noqa: E402,F401
                              wait_idle)
from test_ui_browser import browser, made, page  # noqa: E402,F401

OLD, NEW = remembered.ENGINES
CREDIT = re.compile(r'<a class="credit" href="https://github\.com/dvar0/autochart" target="_blank" rel="noopener">'
                    r"Built with Autochart</a>")
# the stand-in chart: a song folder whose report says which engine made it, as pipeline.folder_record does. Beside
# the program, a file "fail" holds the words it fails with, and it waits while a file "hold" is there
CHART = r'''
import json, os, sys, time
out = sys.argv[1]
args = dict(a[2:].split("=", 1) for a in sys.argv[2:] if a.startswith("--") and "=" in a)
def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n"); sys.stderr.flush()
ev(event="plan", stages=["guitar"])
fail, hold = (os.path.join(os.path.dirname(sys.argv[0]), n) for n in ("fail", "hold"))
while os.path.exists(hold):
    time.sleep(0.02)
if os.path.exists(fail):
    ev(event="error", kind="input", exit=2, message=open(fail).read())
    sys.exit(2)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "notes.chart"), "w").write("[Song]\n{\n}\n// " + json.dumps(args) + "\n")
open(os.path.join(out, "song.ini"), "w").write("[song]\nname = First Song\nartist = Made-Up Band\ncharter = songcharter\n")
new = {"fretformer3": {"version": "made-up-3"}} if args.get("engine") == "fretformer3" else {}
json.dump({"gate": {"ok": True}, "config": {"parts": [{"instrument": p} for p in args["instruments"].split(",")],
           "levels": ["expert"], "metadata": {"name": "First Song", "artist": "Made-Up Band"}},
           "audio": {"duration": 200.0}, "lead_in": {"pad_seconds": 2.5},
           "pipeline": {"seed": int(args.get("seed", "0")), **new}}, open(os.path.join(out, "report.json"), "w"))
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
    assert out_of(two.commands[-1]) == str(two.first) and not any(a.startswith("--engine") for a in two.commands[-1])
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
    with the same engine is already in the list; the list says which is which, and nothing of a song that is there once
    (breaks: the second engine refused as "already in the list"; both to one folder)."""
    song_upload(two.home, B, "Other.wav")
    (two.tmp / "hold").write_text("")
    got = [send(two, e) for e in (OLD, NEW)]
    assert [g[0] for g in got] == [202, 202] and [J.entry_seed(g[2]) for g in got] == [0, 2]
    for engine in (OLD, NEW, None):   # None: a tab from before there were two
        status, answer, _ = send(two, engine)
        assert status == 400 and answer["error"].startswith("This song is already in the list"), engine
    assert send(two, NEW, upload=B)[0] == 202
    entries = get(two, "/api/queue")[1]["entries"]
    assert [e["engine"] for e in entries] == [OLD, NEW, None] and [e["version"] for e in entries] == [1, 3, 1]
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
    assert "--takes=4" in two.commands[-1] and not any(a.startswith("--engine") for a in two.commands[-1])
    send(two, NEW)
    wait_idle(two.app)
    for chart_id, engine in ((V1, OLD), (f"{A}:{FIRST}:v3", NEW)):
        assert post(two, by_id(chart_id, "/again"), {})[0] == 202
        wait_idle(two.app)
        assert (f"--engine={NEW}" in two.commands[-1]) is (engine == NEW)
    entry = get(two, "/api/queue")[1]["entries"][0]
    assert {"id", "run", "name", "state", "version", "job", "estimate", "error", "lyrics", "lyrics_lost", "gpu"} <= set(entry)


# ------------------------------------------------------------------------------------------------ afterwards

def test_the_library_says_which_engine_and_what_is_possible(two, monkeypatch):
    """Each chart's engine, the engines it can be charted again with (its own first), and `both` only for a song that has
    a chart by each; the old engine only where a guitar makes a difference; without the new engine's files it is in no
    list (breaks: the engine said for every chart; the new one offered without its files; a drums-only chart charted
    again)."""
    chart(two.home, A, FIRST, 3000, version=3, rec=new_report(seed=2))
    chart(two.home, B, "Bass Song", 4000, rec=report(parts=("bass", "drums")))
    by = {c["id"]: (c["engine"], c["again"], c["both"]) for c in get(two, "/api/library")[1]["charts"]}
    assert by == {V1: (OLD, [OLD, NEW], True), V2: (OLD, [OLD, NEW], True), f"{A}:{FIRST}:v3": (NEW, [NEW, OLD], True),
                  f"{B}:Bass Song": (OLD, [NEW], False), f"{B}:{DRUMS}": (None, [], False)}
    lib_ = get(two, by_id(V1, "/results"))[1]["library"]
    assert (lib_["engine"], lib_["again"], lib_["both"]) == (OLD, [OLD, NEW], True)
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
    assert "--takes=4" in two.commands[-1] and not any(a.startswith("--engine") for a in two.commands[-1])
    assert engines(two.home) == {1: OLD, 2: OLD, 3: NEW, 4: OLD}
    status, answer = post(two, by_id(V1, "/again"), {"engine": "kazoo"})
    assert status == 400 and "fretformer2 or fretformer3" in answer["error"]
    assert "no guitar part" in post(two, by_id(f"{B}:{DRUMS}", "/again"), {"engine": NEW})[1]["error"]
    whole(monkeypatch, False)
    status, answer = post(two, by_id(V1, "/again"), {"engine": NEW})
    assert (status, answer) == (400, {"error": S.NO_NEW + S.GET_NEW})
    assert post(two, by_id(f"{A}:{FIRST}:v3", "/again"), {})[1]["error"] == S.NO_NEW + S.GET_NEW
    assert json.loads((two.home / "state" / "versions.json").read_text()) == {A: 3}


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


def test_a_folder_changed_by_hand_is_said_for_either_engine(two, monkeypatch):
    """The form's line "You changed files in this song's chart folder" is about the charts a song sent from it can
    replace: each engine's first one, not a later version (breaks: silence for the new engine's chart; the line for a
    version nobody replaces)."""
    from songcharter import assemble
    chart(two.home, A, FIRST, 3000, version=3, rec=new_report(seed=2))
    changed = set()
    monkeypatch.setattr(assemble, "as_built", lambda folder: Path(folder).parent.name not in changed)
    assert J.edited_by_hand(two.home, A) is False
    changed.add("v2")
    assert J.edited_by_hand(two.home, A) is False
    changed.add("v3")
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
                                    "stems": False, "engine": remembered.FIRST_ENGINE,
                                    "how": "best" if remembered.FIRST_ENGINE == OLD else "quick"}
    assert next(c for c in app.library()["charts"] if c["id"] == V1)["rating"] == 4
    [shown] = app.queue.snapshot()["entries"]
    assert (shown["state"], shown["version"], shown["other"], shown["engine"]) == ("waiting", 1, None, None)
    app.queue.carry_on()
    wait_idle(app)
    assert "--takes=4" in two.commands[-1] and not any(a.startswith("--engine") for a in two.commands[-1])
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


def test_two_charts_of_one_song_say_who_made_them(web, monkeypatch):
    """A song with one chart says nothing of an engine; charted differently with the other one, asked for in the panel,
    both rows of Your charts and the Done screen say which made it, and the list's rows too (breaks: the engine said of
    every chart; the panel sending the chart's own engine; two charts nobody can tell apart)."""
    from test_ui_remembered import first_engine
    first_engine(monkeypatch, OLD)   # whose chart is the first here
    b = web.open()
    web.end("Glass Harbour")
    web.chart("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("document.querySelector('#played .again-msg')")
    facts = "[...document.querySelectorAll('#charts-list .chart-facts')].map((f) => f.innerText)"
    b.wait(f"{facts}.length === 1")
    assert "guitar and bass" not in b.js(facts)[0] and shown(b, "done-version") == []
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


@pytest.mark.parametrize("width", [1280, 420])
def test_the_credit_is_seen_in_the_page(web, width):
    """"Built with Autochart" in the window beside the choice, and at the page's foot, at both widths, and nothing makes
    the page wider than its window (breaks: hidden by a style; the page scrolling sideways on a narrow one)."""
    b = web.open(width=width)
    seen = "[...document.querySelectorAll('a.credit')].filter((a) => a.checkVisibility()).map((a) => [a.innerText, a.href])"
    credit = ["Built with Autochart", "https://github.com/dvar0/autochart"]
    assert b.js(seen) == [credit]
    filled(web, "Glass Harbour")
    assert b.js(seen) == [credit, credit] and b.js(WIDE)
    side = b.js("[...document.querySelectorAll('#engine a.credit, #engine legend')].map((x) => x.getBoundingClientRect().top)")
    assert 0 < side[1] - side[0] < 300
