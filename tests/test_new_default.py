"""0.6.0's new default, the new engine, seen from what a person meets: the command line that the page gives each song,
which always names its engine; who charts when the files are not there; the header's line on what the graphics card does;
doctor's lines; one version in every place that says it, and the build beside it; and how two charts of one song are told
apart in Clone Hero. The engines are stand-ins; made-up names only."""
import json
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

import songcharter
from songcharter import clonehero
from songcharter import device as D
from songcharter.ui import jobs as J
from songcharter.ui import remembered
from songcharter.ui import server as S

sys.path.insert(0, str(Path(__file__).parent))
from test_ui_engine import (A, FIRST, NEW, OLD, V1, engines, filled, send, shown, tick, told, two, web, whole)  # noqa: E402,F401
from test_ui_browser import browser, made, page  # noqa: E402,F401
from test_ui_feedback import get, lib, post, wait_idle  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------------------------------------ who charts a song

@pytest.mark.parametrize("engine", [OLD, NEW])
def test_the_pages_command_line_always_names_the_engine(engine, tmp_path):
    """Every song the page charts names its engine to `songcharter chart`, the one from 0.5 too, now that the command
    line's own default is the new one (break: the one from 0.5 left out, so that its songs are charted by New)."""
    from songcharter import cli
    cmd = J.chart_command(tmp_path / "a.wav", tmp_path / "Out", J.parse_options({"engine": engine}), None)
    assert told(cmd) == engine
    # ... and the real command line reads it so
    asked = []

    def chart(song, out, options, events=None):
        asked.append(options.engine)
        raise songcharter.errors.InputError("enough")
    with pytest.MonkeyPatch.context() as m:
        m.setattr("songcharter.pipeline.chart", chart)
        cli.main(cmd[cmd.index("chart"):])
    assert asked == [engine]
    assert told(J.chart_command(tmp_path / "a.wav", tmp_path / "Out", J.parse_options({}), None)) == OLD   # an old entry


def test_a_new_song_from_the_form_goes_to_the_new_engine(web):
    """Nothing chosen: the form has "New" ticked, sends it, the child's command line names it, and the list, the Done
    screen and Your charts say so (breaks: the form's first left at the one from 0.5; a chart nobody is named for)."""
    b = web.open()
    filled(web, "Glass Harbour")
    assert b.js("document.getElementById('engine-new').checked")
    b.click("#chart-top")
    web.charting()
    entry = web.entry("Glass Harbour")
    kept = next(e for e in web.app.queue.snapshot_entries() if e["id"] == entry["id"])
    assert kept["options"]["engine"] == NEW and entry["engine"] == NEW
    b.wait("document.querySelector('#queue-list') && document.querySelector('#queue-list').textContent"
           ".includes('(guitar and bass: New)')")
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("document.getElementById('done-version').innerText === 'Guitar and bass: New.'")
    b.wait("document.querySelector('#charts-list .chart-facts')")
    assert b.js("document.querySelector('#charts-list .chart-facts').innerText").split(" · ")[1] == "guitar and bass: New"


def test_several_songs_from_the_form_go_to_the_new_engine(web):
    """Three songs dropped together, nothing chosen: each one is sent with New, which is ticked, and its child is told so
    (break: the shared form leaves the engine out, which means the one from 0.5 to the server)."""
    b = web.open()
    songs = tuple(web.made.songs)[:3]
    filled(web, *songs)
    assert b.js("document.getElementById('engine-new').checked")
    b.click("#chart-top")
    web.charting()
    b.wait("state.queue.entries.length === 3")
    kept = [e["options"] for e in web.app.queue.snapshot_entries()]
    assert [o.get("engine") for o in kept] == [NEW] * 3
    assert [told(J.chart_command(Path("a.wav"), Path("Out"), J.parse_options(o), None)) for o in kept] == [NEW] * 3
    assert [web.entry(n)["engine"] for n in songs] == [NEW] * 3


def test_the_files_not_there_the_page_says_who_charts(web, monkeypatch):
    """The new engine's files are not there: the one from 0.5 is ticked, the line says that it charts and what to do for
    the new one, the child is told the one from 0.5 by name, and the finished chart says it (breaks: silence; the song
    sent with no engine named to a command line whose default is the new one)."""
    whole(monkeypatch, False)
    b = web.open()
    b.wait("document.getElementById('guitar').innerText !== ''")
    assert b.text("#guitar") == ("The GPU separates the instruments and finds the drums. The one from 0.5 charts the "
                                 "guitar on the GPU.")
    filled(web, "Glass Harbour")
    line = b.text("#engine-lost")
    assert 'Until it is, "The one from 0.5" charts your songs.' in line and "paste the install line again" in line
    assert not b.js("document.getElementById('engine-new').checked")
    b.click("#chart-top")
    web.charting()
    entry = web.entry("Glass Harbour")
    options = next(e["options"] for e in web.app.queue.snapshot_entries() if e["id"] == entry["id"])
    assert told(J.chart_command(Path("a.wav"), Path("Out"), J.parse_options(options), None)) == OLD
    assert entry["engine"] == OLD
    web.end("Glass Harbour")
    web.ended("Glass Harbour")
    b.wait("document.getElementById('done-version').innerText === 'Guitar and bass: the one from 0.5.'")


def test_a_song_that_waited_in_0_5_1_is_charted_as_it_was_asked(two):
    """The queue of 0.5.1, whose entries name no engine: 4 takes by the old one, by name on the child's command line, and
    said on its row before it starts; nothing of it is new (breaks: the waiting song charted by the new engine, whose
    command line has no takes, or refused)."""
    entry = {"id": "0123456789ab", "run": 1, "upload": {"id": A, "name": "First Song.wav", "seconds": 245.0},
             "options": {"instruments": ["guitar", "bass", "drums"], "levels": ["expert"], "solos": "labels", "takes": 4,
                         "device": "auto", "preview": True, "stems": False, "one_audio": False}, "estimate": None,
             "state": "waiting", "job": None, "lyrics": False, "job_state": None, "added": 1.0, "started": None,
             "ended": None, "closing": None}
    (two.home / "state").mkdir(exist_ok=True)
    (two.home / "state" / "queue.json").write_text(json.dumps({"version": 1, "run": 1, "entries": [entry]}))
    app = S.App(two.home, jobs=two.app.jobs, log=S.Log(None, console=lambda t: None), report=lambda: {},
                cache_root=two.root)
    try:
        [row] = app.queue.snapshot()["entries"]
        assert (row["state"], row["engine"]) == ("waiting", OLD)
        assert remembered.FIRST_ENGINE == NEW and app.last()["values"]["engine"] == NEW   # his next new song
        app.queue.carry_on()
        wait_idle(app)
        assert told(two.commands[-1]) == OLD and "--takes=4" in two.commands[-1]
        assert engines(two.home)[1] == OLD
    finally:
        app.queue.shutdown()


# ------------------------------------------------------------------------------------------------ what the card does

@pytest.mark.parametrize("status, line", [
    ({"device": {"chosen": "cuda"}, "guitar_device": "cuda", "new_engine": True},
     'The GPU separates the instruments and finds the drums. "New" charts the guitar and bass on the CPU.'),
    ({"device": {"chosen": "cuda"}, "guitar_device": "cpu", "guitar_reason": "made up", "new_engine": True},
     'The GPU separates the instruments and finds the drums. "New" charts the guitar and bass on the CPU. The one from '
     "0.5 charts the guitar on the CPU: made up"),
    ({"device": {"chosen": "cuda"}, "guitar_device": "cuda", "new_engine": False},
     "The GPU separates the instruments and finds the drums. The one from 0.5 charts the guitar on the GPU."),
    ({"device": {"chosen": "cpu", "reason": "no NVIDIA GPU found"}, "guitar_device": "cpu", "guitar_reason": "no GPU",
      "new_engine": True}, "")])   # "CPU mode: no NVIDIA GPU found" stands above it
def test_the_header_says_what_the_graphics_card_does(web, status, line):
    """The header's second line is true of the engine that charts when nobody chooses (break: "guitar on the GPU", which
    is the one from 0.5's alone)."""
    b = web.open()
    b.wait("document.getElementById('version').innerText !== ''")
    b.js(f"void renderStatus({json.dumps(status)})")
    assert b.text("#guitar") == line and "guitar on the GPU" not in b.text("header").replace(
        "charts the guitar on the GPU", "")


def test_the_status_says_whether_the_new_engine_is_whole_and_which_build_this_is(two, monkeypatch):
    monkeypatch.setattr(S, "BUILD", "0123456789")
    st = get(two, "/api/status")[1]
    assert (st["version"], st["build"], st["new_engine"]) == (songcharter.__version__, "0123456789", True)
    whole(monkeypatch, False)
    assert get(two, "/api/status")[1]["new_engine"] is False


@pytest.mark.parametrize("build, foot", [("0123456789", f"songcharter {songcharter.__version__}, build 0123456789"),
                                         ("", f"songcharter {songcharter.__version__}")])
def test_the_pages_foot_names_the_build(web, monkeypatch, build, foot):
    """What the page shows, not only what the server answers: the one place where he sees whether he has the candidate or
    the release (break: the version alone)."""
    monkeypatch.setattr(S, "BUILD", build)
    b = web.open()
    b.wait("document.getElementById('version').innerText !== ''")
    assert b.text("#version") == foot


def test_doctor_names_the_build_and_who_charts():
    """doctor says which build this is, and both engines, the default one first; without its files, who charts instead
    (breaks: "guitar: on the GPU", true of the one from 0.5 alone; a candidate nobody can tell from the release)."""
    from test_device import doctor_report
    r = {**doctor_report(), "build": "0123456789", "new_engine": {"ready": True, "error": None}}
    lines = D.summary(r)
    at = lines.index("the new engine: ready, guitar and bass on the CPU")
    assert lines[1] == "build: 0123456789" and lines[at + 1] == "the engine from 0.5: its guitar on the GPU"
    lines = D.summary({**r, "build": "", "new_engine": {"ready": False, "error": "made up"}})
    assert ("the new engine: not whole here, so the page charts with the one from 0.5 until it is: made up") in lines
    assert not any(line.startswith("build:") for line in lines)


# ------------------------------------------------------------------------------------------------ the version

def test_the_diagnostics_name_the_build(tmp_path, monkeypatch):
    """What is sent when something is wrong: a candidate and the release after it have the same version."""
    from songcharter import diagnostics
    for build, first in (("0123456789", "songcharter 0.6.0 (build 0123456789) diagnostics, made "),
                         ("", "songcharter 0.6.0 diagnostics, made ")):
        monkeypatch.setattr(diagnostics, "BUILD", build)
        out = diagnostics.bundle(tmp_path / "home", tmp_path / f"d{build}.zip", cache_root=tmp_path / "cache",
                                 report=lambda: {}, clonehero_info=lambda home: {})
        with zipfile.ZipFile(out) as z:
            assert z.read("MANIFEST.txt").decode("utf-8").startswith(first)


def test_the_version_is_one():
    """The three places that say it agree, and docs/CHANGES.md's newest entry is this version's (or Next, once work goes
    on after a release): the page says it, build.sh builds it, the update notice compares it (break: any one of them
    left behind)."""
    v = songcharter.__version__
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    locked = [p["version"] for p in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
              if p["name"] == "songcharter"]
    assert project == v and locked == [v]
    newest = re.search(r"^## (.+)$", (ROOT / "docs" / "CHANGES.md").read_text(encoding="utf-8"), re.M)[1]
    assert newest in (v, "Next")


def test_a_build_knows_its_commit_and_a_checkout_does_not(tmp_path):
    """`git archive`, which build.sh runs, writes the commit into songcharter/__init__.py; the checkout's own file has
    none (breaks: .gitattributes gone, so that no build can be told from another of its version; a placeholder shown to
    a person)."""
    assert songcharter.BUILD == "" and songcharter._COMMIT.startswith("$Format")
    def git(*args, **kw):
        return subprocess.run(["git", "-C", str(tmp_path / "r"), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], check=True, capture_output=True, **kw).stdout
    (tmp_path / "r" / "songcharter").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(tmp_path / "r")], check=True)
    for name in ("songcharter/__init__.py", ".gitattributes"):
        (tmp_path / "r" / name).write_bytes((ROOT / name).read_bytes())
    git("add", "-A")
    git("commit", "-q", "-m", "made up")
    head = git("rev-parse", "HEAD").decode().strip()
    subprocess.run(["tar", "-xf", "-", "-C", str(tmp_path)], input=git("archive", "--prefix=out/", "HEAD"), check=True)
    said = subprocess.run([sys.executable, "-c", "import songcharter as s; print(s.BUILD, s.__version__)"],
                          cwd=tmp_path / "out", capture_output=True, text=True, check=True,
                          env={"PYTHONPATH": str(tmp_path / "out"), "PATH": "/usr/bin:/bin"}).stdout.split()
    assert said == [head[:10], songcharter.__version__]


# ------------------------------------------------------------------------------------------------ told apart in the game

def built(folder: Path, title: str, notes: str, song: str = "0" * 16) -> Path:
    folder.mkdir(parents=True)
    (folder / "song.ini").write_text(f"[song]\nname = {title}\nartist = Made-Up Band\ncharter = songcharter\n")
    (folder / "notes.chart").write_text(notes)
    (folder / "report.json").write_text(json.dumps({"pipeline": {"song": song}}))
    return folder


def in_the_game(songs: Path) -> dict:
    """What Clone Hero's list shows of each folder in Songs: {folder: its song.ini's name}."""
    return {f.name: re.search(r"^name = (.*)$", (f / "song.ini").read_text(), re.M)[1] for f in sorted(songs.iterdir())}


def test_two_charts_of_one_song_beside_each_other_in_clone_hero(tmp_path):
    """Another chart of the same song file takes the first one's place in Clone Hero: Install asks before it replaces,
    and "Keep both" is not a way for it (it is one for another file of the song, whose two charts then have one name in
    the game's list). A word added to the title in the form gives the second chart a name of its own, in the list and as
    its folder, with no question at Install, and the first stays: what the owner's steps say to do to compare two
    engines (break: the older chart gone when the new one is installed)."""
    songs, home = tmp_path / "Songs", tmp_path / "home"
    songs.mkdir()
    old = built(tmp_path / "a" / "Made-Up Band - Blue Zib", "Blue Zib", "old")
    new = built(tmp_path / "b" / "Made-Up Band - Blue Zib", "Blue Zib", "new")
    named = built(tmp_path / "c" / "Made-Up Band - Blue Zib NEW", "Blue Zib NEW", "new")
    clonehero.install(old, songs, home)
    for keep_both in (False, True):
        with pytest.raises(clonehero.Exists) as e:
            clonehero.install(new, songs, home, keep_both=keep_both)
        assert e.value.relation == "same"
    clonehero.install(named, songs, home)
    assert in_the_game(songs) == {"Made-Up Band - Blue Zib": "Blue Zib", "Made-Up Band - Blue Zib NEW": "Blue Zib NEW"}
    assert (songs / "Made-Up Band - Blue Zib" / "notes.chart").read_text() == "old"
    another = built(tmp_path / "d" / "Made-Up Band - Blue Zib", "Blue Zib", "another file's", song="1" * 16)
    clonehero.install(another, songs, home, keep_both=True)
    assert in_the_game(songs)["Made-Up Band - Blue Zib (2)"] == "Blue Zib"
