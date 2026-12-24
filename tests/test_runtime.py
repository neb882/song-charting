"""The install's second half (songcharter.runtime): fetch against a local HTTP server (resuming a .part, a dropped
connection, a line that drops every few MB, a server that ignores Range, the 50 MB lines, several addresses, a file that
is gone, a wrong SHA-256, SONGCHARTER_OFFLINE), the engine-list
check, the zip's extraction, the steps against stand-ins (Node from a local tarball, autochart's archive from a local
server, the models, npm's stamp, the CUDA provider), runtime.json written last, `check`, and the failure line."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from songcharter import runtime as R

MB = 10 ** 6


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Server:
    """Serves `files` ({path: bytes}) on 127.0.0.1, with Range; `drop` (path -> bytes) closes the first response
    after that many bytes; `chunked` (path -> bytes) sends the first response chunked, with no Content-Length, as one
    chunk of the whole size cut after that many bytes (GitHub's archives come chunked); `every` (path -> bytes) closes
    every response after that many; `no_range` ignores Range; `status` (path -> code) answers with that code; `heads`
    (path -> headers) is what a HEAD request gets. `requests` records (path, Range header)."""

    def __init__(self):
        self.files, self.drop, self.chunked, self.no_range, self.requests = {}, {}, {}, set(), []
        self.every, self.status, self.heads = {}, {}, {}
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                server.requests.append((self.path, self.headers.get("Range")))
                if self.path in server.status:
                    self.send_error(server.status[self.path])
                    return
                data = server.files.get(self.path)
                if data is None:
                    self.send_error(404)
                    return
                cut = server.chunked.pop(self.path, None)
                if cut is not None:
                    self.send_response(200)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    self.wfile.write(b"%x\r\n" % len(data) + data[:cut])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                start = 0
                rng = self.headers.get("Range")
                if rng and self.path not in server.no_range:
                    start = int(rng.split("=")[1].split("-")[0])
                    if start >= len(data):
                        self.send_error(416)
                        return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                else:
                    self.send_response(200)
                self.send_header("Content-Length", str(len(data) - start))
                if self.path.endswith("/"):   # a package's page in an index
                    self.send_header("Content-Type", "text/html")
                self.end_headers()
                body = data[start:]
                cut = server.drop.pop(self.path, None) or server.every.get(self.path)
                if cut is not None and cut < len(body):
                    self.wfile.write(body[:cut])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                for i in range(0, len(body), 1 << 20):
                    self.wfile.write(body[i:i + (1 << 20)])

            def do_HEAD(self):   # the hub's client asks this first
                server.requests.append((self.path, None))
                headers, data = server.heads.get(self.path), server.files.get(self.path)
                if headers is None and data is not None and self.path not in server.status:
                    headers = {"ETag": f'"{sha(data)}"', "Content-Length": str(len(data)),
                               "X-Repo-Commit": self.path.split("/resolve/")[-1].split("/")[0]}
                if headers is None:
                    self.send_error(server.status.get(self.path, 404))
                    return
                self.send_response(200)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


@pytest.fixture
def server():
    s = Server()
    yield s
    s.httpd.shutdown()


@pytest.fixture(autouse=True)
def online(monkeypatch):
    monkeypatch.delenv("SONGCHARTER_OFFLINE", raising=False)


def fetch(url, dest, digest, size=None, said=None):
    return R.fetch(url, dest, digest, size, say=(said if said is not None else []).append, pause=lambda s: None)


# ------------------------------------------------------------------------------------------------ fetch

def test_fetch_resumes_a_part_file(server, tmp_path):
    data = bytes(range(256)) * 12_000   # about 3 MB
    server.files["/f.bin"] = data
    dest = tmp_path / "f.bin"
    (tmp_path / "f.bin.part").write_bytes(data[:1_000_000])
    said = []
    assert fetch(server.url + "/f.bin", dest, sha(data), len(data), said) == dest
    assert dest.read_bytes() == data and not (tmp_path / "f.bin.part").exists()
    assert server.requests == [("/f.bin", "bytes=1000000-")]
    assert said[0] == "fetch f.bin: resuming at 1 of 3 MB" and said[-1] == "fetch f.bin: done, 3 MB"
    assert fetch(server.url + "/f.bin", dest, sha(data), len(data)) == dest and len(server.requests) == 1   # kept


def test_fetch_resumes_after_a_dropped_connection_and_restarts_without_range(server, tmp_path):
    data = os.urandom(2_500_000)
    server.files["/a"] = server.files["/b"] = data
    server.drop["/a"] = 700_000
    said = []
    fetch(server.url + "/a", tmp_path / "a", sha(data), len(data), said)
    assert (tmp_path / "a").read_bytes() == data
    assert server.requests == [("/a", None), ("/a", "bytes=700000-")]
    assert any("the connection closed at 700000 of 2500000 bytes; trying again" in s for s in said), said
    server.no_range.add("/b")   # a server that ignores Range sends the whole file: the .part starts over
    (tmp_path / "b.part").write_bytes(b"x" * 1000)
    fetch(server.url + "/b", tmp_path / "b", sha(data), len(data))
    assert (tmp_path / "b").read_bytes() == data


def test_fetch_retries_a_chunked_download_cut_mid_chunk(server, tmp_path):
    """A chunked response (no Content-Length) cut in the middle of its chunk raises http.client.IncompleteRead, which
    is neither an OSError nor a URLError: it is retried, and resumed, like any other dropped connection (the release
    gate's finding: it ended the install as "an internal error (a bug)", exit 3, with no retry)."""
    data = os.urandom(3_000_000)
    server.files["/c"] = data
    server.chunked["/c"] = 2_000_000   # what came before the cut is in the .part
    said = []
    fetch(server.url + "/c", tmp_path / "c", sha(data), None, said)
    assert (tmp_path / "c").read_bytes() == data
    assert server.requests == [("/c", None), ("/c", "bytes=2000000-")]
    assert said[0] == "fetch c: ? MB" and any(s.startswith("fetch c: IncompleteRead") and s.endswith("trying again")
                                              for s in said), said


@pytest.mark.parametrize("cut", ["chunked", "short"])
def test_the_engines_weights_come_through_the_shared_downloader(server, tmp_path, monkeypatch, capsys, cut):
    """The review of the release gate's fixes (F-3): the lyrics aligner's weights (1.26 GB, now downloaded on the
    installed app) and ADTOF's had a downloader of their own, which took a body cut short of its Content-Length for
    the file (then refused it as a wrong SHA-256, which reads as tampering), let a chunked one cut mid-chunk end as
    IncompleteRead, and resumed nothing. Both now go through runtime.download_part: retried, resumed with a Range
    request, a cut .part resumed by the next call too, and their lines on stderr."""
    import dataclasses

    from songcharter.engines import adtof as AD
    from songcharter.engines import lyrics as E
    monkeypatch.setattr(R, "RETRY_PAUSE_S", 0.0, raising=False)   # (raising=False: the test also runs on older code)
    data = os.urandom(3_000_000)
    server.files["/w.pth"] = data
    cut_at = 2_000_000
    models = tmp_path / "models"

    def cut_once():
        server.requests.clear()
        (server.chunked if cut == "chunked" else server.drop)["/w.pth"] = cut_at

    method = dataclasses.replace(E.METHODS[E.DEFAULT_METHOD], url=server.url + "/w.pth", sha256=sha(data),
                                 bytes=len(data))
    cut_once()
    path = E.weights_path(method, models)
    assert path.read_bytes() == data and not path.with_name(path.name + ".part").exists()
    assert server.requests == [("/w.pth", None), ("/w.pth", f"bytes={cut_at}-")]
    err = capsys.readouterr().err
    assert f"fetch {method.file}: resuming at {cut_at // MB} of 3 MB" in err and "trying again" in err
    assert err.splitlines()[-1] == f"fetch {method.file}: done, 3 MB"   # M5-08: the lyrics' first use ends with it
    path.unlink()   # a .part a failed run left: the next song with lyrics resumes it
    path.with_name(path.name + ".part").write_bytes(data[:1_000_000])
    server.requests.clear()
    assert E.weights_path(method, models).read_bytes() == data
    assert server.requests == [("/w.pth", "bytes=1000000-")]
    monkeypatch.setattr(AD, "WEIGHTS", AD.Weights(server.url + "/w.pth", sha(data), "w.pth"))
    cut_once()
    capsys.readouterr()
    assert AD.weights_path(models).read_bytes() == data
    assert server.requests == [("/w.pth", None), ("/w.pth", f"bytes={cut_at}-")]
    assert capsys.readouterr().err.splitlines()[-1] == "fetch w.pth: done, 3 MB"   # M5-08: ADTOF's too
    server.files.clear()   # a 404: no file, and the lyrics say why, as a failed download
    with pytest.raises(E.Unavailable, match="could not be downloaded from .*HTTP 404"):
        E.weights_path(dataclasses.replace(method, file="other.pth"), models)


def test_download_part_ends_with_a_done_line(server, tmp_path):
    """M5-08: every download through download_part ends with `fetch <name>: done, <N> MB` (the install's ADTOF
    weights ended with no line at all), a resumed one and a .part already whole too; fetch says it once, through
    download_part, not a second time after its checks."""
    data = os.urandom(3_000_000)
    server.files["/w"] = data
    said = []
    part = R.download_part(server.url + "/w", tmp_path / "w.pth.part", say=said.append, pause=lambda s: None)
    assert part.read_bytes() == data and said == ["fetch w.pth: 3 MB", "fetch w.pth: done, 3 MB"]
    said.clear()
    part.write_bytes(data[:1_000_000])   # resumed
    R.download_part(server.url + "/w", part, name="the drums' weights", say=said.append, pause=lambda s: None)
    assert said == ["fetch the drums' weights: resuming at 1 of 3 MB", "fetch the drums' weights: done, 3 MB"]
    said.clear()
    requests = len(server.requests)
    R.download_part(server.url + "/w", part, len(data), say=said.append)   # whole already: no request
    assert said == ["fetch w.pth: done, 3 MB"] and len(server.requests) == requests
    said.clear()
    fetch(server.url + "/w", tmp_path / "f.bin", sha(data), len(data), said)
    assert said == ["fetch f.bin: 3 MB", "fetch f.bin: done, 3 MB"]


def test_fetch_prints_a_line_every_50_mb(server, tmp_path):
    data = bytes(120 * MB)
    server.files["/big"] = data
    said = []
    fetch(server.url + "/big", tmp_path / "big", sha(data), len(data), said)
    assert said[0] == "fetch big: 120 MB" and said[-1] == "fetch big: done, 120 MB"
    progress = said[1:-1]
    assert [s.split(",")[0] for s in progress] == ["fetch big: 50 of 120 MB", "fetch big: 100 of 120 MB"]
    assert all(s.endswith(" MB/s") for s in progress), progress


@pytest.mark.parametrize("every", [3 * MB, 300_000])
def test_a_line_that_drops_every_few_mb_still_brings_the_file_in_one_go(server, tmp_path, every):
    """Order 9: four tries in all, whatever they brought, gave up on a 57 MB file at 12 MB when the line dropped every
    3 MB. Tries are counted only while nothing new comes, so the drops cost no try, and no pause."""
    data = os.urandom(7 * every + 1000)
    server.files["/f"] = data
    server.every["/f"] = every
    pauses = []
    R.fetch(server.url + "/f", tmp_path / "f", sha(data), len(data), say=lambda s: None, pause=pauses.append)
    assert (tmp_path / "f").read_bytes() == data
    assert [r for _, r in server.requests] == [None] + [f"bytes={every * i}-" for i in range(1, 8)]
    assert pauses == [0.0] * 7


def test_a_line_that_brings_nothing_new_ends_after_four_tries(server, tmp_path):
    """A server that ignores Range and drops at the same place never gets further, and one that adds a trickle under
    KEPT_BYTES a try hardly does: both end, with the words that say to try again, and with today's pauses."""
    data = os.urandom(3 * MB)
    server.files["/f"], server.every["/f"] = data, MB
    server.no_range.add("/f")
    pauses = []
    with pytest.raises(R.StepFailed, match=r"\(4 tries\): the connection closed at 1000000 of 3000000 bytes") as e:
        R.fetch(server.url + "/f", tmp_path / "f", sha(data), len(data), say=lambda s: None, pause=pauses.append)
    assert not isinstance(e.value, R.Gone) and len(server.requests) == 5   # the first brought 1 MB: not counted
    assert pauses == [0.0, 2.0, 4.0, 6.0]
    server.requests.clear()
    server.files["/slow"], server.every["/slow"] = data, 1000
    with pytest.raises(R.StepFailed, match=r"\(4 tries\)"):
        fetch(server.url + "/slow", tmp_path / "slow", sha(data), len(data))
    assert len(server.requests) == 4


def test_a_wrong_file_is_downloaded_once_more_and_never_installed(server, tmp_path):
    """Whichever address it came from: a second, clean download, then the next address, then Gone. A .part another file
    began is the case the second download is for."""
    data, other = b"the real bytes", b"other bytes!!!"
    server.files.update({"/bad": other, "/worse": b"short", "/good": data})
    said = []
    with pytest.raises(R.Gone) as e:
        fetch([server.url + "/bad", server.url + "/worse"], tmp_path / "f", sha(data), len(data), said)
    assert str(e.value) == R.GONE and list(tmp_path.iterdir()) == []   # neither the file nor its .part
    assert [p for p, _ in server.requests] == ["/bad", "/bad", "/worse", "/worse"]
    assert any(f"SHA-256 {sha(other)}, not the pinned {sha(data)}" in s for s in said), said
    assert any("the file has 5 bytes, not the pinned 14" in s for s in said), said
    fetch([server.url + "/bad", server.url + "/good"], tmp_path / "f", sha(data), len(data))
    assert (tmp_path / "f").read_bytes() == data
    server.requests.clear()
    (tmp_path / "g.part").write_bytes(b"the start of an")   # one byte too long, then another file's start
    fetch(server.url + "/good", tmp_path / "g", sha(data), len(data))
    (tmp_path / "h.part").write_bytes(b"xxxx")
    fetch(server.url + "/good", tmp_path / "h", sha(data), len(data))
    assert (tmp_path / "g").read_bytes() == (tmp_path / "h").read_bytes() == data
    assert [r for _, r in server.requests] == [None, "bytes=4-", None]


@pytest.mark.parametrize("cut", ["chunked", "short"])   # one ends in an error, the other as if it were the end
def test_a_longer_file_over_a_line_that_drops_past_the_pinned_size_ends(server, tmp_path, cut):
    """The .part went over the pinned size before the line dropped, was deleted and began again, for ever: the bytes it
    brought counted as progress. It is another file: twice from the start, then the next address, then Gone."""
    data = os.urandom(3 * MB)
    server.files.update({"/long": data, "/good": data[:2 * MB]})
    if cut == "chunked":
        server.chunked = type("Always", (dict,), {"pop": dict.get})({"/long": 2_500_000})
    else:
        server.every["/long"] = 2_500_000

    def pause(seconds):
        assert len(server.requests) < 20, "it goes on for ever"

    said = []
    with pytest.raises(R.Gone):
        R.fetch(server.url + "/long", tmp_path / "f", sha(data[:2 * MB]), 2 * MB, say=said.append, pause=pause)
    assert server.requests == [("/long", None)] * 2 and list(tmp_path.iterdir()) == []
    assert any("the file has more than 2000000 bytes, not the pinned 2000000" in s for s in said), said
    R.fetch([server.url + "/long", server.url + "/good"], tmp_path / "f", sha(data[:2 * MB]), 2 * MB, say=said.append,
            pause=pause)
    assert (tmp_path / "f").read_bytes() == data[:2 * MB]


@pytest.mark.parametrize("code", R.GONE_CODES)
def test_a_file_that_is_gone_from_every_address_ends_at_once(server, tmp_path, code):
    server.status.update({"/a": code, "/b": 404})
    with pytest.raises(R.Gone):
        fetch([server.url + "/a", server.url + "/b"], tmp_path / "m", None)
    assert [p for p, _ in server.requests] == ["/a", "/b"]   # neither is asked again


def test_a_first_address_that_is_gone_and_a_second_that_works(server, tmp_path):
    """The download goes on, from where the first address left the .part when it broke off."""
    data = os.urandom(3 * MB)
    server.files["/b"] = data
    said = []
    fetch([server.url + "/a", server.url + "/b"], tmp_path / "f", sha(data), len(data), said)
    assert (tmp_path / "f").read_bytes() == data
    assert any(s.endswith("/a: HTTP 404 Not Found") for s in said) and "fetch f: trying the next address" in said
    server.files["/a"], server.drop["/a"] = data, MB   # 1 MB, then nothing but 503

    def pause(seconds):
        server.status["/a"] = 503

    server.requests.clear()
    R.fetch([server.url + "/a", server.url + "/b"], tmp_path / "g", sha(data), len(data), say=said.append, pause=pause)
    assert (tmp_path / "g").read_bytes() == data and server.requests[-1] == ("/b", "bytes=1000000-")


def test_a_failure_that_may_pass_keeps_the_words_to_try_again(server, tmp_path):
    """503, 429, no server: today's four tries and StepFailed, not Gone, also when another address is gone for good."""
    for code in (503, 429):
        server.status["/f"] = code
        server.requests.clear()
        with pytest.raises(R.StepFailed, match=rf"could not download .*/f \(4 tries\): HTTP {code}") as e:
            fetch([server.url + "/f", server.url + "/missing"], tmp_path / "f", None)
        assert not isinstance(e.value, R.Gone) and len(server.requests) == 5
    with pytest.raises(R.StepFailed, match=r"could not download .* \(4 tries\)") as e:
        fetch("http://127.0.0.1:9/nothing-listens", tmp_path / "n", None)
    assert not isinstance(e.value, R.Gone)
    server.status["/f"] = 400   # a refusal that says nothing of the file: at once, and not Gone
    server.requests.clear()
    with pytest.raises(R.StepFailed, match="HTTP 400") as e:
        fetch(server.url + "/f", tmp_path / "f", None)
    assert not isinstance(e.value, R.Gone) and len(server.requests) == 1


@pytest.mark.parametrize("code, gone", [(404, True), (503, False)])
def test_the_last_line_says_whether_to_run_it_again(server, tmp_path, app, monkeypatch, capsys, code, gone):
    """main()'s line for a file no address has: a newer version, with the releases page, and never "Run the same command
    again"; for a 503, today's."""
    server.status["/node.tar.gz"] = code
    monkeypatch.setattr(R, "NODE_URLS", (server.url + "/node.tar.gz",))
    monkeypatch.setattr(R, "RETRY_PAUSE_S", 0.0)
    failure = tmp_path / "failure"
    monkeypatch.setenv("SONGCHARTER_FAILURE", str(failure))
    assert R.main(["setup", "--home", str(tmp_path / "h"), "--app", str(app), "--lane", "cpu"]) == 2
    line = capsys.readouterr().err.strip().splitlines()[-1]
    assert failure.read_text(encoding="utf-8") == line + "\n"
    if gone:
        assert line == ("songcharter: node failed: this version of songcharter can no longer be installed, because a "
                        "file it needs was removed or changed by its publisher. Look for a newer version at "
                        "https://github.com/neb882/song-charting/releases")
    else:
        assert line.endswith("(4 tries): HTTP 503 Service Unavailable. Run the same command again to continue.")


def test_fetch_refuses_to_download_offline(server, tmp_path, monkeypatch):
    data = b"model"
    server.files["/m"] = data
    monkeypatch.setenv("SONGCHARTER_OFFLINE", "1")
    with pytest.raises(R.StepFailed, match="SONGCHARTER_OFFLINE=1 forbids downloading it"):
        fetch(server.url + "/m", tmp_path / "m", sha(data))
    assert server.requests == []
    (tmp_path / "m").write_bytes(data)   # one already there and right is fine offline
    assert fetch(server.url + "/m", tmp_path / "m", sha(data)) == tmp_path / "m" and server.requests == []


# ------------------------------------------------------------------------------------------------ the engine list

def make_tree(root: Path, files: dict[str, bytes]) -> dict[str, tuple[str, int]]:
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    return {rel: (sha(data), len(data)) for rel, data in files.items()}


def listing(entries: dict[str, tuple[str, int]]) -> str:
    return "# autochart <commit>: <sha256>  <size>  <path>\n" + "".join(
        f"{s}  {n}  {rel}\n" for rel, (s, n) in sorted(entries.items()))


def test_the_engine_list_check_refuses_a_changed_a_missing_and_an_extra_file(tmp_path):
    root = tmp_path / "src"
    files = {"engine/bin/autochart-engine.cjs": b"engine", "engine/catalog.json": b"{}", "a name with spaces.md": b"x"}
    expected = make_tree(root, files)
    (tmp_path / "list").write_text(listing(expected), encoding="utf-8")
    assert R.read_list(tmp_path / "list") == expected
    assert R.check_tree(root, expected) == []
    (root / "engine" / "catalog.json").write_bytes(b"[]")            # same size, other bytes
    (root / "a name with spaces.md").write_bytes(b"xy")              # another size
    (root / "engine" / "bin" / "autochart-engine.cjs").unlink()      # missing
    (root / "engine" / "extra.js").write_bytes(b"")                  # extra
    (root / "link").symlink_to(root / "engine")                      # a symlink is extra too
    assert R.check_tree(root, expected) == [
        "missing: engine/bin/autochart-engine.cjs", "changed: engine/catalog.json (another SHA-256)",
        "changed: a name with spaces.md (2 bytes, not 1)", "extra: engine/extra.js", "extra: link"]


def zip_of(files: dict[str, bytes], top: str = "autochart-" + R.AUTOCHART_COMMIT) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(top + "/", b"")
        for rel, data in files.items():
            z.writestr(f"{top}/{rel}", data)
    return buf.getvalue()


def test_extract_zip_drops_the_top_folder_and_refuses_unsafe_paths(tmp_path):
    (tmp_path / "ok.zip").write_bytes(zip_of({"engine/x.js": b"x", "README.md": b"r"}))
    R.extract_zip(tmp_path / "ok.zip", tmp_path / "out")
    assert (tmp_path / "out" / "engine" / "x.js").read_bytes() == b"x" and (tmp_path / "out" / "README.md").is_file()
    (tmp_path / "bad.zip").write_bytes(zip_of({"../../evil": b"!"}))
    with pytest.raises(R.StepFailed, match="unsafe path"):
        R.extract_zip(tmp_path / "bad.zip", tmp_path / "bad")
    assert not (tmp_path / "evil").exists()


# ------------------------------------------------------------------------------------------------ the steps

@pytest.fixture
def app(tmp_path):
    """An app folder (the release tarball's) with the files the steps copy, and a Setup on the cpu lane whose
    subprocess runs are recorded."""
    a = tmp_path / "app"
    for rel, data in {"tools/scan-chart/scan.cjs": b"scan", "tools/scan-chart/package.json": b"{}",
                      "tools/scan-chart/package-lock.json": b"{\"lock\": 1}",
                      "eval/tools/autochart/ac_headless.cjs": b"driver", "eval/tools/autochart/package.json": b"{}",
                      "eval/tools/autochart/package-lock.json": b"{\"lock\": 2}"}.items():
        (a / rel).parent.mkdir(parents=True, exist_ok=True)
        (a / rel).write_bytes(data)
    return a


def setup_for(tmp_path, app, lane="cpu", runs=None, download=True):
    def run(cmd, **kw):
        runs.append([str(c) for c in cmd])
        if "ci" in cmd:   # npm ci: the folder's node_modules
            nm = Path(kw["cwd"]) / "node_modules"
            for pkg in ("scan-chart", "onnxruntime-node"):
                (nm / pkg).mkdir(parents=True, exist_ok=True)
                (nm / pkg / "package.json").write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    return R.Setup(tmp_path / "home", app, lane, "test", download=download, say=lambda s: None,
                   run=run if runs is not None else subprocess.run)


def node_tarball(version: str) -> bytes:
    """A stand-in for nodejs.org's tarball: bin/node, a script that prints its version, and the npm symlink."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        script = f"#!/bin/sh\necho v{version}\n".encode()
        info = tarfile.TarInfo(f"node-v{R.NODE_VERSION}-linux-x64/bin/node")
        info.size, info.mode = len(script), 0o755
        t.addfile(info, io.BytesIO(script))
        link = tarfile.TarInfo(f"node-v{R.NODE_VERSION}-linux-x64/bin/npm")
        link.type, link.linkname = tarfile.SYMTYPE, "../lib/node_modules/npm/bin/npm-cli.js"
        t.addfile(link)
    return buf.getvalue()


def test_step_node_installs_and_verifies(server, tmp_path, app, monkeypatch):
    data = node_tarball(R.NODE_VERSION)
    server.files["/node.tar.gz"] = data
    monkeypatch.setattr(R, "NODE_URLS", (server.url + "/node.tar.gz",))
    monkeypatch.setattr(R, "NODE_SHA256", sha(data))
    monkeypatch.setattr(R, "NODE_SIZE", len(data))
    s = setup_for(tmp_path, app)
    R.step_node(s)
    assert subprocess.run([str(s.node), "--version"], capture_output=True, text=True).stdout.strip() == "v24.19.0"
    assert (s.runtime / "node" / "bin" / "npm").is_symlink() and not (s.runtime / "node.part").exists()
    assert list(s.downloads.iterdir()) == []   # the tarball goes once it is unpacked
    R.step_node(s)   # there and right: no download
    assert len(server.requests) == 1
    data = node_tarball("23.0.0")   # a tarball whose node prints another version is refused
    server.files["/node.tar.gz"] = data
    monkeypatch.setattr(R, "NODE_SHA256", sha(data))
    monkeypatch.setattr(R, "NODE_SIZE", len(data))
    R._rmtree(s.runtime / "node")
    with pytest.raises(R.StepFailed, match="printed 'v23.0.0', not v24.19.0"):
        R.step_node(s)


def test_the_hubs_downloads_have_our_lines_and_no_bars_or_warnings(tmp_path, monkeypatch):
    """M5-08, the install's hub downloads (htdemucs_6s and allin1's eight folds), through the pipeline's own loaders
    against a stand-in hf_hub_download that logs the hub server's "unauthenticated requests" warning as the hub does
    (huggingface_hub.utils._http, at warning level): each file downloaded gets `fetch <a name a person reads>: <N> MB`
    and `fetch <name>: done, <N> MB`; the hub's progress bars are off and its logger at ERROR while it runs, so the
    warning is not shown, and the logger is back as it was afterwards; a file the cache has says nothing (the
    reinstall's check: no fetch line), also in `check`; an error still ends as StepFailed."""
    import logging
    import types

    import huggingface_hub
    from huggingface_hub.errors import LocalEntryNotFoundError

    from songcharter import separate
    from songcharter.engines import adtof, sections
    for key in ("HF_HOME", "HF_HUB_DISABLE_SYMLINKS_WARNING", "HF_HUB_DISABLE_PROGRESS_BARS"):
        monkeypatch.delenv(key, raising=False)   # restored after the test: the step sets them in os.environ
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    spec = separate.MODELS["htdemucs_6s"]
    pinned = {**spec.files, **dict(sections.ALLIN1_FOLDS[f] for f in sections.ALLIN1_MODELS["harmonix-all"])}
    sizes = {name: (i + 1) * 3 * MB for i, name in enumerate(pinned)}
    monkeypatch.setattr(separate, "_sha256", lambda path: pinned[Path(path).name])   # the stand-in's files are sparse
    monkeypatch.setattr(sections, "_sha256", lambda path: pinned[Path(path).name])
    monkeypatch.setattr(R, "file_sha256", lambda path: pinned[Path(path).name])
    monkeypatch.setattr(adtof, "weights_path", lambda models=None, download=None: tmp_path / "adtof.pth")
    hub, calls, fail = tmp_path / "hub", [], []
    hub_logger = logging.getLogger("huggingface_hub")

    def hf_hub_download(repo_id, filename, *, revision, cache_dir, local_files_only, dry_run=False):
        path = hub / repo_id / filename
        if local_files_only and not path.exists():
            raise LocalEntryNotFoundError(f"{filename} is not in the cache")
        if dry_run:
            return types.SimpleNamespace(file_size=sizes[filename], will_download=not path.exists())
        calls.append((os.environ.get("HF_HUB_DISABLE_PROGRESS_BARS"), hub_logger.getEffectiveLevel()))
        logging.getLogger("huggingface_hub.utils._http").warning(
            "Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN ...")
        if fail and not path.exists():
            raise OSError(fail[0])
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as f:
                f.truncate(sizes[filename])
        return str(path)

    class Keep(logging.Handler):
        def emit(self, record):
            shown.append(record.getMessage())

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hf_hub_download)
    shown, keep, original, level = [], Keep(), hub_logger.level, logging.WARNING
    hub_logger.addHandler(keep)
    hub_logger.setLevel(level)   # the hub's default: its warnings shown, as on the install's first run
    try:
        said = []
        s = R.Setup(tmp_path / "home", tmp_path / "app", "cpu", "test", say=said.append)
        R.step_pipeline_models(s)
        names = [f"htdemucs_6s, file {i} of 2" for i in (1, 2)] + [f"allin1 fold {i} of 8" for i in range(1, 9)]
        assert said == [line for name, size in zip(names, sizes.values())
                        for line in (f"fetch {name}: {size // MB} MB", f"fetch {name}: done, {size // MB} MB")]
        assert "fetch allin1 fold 3 of 8: done, 15 MB" in said
        assert calls == [("1", logging.ERROR)] * 10 and shown == [] and hub_logger.level == level
        said.clear()
        R.step_pipeline_models(s)   # the reinstall: all in the cache, no line
        s.download = False
        R.step_pipeline_models(s)   # `check`: the same
        assert said == [] and shown == []
        (hub / spec.repo / "htdemucs_6s.yaml").rename(tmp_path / "aside")
        with pytest.raises(R.StepFailed, match="LocalEntryNotFoundError: htdemucs_6s.yaml is not in the cache"):
            R.step_pipeline_models(s)
        (tmp_path / "aside").rename(hub / spec.repo / "htdemucs_6s.yaml")
        (hub / sections.ALLIN1_REPO / sections.ALLIN1_FOLDS["harmonix-fold2"][0]).unlink()
        R.step_pipeline_models(s)   # a fold is what an install can do without
        assert said == ["allin1: 1 of its 8 folds are not to be had; songcharter uses the first one, which is here"]
        said.clear()
        s.download, fail[:] = True, ["HTTP 503 from the hub"]
        with pytest.raises(R.StepFailed, match="^OSError: HTTP 503 from the hub$"):
            R.step_pipeline_models(s)
        assert said == ["fetch allin1 fold 3 of 8: 15 MB"] and shown == [] and hub_logger.level == level
        hub_logger.warning("a warning of the hub's")   # outside the step its warnings are shown as before
        assert shown == ["a warning of the hub's"]
    finally:
        hub_logger.removeHandler(keep)
        hub_logger.setLevel(original)


@pytest.fixture
def hub(server, tmp_path, monkeypatch):
    """The hub's own client (huggingface_hub), asking `server` in place of the hub: `hub.answer(repository, file, code)`
    sets an answer. ADTOF's weights are a stand-in."""
    import functools

    import huggingface_hub

    from songcharter import separate
    from songcharter.engines import adtof, sections
    for key in ("HF_HOME", "HF_HUB_DISABLE_SYMLINKS_WARNING", "HF_HUB_DISABLE_PROGRESS_BARS"):
        monkeypatch.setenv(key, os.environ.get(key, ""))   # restored after the test: the step sets them
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(adtof, "weights_path", lambda models=None, download=None: tmp_path / "adtof.pth")
    monkeypatch.setattr("huggingface_hub.utils._http.time.sleep", lambda seconds: None)   # its own waits after a 5xx
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        functools.partial(huggingface_hub.hf_hub_download, endpoint=server.url))

    class Hub:
        separation = separate.MODELS[R.SEPARATION]

        @staticmethod
        def answer(repo, revision, file, code):
            server.status[f"/{repo}/resolve/{revision}/{file}"] = code

        def folds(self, code):
            for file, _ in sections.ALLIN1_FOLDS.values():
                self.answer(sections.ALLIN1_REPO, sections.ALLIN1_REVISION, file, code)

        def serve(self, repo, revision, file, data):
            server.files[f"/{repo}/resolve/{revision}/{file}"] = data

        def separation_is_there(self):
            monkeypatch.setattr(separate, "model_paths", lambda name, get: {})

        def folds_are_there(self):
            monkeypatch.setattr(R, "get_folds", lambda s, get: None)

        def has(self, file, data):
            """The separation's `file` is `data`, pinned, and answered as the hub answers for one it keeps in its Xet
            store; the path it is served at."""
            path = f"/{self.separation.repo}/resolve/{self.separation.revision}/{file}"
            server.files[path] = data
            server.heads[path] = {"X-Repo-Commit": self.separation.revision, "ETag": f'"{sha(data)}"',
                                  "Content-Length": str(len(data)), "X-Xet-Hash": sha(data),
                                  "X-Xet-Refresh-Route": server.url + "/xet"}
            monkeypatch.setitem(self.separation.files, file, sha(data))
            return path

    return Hub()


@pytest.mark.parametrize("code, gone", [(401, True), (403, True), (404, True), (410, True), (451, True), (500, False),
                                        (503, False)])
def test_a_model_the_hub_no_longer_has(server, hub, tmp_path, app, code, gone):
    """Order 9, through the hub's real client: some of its answers raise with the response, others as "check your
    connection" with the response in the cause. Gone for the first five, today's words for a hub that is down."""
    hub.answer(hub.separation.repo, hub.separation.revision, "htdemucs_6s.yaml", code)
    said = []
    s = R.Setup(tmp_path / "home", app, "cpu", "test", say=said.append)
    with pytest.raises(R.StepFailed) as e:
        R.step_pipeline_models(s)
    assert isinstance(e.value, R.Gone) == gone and server.requests, e.value
    if gone:
        assert said == [f"fetch htdemucs_6s, file 1 of 2: the model hub answered HTTP {code} for htdemucs_6s.yaml of "
                        f"{hub.separation.repo}"]


@pytest.mark.parametrize("every", [3 * MB, 300_000])
def test_the_hubs_files_come_over_a_line_that_drops_every_few_mb(server, hub, tmp_path, app, monkeypatch, every):
    """htdemucs_6s is 55 MB, from the hub alone. The hub's client by itself never brought it over such a line: hf_xet,
    which it takes for a big file, failed at the first cut, and its plain download writes 10 MiB at a time, so each try
    began at zero. Through the real client: one go, each try going on nearly from the cut; its settings then as before."""
    from huggingface_hub import constants
    monkeypatch.setattr(constants, "HF_HUB_DISABLE_XET", False)   # the client's own
    monkeypatch.setattr(constants, "DOWNLOAD_CHUNK_SIZE", 10 << 20)
    big = os.urandom(12 * MB)   # over the client's own 10 MiB
    hub.folds_are_there()
    hub.has("htdemucs_6s.yaml", b"bag")
    file = next(f for f in hub.separation.files if f != "htdemucs_6s.yaml")
    path = hub.has(file, big)
    server.every[path] = every
    s = R.Setup(tmp_path / "home", app, "cpu", "test", say=(said := []).append)
    R.step_pipeline_models(s)
    assert said[-2:] == ["fetch htdemucs_6s, file 2 of 2: 12 MB", "fetch htdemucs_6s, file 2 of 2: done, 12 MB"]
    starts = [int(r[6:-1]) for p, r in server.requests if p == path and r]
    assert starts and starts == sorted(set(starts))   # each further than the last
    steps = [b - a for a, b in zip([0, *starts], [*starts, len(big)])]
    assert max(steps) <= every and min(steps[:-1]) > every - R.HUB_CHUNK
    assert not any(p.startswith("/xet") for p, _ in server.requests)
    assert (constants.HF_HUB_DISABLE_XET, constants.DOWNLOAD_CHUNK_SIZE) == (False, 10 << 20)


def test_a_hub_download_that_fails_says_to_run_it_again(server, hub, tmp_path, app, monkeypatch, capsys):
    """The line's errors come out of the hub's client as its HTTP library's own, no OSErrors: they ended the install as
    a bug to report, with a traceback. A line that brings nothing, and a proxy that refuses, end as any failed step."""
    hub.folds_are_there()
    server.every[hub.has("htdemucs_6s.yaml", b"some bytes")] = 0
    monkeypatch.setattr(R, "STEPS", [("the pipeline's models", R.step_pipeline_models)])
    line = ["setup", "--home", str(tmp_path / "home"), "--app", str(app), "--lane", "cpu"]
    assert R.main(line) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err and err.splitlines()[-1].startswith("songcharter: the pipeline's models failed: "
                                                                      "RemoteProtocolError: ")
    assert err.endswith("Run the same command again to continue.\n")

    import huggingface_hub
    import httpx2

    def refused(*a, **kw):
        raise httpx2.ProxyError("403 Forbidden")

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", refused)
    assert R.main(line) == 2
    assert capsys.readouterr().err == ("songcharter: the pipeline's models failed: ProxyError: 403 Forbidden. Run the "
                                       "same command again to continue.\n")


def test_folds_that_are_gone_are_a_warning_and_the_install_goes_on(server, hub, tmp_path, app, monkeypatch):
    """allin1's folds gone from the hub: the step passes, with a warning that names what the person loses, which goes
    into runtime.json, doctor.json's notes and so install.sh's closing summary. A hub that is down still fails it."""
    from songcharter import device
    hub.separation_is_there()
    hub.folds(503)
    s = setup_for(tmp_path, app)
    said = []
    s.say = said.append
    with pytest.raises(R.StepFailed) as e:
        R.step_pipeline_models(s)
    assert not isinstance(e.value, R.Gone) and s.warnings == []
    hub.folds(404)
    monkeypatch.setattr(device, "report", lambda full, models: {"ok": True, "problems": [], "notes": ["another note"]})
    from songcharter import launch
    monkeypatch.setattr(launch, "environment", lambda runtime: {})
    assert R.setup(s, [("the pipeline's models", R.step_pipeline_models)]) == 0
    assert s.warnings == [R.SECTIONS_LOST] and f"warning: {R.SECTIONS_LOST}" in said
    assert "names of the sections you see while playing will be rough guesses" in R.SECTIONS_LOST
    assert json.loads(R.runtime_file(s.home).read_text(encoding="utf-8"))["warnings"] == [R.SECTIONS_LOST]
    doctor = json.loads((s.home / "doctor.json").read_text(encoding="utf-8"))
    assert doctor["ok"] is True and doctor["notes"] == ["another note", R.SECTIONS_LOST]


def test_a_wrong_file_from_the_hub_is_downloaded_once_more(tmp_path):
    import types
    key, path, calls = ("someone/model", "m.pth"), tmp_path / "m.pth", []

    def hub_of(*answers):
        answers = list(answers)

        def get(repo_id, filename, dry_run=False, force_download=False):
            if dry_run:
                return types.SimpleNamespace(file_size=4, will_download=True)
            calls.append(force_download)
            path.write_bytes(answers.pop(0))
            return str(path)
        return get

    pins, said = {key: sha(b"good")}, []
    assert R.said_downloads(hub_of(b"evil", b"good"), {}, said.append, pins)(*key) == str(path)
    assert calls == [False, True] and path.read_bytes() == b"good" and said[-1] == "fetch m.pth: done, 0 MB"
    with pytest.raises(R.Gone):
        R.said_downloads(hub_of(b"evil", b"evil"), {}, said.append, pins)(*key)
    assert not path.exists()   # a rerun does not take it for the file

    def dropped(*a, get=hub_of(b"evil"), **kw):
        if kw.get("force_download"):
            raise OSError("the line dropped")
        return get(*a, **kw)

    with pytest.raises(OSError, match="the line dropped"):
        R.said_downloads(dropped, {}, said.append, pins)(*key)
    assert not path.exists()   # nor when the second download never came


def test_a_damaged_model_is_deleted_and_downloaded_once_more(server, hub, tmp_path, app, monkeypatch):
    """Through the hub's real client and its cache's own layout. Before, every paste ended with "delete it and run
    again", with a path in a hidden folder. Only checking, or offline, nothing is deleted."""
    from huggingface_hub import hf_hub_download
    repo, rev, file, good = "someone/model", "a" * 40, "m.pth", b"good" * 1000
    cache = tmp_path / "hub"
    hub.serve(repo, rev, file, good)

    def get(local=False, said=None):
        import functools
        client = functools.partial(hf_hub_download, cache_dir=str(cache), local_files_only=local)
        return R.said_downloads(client, {}, (said if said is not None else []).append, {(repo, file): sha(good)},
                                local)(repo, file, revision=rev)

    path = Path(get())
    assert path.read_bytes() == good and path.is_symlink()
    n = len(server.requests)
    assert Path(get()) == path and len(server.requests) == n   # a good one: no request
    path.resolve().write_bytes(good[:999])
    assert Path(get(local=True)).read_bytes() == good[:999] and len(server.requests) == n
    said = []
    assert Path(get(said=said)) == path and path.read_bytes() == good
    assert said[0] == "fetch m.pth: the file on this PC is damaged; downloading it again"
    assert sum(r == (f"/{repo}/resolve/{rev}/{file}", None) for r in server.requests[n:]) >= 1


def test_bad_models_names_what_is_missing_or_damaged(tmp_path, app, monkeypatch):
    """doctor's look at an install's models: by name, with no download; allin1's folds the install went without (said
    in runtime.json) do not count, a damaged one does."""
    from songcharter import separate
    from songcharter.engines import adtof, sections
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("SONGCHARTER_MODELS", raising=False)
    s = setup_for(tmp_path, app)
    catalog = {"components": [{"id": R.MODELS_COMPONENT, "files": [
        {"path": "g.onnx", "size": 3, "sha256": sha(b"onn"), "source": "hub"}]}]}
    make_tree(s.autochart, {"src/engine/catalog.json": json.dumps(catalog).encode(), "models/g.onnx": b"onn"})
    pins = {("a/sep", "s.th"): sha(b"sep"), **{(sections.ALLIN1_REPO, f): sha(f.encode())
                                               for f, _ in sections.ALLIN1_FOLDS.values()}}
    spec = type("Spec", (), {"repo": "a/sep", "revision": "b" * 40})
    monkeypatch.setitem(separate.MODELS, R.SEPARATION, spec)
    monkeypatch.setattr(R, "hub_pins", lambda: pins)
    monkeypatch.setattr(R, "hub_labels", lambda: {key: key[1] for key in pins})
    monkeypatch.setattr(adtof, "WEIGHTS", adtof.Weights("https://example.invalid/w", sha(b"adt"), "w.pth", 3))

    def cached(repo, file):
        rev = spec.revision if repo == "a/sep" else sections.ALLIN1_REVISION
        return R.hf_home() / "hub" / ("models--" + repo.replace("/", "--")) / "snapshots" / rev / file

    folds = [f for f, _ in sections.ALLIN1_FOLDS.values()]
    everything = {cached("a/sep", "s.th"): b"sep", adtof.models_dir() / "adtof" / "w.pth": b"adt",
                  **{cached(sections.ALLIN1_REPO, f): f.encode() for f in folds}}
    for path, data in everything.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def runtime(**over):
        R._write_json(R.runtime_file(s.home), {"app": str(app), "lane": "cpu", **over})

    runtime()
    assert R.bad_models(s.home) == []
    cached(sections.ALLIN1_REPO, folds[3]).unlink()   # only a model asked for by name reads it
    assert R.bad_models(s.home) == []
    cached(sections.ALLIN1_REPO, folds[4]).write_bytes(b"x")
    cached(sections.ALLIN1_REPO, folds[0]).unlink()   # the one charts use
    assert R.bad_models(s.home) == [folds[0], folds[4]]
    runtime(warnings=[R.SECTIONS_LOST])
    assert R.bad_models(s.home) == [folds[4]]
    (s.autochart / "models" / "g.onnx").write_bytes(b"on")
    cached("a/sep", "s.th").write_bytes(b"SEP")
    (adtof.models_dir() / "adtof" / "w.pth").unlink()
    assert R.bad_models(s.home) == ["the guitar and bass model's g.onnx", "s.th", folds[4], "the drum model"]


def test_every_npm_package_comes_from_the_registry_with_its_checksum():
    """scan-chart 8.0.1 took a package from a git repository; when that was deleted (November 2026), `npm ci`, and with it
    every new install of v0.5.0, failed. npm's registry keeps a published version, a git host does not."""
    root = Path(__file__).resolve().parents[1]
    for folder in ("tools/scan-chart", "eval/tools/autochart"):
        lock = json.loads((root / folder / "package-lock.json").read_text(encoding="utf-8"))
        packages = {name: p for name, p in lock["packages"].items() if name}
        assert packages
        for name, p in packages.items():
            assert p.get("resolved", "").startswith("https://registry.npmjs.org/"), (folder, name, p.get("resolved"))
            assert p.get("integrity"), (folder, name)
            for spec in {**p.get("dependencies", {}), **p.get("optionalDependencies", {})}.values():
                assert "git" not in spec and "://" not in spec, (folder, name, spec)


def test_npm_ci_runs_once_per_lock(tmp_path, app):
    runs = []
    s = setup_for(tmp_path, app, runs=runs)
    R.step_scan_chart(s)
    folder = s.runtime / "scan-chart"
    assert (folder / "scan.cjs").read_bytes() == b"scan" and len(runs) == 1
    assert runs[0][2:] == ["ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"]
    R.step_scan_chart(s)
    assert len(runs) == 1   # its stamp says it was done for this lock
    (app / "tools" / "scan-chart" / "package-lock.json").write_bytes(b"{\"lock\": 3}")
    R.step_scan_chart(s)
    assert len(runs) == 2 and (folder / "package-lock.json").read_bytes() == b"{\"lock\": 3}"
    s.download = False   # `check` with a stand-in that would run npm: refused instead
    (folder / R.STAMP).unlink()
    with pytest.raises(R.StepFailed, match="scan-chart's packages is missing"):
        R.step_scan_chart(s)
    (app / "tools" / "scan-chart" / "scan.cjs").write_bytes(b"scan 2")   # nor does it copy the app's files
    with pytest.raises(R.StepFailed, match="scan.cjs is not the app's"):
        R.step_scan_chart(s)
    assert len(runs) == 2 and (folder / "scan.cjs").read_bytes() == b"scan"


def tree(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_an_npm_ci_that_fails_leaves_the_older_packages_working(tmp_path, app):
    """npm ci deletes node_modules before it downloads, so a lost line in an update took the final check away. It runs in
    a folder beside, with only the package files; the older scan-chart stays whole, its own scan.cjs included."""
    s = setup_for(tmp_path, app, runs=[])
    R.step_scan_chart(s)
    folder, npm = s.runtime / "scan-chart", s.run
    before = tree(folder)
    for file, data in (("package-lock.json", b"{\"lock\": 3}"), ("scan.cjs", b"scan 2")):
        (app / "tools" / "scan-chart" / file).write_bytes(data)

    def fails(cmd, **kw):
        cwd = Path(kw["cwd"])
        assert cwd == folder.with_name("scan-chart.npm")
        assert sorted(p.name for p in cwd.iterdir()) == ["package-lock.json", "package.json"]
        (cwd / "node_modules" / "half").mkdir(parents=True)
        return subprocess.CompletedProcess(cmd, 1, "", "")

    s.run = fails
    with pytest.raises(R.StepFailed, match="npm ci for scan-chart's packages exited 1"):
        R.step_scan_chart(s)
    assert tree(folder) == before
    s.run = npm
    R.step_scan_chart(s)
    assert (folder / "scan.cjs").read_bytes() == b"scan 2" and (folder / R.STAMP).is_file()
    assert not (folder / "node_modules" / "half").exists() and not folder.with_name("scan-chart.npm").exists()


@pytest.mark.parametrize("at", range(6))
def test_a_stop_anywhere_in_the_swap_is_repaired_by_the_next_run(tmp_path, app, monkeypatch, at):
    """The step stopped just before each of its changes to the disk once npm is done: the next run ends in the new
    packages, whole."""
    class Stop(BaseException):
        pass

    s = setup_for(tmp_path, app, runs=[])
    R.step_scan_chart(s)
    (app / "tools" / "scan-chart" / "package-lock.json").write_bytes(b"{\"lock\": 3}")
    left, npm = [None], s.run

    def run(cmd, **kw):
        out = npm(cmd, **kw)
        left[0] = at
        return out

    def counted(real):
        def call(*a, **kw):
            if left[0] is not None:
                if left[0] == 0:
                    raise Stop()
                left[0] -= 1
            return real(*a, **kw)
        return call

    with monkeypatch.context() as m:
        s.run = run
        m.setattr(R.os, "replace", counted(os.replace))
        m.setattr(R, "_rmtree", counted(R._rmtree))
        m.setattr(Path, "unlink", counted(Path.unlink))
        m.setattr(Path, "write_text", counted(Path.write_text))
        with pytest.raises(Stop):
            R.step_scan_chart(s)
    s.run, folder = npm, s.runtime / "scan-chart"
    R.step_scan_chart(s)
    assert (folder / R.STAMP).read_text(encoding="utf-8") == R._stamp(app / "tools" / "scan-chart")
    assert (folder / "node_modules" / "scan-chart" / "package.json").is_file()
    assert (folder / "package-lock.json").read_bytes() == b"{\"lock\": 3}"
    assert not folder.with_name("scan-chart.npm").exists()


def test_step_autochart_checks_every_file_of_the_archive(server, tmp_path, app, monkeypatch):
    files = {"engine/bin/autochart-engine.cjs": b"engine", "engine/catalog.json": b"{}"}
    expected = {rel: (sha(d), len(d)) for rel, d in files.items()}
    (app / "packaging" / "autochart").mkdir(parents=True)
    (app / R.ENGINE_LIST).write_text(listing(expected), encoding="utf-8")
    server.files["/ac.zip"] = zip_of({**files, "engine/catalog.json": b"[]"})   # one file changed
    monkeypatch.setenv("SONGCHARTER_AUTOCHART_URL", server.url + "/ac.zip")
    runs = []
    s = setup_for(tmp_path, app, runs=runs)
    said = []
    s.say = said.append
    with pytest.raises(R.Gone):
        R.step_autochart(s)
    assert any("it differs from" in x and "1 files, changed: engine/catalog.json" in x for x in said), said
    assert not (s.autochart / "src").exists() and not (s.autochart / "src.part").exists() and runs == []
    server.files["/ac.zip"] = zip_of(files)
    R.step_autochart(s)
    assert R.check_tree(s.autochart / "src", expected) == [] and not (s.autochart / "src.part").exists()
    assert (s.autochart / "ac_headless.cjs").read_bytes() == b"driver" and len(runs) == 1   # npm ci
    assert list(s.downloads.iterdir()) == []
    R.step_autochart(s)
    assert len(server.requests) == 3 and len(runs) == 1   # verified, nothing fetched or run again


def test_a_corrupt_archive_is_downloaded_again(server, tmp_path, app, monkeypatch):
    """The archive has no hash to check it by, so its files are its check, at each address: one that is not a whole zip
    (here, its first bytes only) is downloaded once more, then the next address is asked. A .part or an archive an
    earlier run left is used only when it passes."""
    files = {"engine/bin/autochart-engine.cjs": b"engine", "engine/catalog.json": b"{}"}
    (app / "packaging" / "autochart").mkdir(parents=True)
    (app / R.ENGINE_LIST).write_text(listing({rel: (sha(d), len(d)) for rel, d in files.items()}), encoding="utf-8")
    good = zip_of(files)
    server.files.update({"/broken.zip": good[:40], "/ac.zip": good})
    monkeypatch.delenv("SONGCHARTER_AUTOCHART_URL", raising=False)
    monkeypatch.setattr(R, "AUTOCHART_URLS", (server.url + "/broken.zip", server.url + "/ac.zip"))
    s = setup_for(tmp_path, app, runs=[])
    s.downloads.mkdir(parents=True)
    (s.downloads / f"autochart-{R.AUTOCHART_COMMIT}.zip").write_bytes(b"an archive a killed run left")
    R.step_autochart(s)
    assert (s.autochart / "src" / "engine" / "catalog.json").read_bytes() == b"{}"
    assert list(s.downloads.iterdir()) == [] and not (s.autochart / "src.part").exists()
    assert [p for p, _ in server.requests] == ["/broken.zip", "/broken.zip", "/ac.zip"]


def nupkg(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in {**files, "libonnxruntime_providers_tensorrt.so": b"trt"}.items():
            z.writestr(f"{R.PROVIDER_IN_PACKAGE}/{name}", data)
    return buf.getvalue()


@pytest.fixture
def provider(server, monkeypatch):
    """A small NuGet package with two libraries, pinned, and served in place of the real one."""
    libs = {"libonnxruntime_providers_cuda.so": os.urandom(400_000), "libonnxruntime_providers_shared.so": b"shared"}
    package = nupkg(libs)
    monkeypatch.setattr(R, "PROVIDER", {n: (sha(d), len(d)) for n, d in libs.items()})
    monkeypatch.setattr(R, "PROVIDER_SHA256", sha(package))
    monkeypatch.setattr(R, "PROVIDER_SIZE", len(package))
    monkeypatch.setattr(R, "PROVIDER_URLS", (server.url + "/p.nupkg", server.url + "/other.nupkg"))
    server.files["/p.nupkg"] = package
    return libs


def test_the_cuda_provider_comes_through_fetch_and_outlives_npm_ci(server, tmp_path, app, provider, monkeypatch):
    """Order 9: npm's own downloader neither resumed nor retried its 212 MB and said nothing when the line dropped. The
    package now comes through fetch (here over a line that drops), the two libraries out of it, checked, and it is
    deleted. They stay when npm ci empties node_modules: no second download."""
    runs = []
    s = setup_for(tmp_path, app, lane="cu132", runs=runs)
    linked = s.autochart / R.ORT_BIN
    server.every["/p.nupkg"] = 150_000
    R.step_provider(s)
    assert len(server.requests) == 3 and runs == []   # no npm, no installer of its own
    assert {p.name: p.read_bytes() for p in linked.iterdir()} == provider   # nothing else out of the package
    assert {p.name: p.read_bytes() for p in s.provider.iterdir()} == provider and list(s.downloads.iterdir()) == []
    assert all((linked / n).stat().st_ino == (s.provider / n).stat().st_ino for n in provider)   # once on the disk
    R.step_provider(s)
    R._rmtree(s.autochart / "node_modules")   # what npm ci does when its lock changes
    s.download = False
    with pytest.raises(R.StepFailed, match="CUDA provider in node_modules is missing"):   # `check` links nothing
        R.step_provider(s)
    s.download = True
    monkeypatch.setenv("SONGCHARTER_OFFLINE", "1")   # linking downloads nothing, so it is not refused
    R.step_provider(s)
    assert {p.name: p.read_bytes() for p in linked.iterdir()} == provider and len(server.requests) == 3
    (linked / "libonnxruntime_providers_cuda.so").unlink()   # replaced by another file: linked again
    (linked / "libonnxruntime_providers_cuda.so").write_bytes(b"CUDA")
    R.step_provider(s)
    assert {p.name: p.read_bytes() for p in linked.iterdir()} == provider and len(server.requests) == 3
    s.lane = "cpu"
    (linked / "libonnxruntime_providers_tensorrt.so").write_bytes(b"trt")   # 0.5.1's installer left it
    R.step_provider(s)
    assert list(linked.iterdir()) == [] and not s.provider.exists()


def test_an_install_that_has_the_provider_in_node_modules_keeps_it(server, tmp_path, app, provider):
    """An install by 0.5.1 or older has the libraries in node_modules alone. They are linked out before npm ci can empty
    it, so an update that changes npm's lock downloads nothing."""
    files = {"engine/catalog.json": b"{}"}
    expected = make_tree(tmp_path / "home" / "runtime" / "autochart" / "src", files)
    (app / "packaging" / "autochart").mkdir(parents=True)
    (app / R.ENGINE_LIST).write_text(listing(expected), encoding="utf-8")
    s = setup_for(tmp_path, app, lane="cu132", runs=[])
    make_tree(s.autochart / R.ORT_BIN, provider)
    s.download = False
    R.step_provider(s)   # `check` of such an install passes, and makes nothing
    assert not s.provider.exists()
    s.download = True
    plain = s.run

    def npm_ci(cmd, **kw):
        R._rmtree(Path(kw["cwd"]) / "node_modules")
        return plain(cmd, **kw)

    s.run = npm_ci
    R.step_autochart(s)
    assert server.requests == [] and R.provider_ok(s.autochart / R.ORT_BIN) and R.provider_ok(s.provider)


def test_a_library_that_is_not_the_pinned_one_is_not_installed(server, tmp_path, app, provider, monkeypatch):
    monkeypatch.setitem(R.PROVIDER, "libonnxruntime_providers_cuda.so", ("00" * 32, None))
    s = setup_for(tmp_path, app, lane="cu126", runs=[])
    with pytest.raises(R.StepFailed, match="libonnxruntime_providers_cuda.so in the NuGet package is .* not the pinned"):
        R.step_provider(s)
    assert list(s.provider.iterdir()) == [] and not (s.autochart / R.ORT_BIN).exists()


ORT = Path(__file__).resolve().parents[1] / "eval" / "tools" / "autochart"


def test_the_pinned_provider_is_the_locks_onnxruntime_nodes():
    """The version our package, size and hashes are for is the one npm installs: a bump of the lock alone fails here."""
    lock = json.loads((ORT / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["packages"]["node_modules/onnxruntime-node"]["version"] == R.ORT_VERSION
    assert all(R.ORT_VERSION in url and R.PROVIDER_PACKAGE.lower() in url.lower() for url in R.PROVIDER_URLS)


def test_the_pinned_provider_is_what_the_installed_package_names():
    """Against onnxruntime-node's own metadata, which its installer reads: the package's name and version, the libraries,
    their paths in it, and the folder they go to. $SONGCHARTER_ORT_PACKAGE is an installed onnxruntime-node
    (packaging/ci/linux.d/35-downloads.sh makes one, and fails when this is skipped)."""
    package = Path(os.environ.get("SONGCHARTER_ORT_PACKAGE") or ORT / "node_modules" / "onnxruntime-node")
    if not (package / "script" / "install-metadata.js").is_file():
        pytest.skip("no installed onnxruntime-node (npm ci in eval/tools/autochart)")
    out = subprocess.run(["node", "-e", "console.log(JSON.stringify(require(process.argv[1])))",
                          str(package / "script" / "install-metadata.js")], capture_output=True, text=True, check=True)
    metadata = json.loads(out.stdout)
    files = metadata["manifests"]["linux/x64:cuda12"]
    assert {k.removeprefix("./"): v["path"] for k, v in files.items()} == {
        n: f"{R.PROVIDER_IN_PACKAGE}/{n}" for n in (*R.PROVIDER, *R.PROVIDER_OTHER)}
    (source,) = {v["package"] for v in files.values()}
    assert metadata["packages"][source]["name"] == R.PROVIDER_PACKAGE
    assert [v["version"] for v in metadata["packages"][source]["versions"]] == [R.ORT_VERSION]
    assert "'bin/napi-v6'" in (package / "script" / "install.js").read_text(encoding="utf-8")
    assert R.ORT_BIN == "node_modules/onnxruntime-node/bin/napi-v6/linux/x64" and (package / "bin/napi-v6/linux/x64").is_dir()


def test_step_models(server, tmp_path, app, monkeypatch):
    """Each remote file from the hub by its size and SHA-256, each bundled licence copied from the engine; a rerun
    downloads nothing."""
    weights, licence = os.urandom(3000), b"CC BY-NC-SA 4.0"
    s = setup_for(tmp_path, app)
    engine = s.autochart / "src" / "engine"
    (engine / "licenses").mkdir(parents=True)
    (engine / "licenses" / "l.txt").write_bytes(licence)
    catalog = {"components": [{"id": "other", "files": []}, {"id": R.MODELS_COMPONENT, "files": [
        {"path": "fretformer-v2/manifest.json", "size": 2, "sha256": sha(b"{}"), "source": "remote"},
        {"path": "fretformer-v2/encoder.onnx", "size": len(weights), "sha256": sha(weights), "source": "remote"},
        {"path": "licenses/l.txt", "size": len(licence), "sha256": sha(licence), "source": "bundled-license"}]}]}
    (engine / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    server.files.update({"/fretformer-v2/manifest.json": b"{}", "/fretformer-v2/encoder.onnx": weights})
    monkeypatch.setattr(R, "MODELS_URLS", (server.url,))
    R.step_models(s)
    models = s.autochart / "models"
    assert (models / "fretformer-v2" / "encoder.onnx").read_bytes() == weights
    assert (models / "licenses" / "l.txt").read_bytes() == licence
    R.step_models(s)
    assert len(server.requests) == 2
    (models / "fretformer-v2" / "encoder.onnx").write_bytes(b"broken")
    s.download = False
    with pytest.raises(R.StepFailed, match="fretformer-v2/encoder.onnx is missing or not as pinned"):
        R.step_models(s)


# ------------------------------------------------------------------------------------------------ runtime.json

def test_runtime_json_is_written_last(tmp_path, app, monkeypatch):
    """Every step runs before runtime.json is written; a step that fails leaves the old runtime.json as it was and
    names itself; then doctor runs."""
    s = setup_for(tmp_path, app)
    path = R.runtime_file(s.home)
    path.parent.mkdir(parents=True)
    path.write_text('{"old": true}', encoding="utf-8")
    seen = []

    def step(name, fail=False):
        def fn(s):
            seen.append((name, path.read_text(encoding="utf-8")))
            if fail:
                raise R.StepFailed("no network")
        return name, fn

    monkeypatch.setattr(R, "doctor", lambda home, say: seen.append(("doctor", path.read_text(encoding="utf-8"))) or 1)
    with pytest.raises(R.StepFailed) as e:
        R.setup(s, [step("node"), step("autochart", fail=True), step("models")])
    assert e.value.step == "autochart" and [n for n, _ in seen] == ["node", "autochart"]
    assert path.read_text(encoding="utf-8") == '{"old": true}'
    seen.clear()
    assert R.setup(s, [step("node"), step("models")]) == 1   # doctor's answer
    assert [n for n, _ in seen] == ["node", "models", "doctor"]
    assert all(text == '{"old": true}' for n, text in seen[:2]) and seen[2][1] != '{"old": true}'
    r = json.loads(path.read_text(encoding="utf-8"))
    assert list(r["steps"]) == ["node", "models"] and r["models_complete"] is True and r["lane"] == "cpu"
    assert r["allin1_python"] is None and r["node"] == str(s.runtime / "node" / "bin" / "node")
    assert r["python"] == sys.executable and r["hf_home"].endswith("songcharter/models/hf")


def test_set_allin1(tmp_path):
    home = tmp_path
    (home / "runtime" / "allin1" / "bin").mkdir(parents=True)
    python = home / "runtime" / "allin1" / "bin" / "python"
    python.write_text("", encoding="utf-8")
    R._write_json(R.runtime_file(home), {"allin1_python": str(python), "lane": "cpu"})
    assert R.set_allin1(home, False) is True and R.set_allin1(home, False) is False
    assert json.loads(R.runtime_file(home).read_text(encoding="utf-8")) == {"allin1_python": None, "lane": "cpu"}
    assert R.set_allin1(home, True) is True
    assert json.loads(R.runtime_file(home).read_text(encoding="utf-8"))["allin1_python"] == str(python)


def test_check_says_each_step_and_the_failure_line(tmp_path, app, capsys):
    said = []
    assert R.check(tmp_path / "home", said.append) == 2 and "runtime.json is missing" in said[0]
    (tmp_path / "home" / "runtime").mkdir(parents=True)
    R._write_json(R.runtime_file(tmp_path / "home"), {"app": str(app), "lane": "cpu", "lane_reason": "x"})

    def bad(s):
        assert s.download is False
        raise R.StepFailed("models/x is missing or not as pinned")

    said.clear()
    assert R.check(tmp_path / "home", said.append, [("node", lambda s: None), ("models", bad)]) == 2
    assert said == ["node: ok", "models: FAILED: models/x is missing or not as pinned",
                    "check: 1 step failed: run the install line again"]
    # setup refuses with no lane (uv sync with none installs PyPI's CUDA torch: install.sh refuses too)
    failure = tmp_path / "failure"
    os.environ["SONGCHARTER_FAILURE"] = str(failure)   # install.sh's: the line was said
    try:
        assert R.main(["setup", "--home", str(tmp_path / "h"), "--app", str(app), "--lane", ""]) == 2
    finally:
        del os.environ["SONGCHARTER_FAILURE"]
    line = ("songcharter: setup failed: no torch lane is chosen (''): it is one of cpu, cu126, cu132. Run the same "
            "command again to continue.\n")
    assert capsys.readouterr().err == line and failure.read_text(encoding="utf-8") == line


def test_npm_ci_keeps_its_cache_inside_the_install(tmp_path, app):
    """npm's default cache, ~/.npm, is outside what uninstall removes (M4-05's review): both npm ci runs (scan-chart's
    and autochart's) get one in runtime/state. After a failure it stays, with the debug log npm's last line names and
    the tarballs a rerun reuses (the review workflow's dry run); after a success it is gone. Every npm ci, whoever
    calls it, shows only npm's errors (npm_config_loglevel=error: no "npm warn deprecated" or gitignore-fallback lines)
    and asks for no audit and no funding (M5-08)."""
    seen = []
    def run(cmd, **kw):
        assert cmd[2:] == ["ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], cmd
        assert kw["env"]["npm_config_loglevel"] == "error" and kw["env"]["npm_config_update_notifier"] == "false"
        cache = Path(kw["env"]["npm_config_cache"])
        (cache / "_logs").mkdir(parents=True, exist_ok=True)
        (cache / "_logs" / "debug-0.log").write_text("npm's log", encoding="utf-8")
        seen.append((Path(kw["cwd"]).name, cache))
        nm = Path(kw["cwd"]) / "node_modules" / "scan-chart"
        nm.mkdir(parents=True, exist_ok=True)
        (nm / "package.json").write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 1 if len(seen) == 1 else 0, "", "")   # the first run fails

    s = R.Setup(tmp_path / "home", app, "cpu", "test", download=True, say=lambda s: None, run=run)
    cache = s.runtime / "state" / "npm-cache"
    with pytest.raises(R.StepFailed, match=f"exited 1 .*kept in {cache}"):
        R.step_scan_chart(s)
    assert seen[0] == ("scan-chart.npm", cache) and (cache / "_logs" / "debug-0.log").is_file()
    R.step_scan_chart(s)   # the rerun succeeds: the cache goes
    assert not cache.exists()
    for name in ("autochart", "anything"):   # the same for every folder npm ci runs in
        folder = tmp_path / name
        folder.mkdir()
        for file in ("package.json", "package-lock.json"):
            (folder / file).write_text("{}", encoding="utf-8")
        R._npm_ci(s, folder, s.runtime / name, "node_modules/scan-chart/package.json", name)
        assert seen[-1] == (f"{name}.npm", cache) and not cache.exists()
