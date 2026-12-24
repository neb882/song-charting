"""The night's queue: songs left overnight are there in the morning, and a failed one is one click to chart again. The
page's server with a stand-in chart program (CHART) whose songs end as the test says; the uploads, the queue, queue.json
and the processes are the real ones. Made-up names only."""
import errno
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from songcharter import audio as A, proc
from songcharter.ui import jobs as J
from songcharter.ui import server as S
from test_ui_server import DOCTOR, call, guarded, song, upload

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the chart's process group is POSIX")

# argv: the control folder, the chart's folder, then the command line's own options. <control>/<title> holds how that
# song ends, a word a run ("dies ok": the first run fails, the second is well); each run's options go to runs.jsonl
CHART = r'''
import json, os, subprocess, sys, time
control, out = sys.argv[1:3]
title = next((a[8:] for a in sys.argv if a.startswith("--title=")), "?")
path = os.path.join(control, title)
how = (open(path).read().split() if os.path.exists(path) else []) or ["ok"]
with open(path, "w") as f:
    f.write(" ".join(how[1:]))
engines = os.path.join(control, "engines")   # the pids an earlier song's chart started and left
left = [p for p in (open(engines).read().split() if os.path.exists(engines) else [])
        if os.path.exists(f"/proc/{p}") and open(f"/proc/{p}/stat").read().rpartition(")")[2].split()[0] != "Z"]
with open(os.path.join(control, "runs.jsonl"), "a") as f:
    f.write(json.dumps([title, sys.argv[3:]]) + "\n")
with open(os.path.join(control, "left"), "a") as f:
    f.write(f"{title}: {left}\n")
how = how[0]

def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n")
    sys.stderr.flush()

ev(event="plan", stages=["decode", "guitar"])
if how == "hang":
    time.sleep(60)
if how == "killed":
    os.kill(os.getpid(), 9)
if how in ("orphans", "holds"):   # an engine that outlives its chart, with pipes of its own or with the chart's
    p = subprocess.Popen(["sleep", "60"], **({} if how == "holds" else dict(stdout=subprocess.PIPE,
                                                                           stderr=subprocess.PIPE)))
    with open(engines, "a") as f:
        f.write(f"{p.pid} ")
    os.kill(os.getpid(), 9)
if how in ("song", "tool", "gpu", "input", "stuck"):
    ev(event="error", kind=how, message=f"It failed: {how}\n\nthe engine's own lines")
    if how == "stuck":
        time.sleep(60)
    sys.exit(2)
ev(event="result", ok=True, exit=0, folder=out, title=title, artist="The Placeholders", work="/w", preview=None,
   summary="gate: OK")
if how == "lingers":
    time.sleep(60)
'''


@pytest.fixture
def night(tmp_path, monkeypatch):
    """A server over CHART: `add(title, *how, **options)` uploads a song and puts it into the list, `entries()` the
    list, `settled()` once nothing charts, `ran()` the titles in the order they ran, `restart()` songcharter closed and
    started again on the same home."""
    home, control = tmp_path / "home", tmp_path / "control"
    home.mkdir()
    control.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    script = tmp_path / "chart.py"
    script.write_text(CHART, encoding="utf-8")
    ctx = SimpleNamespace(home=home, control=control, lines=[], n=0, tmp=tmp_path)

    def command(song_file, out, options, threads):
        real = J.chart_command(Path(song_file), Path(out), options, threads)
        return [sys.executable, str(script), str(control), str(out), *real[4:]]

    def serve():
        ctx.app = S.App(home, jobs=J.Jobs(home, command=command, log=ctx.lines.append),
                        log=S.Log(None, console=ctx.lines.append), report=lambda: DOCTOR,
                        cache_root=tmp_path / "cache")
        ctx.servers = S.bind(ctx.app, [0])
        ctx.port = ctx.servers[0].server_address[1]

    def stop():
        ctx.app.queue.shutdown()
        for s in ctx.servers:
            s.shutdown()
            s.server_close()

    def post(path, body):
        status, _, data = call(ctx.port, "POST", path, json.dumps(body).encode(), guarded(ctx.port), timeout=30)
        return status, json.loads(data)

    def add(title, *how, **options):
        ctx.n += 1
        (control / title).write_text(" ".join(how))
        status, up = upload(ctx, song(tmp_path / "s.wav", 1.0 + ctx.n / 10), f"{title}.wav")
        assert status == 200, up
        status, d = post("/api/jobs", {"upload": up["id"], "options": {"title": title, **options}})
        assert status == 202, d
        return SimpleNamespace(upload=up["id"], entry=d["entry"], job=d["job"])

    def entries():
        return json.loads(call(ctx.port, "GET", "/api/queue")[2])["entries"]

    def settled(timeout=30):
        deadline = time.monotonic() + timeout
        while True:
            q = json.loads(call(ctx.port, "GET", "/api/queue")[2])
            states = [e["state"] for e in q["entries"]]
            if "charting" not in states and ("waiting" not in states or q["paused"]):
                return q
            assert time.monotonic() < deadline, q
            time.sleep(0.05)

    def runs():
        path = control / "runs.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    ctx.serve, ctx.stop, ctx.post, ctx.add, ctx.entries, ctx.settled, ctx.runs = (serve, stop, post, add, entries,
                                                                                  settled, runs)
    ctx.ran = lambda: [title for title, _ in runs()]
    ctx.restart = lambda: (stop(), serve())
    ctx.retry = lambda entry, **body: post("/api/queue/retry", {"entry": entry, **body})
    serve()
    yield ctx
    stop()


def states(q) -> list[str]:
    return [e["state"] for e in (q["entries"] if isinstance(q, dict) else q)]


def picture(ctx) -> str:
    from PIL import Image
    path = ctx.tmp / "cover.png"
    Image.new("RGB", (64, 64), (40, 90, 160)).save(path)
    status, _, body = call(ctx.port, "POST", "/api/upload/image", path.read_bytes(),
                           {**guarded(ctx.port), "X-Filename": "cover.png"})
    assert status == 200, body
    return json.loads(body)["id"]


# ------------------------------------------------------------------------------------------------ files it cannot read

def protected(tmp_path: Path) -> bytes:
    """An .m4a as a copy-protected one is: its header reads, its sound does not decode."""
    song(tmp_path / "plain.wav", 20)
    subprocess.run([A.ffmpeg_exe(), "-loglevel", "error", "-y", "-i", str(tmp_path / "plain.wav"), "-c:a", "aac",
                    str(tmp_path / "plain.m4a")], check=True)
    data = bytearray((tmp_path / "plain.m4a").read_bytes())
    at = data.find(b"mdat") + 4
    size = int.from_bytes(data[at - 8:at - 4], "big") - 8
    data[at:at + size] = np.random.default_rng(3).bytes(size)
    return bytes(data)


def test_a_file_that_does_not_decode_is_refused_when_it_is_dropped(night):
    """Two unreadable files, then three good ones: the two are refused at once, in plain words, with nothing kept; the
    three are charted. (Before, both were taken, failed, and paused the list with the three waiting.)"""
    for name, data in (("Broken Song.mp3", b"zog blim" * 400), ("Bought Song.m4a", protected(night.tmp)),
                       ("Empty Song.ogg", b"")):
        status, d = upload(night, data, name)
        assert (status, d["error"]) == (415, f"songcharter cannot read {name}: it may be damaged or copy-protected. "
                                             "Try another copy of it.")
    assert list((night.home / "uploads").iterdir()) == []
    for title in ("One", "Two", "Three"):
        night.add(title)
    q = night.settled()
    assert states(q) == ["ready"] * 3 and night.ran() == ["One", "Two", "Three"]


def test_an_upload_is_not_refused_when_the_check_itself_cannot_run(night, monkeypatch):
    monkeypatch.setattr(A, "head_seconds", lambda path: None)
    assert upload(night, b"zog blim" * 400, "Song.mp3")[0] == 200


def test_unreadable_songs_do_not_pause_the_list_and_failures_of_the_machine_do(night):
    """Two songs whose own file cannot be charted (their chart says so), then three good ones: all three are charted.
    Two that fail for another reason, a disk error among them, pause the list as before, a bad file between them or
    not."""
    night.add("Hold", "hang")   # the rest is in the list before the first of them charts
    night.add("Bad A", "song")
    night.add("Bad B", "song")
    for title in ("One", "Two", "Three"):
        night.add(title)
    night.app.jobs.cancel()
    q = night.settled()
    assert states(q) == ["cancelled"] + ["not_finished"] * 2 + ["ready"] * 3 and q["paused"] is None
    assert q["entries"][1]["error"] == "It failed: song"
    night.add("Hold on", "hang")
    for title, how in (("Four", "input"), ("Bad C", "song"), ("Five", "tool"), ("Six", "ok")):
        night.add(title, how)
    night.app.jobs.cancel()
    q = night.settled()
    assert q["paused"] == "failures" and states(q)[-1] == "waiting" and "Six" not in night.ran()


# ------------------------------------------------------------------------------------------------ Try again

def test_try_again_keeps_the_options_the_picture_and_the_place(night):
    """A song that did not finish is charted again in the row it has, with its own options and picture; a double click
    makes one chart; then the song is charted already, so a third is refused."""
    art = picture(night)
    given = {"album_art": art, "levels": ["expert", "hard"], "artist": "The Placeholders", "stems": True, "takes": 1}
    first = night.add("Paper Kite", "tool ok", **given)
    night.add("Tin Whistle")
    before = night.settled()["entries"]
    assert states(before) == ["not_finished", "ready"]
    got = []
    clicks = [threading.Thread(target=lambda: got.append(night.retry(first.entry))) for _ in range(2)]
    for t in clicks:
        t.start()
    for t in clicks:
        t.join()
    assert sorted(status for status, _ in got) == [202, 409], got
    assert next(d["error"] for s, d in got if s == 409) in ("This song is charting now.", "This song is charted already.")
    after = night.settled()["entries"]
    assert states(after) == ["ready", "ready"] and [e["id"] for e in after] == [e["id"] for e in before]
    assert after[0]["title"] == "Paper Kite"
    assert before[0]["run"] < before[1]["run"] == after[0]["run"]   # out of the page's fold of earlier songs
    one, _, two = night.runs()
    assert one == two and f"--album-art={S.read_upload(night.home, art, kind='image')['path']}" in two[1]
    assert {"--levels=expert,hard", "--stems", "--takes=1", "--artist=The Placeholders"} <= set(two[1])
    status, d = night.retry(first.entry)
    assert (status, d["error"]) == (409, "This song is charted already.")
    assert night.retry("nope")[0] == 409 and len(night.runs()) == 3


def test_try_again_starts_at_once_and_a_list_that_failures_paused_goes_on(night):
    """The list paused after two failures: Try again on the first of them charts it now, not after the songs that wait,
    and then the rest."""
    hold = night.add("Hold", "hang")
    one, _ = night.add("One", "tool ok"), night.add("Two", "tool")
    night.add("Three")
    night.app.jobs.cancel(hold.job)
    assert night.settled()["paused"] == "failures"
    status, d = night.retry(one.entry)
    assert (status, d["state"]) == (202, "charting") and d["job"]
    q = night.settled()
    assert states(q) == ["cancelled", "ready", "not_finished", "ready"] and q["paused"] is None
    assert night.ran() == ["Hold", "One", "Two", "One", "Three"]
    status, d = night.retry(hold.entry)   # a cancelled song too
    assert (status, d["state"]) == (202, "charting") and states(night.settled())[0] == "ready"


def test_try_again_waits_in_its_place_while_another_charts(night):
    """While another song charts it waits where it was, so it comes before the songs under it; pasted lyrics are for a
    song that starts at once, and the refusal changes nothing."""
    one = night.add("One", "tool ok")
    night.settled()
    hold = night.add("Hold", "hang")
    two = night.add("Two")
    status, d = night.retry(one.entry, lyrics="zorp quiv")
    assert status == 400 and d["error"] == J.LYRICS_WAIT and states(night.entries())[0] == "not_finished"
    assert night.retry(one.entry) == (202, {"job": None, "entry": one.entry, "state": "waiting"})
    for ref, words in ((one.entry, "waits in the list already"), (hold.entry, "is charting now"),
                       (two.entry, "waits in the list already")):
        status, d = night.retry(ref)
        assert status == 409 and words in d["error"]
    night.app.jobs.cancel(hold.job)
    night.settled()
    assert night.ran() == ["One", "Hold", "One", "Two"]


def test_try_again_on_a_song_that_was_added_again_makes_one_chart(night):
    """The failed song dropped again waits as another row: Try again on the old row is refused, as adding it a third
    time is, and the song is charted once more, not twice."""
    one = night.add("One", "tool ok ok")
    night.settled()
    night.add("Hold", "hang")
    body = {"upload": one.upload, "options": {"title": "One"}}
    assert night.post("/api/jobs", body)[0] == 202
    for status, d in (night.retry(one.entry), night.post("/api/jobs", body)):
        assert (status, d) == (400, {"error": J.ALREADY["waiting"]})
    night.app.jobs.cancel()
    assert states(night.settled()) == ["not_finished", "cancelled", "ready"] and night.ran().count("One") == 2


def test_try_again_after_songcharter_was_closed(night):
    """The list, the song's options and its picture are there after a restart, and so is Try again; the songs that were
    waiting still wait for Carry on."""
    art = picture(night)
    one = night.add("One", "tool ok", background=art, artist="The Placeholders")
    night.settled()
    night.add("Hold", "hang")
    night.add("Two")
    night.restart()
    q = json.loads(call(night.port, "GET", "/api/queue")[2])
    assert states(q) == ["not_finished", "waiting", "waiting"] and q["paused"] == "restart"
    status, d = night.retry(one.entry)
    assert (status, d["state"]) == (202, "charting")
    q = night.settled()
    assert states(q) == ["ready", "waiting", "waiting"] and q["paused"] == "restart"
    runs = [opts for title, opts in night.runs() if title == "One"]
    assert len(runs) == 2 and runs[0] == runs[1] and any(x.startswith("--background=") for x in runs[0])


def test_only_a_failure_of_the_gpu_offers_the_cpu(night, monkeypatch):
    """The entry's `gpu`: true for the GPU's own failure, false after a kill for memory, another failure, and on the
    CPU already. `device` "cpu" is the only other choice, and keeps the rest."""
    refs = {how: night.add(f"Song {how}", f"{how} {how}") for how in ("gpu", "killed", "tool")}
    night.app.queue.carry_on()   # after the first two failures
    q = night.settled()
    assert [(e["state"], e["gpu"]) for e in q["entries"]] == [("not_finished", True), ("not_finished", False),
                                                              ("not_finished", False)]
    assert night.retry(refs["gpu"].entry, device="cuda")[0] == 400
    assert night.retry(refs["gpu"].entry, device="cpu")[0] == 202
    q = night.settled()
    assert q["entries"][0]["gpu"] is False and q["entries"][0]["error"] == "It failed: gpu"   # it ran on the CPU
    first, *_, last = night.runs()
    assert [x for x in last[1] if x not in first[1]] == ["--device=cpu"]


def test_try_again_with_lyrics_asks_for_them_and_never_keeps_them(night):
    one = night.add("One", "tool tool ok", lyrics="zorp quiv")
    assert night.settled()["entries"][0]["lyrics"] is True
    assert night.retry(one.entry, lyrics="zorp blan")[0] == 202
    assert night.settled()["entries"][0]["lyrics"] is True
    assert night.retry(one.entry, lyrics=7)[0] == 400
    assert night.retry(one.entry)[0] == 202   # without them
    assert night.settled()["entries"][0]["lyrics"] is False
    assert [sum(x.startswith("--lyrics=/dev/fd/") for x in opts) for _, opts in night.runs()] == [1, 1, 0]
    assert "zorp" not in "".join(p.read_text(errors="replace") for p in night.home.rglob("*.*") if p.suffix in
                                 (".json", ".log")) + "".join(night.lines)


def test_try_again_asks_for_a_song_file_or_a_picture_that_has_gone(night):
    """The uploads go after 7 days: the page is told to ask for the file (`drop`), takes only that file, and the row
    keeps its options; a picture that has gone is said, as the song would come out without it."""
    art = picture(night)
    one, two = night.add("One", "tool ok", artist="The Placeholders"), night.add("Two", "tool", album_art=art)
    night.settled()
    data = Path(S.read_upload(night.home, one.upload)["path"]).read_bytes()
    for ref in (one.upload, art):
        shutil.rmtree(night.home / "uploads" / ref)
    status, d = night.retry(one.entry)
    assert status == 400 and d == {"error": "songcharter no longer has the song file of One.wav: drop it again.",
                                   "drop": True, "name": "One.wav"}
    status, d = night.retry(one.entry, upload=two.upload)
    assert status == 400 and d["error"].startswith("That is not the song file of One.wav") and "drop" not in d
    status, up = upload(night, data, "renamed since.wav")
    assert status == 200 and up["id"] == one.upload
    assert night.retry(one.entry, upload=up["id"])[0] == 202 and states(night.settled())[0] == "ready"
    first, *_, last = night.runs()
    assert first[1][1:] == last[1][1:]   # all but the file's own name
    status, d = night.retry(two.entry)
    assert status == 400 and "no longer has the album art you chose for Two.wav" in d["error"] and "drop" not in d
    assert states(night.entries())[1] == "not_finished"


def test_a_retry_that_cannot_start_leaves_its_row_as_it_was(night, monkeypatch):
    one = night.add("One", "tool")
    before = night.settled()["entries"][0]

    def broken(*args, **kwargs):
        raise J.JobRunning("20260101-000000")

    monkeypatch.setattr(night.app.jobs, "start", broken)
    assert night.retry(one.entry)[0] == 409
    assert night.entries()[0] == before
    kept = json.loads(J.queue_path(night.home).read_text(encoding="utf-8"))["entries"][0]
    assert kept["state"] == "not_finished" and kept["job"] == one.job


def test_try_again_on_a_full_disk_says_so_until_there_is_room(night, monkeypatch):
    one = night.add("One", "tool ok")
    night.settled()
    hold = night.add("Hold", "hang")
    night.add("Two")
    low = "C: is nearly full (under 10 GB free), so the queue is paused: free some space, then Carry on"
    monkeypatch.setattr(night.app.queue, "disk_low", lambda: low)
    night.app.jobs.cancel(hold.job)
    assert night.settled()["paused"] == "disk"
    assert night.retry(one.entry) == (400, {"error": low}) and states(night.entries())[0] == "not_finished"
    monkeypatch.setattr(night.app.queue, "disk_low", lambda: None)
    assert night.retry(one.entry)[0] == 202
    assert states(night.settled()) == ["ready", "cancelled", "ready"]


# ------------------------------------------------------------------------------------------------ nothing left behind

@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc (Linux)")
def test_a_chart_killed_under_its_engine_leaves_nothing_when_the_next_song_starts(night):
    """A chart that the system kills leaves its engine running, with pipes of its own (the next song started beside it)
    or with the chart's (the list waited for as long as the engine ran): it is stopped before the next one starts."""
    for title, how in (("Hold", "hang"), ("One", "orphans"), ("Two", "ok"), ("Three", "holds"), ("Four", "ok")):
        night.add(title, how)
    night.app.jobs.cancel()
    t0 = time.monotonic()
    q = night.settled()
    assert states(q) == ["cancelled", "not_finished", "ready", "not_finished", "ready"]
    assert (night.control / "left").read_text() == "Hold: []\nOne: []\nTwo: []\nThree: []\nFour: []\n"
    assert len((night.control / "engines").read_text().split()) == 2 and time.monotonic() - t0 < 20
    assert sum("with a program of its own still running: stopped" in line for line in night.lines) == 2


def test_a_chart_that_never_exits_after_its_result_is_stopped_and_stays_ready(night):
    """Its result is out and its files are in place, but its process hangs: it gets its time, then the next starts. So
    does one that hangs after its error, which stays not finished."""
    night.app.jobs.exit_timeout = 1.0
    night.add("Hold", "hang")
    night.add("One", "lingers")
    night.add("Two", "stuck")
    night.add("Three")
    night.app.jobs.cancel()
    q = night.settled()
    assert states(q) == ["cancelled", "ready", "not_finished", "ready"] and night.ran() == ["Hold", "One", "Two", "Three"]
    assert q["entries"][2]["error"] == "It failed: stuck"
    for what in ("result", "error"):
        assert any(f"its {what} is out, but it did not exit in 1 s: stopped" in line for line in night.lines), what
    assert J.EXIT_S == 30


@pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="needs /proc (Linux)")
def test_an_orphan_without_its_leader_is_stopped_only_when_it_is_proven_ours(tmp_path):
    """After a songcharter killed outright: a group whose leader has died too is stopped when a member carries the
    chart's job id; one with another's (its number given out again) is not touched."""
    path, job = J.pid_path(tmp_path), "20000101-000000"
    path.parent.mkdir(parents=True)
    for mark, stopped in ((job, True), ("20000101-000001", False), (None, False)):
        env = {**os.environ, **({J.JOB_ENV: mark} if mark else {})}
        leader = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!"], start_new_session=True, env=env,
                                  stdout=subprocess.PIPE, text=True)
        member = int(leader.stdout.readline())
        leader.wait(10)
        try:
            path.write_text(json.dumps({"pid": leader.pid, "start": "1", "job": job}), encoding="utf-8")
            assert J.proc_start(leader.pid) is None and proc.group_alive(leader.pid)
            assert J.stop_orphan(tmp_path, timeout=2) == (leader.pid if stopped else None), mark
            assert proc.group_alive(leader.pid) is not stopped and not path.exists()
        finally:
            if proc.alive(member):
                os.kill(member, 9)
            leader.stdout.close()


# ------------------------------------------------------------------------------------------------ disks and bugs

@pytest.mark.parametrize("code, status, says", [
    (errno.ENOSPC, 507, "C: (or WSL's disk) is full: free some space on C:, then try again"),
    (errno.EIO, 500, "songcharter could not write to its folder (Input/output error): C: may be full. Free some space "
                     "on C:, then close songcharter's window and start it again"),
    (errno.EROFS, 500, "songcharter could not write to its folder (Read-only file system): C: may be full. Free some "
                       "space on C:, then close songcharter's window and start it again")])
def test_a_disk_that_fails_is_said_in_plain_words(night, monkeypatch, code, status, says):
    """A song that cannot start for the disk, new or tried again: what to do, with no path and no "internal error"; the
    list stays as it was."""
    one = night.add("One", "tool")
    before = night.settled()["entries"]

    def full():
        raise OSError(code, os.strerror(code), "/a/made-up/path")

    monkeypatch.setattr(night.app.jobs, "_log_path", full)
    assert night.retry(one.entry) == (status, {"error": says})
    up = upload(night, song(night.tmp / "s.wav", 3.0), "Two.wav")[1]
    assert night.post("/api/jobs", {"upload": up["id"], "options": {}}) == (status, {"error": says})
    assert night.entries() == before


def test_a_bug_while_the_next_song_starts_pauses_the_list_and_says_so(night, monkeypatch):
    """Before, it was logged and the list stood still, with nothing on the page to press."""
    night.add("Hold", "hang")
    night.add("One")
    night.add("Two")
    with monkeypatch.context() as m:
        m.setattr(night.app.queue, "_low", lambda: 1 / 0)
        night.app.jobs.cancel()
        deadline = time.monotonic() + 10
        while night.app.queue.snapshot()["paused"] is None:
            assert time.monotonic() < deadline
            time.sleep(0.02)
        q = night.settled()
    assert q["paused"] == "problem" and states(q) == ["cancelled", "waiting", "waiting"]
    assert any("internal error after job" in line for line in night.lines)
    assert night.post("/api/queue/carry-on", {})[0] == 200
    assert states(night.settled()) == ["cancelled", "ready", "ready"]


def test_removing_a_song_starts_a_list_that_stands_still(night, monkeypatch):
    night.add("Hold", "hang")
    one = night.add("One")
    night.add("Two")
    with monkeypatch.context() as m:
        m.setattr(night.app.queue, "_on_end", lambda job: None)
        m.setattr(night.app.jobs, "on_end", None)
        night.app.jobs.cancel()
    assert states(night.entries()) == ["cancelled", "waiting", "waiting"] and night.app.queue.paused is None
    assert night.post("/api/queue/remove", {"entry": one.entry})[0] == 200
    assert states(night.settled()) == ["cancelled", "ready"] and night.ran() == ["Hold", "Two"]


def test_a_text_that_cannot_be_written_is_refused_and_never_stays_in_the_list(night, monkeypatch):
    """Half of a character's pair, or a NUL, in an option: a 400 that names the option (never a lyric's words). A text
    that gets past it does not stop the list's file either; a song that the list could not take is not left in it."""
    up = upload(night, song(night.tmp / "s.wav", 3.0), "One.wav")[1]
    for options, key in (({"title": "Zog \ud800"}, "title"), ({"artist": "a\0b"}, "artist"),
                         ({"solos": ["\udfff"]}, "solos"), ({"lyrics": "zorp \ud83d quiv"}, "lyrics")):
        status, d = night.post("/api/jobs", {"upload": up["id"], "options": options})
        assert (status, d["error"]) == (400, f"{key} holds a character that songcharter cannot write down: delete it, "
                                             "or type it again")
    assert night.post("/api/jobs", {"upload": up["id"], "options": {"name": "Zog \ud800"}})[0] == 400
    assert night.entries() == [] and night.runs() == []
    night.add("Hold", "hang")
    queue = night.app.queue
    entry, job = queue.add({"id": "0" * 16, "name": "Zog \ud800.wav", "seconds": 3}, {})
    assert job is None and any("queue.json could not be written" in line for line in night.lines)
    queue.remove(entry["id"])
    with monkeypatch.context() as m:
        m.setattr(queue, "_save", lambda: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            queue.add({"id": "1" * 16, "name": "Two.wav", "seconds": 3}, {})
    assert states(night.entries()) == ["charting"]
