"""Charting a song again never destroys the chart that was there: the page's re-chart moves the earlier folder to
<home>/replaced/<stamp>/<name> at the swap (`chart --keep-earlier`, assemble._swap). First over the real server, whose
child is the real `songcharter chart` with test_pipeline's stand-in engines (the assembling, the gate, the swap and
the stems for real); then the swap and the put-back alone. Made-up names only."""
import errno
import http.client
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import songcharter.assemble as AS
from songcharter import wsl
from songcharter.errors import InputError, ToolError
from songcharter.ui import jobs as J
from songcharter.ui import server as S
from test_pipeline import write_song

DOCTOR = {"device": {"chosen": "cpu", "reason": "no NVIDIA GPU found"}, "gpu": None, "guitar_device": "cpu",
          "guitar_reason": "no GPU", "notes": [], "ok": True, "cpu": {"logical": 4, "threads_default": 3},
          "problems": [], "components": {}}
EDIT = b"\n// edited by hand\n"
# `songcharter chart` with the stand-in engines; `mode` (a file's text) holds any of "gate" (the gate fails), "drums"
# (hangs before the swap), "preview" (hangs after it), "raise" (a bug after the preview) and "linger" (hangs after its
# result)
CHILD = r'''
import sys, time
from pathlib import Path
tests, mode, argv = sys.argv[1], Path(sys.argv[2]).read_text(), sys.argv[3:]
sys.path.insert(0, tests)
import test_pipeline as T
import songcharter.assemble as AS
import songcharter.pipeline as P
from songcharter.cli import main

class Engines(T.standins()):
    def drums(self, *a):
        if "drums" in mode:
            print("hanging", flush=True)
            time.sleep(60)
        return super().drums(*a)
    def preview(self, *a):
        if "preview" in mode:
            print("hanging", flush=True)
            time.sleep(60)
        return super().preview(*a)

P.Engines = Engines
if "gate" in mode:
    real = AS.verify_folder
    AS.verify_folder = lambda *a, **k: real(*a, **k) + [AS.GateIssue(None, None, "fake", "a gate error")]
if "raise" in mode:
    def prune(*a, **k):
        raise KeyError("a bug after the preview")
    P.cache.prune = prune
code = main(argv)
if "linger" in mode:
    print("hanging", flush=True)
    time.sleep(60)
sys.exit(code)
'''


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    """The song's bytes, one cache for this file's charts (its stages come from it after the first), and where the
    first chart `had` makes is kept."""
    root = tmp_path_factory.mktemp("song")
    write_song(root / "song.flac")
    return (root / "song.flac").read_bytes(), root / "cache", root / "library"


@pytest.fixture
def page(tmp_path, monkeypatch, song):
    """A server whose charts are real but for the engines, with the song uploaded."""
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    monkeypatch.setenv("SONGCHARTER_CACHE", str(song[1]))
    home, mode, child = tmp_path / "home", tmp_path / "mode", tmp_path / "child.py"
    home.mkdir()
    mode.write_text("")
    child.write_text(CHILD, encoding="utf-8")
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")

    def command(*a):
        cmd = J.chart_command(*a)
        return [cmd[0], str(child), str(Path(__file__).parent), str(mode), *cmd[3:]]

    jobs = J.Jobs(home, command=command)
    app = S.App(home, jobs=jobs, log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR)
    servers = S.bind(app, [0])
    port = servers[0].server_address[1]

    def request(method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
            conn.request(method, path, body=data, headers={"X-Songcharter": "1", "Origin": f"http://127.0.0.1:{port}",
                                                           "Content-Length": str(len(data or b"")), **headers})
            r = conn.getresponse()
            return r.status, json.loads(r.read())
        finally:
            conn.close()

    def upload():
        status, answer = request("POST", "/api/upload", song[0], **{"X-Filename": "song.flac"})
        assert status == 200, answer
        return answer

    def start(**options):
        status, answer = request("POST", "/api/jobs", {"upload": upload()["id"], "options": {
            "instruments": ["drums"], "preview": False, **options}})
        assert status == 202 and answer["job"], answer
        return jobs.current

    def chart(**options):
        job = start(**options)
        assert job.wait_end(120)
        job.reader.join(30)
        status, results = request("GET", f"/api/jobs/{job.id}/results")
        assert status == 200
        return job, results

    def had():
        """The song's chart, made before: its folder (charted once for this file, then a copy, to save the time)."""
        if song[2].is_dir():
            shutil.copytree(song[2], home / "library")
        else:
            chart()
            shutil.copytree(home / "library", song[2])
        folder, = (home / "library").glob("*/*")
        return folder

    def listed():
        return [c["folder"] for c in request("GET", "/api/library")[1]["charts"]]

    def kept():
        return sorted(p for p in (home / "replaced").glob("*/*"))

    yield SimpleNamespace(home=home, mode=mode, request=request, upload=upload, start=start, chart=chart,
                          had=had, listed=listed, kept=kept, jobs=jobs)
    jobs.shutdown()
    for s in servers:
        s.shutdown()
        s.server_close()


def read(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def edit(folder: Path) -> bytes:
    with open(folder / "notes.chart", "ab") as f:
        f.write(EDIT)
    return (folder / "notes.chart").read_bytes()


def forget(folder: Path) -> bytes:
    """report.json as an older version wrote it, without `files`; what it was."""
    record = (folder / "report.json").read_bytes()
    report = json.loads(record)
    del report["files"]
    (folder / "report.json").write_text(json.dumps(report), encoding="utf-8")
    return record


def hang(page, job) -> None:
    """Until the child says it hangs (its last line but the events)."""
    deadline = time.monotonic() + 60
    while "hanging" not in job.tail and time.monotonic() < deadline:
        time.sleep(0.05)
    assert "hanging" in job.tail, job.events[-1]


def test_a_chart_edited_by_hand_survives_charting_the_song_again(page, monkeypatch):
    """Chart, edit notes.chart, put a file of one's own beside it, chart again with the stems: the edited chart is in
    replaced/, whole, the new one in its place, the results say so and Open opens it; the options form is told of the
    edit before, not after. The same song charted once more, unedited, comes out the same and keeps no copy. (Breaks:
    --keep-earlier not passed; check_output refusing the text file; `earlier` left out of the result or the results;
    another file's hash recorded.)"""
    opened = []
    monkeypatch.setattr(wsl, "open_url", lambda url: opened.append(url) or True)
    job, results = page.chart()
    folder = job.out
    assert job.state == "done" and results["earlier"] is False and page.upload()["edited"] is False
    first = (folder / "notes.chart").read_bytes()
    assert page.request("POST", "/api/open", {"what": "earlier", "job": job.id}) == (
        400, {"error": "no earlier chart was kept"})
    edited = edit(folder)
    (folder / "my notes.txt").write_text("mine", encoding="utf-8")
    before = read(folder)
    assert page.upload()["edited"] is True
    job, results = page.chart(stems=True)
    assert job.state == "done" and results["ok"] and results["earlier"] is True, job.events[-1]
    kept, = page.kept()
    assert kept.name == folder.name and read(kept) == before and before["notes.chart"] == edited
    assert (folder / "notes.chart").read_bytes() == first and not (folder / "my notes.txt").exists()
    assert folder.with_name(folder.name + " (stems)").is_dir() and results["stems"]["files"]
    assert page.listed() == [folder.name] and page.upload()["edited"] is False
    status, answer = page.request("POST", "/api/open", {"what": "earlier", "job": job.id})
    assert status == 200 and answer["path"] == str(kept)
    job, results = page.chart()
    assert job.state == "done" and results["earlier"] is False and page.kept() == [kept]
    assert folder.with_name(folder.name + " (stems)").is_dir()   # an earlier run's stems stay beside it


def test_a_failed_gate_and_the_failed_chart_he_edited(page):
    """A re-chart that fails its check leaves the edited chart where it is, in the list, beside the failed one; a
    failed chart edited by hand, or with no record of its files, is not deleted by the next good one, and an unedited
    one goes as before (breaks: the swap before the gate; _remove_build without as_built asked, or on its None)."""
    folder = page.had()
    edited = edit(folder)
    page.mode.write_text("gate")
    job, results = page.chart()
    failed = folder.with_name(folder.name + ".failed")
    assert results["ok"] is False and results["earlier"] is False
    assert (folder / "notes.chart").read_bytes() == edited and not page.kept()
    assert sorted(page.listed()) == [folder.name, failed.name]
    fixed = edit(failed)
    page.mode.write_text("")
    job, results = page.chart()
    assert results["ok"] and [(k / "notes.chart").read_bytes() for k in page.kept()] == [edited]
    assert (failed / "notes.chart").read_bytes() == fixed
    with open(failed / "notes.chart", "r+b") as f:   # as it was built, but an older version's: nobody knows
        f.truncate(len(fixed) - len(EDIT))
    record = forget(failed)
    before = read(failed)
    page.chart()
    assert read(failed) == before
    (failed / "report.json").write_bytes(record)     # known to be as it was built: stale, so cleared
    page.chart()
    assert page.listed() == [folder.name]


def test_a_cancelled_or_killed_chart_leaves_the_edited_one(page):
    """Cancelled before the build is in place, cancelled after it (during the preview), and killed by the system then:
    the edited chart is in its folder and in the list, whole, and nothing is left beside it or in replaced/ (breaks:
    the swap when the job starts; _put_back left out of cancel, or of _finish)."""
    folder = page.had()
    edit(folder)
    before = read(folder)
    for mode, end in (("drums", "cancelled"), ("preview", "cancelled"), ("preview", "failed")):
        page.mode.write_text(mode)
        job = page.start(preview=True)
        hang(page, job)
        assert bool(page.kept()) is (mode == "preview")
        if end == "cancelled":
            assert page.request("POST", f"/api/jobs/{job.id}/cancel")[1]["state"] == end
        else:
            os.killpg(job.tree.pid, signal.SIGKILL)
            assert job.wait_end(30) and job.state == end
        assert read(folder) == before and page.listed() == [folder.name] and not page.kept(), mode
        assert [p.name for p in folder.parent.iterdir()] == [folder.name], mode
    assert not list((page.home / "replaced").iterdir())


CHANGES = {
    "a cover added": lambda f: (f / "album.jpg").write_bytes(b"my cover"),
    "song.ini changed": lambda f: (f / "song.ini").write_text("[song]\nname = Mine\n", encoding="utf-8"),
    "song.ogg replaced": lambda f: (f / "song.ogg").write_bytes(b"my mix"),
    "a file removed": lambda f: (f / "drums.ogg").unlink(),
    "notes.chart removed": lambda f: (f / "notes.chart").unlink()}


def test_anything_changed_beside_the_notes_is_kept(page):
    """A cover added, song.ini or song.ogg changed, a file or notes.chart itself removed: the song charted again, with
    the same notes, moves that folder whole to replaced/, and the options form says so before. An untouched chart
    is replaced in place, with nothing kept and nothing said (breaks: the notes alone compared; _ours asked instead of
    as_built; an added or a removed file not counted)."""
    folder = page.had()
    first, inode = (folder / "notes.chart").read_bytes(), folder.stat().st_ino
    (folder / "Thumbs.db").write_bytes(b"the system's")   # clutter is nobody's change
    assert page.upload()["edited"] is False and page.chart()[1]["earlier"] is False
    assert folder.stat().st_ino == inode and not page.kept()
    seen = []
    for what, change in CHANGES.items():
        change(folder)
        before = read(folder)
        assert page.upload()["edited"] is True, what
        job, results = page.chart()
        assert job.state == "done" and results["ok"] and results["earlier"] is True, (what, job.events[-1])
        kept, = set(page.kept()) - set(seen)
        seen.append(kept)
        assert read(kept) == before, what
        assert (folder / "notes.chart").read_bytes() == first and AS.as_built(folder) is True, what


def test_a_chart_of_an_older_version_is_moved_and_not_called_edited(page):
    """No record of its files: nobody knows whether it was changed, so the page says nothing and the folder is kept,
    with the cover somebody may have put there (breaks: None taken for as built; None taken for changed)."""
    folder = page.had()
    (folder / "album.jpg").write_bytes(b"my cover, perhaps")
    forget(folder)
    before = read(folder)
    assert page.upload()["edited"] is False
    assert page.chart()[1]["earlier"] is True
    kept, = page.kept()
    assert read(kept) == before


def test_a_failed_gate_cancelled_leaves_both_folders(page):
    """An edited chart, and an edited failed one with a file of the person's own beside its notes, which refuses
    nothing. The next chart fails its check too and is cancelled in the preview: both folders are as they were (breaks:
    the `earlier` event naming the output, not the .failed folder; .failed checked without --keep-earlier)."""
    folder = page.had()
    page.mode.write_text("gate")
    failed = Path(page.chart()[1]["folder"])
    assert failed == folder.with_name(folder.name + ".failed")
    edit(folder)
    edit(failed)
    (failed / "my notes.txt").write_text("mine", encoding="utf-8")
    good, bad = read(folder), read(failed)
    page.mode.write_text("gate preview")
    job = page.start(preview=True)
    hang(page, job)
    assert [k.name for k in page.kept()] == [failed.name]
    assert page.request("POST", f"/api/jobs/{job.id}/cancel")[1]["state"] == "cancelled"
    assert read(folder) == good and read(failed) == bad and not page.kept()


def test_a_cancel_after_the_result_keeps_the_new_chart(page):
    """The chart has sent its result and its process is still exiting when the cancel comes: the job is done, the new
    chart stays in its place and the edited one in replaced/ (break: cancel putting back whatever the job sent)."""
    folder = page.had()
    first = read(folder)["notes.chart"]
    edit(folder)
    before = read(folder)
    page.mode.write_text("linger")
    job = page.start()
    hang(page, job)
    assert job.result()["earlier"] and page.request("POST", f"/api/jobs/{job.id}/cancel")[1]["state"] == "done"
    kept, = page.kept()
    assert read(kept) == before and (folder / "notes.chart").read_bytes() == first


def test_a_chart_that_fails_after_its_build_puts_the_earlier_one_back(page):
    """A bug after the preview: the child says so itself (its `error` event) and exits 3; the edited chart is back
    (break: put back only when the child died without a word)."""
    folder = page.had()
    edit(folder)
    before = read(folder)
    page.mode.write_text("raise")
    job, _ = page.chart()
    assert job.state == "failed" and job.returncode == 3 and "a bug after the preview" in job.events[-1]["message"]
    assert any(e["event"] == "earlier" for e in job.events)
    assert read(folder) == before and not page.kept() and page.listed() == [folder.name]


def test_a_new_chart_changed_before_the_cancel_is_kept(page):
    """The new chart is in place and its preview runs; somebody edits it, or its report.json goes, then cancels: the
    earlier chart is back, and the new one is in replaced/, not deleted (breaks: _put_back deleting without a look, or
    only when as_built says False)."""
    folder = page.had()
    edit(folder)
    before, seen = read(folder), []
    page.mode.write_text("preview")
    for change in (edit, lambda f: (f / "report.json").unlink()):
        job = page.start(preview=True)
        hang(page, job)
        change(folder)
        changed = read(folder)
        assert page.request("POST", f"/api/jobs/{job.id}/cancel")[1]["state"] == "cancelled"
        kept, = set(page.kept()) - set(seen)
        seen.append(kept)
        assert read(folder) == before and read(kept) == changed != before
        assert [p.name for p in folder.parent.iterdir()] == [folder.name]
        assert len(list((page.home / "replaced").iterdir())) == len(seen)


def test_a_version_charted_differently_touches_no_other(page):
    """"Chart it differently" goes into v2/ beside an edited first chart, which stays as it is (break: the versions
    sent through the first one's folder)."""
    job, _ = page.chart(instruments=["guitar"])
    edit(job.out)
    before = read(job.out)
    status, answer = page.request("POST", f"/api/jobs/{job.id}/again", {})
    assert status == 202 and answer["version"] == 2, answer
    again = page.jobs.current
    assert again.wait_end(120) and again.state == "done", again.events[-1]
    assert again.out == job.out.parent / "v2" / job.out.name and (again.out / "notes.chart").is_file()
    assert read(job.out) == before and not page.kept()


# ------------------------------------------------------------------------------------------------ the swap alone

def built(tmp_path: Path, notes: str, name: str = "Made-Up Band - Song") -> Path:
    """A finished build in its staging folder beside `name`."""
    staging = Path(AS.tempfile.mkdtemp(prefix=f".{name}.", suffix=".partial", dir=tmp_path))
    (staging / "notes.chart").write_text(notes, encoding="utf-8")
    (staging / "song.ini").write_text("[song]\n", encoding="utf-8")
    (staging / "report.json").write_text(json.dumps({"files": {n: AS.file_sha256(staging / n)
                                                                    for n in ("notes.chart", "song.ini")}}), encoding="utf-8")
    return staging


def notes(folder: Path) -> str:
    return (folder / "notes.chart").read_text(encoding="utf-8")


def visible(tmp_path: Path) -> list[str]:
    return sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("notes.chart"))


def test_the_swap_keeps_what_differs(tmp_path):
    """Another notes.chart, or any file of the person's own: the whole folder goes to replaced/, and the new one takes
    its place with the old one's mode; the same notes and nothing else: no copy (breaks: the comparison left out or
    turned round; an added file not counted; mkdtemp's 0700 kept)."""
    out, keep = tmp_path / "Song", tmp_path / "replaced"
    assert AS._install(built(tmp_path, "A"), out, keep) is None and notes(out) == "A"
    out.chmod(0o755)
    assert AS.as_built(out) is True
    assert AS._install(built(tmp_path, "A"), out, keep) is None and not keep.exists()
    (out / "mine").mkdir()   # a folder of his
    assert AS.as_built(out) is False
    (out / "mine").rmdir()
    (out / "backing.mp3").write_bytes(b"mine")
    kept = AS._install(built(tmp_path, "A"), out, keep)
    assert sorted(p.name for p in kept.iterdir()) == ["backing.mp3", "notes.chart", "report.json", "song.ini"]
    assert not (out / "backing.mp3").exists() and out.stat().st_mode & 0o777 == 0o755
    (out / "notes.chart").write_text("A edited", encoding="utf-8")
    assert AS.as_built(out) is False
    kept = AS._install(built(tmp_path, "B"), out, keep)
    assert (notes(kept), notes(out)) == ("A edited", "B")
    assert not list(tmp_path.glob(".*"))
    for report in ("{}", "[]", "not json", '{"files": ["notes.chart", "song.ini"]}'):   # an older version's: not known
        (out / "report.json").write_text(report, encoding="utf-8")
        assert AS.as_built(out) is None


def test_without_keep_earlier_nothing_changes(tmp_path):
    """The command line without --keep-earlier: replaced in place, and refused with a file of one's own in it."""
    out = tmp_path / "Song"
    AS._install(built(tmp_path, "A"), out)
    assert AS._install(built(tmp_path, "B"), out) is None and visible(tmp_path) == ["Song/notes.chart"]
    (out / "mine.txt").write_text("x", encoding="utf-8")
    with pytest.raises(InputError, match="holds what a build does not write"):
        AS.check_output(out)
    AS.check_output(out, tmp_path / "replaced")


@pytest.mark.parametrize("name", ['What? "Live" <1>: a|b*', "nul.", "気持ち" * 26, "Song [Live].failed"])
def test_two_in_the_same_second_and_names_windows_refuses(tmp_path, monkeypatch, name):
    """Three re-charts within one second each keep theirs, under the folder's own name whatever is in it (breaks: the
    stamp folder shared; the name made again)."""
    monkeypatch.setattr(AS.time, "strftime", lambda *a: "20260102-030405")
    out, keep = tmp_path / name, tmp_path / "replaced"
    kept = [AS._install(built(tmp_path, text, name), out, keep) for text in "ABCD"]
    assert kept[0] is None and [notes(k) for k in kept[1:]] == ["A", "B", "C"] and notes(out) == "D"
    assert [k.relative_to(keep) for k in kept[1:]] == [Path(s) / name for s in (
        "20260102-030405", "20260102-030405-2", "20260102-030405-3")]


def failing(monkeypatch, when, code):
    """os.rename raising `code` for the calls `when(source, target)` says."""
    real = os.rename

    def rename(a, b):
        if when(Path(a), Path(b)):
            raise OSError(code, os.strerror(code), str(a))
        return real(a, b)
    monkeypatch.setattr(AS.os, "rename", rename)


def test_a_swap_that_fails_leaves_the_old_chart(tmp_path, monkeypatch):
    """A full disk when the new folder goes into place, or for replaced/ itself: a ToolError in plain words, the old
    chart where it was, nothing left in replaced/. When even the way back fails, the old chart is still in replaced/
    (breaks: the put-back left out; the clean-up deleting a folder that is not empty)."""
    out, keep = tmp_path / "Song", tmp_path / "replaced"
    AS._install(built(tmp_path, "mine"), out, keep)
    new = built(tmp_path, "new")
    with monkeypatch.context() as mp:
        failing(mp, lambda a, b: a == new, errno.ENOSPC)
        with pytest.raises(ToolError, match="could not be moved aside .No space left on device.*stays where it was"):
            AS._install(new, out, keep)
    assert notes(out) == "mine" and notes(new) == "new" and not list(keep.iterdir())
    with monkeypatch.context() as mp:
        failing(mp, lambda a, b: b == out, errno.EIO)
        with pytest.raises(ToolError):
            AS._install(new, out, keep)
    assert [notes(p) for p in keep.glob("*/Song")] == ["mine"]
    (tmp_path / "file").write_text("", encoding="utf-8")
    AS._install(built(tmp_path, "mine"), out, keep)
    with pytest.raises(ToolError, match="stays where it was"):
        AS._install(new, out, tmp_path / "file")
    assert notes(out) == "mine"


def test_replaced_on_another_file_system(tmp_path, monkeypatch):
    """A rename refused as crossing file systems: the old folder is copied, then the new one put in place, then the
    old one deleted; a disk that fills during the copy leaves the old one where it was and no half copy (breaks:
    EXDEV raised; the old folder deleted before the copy is whole; the half copy left)."""
    out, keep = tmp_path / "Song", tmp_path / "replaced"
    AS._install(built(tmp_path, "mine"), out, keep)
    failing(monkeypatch, lambda a, b: a == out and keep in b.parents, errno.EXDEV)
    new, real = built(tmp_path, "new"), AS.shutil.copytree

    def full(a, b, **k):
        real(a, b, **k)
        (Path(b) / "notes.chart").unlink()
        raise shutil.Error([(str(a), str(b), "[Errno 28] No space left on device")])

    with monkeypatch.context() as mp:
        mp.setattr(AS.shutil, "copytree", full)
        with pytest.raises(ToolError, match="copying it failed"):
            AS._install(new, out, keep)
    assert notes(out) == "mine" and not list(keep.iterdir())
    with monkeypatch.context() as mp:   # the new folder does not go in: the old one is back
        failing(mp, lambda a, b: a == new or a == out and keep in b.parents, errno.EXDEV)
        with pytest.raises(ToolError):
            AS._install(new, out, keep)
    assert notes(out) == "mine"
    kept = AS._install(new, out, keep)
    assert (notes(kept), notes(out)) == ("mine", "new") and not list(tmp_path.glob(".*"))


def test_a_put_back_that_fails_loses_neither_chart(tmp_path, monkeypatch):
    """The earlier chart cannot be moved back: it stays in replaced/, the new one in its place, and the log says where
    (breaks: the new one deleted first; its own way back left out)."""
    out, keep, said = tmp_path / "Song", tmp_path / "replaced", []
    AS._install(built(tmp_path, "mine"), out, keep)
    kept = AS._install(built(tmp_path, "new"), out, keep)
    job = SimpleNamespace(id="1", out=out, events=[{"event": "earlier", "folder": str(kept), "was": str(out)}])
    failing(monkeypatch, lambda a, b: a == kept, errno.EIO)
    J.Jobs._put_back(SimpleNamespace(log=said.append, home=tmp_path), job)
    assert (notes(out), notes(kept)) == ("new", "mine") and f"stays in {kept}" in said[0]
    assert not list(tmp_path.glob(".*"))
    (out / "notes.chart").write_text("new, edited", encoding="utf-8")   # so its place is replaced/, and it stays too
    J.Jobs._put_back(SimpleNamespace(log=said.append, home=tmp_path), job)
    assert (notes(out), notes(kept)) == ("new, edited", "mine") and f"stays in {kept}" in said[1]
    assert list(keep.iterdir()) == [kept.parent]


def test_the_folders_must_be_apart(tmp_path):
    from songcharter import pipeline as P
    (tmp_path / "s.wav").write_bytes(b"x")
    for keep in ("out", "out/replaced"):
        with pytest.raises(InputError, match="must be apart"):
            P.chart(tmp_path / "s.wav", tmp_path / "out", P.Options(work=tmp_path / "w", keep_earlier=tmp_path / keep))


# ------------------------------------------------------------------------------------------------ the page

LINES = r"""
(async () => {
  const lines = (ups) => { ctx.editedLine(ups); return els["edited-line"].hidden ? null : els["edited-line"].textContent; };
  const out = { none: lines([{}]), one: lines([{ edited: true }]), some: lines([{ edited: true }, {}, { edited: true }]) };
  ctx.showDone("Ready", "", "", {});
  out.before = els["earlier-row"].hidden;
  ctx.renderBuilt({ folder: "/h/x", earlier: true });
  out.kept = els["earlier-row"].hidden;
  ctx.renderBuilt({ folder: "/h/x", earlier: false });
  out.not = els["earlier-row"].hidden;
  vm.runInContext('state.shown = "20260101-000000"', ctx);
  await ctx.openFolder("earlier", els["built-msg"]);
  out.asked = asked.filter((a) => a[1] === "/api/open").map((a) => a[2]);
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_says_so(tmp_path):
    """app.js in node: the options form's line for a song (or some of several) whose files were changed, the Done screen's row
    only when the earlier chart was kept, and its Open names the job, never a path."""
    from test_ui_feedback import PAGE
    script = tmp_path / "page.cjs"
    script.write_text(PAGE[:PAGE.index("(async () => {")] + LINES, encoding="utf-8")
    (tmp_path / "app.js").write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(tmp_path / "app.js")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {
        "none": None, "one": "You changed files in this song's chart folder: charting it again makes a new one, and "
                             "yours is kept.",
        "some": "You changed files in the chart folder of 2 of these songs: charting them again makes new ones, and "
                "yours are kept.",
        "before": True, "kept": False, "not": True, "asked": [{"what": "earlier", "job": "20260101-000000"}]}
