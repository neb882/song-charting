"""The weekly install check (.github/workflows/install-canary.yml): its shell steps, taken out of the workflow and run
with stand-ins for docker, curl and gh. Nothing is installed and nothing reaches GitHub."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

from test_runtime import Server

from songcharter import runtime

WORKFLOW = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github" / "workflows" / "install-canary.yml")
                          .read_text(encoding="utf-8"))
JOBS = WORKFLOW["jobs"]
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def step(job: str, name: str) -> str:
    (found,) = [s["run"] for s in JOBS[job]["steps"] if s.get("name") == name]
    return found


def run(tmp_path, script: str, programs: dict[str, str], **env) -> subprocess.CompletedProcess:
    """`script` as GitHub runs a `shell: bash` step, with `programs` (name -> bash source) first on PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, source in programs.items():
        (bin_dir / name).write_text("#!/usr/bin/env bash\n" + source, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    home = tmp_path / "friend"
    home.mkdir(exist_ok=True)
    return subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script], cwd=home,
                          env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(home), "T": str(tmp_path),
                               "RUNNER_TEMP": str(tmp_path), **env}, capture_output=True, text=True, timeout=60)


def test_both_kinds_of_install_are_checked():
    """The friend's is cu132: until order 9 only the cpu lane was, so his graphics-card files were never looked at."""
    install = JOBS["install"]
    assert install["strategy"] == {"fail-fast": False, "matrix": {"lane": ["cpu", "cu132"]}}
    assert set(install["strategy"]["matrix"]["lane"]) < set(runtime.LANES)
    assert install["env"] == {"LANE": "${{ matrix.lane }}"}


PC = {"docker": 'case "$*" in *"-u friend"*) while [ "$1" != bash ]; do shift; done; exec "$@" ;; esac',
      "curl": 'case $1 in *O) cp "$T/install.sh" . ;; *) cat "$T/SHA256SUMS" ;; esac'}
INSTALLER = """mkdir -p ~/.local/share/songcharter/runtime/state
echo "args $*"
printf 'version=1\\nlane=%s\\n' {lane} >~/.local/share/songcharter/runtime/state/install.done
exit {code}
"""


@pytest.mark.parametrize("lane, code, done, green", [
    ("cpu", 0, "cpu", True), ("cu132", 0, "cu132", True),
    ("cu132", 1, "cu132", True),    # whole, and doctor misses the card
    ("cpu", 1, "cpu", False), ("cu132", 2, "cu132", False), ("cu132", 3, "cu132", False),
    ("cu132", 1, "cpu", False)])
def test_the_install_step(tmp_path, lane, code, done, green):
    (tmp_path / "install.sh").write_text(INSTALLER.format(lane=done, code=code), encoding="utf-8")
    sha = hashlib.sha256((tmp_path / "install.sh").read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS").write_text(f"{sha}  install.sh\n", encoding="utf-8")
    p = run(tmp_path, step("install", "Install it as the friend does"), PC, LANE=lane, URL="http://x")
    assert (p.returncode == 0) is green, p.stdout + p.stderr
    assert f"args --yes --lane {lane}" in p.stdout and f"the install exited {code}" in p.stdout


def test_an_install_sh_that_is_not_the_releases_is_never_run(tmp_path):
    (tmp_path / "install.sh").write_text(INSTALLER.format(lane="cpu", code=0), encoding="utf-8")
    (tmp_path / "SHA256SUMS").write_text(f"{'0' * 64}  install.sh\n", encoding="utf-8")
    p = run(tmp_path, step("install", "Install it as the friend does"), PC, LANE="cpu", URL="http://x")
    assert p.returncode != 0 and "install.sh: FAILED" in p.stdout and "args" not in p.stdout


def in_the_install(tmp_path, name: str, before: str, **env) -> subprocess.CompletedProcess:
    """The step `name`, Python on `docker exec`'s stdin, run by this Python after the lines `before` (its stand-ins for
    what the install holds); ~friend is the stand-in home."""
    (tmp_path / "before.py").write_text(
        "import dataclasses, os, pwd, sys, types\n"
        "pwd.getpwnam = lambda name: types.SimpleNamespace(pw_dir=os.path.join(os.environ['T'], name))\n" + before + "\n",
        encoding="utf-8")
    docker = ('[ "$*" = "exec -i -u friend pc bash -c '
              "~friend/.local/share/songcharter/runtime/env/bin/python -P -\" ] || exit 9\n"
              f'cat "$T/before.py" - | "{sys.executable}" -P -')
    return run(tmp_path, step("install", name), {"docker": docker},
               PYTHONPATH=str(Path(__file__).resolve().parents[1]), **env)


@pytest.mark.parametrize("fault, says", [(None, "torch is built for CUDA 13.2"), ("missing", "['b.so']"),
                                         ("changed", "['b.so']"), ("no CUDA", "torch is the build without CUDA")])
def test_the_graphics_cards_libraries_step(tmp_path, fault, says):
    folder = tmp_path / "friend/.local/share/songcharter/runtime/autochart" / runtime.ORT_BIN
    folder.mkdir(parents=True)
    held = {"a.so": b"a library", "b.so": b"another"}
    for name, data in held.items():
        (folder / name).write_bytes(data)
    if fault == "missing":
        (folder / "b.so").unlink()
    if fault == "changed":
        (folder / "b.so").write_bytes(b"anothex")
    pins = {name: (hashlib.sha256(data).hexdigest(), len(data)) for name, data in held.items()}
    p = in_the_install(tmp_path, "The graphics card's libraries",
                       f"version = types.SimpleNamespace(cuda={None if fault == 'no CUDA' else '13.2'!r})\n"
                       "sys.modules['torch'] = types.SimpleNamespace(version=version)\n"
                       f"from songcharter import runtime\nruntime.PROVIDER = {pins!r}")
    assert (p.returncode == 0) is (fault is None) and says in p.stdout + p.stderr, p.stdout + p.stderr


@pytest.mark.parametrize("size, green", [(1000, True), (999, False), (None, False)])
def test_the_lyrics_model_step(tmp_path, size, green):
    """A HEAD request, so nothing of the 1.3 GB is downloaded; None: the file is gone."""
    server = Server()
    if size is not None:
        server.heads["/weights"] = {"Content-Length": str(size)}
    try:
        p = in_the_install(tmp_path, "The lyrics model is still there",
                           "from songcharter.engines import lyrics\n"
                           "lyrics.METHODS[lyrics.DEFAULT_METHOD] = dataclasses.replace(\n"
                           f"    lyrics.METHODS[lyrics.DEFAULT_METHOD], url={server.url + '/weights'!r}, bytes=1000)")
    finally:
        server.httpd.shutdown()
    assert (p.returncode == 0) is green and server.requests == [("/weights", None)], p.stdout + p.stderr
    says = f"{server.url}/weights: 1000 bytes, as pinned" if green else "has 999 bytes, not 1000" if size else "404"
    assert says in p.stdout + p.stderr


@pytest.mark.parametrize("state, helps, green, says", [
    (None, "", True, "the new engine: none"),   # a release from before it
    ({"ready": True, "missing": []}, "", True, "NOT RUN: this release cannot chart with it"),
    ({"ready": True, "missing": []}, "  --engine {fretformer2,fretformer3}", True, "the clip is checked"),
    ({"ready": True, "missing": []}, "  --engine {fretformer2,fretformer3}", False, "the clip is checked"),
    ({"ready": False, "missing": ["models3/a", "models3/b"]}, "", False, "missing: models3/a, models3/b")])
def test_the_new_engine_step(tmp_path, state, helps, green, says):
    """Its install ends well without it, so the weekly check looks; from the release that can chart with it, it does."""
    home = tmp_path / "friend"
    runtime_dir = home / ".local/share/songcharter/runtime"
    for path, text in {
            runtime_dir / "env/bin/python": f'case $1 in /ci/*) echo "the clip is checked"; exit {0 if green else 1} ;; esac\n'
                                            f'exec "{sys.executable}" "$@"',
            home / ".local/bin/songcharter": f'[ "$2" = --help ] && echo "{helps}" || '
                                             'echo "charts by ${*: -1}"; case ${*: -2} in "--engine fretformer"[23]) ;; *) exit 1 ;; esac'}.items():
        path.parent.mkdir(parents=True)
        path.write_text(f"#!/usr/bin/env bash\n{text}\n", encoding="utf-8")
        path.chmod(0o755)
    record = {"lane": "cpu"} if state is None else {"engine3": state}
    (runtime_dir / "runtime.json").write_text(json.dumps(record), encoding="utf-8")
    script = step("install", "The new engine, and the clip with each")
    assert script.count("~friend") == 1   # the account in the container: here the stand-in home
    p = run(tmp_path, script.replace("~friend", str(home)), PC)
    assert (p.returncode == 0) is green and says in p.stdout, p.stdout + p.stderr
    if green and helps:   # whichever is that release's default, both
        assert re.findall("charts by (.*)", p.stdout) == ["fretformer3", "fretformer2"]


def gone_lines(tmp_path) -> dict[str, str]:
    """What the two downloaders really print when a file is gone or another one, and the second address has it."""
    server, data, out = Server(), b"x" * 1000, {}
    try:
        server.files.update({"/right": data, "/wrong": b"y" * 1000, "/shorter": b"y" * 900})
        sha = hashlib.sha256(data).hexdigest()
        install_sh = Path(__file__).resolve().parents[1] / "packaging" / "linux" / "install.sh"
        for first in ("gone", "wrong", "shorter"):
            lines, urls = [], [f"{server.url}/{first}", f"{server.url}/right"]
            runtime.fetch(urls, tmp_path / first, sha, len(data), say=lines.append, pause=lambda s: None)
            out[f"runtime.py: {first}"] = "\n".join(lines)
            p = subprocess.run(["bash", "-c", f'source "{install_sh}"; DOWNLOAD_PAUSE_S=0; '
                                f'download "{" ".join(urls)}" "{tmp_path}/{first}-2" {sha}'],
                               capture_output=True, text=True, timeout=60)
            assert p.returncode == 0, p.stderr
            out[f"install.sh: {first}"] = p.stdout + p.stderr
    finally:
        server.httpd.shutdown()
    return out


def test_an_install_that_went_on_without_a_file_is_red(tmp_path):
    """The install ends well when a second address has the file, or without allin1's folds or the new engine: only
    this step sees it."""
    script, docker = step("install", "Nothing it downloads is gone"), {"docker": 'cat "$T/log"'}

    def green(log: str) -> bool:
        (tmp_path / "log").write_text(log, encoding="utf-8")
        p = run(tmp_path, script, docker)
        assert p.returncode in (0, 1) and (p.returncode == 0 or "gone or changed" in p.stdout), p.stderr
        return p.returncode == 0

    assert green("downloading https://x/uv.tar.gz\nfetch a.zip: HTTP 503 Service Unavailable; trying again\n"
                 "fetch a.zip: done, 5 MB\nwarning: no NVIDIA GPU found\ndoctor: OK\n")
    logs = gone_lines(tmp_path)
    assert len(logs) == 6
    for name, log in {**logs, "no allin1": f"warning: {runtime.SECTIONS_LOST}",
                      "no new engine": "warning: " + runtime.engine3_lost(["src3 (it is not here)"], runtime.Gone())}.items():
        assert not green(f"before\n{log}\nafter\n"), name


@pytest.mark.parametrize("event, result, opens", [
    ("schedule", "failure", True), ("schedule", "cancelled", True), ("schedule", "success", False),
    ("workflow_dispatch", "failure", False), ("push", "failure", False)])
def test_only_a_red_scheduled_run_reports(event, result, opens):
    condition = JOBS["report"]["if"]
    for name, value in {"always()": "True", "&&": "and", "github.event_name": repr(event),
                        "needs.install.result": repr(result)}.items():
        assert name in condition
        condition = condition.replace(name, value)
    assert re.fullmatch(r"[\w' =!]+", condition) and eval(condition) is opens


def test_only_the_report_may_write_and_only_issues():
    assert WORKFLOW["permissions"] == {"contents": "read"} and "permissions" not in JOBS["install"]
    assert JOBS["report"]["permissions"] == {"issues": "write"}
    assert not any("uses" in s for s in JOBS["report"]["steps"])   # nothing of anybody else's runs with it


BOT = {"login": "github-actions[bot]"}
TITLE = next(s["env"]["TITLE"] for s in JOBS["report"]["steps"])


@pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
@pytest.mark.parametrize("issues, call", [
    ([], "repos/o/r/issues"),
    ([{"number": 9, "title": TITLE, "user": BOT}, {"number": 4, "title": TITLE, "user": BOT}],
     "repos/o/r/issues/4/comments"),
    # somebody else's of the same name, another of the bot's, a pull request
    ([{"number": 5, "title": TITLE, "user": {"login": "somebody"}}, {"number": 6, "title": "Other", "user": BOT},
      {"number": 7, "title": TITLE, "user": BOT, "pull_request": {}}], "repos/o/r/issues")])
def test_the_report_opens_one_issue_or_adds_to_the_open_one(tmp_path, issues, call):
    """The step's own jq filter, run by jq in place of gh's."""
    (tmp_path / "issues.json").write_text(json.dumps(issues), encoding="utf-8")
    gh = ('if [ "$2" = --paginate ]; then echo "$3" >>"$T/reads"; exec jq -r "$5" "$T/issues.json"; fi\n'
          'printf "%s\\0" "$@" >>"$T/writes"\n')
    p = run(tmp_path, step("report", "Open an issue, or add to the open one"), {"gh": gh}, GITHUB_REPOSITORY="o/r",
            TITLE=TITLE, RUN="https://example.org/run/1")
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "reads").read_text() == "repos/o/r/issues?state=open&per_page=100\n"
    wrote = (tmp_path / "writes").read_text(encoding="utf-8").split("\0")
    assert wrote[:2] == ["api", call] and wrote.count("api") == 1
    assert (f"title={TITLE}" in wrote) is (call == "repos/o/r/issues")
    (body,) = [w for w in wrote if w.startswith("body=")]
    assert "https://example.org/run/1" in body and "@" not in body
