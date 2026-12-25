"""The installed entry point (songcharter.launch): the environment it gives the command line, an install that has not
finished, --from-shortcut waiting for Enter after a failure (in a real child process, stdin from a pipe), and
uninstall's two answers in a temporary home."""
import json
import os
import shlex
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from songcharter import __version__, cli, launch, wsl, wslsetup

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {"home": "/h", "node": "/h/runtime/node/bin/node", "autochart": "/h/runtime/autochart",
           "allin1_python": "/h/runtime/allin1/bin/python", "scan_chart": "/h/runtime/scan-chart/scan.cjs",
           "ffmpeg": "/h/runtime/env/ffmpeg", "hf_home": "/c/songcharter/models/hf", "models_complete": True,
           "songcharter": __version__}


def test_environment_fills_in_what_the_person_has_not_set():
    base = {"PATH": "/usr/bin:/h/runtime/node/bin:/bin", "SONGCHARTER_NODE": "/my/node", "HF_HOME": "/my/hf"}
    env = launch.environment(RUNTIME, base)
    assert env["SONGCHARTER_NODE"] == "/my/node" and env["HF_HOME"] == "/my/hf"   # the person's win
    assert env["PATH"] == "/h/runtime/node/bin:/usr/bin:/bin"                     # but for PATH: Node first, once
    assert {k: env[k] for k in ("SONGCHARTER_HOME", "SONGCHARTER_AUTOCHART", "SONGCHARTER_ALLIN1_PYTHON",
                                "SONGCHARTER_SCAN_CHART", "FFMPEG", "HF_HUB_DISABLE_SYMLINKS_WARNING",
                                "PYTHONUTF8", "HF_HUB_OFFLINE")} == {
        "SONGCHARTER_HOME": "/h", "SONGCHARTER_AUTOCHART": "/h/runtime/autochart",
        "SONGCHARTER_ALLIN1_PYTHON": "/h/runtime/allin1/bin/python", "SONGCHARTER_SCAN_CHART":
        "/h/runtime/scan-chart/scan.cjs", "FFMPEG": "/h/runtime/env/ffmpeg", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
    assert env["PYTHONSAFEPATH"] == "1"
    assert "SONGCHARTER_OFFLINE" not in env   # the lyrics weights download on first use (the release gate's major)
    assert base == {"PATH": "/usr/bin:/h/runtime/node/bin:/bin", "SONGCHARTER_NODE": "/my/node", "HF_HOME": "/my/hf"}
    env = launch.environment({**RUNTIME, "allin1_python": None, "models_complete": False}, {"PATH": "/bin"})
    assert "SONGCHARTER_ALLIN1_PYTHON" not in env   # the memory rule left allin1 out: the librosa fallback
    assert "HF_HUB_OFFLINE" not in env and "SONGCHARTER_OFFLINE" not in env
    for other in ("0.0.9", None):   # an update that was stopped: what the new version adds can still come from the hub
        env = launch.environment({**RUNTIME, "songcharter": other}, {"PATH": "/bin"})
        assert "HF_HUB_OFFLINE" not in env and env["SONGCHARTER_ALLIN1_PYTHON"] == "/h/runtime/allin1/bin/python"
    for mine in ("0", "1"):   # the person's own value stays
        assert launch.environment(RUNTIME, {"SONGCHARTER_OFFLINE": mine})["SONGCHARTER_OFFLINE"] == mine


def test_the_hub_is_quiet_in_the_launchers_environment():
    """M5-08: a hub download in a chart (models deleted, the install's models not complete) has no bars as wide as
    the terminal and no "unauthenticated requests" warning (the hub logs it at warning level; HF_HUB_VERBOSITY=error
    keeps its errors), with or without the install's models; a value the person set wins."""
    for complete in (True, False):
        env = launch.environment({**RUNTIME, "models_complete": complete}, {"PATH": "/bin"})
        assert env["HF_HUB_DISABLE_PROGRESS_BARS"] == "1" and env["HF_HUB_VERBOSITY"] == "error"
    mine = {"HF_HUB_DISABLE_PROGRESS_BARS": "0", "HF_HUB_VERBOSITY": "debug"}
    assert {k: launch.environment(RUNTIME, mine)[k] for k in mine} == mine


def test_the_installed_app_downloads_the_lyrics_weights_on_first_use(tmp_path, monkeypatch):
    """The release gate's major finding: runtime_record always writes models_complete, and the launcher once set
    SONGCHARTER_OFFLINE=1 with it, so the aligner's weights (which the install does not fetch) could never download
    and pasted lyrics were never added. Here: runtime.json as runtime_record writes it, launch.main's environment,
    then the lyrics engine's lookup with a stand-in for the download. It downloads once; the file then there is only
    checked (no download); the hub stays offline; SONGCHARTER_OFFLINE=1 set by the person still refuses it."""
    import dataclasses
    import hashlib

    from songcharter import runtime as R
    from songcharter.engines import lyrics as E
    home = tmp_path / "home"
    R.runtime_file(home).parent.mkdir(parents=True)
    R._write_json(R.runtime_file(home), R.runtime_record(R.Setup(home, tmp_path / "app", "cpu")))
    assert json.loads(R.runtime_file(home).read_text(encoding="utf-8"))["models_complete"] is True
    weights = b"stand-in weights"
    method = dataclasses.replace(E.METHODS[E.DEFAULT_METHOD], sha256=hashlib.sha256(weights).hexdigest())
    models, downloads, seen = tmp_path / "models", [], []

    def download(url, part):
        downloads.append(url)
        part.write_bytes(weights)

    def chart(argv):   # what the chart's lyrics stage does, under the environment the launcher set
        seen.append({k: os.environ.get(k) for k in ("SONGCHARTER_OFFLINE", "HF_HUB_OFFLINE")})
        try:
            return 0 if E.weights_path(method, models, download=download).read_bytes() == weights else 1
        except E.Unavailable as e:
            seen.append(str(e))
            return 2

    monkeypatch.setattr(launch, "_cli", chart)
    for person in ({}, {"SONGCHARTER_OFFLINE": "1"}):
        monkeypatch.setattr(os, "environ", {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
                                            "SONGCHARTER_HOME": str(home), **person})
        if person:
            (models / "lyrics" / method.file).unlink()
            assert launch.main(["chart", "s.mp3", "--out", "o", "--lyrics", "l.txt"]) == 2
            assert seen[-2:] == [{"SONGCHARTER_OFFLINE": "1", "HF_HUB_OFFLINE": "1"},
                                 f"the aligner's weights are not in {models / 'lyrics'} and SONGCHARTER_OFFLINE=1"]
            assert len(downloads) == 1 and not (models / "lyrics" / method.file).exists()
            continue
        assert launch.main(["chart", "s.mp3", "--out", "o", "--lyrics", "l.txt"]) == 0
        assert seen == [{"SONGCHARTER_OFFLINE": None, "HF_HUB_OFFLINE": "1"}] and downloads == [method.url]
        assert launch.main([]) == 0 and downloads == [method.url]   # already there: checked, not fetched again


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A songcharter home with a runtime.json, as $SONGCHARTER_HOME. os.environ comes back as it was afterwards:
    launch.main sets the install's variables in this process."""
    saved = dict(os.environ)
    h = tmp_path / "home"
    (h / "runtime").mkdir(parents=True)
    (h / "runtime" / "runtime.json").write_text(json.dumps({**RUNTIME, "home": str(h)}), encoding="utf-8")
    monkeypatch.setenv("SONGCHARTER_HOME", str(h))
    yield h
    os.environ.clear()
    os.environ.update(saved)


def test_main_runs_the_command_line_with_the_installs_environment(home, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "main", lambda argv: calls.append((argv, os.environ.get("SONGCHARTER_HOME"))) or 0)
    monkeypatch.delenv("PYTHONUTF8", raising=False)
    assert launch.main(["chart", "x.mp3", "--out", "o"]) == 0
    assert calls == [(["chart", "x.mp3", "--out", "o"], str(home))] and os.environ["PYTHONUTF8"] == "1"
    assert launch.main([]) == 0 and calls[-1][0] == ["ui"]   # no arguments: the page
    (home / "runtime" / "runtime.json").unlink()
    assert launch.main(["doctor"]) == 2
    assert capsys.readouterr().err == "songcharter is not installed: run the install line again\n"


def child(home: Path, *args: str) -> subprocess.Popen:
    env = {**os.environ, "SONGCHARTER_HOME": str(home), "PYTHONPATH": str(ROOT), "PYTHONUNBUFFERED": "1"}
    return subprocess.Popen([sys.executable, "-m", "songcharter.launch", *args], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=str(ROOT))


def test_from_the_shortcut_a_failure_waits_for_enter(home):
    """The shortcut's window closes when the command ends: after a non-zero exit (here argparse's, for a command
    that does not exist) the launch waits for Enter on stdin; after exit 0 it does not wait."""
    p = child(home, "no-such-command", "--from-shortcut")
    time.sleep(2.0)
    assert p.poll() is None   # still waiting
    out, err = p.communicate("\n", timeout=60)
    assert p.returncode == 2
    assert "invalid choice: 'no-such-command'" in err
    assert out.endswith("songcharter stopped (exit status 2); the error is above.\nPress Enter to close this window ")
    p = child(home, "--version", "--from-shortcut")
    out, err = p.communicate(timeout=60)   # stdin closed at once: no wait
    assert p.returncode == 0 and "Press Enter" not in out
    (home / "runtime" / "runtime.json").unlink()
    p = child(home, "ui", "--from-shortcut")
    time.sleep(1.0)
    assert p.poll() is None
    out, err = p.communicate("\n", timeout=60)
    assert p.returncode == 2 and "songcharter is not installed" in err and "Press Enter" in out


# ------------------------------------------------------------------------------------------------ uninstall

@pytest.fixture
def installed(tmp_path, monkeypatch):
    """An install in a temporary $HOME with every folder uninstall knows, on plain Linux (no WSL), and the uv cache
    of another project of the person's (~/.cache/uv), which is not songcharter's: install.sh's is runtime/uv-cache."""
    user = tmp_path / "user"
    for var in ("SONGCHARTER_HOME", "XDG_CACHE_HOME", "UV_CACHE_DIR", "WSL_DISTRO_NAME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setattr(wsl, "OSRELEASE", tmp_path / "no-osrelease")
    home = user / ".local" / "share" / "songcharter"
    files = {home / "app" / "0.1.0" / "pyproject.toml": 10, home / "runtime" / "state" / "install.done": 10,
             home / "runtime" / "runtime.json": 10, home / "runtime" / "env" / "lib" / "torch.so": 3000,
             home / "runtime" / "autochart" / "models" / "m.onnx": 4000, home / "bin" / "uv": 500,
             home / "runtime" / "uv-cache" / "archive-v0" / "w": 5000,
             home / "library" / "a" / "notes.chart": 600, home / "uploads" / "u" / "song.mp3": 700,
             home / "exports" / "x.zip": 100,
             home / "replaced" / "20260101-120000" / "a" / "notes.chart": 300,
             home / "logs" / "ui.log": 10, home / "doctor.json": 10,
             user / ".cache" / "uv" / "archive-v0" / "w": 5000,
             user / ".cache" / "songcharter" / "models" / "hf" / "f": 800,
             user / ".cache" / "songcharter" / "work" / "song-1" / "stems.npy": 9000,
             user / ".local" / "bin" / "songcharter": 0}
    for path, size in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
    (user / ".local" / "bin" / "songcharter").write_text(
        f'#!/bin/sh\nexec "{home}/runtime/env/bin/python" -m songcharter.launch "$@"\n', encoding="utf-8")
    return user, home


def run_uninstall(args, answers):
    said, asked = [], []
    answers = list(answers)

    def ask(question, default):
        asked.append((question, default))
        return answers.pop(0)

    assert launch.uninstall(args, ask=ask, say=said.append, running=lambda: None) == 0
    return said, asked


def run_rm(line, user):
    """The printed line, run as it is; only inside the test's own home."""
    rm, flags, *paths = shlex.split(line)
    assert (rm, flags) == ("rm", "-rf") and paths and all(Path(p).is_relative_to(user) for p in paths), line
    subprocess.run(["bash", "-c", line], check=True)


def test_uninstall_no_keeps_the_downloads(installed):
    user, home = installed
    said, asked = run_uninstall([], [False])
    assert not (home / "app").exists() and not (home / "runtime" / "state").exists()
    assert not (user / ".local" / "bin" / "songcharter").exists()
    cache = user / ".cache"
    for kept in (home / "runtime" / "runtime.json", home / "runtime" / "env" / "lib" / "torch.so", home / "bin" / "uv",
                 home / "runtime" / "uv-cache" / "archive-v0" / "w", cache / "uv" / "archive-v0" / "w",
                 cache / "songcharter" / "models" / "hf" / "f",
                 cache / "songcharter" / "work" / "song-1" / "stems.npy", home / "library" / "a" / "notes.chart",
                 home / "replaced" / "20260101-120000" / "a" / "notes.chart"):
        assert kept.is_file(), kept
    [(question, default)] = asked
    assert default is False and question.startswith(
        "Also delete the downloads (Python packages, Node, autochart and its models: about 0.0 GB) and your song "
        "caches, your charts, their earlier versions and ratings, and the songs still waiting (0.0 GB)?")
    assert "[y/N]" in question and f"kept {home / 'runtime'} and {cache / 'songcharter' / 'models'}: a reinstall " \
        "reuses them, and downloads only install.sh and the app (about 1 MB)" in said
    # the one line that deletes the rest, run as a person would: all that is left but the charts and the earlier ones an
    # install into Clone Hero moved out, some edited by hand; where both are is said
    [line] = [x for x in said if "type this line in Ubuntu: " in x]
    assert f"Your charts stay in {home / 'library'}" in said
    assert f"The earlier versions of your charts stay in {home / 'replaced'}" in said
    run_rm(line.partition("type this line in Ubuntu: ")[2], user)
    assert sorted(p.name for p in home.iterdir()) == ["library", "replaced"] and not (cache / "songcharter").exists()
    assert (home / "replaced" / "20260101-120000" / "a" / "notes.chart").is_file()
    assert (home / "library" / "a" / "notes.chart").is_file() and (cache / "uv" / "archive-v0" / "w").is_file()
    assert said[-1].startswith("To remove everything, if this Ubuntu holds nothing else: wsl --unregister Ubuntu")


def told_songcharter(home, ratings=True, waiting=True):
    """state/ as the page leaves it: a rating with a marked spot, by the page's own code, and a list with a song that
    waits (or one that is done)."""
    from songcharter.ui import feedback
    from songcharter.ui import jobs as J
    entry = {"id": "e1", "state": "waiting" if waiting else "ready", "upload": {"id": "u", "name": "song.mp3"},
             "options": {}, "run": 1}
    J.queue_path(home).parent.mkdir(parents=True)
    J.queue_path(home).write_text(json.dumps({"version": 1, "run": 1, "entries": [entry]}), encoding="utf-8")
    assert J.queued_uploads(home) == ({"u"} if waiting else set())
    if ratings:
        feedback.change(home, "a", {"rating": 4}, 60.0, parts=["guitar"])
        feedback.change(home, "a", {"add": {"at": "0:20", "reasons": ["missing_notes"], "note": "my own words"}}, 60.0,
                        parts=["guitar"])
    return {p: p.read_bytes() for p in sorted((home / "state").rglob("*")) if p.is_file()}


@pytest.mark.parametrize("ratings, waiting, says", [
    (True, True, "Your ratings, marked spots and notes, and your list with the songs still waiting, stay in {}"),
    (True, False, "Your ratings, marked spots and notes stay in {}"),
    (False, True, "Your list with the songs still waiting stays in {}"),
    (False, False, None)])
def test_the_line_uninstall_prints_takes_nothing_he_typed(installed, ratings, waiting, says):
    """What he told the page about his charts, and the songs that wait with their files, outlast the printed line, and what
    is said to stay is what does (breaks: state/ in the line; the waiting song's file in it; ratings said to stay where
    there are none; the files of songs long charted kept)."""
    user, home = installed
    kept = told_songcharter(home, ratings, waiting)
    song = home / "uploads" / "u" / "song.mp3"
    said, _ = run_uninstall([], [False])
    [line] = [x for x in said if "type this line in Ubuntu: " in x]
    run_rm(line.partition("type this line in Ubuntu: ")[2], user)
    assert {p: p.read_bytes() for p in sorted((home / "state").rglob("*")) if p.is_file()} == kept
    assert sorted(p.name for p in home.iterdir()) == ["library", "replaced", "state"] + ["uploads"] * waiting
    assert song.is_file() == waiting
    assert line.startswith("To delete that and the rest, but not what is named below, type this line")
    assert [x for x in said if x.endswith(f" in {home / 'state'}")] == ([says.format(home / "state")] if says else [
        f"What the page remembers stays in {home / 'state'}"])
    assert (f"The song files they need stay in {home / 'uploads'}" in said) == waiting
    if ratings and waiting:   # and a new install finds them
        from songcharter.ui import feedback
        from songcharter.ui import jobs as J
        assert J.queued_uploads(home) == {"u"} and feedback.summary(feedback.read(home, "a", None))["rating"] == 4


def test_a_song_cut_off_while_it_charted_waits_too(installed):
    """The list as a power cut leaves it, a song in it still "charting": it is charted again at the next start, so its file
    outlasts the printed line, and the words say so (break: the file in the line, with no word about it)."""
    user, home = installed
    told_songcharter(home, ratings=False)
    queue = home / "state" / "queue.json"
    queue.write_text(queue.read_text(encoding="utf-8").replace('"waiting"', '"charting"'), encoding="utf-8")
    said, _ = run_uninstall([], [False])
    [line] = [x for x in said if "type this line in Ubuntu: " in x]
    run_rm(line.partition("type this line in Ubuntu: ")[2], user)
    assert (home / "uploads" / "u" / "song.mp3").is_file()
    assert f"Your list with the songs still waiting stays in {home / 'state'}" in said
    assert f"The song files they need stay in {home / 'uploads'}" in said


@pytest.mark.parametrize("text", [b'{"version": 1, "entr', b"", b"[1, 2]", b'{"entries": null}', b'{"entries": [7, null]}',
                                  b"\xff\xfe\x00"])
def test_a_damaged_list_does_not_stop_an_uninstall(installed, text):
    """A queue.json cut short, or that holds something else: no song is said to wait, and the uninstall goes through (break:
    a traceback in the middle of it, the launcher still there)."""
    user, home = installed
    queue = home / "state" / "queue.json"
    queue.parent.mkdir()
    queue.write_bytes(text)
    said, _ = run_uninstall([], [False])
    [line] = [x for x in said if "type this line in Ubuntu: " in x]
    assert str(home / "uploads") in line and f"What the page remembers stays in {home / 'state'}" in said
    assert queue.read_bytes() == text and not (user / ".local" / "bin" / "songcharter").exists()


def test_uninstall_names_only_the_chart_folders_there_are(installed):
    user, home = installed
    launch.shutil.rmtree(home / "replaced")
    said, _ = run_uninstall([], [False])
    assert f"Your charts stay in {home / 'library'}" in said and not any("earlier" in x for x in said)


def test_uninstall_yes_deletes_everything_and_sizes_the_question(installed, monkeypatch):
    user, home = installed
    sizes = []
    monkeypatch.setattr(launch, "du", lambda paths: sizes.append(sorted(p.name for p in paths)) or 2_500_000_000)
    said, asked = run_uninstall([], [True])
    assert sizes == [["models", "runtime"], ["exports", "library", "replaced", "uploads", "work"]]   # uv's cache is in runtime/
    assert ("about 2.5 GB) and your song caches, your charts, their earlier versions and ratings, and the songs still "
            "waiting (2.5 GB)?") in asked[0][0]
    cache = user / ".cache"
    for gone in (home, cache / "songcharter", user / ".local" / "bin" / "songcharter"):
        assert not gone.exists(), gone
    assert (user / ".local" / "bin").is_dir()   # only our launcher goes
    assert (cache / "uv" / "archive-v0" / "w").is_file()   # and never another project's uv cache


def test_uninstall_changes_nothing_while_songcharter_runs(installed, monkeypatch, capsys):
    """The page may be charting, and uninstall would delete the program under it. A server busy with a chart answers
    late (here after 1 s): install.sh waits 3 s for each port, and so does this."""
    from songcharter.ui import server
    assert launch.PORTS == server.PORTS
    assert f"\nUI_TIMEOUT_S={launch.HELLO_TIMEOUT_S} " in (ROOT / "packaging" / "linux" / "install.sh").read_text(
        encoding="utf-8")
    user, home = installed
    before = sorted(p for p in user.rglob("*"))

    class Hello(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            assert self.path == "/api/hello"
            time.sleep(1)
            body = json.dumps({"app": "songcharter", "version": __version__}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Hello)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(launch, "PORTS", [httpd.server_address[1]])
    try:
        assert launch.uninstall(["--yes"], ask=lambda q, d: pytest.fail(q)) == 2
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert capsys.readouterr().err == ("songcharter: songcharter is still running: close the songcharter window first, "
                                       "then type this again. Nothing was changed.\n")
    assert sorted(p for p in user.rglob("*")) == before
    assert launch.uninstall(["--yes"], ask=lambda q, d: pytest.fail(q)) == 0 and not home.exists()   # closed: it goes


def test_uninstall_runs_on_the_standard_library_alone(installed):
    """An install closed in the middle of an update may have lost any package: -S leaves site-packages out. Its look
    at the ports too, with no port of this machine's asked."""
    user, home = installed
    code = ("import sys; from songcharter import launch; launch.PORTS = [0, 1]; assert launch._running() is None; "
            "sys.exit(launch.main(['uninstall', '--yes']))")
    p = subprocess.run([sys.executable, "-PS", "-c", code], capture_output=True, text=True, timeout=60,
                       env={"HOME": str(user), "PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT)})
    assert p.returncode == 0 and "songcharter is uninstalled." in p.stdout and not home.exists(), p.stderr


@pytest.mark.parametrize("stuck, words", [("uploads", "then type songcharter uninstall again"),
                                          ("runtime", "type this line, which deletes the rest: rm -rf ")])
def test_an_uninstall_that_cannot_delete_a_file_can_be_done_again(installed, monkeypatch, capsys, stuck, words):
    """The command goes last. While its Python is whole it can be typed again; once runtime/ was begun it may not run,
    so the line that deletes the rest is printed."""
    user, home = installed
    real, launcher = launch.shutil.rmtree, user / ".local" / "bin" / "songcharter"

    def rmtree(path, *a, **kw):
        if Path(path).name == stuck or (stuck == "runtime" and Path(path) == home):
            raise PermissionError(13, "Permission denied", str(home / stuck))
        return real(path, *a, **kw)

    monkeypatch.setattr(launch.shutil, "rmtree", rmtree)
    assert launch.uninstall(["--yes"], say=lambda s: None, running=lambda: None) == 2
    err = capsys.readouterr().err
    assert words in err and f"{home / stuck} could not be deleted (Permission denied)" in err
    assert launcher.is_file() and (home / "runtime" / "env" / "lib" / "torch.so").is_file()
    monkeypatch.setattr(launch.shutil, "rmtree", real)
    if stuck == "runtime":
        run_rm(err.partition("deletes the rest: ")[2], user)
    else:
        assert launch.uninstall(["--yes"], say=lambda s: None, running=lambda: None) == 0
    assert not home.exists() and not launcher.exists()


def test_du_counts_a_hardlinked_file_once(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "f").write_bytes(b"x" * 100_000)
    os.link(tmp_path / "a" / "f", tmp_path / "b" / "f")
    assert 100_000 <= launch.du([tmp_path / "a", tmp_path / "b", tmp_path / "nothing"]) < 120_000
    assert launch.du([tmp_path / "nothing"]) == 0


def test_uninstall_keeps_a_launcher_that_is_not_ours_and_yes_answers_both(installed, tmp_path, monkeypatch):
    """--yes answers both questions; on WSL the shortcut goes and the newest backup of .wslconfig comes back (the
    Windows side read before anything is deleted)."""
    user, home = installed
    (user / ".local" / "bin" / "songcharter").write_text("#!/bin/sh\necho someone else's\n", encoding="utf-8")
    profile = tmp_path / "c" / "Users" / "J"
    profile.mkdir(parents=True)
    (profile / ".wslconfig").write_text("[wsl2]\nmemory=12GB\n", encoding="utf-8")
    (profile / ".wslconfig.songcharter-20261101-090000").write_text("[wsl2]\nmemory=4GB\n", encoding="utf-8")
    (profile / ".wslconfig.songcharter-20261102-090000").write_text("[wsl2]\nmemory=6GB\n", encoding="utf-8")
    (profile / "songcharter.lnk").write_bytes(b"L")
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-26.04")
    monkeypatch.setattr(wslsetup, "windows_side", lambda: {
        "wslconfig": profile / ".wslconfig", "shortcut": profile / "songcharter.lnk",
        "backups": [profile / ".wslconfig.songcharter-20261102-090000",
                    profile / ".wslconfig.songcharter-20261101-090000"]})
    said, asked = run_uninstall(["--yes"], [])
    assert asked == [] and not home.exists() and not (profile / "songcharter.lnk").exists()
    assert (user / ".local" / "bin" / "songcharter").read_text(encoding="utf-8").endswith("someone else's\n")
    assert (profile / ".wslconfig").read_text(encoding="utf-8") == "[wsl2]\nmemory=6GB\n"
    assert said[-1].startswith("To remove everything, if this Ubuntu holds nothing else: wsl --unregister Ubuntu-26.04")
    assert launch.uninstall(["--all"]) == 2


def test_matplotlib_keeps_its_caches_in_songcharters(monkeypatch, tmp_path):
    """The preview's matplotlib writes ~/.cache/matplotlib and ~/.config/matplotlib unless MPLCONFIGDIR says
    otherwise, and uninstall removes neither (M4-05's CI): the launcher points it into songcharter's cache, which
    uninstall's "delete everything" removes; a value of the user's own is kept."""
    from songcharter.cache import user_cache
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    assert launch.environment({}, {})["MPLCONFIGDIR"] == str(user_cache() / "matplotlib")
    assert user_cache() == tmp_path / "xdg" / "songcharter"
    assert launch.environment({}, {"MPLCONFIGDIR": "/mine"})["MPLCONFIGDIR"] == "/mine"
