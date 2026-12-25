"""M8-13, "Your charts": every chart in the library on the page (jobs.library, GET /api/library, the routes by a
chart's id, the page's list). Made-up names only."""
import errno
import http.client
import json
import os
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import pytest

from songcharter import cache, clonehero, package, pipeline, wsl
from songcharter.ui import jobs as J
from songcharter.ui import server as S

DOCTOR = {"device": {"chosen": "cpu", "reason": "no NVIDIA GPU found"}, "gpu": None, "guitar_device": "cpu",
          "guitar_reason": "no GPU", "notes": [], "ok": True, "cpu": {"logical": 4, "threads_default": 3},
          "problems": [], "components": {}}
A, B, C, D, F = "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb", "cccccccccccccccc", "dddddddddddddddd", "ffffffffffffffff"
E, G = "eeeeeeeeeeeeeeee", "9999999999999999"
# report.json files that are JSON of the wrong shape (M8-13's review F2): each "can't be read", never a 500
SHAPES = {"Made-Up Band - Shape 1": {"gate": {}}, "Made-Up Band - Shape 2": [],
          "Made-Up Band - Shape 3": {"gate": {"ok": "yes"}}, "Made-Up Band - Shape 4": {"gate": None}}
FIRST = "Made-Up Band - First Song"
SECOND = "Other Made-Up Band - Second Song.failed"
DAMAGED = "Made-Up Band - Damaged"
OLD = "Made-Up Band - Old Song"
SPLIT = ("song.ogg", "guitar.ogg", "bass.ogg", "drums.ogg")


def chart(home, key, name, when, *, ok=True, files=("song.ogg",), audio_files=None, ini=None, report=None):
    folder = home / "library" / key / name
    folder.mkdir(parents=True)
    for f in files:
        (folder / f).write_bytes(b"OggS" + bytes(16))
    (folder / "notes.chart").write_text("[Song]\n{\n}\n", encoding="utf-8")
    if ini is not None:
        (folder / "song.ini").write_text(ini, encoding="utf-8")
    rec = {"gate": {"ok": ok}, **({"audio_files": list(audio_files)} if audio_files is not None else {})}
    (folder / "report.json").write_text(report if report is not None else json.dumps(rec), encoding="utf-8")
    os.utime(folder / "report.json", (when, when))
    return folder


def work(root, key, made: Path, preview=True):
    """A work folder for the song with this key whose pipeline.json says its last chart is `made`."""
    folder = root / "work" / f"song-{key}"
    folder.mkdir(parents=True)
    cache.mark(folder, Path("song.wav"), key, None)
    if preview:
        (folder / "preview").mkdir()
        (folder / "preview" / "overview.png").write_bytes(b"\x89PNG\r\n\x1a\nmade-up")
    (folder / "pipeline.json").write_text(json.dumps({"assemble": {"folder": str(made), "ok": True},
                                                      "preview": {"ok": preview, "flags": [], "remarks": []}}),
                                          encoding="utf-8")
    return folder


def made_up_library(home: Path, root: Path) -> SimpleNamespace:
    """Four charts (a split one with its stems and its work folder, a failed one-file one with its stems, one
    whose report.json is damaged, an older one whose work folder a later chart of the song took, four whose
    report.json is JSON of the wrong shape) and four folders that are not charts."""
    first = chart(home, A, FIRST, 1000, files=SPLIT, audio_files=SPLIT,
                  ini="[song]\nname = First Song\nartist = Made-Up Band\ncharter = songcharter\n")
    stems = first.with_name(FIRST + " (stems)")
    stems.mkdir()
    for s in ("drums", "bass", "guitar", "piano", "vocals", "other"):
        (stems / f"{s}.flac").write_bytes(b"fLaC" + s.encode())
    second = chart(home, B, SECOND, 3000, ok=False, audio_files=["song.ogg"],
                   ini="[Song]\nName = Second Song\nArtist = Other Made-Up Band\n")
    failed_stems = home / "library" / B / (SECOND[:-len(".failed")] + " (stems)")   # pipeline.stems_folder(out)
    failed_stems.mkdir()
    (failed_stems / "drums.flac").write_bytes(b"fLaC")
    damaged = chart(home, C, DAMAGED, 2000, report="{not json")
    old = chart(home, D, OLD, 500)   # before M8-12: no audio_files, song.ogg alone
    for i, (name, value) in enumerate(SHAPES.items()):
        chart(home, F, name, 400 - 100 * i, report=json.dumps(value))
    (home / "library" / C / "No Report").mkdir()   # not a chart: no report.json
    hidden = home / "library" / A / f".{FIRST}.x1y2.partial"   # assemble's staging
    hidden.mkdir()
    (hidden / "report.json").write_text("{}", encoding="utf-8")
    (home / "library" / "not-an-upload" / "Some Song").mkdir(parents=True)
    (home / "library" / "not-an-upload" / "Some Song" / "report.json").write_text("{}", encoding="utf-8")
    work(root, A, first)
    work(root, D, old.with_name(OLD + " (live)"))   # a later chart of the same song, with other options
    return SimpleNamespace(first=first, second=second, damaged=damaged, old=old, stems=stems)


def test_the_library_lists_every_chart_newest_first(tmp_path):
    """jobs.library: the folders holding a report.json, newest first (report.json's time), each with its song.ini's
    name and artist, the verdict, the audio, the stems and Look; a damaged report.json listed as unreadable; not the
    stems folder, a folder without report.json, assemble's staging or a folder outside an upload's 16 hex (breaks:
    the order reversed or by name; the report.json filter or the hidden one dropped; an unreadable one skipped; the
    audio, stems or Look not read; Look offered for a work folder another chart of the song has taken)."""
    home, root = tmp_path / "home", tmp_path / "cache"
    lib = made_up_library(home, root)
    charts = J.library(home, root)
    assert [c["id"] for c in charts] == [f"{B}:{SECOND}", f"{C}:{DAMAGED}", f"{A}:{FIRST}", f"{D}:{OLD}",
                                         *(f"{F}:{name}" for name in SHAPES)]
    assert [c["time"] for c in charts] == [3000, 2000, 1000, 500, 400, 300, 200, 100]
    by = {c["folder"]: {k: v for k, v in c.items() if k not in ("id", "time", "upload", "version", "seed")}
          for c in charts}
    # M8-14: each chart's song file, version and seed (all the first's here: tests/test_ui_feedback.py has versions)
    assert all((c["upload"], c["version"], c["seed"]) == (c["id"][:16], 1, 0) for c in charts)
    strings = {"parts": [], "silent": [], "heard_none": {}, "tried": None}   # none of these says a guitar or a bass
    assert by[FIRST] == {"folder": FIRST, "name": "First Song", "artist": "Made-Up Band", "readable": True, "ok": True,
                         "audio": "split", "stems": True, "look": True, "guitar": False, "lyrics": False,
                         "engine": None, **strings}
    assert by[SECOND] == {"folder": SECOND, "name": "Second Song", "artist": "Other Made-Up Band", "readable": True,
                          "ok": False, "audio": "one", "stems": True, "look": False, "guitar": False, "lyrics": False,
                         "engine": None, **strings}
    assert by[DAMAGED] == {"folder": DAMAGED, "name": DAMAGED, "artist": None, "readable": False, "ok": False,
                           "audio": "one", "stems": False, "look": False, "guitar": False, "lyrics": False,
                         "engine": None, **strings}
    assert by[OLD] == {"folder": OLD, "name": OLD, "artist": None, "readable": True, "ok": True, "audio": "one",
                       "stems": False, "look": False, "guitar": False, "lyrics": False,
                         "engine": None, **strings}
    for name in SHAPES:   # break: the shape check weakened (`isinstance(gate, dict)`): a KeyError, the list a 500
        assert by[name] == {"folder": name, "name": name, "artist": None, "readable": False, "ok": False,
                            "audio": "one", "stems": False, "look": False, "guitar": False, "lyrics": False,
                         "engine": None, **strings}, name
    assert J.library(home, None)[2]["look"] is False   # no cache: no Look
    shutil.rmtree(root / "work" / f"song-{A}")   # the cache pruned it: no Look, the chart stays listed
    assert [c["look"] for c in J.library(home, root)] == [False] * 8
    assert [c["stems"] for c in J.library(home, root)] == [True, False, True, False] + [False] * 4
    (lib.old / "guitar.ogg").write_bytes(b"OggS")   # an earlier build's split files, by what is there
    assert J.read_chart(lib.old, root)["audio"] == "split"
    assert J.library(tmp_path / "nobody", root) == []


def test_the_librarys_names_are_the_pipelines():
    """The library's suffixes and split files are the pipeline's own (jobs.py does not import it: the child's)."""
    assert J.STEMS_SUFFIX == pipeline.STEMS_SUFFIX
    assert J.SPLIT_FILES == tuple(f"{p}.ogg" for p in package.SPLIT_PARTS)
    assert pipeline.failed_folder(Path("x/Song")).name == "Song" + J.FAILED


def test_the_last_chart_of_a_work_folder_by_resolved_paths(tmp_path):
    """jobs.last_chart_is, the rule the library's Look and the queue's (server.later_chart) share: True for this
    folder by any spelling of its path, False for another folder, None when the record names none (breaks: the
    paths compared unresolved; a record without assemble.folder read as another chart's)."""
    one = tmp_path / "library" / A / FIRST
    two = tmp_path / "library" / A / "v2" / FIRST
    two.mkdir(parents=True)
    one.mkdir()
    assert J.last_chart_is({"assemble": {"folder": str(one)}}, one) is True
    assert J.last_chart_is({"assemble": {"folder": str(two.parent / ".." / FIRST)}}, str(one)) is True
    assert J.last_chart_is({"assemble": {"folder": str(two)}}, one) is False
    for record in ({}, {"assemble": {}}, {"assemble": None}, [], None, "x", {"assemble": {"folder": "a\0b"}}):
        assert J.last_chart_is(record, one) is None, record


def test_a_chart_is_found_by_its_id_among_the_librarys_folders_only(tmp_path):
    """find_chart: the id names a folder the library holds; anything else (a path, a climb, the stems folder, a
    folder without report.json, staging, an unknown upload, not text) is None (break: the id joined into a path)."""
    home, root = tmp_path / "home", tmp_path / "cache"
    lib = made_up_library(home, root)
    assert J.find_chart(home, f"{A}:{FIRST}") == lib.first
    assert J.find_chart(home, f"{B}:{SECOND}") == lib.second
    for bad in (str(lib.first), f"{A}:../{B}/{SECOND}", f"{A}:{FIRST} (stems)", f"{C}:No Report",
                f"{A}:.{FIRST}.x1y2.partial", f"{'e' * 16}:{FIRST}", f"{A}/{FIRST}", f"{A}:", None, 7,
                f"{A.upper()}:{FIRST}"):
        assert J.find_chart(home, bad) is None, bad


@pytest.fixture
def library_server(tmp_path, monkeypatch):
    """A server on a made-up library (not in WSL), with a Songs folder; its jobs never run."""
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    home, root = tmp_path / "home", tmp_path / "cache"
    lib = made_up_library(home, root)
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    jobs = J.Jobs(home, command=lambda *a: pytest.fail("no chart runs here"))
    app = S.App(home, jobs=jobs, log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR, cache_root=root)
    servers = S.bind(app, [0])
    songs = tmp_path / "Songs"
    songs.mkdir()
    ctx = SimpleNamespace(app=app, port=servers[0].server_address[1], home=home, lib=lib, songs=songs)
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    yield ctx
    jobs.shutdown()
    for s in servers:
        s.shutdown()
        s.server_close()


def call(port, method, path, body=None, headers=None, host=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request(method, path, body=body, headers={"Host": host or f"127.0.0.1:{port}", **(headers or {})})
        r = conn.getresponse()
        return r.status, r.headers, r.read()
    finally:
        conn.close()


def guarded(port):
    return {"X-Songcharter": "1", "Origin": f"http://127.0.0.1:{port}"}


def post(ctx, path, value=None, headers=None):
    status, _, body = call(ctx.port, "POST", path, b"" if value is None else json.dumps(value).encode(),
                           guarded(ctx.port) if headers is None else headers)
    return status, json.loads(body) if body else None


def get(ctx, path):
    status, headers, body = call(ctx.port, "GET", path)
    return status, headers, body


def by_id(chart_id: str, rest: str = "") -> str:
    return f"/api/jobs/{urllib.parse.quote(chart_id, safe='')}{rest}"


def test_the_list_install_and_its_409_by_a_charts_id(library_server):
    """GET /api/library lists the charts; Install by a chart's id puts it into the Songs folder, a second says it is
    there already, one after the chart was made again asks to replace (409, ours), the replace goes through; a failed
    one, an unknown id and a path are refused (breaks: the route not given the library's ids; the 409 lost; a failed
    chart installed)."""
    ctx = library_server
    status, _, body = get(ctx, "/api/library")
    charts = json.loads(body)["charts"]
    assert status == 200 and [c["folder"] for c in charts] == [SECOND, DAMAGED, FIRST, OLD, *SHAPES]
    assert [c["readable"] for c in charts] == [True, False, True, True] + [False] * 4
    first = f"{A}:{FIRST}"
    status, answer = post(ctx, by_id(first, "/install"), {"replace": False})
    assert status == 200 and answer["installed"] == str(ctx.songs / FIRST), answer
    assert (ctx.songs / FIRST / "report.json").is_file()
    status, answer = post(ctx, by_id(first, "/install"), {"replace": False})
    assert status == 200 and answer["already"] is True, answer
    (ctx.lib.first / "notes.chart").write_text("[Song]\n{\n}\n// again\n", encoding="utf-8")
    status, answer = post(ctx, by_id(first, "/install"), {"replace": False})
    assert status == 409 and answer["exists"] is True and answer["ours"] is True, answer
    status, answer = post(ctx, by_id(first, "/install"), {"replace": True})
    assert status == 200 and answer["replaced"], answer
    status, answer = post(ctx, by_id(f"{B}:{SECOND}", "/install"), {"replace": False})
    assert status == 400 and "did not pass its check" in answer["error"]
    assert post(ctx, by_id(f"{C}:{DAMAGED}", "/install"), {"replace": False})[0] == 400   # can't be read: no Install
    for bad, name in ((f"{'e' * 16}:{FIRST}", FIRST), (f"{A}:{FIRST} (stems)", FIRST + " (stems)")):
        assert post(ctx, by_id(bad, "/install"), {"replace": False}) == (
            400, {"error": f"{name}'s folder is not there any more: it was moved or deleted"}), bad
    for path in (f"/api/jobs/{A}/{urllib.parse.quote(FIRST)}/install", f"/api/jobs/{A}%2F..%2F{B}/install",
                 "/api/jobs/" + urllib.parse.quote(str(ctx.lib.first), safe="") + "/install"):
        assert post(ctx, path, {"replace": False})[0] == 404, path
    assert sorted(p.name for p in ctx.songs.iterdir() if not p.name.startswith(".")) == [FIRST]
    assert ctx.lib.first.is_dir() and ctx.lib.second.is_dir()   # nothing deleted from the library


def test_open_by_a_charts_id_and_never_a_path(library_server, monkeypatch):
    """POST /api/open {"what": "built", "job": <a chart's id>} opens that folder, a failed one too; a path, a climb
    or an unknown id is refused, and nothing is opened (breaks: the id not looked up; a path or junk falling back)."""
    ctx = library_server
    opened = []
    monkeypatch.setattr(wsl, "open_url", lambda url: opened.append(url) or True)
    status, answer = post(ctx, "/api/open", {"what": "built", "job": f"{A}:{FIRST}"})
    assert status == 200 and answer["path"] == str(ctx.lib.first)
    status, answer = post(ctx, "/api/open", {"what": "built", "job": f"{B}:{SECOND}"})
    assert status == 200 and answer["path"] == str(ctx.lib.second)
    for bad in (str(ctx.lib.first), f"{A}:../{B}/{SECOND}", "../x", ["x"]):
        assert post(ctx, "/api/open", {"what": "built", "job": bad}) == (
            400, {"error": "job is a chart's id: no such chart"}), bad
    for unknown, error in ((f"{'e' * 16}:{FIRST}", f"{FIRST}'s folder is not there any more: it was moved or deleted"),
                           (f"{C}:No Report", "No Report's folder is not there any more: it was moved or deleted"),
                           ("20000101-000000", "no finished chart yet")):
        assert post(ctx, "/api/open", {"what": "built", "job": unknown}) == (400, {"error": error}), unknown


def test_the_stems_and_look_by_a_charts_id(library_server):
    """Download the stems by a chart's id (its " (stems)" folder beside it), none without; Look: the chart's snapshot
    with its result, its results with the preview while its work folder is in the cache (URLs by its id), and none
    for one whose work folder is gone or another chart's (breaks: the stems not found beside the folder; the preview
    of a chart without its own work folder; the results' URLs not naming the chart)."""
    ctx = library_server
    first = f"{A}:{FIRST}"
    status, answer = post(ctx, by_id(first, "/export/stems"))
    assert status == 200 and answer["name"] == FIRST + " (stems).zip", answer
    status, headers, body = get(ctx, answer["url"])
    assert status == 200 and body[:2] == b"PK"
    assert post(ctx, by_id(f"{D}:{OLD}", "/export/stems")) == (400, {"error": "this chart was made without the stems"})
    status, answer = post(ctx, by_id(f"{B}:{SECOND}", "/export/stems"))   # a failed gate's too, as M8-12's
    assert status == 200 and answer["name"] == "Other Made-Up Band - Second Song (stems).zip", answer
    status, _, body = get(ctx, by_id(first))
    snap = json.loads(body)
    assert status == 200 and snap["job"] == first and snap["library"] is True
    assert snap["events"] == [{"event": "result", "ok": True, "exit": 0, "folder": str(ctx.lib.first),
                               "title": "First Song", "artist": "Made-Up Band",
                               "work": str(ctx.home.parent / "cache" / "work" / f"song-{A}"),
                               "preview": str(ctx.home.parent / "cache" / "work" / f"song-{A}" / "preview"),
                               "stems": str(ctx.lib.stems), "summary": None}]
    status, _, body = get(ctx, by_id(first, "/results"))
    res = json.loads(body)
    assert status == 200 and res["job"] == first and res["installable"] and res["name"] == FIRST
    assert res["preview"]["overview"] == by_id(first, "/preview/overview.png")
    status, headers, body = get(ctx, res["preview"]["overview"])
    assert status == 200 and body.endswith(b"made-up")
    assert res["stems"]["name"] == FIRST + " (stems)" and len(res["stems"]["files"]) == 6
    old = f"{D}:{OLD}"
    res = json.loads(get(ctx, by_id(old, "/results"))[2])
    assert res["job"] == old and res["preview"] == {"why": "the run left no record of it"} and res["installable"]
    assert json.loads(get(ctx, by_id(old))[2])["events"][0]["work"] is None
    assert post(ctx, by_id(old, "/listen"), {"part": "guitar", "level": "expert"}) == (
        400, {"error": "no finished chart yet"})
    assert get(ctx, by_id(old, "/preview/overview.png"))[0] == 404
    assert get(ctx, by_id(f"{'e' * 16}:{OLD}"))[0] == 404


def test_a_chart_deleted_after_the_list_was_read(library_server, monkeypatch):
    """A chart deleted in Windows after the page read the list (the list says to delete one that way): Install,
    Open, the zip and the stems say in M8-04's words that its folder is not there any more, by its name without
    .failed, and the list no longer has it (M8-13's review F1; break: the library id answered "no finished chart
    yet")."""
    ctx = library_server
    monkeypatch.setattr(wsl, "open_url", lambda url: True)
    first = f"{A}:{FIRST}"
    shutil.rmtree(ctx.lib.first)   # its stems folder stays beside it
    shutil.rmtree(ctx.lib.second)
    gone = (400, {"error": f"{FIRST}'s folder is not there any more: it was moved or deleted"})
    assert post(ctx, by_id(first, "/install"), {"replace": False}) == gone
    assert post(ctx, by_id(first, "/export/stems")) == gone
    assert post(ctx, by_id(first, "/export/zip")) == gone
    assert post(ctx, by_id(first, "/listen"), {"part": "guitar", "level": "expert"}) == gone
    assert post(ctx, "/api/open", {"what": "built", "job": first}) == gone
    assert post(ctx, "/api/open", {"what": "built", "job": f"{B}:{SECOND}"}) == (
        400, {"error": "Other Made-Up Band - Second Song's folder is not there any more: it was moved or deleted"})
    assert get(ctx, by_id(first))[0] == 404
    charts = json.loads(get(ctx, "/api/library")[2])["charts"]
    assert [c["folder"] for c in charts] == [DAMAGED, OLD, *SHAPES]


def test_your_charts_routes_are_guarded(library_server, monkeypatch):
    """GET /api/library answers only as 127.0.0.1 or localhost; every POST by a chart's id needs the page's header and
    origin, as /api/jobs does (break: a route by id outside _handle's guards)."""
    ctx = library_server
    opened = []
    monkeypatch.setattr(wsl, "open_url", lambda url: opened.append(url) or True)
    assert call(ctx.port, "GET", "/api/library", host=f"evil.example:{ctx.port}")[0] == 403
    assert call(ctx.port, "GET", by_id(f"{A}:{FIRST}", "/results"), host=f"evil.example:{ctx.port}")[0] == 403
    first = f"{A}:{FIRST}"
    for headers in ({}, {"X-Songcharter": "1"}, {"Origin": f"http://127.0.0.1:{ctx.port}"},
                    {"X-Songcharter": "1", "Origin": "http://evil.example"}):
        for path, value in ((by_id(first, "/install"), {"replace": True}), (by_id(first, "/export/stems"), None),
                            (by_id(first, "/export/zip"), None), ("/api/open", {"what": "built", "job": first}),
                            (by_id(first, "/listen"), {"part": "guitar", "level": "expert"})):
            assert post(ctx, path, value, headers=headers)[0] == 403, (path, headers)
    assert opened == [] and not list(ctx.songs.iterdir()) and not (ctx.home / "exports").exists()


def made(home, key, name, title, body="", when=700.0):
    """A chart of the song file `key` that installs under the folder name `name` (report.json says its song file)."""
    folder = chart(home, key, name, when, report=json.dumps({"gate": {"ok": True}, "pipeline": {"song": key}}),
                   ini=f"[song]\nname = {title}\nartist = Made-Up Band\ncharter = songcharter\n")
    (folder / "notes.chart").write_text(f"[Song]\n{{\n}}\n// {title} {body}\n", encoding="utf-8")
    return folder


def marks(ctx) -> dict:
    """GET /api/library's `clone_hero` by chart id, the charts in Clone Hero alone."""
    charts = json.loads(get(ctx, "/api/library")[2])["charts"]
    return {c["id"]: c["clone_hero"] for c in charts if c["clone_hero"]}


def tree(folder: Path) -> dict:
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in sorted(folder.rglob("*"))}


def test_the_songs_folder_in_the_one_given_and_a_drive_that_is_away(library_server, tmp_path, monkeypatch):
    """Through the routes: the folder around Songs given: the inner one is used, saved and said (`inner`), and the
    song goes into it; with its drive away, Install and GET /api/clonehero name the folder, nothing goes into
    Documents' own Songs folder and no list says "In Clone Hero"; with the drive back all is as before (breaks: the
    outer folder used; Documents taken instead; the 400 without the folder)."""
    ctx = library_server
    documents = tmp_path / "Documents" / "Clone Hero" / "Songs"
    documents.mkdir(parents=True)
    monkeypatch.setattr(ctx.app, "documents", lambda: documents)
    drive = tmp_path / "drive"
    songs = drive / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    status, answer = post(ctx, "/api/clonehero", {"folder": str(songs.parent)})
    assert status == 200 and answer["folder"] == str(songs) and answer["inner"] is True, answer
    status, answer = post(ctx, "/api/clonehero", {"folder": str(songs)})
    assert status == 200 and answer["folder"] == str(songs) and answer["inner"] is False, answer
    first = f"{A}:{FIRST}"
    status, answer = post(ctx, by_id(first, "/install"), {})
    assert status == 200 and answer["installed"] == str(songs / FIRST), answer
    assert [p.name for p in songs.parent.iterdir()] == ["Songs"] and marks(ctx) == {first: "in"}
    drive.rename(tmp_path / "away")
    status, _, body = get(ctx, "/api/clonehero")
    answer = json.loads(body)
    assert (answer["folder"], answer["source"], answer["missing"]) == (None, "saved folder missing", str(songs))
    status, answer = post(ctx, by_id(first, "/install"), {})
    assert status == 400 and answer["missing"] == str(songs) and str(songs) in answer["error"], answer
    assert "is its drive connected?" in answer["error"] and answer["songs"] == "saved folder missing"
    assert list(documents.iterdir()) == [] and not drive.exists() and marks(ctx) == {}
    (tmp_path / "away").rename(drive)
    status, answer = post(ctx, by_id(first, "/install"), {})
    assert status == 200 and answer["already"] is True and marks(ctx) == {first: "in"}


def test_two_songs_of_one_folder_name_are_both_in_clone_hero(library_server):
    """Through the routes: another song with the same folder name is named by the 409 and is not replaced, asked or
    not; Keep both puts it beside the first; so does another file of the same song, which may replace the one there
    too; each then says "In Clone Hero", and installing any of them again asks nothing and changes nothing on the disk
    (breaks: the relation by the folder's name alone; another song replaced; keep_both not passed on; `already` looked
    for in the folder of the plain name alone; the record keyed by the chart's name)."""
    ctx = library_server
    first, other, take = f"{A}:{FIRST}", f"{E}:{FIRST}", f"{G}:{FIRST}"
    made(ctx.home, E, FIRST, "Another Song")
    made(ctx.home, G, FIRST, "First Song", "from another file")
    (ctx.lib.first / "report.json").write_text(json.dumps({"gate": {"ok": True}, "pipeline": {"song": A}}))
    assert post(ctx, by_id(first, "/install"), {})[0] == 200
    before = tree(ctx.songs)
    for body in ({}, {"replace": True}, {"replace": True, "edited": True}):
        status, answer = post(ctx, by_id(other, "/install"), body)
        assert (status, answer["relation"], answer["ours"]) == (409, "other", True), (body, answer)
        assert answer["there"] == {"title": "First Song", "artist": "Made-Up Band"}
    assert tree(ctx.songs) == before
    status, answer = post(ctx, by_id(take, "/install"), {})
    assert (status, answer["relation"], answer["edited"]) == (409, "file", False), answer
    installed = {}
    for cid, name in ((other, FIRST + " (2)"), (take, FIRST + " (3)")):
        status, answer = post(ctx, by_id(cid, "/install"), {"keep_both": True})
        assert (status, answer["installed"], answer["replaced"]) == (200, str(ctx.songs / name), None), answer
        installed[cid] = name
    assert marks(ctx) == {first: "in", other: "in", take: "in"}
    before, record = tree(ctx.songs), (ctx.home / "state" / "installed.json").read_bytes()
    for cid, name in ({first: FIRST} | installed).items():
        for body in ({}, {"keep_both": True}, {"replace": True}):
            status, answer = post(ctx, by_id(cid, "/install"), body)
            assert (status, answer["already"], answer["installed"]) == (200, True, str(ctx.songs / name)), (cid, body)
    assert tree(ctx.songs) == before and not (ctx.home / "replaced").exists()
    assert (ctx.home / "state" / "installed.json").read_bytes() == record


def test_a_chart_changed_or_deleted_in_clone_hero_says_so(library_server):
    """Through the routes: a chart edited in Songs is "changed" in the lists, and the 409 says it was changed by hand; a
    replace that does not say it knows (`edited`) is the same 409 and changes nothing; one that does keeps the edited
    chart in replaced/, which "Open the older chart" opens by the chart's id alone. A folder deleted in Windows is no
    longer in Clone Hero, and installs with no question (breaks: `edited` not looked at; the record believed without
    the folder)."""
    ctx = library_server
    first = f"{A}:{FIRST}"
    assert post(ctx, by_id(first, "/install"), {})[0] == 200
    there = ctx.songs / FIRST / "notes.chart"
    there.write_text("[Song]\n{\n}\n// my own fix, longer than before\n", encoding="utf-8")
    assert marks(ctx) == {first: "changed"}
    for body in ({}, {"replace": True}):
        status, answer = post(ctx, by_id(first, "/install"), body)
        assert (status, answer["relation"], answer["edited"]) == (409, "same", True), (body, answer)
    assert "my own fix" in there.read_text()
    status, answer = post(ctx, by_id(first, "/install"), {"replace": True, "edited": True})
    assert status == 200 and "my own fix" in (Path(answer["replaced"]) / "notes.chart").read_text()
    assert "my own fix" not in there.read_text() and marks(ctx) == {first: "in"}
    status, opened = post(ctx, "/api/open", {"what": "replaced", "job": first})
    assert status == 200 and opened["path"] == answer["replaced"]
    assert post(ctx, "/api/open", {"what": "replaced", "job": f"{B}:{SECOND}"})[0] == 400
    shutil.rmtree(ctx.songs / FIRST)
    assert marks(ctx) == {}
    status, answer = post(ctx, by_id(first, "/install"), {})
    assert status == 200 and answer["already"] is False and marks(ctx) == {first: "in"}
    # his own version under his own name, from before the file list: the question is about the other one, and it stays
    mine = shutil.copytree(ctx.songs / FIRST, ctx.songs / "My easy version")
    (mine / "notes.chart").write_text("[Song]\n{\n}\n// my easy version\n", encoding="utf-8")
    (ctx.lib.first / "notes.chart").write_text("[Song]\n{\n}\n// charted again\n", encoding="utf-8")
    status, answer = post(ctx, by_id(first, "/install"), {})
    assert (status, answer["folder"], answer["edited"]) == (409, str(ctx.songs / FIRST), False), answer
    status, answer = post(ctx, by_id(first, "/install"), {"replace": True})
    assert status == 200 and "my easy version" in (mine / "notes.chart").read_text(), answer
    assert answer["note"] == ("another chart of this song, My easy version, stays in Clone Hero: it may have been "
                              "changed by hand")


def test_a_full_drive_is_called_a_full_drive(library_server, monkeypatch):
    """Through the routes: the Songs folder's drive full is a 507 that says so, with no zip made or offered and no word
    of security software; so is a zip with no room for it (breaks: the 403's words for every OSError; the zip made
    first)."""
    ctx = library_server

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(clonehero, "copy_contents", full)
    status, answer = post(ctx, by_id(f"{A}:{FIRST}", "/install"), {})
    assert status == 507 and answer["full"] is True and "zip_url" not in answer, answer
    assert answer["error"].startswith("The drive with your Songs folder is full")
    assert not re.search("security|OneDrive|zip", answer["error"], re.I)
    assert not (ctx.home / "exports").exists() and list(ctx.songs.iterdir()) == []
    monkeypatch.setattr(clonehero, "export_zip", full)
    status, answer = post(ctx, by_id(f"{A}:{FIRST}", "/export/zip"))
    assert status == 507 and "is full" in answer["error"], answer


PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = new Proxy({}, { get: (t, k) => t[k] || (t[k] = node(k)) });
const node = (tag) => ({ tag, hidden: false, said: "", get textContent() { return this.said; },
  set textContent(v) { this.said = v; this.children = []; }, className: "", disabled: false, children: [], value: "",
  open: false, on: {}, href: "", download: null, replaceChildren(...c) { this.children = c; },
  removeChild(x) { this.children.splice(this.children.indexOf(x), 1); return x; },
  insertBefore(x, ref) { if (this.children.includes(x)) this.removeChild(x);
    this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, x); return x; },
  append(...c) { this.children.push(...c); }, remove() {}, addEventListener(kind, f) { this.on[kind] = f; },
  classList: { add() {}, remove() {}, toggle() {} }, removeAttribute() {}, pause() {}, click() { clicked.push(this.href); },
  scrollIntoView() { scrolled.push(this.tag); } });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node, title: "songcharter",
  visibilityState: "visible", addEventListener() {}, body: node("body") };
const clicked = [], scrolled = [], asked = [], confirms = [];
let installs = [];   // the answers to the next installs
const charts = [
  { id: "bbbbbbbbbbbbbbbb:Other Made-Up Band - Second Song.failed", folder: "Other Made-Up Band - Second Song.failed",
    name: "Second Song", artist: "Other Made-Up Band", time: 1762682400, readable: true, ok: false, audio: "one",
    stems: false, look: false },
  { id: "cccccccccccccccc:Made-Up Band - Damaged", folder: "Made-Up Band - Damaged", name: "Made-Up Band - Damaged",
    artist: null, time: 1762596000, readable: false, ok: false, audio: "one", stems: false, look: false },
  { id: "aaaaaaaaaaaaaaaa:Made-Up Band - First Song", folder: "Made-Up Band - First Song", name: "First Song",
    artist: "Made-Up Band", time: 1762509600, readable: true, ok: true, audio: "split", stems: true, look: true },
];
const answer = (status, value) => ({ status, json: async () => JSON.parse(JSON.stringify(value)) });
let openAnswer = [200, { opened: false, path: "/h/x", windows_path: "C:\\made\\up" }];
const navigator = {};
const ctx = { navigator, document, window: { addEventListener() {}, confirm: (m) => { confirms.push(m); return true; } },
  encodeURIComponent, console, setInterval() {}, clearInterval() {}, setTimeout(f) { setImmediate(f); },
  sessionStorage: { setItem() {}, getItem() { return null; } }, Date,
  fetch: async (path, init) => {
    const body = init && init.body ? JSON.parse(init.body) : null;
    asked.push([init.method, path, body]);
    if (path === "/api/library") return answer(200, { charts });
    if (path.endsWith("/install")) return answer(...installs.shift());
    if (path === "/api/open") return answer(...openAnswer);
    if (path.endsWith("/export/stems")) return answer(200, { url: "/api/exports/F%20(stems).zip", name: "F (stems).zip" });
    if (path.endsWith("/results")) return answer(200, { job: charts[2].id, installable: false, preview: { why: "x" },
      art: null, lyrics: null, listen: null, folder: "/h/library/a/Made-Up Band - First Song", stems: null });
    if (path.startsWith("/api/jobs/")) return answer(200, { job: charts[2].id, state: "done", library: true,
      events: [{ event: "result", ok: true, folder: "/h/library/a/Made-Up Band - First Song", summary: null }] });
    return answer(404, {});
  } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const flat = (n) => typeof n === "string" ? n : [n.textContent, ...(n.children || []).map(flat)].join(" ");
const row = (li) => ({ cls: li.className, text: li.children.filter((c) => typeof c === "string" || (!c.className.startsWith("queue-")
  || c.className === "queue-name" || c.className === "queue-state") && !/^(fold|chart-again)/.test(c.className))  // M8-14's
  .map(flat).join(" ").replace(/\s+/g, " ").trim(),
  buttons: li.children.find((c) => c.className === "queue-actions").children.map((b) => b.textContent) });
const button = (li, label) => li.children.find((c) => c.className === "queue-actions").children
  .find((b) => b.textContent === label);
const msgOf = (li) => li.children.find((c) => c.className === "queue-msg small");
const settle = () => new Promise((ok) => setImmediate(ok));
(async () => {
  const out = {};
  els["options-screen"].hidden = true;
  await ctx.refreshCharts();
  const rows = els["charts-list"].children;
  out.list = { title: els["charts-title"].textContent, open: els["charts-fold"].open, box: els["charts-box"].hidden,
    lost: els["charts-lost"].hidden, done: [els["to-charts"].hidden, els["to-charts"].textContent],
    queue: [els["queue-charts"].hidden, els["queue-charts"].textContent], rows: rows.map(row) };
  ctx.show("options-screen");
  out.form = els["charts-box"].hidden;
  ctx.show("drop-screen");
  out.start = els["charts-box"].hidden;
  const settled = async () => { for (let i = 0; i < 6; i++) await settle(); };
  const says = (li) => ({ msg: msgOf(li).textContent, buttons: msgOf(li).children.map((b) => b.textContent) });
  const press = async (li, label) => {
    msgOf(li).children.find((b) => b.textContent === label).on.click();
    await settled();
  };
  installs = [[409, { error: "x", exists: true, ours: true, relation: "same", edited: false }],
    [200, { installed: "/s", replaced: "/r" }]];
  button(rows[2], "Install").on.click();
  await settled();
  out.asks = { confirms: confirms.slice(), ...says(rows[2]) };
  charts[2].clone_hero = "in";   // what the library says once it is installed
  await press(rows[2], "Replace it");
  const now = () => els["charts-list"].children[2];
  out.install = { ...says(now()), state: flat(now().children.find((c) => c.className === "queue-state")) };
  charts[2].clone_hero = null;
  await ctx.refreshCharts();
  out.gone0 = flat(now().children.find((c) => c.className === "queue-state"));
  // each question, and what its buttons send
  out.questions = {};
  for (const [k, d] of Object.entries({
    file: { ours: true, relation: "file", edited: true, windows_path: "C:\\S\\F" },
    other: { ours: true, relation: "other", there: { title: "Third Song", artist: "Made-Up Band" },
      windows_path: "C:\\S\\F" },
    theirs: { ours: false, relation: "other", windows_path: "C:\\S\\F" } })) {
    installs = [[409, { error: "x", exists: true, ...d }], [200, { installed: "/s" }]];
    button(now(), "Install").on.click();
    await settled();
    out.questions[k] = says(now());
    await press(now(), "Keep both");
  }
  installs = [[409, { exists: true, ours: true, relation: "same", edited: true }],
    [200, { installed: "/s", already: true, note: "another chart of this song, Mine, stays in Clone Hero" }]];
  button(now(), "Install").on.click();
  await settled();
  out.edited = says(now());
  await press(now(), "Replace it");
  out.already = says(now());
  installs = [[409, { exists: true, ours: true, relation: "same", edited: null }]];
  button(now(), "Install").on.click();
  await settled();
  out.unsure = says(now());
  await press(now(), "Leave it");
  out.left = says(now());
  out.sent = asked.filter((a) => a[1].endsWith("/install")).map((a) => a[2]);
  asked.length = 0;
  // a row without Look
  const plain = async (status, d) => {
    installs = [[status, d]];
    await ctx.installFrom({ job: charts[2].id, chart: "First Song", look: false }, msgOf(rows[1]));
    return { ...says(rows[1]), links: msgOf(rows[1]).children.map((a) => a.href).filter(Boolean) };
  };
  out.blocked = await plain(403, { blocked: true, zip_url: "/api/exports/F.zip" });
  out.full = await plain(507, { full: true, error: "The drive is full.", older: "D:\\S\\.F.old" });
  out.away = await plain(400, { error: "x", songs: "saved folder missing", missing: "D:\\CH\\Songs" });
  out.nosongs = (await plain(400, { error: "x", songs: "not found", missing: null })).msg;
  await button(rows[0], "Open").on.click();
  out.open = msgOf(rows[0]).textContent;
  await button(now(), "Download the stems").on.click();
  out.stems = msgOf(now()).textContent;
  await button(now(), "Look").on.click();
  for (let i = 0; i < 6; i++) await settle();
  out.look = { title: els["done-title"].textContent, shown: vm.runInContext("state.shown", ctx) };
  out.asked = asked.filter((a) => a[0] === "POST" || a[1].startsWith("/api/jobs/"));
  out.clicked = clicked;
  els["charts-fold"].open = false;
  ctx.toCharts();
  out.to = { open: els["charts-fold"].open, scrolled };
  vm.runInContext("state.charts = null; state.chartsKey = null; state.chartsOwn = false", ctx);
  ctx.setCharts([]);   // his first evening: an empty library at load, then his first chart (the review's F3)
  ctx.setCharts([charts[2]]);
  out.first = { open: els["charts-fold"].open, title: els["charts-title"].textContent };
  ctx.setCharts(Array.from({ length: 7 }, (_, i) => ({ ...charts[2], id: `${charts[2].id} ${i}` })));
  out.long = { open: els["charts-fold"].open, title: els["charts-title"].textContent };
  ctx.ownFold();   // his own click on the title: kept when the list is read again
  els["charts-fold"].open = true;
  ctx.setCharts(Array.from({ length: 8 }, (_, i) => ({ ...charts[2], id: `${charts[2].id} ${i}` })));
  out.kept = els["charts-fold"].open;
  ctx.setCharts([]);
  out.empty = [els["charts-box"].hidden, els["to-charts"].hidden, els["queue-charts"].hidden];
  const reads = () => asked.filter((a) => a[1] === "/api/library").length;
  const before = reads();
  const q = (state) => ({ paused: null, run: 1, left: null, entries: [{ id: "e1", run: 1, name: "s.mp3", chart: null,
    state, job: "j1", estimate: null, error: null }] });
  ctx.setQueue(q("charting"));
  ctx.setQueue(q("charting"));   // no change: not read again
  ctx.setQueue(q("ready"));      // the song ended: its chart is in the library
  await settle();
  out.reads = reads() - before;
  // the queue's row says it of its own chart, and a question in it stays when the list is made again
  const listed = (more) => { const v = q("ready"); v.entries[0].library = charts[2].id; v.entries.push(...more);
    ctx.setQueue(v); return els["queue-list"].children.find((li) => flat(li).includes("s.mp3")); };
  charts[2].clone_hero = "changed";
  await ctx.refreshCharts();
  installs = [[409, { exists: true, ours: true, relation: "same", edited: false }]];
  const songRow = listed([]);
  button(songRow, "Install").on.click();
  await settled();
  const again = listed([{ id: "e2", run: 1, name: "t.mp3", state: "waiting", library: null }]);
  out.queueRow = { other: again !== songRow, state: flat(again.children.find((c) => c.className === "queue-state")),
    ...says(again) };
  charts[2].clone_hero = null;
  document.visibilityState = "visible";
  await settled();
  asked.length = 0;
  ctx.visible();   // the tab back in front: read again (a chart deleted in Windows meanwhile goes)
  await settle();
  out.visible = reads();
  // a row's action on a chart deleted after the list was read: said above the list, which is read again
  ctx.setCharts(charts);
  openAnswer = [400, { error: "Second Song's folder is not there any more: it was moved or deleted" }];
  const gone = reads();
  await els["charts-list"].children[0].children.find((c) => c.className === "queue-actions").children
    .find((b) => b.textContent === "Open").on.click();
  await settle();
  out.gone = { msg: els["charts-msg"].textContent, hidden: els["charts-msg"].hidden, reads: reads() - gone };
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_lists_your_charts(tmp_path):
    """The page (app.js in node, a stand-in DOM): "Your charts (n)" open while short, folded when long (his own fold
    kept after), hidden over the options and with no chart; each row with its name, artist, verdict, date, audio and
    stems, Install only for a chart that passed, Download the stems only with them, Look only with its work folder,
    and the line that nothing is lost; Install asks in the row before replacing, with Keep both where it may, says
    where the song is, and the row says "In Clone Hero" while the library does; Open, the stems' zip and Look by the
    chart's id (breaks: a row's button offered without its condition; the fold not folding; the ids not encoded; the
    409's question lost; Look not offered by id)."""
    files = S.static_files()
    script = tmp_path / "charts.cjs"
    script.write_text(PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "TZ": "UTC", "LANG": "en_US.UTF-8"})
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    lst = out["list"]
    assert lst["title"] == "Your charts (3)" and lst["open"] is True and lst["box"] is False and lst["lost"] is False
    assert lst["done"] == [False, "Your charts (3)"] and lst["queue"] == [False, "Your charts (3)"]
    second, damaged, first = lst["rows"]
    assert second["cls"] == "check_failed" and second["buttons"] == ["Open"]
    assert second["text"].startswith("Second Song Other Made-Up Band Did not pass its check: kept for a look, not for "
                                     "Clone Hero Nov 9, 2025, 10:00 AM")
    assert second["text"].endswith("· one audio file")
    assert damaged["cls"] == "unreadable" and damaged["buttons"] == ["Open"]
    assert damaged["text"].startswith("Made-Up Band - Damaged Can't be read Nov 8, 2025, 10:00 AM")
    assert "audio" not in damaged["text"]
    assert first["cls"] == "ready" and first["buttons"] == ["Install", "Open", "Download the stems", "Look"]
    assert first["text"].startswith("First Song Made-Up Band Passed its check Nov 7, 2025, 10:00 AM")
    assert first["text"].endswith("· a sound file per instrument · stems saved")
    assert out["form"] is True and out["start"] is False
    scan = "In Clone Hero, open Settings > General and press Scan Songs."
    assert out["asks"] == {"confirms": [], "msg": "First Song is in Clone Hero already, from an earlier chart. Replace "
                                                  "the older chart?", "buttons": ["Replace it", "Leave it"]}
    assert out["install"] == {"msg": f"Installed into /s. {scan} songcharter kept the older chart.",
                              "buttons": ["Open the older chart", ""],
                              "state": "Passed its check \u00a0· In Clone Hero"}   # the row made again keeps its message
    assert out["gone0"].strip() == "Passed its check"   # break: the mark left once the library says it is gone
    q = out["questions"]
    assert q["file"]["buttons"] == ["Replace it", "Keep both", "Leave it"]
    assert q["file"]["msg"].startswith("A chart of First Song from another song file is in Clone Hero (C:\\S\\F). "
                                       "Replace it, or keep both? That chart was changed by hand:")
    assert q["other"] == {"msg": "Another song is in Clone Hero under the same folder name: Third Song by Made-Up Band "
                                 "(C:\\S\\F). It stays: Keep both puts First Song beside it.",
                          "buttons": ["Keep both", "Leave it"]}   # break: Replace offered for another song
    assert q["theirs"]["buttons"] == ["Keep both", "Leave it"] and "songcharter did not make it" in q["theirs"]["msg"]
    assert out["edited"]["msg"].endswith("Replace the older chart? That chart was changed by hand: if you replace it, "
                                         "those changes leave the game. songcharter keeps the changed chart.")
    assert out["already"] == {"msg": "It is in Clone Hero already, in /s. If the game does not list it, open Settings > "
                                     "General there and press Scan Songs. (another chart of this song, Mine, stays in "
                                     "Clone Hero)", "buttons": []}   # break: the note not shown
    # a chart from before the record: songcharter cannot tell, and says what a replace does (break: that not said)
    assert out["unsure"] == {"msg": "First Song is in Clone Hero already, from an earlier chart. Replace the older "
                                    "chart? If you changed that chart by hand, your changes leave the game with it. "
                                    "songcharter keeps the older chart.", "buttons": ["Replace it", "Leave it"]}
    assert out["left"] == {"msg": "Not installed: what is in Clone Hero stays as it is.", "buttons": []}
    ask, both = {"replace": False}, {"replace": False, "keep_both": True}
    assert out["sent"] == [ask, {"replace": True}, ask, both, ask, both, ask, both, ask,
                           {"replace": True, "edited": True}, ask]   # `edited` only for one the page called changed
    assert out["blocked"]["msg"].startswith("Windows did not let songcharter finish writing into the Songs folder.")
    assert "Try again in a moment, or save the zip" in out["blocked"]["msg"]
    assert out["blocked"]["buttons"] == ["Try again", "Save the zip"]
    assert out["blocked"]["links"] == ["/api/exports/F.zip"]
    assert out["full"] == {"msg": "The drive is full. Your older chart is kept in D:\\S\\.F.old for now: the next "
                                  "install moves it out of the Songs folder.", "buttons": [], "links": []}
    assert out["away"]["msg"].startswith("Your Songs folder D:\\CH\\Songs is not there: is its drive connected?")
    assert out["away"]["buttons"] == ["Try again"] and "Look" not in out["away"]["msg"]
    assert "Look" not in out["nosongs"] and "Done screen" in out["nosongs"]
    assert out["open"] == "Open it yourself: C:\\made\\up"
    assert out["stems"].startswith("The zip is F (stems).zip")
    assert out["look"] == {"title": "Ready", "shown": "aaaaaaaaaaaaaaaa:Made-Up Band - First Song"}
    enc = "aaaaaaaaaaaaaaaa%3AMade-Up%20Band%20-%20First%20Song"
    assert out["asked"] == [
        *[["POST", f"/api/jobs/{enc}/install", {"replace": False}]] * 4,
        ["POST", "/api/open", {"what": "built", "job": "bbbbbbbbbbbbbbbb:Other Made-Up Band - Second Song.failed"}],
        ["POST", f"/api/jobs/{enc}/export/stems", None],
        ["GET", f"/api/jobs/{enc}", None],
        ["GET", f"/api/jobs/{enc}/results", None]]
    assert out["clicked"] == ["/api/exports/F%20(stems).zip"]
    assert out["to"]["open"] is True and out["to"]["scrolled"][-1] == "charts-box"   # after Look's done-screen
    assert out["first"] == {"open": True, "title": "Your charts (1)"}   # break: the fold set on the first read only
    assert out["long"] == {"open": False, "title": "Your charts (7)"} and out["kept"] is True
    assert out["empty"] == [True, True, True]
    assert out["reads"] == 1   # the song's end; not the first list (start reads it) nor the same list again
    # (break: renderQueue not reading it, or reading it on every refresh)
    assert out["queueRow"]["other"] is True and out["queueRow"]["buttons"] == ["Replace it", "Leave it"]
    assert out["queueRow"]["state"].endswith("· In Clone Hero, changed by hand")
    assert out["visible"] == 1   # break: visible() not reading it
    assert out["gone"] == {"msg": "Second Song's folder is not there any more: it was moved or deleted",
                           "hidden": False, "reads": 1}   # break: the gone answer left in its row, not read again
    html = files["index.html"].decode()
    assert html.index('id="queue-box"') < html.index('id="done-screen"') < html.index('id="charts-box"')
    assert '<summary id="charts-title">Your charts</summary>' in html
    assert "Nothing is deleted from here." in html
