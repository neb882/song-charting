"""packaging/linux/install.sh's decisions, sourced in bash for its functions: the lane from a stand-in nvidia-smi
(each threshold), no silent move of a GPU install to the cpu lane when nvidia-smi fails, no `uv sync` without a lane,
the usage and template refusals, a running songcharter found on its ports, and its downloader (the real curl, and wget)
against a local server. Then packaging/release/build.sh's
three assets, with a stand-in curl for uv's published SHA-256. The whole install runs in CI
(packaging/ci/linux.d/30-install.sh)."""
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import tarfile
import threading
import time
from pathlib import Path

import pytest
from test_runtime import Server   # tests/test_runtime.py's: Range, cuts, status codes

from songcharter import runtime

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "packaging" / "linux" / "install.sh"
BUILD = ROOT / "packaging" / "release" / "build.sh"
UV_SHA256 = "f68d291c75783122dad58ab77def0e13f3233f358731db5d6d7e8715603b928f"


def stand_in(folder: Path, name: str, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    (folder / name).chmod(0o755)


def sourced(tmp_path: Path, script: str, smi: str | None = None, previous: str | None = None):
    """`script` run in bash after sourcing install.sh, with nvidia-smi (when given) the only one on PATH and a home
    whose runtime.json has the lane `previous`."""
    fake = tmp_path / "fake"
    fake.mkdir(parents=True, exist_ok=True)
    if smi is not None:
        stand_in(fake, "nvidia-smi", smi)
    home = tmp_path / "home"
    if previous:
        (home / "runtime").mkdir(parents=True, exist_ok=True)
        (home / "runtime" / "runtime.json").write_text(f'{{\n "version": 1,\n "lane": "{previous}",\n "x": 1\n}}\n',
                                                       encoding="utf-8")
    prelude = f'source "{INSTALL}"; home="{home}"; WSL_NVIDIA_SMI=/nonexistent; step=lane; '
    return subprocess.run(["bash", "-c", prelude + script], capture_output=True, text=True, timeout=60,
                          env={"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "LC_ALL": "C.UTF-8"})


def lane(tmp_path, smi=None, previous=None, asked="auto"):
    p = sourced(tmp_path, f'choose_lane {asked}; printf "%s\\n%s\\n%s\\n" "$lane" "$lane_reason" "$lane_warning"',
                smi, previous)
    assert p.returncode == 0, p.stderr
    return tuple(p.stdout.split("\n")[:3])


GPU = 'echo "NVIDIA GeForce RTX 4070, {}, {}"'


@pytest.mark.parametrize("driver, cap, want", [
    ("581.57", "8.9", ("cu132", "NVIDIA GeForce RTX 4070, driver 581.57, compute capability 8.9", "")),
    ("580.82.07", "7.5", ("cu132", "NVIDIA GeForce RTX 4070, driver 580.82.07, compute capability 7.5", "")),
    ("560.94", "8.9", ("cu126", "NVIDIA GeForce RTX 4070, driver 560.94, compute capability 8.9",
                       "songcharter's engine from 0.5 charts the guitar on the CPU: update the NVIDIA driver to 580 or newer, then paste the install "
                       "line again: it switches to the GPU build (about 3 GB)")),
    ("528.02", "6.1", ("cu126", "NVIDIA GeForce RTX 4070, driver 528.02, compute capability 6.1",
                       "songcharter's engine from 0.5 charts the guitar on the CPU: update the NVIDIA driver to 580 or newer, then paste the install "
                       "line again: it switches to the GPU build (about 3 GB)")),
    ("581.57", "6.1", ("cu126", "NVIDIA GeForce RTX 4070, driver 581.57, compute capability 6.1",
                       "songcharter's engine from 0.5 charts the guitar on the CPU: compute capability 6.1 is under 7.5, which the GPU build for the "
                       "guitar (cu132) needs")),
    ("527.99", "8.9", ("cpu", "NVIDIA GeForce RTX 4070 with driver 527.99: update the NVIDIA driver to 528 or newer, "
                              "then paste the install line again", "")),
    ("575.10", "12.0", ("cpu", "NVIDIA GeForce RTX 4070 (compute capability 12.0) needs a 580 or newer driver, and "
                               "this one is 575.10 (the cu126 build has no kernels for it): update the NVIDIA driver "
                               "to 580 or newer, then paste the install line again", "")),
    ("581.57", "12.0", ("cu132", "NVIDIA GeForce RTX 4070, driver 581.57, compute capability 12.0", "")),
    ("581.57", "[N/A]", ("cu132", "NVIDIA GeForce RTX 4070, driver 581.57, compute capability [N/A]", "")),
    ("560.94", "[N/A]", ("cu126", "NVIDIA GeForce RTX 4070, driver 560.94, compute capability [N/A]",
                         "songcharter's engine from 0.5 charts the guitar on the CPU: update the NVIDIA driver to 580 or newer, then paste the install "
                         "line again: it switches to the GPU build (about 3 GB)")),
])
def test_the_lane_from_nvidia_smi(tmp_path, driver, cap, want):
    """DESIGN 4.3's table: cu132 from driver 580 and capability 7.5 (12.0 too); cu126 from driver 528 (the guitar on
    the CPU); the cpu lane under 528, or for a capability of 12.0 or more with a driver under 580. A capability
    nvidia-smi cannot read ([N/A]) counts as 7.5 or more."""
    assert lane(tmp_path, GPU.format(driver, cap)) == want


OUT_OF_REACH = ("the GPU is out of reach, not missing, so this is the CPU build: restart Windows (or update the NVIDIA "
                "driver), then paste the install line again: it switches to the GPU build (about 3 GB)")


def test_no_gpu_and_a_gpu_out_of_reach(tmp_path):
    """No nvidia-smi, or one that lists nothing, is no GPU. One that fails (WSL's after a Windows update) is a GPU out
    of reach: a fresh install takes the cpu lane, says why, and warns what to do once the GPU is back (the release
    gate's finding: nothing ever said to rerun); an existing GPU install is never moved to the cpu lane without
    --lane cpu."""
    assert lane(tmp_path) == ("cpu", "no NVIDIA GPU found", "")
    assert lane(tmp_path / "empty", "exit 0") == ("cpu", "no NVIDIA GPU found", "")
    blocked = 'echo "Failed to initialize NVML: GPU access blocked by the operating system"; exit 255'
    assert lane(tmp_path / "fresh", blocked) == (
        "cpu", "nvidia-smi failed, so CUDA cannot run: nvidia-smi failed (exit 255): Failed to initialize NVML: GPU "
               "access blocked by the operating system", OUT_OF_REACH)
    assert lane(tmp_path / "was-cpu", blocked, previous="cpu")[::2] == ("cpu", OUT_OF_REACH)
    p = sourced(tmp_path / "was-gpu", "choose_lane auto; echo chose $lane", blocked, previous="cu132")
    assert p.returncode == 2 and "chose" not in p.stdout
    assert p.stderr.splitlines()[-1] == (
        "songcharter: lane failed: nvidia-smi failed (exit 255): Failed to initialize NVML: GPU access blocked by the "
        "operating system: the GPU is out of reach, not missing, so this cu132 install is not moved to the CPU build. "
        "Restart Windows (or update the NVIDIA driver) and run the same line again; or add --lane cpu to move to the "
        "CPU build. Run the same command again to continue.")
    assert lane(tmp_path / "was-gpu", blocked, previous="cu132", asked="cpu") == (
        "cpu", "asked for with --lane cpu", "")
    from songcharter import device
    assert "asked for with --lane cpu".startswith(device.ASKED_LANE)   # doctor reads it so (no "paste again" note)
    p = sourced(tmp_path / "was-cu126", "choose_lane auto; echo chose $lane", blocked, previous="cu126")
    assert p.returncode == 2 and "chose" not in p.stdout
    assert "the GPU is out of reach, not missing, so this cu126 install is not moved" in p.stderr.splitlines()[-1]
    assert lane(tmp_path / "asked", GPU.format("581.57", "8.9"), asked="cu126")[0] == "cu126"


@pytest.mark.parametrize("before", ["cu126", "cu132"])
def test_the_guard_reads_runtime_json_as_runtime_py_writes_it(tmp_path, before):
    """previous_lane reads runtime.json line by line (sed), so the guard depends on the layout runtime._write_json
    gives it: here the file runtime_record writes and set_allin1 (the memory rule) rewrites, not a hand-written one
    (the release gate's tests-3: with a compact layout every test passed, and a failing nvidia-smi moved a GPU install
    to the cpu lane)."""
    from songcharter import runtime as R
    home = tmp_path / "home"
    (home / "runtime" / "allin1" / "bin").mkdir(parents=True)
    (home / "runtime" / "allin1" / "bin" / "python").write_text("", encoding="utf-8")
    R._write_json(R.runtime_file(home), R.runtime_record(R.Setup(home, tmp_path / "app", before, "a GPU")))
    assert R.set_allin1(home, False)
    assert sourced(tmp_path, 'echo "[$(previous_lane)]"').stdout == f"[{before}]\n"
    blocked = 'echo "Failed to initialize NVML: GPU access blocked by the operating system"; exit 255'
    p = sourced(tmp_path, "choose_lane auto; echo chose $lane", blocked)
    assert p.returncode == 2 and "chose" not in p.stdout, p.stdout
    assert f"the GPU is out of reach, not missing, so this {before} install is not moved" in p.stderr


def test_an_nvidia_smi_that_does_not_answer_is_a_gpu_out_of_reach(tmp_path):
    """A timeout (exit 124) is a GPU out of reach, as songcharter.device counts it: a fresh install says so, a GPU
    install is not moved to cpu."""
    script = 'SMI_TIMEOUT_S=1; choose_lane auto; printf "%s\\n%s\\n" "$lane" "$lane_reason"'
    p = sourced(tmp_path / "fresh", script, "sleep 10")
    assert p.returncode == 0 and p.stdout.split("\n")[:2] == [
        "cpu", "nvidia-smi failed, so CUDA cannot run: nvidia-smi did not answer within 1 s"]
    p = sourced(tmp_path / "gpu", script, "sleep 10", previous="cu132")
    assert p.returncode == 2 and p.stderr.splitlines()[-1].startswith(
        "songcharter: lane failed: nvidia-smi did not answer within 1 s: the GPU is out of reach, not missing")


def test_no_uv_sync_without_a_lane(tmp_path):
    """With no lane, `uv sync` would install PyPI's CUDA torch and leave allin1 without torchaudio: refused before uv
    runs."""
    env = tmp_path / "env"
    stand_in(tmp_path / "bin", "uv", f"""touch "{tmp_path}/uv-ran"; mkdir -p "{env}/bin"
echo "home = /x" >"{env}/pyvenv.cfg"; printf '#!/bin/sh\\n' >"{env}/bin/python"; chmod +x "{env}/bin/python\"""")
    for chosen in ("", "cu999"):
        p = sourced(tmp_path, f'lane="{chosen}"; uv="{tmp_path}/bin/uv"; step=environments; app=/app; sync_env x /app "{env}"')
        assert p.returncode == 2 and not (tmp_path / "uv-ran").exists()
        assert p.stderr.splitlines()[-1].startswith(
            f"songcharter: environments failed: no torch lane is chosen ({chosen or 'none'}): it is cpu, cu126 or "
            "cu132. Without one, uv sync would install PyPI's CUDA torch")
    p = sourced(tmp_path, f'lane=cpu; uv="{tmp_path}/bin/uv"; app=/app; sync_env x /app "{env}"')
    assert p.returncode == 0 and (tmp_path / "uv-ran").exists()


def test_usage_and_the_template(tmp_path):
    def run(*args):
        return subprocess.run(["bash", str(INSTALL), *args], capture_output=True, text=True, timeout=60,
                              env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})

    p = run("--bogus")
    assert p.returncode == 2 and "unknown option --bogus" in p.stderr
    assert run("--lane", "cu999").returncode == 2
    p = run("--yes")
    assert p.returncode == 2 and p.stderr.splitlines()[-1] == (
        "songcharter: start failed: this is install.sh's template: make the release with "
        "packaging/release/build.sh. Run the same command again to continue.")


# ------------------------------------------------------------------------------------------------ a running songcharter

class Hello(http.server.BaseHTTPRequestHandler):
    """A stand-in page server: GET /api/hello answers the server's `hello` as JSON, anything else 404."""

    def do_GET(self):
        body = json.dumps(self.server.hello).encode() if self.path == "/api/hello" else b""
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def stand_in_server(hello: dict, ports=(0,)):
    """A stand-in server on 127.0.0.1, serving on a thread, on the first port of `ports` it can bind (0: one the
    system picks); its port. Skips the test when none of them is free."""
    for port in ports:
        try:
            server = http.server.HTTPServer(("127.0.0.1", port), Hello)
            break
        except OSError:
            continue
    else:
        pytest.skip(f"none of the ports {list(ports)} is free")
    server.hello = hello
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_ports_are_songcharter_uis(tmp_path):
    from songcharter.ui import server as S
    assert sourced(tmp_path, 'echo "$UI_PORTS"').stdout.split() == [str(port) for port in S.PORTS]


def test_running_ui_finds_songcharters_server_and_nothing_else(tmp_path):
    """running_ui asks /api/hello on each port as songcharter's own find_running does: the real server (its Host
    guard, its JSON) is found, with its version; a closed port, another program's server and a port that never
    answers (within UI_TIMEOUT_S) are not songcharter."""
    from songcharter import __version__
    from songcharter.ui import server as S
    home = tmp_path / "ui-home"
    home.mkdir()
    app = S.App(home, log=S.Log(None, console=lambda line: None), report=lambda: {})
    real = S.bind(app, [0])
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen(8)   # connects, and is never answered
    try:
        with stand_in_server({"app": "another program", "version": "1.0"}) as other:
            ports = f"{closed_port()} {other} {silent.getsockname()[1]}"
            start = time.monotonic()
            p = sourced(tmp_path, f'UI_PORTS="{ports}"; UI_TIMEOUT_S=1; running_ui || echo "none: $?"')
            assert p.stdout == "none: 1\n" and time.monotonic() - start < 10, (p.stdout, p.stderr)
            port = real[0].server_address[1]
            p = sourced(tmp_path, f'UI_PORTS="{ports} {port} {closed_port()}"; UI_TIMEOUT_S=1; running_ui')   # not last
            assert p.returncode == 0 and p.stdout == f"{port} {__version__}\n", (p.stdout, p.stderr)
    finally:
        silent.close()
        for s in real:
            s.shutdown()
            s.server_close()
        app.jobs.shutdown()


@pytest.mark.parametrize("version, said", [("0.1.0", "songcharter 0.1.0"), (None, "songcharter"),
                                           ("1.0; made up", "songcharter")])
def test_a_running_songcharter_stops_the_install_with_the_line(tmp_path, version, said):
    """refuse_if_running: exit 2 and one line, naming the version only when it reads as one; nothing after it
    runs. With nothing running it returns."""
    hello = {"app": "songcharter", "token": "0" * 16, **({"version": version} if version else {})}
    with stand_in_server(hello) as port:
        p = sourced(tmp_path, f'UI_PORTS="{closed_port()} {port} {closed_port()}"; refuse_if_running; echo went on')
    assert p.returncode == 2 and "went on" not in p.stdout and p.stderr.splitlines() == [
        f"songcharter: {said} is still running (port {port}): close the songcharter window first, then paste the "
        "line again. Nothing was changed."]
    p = sourced(tmp_path, f'UI_PORTS="{closed_port()}"; refuse_if_running; echo went on')
    assert p.returncode == 0 and p.stdout == "went on\n" and p.stderr == ""


# ------------------------------------------------------------------------------------------------ its downloader

@pytest.fixture
def server():
    s = Server()
    yield s
    s.httpd.shutdown()


def download(tmp_path, urls: str, data: bytes, with_curl: bool = True) -> subprocess.CompletedProcess:
    """install.sh's download() of `urls` to dest, pinned to `data`'s hash, under its own error trap and with no pause;
    `with_curl` False: as on a PC that has wget alone."""
    script = f'DOWNLOAD_PAUSE_S=0; step=downloads; trap \'on_error $? "$BASH_COMMAND"\' ERR; '
    if not with_curl:
        script += 'have() { [ "$1" != curl ] && command -v "$1" >/dev/null 2>&1; }; '
    return sourced(tmp_path, script + f'download "{urls}" "{tmp_path}/dest" {hashlib.sha256(data).hexdigest()}; echo ok')


GONE_LINE = f"songcharter: downloads failed: {runtime.GONE}"
WGET = pytest.param(False, marks=pytest.mark.skipif(shutil.which("wget") is None, reason="no wget"))


@pytest.mark.parametrize("with_curl", [True, WGET])
def test_a_line_that_drops_every_3_mb_brings_uv_in_one_paste(server, tmp_path, with_curl):
    """Order 9: a cut transfer is none of the errors curl's --retry covers, and the second try began at zero, so uv's
    16.7 MB never came over such a line, however often the person pasted. Each try now goes on from the last."""
    data = os.urandom(16_700_000)
    server.files["/uv.tar.gz"], server.every["/uv.tar.gz"] = data, 3_000_000
    p = download(tmp_path, server.url + "/uv.tar.gz", data, with_curl)
    assert p.returncode == 0 and p.stdout.endswith("ok\n"), p.stderr
    assert (tmp_path / "dest").read_bytes() == data and not (tmp_path / "dest.part").exists()
    assert [r and int(r[6:-1]) for _, r in server.requests] == [None, *(3_000_000 * i for i in range(1, 6))]


@pytest.mark.parametrize("with_curl", [True, WGET])
@pytest.mark.parametrize("code", runtime.GONE_CODES)
def test_a_file_that_is_gone_stops_the_install_at_once(server, tmp_path, code, with_curl):
    server.status["/f"] = code
    p = download(tmp_path, server.url + "/f", b"x", with_curl)
    assert p.returncode == 2 and last(p) == GONE_LINE and "Run the same command again" not in p.stderr
    assert len(server.requests) == (1 if with_curl else 2)   # wget is asked again which error it was, without the file


@pytest.mark.parametrize("with_curl", [True, WGET])
@pytest.mark.parametrize("code", [503, 429])
def test_a_server_that_is_down_keeps_the_words_to_try_again(server, tmp_path, code, with_curl):
    """Eight tries at it; the .part an earlier run left stays for the next paste."""
    server.status["/f"] = code
    (tmp_path / "dest.part").write_bytes(b"start")
    p = download(tmp_path, server.url + "/f", b"x" * 9, with_curl)
    assert p.returncode == 2 and last(p) == (f"songcharter: downloads failed: could not download {server.url}/f (8 "
                                             "tries). Run the same command again to continue.")
    assert len(server.requests) == (8 if with_curl else 16) and (tmp_path / "dest.part").read_bytes() == b"start"


def test_the_next_address_is_asked_when_the_first_is_gone_down_or_wrong(server, tmp_path):
    data = os.urandom(50_000)
    server.files.update({"/wrong": b"another file", "/good": data})
    server.status["/down"] = 503
    for first, asked in (("/missing", 1), ("/down", 8), ("/wrong", 2)):
        server.requests.clear()
        (tmp_path / "dest").unlink(missing_ok=True)
        p = download(tmp_path, f"{server.url}{first} {server.url}/good", data)
        assert p.returncode == 0 and (tmp_path / "dest").read_bytes() == data, p.stderr
        assert [path for path, _ in server.requests] == [first] * asked + ["/good"]


def test_a_wrong_file_is_never_installed(server, tmp_path):
    """Twice from each address, the second time from the start; then the words for a file that is gone. A .part of
    another file (an older uv's, say), short, whole or longer than the file, only costs another try."""
    data, other = b"the pinned bytes", b"other bytes"
    server.files.update({"/a": other, "/b": data[:-1], "/good": data})
    p = download(tmp_path, f"{server.url}/a {server.url}/b", data)
    assert p.returncode == 2 and last(p) == GONE_LINE and not list(tmp_path.glob("dest*"))
    assert [x for x, _ in server.requests] == ["/a", "/a", "/b", "/b"]
    assert f"{server.url}/a has SHA-256 {sha(other)}, not the pinned {sha(data)}" in p.stdout
    for part in (b"older", b"an older version", b"an older and longer version"):
        (tmp_path / "dest").unlink(missing_ok=True)
        (tmp_path / "dest.part").write_bytes(part)
        assert download(tmp_path, server.url + "/good", data).returncode == 0
        assert (tmp_path / "dest").read_bytes() == data


def test_a_wrong_file_already_there_is_replaced_and_the_right_one_kept(server, tmp_path):
    """uv.tar.gz has no version in its name: an install killed before its clean-up leaves an older uv's there."""
    server.files["/f"] = data = b"the pinned bytes"
    (tmp_path / "dest").write_bytes(b"an older uv")
    for asked in (1, 1):   # the second time it is there, and right: no request
        assert download(tmp_path, server.url + "/f", data).returncode == 0
        assert (tmp_path / "dest").read_bytes() == data and len(server.requests) == asked


@pytest.mark.parametrize("with_curl", [True, WGET])
def test_a_refusal_that_says_nothing_of_the_file_stops_at_once_with_the_words_to_try_again(server, tmp_path, with_curl):
    server.status["/f"] = 400
    p = download(tmp_path, server.url + "/f", b"x", with_curl)
    assert p.returncode == 2 and last(p) == (f"songcharter: downloads failed: could not download {server.url}/f (HTTP "
                                             "400). Run the same command again to continue.")
    assert len(server.requests) == (1 if with_curl else 2)


def test_a_server_that_cannot_go_on_from_the_middle_is_asked_for_the_whole_file(server, tmp_path):
    data = os.urandom(200_000)
    server.files["/f"], server.drop["/f"] = data, 100_000
    server.no_range.add("/f")
    p = download(tmp_path, server.url + "/f", data)
    assert p.returncode == 0 and (tmp_path / "dest").read_bytes() == data, p.stderr
    assert [r for _, r in server.requests] == [None, "bytes=100000-", None]


def test_a_stalled_connection_ends(tmp_path):
    """--speed-limit and --speed-time are there, a minute, and end a connection that sends nothing (here after 1 s)."""
    script = INSTALL.read_text(encoding="utf-8")
    assert "--speed-limit 1000 --speed-time 60 " in script
    quick = tmp_path / "install.sh"
    quick.write_text(script.replace("--speed-time 60 ", "--speed-time 1 "), encoding="utf-8")
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        url = f"http://127.0.0.1:{silent.getsockname()[1]}/f"
        p = subprocess.run(["bash", "-c", f'source "{quick}"; fetch_once {url} "{tmp_path}/part"'], timeout=30,
                           capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    assert p.returncode == 28, p.stderr   # curl's "operation timeout"


def test_the_words_are_the_pythons():
    """install.sh and songcharter.runtime say the same of a file that is gone, and both name the releases page."""
    script = INSTALL.read_text(encoding="utf-8")
    assert f"RELEASES_PAGE={runtime.RELEASES_PAGE} " in script
    assert runtime.GONE.replace(runtime.RELEASES_PAGE, "$RELEASES_PAGE") in script
    assert " | ".join(map(str, runtime.GONE_CODES)) + ")" in script


def in_git() -> bool:
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True).returncode == 0


def head_version(root: Path = ROOT) -> str:
    """HEAD's __version__, which build.sh builds (with a suffix or none) and nothing else."""
    text = subprocess.run(["git", "-C", str(root), "show", "HEAD:songcharter/__init__.py"], capture_output=True,
                          text=True, check=True).stdout
    return re.search(r'^__version__ = "(.*)"$', text, re.M).group(1)


def head_file(name: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{name}"], capture_output=True, encoding="utf-8",
                          check=True).stdout


def app_reads() -> set[str]:
    """Every path in the app folder (the unpacked tarball) that the install and the installed program read, taken from
    the code: install.sh's "$app/..." and the two uv projects it syncs, runtime.py's `s.app / ...` with the files it
    copies from there, and what pyproject.toml needs to build the package (its readme, licence files and packages). The
    program itself runs from the environment (`uv sync --no-editable`), where only the packages are."""
    import tomllib

    from songcharter import runtime
    reads = set()
    script = INSTALL.read_text(encoding="utf-8")
    projects = re.findall(r'sync_env "[^"]*" "\$app(/[^"]*)?"', script)
    assert projects == ["", "/packaging/allin1"]
    for folder in projects:
        reads |= {f"{folder}/{n}".strip("/") for n in ("pyproject.toml", "uv.lock")}
    reads |= {n for n in re.findall(r"\$app/([\w./-]+)", script) if n not in ("packaging/allin1", ".release-sha256")}
    source = Path(runtime.__file__).read_text(encoding="utf-8")
    copied = {'s.app / "tools" / "scan-chart"': [f"tools/scan-chart/{n}" for n in runtime.SCAN_FILES],
              's.app / "eval" / "tools" / "autochart"': [f"eval/tools/autochart/{n}" for n in runtime.DRIVER_FILES],
              **{f"s.app / {name}": [getattr(runtime, name)] for name in ("ENGINE_LIST", "ENGINE3_LIST", "MODELS3_LIST")}}
    assert sorted(re.findall(r's\.app(?: / (?:"[^"]*"|\w+))+', source)) == sorted(copied)   # a new one: add it here
    assert len(re.findall(r"\bs\.app\b", source)) == len(copied) + 1                         # str(s.app), runtime.json's
    reads |= {n for names in copied.values() for n in names}
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    reads |= {project["project"]["readme"], *project["project"]["license-files"]}
    for package in project["tool"]["setuptools"]["packages"]:
        folder = ROOT / package.replace(".", "/")
        reads |= {p.relative_to(ROOT).as_posix() for p in folder.glob("*.py")}
        for pattern in project["tool"]["setuptools"]["package-data"].get(package, []):
            reads |= {p.relative_to(ROOT).as_posix() for p in folder.glob(pattern)}
    return reads


def test_the_app_imports_nothing_the_release_leaves_out():
    """The measuring tools (`eval`) and the tests are not in a release, so no module of the app may import them."""
    for path in (ROOT / "songcharter").rglob("*.py"):
        assert not re.search(r"^\s*(?:from|import) (?:eval|tests|packaging\.|tools)\b", path.read_text(encoding="utf-8"),
                             re.M), path.name


@pytest.mark.skipif(not in_git(), reason="build.sh archives the git checkout's HEAD")
def test_build_writes_the_three_assets(tmp_path):
    """The tarball (HEAD, with its prefix), install.sh with every value filled in, SHA256SUMS of both; the filled
    install.sh then refuses root (a stand-in id). A published SHA-256 of uv that is not the pinned one stops it."""
    import sys
    fake = tmp_path / "fake"
    stand_in(fake, "curl", f'echo "{UV_SHA256}  uv-x86_64-unknown-linux-gnu.tar.gz"')
    env = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "PYTHON": sys.executable}
    out, v = tmp_path / "dist", f"{head_version()}-test"   # HEAD's version and a suffix, as CI's -ci-<sha>
    p = subprocess.run(["bash", str(BUILD), v, str(out)], capture_output=True, text=True, env=env,
                       timeout=300)
    assert p.returncode == 0, p.stderr
    tarball = out / f"songcharter-{v}.tar.gz"
    assert sorted(x.name for x in out.iterdir()) == ["GUIDE.md", "SHA256SUMS", "install.sh", tarball.name]
    digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
    script = (out / "install.sh").read_text(encoding="utf-8")
    guide = (out / "GUIDE.md").read_text(encoding="utf-8")   # M4-07: the guide, its line with install.sh's hash
    line = (f'/v{v}/install.sh && echo "{sha((out / "install.sh").read_bytes())}  install.sh" | sha256sum -c - '
            "&& bash install.sh\n")
    assert "{{" not in guide and line in guide
    assert f'VERSION="{v}"' in script and f'APP_SHA256="{digest}"' in script
    assert ('RELEASE_URL="${SONGCHARTER_RELEASE_URL:-https://github.com/neb882/song-charting/releases/download/'
            f'v{v}}}"') in script
    assert ('UV_URL="https://github.com/astral-sh/uv/releases/download/0.13.5/uv-x86_64-unknown-linux-gnu.tar.gz"'
            in script and f'UV_SHA256="{UV_SHA256}"' in script and "@VERSION@" not in script)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    # the licence prompt's link is there before any release is: by the commit, not by the tag, as a candidate has none
    notice = f"https://github.com/neb882/song-charting/blob/{head}/packaging/NOTICE.txt"
    guide_md = (ROOT / "docs" / "guide" / "windows-wsl.md").read_text(encoding="utf-8")
    assert f'NOTICE_URL="{notice}"' in script and "/blob/v{{VERSION}}/packaging/NOTICE.txt" in guide_md
    # the launcher and every call of the install's Python keep a songcharter/ folder in the current one out (-P)
    assert """exec "%s" -P -m songcharter.launch""" in script and '"$py" -m' not in script
    sums = (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert sums == [f"{hashlib.sha256((out / 'install.sh').read_bytes()).hexdigest()}  install.sh",
                    f"{digest}  {tarball.name}"]
    with tarfile.open(tarball) as t:
        names = t.getnames()
        init = t.extractfile(f"songcharter-{v}/songcharter/__init__.py").read().decode("utf-8")
    assert f'__version__ = "{head_version()}"' in init   # the app says the release's version (M5-12)
    assert all(n == f"songcharter-{v}" or n.startswith(f"songcharter-{v}/") for n in names)
    assert f"songcharter-{v}/pyproject.toml" in names and f"songcharter-{v}/uv.lock" in names
    assert f"songcharter-{v}/NOTICE.txt" in names and f"songcharter-{v}/LICENSE" in names
    # what the app needs and nothing else: no tests, no docs, no measuring tools
    inside = {n.split("/", 1)[1] for n in names if "/" in n}
    assert {n.split("/")[0] for n in inside} == {
        "songcharter", "packaging", "tools", "eval", "LICENSE", "NOTICE.txt", "README.md", "pyproject.toml", "uv.lock"}
    assert {n for n in inside if n.startswith("eval/")} == {"eval/tools", "eval/tools/autochart"} | {
        f"eval/tools/autochart/{n}" for n in ("ac_headless.cjs", "fetch_models.sh", "package-lock.json",
                                              "package.json", "run.sh", "setup.sh")}
    missing = sorted(app_reads() - inside)
    assert not missing, f"the install or the app reads {missing}: put them on build.sh's app_files"
    # the guide says what is new, once, before its first section, and nothing of the template's own line
    new = next(x for x in head_file("docs/CHANGES.md").split("\n## ")[1:])
    want = "## What's new\n\n" + "".join(f"{x}\n" for x in new.splitlines()[1:] if x) + "\n## 1. "
    assert guide.count(want) == guide.count("What's new") == 1 and guide.index(want) == guide.index("\n## ") + 1
    assert guide.startswith(f"# songcharter {v} on Windows\n") and "template" not in guide
    stand_in(fake, "id", "echo 0")
    p = subprocess.run(["bash", str(out / "install.sh"), "--yes"], capture_output=True, text=True, env=env, timeout=60)
    assert p.returncode == 2 and p.stderr.splitlines()[-1] == (
        "songcharter: start failed: songcharter installs for your own user: run it as your Ubuntu user, without sudo. "
        "Run the same command again to continue.")
    stand_in(fake, "curl", 'echo "0000  uv-x86_64-unknown-linux-gnu.tar.gz"')
    p = subprocess.run(["bash", str(BUILD), v, str(out)], capture_output=True, text=True, env=env,
                       timeout=300)
    assert p.returncode == 1 and "published SHA-256 is '0000'" in p.stderr



def test_build_ships_install_sh_and_the_guide_as_head_has_them(tmp_path):
    """A release is HEAD's, like its tarball: an uncommitted edit to install.sh or the guide stays out of dist/ and is
    named on stderr (M4-07's review: the published install.sh and guide once came from the working copy)."""
    import sys
    clone = tmp_path / "clone"
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(ROOT), str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach", head], check=True)   # this checkout's HEAD
    for rel in ("packaging/linux/install.sh", "docs/guide/windows-wsl.md"):
        with open(clone / rel, "a", encoding="utf-8") as f:
            f.write("\nzorp uncommitted\n")
    fake = tmp_path / "fake"
    stand_in(fake, "curl", f'echo "{UV_SHA256}  uv-x86_64-unknown-linux-gnu.tar.gz"')
    env = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "PYTHON": sys.executable}
    out = tmp_path / "dist"
    p = subprocess.run(["bash", str(clone / "packaging" / "release" / "build.sh"), f"{head_version()}-test",
                        str(out)],
                       capture_output=True, text=True, env=env, timeout=300)
    assert p.returncode == 0, p.stderr
    assert "zorp" not in (out / "install.sh").read_text(encoding="utf-8")
    assert "zorp" not in (out / "GUIDE.md").read_text(encoding="utf-8")
    assert "uncommitted changes are not in the release" in p.stderr
    assert "packaging/linux/install.sh" in p.stderr and "docs/guide/windows-wsl.md" in p.stderr


def test_build_refuses_a_version_that_is_not_heads(tmp_path):
    """build.sh builds HEAD's version only (M5-12): one whose dotted-integer part is not HEAD's __version__ and
    pyproject.toml's version stops it with exit 2 before anything is written, so a release can never install an app
    that calls itself another version (whose update notice would then offer the friend his own release). A suffix
    (CI's -ci-<sha>) is allowed, HEAD's files are read, not the working copy's, and pyproject.toml must agree."""
    v = head_version()
    major, minor, patch = (int(x) for x in v.split("."))   # HEAD's is plain dotted integers
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}   # no curl stand-in: it stops before any download

    def build(script: Path, version: str, out: Path):
        return subprocess.run(["bash", str(script), version, str(out)], capture_output=True, text=True, env=env,
                              timeout=120)

    out = tmp_path / "dist"
    for bad in (f"{major}.{minor + 1}.{patch}", f"{major}.{minor}.{patch}.1", f"{major}.{minor}", f"1{v}",
                f"{major}.{minor}.{patch + 1}-ci-abc1234", f"{major}.{minor}.{patch}1-test", "0.0.1"):
        p = build(BUILD, bad, out)
        assert p.returncode == 2 and p.stderr == (
            f"build.sh: {bad} is not HEAD's version: its songcharter/__init__.py says '{v}' and its pyproject.toml "
            f"'{v}'. Build that version (a suffix such as -ci-<sha> may follow it), or bump both (then uv lock) and "
            "commit first\n"), (bad, p.stderr)
        assert not out.exists(), bad
    # in a clone: an uncommitted bump is not HEAD's; a committed pyproject.toml that disagrees stops it too
    clone = tmp_path / "clone"
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(ROOT), str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach", head], check=True)
    script = clone / "packaging" / "release" / "build.sh"
    script.write_bytes(BUILD.read_bytes())   # the build.sh under test (HEAD's, unless it is being changed)
    init = clone / "songcharter" / "__init__.py"
    init.write_text(init.read_text(encoding="utf-8").replace(f'"{v}"', '"9.9.9"'), encoding="utf-8")
    p = build(script, "9.9.9", out)
    assert p.returncode == 2 and f"its songcharter/__init__.py says '{v}'" in p.stderr and not out.exists()
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--", "songcharter/__init__.py"], check=True)
    project = clone / "pyproject.toml"
    project.write_text(project.read_text(encoding="utf-8").replace(f'\nversion = "{v}"\n', '\nversion = "0.0.1"\n', 1),
                       encoding="utf-8")
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=Made Up", "-c", "user.email=made-up@example.invalid",
                    "commit", "-q", "-m", "a made-up pyproject.toml that disagrees", "pyproject.toml"], check=True)
    p = build(script, f"{v}-ci-abc1234", out)
    assert p.returncode == 2 and f"says '{v}' and its pyproject.toml '0.0.1'" in p.stderr and not out.exists()
    # a committed __init__.py that disagrees while pyproject.toml is HEAD's stops it too: the app would call itself
    # another version than the release (the order's defect)
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach", head], check=True)
    init.write_text(init.read_text(encoding="utf-8").replace(f'"{v}"', '"9.9.9"'), encoding="utf-8")
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=Made Up", "-c", "user.email=made-up@example.invalid",
                    "commit", "-q", "-m", "a made-up __init__.py that disagrees", "songcharter/__init__.py"], check=True)
    p = build(script, v, out)
    assert p.returncode == 2 and f"says '9.9.9' and its pyproject.toml '{v}'" in p.stderr and not out.exists()


@pytest.mark.skipif(not in_git(), reason="build.sh archives the git checkout's HEAD")
def test_build_needs_a_whats_new_entry_for_its_version(tmp_path):
    """docs/CHANGES.md's newest entry is the version being built, or build.sh stops with exit 2 before it writes
    anything: a release always says what is new. Work that is not out yet ("Next") is enough for a suffixed build, which
    is never published. An entry with a command, a value to fill in or a line that is no list line stops it too."""
    import sys
    v = head_version()
    fake = tmp_path / "fake"
    stand_in(fake, "curl", f'echo "{UV_SHA256}  uv-x86_64-unknown-linux-gnu.tar.gz"')
    env = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "PYTHON": sys.executable}
    clone, out = tmp_path / "clone", tmp_path / "dist"
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(ROOT), str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach", head], check=True)
    script = clone / "packaging" / "release" / "build.sh"
    script.write_bytes(BUILD.read_bytes())   # the build.sh under test

    def build(changes: str, version: str):
        (clone / "docs" / "CHANGES.md").write_text(changes, encoding="utf-8")
        subprocess.run(["git", "-C", str(clone), "-c", "user.name=Made Up", "-c", "user.email=made-up@example.invalid",
                        "commit", "-q", "--allow-empty", "-m", "made-up news", "docs/CHANGES.md"], check=True)
        return subprocess.run(["bash", str(script), version, str(out)], capture_output=True, text=True, env=env,
                              timeout=120)

    line, older = "- It is green now.\n", "\n## 0.0.1\n\n- It is blue.\n"
    for name, version in (("Next", v), ("0.0.1", v), ("0.0.1", f"{v}-ci-abc1234"), (f"{v}1", v), (f"v{v}", v)):
        p = build(f"# What changed\n\n## {name}\n\n{line}{older}", version)
        assert p.returncode == 2 and not out.exists(), (name, version)
        assert p.stderr == (f"build.sh: docs/CHANGES.md's newest entry is '{name}', not {v}: say there what is new in "
                            f"{v} (rename the entry Next, if that is it) and commit first\n"), (name, version)
    for bad in ("", "Some words.\n", f"{line}  and more words\n", "- Run curl now.\n", "- wget\n", "- a | bash\n",
                "- {{VERSION}}\n"):
        p = build(f"# What changed\n\n## {v}\n\n{bad}{older}", v)
        assert p.returncode == 2 and not out.exists() and "is not a list of plain lines" in p.stderr, bad
    p = build(f"# What changed\n\n## {v}\n\n{line}- Its <b>\\n & $HOME</b> are kept.\n{older}", v)   # as written
    assert p.returncode == 0, p.stderr
    assert (f"\n## What's new\n\n{line}- Its <b>\\n & $HOME</b> are kept.\n\n## 1. "
            in (out / "GUIDE.md").read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ the whole install

VERSION = "0.0.0-test"
UV_URL = "https://uv.invalid/0.13.5/uv-x86_64-unknown-linux-gnu.tar.gz"
NOTICE_URL = "https://rel.invalid/blob/v0.0.0-test/packaging/NOTICE.txt"
PYTHON = r'''#!/bin/bash
# the environments' stand-in python: what each helper does is in mode-<module> (ok by default); the closing summary
# (python -P - doctor.json ...) is a stand-in line, or the real one when summary-python names a Python
fake=@FAKE@
if [ "$2" = - ]; then
  if [ -f "$fake/summary-python" ]; then exec "$(cat "$fake/summary-python")" "$@"; fi
  cat >/dev/null; echo "doctor's summary"; exit 0
fi
module=$3
if [ "$4" = packages ]; then   # the packages that are not whole: the first line of $fake/damaged-<environment>, once;
  list=$fake/damaged-${5##*/}   # "crash" there: the look itself fails
  if [ -f "$list" ]; then
    line=$(head -n 1 "$list"); sed -i 1d "$list"
    if [ "$line" = crash ]; then echo "Traceback: made up" >&2; exit 1; fi
    echo "$line"
  fi
  exit 0
fi
shift 3
mode=$(cat "$fake/mode-$module" 2>/dev/null || echo ok)
home="" flag="" lane=""
while [ $# -gt 0 ]; do
  case $1 in --home) home=$2; shift 2 ;; --lane) lane=$2; shift 2 ;; --restart-flag) flag=$2; shift 2 ;; *) shift ;; esac
done
echo "$module $mode" >>"$fake/python.log"
case $mode in
  ok | problems)
    if [ "$module" = songcharter.runtime ]; then   # doctor.json: $fake/doctor.json when there is one
      mkdir -p "$home/runtime" && printf '{\n "lane": "%s"\n}\n' "$lane" >"$home/runtime/runtime.json" && echo '{}' >"$home/doctor.json"
      if [ -f "$fake/doctor.json" ]; then cp "$fake/doctor.json" "$home/doctor.json"; fi
    fi
    [ "$mode" = ok ] || exit 1 ;;
  early1) exit 1 ;;
  said2) echo "songcharter: autochart failed: no network. Run the same command again to continue." >&2
         echo "said" >"$SONGCHARTER_FAILURE"; exit 2 ;;
  said3) echo "songcharter: setup failed: an internal error" >&2; echo "said" >"$SONGCHARTER_FAILURE"; exit 3 ;;
  silent2) echo "usage: an error that says nothing of continuing" >&2; exit 2 ;;
  kill) kill -9 $$ ;;
  stop) rm "$fake/mode-$module"; kill -9 $PPID ;;   # the whole install, once
  changed) touch "$flag" ;;
esac
'''
UV = r'''#!/bin/sh
echo "$1 ${UV_CACHE_DIR:-unset}" >>@FAKE@/uv.log
echo "$*" >>@FAKE@/uv-args.log
case $1 in
  --version) echo "uv 0.13.5 (stand-in)" ;;
  python) echo "Python 3.13.17 is already installed" ;;
  sync)   # its "download" is a file in its cache for the torch the project's lock names; $fake/kill-at stops the install
    n=$(cat @FAKE@/syncs 2>/dev/null || echo 0); n=$((n + 1)); echo $n >@FAKE@/syncs
    stop() { [ "$(cat @FAKE@/kill-at 2>/dev/null)" != "$1" ] || { rm @FAKE@/kill-at; kill -9 $PPID; exit 9; }; }
    stop "$n before"
    if [ -f @FAKE@/hang ]; then echo $$ >@FAKE@/hangs; exec /bin/sleep 300; fi   # a download that takes long
    torch=$(sed -n '/^name = "torch"/{n;s/[^0-9.]//gp;}' "$3/uv.lock" 2>/dev/null)
    if [ -n "$torch" ] && [ ! -f "$UV_CACHE_DIR/torch-$torch" ]; then
      echo "torch $torch" >>@FAKE@/downloads.log; mkdir -p "$UV_CACHE_DIR"; touch "$UV_CACHE_DIR/torch-$torch"
    fi
    stop "$n after"
    mkdir -p "$UV_PROJECT_ENVIRONMENT/bin" "$UV_CACHE_DIR" && echo "home = /x" >"$UV_PROJECT_ENVIRONMENT/pyvenv.cfg" &&
    cp @FAKE@/python "$UV_PROJECT_ENVIRONMENT/bin/python" ;;
esac
'''
CURL = r'''#!/bin/sh
# serves @FAKE@/served/<the URL's last part>; a name not there is curl's 22 (HTTP error)
out="" url=""
while [ $# -gt 0 ]; do
  case $1 in
    -o) out=$2; shift 2 ;;
    -C | -w | --speed-limit | --speed-time | --connect-timeout) shift 2 ;;
    -*) shift ;;
    *) url=$1; shift ;;
  esac
done
echo "$url" >>@FAKE@/curl.log
[ -f "@FAKE@/served/${url##*/}" ] || { echo 404; exit 22; }
cp "@FAKE@/served/${url##*/}" "$out"
echo 200
'''


def tar_gz(members: dict[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, (data, mode) in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Install:
    """A filled install.sh with a stand-in for everything it runs: curl (serving `served`), uv (inside its own
    release tarball), the environments' python (each helper's behaviour set by `mode`; `real_summary` gives the
    closing summary this Python and songcharter), id (a user, not root), df (100 GB free), sleep (no wait before WSL's
    restart) and, on `wsl`, cmd.exe (it logs its arguments)."""

    def __init__(self, tmp: Path, wsl: bool = False):
        self.fake, self.home, self.dist = tmp / "fake", tmp / "home", tmp / "dist"
        for d in (self.fake / "bin", self.fake / "served", self.home, self.dist):
            d.mkdir(parents=True)
        (self.fake / "python").write_text(PYTHON.replace("@FAKE@", str(self.fake)), encoding="utf-8")
        (self.fake / "python").chmod(0o755)
        for name, body in (("curl", CURL), ("id", "#!/bin/sh\necho 1000\n"), ("sleep", "#!/bin/sh\nexit 0\n"),
                           ("df", "#!/bin/sh\nprintf 'Avail\\n100000000000\\n'\n"),
                           ("cmd.exe", f'#!/bin/sh\necho "$*" >>{self.fake}/cmd.log\n')):
            if name != "cmd.exe" or wsl:
                (self.fake / "bin" / name).write_text(body.replace("@FAKE@", str(self.fake)), encoding="utf-8")
                (self.fake / "bin" / name).chmod(0o755)
        self.uv = tar_gz({"uv-x86_64-unknown-linux-gnu/uv": (UV.replace("@FAKE@", str(self.fake)).encode(), 0o755)})
        self.serve("uv-x86_64-unknown-linux-gnu.tar.gz", self.uv)
        self.release()
        self.env = {"PATH": f"{self.fake / 'bin'}:/usr/bin:/bin", "HOME": str(self.home), "LC_ALL": "C.UTF-8",
                    "UV_CACHE_DIR": str(self.home / ".cache" / "uv-shared"),   # the person's, for every uv project
                    **({"WSL_DISTRO_NAME": "Ubuntu-26.04"} if wsl else {})}

    def release(self, version: str = VERSION, torch: str = "", allin1_torch: str = "") -> None:
        """dist/ holds this version, its locks (when `torch` is given) with that torch (allin1's lock with
        `allin1_torch`, when given) and songcharter's version."""
        locks = {f"songcharter-{version}/{d}uv.lock":
                 (f'version = 1\n\n[[package]]\nname = "{name}"\nversion = "{version}"\nsource = {{ editable = "." }}\n\n'
                  f'[[package]]\nname = "torch"\nversion = "{its_torch}"\n'.encode(), 0o644)
                 for d, name, its_torch in (("", "songcharter", torch), ("packaging/allin1/", "songcharter-allin1",
                                                                         allin1_torch or torch))} if torch else {}
        self.app = tar_gz({f"songcharter-{version}/pyproject.toml": (b"[project]\n", 0o644),
                           f"songcharter-{version}/NOTICE.txt": (b"the licences\n", 0o644), **locks})
        (self.dist / f"songcharter-{version}.tar.gz").write_bytes(self.app)
        script = INSTALL.read_text(encoding="utf-8")
        for key, value in (("VERSION", version), ("APP_SHA256", sha(self.app)), ("RELEASE_URL", "https://rel.invalid"),
                           ("NOTICE_URL", NOTICE_URL), ("UV_URL", UV_URL), ("UV_SHA256", sha(self.uv))):
            script = script.replace(f"@{key}@", value)
        (self.dist / "install.sh").write_text(script, encoding="utf-8")

    def serve(self, name: str, data: bytes) -> None:
        (self.fake / "served" / name).write_bytes(data)

    def mode(self, module: str, mode: str) -> None:
        (self.fake / f"mode-songcharter.{module}").write_text(mode, encoding="utf-8")

    def real_summary(self, doctor: dict) -> None:
        """The closing summary from this Python's songcharter.device, of `doctor` as step 8's doctor.json."""
        import sys
        (self.fake / "summary-python").write_text(sys.executable, encoding="utf-8")
        (self.fake / "doctor.json").write_text(json.dumps(doctor), encoding="utf-8")
        self.env["PYTHONPATH"] = str(ROOT)

    def log(self, name: str) -> list[str]:
        path = self.fake / name
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(self.dist / "install.sh"), "--lane", "cpu", "--yes", *args],
                              capture_output=True, text=True, env=self.env, timeout=120, stdin=subprocess.DEVNULL)

    @property
    def share(self) -> Path:
        return self.home / ".local" / "share" / "songcharter"

    @property
    def launcher(self) -> Path:
        return self.home / ".local" / "bin" / "songcharter"


def last(p: subprocess.CompletedProcess) -> str:
    return (p.stderr.strip().splitlines() or [""])[-1]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_a_release_installs_with_stand_ins(tmp_path):
    """The ten steps through to the launcher; a rerun downloads nothing; a complete .part is used as it is. Every uv
    call has songcharter's own cache, runtime/uv-cache, over the person's $UV_CACHE_DIR (the release gate's finding:
    uninstall once deleted the person's whole uv cache)."""
    i = Install(tmp_path)
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stderr
    ours = i.share / "runtime" / "uv-cache"
    assert i.log("uv.log") == [f"--version {ours}", f"python {ours}", f"sync {ours}", f"sync {ours}"]
    assert f"songcharter {VERSION} is installed (lane cpu: asked for with --lane cpu)." in p.stdout
    assert i.launcher.read_text(encoding="utf-8") == (
        f'#!/bin/sh\nexec "{i.share}/runtime/env/bin/python" -P -m songcharter.launch "$@"\n')
    assert (i.share / "runtime" / "state" / "install.done").read_text() == (
        f"version={VERSION}\nlane=cpu\npackages=cpu {sha(b'')}\n")   # the stand-in app has no locks
    assert i.log("curl.log") == [UV_URL] and (i.share / "app" / VERSION / "pyproject.toml").is_file()
    assert i.run("--from", str(i.dist)).returncode == 0 and len(i.log("curl.log")) == 1
    (i.share / "bin" / "uv").unlink()
    (i.share / "runtime" / "state" / "downloads" / "uv.tar.gz.part").write_bytes(i.uv)   # a download that finished
    assert i.run("--from", str(i.dist)).returncode == 0 and len(i.log("curl.log")) == 1


def test_a_candidate_over_the_release_before_then_the_release_then_back(tmp_path):
    """0.6.0's candidate is handed over as files and calls itself 0.6.0 as the release will: over 0.5.1 it is an update;
    the release's line after it, with the same version and another tarball, still puts the release's app in and syncs the
    environment on it; and 0.5.1's line goes back. What the person has beside app/ and runtime/ is never touched."""
    i = Install(tmp_path)
    app, kept = i.share / "app", {}

    def now(version: str, torch: str) -> None:
        i.release(version, torch=torch)
        synced = len([x for x in i.log("uv.log") if x.startswith("sync ")])
        p = i.run("--from", str(i.dist))
        assert p.returncode == 0, p.stderr
        assert [x.name for x in app.iterdir()] == [version] and f"songcharter {version} is installed" in p.stdout
        assert (app / version / ".release-sha256").read_text().strip() == sha(i.app)
        assert len([x for x in i.log("uv.log") if x.startswith("sync ")]) == synced + 2
        assert all(path.read_text() == text for path, text in kept.items())

    now("0.5.1", "2.9")
    for name in ("library/A Song/notes.chart", "state/queue.json", "state/feedback/a.json", "replaced/A Song/notes.chart"):
        kept[i.share / name] = f"made-up {name}"
        (i.share / name).parent.mkdir(parents=True, exist_ok=True)
        (i.share / name).write_text(kept[i.share / name])
    now("0.6.0", "2.9")
    now("0.6.0", "2.9.1")   # another tarball of the same version
    now("0.5.1", "2.9")


UI_RANGE = range(8765, 8785)   # songcharter ui's ports from the first, the one the friend's page takes


def tree(*roots: Path) -> dict:
    """Every path under `roots` with whether it is a folder, its size and its mtime (to the nanosecond)."""
    return {str(p): (p.is_dir(), p.lstat().st_size, p.lstat().st_mtime_ns)
            for root in roots for p in [root, *sorted(root.rglob("*"))]}


def test_an_install_over_a_running_songcharter_stops_before_it_changes_anything(tmp_path):
    """The release gate advisor's finding 2: step 6 deletes the older app/<version> and step 7 re-syncs the
    environment a running page server (perhaps charting) runs from. With a songcharter server answering on one of
    its ports, the install stops before step 6 with the line to close the window, exit 2, every file as it was and
    nothing run or downloaded; with that server gone, the same command updates as before (the older app/ goes)."""
    i = Install(tmp_path)
    assert i.run("--from", str(i.dist)).returncode == 0
    older = i.share / "app" / "0.0.1"   # a made-up older version, as an update finds it
    older.mkdir()
    (older / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    logs = {name: i.log(name) for name in ("curl.log", "uv.log", "python.log")}
    before = tree(i.share, i.launcher.parent)
    hello = {"app": "songcharter", "version": "0.0.1", "token": "0" * 16, "url": "http://localhost:8765/"}
    with stand_in_server(hello, UI_RANGE) as port:
        line = (f"songcharter: songcharter 0.0.1 is still running (port {port}): close the songcharter window first, "
                "then paste the line again. Nothing was changed.")
        p = i.run("--from", str(i.dist))
        assert p.returncode == 2 and last(p) == line, p.stderr
        assert "== [5/10]" in p.stdout and "== [6/10]" not in p.stdout
        # the guide's line has no --yes: Enter at the licence prompt, then the same stop
        p = subprocess.run(["bash", str(i.dist / "install.sh"), "--lane", "cpu", "--from", str(i.dist)], input="\n",
                           capture_output=True, text=True, env=i.env, timeout=120)
        assert p.returncode == 2 and p.stderr.splitlines() == [line] and p.stdout.endswith("Continue? [Y/n] ")
    assert tree(i.share, i.launcher.parent) == before and {name: i.log(name) for name in logs} == logs
    p = i.run("--from", str(i.dist))   # the window closed: the same line goes on
    assert p.returncode == 0 and not older.exists() and [x.name for x in (i.share / "app").iterdir()] == [VERSION]


def test_the_prompt_names_the_licences_and_enter_goes_on(tmp_path):
    """Without --yes, step 5 names the licences before "Continue? [Y/n]": on a first install the release's
    NOTICE.txt (its URL: the app that holds a copy is downloaded only after the answer, the release gate's finding),
    once the app is here its own copy. No stops the install, exit 1, before any download; Enter, as the guide says,
    goes on."""
    i = Install(tmp_path)

    def answer(text: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(i.dist / "install.sh"), "--lane", "cpu", "--from", str(i.dist)],
                              input=text, capture_output=True, text=True, env=i.env, timeout=120)

    def prompt(notice: str) -> str:
        return f"Licences: {notice} (some of the models are for non-commercial use only)\nContinue? [Y/n] "

    p = answer("n\n")
    assert p.returncode == 1 and p.stdout.endswith(prompt(NOTICE_URL) + "songcharter: stopped; nothing was "
                                                   "downloaded.\n"), p.stdout
    assert i.log("curl.log") == [] and list((i.share / "app").iterdir()) == [] and not i.launcher.exists()
    p = answer("\n")
    assert p.returncode == 0 and prompt(NOTICE_URL) in p.stdout, p.stdout + p.stderr
    assert i.launcher.is_file() and (i.share / "app" / VERSION / "pyproject.toml").is_file()
    here = i.share / "app" / VERSION / "NOTICE.txt"
    p = answer("n\n")   # a rerun: the app is here, with its copy
    assert p.returncode == 1 and prompt(str(here)) in p.stdout and here.read_text() == "the licences\n", p.stdout


@pytest.mark.parametrize("served", ["wrong", "truncated"])
def test_a_download_that_is_not_the_pinned_file_fails_the_install(tmp_path, served):
    i = Install(tmp_path)
    bad = b"not uv at all" if served == "wrong" else i.uv[: len(i.uv) // 2]
    i.serve("uv-x86_64-unknown-linux-gnu.tar.gz", bad)
    p = i.run("--from", str(i.dist))
    assert p.returncode == 2 and last(p) == GONE_LINE
    assert p.stdout.count(f"{UV_URL} has SHA-256 {sha(bad)}, not the pinned {sha(i.uv)}") == 2
    second = "https://releases.astral.sh/github/uv/releases/download/0.13.5/uv-x86_64-unknown-linux-gnu.tar.gz"
    assert i.log("curl.log") == [UV_URL] * 2 + [second] * 2   # uv's publisher's own second address
    assert list((i.share / "runtime" / "state" / "downloads").iterdir()) == [] and not (i.share / "bin" / "uv").exists()
    assert not i.launcher.exists()


def test_a_release_asset_that_is_not_the_built_one_fails_the_install(tmp_path):
    """From a folder: another tarball, or none. From a URL prefix: another tarball. From nowhere: curl's error."""
    i = Install(tmp_path)
    tarball = i.dist / f"songcharter-{VERSION}.tar.gz"
    tarball.write_bytes(tar_gz({f"songcharter-{VERSION}/evil": (b"!", 0o644)}))
    p = i.run("--from", str(i.dist))
    assert p.returncode == 2 and last(p) == (
        f"songcharter: downloads failed: {tarball} is not the file this install.sh was built with. Run the same "
        "command again to continue.")
    assert not (i.share / "app" / VERSION).exists() and not i.launcher.exists()
    tarball.unlink()
    p = i.run("--from", str(i.dist))
    assert p.returncode == 2 and f"{i.dist} has no {tarball.name}" in last(p)
    i.serve(tarball.name, b"another tarball")
    p = i.run("--from", "https://mirror.invalid/v0")
    assert p.returncode == 2 and last(p) == GONE_LINE
    assert (f"https://mirror.invalid/v0/{tarball.name} has SHA-256 {sha(b'another tarball')}, not the pinned "
            f"{sha(i.app)}") in p.stdout
    (i.fake / "served" / tarball.name).unlink()
    p = i.run()   # the release URL, which serves nothing here
    assert p.returncode == 2 and last(p) == GONE_LINE and f"https://rel.invalid/{tarball.name}: HTTP 404" in p.stdout
    i.serve(tarball.name, i.app)
    assert i.run("--from", "https://mirror.invalid/v0").returncode == 0
    assert i.log("curl.log")[-1] == f"https://mirror.invalid/v0/{tarball.name}"


@pytest.mark.parametrize("module, mode, line", [
    ("runtime", "kill", "songcharter: setup failed: python -m songcharter.runtime setup stopped before it finished "
                        "(killed by signal 9 (KILL): perhaps Linux ran out of memory). Run the same command again to "
                        "continue."),
    ("runtime", "silent2", "songcharter: setup failed: python -m songcharter.runtime setup stopped before it finished "
                           "(exit 2). Run the same command again to continue."),
    ("runtime", "said2", "songcharter: autochart failed: no network. Run the same command again to continue."),
    ("runtime", "early1", "songcharter: setup failed: python -m songcharter.runtime setup exited 1 before doctor ran "
                          "(its error is above). Run the same command again to continue."),
    ("wslsetup", "kill", "songcharter: windows failed: python -m songcharter.wslsetup apply stopped before it "
                         "finished (killed by signal 9 (KILL): perhaps Linux ran out of memory). Run the same command "
                         "again to continue."),
])
def test_a_helper_that_fails_ends_the_install_with_the_line(tmp_path, module, mode, line):
    """Steps 8 and 9: any end but 0 and 1 (a signal such as the out-of-memory killer's, an exit with no line, the
    helper's own line, said once) and setup's 1 before doctor ran (doctor.json not this run's) stop the install
    before the launcher, with the one last line."""
    i = Install(tmp_path, wsl=module == "wslsetup")
    i.mode(module, mode)
    p = i.run("--from", str(i.dist))
    assert p.returncode == 2 and last(p) == line, p.stderr
    assert p.stderr.count("Run the same command again") == 1
    assert not i.launcher.exists() and "is installed" not in p.stdout


def test_doctors_problems_still_install_and_a_changed_wslconfig_restarts_wsl(tmp_path):
    i = Install(tmp_path, wsl=True)
    i.mode("runtime", "problems")   # doctor.json written by this run, exit 1: installed, exit 1
    p = i.run("--from", str(i.dist))
    assert p.returncode == 1 and i.launcher.is_file() and "is installed" in p.stdout
    assert "WSL restarts now" not in p.stdout and not any("--shutdown" in c for c in i.log("cmd.log"))
    i.mode("runtime", "ok")
    i.mode("wslsetup", "changed")   # .wslconfig changed: the restart line, then wsl.exe --shutdown
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and p.stdout.rstrip().endswith(
        "WSL restarts now so the new memory setting takes effect. Then start songcharter from the Start menu.")
    assert i.log("cmd.log")[-1] == "/d /c wsl.exe --shutdown"
    assert not (i.share / "runtime" / "state" / "restart-wsl").exists()


def test_a_first_install_with_the_gpu_out_of_reach_ends_with_what_to_do(tmp_path):
    """The lane's warning is said at step 2 and again after the install's last line, where the person reads."""
    i = Install(tmp_path)
    stand_in(i.fake / "bin", "nvidia-smi", 'echo "Failed to initialize NVML: GPU access blocked"; exit 255')
    p = i.run("--from", str(i.dist), "--lane", "auto")
    assert p.returncode == 0, p.stderr
    lines = p.stdout.splitlines()
    assert lines.count(f"warning: {OUT_OF_REACH}") == 2 and lines[lines.index(
        f"songcharter {VERSION} is installed (lane cpu: nvidia-smi failed, so CUDA cannot run: nvidia-smi failed (exit "
        "255): Failed to initialize NVML: GPU access blocked).") + 1] == f"warning: {OUT_OF_REACH}"


def test_what_runtime_holds_counts_as_here_already(tmp_path):
    """A rerun or a lane change counts what songcharter's runtime/ holds, uv's cache in it included, toward the space
    it needs (the review's F-1): with 4 GB in runtime/uv-cache, 6 GB free is enough for the cpu lane's 9 GB; without
    that credit it would be refused for space it already has."""
    i = Install(tmp_path)
    cache = i.share / "runtime" / "uv-cache"
    cache.mkdir(parents=True)
    with open(cache / "a-wheel.whl", "wb") as f:
        f.truncate(4 * 10 ** 9)   # sparse: its apparent size is what du -b counts
    (i.fake / "bin" / "df").write_text(f"#!/bin/sh\nprintf 'Avail\\n{6 * 10 ** 9}\\n'\n", encoding="utf-8")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stdout + p.stderr
    assert "lane cpu needs about 9 GB (the downloads unpacked, and 5 GB of work folders); 4.0 GB of it is here " \
        "already" in p.stdout


@pytest.mark.parametrize("free_gb, ok", [(8, False), (9, True)])
def test_the_cpu_lane_needs_9_gb_free(tmp_path, free_gb, ok):
    """2.8 GB installed (M4-05's CI), 1.0 GB of the new engine and 5 GB of work folders: 8 GB free is refused, 9 GB
    installs. What is already here counts only from songcharter's own folders: 20 GB in the person's uv caches is not
    songcharter's."""
    i = Install(tmp_path)
    for other in (i.home / ".cache" / "uv", i.home / ".cache" / "uv-shared"):
        other.mkdir(parents=True)
        with open(other / "another-project.whl", "wb") as f:
            f.truncate(20 * 10 ** 9)   # sparse: its apparent size is what du -b counts
    (i.fake / "bin" / "df").write_text(f"#!/bin/sh\nprintf 'Avail\\n{free_gb * 1024 ** 3}\\n'\n", encoding="utf-8")
    p = i.run("--from", str(i.dist))
    assert (p.returncode == 0) is ok, p.stdout + p.stderr
    assert "lane cpu needs about 9 GB" in p.stdout
    assert ("not enough free disk" in p.stdout + p.stderr) is not ok


# ------------------------------------------------------------------------------------------------ an install that repairs itself

def test_a_healthy_install_pasted_again_changes_nothing(tmp_path):
    """One sync of each environment and one look at it, no reinstall, no download, uv's cache kept, and only the files
    each run writes anew."""
    i = Install(tmp_path)
    i.release(torch="1")
    assert i.run("--from", str(i.dist)).returncode == 0
    before, runtime = tree(i.share, i.launcher.parent), i.share / "runtime"
    (i.fake / "uv-args.log").unlink()
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and "installing again" not in p.stdout and "cache: emptied" not in p.stdout, p.stderr
    after = tree(i.share, i.launcher.parent)
    written = {str(p) for p in (i.launcher, runtime / "runtime.json", i.share / "doctor.json", runtime / "uv-cache.key",
                                runtime / "state" / "install.done", *(runtime / e / f for e in ("env", "allin1")
                                                                      for f in ("pyvenv.cfg", "bin/python")))}
    changed = {p for p in {*before, *after} if before.get(p) != after.get(p) and not (after.get(p) or (0,))[0]}
    assert changed <= written, changed   # the stand-in uv writes its two files again; the real one does not
    assert [x.split()[0] for x in i.log("uv-args.log")] == ["--version", "python", "sync", "sync"]
    assert i.log("downloads.log") == ["torch 1"]


def test_uvs_cache_is_emptied_once_when_the_packages_or_the_lane_change(tmp_path):
    """The older torch would stay on C: for good (3.65 GB on the friend's build). Not for a release that changes only
    songcharter's own version in its locks, as every one does."""
    i = Install(tmp_path)
    i.release("0.0.1", torch="1")
    assert i.run("--from", str(i.dist)).returncode == 0
    cache = i.share / "runtime" / "uv-cache"
    i.release("0.0.2", torch="1")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and "cache: emptied" not in p.stdout and i.log("downloads.log") == ["torch 1"], p.stderr
    i.release("0.0.3", torch="2")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and p.stdout.count("uv's cache: emptied") == 1, p.stderr
    assert [x.name for x in cache.iterdir()] == ["torch-2"]
    p = i.run("--from", str(i.dist), "--lane", "cu132")   # the same packages' locks, another lane of them
    assert p.returncode == 0 and "uv's cache: emptied" in p.stdout and "lane changed: cpu → cu132" in p.stdout
    assert i.log("downloads.log") == ["torch 1", "torch 2", "torch 2"]


def test_uvs_cache_is_emptied_once_when_only_allin1s_packages_change(tmp_path):
    i = Install(tmp_path)
    i.release("0.0.1", torch="1")
    assert i.run("--from", str(i.dist)).returncode == 0
    i.release("0.0.2", torch="1", allin1_torch="2")
    said = [i.run("--from", str(i.dist)).stdout.count("uv's cache: emptied") for _ in range(2)]
    assert said == [1, 0]


@pytest.mark.parametrize("looks", ["crash", "numpy\ncrash", "numpy\nnumpy\ncrash"])
def test_a_look_at_the_packages_that_fails_ends_the_install(tmp_path, looks):
    """A check that cannot run never reads as "all is whole": not the first look, nor those after a reinstall."""
    i = Install(tmp_path)
    (i.fake / "damaged-env").write_text(looks + "\n", encoding="utf-8")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 2 and "== [8/10]" not in p.stdout and last(p) == (
        "songcharter: environments failed: the check of songcharter's environment stopped (its error is above). Run the "
        "same command again to continue."), p.stderr


@pytest.mark.parametrize("key", [False, True])   # an install by 0.5.1 or older left no key: its own locks tell
@pytest.mark.parametrize("at", ["app", "1 before", "1 after", "2 before", "2 after", "setup", "launcher", "done"])
def test_an_update_closed_at_any_step_ends_well_at_the_next_paste(tmp_path, at, key):
    """Killed (SIGKILL, as a closed window or a stopped WSL is) while the older app goes, right after uv's cache was
    emptied, in or after either sync, in the setup (npm's own steps: test_runtime.py), before the launcher and before
    install.done. The next paste ends in the new version, and the big download is made once in all."""
    i = Install(tmp_path)
    i.release("0.0.1", torch="1")
    assert i.run("--from", str(i.dist)).returncode == 0
    runtime = i.share / "runtime"
    if not key:
        (runtime / "uv-cache.key").unlink()
        (runtime / "state" / "install.done").write_text("version=0.0.1\nlane=cpu\n", encoding="utf-8")
    for name in ("downloads.log", "syncs"):
        (i.fake / name).unlink()
    i.release("0.0.2", torch="2")
    if at == "setup":
        i.mode("runtime", "stop")
    elif at in ("app", "launcher", "done"):   # the command that comes last before the point, killing the install
        tool, args = {"app": ("rm", "*/app/0.0.1"), "launcher": ("chmod", "*.part"),
                      "done": ("mv", "*install.done")}[at]
        (i.fake / "stop").touch()
        stand_in(i.fake / "bin", tool, f"""if [ -f "{i.fake}/stop" ]; then case "$*" in {args})
  /bin/rm "{i.fake}/stop"; kill -9 $PPID; exit 9 ;; esac; fi
exec /bin/{tool} "$@\"""")
    else:
        (i.fake / "kill-at").write_text(at, encoding="utf-8")
    p = i.run("--from", str(i.dist))
    assert p.returncode == -9 and not (i.fake / "kill-at").exists() and not (i.fake / "stop").exists(), p.stdout
    assert i.launcher.is_file()   # the older one still starts it
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and i.log("downloads.log") == ["torch 2"], p.stdout + p.stderr
    assert [x.name for x in (runtime / "uv-cache").iterdir()] == ["torch-2"]
    assert [x.name for x in (i.share / "app").iterdir()] == ["0.0.2"]
    done = (runtime / "state" / "install.done").read_text(encoding="utf-8")
    assert done == f"version=0.0.2\nlane=cpu\npackages={(runtime / 'uv-cache.key').read_text(encoding='utf-8')}"
    again = i.run("--from", str(i.dist))
    assert again.returncode == 0 and "cache: emptied" not in again.stdout and i.log("downloads.log") == ["torch 2"]


def test_an_environment_that_is_not_whole_is_installed_again_by_name(tmp_path):
    """Both environments are looked at after their sync (the real uv: tests/test_install_repair.py)."""
    i = Install(tmp_path)
    (i.fake / "damaged-env").write_text("torch sympy\n", encoding="utf-8")
    (i.fake / "damaged-allin1").write_text("numpy\nnumpy\n", encoding="utf-8")   # still, after the first reinstall
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stderr
    args = [x.split(" cpu", 1)[1].split() for x in i.log("uv-args.log") if x.startswith("sync")]
    app = ["--no-editable", "--extra", "app"]
    assert args == [app, [*app, "--offline", "--reinstall-package", "torch", "--reinstall-package", "sympy"],
                    [], ["--offline", "--reinstall-package", "numpy"], ["--reinstall"]]
    assert "cache clean numpy" in i.log("uv-args.log")


def sparse(path: Path, gigabytes: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(int(gigabytes * 10 ** 9))   # its apparent size is what du -b counts


def test_the_disk_check_credits_only_what_stays(tmp_path):
    """cu126 to cu132 with 1 GB free passed the check on the 15 GB of the older build and the song caches, and the
    install filled C: half-way. The older build's packages do not help the new one; the models and Node do."""
    i = Install(tmp_path)
    i.release(torch="1")
    assert i.run("--from", str(i.dist), "--lane", "cu126").returncode == 0
    runtime = i.share / "runtime"
    sparse(runtime / "env" / "lib" / "torch.so", 6)
    sparse(runtime / "uv-cache" / "torch-old", 5)
    sparse(runtime / "autochart" / "models" / "m.onnx", 1)
    sparse(i.home / ".cache" / "songcharter" / "models" / "m", 1)
    sparse(i.home / ".cache" / "songcharter" / "work" / "song" / "stems.npy", 20)
    before = tree(i.share)

    def free(gigabytes: float) -> None:
        (i.fake / "bin" / "df").write_text(f"#!/bin/sh\nprintf 'Avail\\n{int(gigabytes * 10 ** 9)}\\n'\n",
                                           encoding="utf-8")

    free(13.9)
    p = i.run("--from", str(i.dist), "--lane", "cu132")
    assert p.returncode == 2 and last(p) == (
        "songcharter: disk failed: not enough free disk: lane cu132 needs about 16 GB, of which 2.0 GB is here "
        f"already: 14.0 GB more are needed, and there are 13.9 GB free in {i.home}. Free some disk space first. Run the "
        "same command again to continue.")
    assert tree(i.share) == before
    free(3.1)   # the same lane and packages: all of it helps, and only the work folders' space is still needed
    p = i.run("--from", str(i.dist), "--lane", "cu126")
    assert p.returncode == 0 and "lane cu126 needs about 16 GB (the downloads unpacked, and 5 GB of work folders); " \
        "13.0 GB of it is here already" in p.stdout, p.stderr
    # a new version whose packages changed: known once it is unpacked, and said before uv's cache is emptied
    sparse(runtime / "env" / "lib" / "torch.so", 6)
    i.release("0.0.2", torch="2")
    p = i.run("--from", str(i.dist), "--lane", "cu126")
    assert p.returncode == 2 and "of which 2.0 GB is here already" in last(p) and "cache: emptied" not in p.stdout
    assert (runtime / "uv-cache" / "torch-old").exists()
    free(14.1)
    p = i.run("--from", str(i.dist), "--lane", "cu126")
    assert p.returncode == 0 and "uv's cache: emptied" in p.stdout, p.stdout + p.stderr


# ------------------------------------------------------------------------------------------------ its log

needs_script = pytest.mark.skipif(shutil.which("script") is None, reason="no script (bsdutils)")


def on_a_terminal(i: Install, *args: str, keys: str = "", **env: str) -> tuple[int, str]:
    """install.sh as a person runs it: its input and output a terminal (python's pty), `keys` typed. The exit status
    and what the terminal got."""
    import pty
    import select
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(i.dist)
        os.execve("/bin/bash", ["bash", "install.sh", "--lane", "cpu", *args], {**i.env, "TERM": "xterm", **env})
    out, typed, end = b"", False, time.monotonic() + 60
    while time.monotonic() < end:
        if not select.select([fd], [], [], 1)[0]:
            continue
        try:
            data = os.read(fd, 65536)
        except OSError:   # the terminal's other end closed
            break
        if not data:
            break
        out += data
        if keys and not typed and b"Continue? [Y/n]" in out:
            typed = os.write(fd, keys.encode()) > 0
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), out.decode("utf-8", "replace").replace("\r\n", "\n")


@needs_script
def test_an_install_on_a_terminal_is_recorded(tmp_path):
    """All it shows, the question answered in it, in <home>/logs/install-<time>.log; the exit status comes through; a
    failure names the file. The newest five stay."""
    i = Install(tmp_path)
    logs = i.share / "logs"
    logs.mkdir(parents=True)
    for n in range(7):
        (logs / f"install-20200101-00000{n}.log").write_text("old", encoding="utf-8")
    code, out = on_a_terminal(i, "--from", str(i.dist), keys="\n")
    assert code == 0 and "send this file" not in out and f"songcharter {VERSION} is installed" in out, out
    names = sorted(p.name for p in logs.iterdir())
    assert names[:4] == [f"install-20200101-00000{n}.log" for n in (3, 4, 5, 6)] and len(names) == 5
    text = (logs / names[-1]).read_text(encoding="utf-8")
    assert "Continue? [Y/n]" in text and f"songcharter {VERSION} is installed" in text
    (logs / names[-1]).unlink()
    i.mode("runtime", "said2")
    stand_in(i.fake / "bin", "wslpath", r"""printf '%s\n' '\\wsl.localhost\Ubuntu\'"${2##*/}" """)
    code, out = on_a_terminal(i, "--from", str(i.dist), "--yes")
    [log] = [p for p in logs.iterdir() if not p.name.startswith("install-2020")]
    assert code == 2 and out.endswith(
        "songcharter: autochart failed: no network. Run the same command again to continue.\n\nIf pasting the line again "
        "does not help, send this file to the person who helps you with songcharter:\n"
        f"\\\\wsl.localhost\\Ubuntu\\{log.name}\n"), out
    assert "songcharter: autochart failed: no network." in log.read_text(encoding="utf-8")
    i.mode("runtime", "said3")   # a bug, when the log matters most
    code, out = on_a_terminal(i, "--from", str(i.dist), "--yes")
    assert code == 3 and re.search(r"send this file to the person who helps you with songcharter:\n.*\.log\n$", out), out
    code, out = on_a_terminal(i, "--from", str(i.dist), keys="n\n")   # a No is no failure
    assert code == 1 and out.endswith("songcharter: stopped; nothing was downloaded.\n"), out


@pytest.mark.parametrize("why", ["no script", "no setpriv", "script fails"])
def test_an_install_without_script_runs_all_the_same(tmp_path, why):
    """Without setpriv too: an install that is recorded must end when its window closes."""
    i = Install(tmp_path)
    if why == "script fails":
        stand_in(i.fake / "bin", "script", "exit 1")
    else:   # a PATH with everything but that one
        for tool in Path("/usr/bin").iterdir():
            if tool.name != why.removeprefix("no ") and not (i.fake / "bin" / tool.name).exists():
                (i.fake / "bin" / tool.name).symlink_to(tool)
        i.env["PATH"] = str(i.fake / "bin")
    code, out = on_a_terminal(i, "--from", str(i.dist), "--yes")
    assert code == 0 and f"songcharter {VERSION} is installed" in out and not (i.share / "logs").exists(), out


def processes(folder: Path) -> dict[int, str]:
    """The processes that run something of `folder`: their command lines."""
    found = {}
    for p in Path("/proc").glob("[0-9]*"):
        try:
            line = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if str(folder) in line:
            found[int(p.name)] = line
    return found


def wait_for(what, seconds: float = 30) -> bool:
    end = time.monotonic() + seconds
    while not what() and time.monotonic() < end:
        time.sleep(0.05)
    return bool(what())


@needs_script
@pytest.mark.parametrize("recorded", [True, False])
def test_closing_the_window_ends_the_install_and_the_next_paste_goes_on(tmp_path, recorded):
    """The line typed into a shell on a terminal, and the terminal closed while uv downloads. `script` blocks SIGHUP:
    recorded, the install ran on unseen, and the line pasted again made a second one beside it."""
    import pty
    import signal
    i = Install(tmp_path)
    (i.fake / "hang").touch()
    hangs = i.fake / "hangs"
    pid, fd = pty.fork()
    if pid == 0:
        signal.signal(signal.SIGHUP, signal.SIG_DFL)   # as in a window; a test runner may ignore it
        os.execve("/bin/bash", ["bash", "--norc", "--noprofile", "-i"],
                  {**i.env, "TERM": "xterm", **({} if recorded else {"SONGCHARTER_INSTALL_LOG": "none"})})
    try:
        os.write(fd, f"bash {i.dist}/install.sh --lane cpu --yes --from {i.dist}\n".encode())
        assert wait_for(hangs.is_file) and wait_for(hangs.read_text), processes(tmp_path)
        uv = int(hangs.read_text())
        assert any("script -qefc" in line for line in processes(tmp_path).values()) is recorded
    finally:
        os.close(fd)   # the window's close
        os.waitpid(pid, 0)
    gone = wait_for(lambda: not processes(tmp_path) and not Path(f"/proc/{uv}").exists(), 10)
    left = processes(tmp_path)
    for p in left:   # a failing test leaves nothing running either
        os.kill(p, signal.SIGKILL)
    assert gone, left
    (i.fake / "hang").unlink()
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0 and "still running" not in p.stderr and i.launcher.is_file(), p.stderr


def test_a_second_install_beside_a_running_one_changes_nothing(tmp_path):
    """The two would write the same downloads and environments. It stops before step 6 in words; with the first one
    gone, however it ended, the same line goes on."""
    i = Install(tmp_path)
    assert i.run("--from", str(i.dist)).returncode == 0
    (i.fake / "hang").touch()
    first = subprocess.Popen(["bash", str(i.dist / "install.sh"), "--lane", "cpu", "--yes", "--from", str(i.dist)],
                             env=i.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    try:
        assert wait_for((i.fake / "hangs").is_file)
        (i.fake / "hang").unlink()
        before, uv = tree(i.share, i.launcher.parent), i.log("uv.log")
        p = i.run("--from", str(i.dist))
        assert p.returncode == 2 and p.stderr.splitlines() == [
            "songcharter: another songcharter install is still running: wait until it has finished, then paste the line "
            "again. If you see no other install, restart the PC first. Nothing was changed."], p.stderr
        assert "== [5/10]" in p.stdout and "== [6/10]" not in p.stdout
        assert tree(i.share, i.launcher.parent) == before and i.log("uv.log") == uv
        assert first.poll() is None
    finally:
        os.killpg(first.pid, 9)
        first.wait()
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stderr


# ------------------------------------------------------------------------------------------------ the closing summary

UNDER_8 = 7618   # WSL's MemTotal in MB (2^20 bytes): 7.99e9 bytes, just under device.MIN_WSL_MEMORY's 8e9 (the skeptic's)
MEMORY_PROBLEM = "problem: WSL has 7.4 GB of memory, under 8 GB"
CLOSING = "WSL's memory is measured again after the restart."


def doctor(home: Path, monkeypatch, total_mb: int = UNDER_8, free_mb: int = 50_000, wsl: bool = True,
           wslconfig_gb: int | None = None) -> dict:
    """doctor.json as step 8 writes it, with its problems and notes from device.findings: no GPU, the cpu lane, WSL
    (with interop, Windows' RAM 15.4 GiB, .wslconfig none or `wslconfig_gb`) or plain Linux, WSL's MemTotal and the
    free disk as given."""
    from songcharter import device
    monkeypatch.setenv("HOME", str(home))   # the disk problem names the home folder, as on the install's own
    asked = None if wslconfig_gb is None else wslconfig_gb * 2 ** 30
    r = {"songcharter": "0.0.0-test", "written": "2026-11-05T12:00:00+0000", "platform": "Linux-test",
         "python": {"version": "3.13.17", "executable": "/opt/test/python"},
         "wsl": {"distro": "Ubuntu-26.04", "windows_build": "10.0.26100.1000", "interop": True, "windows_ram_mb": 15770,
                 "wslconfig": {"path": "C:\\Users\\someone\\.wslconfig", "exists": asked is not None,
                               "memory_bytes": asked, "swap_bytes": None, "localhost_forwarding": None,
                               "networking_mode": None},
                 "memory_matches_config": device.memory_matches(total_mb, asked),
                 "documents": {"registry": None, "windows": None, "linux": None}} if wsl else None,
         "gpu": None, "gpu_error": "nvidia-smi not found", "torch": {"installed": True, "version": "2.15.0+cpu",
                                                                    "cuda": None},
         "device": {"chosen": "cpu", "reason": "no NVIDIA GPU found"}, "guitar_device": "cpu", "guitar_reason": "no GPU",
         "cpu": {"logical": 4, "threads_default": 3},
         "ram": {"total_mb": total_mb, "available_mb": total_mb - 800, "swap_total_mb": 2048, "swap_free_mb": 2048},
         "disk": {"home_free_mb": free_mb, "windows_c_free_mb": 90_000 if wsl else None},
         "components": {"ffmpeg": {"ok": True, "version": "n9"}, "allin1": {"ok": True, "package": "all-in-one-infer",
                                                                            "version": "3.1.0", "cuda": False,
                                                                            "python": "/opt/test/allin1"}},
         "install": {"lane": "cpu", "lane_reason": "asked for with --lane cpu"}}
    r["problems"], r["notes"] = device.findings(r)
    r["ok"] = not r["problems"]
    return r


def summary(p: subprocess.CompletedProcess) -> list[str]:
    """The closing summary's lines: after "launcher:", to the verdict, and the closing line when it follows."""
    lines = p.stdout.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("launcher: "))
    end = next(i for i, line in enumerate(lines) if line.startswith("doctor: ") and i > start)
    return lines[start + 1:end + (2 if lines[end + 1:end + 2] == [CLOSING] else 1)]


def test_a_restart_leaves_the_memory_doctor_measured_before_it_out_of_the_summary(tmp_path, monkeypatch):
    """The advisor's finding 7 on the release candidate and its skeptic: step 8's doctor measured WSL's memory before
    step 9 wrote .wslconfig, which applies at the restart that follows, so on a PC whose WSL has just under 8 GB the
    summary said "WSL has 7.4 GB of memory, under 8 GB" and "doctor: 1 problem", and install.sh exited 1, five
    seconds before the restart that cures it. With step 9's flag: no memory problem, no memory note ("under 11 GB:
    allin1 is left out"), not "no .wslconfig", the closing line, exit 0; the other notes stay. With no flag (here a
    rerun after an interrupted restart: .wslconfig kept at 12 GB, not yet in force), all of it, and exit 1."""
    i = Install(tmp_path, wsl=True)
    r = doctor(i.home, monkeypatch)
    assert any(p.startswith(MEMORY_PROBLEM[9:]) for p in r["problems"]) and len(r["problems"]) == 1
    assert any("under 11 GB: allin1 is left out" in n for n in r["notes"])
    i.real_summary(r)
    i.mode("runtime", "problems")   # setup's exit 1: doctor found the problem
    i.mode("wslsetup", "changed")   # step 9 wrote .wslconfig: its flag
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stdout + p.stderr
    lines = summary(p)
    assert lines[-2:] == ["doctor: OK", CLOSING], lines
    assert not any(line.startswith("problem:") or "11 GB" in line or "no .wslconfig" in line for line in lines), lines
    assert lines[1] == "WSL: Ubuntu-26.04 on Windows 10.0.26100.1000, interop on; Windows RAM 15.4 GB; .wslconfig: " \
                       "just written"
    assert "note: CPU mode: no NVIDIA GPU found" in lines and 'note: "The one from 0.5" charts the guitar on the CPU: no GPU' in lines
    assert "RAM: 7.4 GB, 6.7 GB available; swap 0.0 of 2.0 GB used" in lines   # what was measured, as it was
    assert p.stdout.rstrip().endswith("WSL restarts now so the new memory setting takes effect. Then start songcharter "
                                      "from the Start menu.")
    assert i.log("cmd.log")[-1] == "/d /c wsl.exe --shutdown"

    j = Install(tmp_path / "kept", wsl=True)
    r = doctor(j.home, monkeypatch, wslconfig_gb=12)   # .wslconfig asks for 12 GB, WSL has 7.4: not restarted yet
    j.real_summary(r)
    j.mode("runtime", "problems")
    p = j.run("--from", str(j.dist))   # step 9 keeps .wslconfig: no flag, no restart
    assert p.returncode == 1, p.stdout + p.stderr
    lines = summary(p)
    assert lines[-1] == "doctor: 1 problem" and CLOSING not in p.stdout and "WSL restarts now" not in p.stdout
    assert [line for line in lines if line.startswith("problem:")] == [f"problem: {r['problems'][0]}"]
    assert lines[-1 - len(r["notes"]):-1] == [f"note: {n}" for n in r["notes"]]   # the note under 11 GB among them
    assert any("but .wslconfig asks for 12.0 GB: restart WSL" in n for n in r["notes"])
    assert lines[1].endswith("; .wslconfig memory 12.0 GB: not in force")
    assert not any("--shutdown" in c for c in j.log("cmd.log"))


def test_a_restart_keeps_the_disk_problem_in_the_summary(tmp_path, monkeypatch):
    """With the flag, only what doctor said of WSL's memory goes: a disk problem is printed, and install.sh exits 1
    for it, with the closing line."""
    i = Install(tmp_path, wsl=True)
    r = doctor(i.home, monkeypatch, free_mb=4000)
    assert len(r["problems"]) == 2
    i.real_summary(r)
    i.mode("runtime", "problems")
    i.mode("wslsetup", "changed")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 1, p.stdout + p.stderr
    lines = summary(p)
    assert [line for line in lines if line.startswith("problem:")] == [
        f"problem: only 3.9 GB free in WSL ({i.home}): a chart needs 6 GB"]
    assert lines[-2:] == ["doctor: 1 problem", CLOSING] and i.log("cmd.log")[-1] == "/d /c wsl.exe --shutdown"


@pytest.mark.parametrize("free_mb", [4000, 50_000])
def test_plain_linux_has_the_summary_as_it_was(tmp_path, monkeypatch, free_mb):
    """No WSL, so no flag: the summary is doctor.json's as it is, with no closing line, and the exit status is
    setup's (1 with a problem)."""
    i = Install(tmp_path)
    r = doctor(i.home, monkeypatch, free_mb=free_mb, wsl=False)
    i.real_summary(r)
    i.mode("runtime", "problems" if r["problems"] else "ok")
    p = i.run("--from", str(i.dist))
    assert p.returncode == (1 if r["problems"] else 0), p.stdout + p.stderr
    lines = summary(p)
    assert lines[1] == "WSL: no" and CLOSING not in p.stdout
    assert [line for line in lines if line.startswith(("problem:", "note:"))] == (
        [f"problem: {x}" for x in r["problems"]] + [f"note: {x}" for x in r["notes"]])
    assert lines[-1] == ("doctor: 1 problem" if r["problems"] else "doctor: OK")


def test_a_restart_also_leaves_out_the_old_wslconfigs_memory(tmp_path, monkeypatch):
    """The review's m3: .wslconfig asks for 10 GB, not yet in force (WSL has 7.4), and step 9 raises it to 12 GB
    (its flag): the note "but .wslconfig asks for 10.0 GB: restart WSL" names the file step 9 has just replaced and
    asks for the restart that follows, so it is left out with the rest of what doctor said of WSL's memory."""
    i = Install(tmp_path, wsl=True)
    r = doctor(i.home, monkeypatch, wslconfig_gb=10)
    assert any("but .wslconfig asks for 10.0 GB: restart WSL" in n for n in r["notes"])
    i.real_summary(r)
    i.mode("runtime", "problems")
    i.mode("wslsetup", "changed")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stdout + p.stderr
    lines = summary(p)
    assert lines[-2:] == ["doctor: OK", CLOSING] and not any("asks for" in line for line in lines), lines
    assert lines[1].endswith("; Windows RAM 15.4 GB; .wslconfig: just written"), lines[1]   # not the old 10 GB


def test_a_summary_that_crashes_leaves_setups_exit_status(tmp_path, monkeypatch):
    """The review's m2: with the flag, the summary's exit status is doctor's verdict only when it is 0 or 1; a
    summary that crashes (here doctor.json with no "python") exits 3 with its traceback, and install.sh keeps
    setup's status (0 here), not "doctor found problems"."""
    i = Install(tmp_path, wsl=True)
    i.real_summary({"ok": True, "problems": [], "notes": [], "components": None})
    i.mode("wslsetup", "changed")
    p = i.run("--from", str(i.dist))
    assert p.returncode == 0, p.stdout + p.stderr
    assert "KeyError: 'python'" in p.stderr and "is installed" in p.stdout and CLOSING not in p.stdout
    assert i.log("cmd.log")[-1] == "/d /c wsl.exe --shutdown"
