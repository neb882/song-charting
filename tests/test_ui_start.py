"""`songcharter ui` started twice, and its window paused: one server a home (state/server.lock), and a console that
never holds the page up. Real processes, on free ports, over a home of the test's own."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

import songcharter
from songcharter import proc
from songcharter.ui import jobs as J, server as S
from test_ui_server import DOCTOR, call, free_ports, guarded, song, upload

pytestmark = pytest.mark.skipif(os.name != "posix", reason="flock and terminals are POSIX")

ROUNDS = int(os.environ.get("SONGCHARTER_TEST_STARTS", "4"))   # the two starts at one moment, this many times
# a chart that no SIGTERM ends, with an engine that one does; "<its pid> <its engine's>" goes to the file `charts`
CHART = r'''
import os, signal, subprocess, time
engine = subprocess.Popen(["sleep", "60"])
signal.signal(signal.SIGTERM, signal.SIG_IGN)
with open("charts", "a") as f:
    f.write(f"{os.getpid()} {engine.pid}\n")
time.sleep(60)
'''
# argv: CHART and the ports. It loads the server, says so, waits for a line, and starts
START = r'''
import sys
from songcharter.ui import jobs as J, server as S
S.PORTS = [int(x) for x in sys.argv[2:]]
J.Jobs.__init__.__defaults__ = (lambda *a: [sys.executable, "-c", sys.argv[1]], *J.Jobs.__init__.__defaults__[1:])
S.wsl.is_wsl = lambda: False
S.ANSWER_S = 2.0
print("ready", flush=True)
sys.stdin.readline()
sys.exit(S.main(browser=False))
'''
# START, with a window that hangs up once more while the line about stopping is on its way to it
TWICE = START.replace("sys.exit(", '''
import os, signal
line = S.console_line
def again(text, fd=1):
    if text == "SIGHUP: stopping":
        os.kill(os.getpid(), signal.SIGHUP)
        line("again", fd)
    line(text, fd)
S.console_line = again
sys.exit(''')


@pytest.fixture
def start(tmp_path, monkeypatch):
    """`start(*ports)`: a songcharter ui about to start (`go` starts it) on the test's home; every one is killed at the
    end."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    env = {**os.environ, "SONGCHARTER_HOME": str(home), "PYTHONPATH": str(Path(songcharter.__file__).parents[1])}
    monkeypatch.setattr(S.wsl, "is_wsl", lambda: False)
    procs = []

    def begin(*ports, go=True, code=START, **kw):
        p = subprocess.Popen([sys.executable, "-c", code, CHART, *map(str, ports)], env=env, cwd=tmp_path, text=True,
                             stdin=subprocess.PIPE, **{"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, **kw})
        procs.append(p)
        if "stdout" not in kw:
            assert p.stdout.readline() == "ready\n"
        if go:
            starts(p)
        return p

    def charts():
        path = tmp_path / "charts"
        return [[int(p) for p in line.split()] for line in path.read_text().splitlines()] if path.exists() else []

    def charting(n):
        deadline = time.monotonic() + 30
        while len(charts()) < n or not charts()[-1][1:]:
            assert time.monotonic() < deadline, f"chart {n} did not start"
            time.sleep(0.02)
        return charts()[n - 1]

    def chart(port):
        _, up = upload(SimpleNamespace(port=port), song(tmp_path / "s.wav"), "One.wav")
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
        return charting(1)

    begin.home, begin.chart, begin.charting = home, chart, charting
    yield begin
    for p in procs:
        if p.poll() is None:
            p.kill()
            p.wait(10)
        for pipe in (p.stdin, p.stdout):
            if pipe is not None:
                pipe.close()
    for pid in sum(charts(), []):
        if proc.alive(pid):
            os.kill(pid, signal.SIGKILL)


def starts(p) -> None:
    p.stdin.write("\n")
    p.stdin.flush()


def answering(port, timeout=30):
    deadline = time.monotonic() + timeout
    while (got := S.hello(port)) is None or not got["url"]:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    return got


def test_two_starts_at_the_same_moment_make_one_server(start):
    """A double click on the shortcut: one server each time; the other finds it and exits 0. (Before: two servers on
    one home, in 5 of 5 tries, each with its own list and its own chart.)"""
    ports = free_ports(2)
    for _ in range(ROUNDS):
        both = [start(*ports, go=False) for _ in range(2)]
        for p in both:
            starts(p)
        deadline = time.monotonic() + 40
        while all(p.poll() is None for p in both):
            assert time.monotonic() < deadline, "both run"
            time.sleep(0.02)
        second, first = sorted(both, key=lambda p: p.poll() is None)
        assert first.poll() is None and second.returncode == 0
        url = answering(ports[0])["url"]
        assert second.stdout.read() == f"songcharter is running already: {url}\n" and S.hello(ports[1]) is None
        first.send_signal(signal.SIGTERM)
        assert first.wait(20) == 0


def test_a_second_start_on_another_port_and_one_behind_a_proxy_find_the_first(start, monkeypatch):
    """--port says nothing about another home: the running page is opened. A proxy set for the whole machine, with no
    exception for this machine's own address, does not hide it."""
    one, two = free_ports(2)
    start(one)
    url = answering(one)["url"]
    second = start(two)
    assert second.wait(30) == 0 and second.stdout.read() == f"songcharter is running already: {url}\n"
    with socket.socket() as dead:
        dead.bind(("127.0.0.1", 0))   # bound, not listening: a proxy that refuses
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr(urllib.request, "_opener", None)   # urlopen's own, made before the proxy was set
        monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{dead.getsockname()[1]}")
        assert S.hello(one)["url"] == url


def test_a_server_that_hangs_is_said_and_one_that_was_killed_holds_nothing(start):
    """The lock is the process's: a hung server keeps it, and the second start says what to do (exit 2, no second
    server); a killed one, or a state folder that uninstall deleted under it, stops nothing."""
    one, two = free_ports(2)
    first = start(one)
    answering(one)
    first.send_signal(signal.SIGSTOP)
    second = start(two)
    assert second.wait(30) == 2
    assert second.stdout.read() == ("songcharter: error: songcharter is running but does not answer: close its window, "
                                    "then start it again. No such window? Restart the PC\n")
    assert S.hello(two) is None
    first.kill()
    first.wait(10)
    second = start(two)
    assert answering(two)["url"] and json.loads((start.home / "state" / "server.lock").read_text())["pid"] == second.pid
    S.shutil.rmtree(start.home / "state")   # as `songcharter uninstall` does
    assert S.HomeLock(start.home).take()


def test_a_window_that_hangs_up_twice_stops_the_server(start):
    """A closed window in which songcharter was typed says so twice, once from the kernel and once from the shell, the
    second often while the first is being dealt with: the server stops all the same. (Before, its log waited for itself
    in about half of such closes, and the next start was refused: "is running but does not answer".)"""
    port = free_ports(1)[0]
    p = start(port, code=TWICE)
    answering(port)
    p.send_signal(signal.SIGHUP)
    assert p.wait(20) == 0
    lines = p.stdout.read().splitlines()
    assert lines[-3:] == ["again", "SIGHUP: stopping", "stopped"] and lines.count("SIGHUP: stopping") == 1


def test_a_start_while_the_last_one_stops_waits_for_its_end(start):
    """The window closed and songcharter started again at once: the old server still answers while it stops its chart,
    and its page is not opened."""
    lock = S.HomeLock(start.home)
    assert lock.take()
    app = S.App(start.home, log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR)
    servers = S.bind(app, [0])
    port, other = servers[0].server_address[1], free_ports(1)[0]
    lock.say(app.url)
    app.stopping = True
    try:
        p = start(port, other)
        time.sleep(1.5)
        assert p.poll() is None and S.hello(other) is None
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()
        lock.release()
    deadline = time.monotonic() + 30
    while not any(S.hello(x) for x in (port, other)):
        assert p.poll() is None and time.monotonic() < deadline
        time.sleep(0.05)


def test_a_start_while_the_last_one_stops_its_chart_ends_up_serving(start):
    """The same with the real server, told to stop while its chart takes 5 s to die: it says so itself, and the second
    start serves once it has gone. (Before, the second said that songcharter runs, and nothing did.)"""
    ports = free_ports(2)
    first = start(*ports)
    answering(ports[0])
    leader, engine = start.chart(ports[0])
    first.send_signal(signal.SIGHUP)
    second = start(*ports)
    assert first.wait(30) == 0 and not proc.alive(leader) and not proc.alive(engine)
    deadline = time.monotonic() + 30
    while not any(S.hello(x) for x in ports):
        assert second.poll() is None and time.monotonic() < deadline
        time.sleep(0.05)
    assert second.poll() is None


needs_proc = pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="needs /proc (Linux)")


@needs_proc
def test_carry_on_waits_until_the_chart_of_a_killed_songcharter_is_stopped(start):
    """A tab left open presses Carry on as soon as the new songcharter answers, while the old chart takes 5 s to die:
    the song starts again only then, and chart.pid names the new chart. (Before, both ran on one song, and the file
    was deleted under the new one.)"""
    port = free_ports(1)[0]
    first = start(port)
    answering(port)
    old = start.chart(port)
    first.kill()
    first.wait(10)
    assert all(proc.alive(p) for p in old)
    start(port)
    answering(port)
    assert proc.alive(old[0])   # it answers before the old chart is gone
    assert call(port, "POST", "/api/queue/carry-on", b"{}", guarded(port), timeout=30)[0] == 200
    assert not any(proc.alive(p) for p in old)
    new = start.charting(2)
    assert proc.alive(new[0]) and json.loads(J.pid_path(start.home).read_text(encoding="utf-8"))["pid"] == new[0]


@needs_proc
def test_the_engine_of_a_killed_songcharters_dead_chart_is_stopped_at_the_next_start(start):
    """The songcharter and its chart both killed, the engine left: it is known by the job that the page put into the
    chart's environment."""
    port = free_ports(1)[0]
    first = start(port)
    answering(port)
    leader, engine = start.chart(port)
    first.kill()
    first.wait(10)
    os.kill(leader, signal.SIGKILL)
    deadline = time.monotonic() + 10
    while proc.alive(leader):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    assert proc.alive(engine)
    start(port)
    answering(port)
    assert call(port, "GET", "/api/queue", timeout=30)[0] == 200   # answered once the old chart is seen to
    assert not proc.alive(engine)


# argv: none. The window (stdout, a terminal) is paused as Ctrl+S does; what happened goes to stderr
PAUSED = r'''
import fcntl, json, os, sys, termios, time
from songcharter.ui import server as S
def ixon():
    return bool(termios.tcgetattr(1)[0] & termios.IXON)
said = {"before": ixon()}
t = S.Terminal()
log = S.Log(None, t.line)
said["open"] = ixon()
log("first")
termios.tcflow(1, termios.TCOOFF)
t0 = time.monotonic()
log("while it is paused")
said["took"] = time.monotonic() - t0
termios.tcflow(1, termios.TCOON)
log("afterwards")
said["shared"] = bool(fcntl.fcntl(1, fcntl.F_GETFL) & os.O_NONBLOCK)
t.close()
said["after"] = ixon()
print(json.dumps(said), file=sys.stderr, flush=True)
'''


def test_a_paused_window_drops_lines_and_does_not_wait(start):
    """The lines while it is paused are dropped, the ones after it are shown; stdout itself, which the launcher shares,
    stays as it was, and Ctrl+S works again once songcharter has stopped."""
    import pty
    master, slave = pty.openpty()
    try:
        p = subprocess.run([sys.executable, "-c", PAUSED], stdout=slave, stderr=subprocess.PIPE, timeout=30, text=True,
                           env={**os.environ, "PYTHONPATH": str(Path(songcharter.__file__).parents[1])})
        said = json.loads(p.stderr)
        assert said.pop("took") < 1
        assert said == {"before": True, "open": False, "shared": False, "after": True}
        assert os.read(master, 4096).replace(b"\r", b"") == b"first\nafterwards\n"
    finally:
        os.close(master)
        os.close(slave)


def test_ctrl_s_in_the_window_leaves_the_page_answering(start):
    """Ctrl+S, or a window nobody reads while text is selected in it: a request that writes a line does not wait.
    (Before, the first one held the log's lock, and the page and the list with it.)"""
    import pty
    port = free_ports(1)[0]
    master, slave = pty.openpty()
    read = threading.Event()
    read.set()
    seen = SimpleNamespace(data=b"")

    def clear(times):   # each writes a line, "queue: the list cleared"
        for _ in range(times):
            assert call(port, "POST", "/api/queue/clear", b"{}", guarded(port), timeout=5)[0] == 200

    def drain():
        while True:
            read.wait()
            try:
                got = os.read(master, 4096)
            except OSError:   # the last end of it closed
                return
            seen.data += got

    try:
        p = start(port, stdout=slave)
        threading.Thread(target=drain, daemon=True).start()
        answering(port)
        os.write(master, b"\x13")
        time.sleep(0.2)
        clear(5)
        deadline = time.monotonic() + 5
        while seen.data.count(b"the list cleared") < 5:   # Ctrl+S does nothing at all
            assert time.monotonic() < deadline
            time.sleep(0.05)
        read.clear()
        clear(1200)   # 30 KB: more than a terminal holds
        log = next((start.home / "logs").glob("ui-*.log")).read_text(encoding="utf-8")
        assert log.count("the list cleared") == 1205
        p.send_signal(signal.SIGTERM)
        assert p.wait(15) == 0
    finally:
        read.set()
        os.close(slave)
        os.close(master)
