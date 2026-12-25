"""songcharter.proc: a child started in a process group of its own, and the whole group stopped by Tree.kill, checked
by pid. The children are small Python programs and `sleep`; POSIX only."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from songcharter import proc

pytestmark = pytest.mark.skipif(os.name != "posix", reason="process groups are POSIX (Job Objects: M4-99)")

# a child that starts a grandchild (sleep 60), prints both pids, and sleeps; with "stubborn" it ignores SIGTERM
CHILD = r'''
import os, signal, subprocess, sys, time
if "stubborn" in sys.argv:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
grandchild = subprocess.Popen(["sleep", "60"])
print(os.getpid(), grandchild.pid, flush=True)
time.sleep(60)
'''


def started(*args: str) -> tuple[proc.Tree, int, int]:
    tree = proc.start([sys.executable, "-c", CHILD, *args], dict(os.environ), None, subprocess.PIPE, None)
    child, grandchild = map(int, tree.stdout.readline().split())
    return tree, child, grandchild


def test_kill_stops_the_child_and_its_grandchild():
    tree, child, grandchild = started()
    try:
        assert child == tree.pid and os.getpgid(grandchild) == tree.pgid == child != os.getpgid(0)
        assert proc.alive(child) and proc.alive(grandchild)
        t0 = time.monotonic()
        code = tree.kill()
        assert time.monotonic() - t0 < 4   # SIGTERM was enough: no wait for the SIGKILL
        assert code == -15 and tree.killed
        assert not proc.alive(child) and not proc.alive(grandchild)
        assert not proc.group_alive(tree.pgid)
        # idempotent: a second kill returns the same code at once
        t0 = time.monotonic()
        assert tree.kill() == -15 and time.monotonic() - t0 < 0.5
    finally:
        for pid in (child, grandchild):
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
        tree.popen.stdout.close()


def test_a_child_that_ignores_sigterm_gets_sigkill_after_the_timeout():
    tree, child, grandchild = started("stubborn")
    try:
        t0 = time.monotonic()
        code = tree.kill(timeout=1.0)
        took = time.monotonic() - t0
        assert code == -9 and 0.9 < took < 4, (code, took)
        assert not proc.alive(child) and not proc.alive(grandchild)   # it ignores SIGTERM too (inherited)
    finally:
        tree.popen.stdout.close()


# a leader that dies of SIGTERM, with a grandchild that ignores it (set before it says so, so no race)
TOUGH = r'''
import os, subprocess, sys, time
code = ("import signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); "
        "time.sleep(60)")
grandchild = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
grandchild.stdout.readline()
print(os.getpid(), grandchild.pid, flush=True)
time.sleep(60)
'''


def test_sigkill_reaches_a_member_that_outlives_sigterm_while_the_leader_dies():
    """The leader (the chart) dies at SIGTERM; a member that ignores it is still running, so after the timeout the
    group gets SIGKILL: none of it survives a cancel."""
    tree = proc.start([sys.executable, "-c", TOUGH], dict(os.environ), None, subprocess.PIPE, None)
    child = grandchild = None
    try:
        child, grandchild = map(int, tree.stdout.readline().split())
        t0 = time.monotonic()
        code = tree.kill(timeout=1.0)
        took = time.monotonic() - t0
        assert code == -15 and 0.9 < took < 4, (code, took)   # the leader went at SIGTERM; the group was waited for
        assert not proc.alive(child) and not proc.alive(grandchild) and not proc.group_alive(tree.pgid)
    finally:
        for pid in (child, grandchild):
            if pid is not None and proc.alive(pid):
                os.kill(pid, 9)
        tree.popen.stdout.close()


def test_kill_after_the_leader_exited_by_itself_still_stops_what_it_left():
    # the leader exits at once, leaving its grandchild running in the group
    script = "import subprocess; p = subprocess.Popen(['sleep', '60']); print(p.pid, flush=True)"
    tree = proc.start([sys.executable, "-c", script], None, None, subprocess.PIPE, None)
    try:
        orphan = int(tree.stdout.readline())
        assert tree.wait(10) == 0 and proc.alive(orphan) and proc.group_alive(tree.pgid)
        assert tree.kill() == 0 and not tree.killed
        assert not proc.alive(orphan)
    finally:
        tree.popen.stdout.close()


@pytest.mark.skipif(not os.path.exists("/proc/self/stat"), reason="needs /proc (Linux)")
def test_end_stops_what_the_leader_left_before_it_gives_the_number_back(monkeypatch):
    """end() waits for the leader; what its group still runs is signalled while the leader is not reaped, so the
    group's number cannot have been given to another program. A leader reaped, its group gone: no signal at all."""
    said = []
    real = os.killpg
    monkeypatch.setattr(os, "killpg", lambda pgid, sig: (sig and said.append((sig, os.path.exists(f"/proc/{pgid}"))),
                                                         real(pgid, sig))[1])
    script = "import subprocess; p = subprocess.Popen(['sh', '-c', 'trap \"\" TERM; echo $$; sleep 60 & wait; sleep 60'])"
    tree = proc.start([sys.executable, "-c", script], None, None, subprocess.PIPE, None)
    try:
        orphan = int(tree.stdout.readline())
        assert tree.end(timeout=0.5) == 0 and tree.left and not tree.killed
        assert not proc.alive(orphan) and said == [(15, True), (9, True)]
        assert tree.end() == tree.kill() == 0 and tree.left and len(said) == 2
    finally:
        tree.popen.stdout.close()
    done = proc.start(["true"])
    assert done.wait(10) == 0 and done.kill() == 0 and len(said) == 2
    clean = proc.start(["false"])
    assert clean.end() == 1 and not clean.left and len(said) == 2


def test_alive_counts_a_zombie_as_gone():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    deadline = time.monotonic() + 10
    while proc.alive(p.pid) and time.monotonic() < deadline:   # exited, not reaped yet: a zombie
        time.sleep(0.02)
    assert not proc.alive(p.pid)
    assert p.wait() == 0 and not proc.alive(p.pid)


def test_alive_counts_a_zombie_reaped_while_it_looks_as_gone(monkeypatch):
    """What failed on CI on 2026-12-25: the process was there for the signal and reaped before /proc was read."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    read = Path.read_text

    def reaped_first(self, *args, **kwargs):
        p.wait()
        return read(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", reaped_first)
    assert not proc.alive(p.pid)


def test_alive_without_proc_goes_by_the_signal(monkeypatch):
    def none(self, *args, **kwargs):
        raise FileNotFoundError(self)
    monkeypatch.setattr(Path, "read_text", none)
    assert proc.alive(os.getpid())
