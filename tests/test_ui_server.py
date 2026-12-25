"""The UI's server (songcharter.ui.server) on an ephemeral port: the Host and Origin guards, the CSP on every response,
static files by exact name, uploads, one job at a time, the SSE stream, cancel, the Windows self-check and its
fallback, and `songcharter ui` itself as a process. Jobs run a stand-in chart program (STANDIN); Windows' curl.exe
is a stand-in function. Nothing here needs Windows or a model."""
import base64
import hashlib
import io
import http.client
import json
import os
import pty
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import songcharter
from songcharter import audio as A
from songcharter import device, proc
from songcharter.ui import jobs as J
from songcharter.ui import server as S

STANDIN = r'''
import json, os, subprocess, sys, time
mode, out = sys.argv[1], sys.argv[2]

def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n")
    sys.stderr.flush()

ev(event="plan", stages=["decode", "guitar"])
ev(event="stage_start", stage="decode", index=1, count=2, detail="x")
if mode == "slow":
    time.sleep(1.0)
ev(event="stage_end", stage="decode", seconds=0.1, cached=True, detail="x")
if mode == "hang":
    child = subprocess.Popen(["sleep", "60"])
    ev(event="take", index=1, count=4, seed=20260609, pids=[os.getpid(), child.pid])
    time.sleep(60)
ev(event="result", ok=True, exit=0, folder=out, work="/w", preview=None, summary="gate: OK")
'''
DOCTOR = {"device": {"chosen": "cpu", "reason": "no NVIDIA GPU found"}, "gpu": None, "guitar_device": "cpu",
          "guitar_reason": "no GPU", "notes": ["CPU mode: no NVIDIA GPU found"], "ok": True,
          "cpu": {"logical": 4, "threads_default": 3}, "problems": [], "components": {}}
SECURITY = {"Content-Security-Policy": S.CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}


def call(port, method, path, body=None, headers=None, host=None, timeout=15, connect="127.0.0.1"):
    conn = http.client.HTTPConnection(connect, port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers={"Host": host or f"127.0.0.1:{port}", **(headers or {})})
        r = conn.getresponse()
        return r.status, r.headers, r.read()
    finally:
        conn.close()


def guarded(port, host="127.0.0.1"):
    return {"X-Songcharter": "1", "Origin": f"http://{host}:{port}"}


def raw(port, data: bytes) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(data)
        out = b""
        while chunk := s.recv(65536):
            out += chunk
    return out


def secure(headers) -> bool:
    return all(headers.get(k) == v for k, v in SECURITY.items()) and not any(
        k.lower().startswith("access-control-") for k in headers.keys())


@pytest.fixture
def served(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    script = tmp_path / "standin.py"
    script.write_text(STANDIN, encoding="utf-8")
    ctx = SimpleNamespace(mode="hang", threads=[], lines=[], home=home)

    def command(song, out, options, threads):
        ctx.threads.append(threads)
        return [sys.executable, str(script), ctx.mode, str(out)]

    app = S.App(home, jobs=J.Jobs(home, command=command), log=S.Log(None, console=ctx.lines.append),
                report=lambda: pytest.fail("doctor.json is there: no quick report"))
    servers = S.bind(app, [0])
    ctx.app, ctx.port = app, servers[0].server_address[1]
    yield ctx
    app.jobs.shutdown()
    for s in servers:
        s.shutdown()
        s.server_close()


def song(path: Path, seconds: float = 1.0) -> bytes:
    t = np.arange(int(seconds * A.SAMPLE_RATE)) / A.SAMPLE_RATE
    y = 0.2 * np.sin(2 * np.pi * 440 * t)
    A.write_wav(np.stack([y, y]).astype(np.float32), path)
    return path.read_bytes()


def upload(ctx, data: bytes, name: str) -> tuple[int, dict]:
    status, _, body = call(ctx.port, "POST", "/api/upload", data,
                           {**guarded(ctx.port), "X-Filename": urllib.parse.quote(name)})
    return status, json.loads(body)


def sse(port, last_id=None, timeout=15, job="current") -> list[tuple[int | None, dict | str]]:
    """The stream's items until it closes: (id, event) for events, (None, comment) for comments."""
    headers = {"Last-Event-ID": str(last_id)} if last_id is not None else {}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    conn.request("GET", f"/api/jobs/{job}/events", headers={"Host": f"127.0.0.1:{port}", **headers})
    r = conn.getresponse()
    assert r.status == 200 and r.headers["Content-Type"].startswith("text/event-stream") and secure(r.headers)
    items, block = [], []
    for line in r:
        line = line.decode("utf-8").rstrip("\n")
        if line:
            block.append(line)
            continue
        ident = next((int(x[4:]) for x in block if x.startswith("id: ")), None)
        data = "".join(x[6:] for x in block if x.startswith("data: "))
        items.append((ident, json.loads(data)) if data else (None, "\n".join(block)))
        block = []
    conn.close()
    return items


def wait_state(ctx, state, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = ctx.app.jobs.current
        if job is not None and job.state == state:
            return job
        time.sleep(0.02)
    raise AssertionError(f"the job is {ctx.app.jobs.current and ctx.app.jobs.current.state}, not {state}")


# ------------------------------------------------------------------------------------------------ the guards

def test_the_host_must_be_ours(served):
    port = served.port
    status, headers, body = call(port, "GET", "/api/hello", host="evil.example")
    assert status == 403 and secure(headers)
    assert call(port, "GET", "/api/hello", host=f"evil.example:{port}")[0] == 403
    assert call(port, "GET", "/", host=f"127.0.0.1:{port + 1}")[0] == 403
    assert raw(port, b"GET /api/hello HTTP/1.0\r\n\r\n").startswith(b"HTTP/1.0 403")   # no Host at all
    for host in (f"127.0.0.1:{port}", f"localhost:{port}", f"LOCALHOST:{port}"):
        status, headers, body = call(port, "GET", "/api/hello", host=host)
        hello = json.loads(body)
        assert status == 200 and secure(headers) and hello["app"] == "songcharter"
        assert hello["token"] == served.app.token and len(hello["token"]) == 16 and hello["version"]


def test_a_post_needs_the_header_and_our_origin(served):
    port = served.port
    for headers in ({}, {"X-Songcharter": "1"}, {"Origin": f"http://127.0.0.1:{port}"},
                    {"X-Songcharter": "yes", "Origin": f"http://127.0.0.1:{port}"},
                    {"X-Songcharter": "1", "Origin": "http://evil.example"},
                    {"X-Songcharter": "1", "Origin": f"https://127.0.0.1:{port}"},
                    {"X-Songcharter": "1", "Origin": "null"}):
        for path in ("/api/upload", "/api/jobs", "/api/jobs/current/cancel", "/api/jobs/current/export/zip",
                     "/api/clonehero", "/api/jobs/current/install", "/api/open", "/api/jobs/current/listen"):
            status, h, _ = call(port, "POST", path, b"{}", {"X-Filename": "a.mp3", **headers})
            assert status == 403 and secure(h), (path, headers)
    # a CORS preflight is refused, and nothing ever grants CORS
    status, h, _ = call(port, "OPTIONS", "/api/jobs", None, {"Origin": "http://evil.example",
                                                             "Access-Control-Request-Method": "POST",
                                                             "Access-Control-Request-Headers": "x-songcharter"})
    assert status == 403 and secure(h)
    assert call(port, "PUT", "/api/jobs", b"{}", guarded(port))[0] == 405
    assert call(port, "POST", "/api/jobs/current/cancel", b"", guarded(port, "localhost"))[0] == 409   # passed
    for path in ("/api/jobs/current/export/zip", "/api/jobs/current/install"):   # passed too: no chart yet
        assert call(port, "POST", path, b"{}", guarded(port))[0] == 400
    assert call(port, "POST", "/api/jobs/current/listen", b'{"part": "guitar", "level": "expert"}',
                guarded(port))[0] == 400
    assert served.app.jobs.current is None and not (served.home / "exports").exists()


def test_the_csp_is_on_every_response(served):
    port = served.port
    got = [call(port, "GET", p) for p in ("/", "/app.js", "/app.css", "/api/hello", "/api/status", "/nope",
                                          "/api/jobs/current")]
    got.append(call(port, "GET", "/", host="evil.example"))
    got.append(call(port, "POST", "/api/upload", b"x", {**guarded(port), "X-Filename": "a.txt"}))
    got.append(call(port, "POST", "/api/jobs", b"not json", guarded(port)))
    assert [g[0] for g in got] == [200, 200, 200, 200, 200, 404, 404, 403, 415, 400]
    assert all(secure(h) for _, h, _ in got)
    head = raw(port, b"GET /api/hello HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % port).split(b"\r\n\r\n")[0]
    assert b"Content-Security-Policy: " + S.CSP.encode() in head.split(b"\r\n")
    assert raw(port, b"BOGUS\r\n\r\n").startswith(b"HTTP/1.0 400")   # the base class's own errors carry it too
    assert b"Content-Security-Policy" in raw(port, b"BOGUS\r\n\r\n")


def test_static_files_by_exact_name_only(served):
    port = served.port
    files = S.static_files()
    assert sorted(files) == ["app.css", "app.js", "index.html"]
    status, h, body = call(port, "GET", "/")
    assert status == 200 and h["Content-Type"] == "text/html; charset=utf-8" and body == files["index.html"]
    assert call(port, "GET", "/index.html")[2] == files["index.html"]
    status, h, body = call(port, "GET", "/app.js?v=1")
    assert status == 200 and h["Content-Type"] == "text/javascript; charset=utf-8" and body == files["app.js"]
    for path in ("/../server.py", "/..%2fserver.py", "/%2e%2e/server.py", "/static/app.js", "/app.js/",
                 "/./app.js", "/server.py", "/__init__.py", "/static", "/ui/static/app.js",
                 "/..\\server.py", "/../../../etc/passwd", "/app.js%00"):
        assert call(port, "GET", path)[0] == 404, path
    assert call(port, "GET", "//app.js")[2] == files["app.js"]   # http.server makes a leading // one /
    # the page itself loads nothing from elsewhere (the credit's links apart) and has no inline script or style
    html = files["index.html"].decode().replace('<a class="credit" href="https://github.com/dvar0/autochart"', "")
    assert "http" not in html.replace("http-equiv", "") and "<style" not in html and " style=" not in html
    assert "<script src=\"/app.js\" defer></script>" in html and html.count("<script") == 1


# ------------------------------------------------------------------------------------------------ the API

def test_status_gives_the_doctor_summary_and_the_defaults(served, tmp_path):
    status, _, body = call(served.port, "GET", "/api/status")
    st = json.loads(body)
    assert status == 200 and st["device"] == DOCTOR["device"] and st["guitar_device"] == "cpu"
    assert st["gpu"] is None and st["notes"] == DOCTOR["notes"] and st["ok"] is True and st["job"] is None
    assert st["source"] == "doctor.json" and st["defaults"]["threads_default"] == 3
    assert st["defaults"]["instruments"] == ["guitar", "bass", "drums"] and st["defaults"]["levels"] == ["expert"]
    # without doctor.json: a quick report, made once
    made = []
    app = S.App(tmp_path, report=lambda: made.append(1) or {**DOCTOR, "notes": ["quick"]})
    assert app.status()["notes"] == ["quick"] and app.status()["source"] == "quick check" and made == [1]
    broken = S.App(tmp_path, report=lambda: 1 / 0)
    assert broken.status()["error"] == "ZeroDivisionError: division by zero" and broken.auto_device() is None


def test_the_header_measures_wsls_memory_again(tmp_path, monkeypatch):
    """The install writes doctor.json in step 8, before step 9 sets WSL's memory (12 GB on a 16 GB PC with no
    .wslconfig, where WSL had 7.8 GB), which applies once WSL restarts. The header measures the memory and .wslconfig
    again (the release gate's finding: it showed the install's "allin1 is left out" note for good): before the
    restart that note and the restart's; after it, neither, the rest of doctor.json's notes as they were, and doctor's
    note on the longest song allin1 analyses on the CPU (M8-05: allin1 is in now)."""
    from songcharter import wsl
    home = tmp_path / "home"
    home.mkdir()
    at_install = {**DOCTOR, "components": {"allin1": {"ok": True}}, "ram": {"total_mb": 7987},
                  "disk": {"home_free_mb": 50000, "windows_c_free_mb": 90000},
                  "wsl": {"interop": True, "windows_ram_mb": 16236, "memory_matches_config": None,
                          "wslconfig": {"path": "C:\\Users\\x\\.wslconfig", "exists": False, "memory_bytes": None}}}
    at_install["problems"], at_install["notes"] = device.findings(at_install)
    left_out = ("WSL has 7.8 GB of memory, under 11 GB: allin1 is left out to save memory (the sections use the "
                "librosa fallback)")
    assert left_out in at_install["notes"]
    (home / "doctor.json").write_text(json.dumps(at_install), encoding="utf-8")
    monkeypatch.setattr(wsl, "wslconfig", lambda: {"path": "C:\\Users\\x\\.wslconfig", "exists": True,
                                                   "memory_bytes": 12 * 2 ** 30, "swap_bytes": 8 * 2 ** 30})
    monkeypatch.setattr(device, "_free_mb", lambda path: 40000)
    total = {"total_mb": 7987}
    monkeypatch.setattr(device, "memory", lambda: dict(total))
    before = S.App(home, report=lambda: pytest.fail("doctor.json is there")).status()
    assert before["source"] == "doctor.json" and left_out in before["notes"]
    assert any(n.endswith("but .wslconfig asks for 12.0 GB: restart WSL. In Terminal (right-click Start), type "
                          "wsl --shutdown, then open Ubuntu again") for n in before["notes"]), before["notes"]
    total["total_mb"] = 11980   # WSL restarted with memory=12GB
    after = S.App(home, report=lambda: pytest.fail("doctor.json is there")).status()
    longest = ("allin1 analyses songs up to about 9:19 on the CPU with this PC's 11.7 GiB of memory; a longer song "
               "gets the librosa sections (the bar lines and the tempo's halving test from a simpler analysis)")
    assert [n for n in after["notes"] if n != longest] == [n for n in at_install["notes"] if n != left_out]
    assert after["notes"] == ["CPU mode: no NVIDIA GPU found", '"The one from 0.5" charts the guitar on the CPU: no GPU', longest]
    assert after["ok"] is True


def test_a_running_page_reads_a_rewritten_doctor_json_and_survives_a_failing_refresh(served, monkeypatch):
    """The review's F-2: the header's refresh is kept per version of doctor.json (its mtime and size), so a running
    page shows the file a rerun of the install writes (a lane change after a driver update), and measures each version
    once; a refresh that raises shows the file as written, and /api/status still answers."""
    made = []
    monkeypatch.setattr(device, "refresh", lambda r: made.append(r["device"]["chosen"]) or
                        {**r, "notes": [*r["notes"], "measured again"]})

    def status():
        code, _, body = call(served.port, "GET", "/api/status")
        assert code == 200, body
        return json.loads(body)

    def rewrite(report):
        path = served.home / "doctor.json"
        before = path.stat().st_mtime_ns
        path.write_text(json.dumps(report), encoding="utf-8")
        os.utime(path, ns=(before + 10 ** 9, before + 10 ** 9))   # a later version, whatever the clock's grain

    first = status()
    assert first["notes"] == [*DOCTOR["notes"], "measured again"] and status() == {**first, "job": None}
    assert made == ["cpu"]   # once for this version
    rerun = {**DOCTOR, "device": {"chosen": "cuda", "reason": None}, "guitar_device": "cuda", "notes": []}
    rewrite(rerun)
    st = status()
    assert st["device"] == {"chosen": "cuda", "reason": None} and st["notes"] == ["measured again"]
    assert made == ["cpu", "cuda"] and served.app.auto_device() == "cuda"

    def broken(r):
        raise ZeroDivisionError("division by zero")

    monkeypatch.setattr(device, "refresh", broken)
    rewrite({**rerun, "notes": ["as written"]})
    st = status()
    assert st["notes"] == ["as written"] and st["source"] == "doctor.json" and st["device"]["chosen"] == "cuda"


def test_the_header_measures_the_disk_on_every_status(served, monkeypatch):
    """The advisor's finding 6 on the release candidate: /api/status gives doctor's problems, and measures the free
    disk on every call, so the same server shows C: filling up during a session of charts, with no restart; the full
    refresh (which reads .wslconfig through cmd.exe) still runs once for each version of doctor.json."""
    from songcharter import wsl
    config = {"path": "C:\\Users\\x\\.wslconfig", "exists": True, "memory_bytes": 12 * 2 ** 30}
    at_install = {**DOCTOR, "components": {"allin1": {"ok": True}}, "ram": {"total_mb": 11980},
                  "disk": {"home_free_mb": 50000, "windows_c_free_mb": 90000},
                  "wsl": {"interop": True, "windows_ram_mb": 16236, "memory_matches_config": True, "wslconfig": config}}
    at_install["problems"], at_install["notes"] = device.findings(at_install)
    assert at_install["problems"] == []
    (served.home / "doctor.json").write_text(json.dumps(at_install), encoding="utf-8")
    asked, free = [], {"mb": 50000}
    monkeypatch.setattr(wsl, "wslconfig", lambda: asked.append(1) or dict(config))
    monkeypatch.setattr(device, "memory", lambda: {"total_mb": 11980})
    monkeypatch.setattr(device, "_free_mb", lambda path: free["mb"])

    def status():
        code, _, body = call(served.port, "GET", "/api/status")
        assert code == 200, body
        return json.loads(body)

    st = status()
    assert st["problems"] == [] and st["ok"] is True and st["notes"] == at_install["notes"]
    free["mb"] = 3000   # some charts later, the same server
    st = status()
    assert st["problems"] == [f"only 2.9 GB free in WSL ({Path.home()}): a chart needs 6 GB",
                              "only 2.9 GB free on C:, where WSL's disk grows: a chart needs 6 GB"]
    assert st["ok"] is False and st["notes"] == at_install["notes"]
    free["mb"] = 40000   # space freed
    st = status()
    assert st["problems"] == [] and st["ok"] is True and asked == [1]


PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [],
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} }, removeAttribute() {}, pause() {} });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node,
  addEventListener() {} };
let xhr = null;
class XMLHttpRequest {
  constructor() { this.on = {}; this.upload = { addEventListener() {} }; xhr = this; }
  open() {} setRequestHeader() {} send() {}
  addEventListener(kind, f) { this.on[kind] = f; }
}
const asked = [];
const fetch = async (path) => { asked.push(path);
  return { status: 200, json: async () => ({ device: { chosen: "cpu" }, problems: ["later"], notes: [] }) }; };
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest, encodeURIComponent, console, fetch,
  setInterval() {}, clearInterval() {}, setTimeout() {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const out = {};
const items = () => els.problems.children.map((c) => [c.tag, c.textContent]);
ctx.renderStatus({ device: { chosen: "cpu", reason: "r" }, problems: ["only 2.9 GB free on C:"], notes: ["n"] });
out.low = { hidden: els.problems.hidden, items: items(), chart: document.getElementById("chart").disabled };
ctx.renderStatus({ device: { chosen: "cpu", reason: "r" }, problems: [], notes: [] });
out.fine = { hidden: els.problems.hidden, items: items() };
ctx.upload({ name: "big.wav" });
xhr.status = 507;
xhr.responseText = JSON.stringify({ error: process.argv[3] });
xhr.on.load();
out.drop = { hidden: els["drop-error"].hidden, text: els["drop-error"].textContent };
ctx.again();   // "Chart another song": the header asks for the status again
setImmediate(() => {
  out.again = { asked, items: items() };
  console.log(JSON.stringify(out));
});
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_shows_the_problems_the_full_disk_and_the_errors_lines(tmp_path):
    """The page (app.js run in node with a stand-in DOM): doctor's problems in a list above the Details, in the page's
    error style, hidden when there are none, and "Chart it" left enabled (a short song may still fit), and asked for
    again by "Chart another song"; an upload's 507 shows its message on the drop screen; the Done screen's text keeps
    its lines (an error's advice, then the engine's own lines)."""
    files = S.static_files()
    script = tmp_path / "page.cjs"
    script.write_text(PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js), S.DISK_FULL], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["low"] == {"hidden": False, "items": [["li", "only 2.9 GB free on C:"]], "chart": False}
    assert out["fine"] == {"hidden": True, "items": []}
    assert out["drop"] == {"hidden": False, "text": S.DISK_FULL}
    assert out["again"] == {"asked": ["/api/status"], "items": [["li", "later"]]}
    html = files["index.html"].decode()
    assert '<ul id="problems" class="error" hidden></ul>' in html
    assert html.index('id="guitar"') < html.index('id="problems"') < html.index('id="details"')
    css = files["app.css"].decode()
    assert "#done-text { white-space: pre-wrap;" in css and ".error { color: var(--bad); white-space: pre-wrap; }" in css


def test_an_upload_that_fills_the_disk_answers_507(served, monkeypatch):
    """The skeptic's probe of finding 6: an upload that meets a full disk (ENOSPC) answers 507 with what to do, not a
    500 logged as a bug; the rest of the body is read, so the browser gets the answer and not a reset; nothing is left
    behind, and the next upload works. So does one whose record (upload.json) meets it, and its song file goes. Any
    other OSError, on the file or on its record, is still a 500 logged as a bug."""
    import builtins
    import errno
    real = builtins.open

    class Full:
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

        def write(self, data):
            raise OSError(errno.ENOSPC, "No space left on device")

    def full_open(path, mode="r", *a, **k):
        f = real(path, mode, *a, **k)
        return Full(f) if str(path).endswith(".part") and "w" in mode else f

    monkeypatch.setattr(S, "open", full_open, raising=False)
    data = song(served.home / "tmp.wav", seconds=20.0)
    assert len(data) > 3 * S.CHUNK   # the disk fills at the first chunk, with most of the body still to come
    status, body = upload(served, data, "big.wav")
    assert status == 507 and body == {"error": S.DISK_FULL}
    uploads = served.home / "uploads"
    assert not list(uploads.glob(".incoming-*")) and not list(uploads.glob("*/*.wav"))
    assert not any("internal error" in line for line in served.lines)
    monkeypatch.delattr(S, "open")
    status, body = upload(served, data, "big.wav")
    assert status == 200, body
    (uploads / body["id"] / "upload.json").unlink()
    write_text = Path.write_text

    def full_write(self, *a, **k):
        if self.name == "upload.json.part":
            raise OSError(errno.ENOSPC, "No space left on device")
        return write_text(self, *a, **k)

    monkeypatch.setattr(Path, "write_text", full_write)
    status, body = upload(served, data, "big.wav")
    assert status == 507 and body == {"error": S.DISK_FULL}
    assert not list(uploads.glob("*/upload.json*")) and not any("internal error" in line for line in served.lines)
    assert not list(uploads.glob("*/*.wav"))   # the review's F6: the song with no record goes too
    monkeypatch.setattr(Path, "write_text", write_text)
    # any other OSError (here EACCES, as a read-only or unwritable folder gives) is still a bug: 500, logged (F4); a
    # small song, which the server has read whole before it answers
    small = song(served.home / "small.wav", seconds=0.05)
    for where in ("file", "record"):
        def denied(*a, **k):
            raise PermissionError(errno.EACCES, "Permission denied")

        if where == "file":
            monkeypatch.setattr(S, "open", lambda path, mode="r", *a, **k: denied() if str(path).endswith(".part")
                                else real(path, mode, *a, **k), raising=False)
        else:
            monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: denied() if self.name == "upload.json.part"
                                else write_text(self, *a, **k))
        served.lines.clear()
        status, body = upload(served, small, "small.wav")
        assert status == 500 and body["error"].startswith("internal error: PermissionError"), (where, body)
        assert any("internal error" in line for line in served.lines), where
        monkeypatch.undo()


def test_uploads(served, monkeypatch):
    ctx, port = served, served.port
    for name in ("notes.txt", "song", "song.mp3.exe", ""):
        status, body = upload(ctx, b"hello", name)
        assert status == 415 and "not a song file" in body["error"], name
    data = song(ctx.home / "tmp.wav")
    status, body = upload(ctx, data, "C:\\Music\\Jörg's Söng: 1/2.WAV")
    key = hashlib.sha256(data).hexdigest()
    assert status == 200, body
    assert set(body) == {"id", "name", "bytes", "tags", "origin", "seconds", "choices", "last", "edited"}
    assert body["id"] == key[:16] and body["edited"] is False
    assert body["bytes"] == len(data) and body["name"] == "2.WAV"   # a path in the name: only its last part
    folder = ctx.home / "uploads" / key[:16]
    assert sorted(p.name for p in folder.iterdir()) == ["2.wav", "upload.json"]
    assert (folder / "2.wav").read_bytes() == data
    record = json.loads((folder / "upload.json").read_text(encoding="utf-8"))
    assert record["sha256"] == key and record["file"] == "2.wav"
    status, body = upload(ctx, data, "Jörg's Söng.wav")
    assert status == 200 and body["name"] == "Jörg's Söng.wav" and body["id"] == key[:16]
    assert (folder / "Jorg's Song.wav").is_file()   # cache.safe_name of the stem
    assert body["tags"]["name"] == "Jörg's Söng" and body["origin"]["name"] == "file name"   # the name as dropped
    assert body["tags"]["artist"] == "Unknown" and body["origin"]["artist"] == "default"
    assert S.read_upload(ctx.home, key[:16])["path"] == str(folder / "Jorg's Song.wav")
    # an upper-cased id differs only when the key has a letter (the WAV's bytes, so the key, depend on the CPU's sin)
    upper = [key[:16].upper()] if key[:16].upper() != key[:16] else []
    for bad in ("../" + key[:14], key[:15], key[:15] + "g", *upper, None, 7):
        assert S.read_upload(ctx.home, bad) is None
    assert not list((ctx.home / "uploads").glob(".incoming-*"))
    # too big: 413 before a byte is read; no length: 411
    monkeypatch.setattr(S, "MAX_UPLOAD", 10)
    status, body = upload(ctx, b"x" * 11, "big.flac")
    assert status == 413 and "over the limit" in body["error"]
    req = (f"POST /api/upload HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nX-Songcharter: 1\r\n"
           f"Origin: http://127.0.0.1:{port}\r\nX-Filename: a.mp3\r\n\r\n").encode()
    assert raw(port, req).startswith(b"HTTP/1.0 411")
    # a body cut short is refused and leaves nothing behind
    req = (f"POST /api/upload HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nX-Songcharter: 1\r\nOrigin: http://127.0.0.1:"
           f"{port}\r\nX-Filename: a.mp3\r\nContent-Length: 9\r\n\r\nabc").encode()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(req)
        s.shutdown(socket.SHUT_WR)
        answer = b""
        while chunk := s.recv(65536):
            answer += chunk
    assert answer.startswith(b"HTTP/1.0 400") and b"stopped after 3 of 9 bytes" in answer
    assert not list((ctx.home / "uploads").glob(".incoming-*"))
    status, body = upload(ctx, b"x", "x.mp3")   # ffmpeg cannot read it (tests/test_ui_queue.py)
    assert status == 415 and body["error"].startswith("songcharter cannot read x.mp3: it may be damaged")
    status, _, body = call(port, "POST", "/api/upload", b"x", {**guarded(port), "X-Filename": "%FF.mp3"})
    assert status == 400 and "percent-encoded UTF-8" in json.loads(body)["error"]


def test_uploads_older_than_a_week_go(tmp_path):
    uploads = tmp_path / "uploads"
    for name, age in (("a" * 16, 8), ("b" * 16, 6), (".incoming-x.part", 9)):
        p = uploads / name
        if name.startswith("."):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")
        else:
            p.mkdir(parents=True)
            (p / "song.mp3").write_text("x")
            os.utime(p / "song.mp3", (time.time() - age * 86400,) * 2)
        os.utime(p, (time.time() - age * 86400,) * 2)
    assert sorted(S.prune_uploads(tmp_path)) == [".incoming-x.part", "a" * 16]
    assert [p.name for p in uploads.iterdir()] == ["b" * 16]
    assert S.prune_uploads(tmp_path / "nowhere") == []


NAMED_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [], value: 0,
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} } });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node,
  addEventListener() {} };
const META = ["title", "artist", "album", "year", "genre"];
const field = (value) => ({ value, placeholder: "", checked: true });
els.options = Object.assign(node("form"), { querySelectorAll: () => [],
  reset() { for (const k of META) this.elements[k].value = ""; },   // a form's reset: the fields' values go
  elements: { title: field("Last Song"), artist: field("Last Band"), album: field(""), year: field(""),
    genre: field(""), solos: field("labels"), takes: field(""), device: field("auto"), preview: field(""), stems: { checked: false }, one_audio: { checked: false },
    lyrics: field("") } });
let xhr = null;
class XMLHttpRequest {
  constructor() { this.on = {}; this.headers = {}; this.upload = { addEventListener() {} }; xhr = this; }
  open(method, path) { this.path = path; } setRequestHeader(k, v) { this.headers[k] = v; } send(f) { this.sent = f; }
  addEventListener(kind, f) { this.on[kind] = f; }
}
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest, encodeURIComponent, console,
  fetch: async () => ({ status: 200, json: async () => ({}) }), setInterval() {}, clearInterval() {}, setTimeout() {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
ctx.upload({ name: "Made-Up Band - Some Song.mp3" });
const sent = { path: xhr.path, name: xhr.headers["X-Filename"] };
xhr.status = 200;
xhr.responseText = process.argv[3];   // the server's own answer to that upload
xhr.on.load();
const f = els.options.elements;
console.log(JSON.stringify({ sent, shown: !els["options-screen"].hidden,
  fields: Object.fromEntries(META.map((k) => [k, [f[k].value, f[k].placeholder]])), options: ctx.readOptions() }));
"""


def test_the_file_name_gives_the_artist_and_title_the_page_prefills(served, tmp_path):
    """A file named "Artist - Title" with no tags: /api/upload answers its artist and title with the origin "file
    name", as upload.json keeps them for the library folder's name; the page (app.js in node with a stand-in DOM)
    prefills both, editable, and shows the album's placeholder "<title> - (Single)" and the other defaults as
    placeholders, so the chart gets the artist and title as given and the rest as placeholders."""
    status, body = upload(served, song(served.home / "tmp.wav"), "Made-Up Band - Some Song.mp3")
    assert status == 200, body
    assert {k: (body["tags"][k], body["origin"][k]) for k in ("name", "artist", "album", "genre")} == {
        "name": ("Some Song", "file name"), "artist": ("Made-Up Band", "file name"),
        "album": ("Some Song - (Single)", "default"), "genre": ("Unknown", "default")}
    record = S.read_upload(served.home, body["id"])
    assert record["metadata"] == body["tags"] and Path(record["path"]).name == "Made-Up Band - Some Song.mp3"
    assert J.output_folder(served.home, record, J.parse_options({})).name == "Made-Up Band - Some Song"
    if shutil.which("node") is None:
        pytest.skip("the page's half needs node")
    script = tmp_path / "named.cjs"
    script.write_text(NAMED_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js), json.dumps(body)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["sent"] == {"path": "/api/upload", "name": "Made-Up%20Band%20-%20Some%20Song.mp3"} and out["shown"]
    assert out["fields"] == {"title": ["Some Song", ""], "artist": ["Made-Up Band", ""],
                             "album": ["", "Some Song - (Single)"], "year": ["", "Unknown"], "genre": ["", "Unknown"]}
    assert {k: out["options"].get(k) for k in ("title", "artist", "album", "year", "genre")} == {
        "title": "Some Song", "artist": "Made-Up Band", "album": None, "year": None, "genre": None}


def test_one_job_at_a_time_a_second_song_waits_then_cancel(served):
    """M8-10: a second song added while one charts waits (202, no job), its options checked at once (a bad one 400;
    lyrics refused in a waiting song); a song added again while it charts or waits is refused in plain words (the
    v0.5.0 review's install-01: it would chart twice); cancel ends the charting song only, and the server starts the
    waiting one; a finished song may be charted again."""
    ctx, port = served, served.port
    status, up = upload(ctx, song(ctx.home / "s.wav"), "Song.wav")
    assert status == 200
    _, other = upload(ctx, song(ctx.home / "t.wav", 1.5), "Other Song.wav")
    _, third = upload(ctx, song(ctx.home / "u.wav", 1.2), "Third Song.wav")
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"], "options": {}}).encode(),
                           guarded(port))
    assert status == 202 and json.loads(body)["job"] == ctx.app.jobs.current.id
    assert json.loads(body)["state"] == "charting"
    assert ctx.threads == [device.default_threads()]   # doctor's device is the CPU
    job = ctx.app.jobs.current
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": other["id"], "options": {}}).encode(),
                           guarded(port))
    waits = json.loads(body)
    assert status == 202 and waits["job"] is None and waits["state"] == "waiting", body
    for which, why in ((up, J.ALREADY["charting"]), (other, J.ALREADY["waiting"])):   # the same upload again
        status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": which["id"], "options": {
            "takes": 3}}).encode(), guarded(port))
        assert status == 400 and json.loads(body)["error"] == why, body
    for options in ({"takes": 2}, {"lyrics": "zorp quiv"}):
        status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": third["id"], "options": options})
                               .encode(), guarded(port))
        assert status == 400, body
    assert "takes is 1, or 3 or more" not in json.loads(body)["error"]
    assert json.loads(body)["error"] == J.LYRICS_WAIT and "zorp" not in "\n".join(ctx.lines)
    for body in (b'{"upload": "0000000000000000"}', b'{"options": {}}', b"[]", b"{"):
        assert call(port, "POST", "/api/jobs", body, guarded(port))[0] == 400, body
    status, _, body = call(port, "GET", "/api/jobs/current")
    snap = json.loads(body)
    assert status == 200 and snap["state"] == "running" and snap["job"] == job.id
    st = json.loads(call(port, "GET", "/api/status")[2])
    assert st["job"]["state"] == "running" and ctx.app.jobs.current is job
    assert [(e["state"], e["job"]) for e in st["queue"]["entries"]] == [("charting", job.id), ("waiting", None)]
    assert st["queue"]["paused"] is None and st["queue"]["entries"][1]["id"] == waits["entry"]
    deadline = time.monotonic() + 15
    while not any(e["event"] == "take" for e in job.events) and time.monotonic() < deadline:
        time.sleep(0.02)
    pids = next(e for e in job.events if e["event"] == "take")["pids"]
    ctx.mode = "ok"   # the waiting song's chart, when the server starts it
    status, _, body = call(port, "POST", "/api/jobs/current/cancel", b"", guarded(port))
    assert status == 200 and json.loads(body) == {"job": job.id, "state": "cancelled"}
    assert not any(proc.alive(p) for p in pids)
    deadline = time.monotonic() + 20
    while (ctx.app.jobs.current is job or ctx.app.jobs.current.state == "running") and time.monotonic() < deadline:
        time.sleep(0.02)
    second = ctx.app.jobs.current
    assert second is not job and second.state == "done"
    q = json.loads(call(port, "GET", "/api/queue")[2])
    assert [(e["state"], e["job"]) for e in q["entries"]] == [("cancelled", job.id), ("ready", second.id)]
    assert q["left"] is None and q["paused"] is None and q["version"] == songcharter.__version__
    assert call(port, "POST", "/api/jobs/current/cancel", b"", guarded(port))[0] == 409
    assert json.loads(call(port, "GET", "/api/jobs/current")[2])["state"] == "done"
    assert json.loads(call(port, "GET", f"/api/jobs/{job.id}")[2])["state"] == "cancelled"   # kept by its id
    # and a new one starts at once, with lyrics too
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"], "options": {
        "device": "cuda", "lyrics": "zorp quiv"}}).encode(), guarded(port))
    assert status == 202 and json.loads(body)["state"] == "charting"
    assert wait_state(ctx, "done") and ctx.threads[-1] is None


def test_the_upload_gives_the_songs_length_and_the_job_its_estimate(served, monkeypatch):
    """M7-10: /api/upload answers the song's length (ffmpeg's header) and upload.json keeps it; a job started on it
    carries estimate.for_job's answer for its options and the doctor summary's devices, in /api/jobs/current and in
    the status's job; with no length, no estimate."""
    from songcharter.ui import estimate as E
    ctx, port = served, served.port
    ctx.mode = "ok"
    status, up = upload(ctx, song(ctx.home / "s.wav", seconds=2.0), "Song.wav")
    assert status == 200 and up["seconds"] == pytest.approx(2.0, abs=0.02)
    assert S.read_upload(ctx.home, up["id"])["seconds"] == up["seconds"]

    def start(options, code=202):
        status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"], "options": options})
                               .encode(), guarded(port))
        assert status == code, body
        wait_state(ctx, "done")
        return json.loads(call(port, "GET", "/api/jobs/current")[2])["estimate"]

    est = start({})   # doctor.json: the CPU, the guitar on the CPU
    assert est == E.for_job(up["seconds"], J.parse_options({}), "cpu", "cpu") and est["takes"] == 1
    assert est["device"] == "cpu" and est["low_min"] >= 1
    assert json.loads(call(port, "GET", "/api/status")[2])["job"]["estimate"] == est
    assert start({"takes": 3, "preview": False})["takes"] == 3
    doctor = {**DOCTOR, "device": {"chosen": "cuda"}, "guitar_device": "cuda"}
    monkeypatch.setattr(ctx.app, "doctor", lambda: doctor)
    est = start({})
    assert (est["takes"], est["device"]) == (1, "cuda")   # 1 take on the GPU too (the owner, 2026-11-09)
    assert est == E.for_job(up["seconds"], J.parse_options({}), "cuda", "cuda")
    assert start({"takes": 4})["takes"] == 4   # Best
    doctor["guitar_device"] = "cpu"   # autochart's CUDA provider did not load: one take, on the CPU
    assert (start({})["takes"], start({})["device"]) == (1, "cpu")
    doctor["device"] = {"chosen": None}   # the machine check failed: "auto" is unknown, so is the time
    assert start({}) is None and start({"device": "cpu"})["device"] == "cpu"
    monkeypatch.setattr(E, "duration", lambda path: None)   # ffmpeg cannot say: no length, no estimate
    status, up = upload(ctx, song(ctx.home / "t.wav", seconds=1.5), "Other.wav")
    assert status == 200 and up["seconds"] is None and start({"device": "cpu"}) is None

    def broken(*args):
        raise ZeroDivisionError("a bug in the estimate")
    said = []
    monkeypatch.setattr(E, "for_job", broken)   # the estimate is for a look: a bug in it never stops a chart
    monkeypatch.setattr(ctx.app, "log", lambda text, console=True: said.append((text, console)))
    assert start({"device": "cpu"}) is None
    assert [console for text, console in said if text.startswith("estimate: internal error:\n")
            and "ZeroDivisionError: a bug in the estimate" in text] == [False]   # the log file's, not the window's


def test_sse_replays_to_a_late_client_and_streams_to_an_early_one(served, monkeypatch):
    ctx, port = served, served.port
    assert call(port, "GET", "/api/jobs/current/events")[0] == 404   # no job yet
    _, up = upload(ctx, song(ctx.home / "s.wav"), "Song.wav")
    ctx.mode = "ok"
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
    job = wait_state(ctx, "done")
    items = sse(port)
    assert [i for i, _ in items] == list(range(len(job.events))) == [0, 1, 2, 3]
    assert [e["event"] for _, e in items] == ["plan", "stage_start", "stage_end", "result"]
    assert items == [(n, e) for n, e in enumerate(job.events)]
    # a stream that closed means a final state (the job's process has exited), so the next job may start at once
    ctx.mode = "ok"
    for _ in range(3):
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
        assert sse(port)[-1][1]["event"] == "result" and ctx.app.jobs.current.state == "done"
    assert [e["event"] for _, e in sse(port, last_id=1)] == ["stage_end", "result"]   # resumed after id 1
    # an early client gets the events as they come, a keepalive comment while it waits, and the end
    monkeypatch.setattr(S, "KEEPALIVE_S", 0.2)
    ctx.mode = "slow"
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
    items = sse(port)
    kinds = [e["event"] if i is not None else e for i, e in items]
    assert kinds[:2] == ["plan", "stage_start"] and kinds[-2:] == ["stage_end", "result"]
    assert ": keepalive" in kinds[2:-2] and set(kinds[2:-2]) == {": keepalive"}   # while the stage ran
    # a cancelled job's stream ends with "cancelled"
    assert ctx.app.jobs.current.state == "done"
    ctx.mode = "hang"
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
    ctx.app.jobs.cancel()
    assert sse(port)[-1][1]["event"] == "cancelled"


def test_a_page_that_reconnects_after_its_song_ended_gets_that_songs_end_not_the_next_songs_events(served):
    """The v0.5.0 review's correct-2 (and tests-1): song A ends and the queue starts B while the page's connection is
    down; the page reconnects to A's events (/api/jobs/<A>/events, as app.js's follow() asks) with the last id it saw.
    It gets A's closing event alone, never B's events from A's index on; B's own stream starts at its first event,
    and a resume within B stays in B (break: the events route on the current job whatever the id, or app.js
    following /api/jobs/current/events: B's stage_end and result arrive as A's)."""
    ctx, port = served, served.port
    _, a_up = upload(ctx, song(ctx.home / "a.wav"), "Song A.wav")
    _, b_up = upload(ctx, song(ctx.home / "b.wav", 1.5), "Song B.wav")
    ctx.mode = "slow"
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": a_up["id"]}).encode(), guarded(port))
    a = ctx.app.jobs.current
    assert status == 202 and json.loads(body)["job"] == a.id
    ctx.mode = "ok"
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": b_up["id"]}).encode(), guarded(port))[0] == 202
    deadline = time.monotonic() + 20
    while ctx.app.jobs.current is a or ctx.app.jobs.current.state == "running":
        assert time.monotonic() < deadline
        time.sleep(0.02)
    b = ctx.app.jobs.current
    assert a.state == "done" and b is not a and len(b.events) == 4
    resumed = sse(port, last_id=1, job=a.id)   # a page that saw A's plan and first stage
    assert resumed == [(2, a.events[-1])] and resumed[0][1]["folder"] == str(a.out) != str(b.out)
    assert sse(port, job=a.id) == [(0, a.events[-1])]   # nothing seen yet: still A's end alone
    assert sse(port, job=b.id) == [(n, e) for n, e in enumerate(b.events)]   # the page then follows B from 0
    assert sse(port, last_id=2, job=b.id) == [(3, b.events[3])]   # a resume within B
    assert call(port, "GET", "/api/jobs/20000101-000000/events")[0] == 404   # no such job (a restart: gone)
    assert sse(port, last_id=1, job="current")[-1][1]["folder"] == str(b.out)   # `current`: whichever is current


# ------------------------------------------------------------------------------------------------ startup

def free_ports(n: int) -> list[int]:
    socks = [socket.socket() for _ in range(n)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


def test_the_self_check_moves_to_the_next_port(tmp_path):
    app = S.App(tmp_path, log=S.Log(None, console=lambda t: None))
    asked = []

    def curl(url):   # Windows' localhost: another program answers on the first port; this server on the second
        asked.append(url)
        port = int(urllib.parse.urlsplit(url).port)
        if len(asked) == 1:
            return json.dumps({"app": "songcharter", "token": "0" * 16})
        got = S.hello(port)
        return json.dumps(got) if got else None

    first, second = free_ports(2)
    servers = S.bind(app, [first, second], S.windows_check(app, curl))
    try:
        assert asked == [f"http://localhost:{first}/api/hello", f"http://localhost:{second}/api/hello"]
        assert [s.server_address for s in servers] == [("127.0.0.1", second)]
        assert app.url == f"http://localhost:{second}/"
        assert app.host_ok(f"localhost:{second}") and not app.host_ok(f"127.0.0.1:{first}")
        assert S.find_running([first, second]) == (second, S.hello(second)) and S.hello(first) is None
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()


def test_when_every_port_fails_the_fallback_address_is_allowed(tmp_path):
    """Under NAT, as before: the first free port on localhost and on the address the fallback allows (127.0.0.2 here
    stands in for WSL's NAT address, which fallback_address checks: the tests below)."""
    lines = []
    app = S.App(tmp_path, log=S.Log(None, console=lines.append))
    ports = free_ports(3)
    servers = S.bind(app, ports, S.windows_check(app, lambda url: None), lambda: ("127.0.0.2", ""))
    try:
        first = ports[0]
        assert [s.server_address for s in servers] == [("127.0.0.1", first), ("127.0.0.2", first)]
        assert app.url == f"http://127.0.0.2:{first}/"
        assert lines[-1] == ("Windows' localhost does not reach WSL here (localhostForwarding off, or the port is "
                             f"taken); using http://127.0.0.2:{first}/")
        status, _, body = call(first, "GET", "/api/hello", host=f"127.0.0.2:{first}", connect="127.0.0.2")
        assert status == 200 and json.loads(body)["token"] == app.token
        # its origin passes the guard (409: no job, not 403); localhost's still does; another port's does not
        assert call(first, "POST", "/api/jobs/current/cancel", b"", guarded(first, "127.0.0.2"),
                    host=f"127.0.0.2:{first}", connect="127.0.0.2")[0] == 409
        assert call(first, "POST", "/api/jobs/current/cancel", b"", guarded(first))[0] == 409
        assert call(first, "GET", "/api/hello", host=f"127.0.0.2:{ports[1]}")[0] == 403
        assert not app.host_ok(f"127.0.0.1:{ports[1]}")
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()
    # no address the fallback may use, or one that cannot be bound: Unreachable, and nothing left listening
    for fallback, why in ((lambda: (None, "networkingMode=mirrored ..."), "networkingMode=mirrored"),
                          (lambda: ("192.0.2.7", ""), "WSL's address 192.0.2.7 cannot be bound")):
        app = S.App(tmp_path, log=S.Log(None, console=lambda t: None))
        port = free_ports(1)[0]
        with pytest.raises(S.Unreachable, match=why):
            S.bind(app, [port], lambda port: False, fallback)
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
        assert app.url is None and not app.host_ok(f"127.0.0.1:{port}")


@pytest.mark.parametrize("mode", ["mirrored", "Mirrored", "bridged", "virtioproxy"])
def test_no_fallback_but_under_nat(mode):
    """Under mirrored networking (or any mode but NAT) the Linux side carries the PC's own addresses: none is used,
    whatever WSL's address looks like."""
    asked = []
    ip, why = S.fallback_address(mode, lambda: asked.append(1) or "172.24.5.6")
    assert ip is None and f"networkingMode={mode}" in why and "other machines can reach" in why and asked == []


@pytest.mark.parametrize("address, ok", [("172.24.5.6", True), ("172.16.0.1", True), ("172.31.255.254", True),
                                         ("172.32.0.1", False), ("172.15.255.1", False), ("192.168.1.20", False),
                                         ("10.0.0.5", False), ("127.0.0.2", False), ("x", False), (None, False)])
def test_under_nat_only_an_address_in_wsls_nat_range(address, ok):
    for mode in (None, "", "nat", "NAT"):
        ip, why = S.fallback_address(mode, lambda: address)
        assert (ip == address and why == "") if ok else ip is None, (mode, address, why)
    if address is None:
        assert "no default route" in why
    elif not ok:
        assert f"WSL's address {address} is not on WSL's own NAT network (172.16.0.0/12)" in why


def test_wsl_address_is_the_default_routes_source_not_a_bridge(tmp_path, monkeypatch):
    """hostname -I lists Docker's bridge first here; the address is the default route's source all the same."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, text in (("hostname", "172.17.0.1 172.24.5.6 "),
                       ("ip", "1.1.1.1 via 172.24.0.1 dev eth0 src 172.24.5.6 uid 1000 \n    cache ")):
        (bin_ / name).write_text(f"#!/bin/sh\necho '{text}'\n")
        (bin_ / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_))
    assert S.wsl_address() == "172.24.5.6"
    # without `ip`: the kernel's own choice for a UDP socket to 1.1.1.1 (whatever it is here), never hostname's first
    (bin_ / "ip").unlink()
    assert S.wsl_address() != "172.17.0.1"


@pytest.mark.parametrize("mode, address, why", [
    ("mirrored", "172.24.5.6", "networkingMode=mirrored in .wslconfig"),
    (None, "192.168.1.20", "WSL's address 192.168.1.20 is not on WSL's own NAT network"),
    (None, None, "WSL has no address of its own (no default route)"),
])
def test_songcharter_ui_stops_rather_than_listen_where_others_reach(tmp_path, monkeypatch, mode, address, why):
    """In WSL, with Windows' localhost failing the self-check: no fallback address may be used, so the server
    listens nowhere, says why and what to try, and exits 2 (the environment)."""
    from songcharter import wsl
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "interop_ok", lambda: True)
    monkeypatch.setattr(wsl, "windows_curl", lambda url: None)
    monkeypatch.setattr(wsl, "wslconfig", lambda: {"path": "C:\\X\\.wslconfig", "exists": True, "memory_bytes": None,
                                                   "swap_bytes": None, "localhost_forwarding": None,
                                                   "networking_mode": mode})
    monkeypatch.setattr(S, "wsl_address", lambda: address)
    bound = []
    real = S.Server

    class Recording(real):
        def __init__(self, where, app):
            bound.append(where[0])
            super().__init__(where, app)

    monkeypatch.setattr(S, "Server", Recording)
    printed = []
    monkeypatch.setattr(S, "console_line", printed.append)
    port = free_ports(1)[0]
    assert S.main(port=port, browser=False, home=home) == 2
    assert set(bound) == {"127.0.0.1"}   # never another address
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    log = next((home / "logs").glob("ui-*.log"))
    message = printed[-1]
    assert message.startswith(f"songcharter: error: Windows cannot reach this page: Windows' localhost did not answer "
                              f"on port {port}, and songcharter will not listen on another address ({why}")
    for text in ("songcharter ui --port", "in Terminal (right-click Start), type wsl --shutdown", f"Details: {log}"):
        assert text in message, text
    assert message in log.read_text(encoding="utf-8")


def test_no_free_port(tmp_path):
    app = S.App(tmp_path, log=S.Log(None, console=lambda t: None))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        with pytest.raises(S.NoPort):
            S.bind(app, [s.getsockname()[1]])
    finally:
        s.close()


def test_songcharter_ui_starts_answers_and_stops_on_sigterm(tmp_path):
    """The command itself: it binds, logs, answers; a second start finds it and exits 0; SIGTERM stops it (and the
    job it runs) within 5 s."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    port = free_ports(1)[0]
    root = Path(songcharter.__file__).resolve().parents[1]
    env = {**os.environ, "SONGCHARTER_HOME": str(home), "PYTHONPATH": str(root)}
    env.pop("WSL_DISTRO_NAME", None)
    cmd = [sys.executable, "-m", "songcharter.cli", "ui", "--no-browser", "--port", str(port)]
    server = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=tmp_path)
    try:
        deadline = time.monotonic() + 30
        while S.hello(port) is None:
            assert server.poll() is None and time.monotonic() < deadline, server.stdout.read().decode()
            time.sleep(0.1)
        second = subprocess.run([*cmd, "--from-shortcut"], env=env, capture_output=True, text=True, timeout=30)
        assert second.returncode == 0 and f"songcharter is running already: http://127.0.0.1:{port}/" in second.stdout
        assert call(port, "GET", "/api/status")[0] == 200
        t0 = time.monotonic()
        server.send_signal(signal.SIGTERM)
        assert server.wait(10) == 0 and time.monotonic() - t0 < 5
    finally:
        if server.poll() is None:
            server.kill()
    out = server.stdout.read().decode()
    assert f"songcharter is at http://127.0.0.1:{port}/" in out and "SIGTERM: stopping" in out and "stopped" in out
    log = next((home / "logs").glob("ui-*.log")).read_text(encoding="utf-8")
    assert "GET /api/status" in log and "SIGTERM: stopping" in log
    assert S.main(port=0) == 2   # a port out of range


def test_a_running_server_of_another_version_is_not_reused(tmp_path, monkeypatch, capsys):
    """After an update with the old server's window left open, the launch finds that server, whose page is the old
    version's (still saying the update is out): it opens no page, starts nothing and stops with exit 2, saying to
    close the songcharter window; the old one is left running (nothing stops a server but its window). One of this
    version is reused as before (M5-12)."""
    import http.server
    hello = {}

    class Old(http.server.BaseHTTPRequestHandler):   # a stand-in for the old version's server
        def do_GET(self):
            body = json.dumps(hello).encode() if self.path == "/api/hello" else b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    old = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Old)
    port = old.server_address[1]
    threading.Thread(target=old.serve_forever, daemon=True).start()
    opened = []
    monkeypatch.setattr(S, "open_browser", lambda url, in_wsl: opened.append(url) or True)
    monkeypatch.setattr(S.wsl, "is_wsl", lambda: False)
    home, url = tmp_path / "home", f"http://localhost:{port}/"
    this = songcharter.__version__
    try:
        for theirs, who in (("0.0.9-made-up", "songcharter 0.0.9-made-up"), (None, "another version of songcharter"),
                            ("\x1b[2J9.9", "another version of songcharter"), (7, "another version of songcharter")):
            hello.clear()
            hello.update({"app": "songcharter", "token": "0" * 16, "url": url},
                         **({} if theirs is None else {"version": theirs}))
            assert S.main(port=port, home=home, browser=theirs != 7) == 2, theirs   # --no-browser too
            got = capsys.readouterr()
            assert got.out == "" and got.err == (
                f"songcharter: error: {who} is still running ({url}), and this is songcharter {this}: close the "
                f"songcharter window (closing it stops {who}), then start songcharter again\n"), theirs
        assert opened == [] and not home.exists() and S.hello(port) == hello   # nothing started; the old one runs
        hello["version"] = this
        assert S.main(port=port, home=home) == 0
        assert capsys.readouterr().out == f"songcharter is running already: {url}\n" and opened == [url]
    finally:
        old.shutdown()
        old.server_close()


# `songcharter ui`'s main with the job's command replaced by the stand-in chart (STANDIN, mode "hang": a take that
# never ends, and a grandchild)
DRIVER = r'''
import sys
from pathlib import Path
from songcharter.ui import jobs as J, server as S
standin, home, port = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])


def command(song, out, options, threads):
    return [sys.executable, standin, "hang", str(out)]


defaults = list(J.Jobs.__init__.__defaults__)
defaults[0] = command
J.Jobs.__init__.__defaults__ = tuple(defaults)
sys.exit(S.main(port=port, browser=False, home=home))
'''


@pytest.mark.skipif(shutil.which("setsid") is None, reason="needs util-linux setsid for the console's pty")
@pytest.mark.parametrize("how", ["SIGTERM", "SIGHUP", "the window closes"])
def test_stopping_the_server_kills_the_running_charts_whole_tree(tmp_path, how):
    """The chart runs in a session of its own, so a hangup or a Ctrl+C never reaches it: only the server's stop
    path kills it. Stopped by SIGTERM, by SIGHUP, or by its console window closing (its controlling terminal is a pty
    whose other end closes: the kernel hangs it up, and every console write then fails with EIO), the server kills
    the chart and its grandchild, closes, logs "stopped" and exits 0; the song that waited behind it never starts,
    and both wait in queue.json."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    (tmp_path / "standin.py").write_text(STANDIN, encoding="utf-8")
    (tmp_path / "driver.py").write_text(DRIVER, encoding="utf-8")
    port = free_ports(1)[0]
    root = Path(songcharter.__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root)}
    env.pop("WSL_DISTRO_NAME", None)
    argv = [sys.executable, str(tmp_path / "driver.py"), str(tmp_path / "standin.py"), str(home), str(port)]
    errors = open(tmp_path / "stderr.txt", "w")
    master = None
    if how == "the window closes":   # a new session whose controlling terminal is the pty, as a console window's
        master, slave = pty.openpty()
        server = subprocess.Popen(["setsid", "-c", *argv], env=env, cwd=tmp_path, stdin=slave, stdout=slave,
                                  stderr=errors)
        os.close(slave)
    else:
        server = subprocess.Popen(argv, env=env, cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=errors,
                                  start_new_session=True)
    pids = []
    try:
        deadline = time.monotonic() + 30
        while S.hello(port) is None:
            assert server.poll() is None and time.monotonic() < deadline, (tmp_path / "stderr.txt").read_text()
            time.sleep(0.1)
        ctx = SimpleNamespace(port=port)
        status, up = upload(ctx, song(tmp_path / "s.wav"), "Song.wav")
        assert status == 200
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
        _, other = upload(ctx, song(tmp_path / "t.wav", 1.5), "Other Song.wav")   # a second song waits
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": other["id"]}).encode(), guarded(port))[0] == 202
        deadline = time.monotonic() + 30
        while not pids:
            assert time.monotonic() < deadline
            events = json.loads(call(port, "GET", "/api/jobs/current")[2])["events"]
            pids = next((e["pids"] for e in events if e["event"] == "take"), [])
            time.sleep(0.05)
        assert all(proc.alive(p) for p in pids)
        if master is not None:
            os.close(master)
            master = None
        else:
            server.send_signal(getattr(signal, how))
        code = server.wait(15)
        assert code == 0, (tmp_path / "stderr.txt").read_text()
        assert not any(proc.alive(p) for p in pids)   # the chart and its grandchild, by pid
        log = next((home / "logs").glob("ui-*.log")).read_text(encoding="utf-8")
        assert "stopping" in log and "cancelled (exit -15)" in log and log.rstrip().endswith("stopped")
        # the queue stops with it (Queue.shutdown): both songs wait for Carry on, and the waiting one never started
        # (the v0.5.0 review's tests-2; break: the stop path calling Jobs.shutdown, v0.4's call: the waiting song
        # starts as the first is killed and charts on with no window, the first recorded as cancelled)
        entries = json.loads(J.queue_path(home).read_text(encoding="utf-8"))["entries"]
        assert [(e["state"], e["job"]) for e in entries] == [("waiting", None), ("waiting", None)]
        assert log.count(": started on ") == 1
    finally:
        if master is not None:
            os.close(master)
        if server.poll() is None:
            server.kill()
        for p in pids:
            if proc.alive(p):
                os.kill(p, signal.SIGKILL)
        errors.close()


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc (Linux)")
def test_a_chart_left_by_a_server_killed_outright_is_stopped_at_the_next_start(tmp_path):
    """A second advisor's finding 7: SIGKILL (a crash) gives the server no chance to clean up, and the chart, in a
    session of its own, runs on under init. The next start stops it, and its grandchild, before it reads the queue
    (chart.pid), so Carry on never starts a second chart on the same work folder; the song waits, paused (break:
    _main without jobs.stop_orphan: the chart still runs after the restart)."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    (tmp_path / "standin.py").write_text(STANDIN, encoding="utf-8")
    (tmp_path / "driver.py").write_text(DRIVER, encoding="utf-8")
    port = free_ports(1)[0]
    root = Path(songcharter.__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root)}
    env.pop("WSL_DISTRO_NAME", None)
    argv = [sys.executable, str(tmp_path / "driver.py"), str(tmp_path / "standin.py"), str(home), str(port)]

    def serve():
        server = subprocess.Popen(argv, env=env, cwd=tmp_path, stdout=subprocess.DEVNULL,
                                  stderr=open(tmp_path / "stderr.txt", "a"), start_new_session=True)
        deadline = time.monotonic() + 30
        while S.hello(port) is None:
            assert server.poll() is None and time.monotonic() < deadline, (tmp_path / "stderr.txt").read_text()
            time.sleep(0.1)
        return server

    servers, pids = [serve()], []
    try:
        ctx = SimpleNamespace(port=port)
        _, up = upload(ctx, song(tmp_path / "s.wav"), "Song.wav")
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
        deadline = time.monotonic() + 30
        while not pids:
            assert time.monotonic() < deadline
            events = json.loads(call(port, "GET", "/api/jobs/current")[2])["events"]
            pids = next((e["pids"] for e in events if e["event"] == "take"), [])
            time.sleep(0.05)
        assert json.loads(J.pid_path(home).read_text(encoding="utf-8"))["pid"] == pids[0]
        servers[0].kill()   # SIGKILL: no clean-up
        servers[0].wait(10)
        time.sleep(0.5)
        assert all(proc.alive(p) for p in pids)   # the orphan, as the finding found it
        servers.append(serve())   # started again
        deadline = time.monotonic() + 15
        while any(proc.alive(p) for p in pids) or J.pid_path(home).exists():   # stopped once its port was bound
            assert time.monotonic() < deadline, [proc.alive(p) for p in pids]
            time.sleep(0.05)
        q = json.loads(call(port, "GET", "/api/queue")[2])
        assert [e["state"] for e in q["entries"]] == ["waiting"] and q["paused"] == "restart"
        log = "".join(f.read_text(encoding="utf-8") for f in (home / "logs").glob("ui-*.log"))
        assert f"pid {pids[0]}) was stopped" in log
    finally:
        for server in servers:
            if server.poll() is None:
                server.send_signal(signal.SIGTERM)
                try:
                    server.wait(15)
                except subprocess.TimeoutExpired:
                    server.kill()
        for p in pids:
            if proc.alive(p):
                os.kill(p, signal.SIGKILL)


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc (Linux)")
def test_a_second_start_that_cannot_bind_never_stops_a_live_songcharters_chart(tmp_path, monkeypatch):
    """The v0.5.0 re-review's R1: a second start that did not find the running songcharter (its hello slower than
    0.5 s on a PC deep in swap, or another --port) finds it by the home's lock. One of an older version has no lock:
    then the start that cannot bind its ports exits 2 and leaves that songcharter's chart running: the orphan check runs only once the port is bound, and spares a chart whose server is alive
    (breaks: jobs.stop_orphan before bind; the server not checked)."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    (tmp_path / "standin.py").write_text(STANDIN, encoding="utf-8")
    (tmp_path / "driver.py").write_text(DRIVER, encoding="utf-8")
    port = free_ports(1)[0]
    env = {**os.environ, "PYTHONPATH": str(Path(songcharter.__file__).resolve().parents[1])}
    env.pop("WSL_DISTRO_NAME", None)
    server = subprocess.Popen([sys.executable, str(tmp_path / "driver.py"), str(tmp_path / "standin.py"), str(home),
                               str(port)], env=env, cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True)
    pids = []
    try:
        deadline = time.monotonic() + 30
        while S.hello(port) is None:
            assert server.poll() is None and time.monotonic() < deadline
            time.sleep(0.1)
        ctx = SimpleNamespace(port=port)
        _, up = upload(ctx, song(tmp_path / "s.wav"), "Song.wav")
        assert call(port, "POST", "/api/jobs", json.dumps({"upload": up["id"]}).encode(), guarded(port))[0] == 202
        while not pids:
            assert time.monotonic() < deadline + 30
            events = json.loads(call(port, "GET", "/api/jobs/current")[2])["events"]
            pids = next((e["pids"] for e in events if e["event"] == "take"), [])
            time.sleep(0.05)
        monkeypatch.setattr(S, "find_running", lambda ports: None)   # its hello missed the timeout
        monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
        from songcharter import wsl
        monkeypatch.setattr(wsl, "is_wsl", lambda: False)
        asked = []
        real = S.stop_orphan
        monkeypatch.setattr(S, "stop_orphan", lambda *a, **k: asked.append(a) or real(*a, **k))
        assert S.main(port=port, browser=False, home=home) == 0   # the page that runs
        assert asked == [] and all(proc.alive(p) for p in pids) and J.pid_path(home).exists()
        monkeypatch.setattr(S.HomeLock, "take", lambda lock: True)
        assert S.main(port=port, browser=False, home=home) == 2   # its port is taken
        assert asked == [] and all(proc.alive(p) for p in pids) and J.pid_path(home).exists()
        assert J.stop_orphan(home, timeout=1) is None and all(proc.alive(p) for p in pids)   # its server is alive
    finally:
        server.send_signal(signal.SIGTERM)
        try:
            server.wait(15)
        except subprocess.TimeoutExpired:
            server.kill()
        for p in pids:
            if proc.alive(p):
                os.kill(p, signal.SIGKILL)


# ------------------------------------------------------------------------------------------------ after the build (M4-06)

# a chart's end as the page sees it: the song folder's four files, a work folder with pipeline.json and the preview's
# pictures, and the result event; with --lyrics=/dev/fd/<n>, the text read as `songcharter chart` reads it (its
# SHA-256 and word count reported: proof it came whole, with no word of it). Mode "linger": after the result, the
# process exits only once work/release exists (a real chart's interpreter takes a second or more to exit)
BUILT = r'''
import hashlib, json, sys, time
from pathlib import Path
mode, out, work = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
given = next((a[len("--lyrics="):] for a in sys.argv if a.startswith("--lyrics=")), None)

def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n")
    sys.stderr.flush()

ev(event="plan", stages=["decode", "lyrics", "assemble", "preview"])
sha = None
if given is not None:
    from songcharter.cli import read_lyrics
    text = read_lyrics(Path(given))
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    ev(event="warning", text=f"lyrics: {len(text.split())} words from {given}")
ok = mode != "fail"
out.mkdir(parents=True, exist_ok=True)
(out / "notes.chart").write_text("[Song]\n{\n}\n", encoding="utf-8")
(out / "song.ini").write_text("[song]\nname = x\ncharter = songcharter\n", encoding="utf-8")
(out / "song.ogg").write_bytes(b"OggS" + bytes(64))
(out / "report.json").write_text(json.dumps({"gate": {"ok": ok}}), encoding="utf-8")
stems = None
if "--stems" in sys.argv:   # M8-12: the six stems beside the song folder
    stems = out.with_name(out.name + " (stems)")
    stems.mkdir(parents=True, exist_ok=True)
    for name in ("drums", "bass", "guitar", "piano", "vocals", "other"):
        (stems / f"{name}.flac").write_bytes(b"fLaC" + name.encode() * 50)
preview = work / "preview"
preview.mkdir(parents=True, exist_ok=True)
for name in ("overview.png", "page_01.png", "page_02.png", "flags.txt", "page_1.png"):
    (preview / name).write_bytes(b"\x89PNG\r\n\x1a\n" + name.encode())
(work / "pipeline.json").write_text(json.dumps({
    "preview": {"ok": True, "flags": ["guitar: gap 0:12.0-0:16.0 (2 measures)"], "remarks": ["no Hard level"]},
    **({"lyrics": {"given": True, "added": True, "words": 5, "chart": {"phrases": 2},
                   "confidence": {"median": 0.2, "low": True}}} if given else {})}), encoding="utf-8")
ev(event="result", ok=ok, exit=0 if ok else 1, folder=str(out), work=str(work), preview=str(preview),
   summary="gate: OK" if ok else "gate: FAILED", lyrics_sha256=sha, stems=str(stems) if stems else None)
deadline = time.monotonic() + 30
while mode == "linger" and not (work / "release").exists() and time.monotonic() < deadline:
    time.sleep(0.02)
'''
LYRICS = "zorp blen-dak\nquiv\n\n[Glorp]\nsmee plin\n"
LYRIC_WORDS = ("zorp", "blen", "dak", "quiv", "Glorp", "smee", "plin")


@pytest.fixture
def finished(tmp_path, monkeypatch):
    """A server whose jobs run BUILT (mode "ok" or "fail"), not in WSL, with an uploaded song; `run(options)` charts
    it and waits for the end."""
    from songcharter import wsl
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    script = tmp_path / "built.py"
    script.write_text(BUILT, encoding="utf-8")
    root = Path(songcharter.__file__).resolve().parents[1]
    ctx = SimpleNamespace(mode="ok", lines=[], home=home, work=tmp_path / "work", commands=[])

    def command(song, out, options, threads):
        return [sys.executable, str(script), ctx.mode, str(out), str(ctx.work)] + ["--stems"] * options.stems

    jobs = J.Jobs(home, command=command, env={**os.environ, "PYTHONPATH": str(root)})
    app = S.App(home, jobs=jobs, log=S.Log(home / "ui.log", console=ctx.lines.append), report=lambda: DOCTOR)
    servers = S.bind(app, [0])
    ctx.app, ctx.port = app, servers[0].server_address[1]
    status, ctx.upload = upload(ctx, song(tmp_path / "s.wav"), "Song.wav")
    assert status == 200

    def run(options=None, code=202):
        status, _, body = call(ctx.port, "POST", "/api/jobs", json.dumps({"upload": ctx.upload["id"],
                                                                         "options": options or {}}).encode(),
                               guarded(ctx.port))
        assert status == code, body
        if code != 202:
            return json.loads(body)
        job = wait_state(ctx, "done")
        ctx.commands.append(job.command)
        return job

    ctx.run = run
    yield ctx
    app.jobs.shutdown()
    for s in servers:
        s.shutdown()
        s.server_close()


def post(ctx, path, value=None):
    status, headers, body = call(ctx.port, "POST", path, b"" if value is None else json.dumps(value).encode(),
                                 guarded(ctx.port))
    return status, json.loads(body) if body else None


def get(ctx, path):
    status, headers, body = call(ctx.port, "GET", path)
    return status, headers, body


def test_the_results_and_the_preview_by_exact_name_only(finished):
    ctx = finished
    for path in ("/api/jobs/current/results", "/api/jobs/current/preview/overview.png"):
        assert get(ctx, path)[0] == 404   # no job yet
    job = ctx.run()
    status, _, body = get(ctx, "/api/jobs/current/results")
    res = json.loads(body)
    assert status == 200 and res["ok"] is True and res["installable"] is True and res["lyrics"] is None
    assert res["name"] == job.out.name and res["folder"] == str(job.out)
    base = "/api/jobs/current/preview/"
    assert res["preview"] == {"overview": base + "overview.png", "pages": [base + "page_01.png", base + "page_02.png"],
                              "flags": ["guitar: gap 0:12.0-0:16.0 (2 measures)"], "remarks": ["no Hard level"],
                              "page_s": 60.0, "at": [{"part": "guitar", "start": 12.0, "page": 1}]}
    for name in ("overview.png", "page_01.png", "page_02.png"):
        status, headers, body = get(ctx, base + name + "?job=1")
        assert status == 200 and headers["Content-Type"] == "image/png" and secure(headers)
        assert body == b"\x89PNG\r\n\x1a\n" + name.encode()
    for name in ("page_100.png", "page_11.png"):   # a song over 99 minutes: in page order, not by name
        (ctx.work / "preview" / name).write_bytes(b"\x89PNG")
    pages = json.loads(get(ctx, "/api/jobs/current/results")[2])["preview"]["pages"]
    assert [p[len(base):] for p in pages] == ["page_01.png", "page_02.png", "page_11.png", "page_100.png"]
    for name in ("flags.txt", "page_1.png", "page_03.png", "overview.PNG", "overview.png.exe", "../pipeline.json",
                 "..%2Fpipeline.json", "%2e%2e%2fpipeline.json", "", "preview/overview.png", "..\\overview.png",
                 "overview.png%00", "/etc/passwd"):
        assert get(ctx, base + name)[0] == 404, name


def test_the_results_name_the_song_and_say_what_is_not_in_the_chart(finished):
    """The song's own title and artist from the chart's song.ini (its folder's name is `name`), else the result
    event's; and `left_out`, the warnings that name a part or a level that is not there, in plain words: from
    report.json and pipeline.json, the technical ones left where they are; no warnings, or a damaged record: none."""
    ctx = finished
    job = ctx.run()

    def res():
        return json.loads(get(ctx, "/api/jobs/current/results")[2])

    assert (res()["title"], res()["artist"], res()["left_out"]) == ("x", None, [])
    (job.out / "song.ini").write_text("[song]\nname = Wait... What? (Live)\nartist = AC/DB\n", encoding="utf-8")
    report, record = job.out / "report.json", ctx.work / "pipeline.json"
    technical = "part guitar_1: 12 Expert onsets where the guitar stem is silent (0:10, 0:12)"
    report.write_text(json.dumps({"gate": {"ok": True}, "warnings": [
        technical, "drums: no Medium level, none of the part's notes fit it",
        "drums: no Easy level, none of the part's notes fit it"]}), encoding="utf-8")
    record.write_text(json.dumps({"warnings": [
        "bass: the engine found no notes (is the bass silent?): the part is left out", "CUDA moved"]}), encoding="utf-8")
    assert (res()["title"], res()["artist"]) == ("Wait... What? (Live)", "AC/DB")
    assert res()["left_out"] == [
        "The bass part is not in this chart: songcharter heard no bass in the song.",
        "There is no Medium or Easy level for the drums part: it has too few notes to make them."]
    for bad in ("[]", '{"warnings": 3}', '{"warnings": [null, 4]}', "{"):
        report.write_text(bad, encoding="utf-8")
        record.write_text(bad, encoding="utf-8")
        assert res()["left_out"] == [], bad
    (job.out / "song.ini").unlink()
    job.result().update(title="From The Event", artist="Band")
    assert (res()["title"], res()["artist"]) == ("From The Event", "Band")


def test_no_preview_says_why(finished, tmp_path):
    ctx = finished
    ctx.run({"preview": False})
    pipeline = ctx.work / "pipeline.json"
    for record, why in (({"ok": False, "skipped": "turned off"}, "it was turned off in the options"),
                        ({"ok": False, "skipped": "ModuleNotFoundError: x"}, "it needs matplotlib and librosa"),
                        ({"ok": False, "error": "ValueError: y"}, "it failed (ValueError: y)")):
        pipeline.write_text(json.dumps({"preview": record}), encoding="utf-8")
        (ctx.work / "preview" / "overview.png").unlink(missing_ok=True)
        res = json.loads(get(ctx, "/api/jobs/current/results")[2])
        assert res["preview"]["why"].startswith(why), res["preview"]


def test_the_zip_export_and_its_download(finished):
    ctx = finished
    job = ctx.run({"artist": "Fixture Band", "title": "Wait... What (Live)"})
    assert job.out.name == "Fixture Band - Wait... What (Live)"
    status, answer = post(ctx, "/api/jobs/current/export/zip")
    name = f"{job.out.name}.zip"
    assert status == 200 and answer == {"url": "/api/exports/" + urllib.parse.quote(name, safe=""), "name": name,
                                        "windows_path": None}
    assert sorted(p.name for p in (ctx.home / "exports").iterdir()) == [name]
    status, headers, body = get(ctx, answer["url"])
    assert status == 200 and headers["Content-Type"] == "application/zip" and secure(headers)
    assert headers["Content-Disposition"] == (f'attachment; filename="{name}"; '
                                              f"filename*=UTF-8''{urllib.parse.quote(name, safe='')}")
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        assert sorted(z.namelist()) == sorted(f"{job.out.name}/{f}" for f in
                                              ("notes.chart", "song.ini", "song.ogg", "report.json"))
    (ctx.home / "ui.json").write_text("{}", encoding="utf-8")
    (ctx.home / "exports" / ".x.zip.part").write_text("x")
    (ctx.home / "exports" / "sub").mkdir()
    (ctx.home / "exports" / "sub" / "y.zip").write_text("x")
    for bad in ("missing.zip", "../ui.json", "..%2Fui.json", "%2e%2e%2fui.json", "..", "sub%2Fy.zip", "sub/y.zip",
                "sub%5Cy.zip", ".x.zip.part", f"{urllib.parse.quote(name)}%00", urllib.parse.quote(job.out.name),
                "", "%2Fetc%2Fpasswd.zip"):
        assert get(ctx, "/api/exports/" + bad)[0] == 404, bad


STEM_NAMES = ["bass.flac", "drums.flac", "guitar.flac", "other.flac", "piano.flac", "vocals.flac"]


def test_the_stems_download(finished):
    """M8-12: a run with the stems shows them in its results and "Download the stems" zips their folder, stored
    without compression, a gate that failed too; without them, or once they are gone, 400 with why (break: the route
    zipping the song folder, or the results not naming the stems)."""
    import io
    import zipfile
    ctx = finished
    ctx.run()
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["stems"] is None
    status, answer = post(ctx, "/api/jobs/current/export/stems")
    assert status == 400 and answer["error"] == "this chart was made without the stems"
    job = ctx.run({"stems": True})
    assert "--stems" in job.command
    folder = job.out.with_name(job.out.name + " (stems)")
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["stems"] == {"name": folder.name, "files": STEM_NAMES,
                            "bytes": sum((folder / f).stat().st_size for f in STEM_NAMES)}
    status, answer = post(ctx, f"/api/jobs/{job.id}/export/stems")   # by its id, as the Look's screen asks
    name = f"{folder.name}.zip"
    assert status == 200 and answer["name"] == name and answer["url"] == "/api/exports/" + urllib.parse.quote(name)
    status, headers, body = get(ctx, answer["url"])
    assert status == 200 and headers["Content-Disposition"].startswith("attachment;")
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        assert sorted(z.namelist()) == [f"{folder.name}/{f}" for f in STEM_NAMES]
        assert {i.compress_type for i in z.infolist()} == {zipfile.ZIP_STORED}
        assert z.read(f"{folder.name}/piano.flac") == (folder / "piano.flac").read_bytes()
    # sent, it is gone: no second copy of the stems in exports/ (M8-12's review); one never fetched goes with the next.
    # The server deletes it once the response is sent, which the client can finish reading first: waited for (the
    # race was the test's, under the full suite's load, M8-13)
    deadline = time.monotonic() + 5
    while list((ctx.home / "exports").glob("*.zip")) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not list((ctx.home / "exports").glob("*.zip")) and get(ctx, answer["url"])[0] == 404
    post(ctx, f"/api/jobs/{job.id}/export/stems")
    post(ctx, "/api/jobs/current/export/zip")   # the song's own zip stays: it is small
    (ctx.home / "exports" / "Other Song (stems).zip").write_bytes(b"PK")   # another song's, never fetched
    assert post(ctx, f"/api/jobs/{job.id}/export/stems")[0] == 200
    assert sorted(p.name for p in (ctx.home / "exports").glob("*.zip")) == sorted([f"{job.out.name}.zip", name])
    ctx.mode = "fail"
    job = ctx.run({"stems": True})
    assert post(ctx, "/api/jobs/current/export/zip")[0] == 400   # not the chart: it failed its check
    assert post(ctx, "/api/jobs/current/export/stems")[0] == 200   # the stems do not depend on it
    shutil.rmtree(folder)
    status, answer = post(ctx, "/api/jobs/current/export/stems")
    assert status == 400 and answer["error"] == f"the stems are not in {folder} any more"
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["stems"] is None
    # asked for and not saved (the disk filled): the results say why, from pipeline.json
    pipeline = json.loads((ctx.work / "pipeline.json").read_text(encoding="utf-8"))
    pipeline["stems"] = {"saved": False, "why": "The disk ran out of room ..."}
    (ctx.work / "pipeline.json").write_text(json.dumps(pipeline), encoding="utf-8")
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["stems"] == {"why": "The disk ran out of room ..."}


STEMS_TAIL = r"""
const out = {};
els.options.elements.stems.checked = true;
out.options = ctx.readOptions();
ctx.stemsSize([{ seconds: 240 }]);
out.one = els["stems-size"].textContent;
ctx.stemsSize([{ seconds: 120 }, { seconds: 60 }]);
out.many = els["stems-size"].textContent;
ctx.stemsSize([{ seconds: 120 }, {}]);
out.unknown = els["stems-size"].textContent;
ctx.renderStems({ name: "Made-Up Band - Song (stems)", files: ["a", "b", "c", "d", "e", "f"], bytes: 181e6 });
out.shown = { box: els["stems-box"].hidden, line: els["stems-line"].textContent };
const asked = [];
ctx.fetch = async (path, init) => {
  asked.push(`${init.method} ${path}`);
  return { status: 200, json: async () => ({ url: "/api/exports/S%20(stems).zip", name: "S (stems).zip" }) };
};
document.createElement = (tag) => Object.assign(node(tag), { click() { asked.push(`click ${this.href}`); },
  remove() {} });
document.body = { append() {} };
vm.runInContext('state.shown = "20261109-101500"', ctx);
ctx.exportStems().then(() => {
  out.asked = asked;
  out.msg = els["stems-msg"].textContent;
  ctx.renderStems(null);
  out.none = els["stems-box"].hidden;
  ctx.renderStems({ why: "The disk ran out of room." });
  out.why = { box: els["stems-box"].hidden, line: els["stems-line"].textContent, button: els["stems-zip"].hidden };
  console.log(JSON.stringify(out));
});
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_offers_the_stems_and_their_download(tmp_path):
    """The page (app.js in node): the options carry `stems` and `one_audio`; the form says how much disk the stems
    take for the song's length (190 MB for 4 minutes); the Done screen shows them and "Download the stems" asks for
    this song's zip by its job (break: the option not sent, or the button asking for the song folder's zip)."""
    files = S.static_files()
    script = tmp_path / "stems.cjs"
    script.write_text(PICTURES_PAGE.split("const out = {};")[0] + STEMS_TAIL, encoding="utf-8")   # its stand-in DOM
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["options"]["stems"] is True and out["options"]["one_audio"] is False
    assert out["one"] == "About 191 MB of disk for this song."
    assert out["many"] == "About 143 MB of disk for these songs."
    assert out["unknown"] == "About 190 MB of disk for a 4-minute song."
    assert out["shown"] == {"box": False, "line": '6 instruments as lossless files (181 MB), in the folder "Made-Up '
                                                  'Band - Song (stems)" beside the song\'s. Piano and "other" come out '
                                                  'the least clean.'}
    assert out["asked"] == ["POST /api/jobs/20261109-101500/export/stems", "click /api/exports/S%20(stems).zip"]
    assert out["msg"].startswith("The zip is S (stems).zip: your browser saves it") and out["none"] is True
    assert out["why"] == {"box": False, "line": "The disk ran out of room.", "button": True}
    html = files["index.html"].decode()
    assert '<input type="checkbox" name="stems"> Also save the separated instruments (stems)</label>' in html
    assert '<input type="checkbox" name="one_audio"> One audio file: the music does not drop out on a miss</label>' in html
    assert '<button type="button" id="stems-zip" class="plain">Download the stems</button>' in html
    assert html.index('id="stems-box"') > html.index('id="export-box"')   # outside it: a failed gate has them too


def test_clone_hero_through_the_api(finished, tmp_path, monkeypatch):
    """No folder known; a missing one refused (400); one saved; install (200), again (200, `already`: nothing written),
    another chart of the song (409, ours), a replace (200, the older chart in replaced/). The install route takes no
    path from the page."""
    ctx = finished
    job = ctx.run()
    status, _, body = get(ctx, "/api/clonehero")
    assert status == 200 and json.loads(body) == {"folder": None, "windows_path": None, "source": "not found",
                                                  "under_onedrive": None, "missing": None, "guess": None}
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": False})
    assert status == 400 and "no Clone Hero Songs folder is known" in answer["error"]
    assert answer["songs"] == "not found" and answer["missing"] is None
    songs = tmp_path / "Jörg's Söngs" / "Clone Hero" / "Songs"
    for value, why in (({"folder": str(songs)}, "does not exist"), ({"folder": 7}, "as text"), ({}, "as text"),
                       ({"folder": "Songs"}, "not a whole path")):
        status, answer = post(ctx, "/api/clonehero", value)
        assert status == 400 and why in answer["error"], value
    assert not (ctx.home / "ui.json").exists()
    songs.mkdir(parents=True)
    status, answer = post(ctx, "/api/clonehero", {"folder": str(songs)})
    assert status == 200 and answer["folder"] == str(songs) and answer["source"] == "saved"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": False, "folder": str(elsewhere),
                                                              "path": str(elsewhere)})
    target = songs / job.out.name
    assert status == 200 and answer == {"installed": str(target), "windows_path": None, "already": False,
                                        "replaced": None, "note": None, "version": 1}   # M8-14: the version installed
    assert sorted(p.name for p in target.iterdir()) == ["notes.chart", "report.json", "song.ini", "song.ogg"]
    assert list(elsewhere.iterdir()) == []
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": False})
    assert status == 200 and answer["already"] is True and answer["installed"] == str(target)
    with (job.out / "notes.chart").open("a") as f:   # another chart of the song
        f.write("\n")
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": False})
    assert status == 409 and answer["exists"] is True and answer["ours"] is True and answer["folder"] == str(target)
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": True})
    assert status == 200 and answer["installed"] == str(target)
    replaced = Path(answer["replaced"])
    assert replaced.parent.parent == ctx.home / "replaced" and (replaced / "report.json").is_file()
    assert sorted(p.name for p in songs.iterdir()) == [job.out.name]
    # "Open folder": only the installed song's folder and the exports folder; outside WSL nothing opens
    opened = []
    from songcharter import wsl
    monkeypatch.setattr(wsl, "open_url", opened.append)
    assert post(ctx, "/api/open", {"what": "song"}) == (200, {"opened": False, "path": str(target),
                                                              "windows_path": None})
    status, answer = post(ctx, "/api/open", {"what": "exports"})
    assert status == 200 and answer["path"] == str(ctx.home / "exports") and opened == []
    for what in ("/etc", str(target), None, "replaced"):   # "replaced" needs the chart whose install it was
        assert post(ctx, "/api/open", {"what": what})[0] == 400, what
    status, answer = post(ctx, "/api/open", {"what": "replaced", "job": "current"})
    assert status == 200 and answer["path"] == str(replaced)
    assert post(ctx, "/api/open", {"what": "replaced", "job": str(replaced)})[0] == 400


def test_open_folder_in_wsl_runs_explorer_on_the_windows_path(finished, tmp_path, monkeypatch):
    from songcharter import wsl
    ctx = finished
    ctx.run()
    assert post(ctx, "/api/open", {"what": "song"})[0] == 400   # nothing installed from this page yet
    songs = tmp_path / "mnt" / "c" / "Songs"
    songs.mkdir(parents=True)
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    assert post(ctx, "/api/jobs/current/install", {})[0] == 200
    monkeypatch.setattr(wsl, "MNT_C", tmp_path / "mnt" / "c")
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "distro", lambda: "Ubuntu")
    opened = []
    monkeypatch.setattr(wsl, "open_url", lambda target: opened.append(target) or True)
    status, answer = post(ctx, "/api/open", {"what": "song"})
    name = ctx.app.installed.name
    assert status == 200 and answer["opened"] is True and opened == [f"C:\\Songs\\{name}"]
    status, answer = post(ctx, "/api/open", {"what": "exports"})
    assert answer["windows_path"] == "\\\\wsl.localhost\\Ubuntu" + str(ctx.home / "exports").replace("/", "\\")
    assert opened[-1] == answer["windows_path"]


def test_a_blocked_install_answers_403_with_the_zip(finished, tmp_path, monkeypatch):
    from songcharter import clonehero, wsl
    ctx = finished
    job = ctx.run()
    songs = tmp_path / "OneDrive" / "Documents" / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200

    def refused(src, dst):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(clonehero, "copy_contents", refused)
    monkeypatch.setattr(wsl, "onedrive_roots", lambda: [tmp_path / "OneDrive"])
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": False})
    name = f"{job.out.name}.zip"
    assert status == 403 and answer["blocked"] is True and answer["under_onedrive"] is True
    assert answer["zip_url"] == "/api/exports/" + urllib.parse.quote(name, safe="")
    assert "Permission denied" in answer["why"] and list(songs.iterdir()) == []
    assert get(ctx, answer["zip_url"])[0] == 200
    # a folder of that name that songcharter did not make: 409, and a replace of it too
    monkeypatch.undo()
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    other = songs / job.out.name
    other.mkdir()
    (other / "song.ini").write_text("[song]\ncharter = Someone\n", encoding="utf-8")
    for replace in (False, True):
        status, answer = post(ctx, "/api/jobs/current/install", {"replace": replace})
        assert status == 409 and answer["ours"] is False, replace
    assert sorted(p.name for p in other.iterdir()) == ["song.ini"]


def test_the_done_screen_can_install_while_the_chart_is_still_exiting(finished, tmp_path):
    """The release gate's finding: the page asks for the results the moment it reads the `result` event (app.js),
    and the chart's process exits a second or more later (the interpreter's teardown, a CUDA context on a GPU). The
    job then counts as finished: its results are installable, and the zip and the install work, all while its state
    is still running (the stand-in exits only when this test lets it)."""
    ctx = finished
    ctx.mode = "linger"
    songs = tmp_path / "Songs"
    songs.mkdir()
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    status, _, body = call(ctx.port, "POST", "/api/jobs", json.dumps({"upload": ctx.upload["id"]}).encode(),
                           guarded(ctx.port))
    assert status == 202, body
    conn = http.client.HTTPConnection("127.0.0.1", ctx.port, timeout=30)
    try:
        conn.request("GET", "/api/jobs/current/events", headers={"Host": f"127.0.0.1:{ctx.port}"})
        for line in conn.getresponse():   # the stream as app.js follows it, up to the result event
            if line.startswith(b"data: ") and json.loads(line[6:])["event"] == "result":
                break
        res = json.loads(get(ctx, "/api/jobs/current/results")[2])
        assert res["state"] == "running" and res["ok"] is True and res["installable"] is True, res
        status, answer = post(ctx, "/api/jobs/current/export/zip")
        assert status == 200 and answer["name"] == f"{res['name']}.zip", answer
        status, answer = post(ctx, "/api/jobs/current/install", {"replace": False})
        assert status == 200 and answer["installed"] == str(songs / res["name"]), answer
        assert ctx.app.jobs.current.state == "running"   # all of it before the chart's process ended
    finally:
        (ctx.work / "release").write_text("go", encoding="utf-8")
        conn.close()
    assert wait_state(ctx, "done").returncode == 0


def test_a_chart_that_failed_its_gate_is_not_exported_or_installed(finished, tmp_path):
    ctx = finished
    ctx.mode = "fail"
    ctx.run()
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["ok"] is False and res["installable"] is False and res["preview"]["overview"]
    songs = tmp_path / "Songs"
    songs.mkdir()
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    for path in ("/api/jobs/current/export/zip", "/api/jobs/current/install"):
        status, answer = post(ctx, path, {})
        assert status == 400 and "did not pass its check" in answer["error"], path
    assert list(songs.iterdir()) == [] and not (ctx.home / "exports").exists()


def test_the_diagnostics_download(finished):
    from songcharter import diagnostics
    ctx = finished
    ctx.run()
    status, headers, body = get(ctx, "/api/diagnostics")
    assert status == 200 and headers["Content-Type"] == "application/zip" and secure(headers)
    assert headers["Content-Disposition"].startswith('attachment; filename="songcharter-diagnostics-')
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        names = z.namelist()
        assert {"MANIFEST.txt", "doctor.json", "doctor-now.json", "clonehero.json"} <= set(names)
        assert json.loads(z.read("doctor-now.json")) == DOCTOR
        assert any(n.startswith("logs/job-") for n in names)
        for n in names:
            assert diagnostics.refused(n, z.read(n)) is None, n


def _memfds() -> list[str]:
    out = []
    for fd in os.listdir("/proc/self/fd"):
        try:
            out.append(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            pass
    return [x for x in out if "songcharter-lyrics" in x]


def test_pasted_lyrics_go_only_into_the_chart(finished):
    """The box's text reaches the chart whole (the child reads it as `songcharter chart --lyrics` does), and no word of
    it is in the command line, a log, an event, a record, an answer, ui.json or the diagnostics bundle."""
    import hashlib
    ctx = finished
    job = ctx.run({"lyrics": LYRICS})
    result = job.result()
    assert result["lyrics_sha256"] == hashlib.sha256(LYRICS.encode("utf-8")).hexdigest()
    assert job.options.lyrics == LYRICS and "lyrics=" not in repr(job.options) and LYRICS not in repr(job)
    flag = [a for a in job.command if a.startswith("--lyrics=")]
    assert len(flag) == 1 and flag[0].startswith("--lyrics=/dev/fd/")
    assert _memfds() == []   # the server closed its copy of the memory file
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["lyrics"] == {"given": True, "added": True, "words": 5, "phrases": 2, "why": None, "low": True}
    texts = [get(ctx, p)[2] for p in ("/api/jobs/current", "/api/status", "/api/jobs/current/results")]
    snap = json.loads(texts[0])
    assert snap["options"]["lyrics"] is True and any(e["event"] == "warning" and "6 words from /dev/fd/" in e["text"]
                                                     for e in snap["events"])
    texts.append(get(ctx, "/api/diagnostics")[2])
    import io
    import zipfile
    with zipfile.ZipFile(io.BytesIO(texts[-1])) as z:
        texts += [z.read(n) for n in z.namelist()]
    texts += [p.read_bytes() for p in ctx.home.rglob("*") if p.is_file() and p.suffix != ".zip"]
    texts.append("\n".join(ctx.lines).encode())
    texts.append(json.dumps(job.events).encode())
    for data in texts:
        assert not any(w.encode() in data for w in LYRIC_WORDS), data[:300]
    assert (ctx.home / "ui.log").is_file() and list((ctx.home / "logs").glob("job-*.log"))
    # blank is none; a text with no word, or not text, is refused without quoting it
    job = ctx.run({"lyrics": "  \n\t\n"})
    assert job.options.lyrics is None and not any(a.startswith("--lyrics") for a in job.command)
    assert json.loads(get(ctx, "/api/jobs/current")[2])["options"]["lyrics"] is False
    for value, why in (("[Glorp]\n\n", "the lyrics hold no word to time"), (["zorp blen"], "lyrics is text, not a list"),
                       ({"zorp": 1}, "lyrics is text, not a dict")):
        answer = ctx.run({"lyrics": value}, code=400)
        assert answer["error"] == why and not any(w in answer["error"] for w in LYRIC_WORDS)


def test_a_blocked_replace_names_where_the_older_chart_is(finished, tmp_path, monkeypatch):
    """The rename into place and the put-back both refused: the 403 names the .old folder the older chart stays in,
    and the next install moves it to replaced/."""
    from songcharter import clonehero
    ctx = finished
    job = ctx.run()
    songs = tmp_path / "Songs"
    songs.mkdir()
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    assert post(ctx, "/api/jobs/current/install", {})[0] == 200

    def refused(src, dst):
        if not Path(dst).name.endswith(".old"):   # the rename aside goes through; into place and back do not
            raise PermissionError(13, "Permission denied")
        os.rename(src, dst)

    with (job.out / "notes.chart").open("a") as f:   # another chart of the song
        f.write("\n")
    real = clonehero.install
    monkeypatch.setattr(clonehero, "install", lambda *a, **k: real(*a, rename=refused, sleep=lambda s: None, **k))
    status, answer = post(ctx, "/api/jobs/current/install", {"replace": True})
    [old] = [p for p in songs.iterdir()]
    assert status == 403 and answer["blocked"] is True and old.name.endswith(".old")
    assert answer["older"] == str(old) and str(old) in answer["why"] and answer["error"] == answer["why"]
    monkeypatch.setattr(clonehero, "install", real)
    status, answer = post(ctx, "/api/jobs/current/install", {})   # "try again"
    assert status == 200 and Path(answer["replaced"]).parent.parent == ctx.home / "replaced"
    assert [p.name for p in songs.iterdir()] == [job.out.name] and "went to" in answer["note"]


# ------------------------------------------------------------------------------------------------ the pictures (M4-11)

def picture_bytes(fmt: str = "PNG", size=(64, 48)) -> bytes:
    from PIL import Image
    import io
    out = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(out, fmt)
    return out.getvalue()


def upload_image(ctx, data: bytes, name: str) -> tuple[int, dict]:
    status, _, body = call(ctx.port, "POST", "/api/upload/image", data,
                           {**guarded(ctx.port), "X-Filename": urllib.parse.quote(name)})
    return status, json.loads(body)


def test_picture_uploads_and_the_jobs_pictures(served, monkeypatch):
    """A picture goes up as the song does (the same guards, folder and records, kind "image"), is checked as the
    chart checks it (refused with why, and nothing kept), and the job's album_art and background, image upload ids,
    become those images' paths: a song's id, an unknown one or a path is refused, as is an image as the song."""
    pytest.importorskip("PIL")
    ctx, port = served, served.port
    uploads = ctx.home / "uploads"
    for name in ("cover.gif", "cover", "cover.png.exe", "song.mp3", ""):
        status, body = upload_image(ctx, b"GIF89a", name)
        assert status == 415 and "is not a picture songcharter takes (.jpg, .jpeg, .png, .webp)" in body["error"], name
    for data, name in ((b"just some text", "cover.png"), (picture_bytes("GIF"), "c.jpg"),
                       (picture_bytes("BMP"), "c.webp")):
        status, body = upload_image(ctx, data, name)
        assert status == 415 and body["error"] == f"the picture {name} is not a JPEG, PNG or WebP image", body
    assert not list(uploads.iterdir())   # nothing kept, not even the folder
    status, _, body = call(port, "POST", "/api/upload/image", picture_bytes(), {"X-Filename": "c.png"})
    assert status == 403   # the guard, as for every POST
    data = picture_bytes("PNG", (640, 400))
    status, body = upload_image(ctx, data, "C:\\Pics\\Mý Cover.PNG")
    key = hashlib.sha256(data).hexdigest()[:16]
    assert status == 200 and body == {"id": key, "name": "Mý Cover.PNG", "bytes": len(data), "format": "PNG",
                                      "width": 640, "height": 400}
    folder = uploads / key
    assert sorted(p.name for p in folder.iterdir()) == ["My Cover.png", "upload.json"]
    record = json.loads((folder / "upload.json").read_text(encoding="utf-8"))
    assert record["kind"] == "image" and record["file"] == "My Cover.png" and (record["width"], record["height"]) == (
        640, 400)
    assert S.read_upload(ctx.home, key, kind="image")["path"] == str(folder / "My Cover.png")
    assert S.read_upload(ctx.home, key) is None   # not a song
    status, bg = upload_image(ctx, picture_bytes("JPEG", (2400, 1350)), "bg.jpeg")
    assert status == 200 and bg["format"] == "JPEG"
    # a job: the pictures' ids become their paths; anything else is refused
    ctx.mode = "ok"
    status, up = upload(ctx, song(ctx.home / "s.wav"), "Song.wav")
    assert status == 200 and S.read_upload(ctx.home, up["id"], kind="image") is None

    def start(upload_id, options):
        status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": upload_id, "options": options})
                               .encode(), guarded(port))
        return status, json.loads(body)

    for options, why in (({"album_art": "0" * 16}, "no such album art: '0000000000000000'"),
                         ({"background": up["id"]}, f"no such background image: '{up['id']}'"),
                         ({"album_art": str(folder / "My Cover.png")}, "no such album art"),
                         ({"background": 7}, "no such background image: 7")):
        status, answer = start(up["id"], options)
        assert status == 400 and answer["error"].startswith(why), answer
    status, answer = start(key, {})
    assert status == 400 and "no such upload" in answer["error"]   # a picture is not a song
    assert ctx.app.jobs.current is None
    status, answer = start(up["id"], {"album_art": key, "background": bg["id"], "background_x": 1})
    assert status == 400 and "unknown option(s): background_x" in answer["error"]
    status, answer = start(up["id"], {"album_art": key, "background": bg["id"], "device": "cpu"})
    assert status == 202, answer
    job = wait_state(ctx, "done")
    assert job.options.album_art == str(folder / "My Cover.png")
    assert job.options.background == S.read_upload(ctx.home, bg["id"], kind="image")["path"]
    snap = json.loads(call(port, "GET", "/api/jobs/current")[2])
    assert snap["options"]["album_art"] is True and snap["options"]["background"] is True
    # too big: 413 before a byte is read
    monkeypatch.setattr(S.ART, "MAX_BYTES", 10)
    status, body = upload_image(ctx, b"x" * 11, "big.jpg")
    assert status == 413 and "over the limit of 10 bytes" in body["error"]


def test_the_results_show_the_album_art_by_its_exact_name_only(finished):
    ctx = finished
    assert get(ctx, "/api/jobs/current/art/album.jpg")[0] == 404   # no job yet
    job = ctx.run()
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["art"] == {"album_art": None, "album_from": None, "background": False}
    assert get(ctx, "/api/jobs/current/art/album.jpg")[0] == 404   # none in the folder
    jpeg = picture_bytes("JPEG", (512, 512))
    (job.out / "album.jpg").write_bytes(jpeg)
    (job.out / "background.jpg").write_bytes(picture_bytes("JPEG", (192, 108)))
    pipeline = json.loads((ctx.work / "pipeline.json").read_text(encoding="utf-8"))
    pipeline["art"] = {"album_art": {"added": True, "from": "embedded", "file": "album.jpg"},
                       "background": {"added": True, "from": "given", "file": "background.jpg"}}
    (ctx.work / "pipeline.json").write_text(json.dumps(pipeline), encoding="utf-8")
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["art"] == {"album_art": "/api/jobs/current/art/album.jpg", "album_from": "embedded",
                          "background": True}
    status, headers, body = get(ctx, res["art"]["album_art"] + "?job=1")
    assert status == 200 and headers["Content-Type"] == "image/jpeg" and secure(headers) and body == jpeg
    for name in ("background.jpg", "album.png", "ALBUM.JPG", "album.jpg/", "../report.json", "..%2Freport.json",
                 "%2e%2e%2fsong.ini", "", "album.jpg%00", "/etc/passwd", "report.json"):
        assert get(ctx, "/api/jobs/current/art/" + name)[0] == 404, name


PICTURES_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [], src: "",
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} } });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node,
  addEventListener() {} };
const field = (value) => ({ value, checked: true });
els.options = Object.assign(node("form"), { querySelectorAll: () => [], elements: { title: field(""),
  artist: field(""), album: field(""), year: field(""), genre: field(""), solos: field("labels"), takes: field(""),
  device: field("auto"), preview: field(""), stems: { checked: false }, one_audio: { checked: false }, lyrics: field("") } });
let xhr = null;
class XMLHttpRequest {
  constructor() { this.on = {}; this.headers = {}; this.upload = { addEventListener() {} }; xhr = this; }
  open(method, path) { this.path = path; } setRequestHeader(k, v) { this.headers[k] = v; } send(f) { this.sent = f; }
  addEventListener(kind, f) { this.on[kind] = f; }
}
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest, encodeURIComponent, console,
  fetch: async () => ({ status: 200, json: async () => ({}) }), setInterval() {}, clearInterval() {}, setTimeout() {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const images = () => vm.runInContext("JSON.stringify(state.images)", ctx);
const out = {};
ctx.renderArt({ album_art: "/api/jobs/current/art/album.jpg", album_from: "embedded", background: true },
              "Made-Up Band - Song", "job 1");
out.shown = { art: els.art.hidden, src: els["album-art"].src, name: els["art-name"].textContent,
              from: els["art-from"].textContent, bg: els["background-line"].hidden };
ctx.renderArt({ album_art: "/api/jobs/current/art/album.jpg", album_from: "given", background: false }, "x", "j2");
out.given = { from: els["art-from"].textContent, bg: els["background-line"].hidden };
ctx.renderArt({ album_art: null, album_from: null, background: false }, "x", "j3");
out.none = { art: els.art.hidden, bg: els["background-line"].hidden };
ctx.renderArt(null, "x", "j4");
out.nothing = { art: els.art.hidden, bg: els["background-line"].hidden };
ctx.uploadPicture("background", { name: "Bg pic.png" });
out.sending = { path: xhr.path, name: xhr.headers["X-Filename"], guard: xhr.headers["X-Songcharter"],
                chart: els.chart.disabled, line: els["background-name"].textContent };
xhr.status = 200;
xhr.responseText = JSON.stringify({ id: "0123456789abcdef", name: "Bg pic.png", width: 2400, height: 1350 });
xhr.on.load();
out.sent = { chart: els.chart.disabled, line: els["background-name"].textContent,
             remove: els["background-remove"].hidden, images: images(), options: ctx.readOptions() };
ctx.uploadPicture("album_art", { name: "x.gif" });
xhr.status = 415;
xhr.responseText = JSON.stringify({ error: "the picture x.gif is not a JPEG, PNG or WebP image" });
xhr.on.load();
out.refused = { error: els["album_art-error"].textContent, hidden: els["album_art-error"].hidden,
                line: els["album_art-name"].textContent, images: images(), chart: els.chart.disabled };
ctx.clearPicture("background");
out.cleared = { line: els["background-name"].textContent, remove: els["background-remove"].hidden,
                images: images(), options: ctx.readOptions() };
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_uploads_the_pictures_and_shows_the_album_art(tmp_path):
    """The page (app.js in node with a stand-in DOM): a picture chosen goes to /api/upload/image with the guard's
    header, "Chart it" waits for it, and its upload id goes into the options; a refused one shows why and sets
    nothing; Remove takes it out. The Done screen shows the album art beside the song's name (this chart's, by its
    job), where it came from, and a line for a background; nothing when there is no album art."""
    files = S.static_files()
    script = tmp_path / "pictures.cjs"
    script.write_text(PICTURES_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["shown"] == {"art": False, "src": "/api/jobs/current/art/album.jpg?job=job%201",
                            "name": "Made-Up Band - Song", "from": "Album art: the song file's own picture", "bg": False}
    assert out["given"] == {"from": "Album art: your picture", "bg": True}
    assert out["none"] == {"art": True, "bg": True} and out["nothing"] == {"art": True, "bg": True}
    assert out["sending"] == {"path": "/api/upload/image", "name": "Bg%20pic.png", "guard": "1", "chart": True,
                              "line": "Uploading Bg pic.png…"}
    assert out["sent"]["chart"] is False and out["sent"]["line"] == "Bg pic.png (2400×1350)"
    assert out["sent"]["remove"] is False and json.loads(out["sent"]["images"]) == {"album_art": None,
                                                                                  "background": "0123456789abcdef"}
    assert out["sent"]["options"]["background"] == "0123456789abcdef" and "album_art" not in out["sent"]["options"]
    assert out["refused"] == {"error": "the picture x.gif is not a JPEG, PNG or WebP image", "hidden": False,
                              "line": "None chosen: the song file's own picture, if it has one",
                              "images": out["sent"]["images"], "chart": False}
    assert out["cleared"]["line"] == "None chosen" and out["cleared"]["remove"] is True
    assert json.loads(out["cleared"]["images"]) == {"album_art": None, "background": None}
    assert "background" not in out["cleared"]["options"]
    html = files["index.html"].decode()
    for key in ("album_art", "background"):
        assert f'<input id="{key}-file" class="unseen" type="file" accept=".jpg,.jpeg,.png,.webp">' in html
    assert '<img id="album-art" class="album-art" alt="The album art">' in html
    assert html.index('id="art"') < html.index('id="lyrics-line"') < html.index('id="preview"')


# ------------------------------------------------------------------------------------------------ the update notice

SUMS_999 = "https://github.com/neb882/song-charting/releases/download/v9.9.9/SHA256SUMS"
SHA_999 = "0123456789abcdef" * 4   # made up
RELEASES_999 = [{"tag_name": "v9.9.9", "draft": False, "prerelease": True,
                 "html_url": "https://github.com/neb882/song-charting/releases/tag/v9.9.9",
                 "body": "# A guide\n\n## What's new\n\n- A made-up <b>line</b>.\n\n## 1. Before you start\n\n- No.\n",
                 "assets": [{"name": "SHA256SUMS", "browser_download_url": SUMS_999}]}]


def wait_for(what, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        got = what()
        if got:
            return got
        time.sleep(0.02)
    raise AssertionError(f"waited {timeout} s in vain")


def test_the_update_check_runs_once_after_the_first_page_and_status_carries_it(tmp_path, monkeypatch):
    """M5-07: the server's update check (updates.check, with a stand-in opener) runs on a thread of its own once the
    first page (index.html) has been served: not before, not for the API or the page's other files, and once for the
    server's life; the page is answered while it waits on the network. /api/status's `update` is null until it has
    an answer, then {"version", "line", "url"}; the log says what it found, in one line."""
    from songcharter import updates
    monkeypatch.delenv("SONGCHARTER_RELEASES_URL", raising=False)
    monkeypatch.delenv("SONGCHARTER_OFFLINE", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    asked, answer, threads = [], threading.Event(), set()

    def opener(request, timeout=None):
        asked.append(request.full_url)
        threads.add((threading.current_thread().name, threading.current_thread().daemon))
        assert answer.wait(15)
        if request.full_url == updates.RELEASES_URL:
            return io.BytesIO(json.dumps(RELEASES_999).encode())
        return io.BytesIO(f"{SHA_999}  install.sh\n".encode())

    log = S.Log(home / "ui.log", console=lambda t: None)
    app = S.App(home, log=log, report=lambda: pytest.fail("doctor.json is there: no quick report"),
                updates=lambda say: updates.check(home, "0.1.0", opener=opener, say=say))
    servers = S.bind(app, [0])
    port = servers[0].server_address[1]

    def update():
        return json.loads(call(port, "GET", "/api/status")[2])["update"]

    try:
        for path in ("/api/hello", "/api/status", "/app.js", "/app.css", "/nope", "/api/clonehero"):
            call(port, "GET", path)
        time.sleep(0.3)
        assert asked == [] and update() is None
        status, _, body = call(port, "GET", "/")   # answered at once: the check waits on its own thread
        assert status == 200 and body == app.static["index.html"]
        wait_for(lambda: asked == [updates.RELEASES_URL])
        assert update() is None   # no answer yet
        call(port, "GET", "/")
        call(port, "GET", "/index.html")
        answer.set()
        got = wait_for(update)
        assert got == {"version": "9.9.9", "line": updates.install_line("9.9.9", SHA_999),
                       "url": "https://github.com/neb882/song-charting/releases/tag/v9.9.9",
                       "news": ["A made-up <b>line</b>."]}
        time.sleep(0.3)
        assert asked == [updates.RELEASES_URL, SUMS_999]   # one check for this server
        assert threads == {("songcharter-updates", True)}   # on a daemon thread of its own, not a request's
        said = [x for x in (home / "ui.log").read_text(encoding="utf-8").splitlines() if "update check" in x]
        assert len(said) == 1 and said[0].endswith(
            "update check: songcharter 9.9.9 is out (this is 0.1.0): "
            "https://github.com/neb882/song-charting/releases/tag/v9.9.9"), said
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()


def test_a_failing_update_check_leaves_no_notice_and_the_server_up(tmp_path):
    """A check that raises (a bug) or finds nothing: no notice, a line in the log, and the page goes on."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    for check in (lambda say: 1 / 0, lambda say: None, lambda say: {"latest": "9.9.9", "line": None, "url": None}):
        lines = []
        app = S.App(home, log=S.Log(home / "ui.log", console=lines.append),
                    report=lambda: pytest.fail("no quick report"), updates=check)
        servers = S.bind(app, [0])
        port = servers[0].server_address[1]
        try:
            assert call(port, "GET", "/")[0] == 200
            time.sleep(0.3)
            status, _, body = call(port, "GET", "/api/status")
            assert status == 200 and json.loads(body)["update"] is None
            assert call(port, "GET", "/api/hello")[0] == 200
        finally:
            for s in servers:
                s.shutdown()
                s.server_close()
    assert "update check: internal error:" in (home / "ui.log").read_text(encoding="utf-8") and lines == []


def test_the_status_says_an_update_did_not_finish(tmp_path):
    """runtime.json of another version (an install writes it last): the release page with this version's line; not
    for this version's own, none (a checkout), or one that cannot be read."""
    home = tmp_path / "home"
    (home / "runtime").mkdir(parents=True)
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    app = S.App(home, log=S.Log(home / "ui.log", console=lambda t: None), report=lambda: pytest.fail("not asked"))
    said = []
    for text in (None, "{", "[]", "{}", *(json.dumps({"songcharter": v}) for v in (songcharter.__version__, "0.0.1"))):
        if text is not None:
            (home / "runtime" / "runtime.json").write_text(text, encoding="utf-8")
        said.append(app.status()["unfinished"])
    page = f"https://github.com/neb882/song-charting/releases/tag/v{songcharter.__version__}"
    assert said == [None] * 5 + [page]


UPDATE_DRIVER = r'''
import io, json, sys, urllib.error, urllib.request
from pathlib import Path
from songcharter.ui import server as S
home, port, record, sums = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
releases = json.loads(sys.argv[5])
real = urllib.request.urlopen


def urlopen(request, *args, **kwargs):   # every request of the process: our own server's go through, others are kept
    url = request if isinstance(request, str) else request.full_url
    if url.startswith(f"http://127.0.0.1:{port}/"):   # find_running's /api/hello
        return real(request, *args, **kwargs)
    with record.open("a", encoding="utf-8") as f:
        f.write(url + "\n")
    if url == "http://releases.invalid/releases.json":
        return io.BytesIO(json.dumps(releases).encode())
    if url == sums:
        return io.BytesIO(("ab" * 32 + "  install.sh\n").encode())
    raise urllib.error.URLError("no network in the tests")


urllib.request.urlopen = urlopen
sys.exit(S.main(port=port, browser=False, home=home))
'''


def test_songcharter_ui_asks_nothing_on_its_startup_path(tmp_path):
    """`songcharter ui` itself (S.main, with urllib's urlopen recording every request but those to its own port):
    starting it, its doctor thread and /api/status make no request; the first page starts the check, which asks
    $SONGCHARTER_RELEASES_URL and the release's SHA256SUMS; the next pages ask nothing; the page's status carries
    the update."""
    home = tmp_path / "home"
    home.mkdir()
    (home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
    record = tmp_path / "asked.txt"
    driver = tmp_path / "driver.py"
    driver.write_text(UPDATE_DRIVER, encoding="utf-8")
    port = free_ports(1)[0]
    root = Path(songcharter.__file__).resolve().parents[1]
    env = {**os.environ, "SONGCHARTER_HOME": str(home), "PYTHONPATH": str(root),
           "SONGCHARTER_RELEASES_URL": "http://releases.invalid/releases.json"}
    for key in ("WSL_DISTRO_NAME", "SONGCHARTER_OFFLINE"):
        env.pop(key, None)
    server = subprocess.Popen([sys.executable, str(driver), str(home), str(port), str(record), SUMS_999,
                               json.dumps(RELEASES_999)], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, cwd=tmp_path)
    try:
        wait_for(lambda: server.poll() is not None or S.hello(port) is not None, 30)
        assert server.poll() is None, server.stdout.read().decode()
        time.sleep(1.0)
        assert json.loads(call(port, "GET", "/api/status")[2])["update"] is None
        assert not record.exists()   # the startup path asked nothing
        assert call(port, "GET", "/")[0] == 200
        got = wait_for(lambda: json.loads(call(port, "GET", "/api/status")[2])["update"])
        assert got["version"] == "9.9.9" and got["line"].startswith(
            "curl -fsSLO https://github.com/neb882/song-charting/releases/download/v9.9.9/install.sh && echo \"abab")
        assert call(port, "GET", "/")[0] == 200
        time.sleep(0.5)
        assert record.read_text(encoding="utf-8").splitlines() == ["http://releases.invalid/releases.json", SUMS_999]
        server.send_signal(signal.SIGTERM)
        assert server.wait(10) == 0
    finally:
        if server.poll() is None:
            server.kill()
    log = next((home / "logs").glob("ui-*.log")).read_text(encoding="utf-8")
    said = [x for x in log.splitlines() if "update check" in x]
    assert len(said) == 1 and f"update check: songcharter 9.9.9 is out (this is {songcharter.__version__}): " in said[0]
    assert "update check" not in server.stdout.read().decode()   # the log file's, not the console window's
    assert json.loads((home / "state" / "update.json").read_text(encoding="utf-8"))["latest"] == "9.9.9"


UPDATE_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [], value: "",
  on: {}, replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener(kind, f) { this.on[kind] = f; }, classList: { add() {}, remove() {}, toggle() {} },
  focus() { this.focused = true; }, select() { this.selected = true; } });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node,
  addEventListener() {} };
els.options = Object.assign(node("form"), { querySelectorAll: () => [],
  elements: { solos: node("select"), takes: node("input") } });
const asked = [];
const status = { device: { chosen: "cpu", reason: "r" }, problems: [], notes: [], job: null, update: null };
const fetch = async (path) => { asked.push(path);
  return { status: 200, json: async () => (path === "/api/hello" ? { app: "songcharter", version: "0.1.0" }
                                                                  : JSON.parse(JSON.stringify(status))) }; };
const copied = [];
const navigator = { clipboard: { writeText: async (t) => { copied.push(t); } } };
const timers = [];
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest: class {}, encodeURIComponent, console,
  fetch, navigator, setInterval() {}, clearInterval() {}, setTimeout(f, ms) { timers.push([ms, f]); },
  sessionStorage: { getItem() { return null; } } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const settle = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setImmediate(r)); };
const box = () => ({ hidden: els.update.hidden, title: els["update-title"].textContent,
  news: els["update-news"].hidden ? null : els["update-news-list"].children.map((x) => [x.tag, x.textContent]),
  text: els["update-text"].textContent, line: els["update-line"].value,
  row: els["update-copy-row"].hidden, href: els["update-url"].href, link: els["update-url"].hidden,
  button: els["update-copy"].textContent, said: els["update-copied"].hidden ? null : els["update-copied"].textContent,
  selected: !!els["update-line"].selected });
const up = JSON.parse(process.argv[3]);
const out = {};
(async () => {
  await ctx.start();
  await settle();
  out.none = { box: els.update.hidden, asked: asked.slice(), timers: timers.map((t) => t[0]) };
  out.whole = els.unfinished.hidden;
  status.update = up;
  status.unfinished = "https://example.invalid/this-version";
  timers[0][1]();   // the status asked again, 2 s on: the check has its answer now
  await settle();
  out.shown = { ...box(), asked: asked.slice() };
  out.unfinished = [els.unfinished.hidden, els["unfinished-url"].href];
  await els["update-copy"].on.click();
  await settle();
  out.copied = { ...box(), copied: copied.slice() };
  timers[1][1](); timers[2][1]();   // the later asks: nothing more to ask
  await settle();
  out.asked = asked.slice();
  navigator.clipboard = undefined;   // the fallback address: not a secure context
  await els["update-copy"].on.click();
  out.fallback = box();
  els["update-line"].selected = false;
  navigator.clipboard = { writeText: async () => { throw new Error("NotAllowedError"); } };
  await els["update-copy"].on.click();
  out.refused = box();
  els["update-later"].on.click();
  out.later = els.update.hidden;
  await ctx.refreshStatus();   // "Chart another song" asks again: Later holds for this page load
  await settle();
  out.after = els.update.hidden;
  vm.runInContext("state.later = false", ctx);
  await ctx.showUpdate({ version: "9.9.9", line: null, url: "javascript:alert(1)" });
  out.noline = box();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_shows_the_update_notice_copies_the_line_and_later_hides_it(tmp_path):
    """The page (app.js in node with a stand-in DOM and clipboard): no box while the status has no update, and the
    status asked again at 2, 6 and 15 s; once it has one, the box under the header says what is out and what this is
    (from /api/hello) and what is new in it, HTML in such a line shown as the text it is (it comes from the network),
    with the line in its read-only box and the release page's link; Copy writes the line to the
    clipboard; with no clipboard (the fallback address) or a refused one, it selects the line and says to copy it;
    Later hides the box for this page load. With no line, the box links the release page only; a link that is not
    https is not shown. The box of an update that did not finish is there while the status says so."""
    from songcharter import updates
    up = {"version": "9.9.9", "line": updates.install_line("9.9.9", SHA_999),
          "url": "https://github.com/neb882/song-charting/releases/tag/v9.9.9",
          "news": ["The page is green now.", '<img src="x" onerror="alert(1)"> & <b>bold</b>']}
    files = S.static_files()
    script = tmp_path / "update.cjs"
    script.write_text(UPDATE_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js), json.dumps(up)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["none"] == {"box": True, "asked": ["/api/status", "/api/library"], "timers": [2000, 6000, 15000]}
    title = "songcharter 9.9.9 is out (you have 0.1.0)."
    text = ("To update: close the songcharter window, open Ubuntu from the Start menu, paste this line and press "
            "Enter:")   # the guide's words: not this page's window
    assert out["shown"] == {"hidden": False, "title": title, "news": [["li", x] for x in up["news"]], "text": text, "line": up["line"], "row": False, "href": up["url"],
                            "link": False, "button": "Copy", "said": None, "selected": False,
                            "asked": ["/api/status", "/api/library", "/api/status", "/api/hello"]}
    assert out["copied"]["copied"] == [up["line"]] and out["copied"]["button"] == "Copied"
    assert out["copied"]["said"] == "Copied. In the Ubuntu window, a right-click or Ctrl+V pastes it."
    assert out["asked"] == ["/api/status", "/api/library", "/api/status", "/api/hello"]   # the later asks asked nothing
    select = "This browser does not let the page copy here: the line is selected, so press Ctrl+C to copy it."
    for case in ("fallback", "refused"):
        assert out[case]["selected"] is True and out[case]["button"] == "Select and copy", case
        assert out[case]["said"] == select and out[case]["hidden"] is False, case
    assert out["later"] is True and out["after"] is True
    assert out["noline"]["hidden"] is False and out["noline"]["row"] is True and out["noline"]["link"] is True
    assert out["noline"]["title"] == title and out["noline"]["news"] is None   # 0.5.1's notes and older have no news
    assert out["noline"]["text"] == "Its release page has the line to paste in Ubuntu, and the steps:"
    assert out["whole"] is True and out["unfinished"] == [False, "https://example.invalid/this-version"]
    html = files["index.html"].decode()
    assert re.search(r'<section id="unfinished" class="banner" hidden>.*did not finish.*paste the install line again',
                     html, re.DOTALL)
    assert '<input id="update-line" type="text" readonly spellcheck="false" aria-label="The install line">' in html
    assert html.index("</header>") < html.index('<section id="update" hidden>') < html.index('id="drop-screen"')


# ------------------------------------------------------------------------------------------------ M7-10

PROGRESS_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [],
  value: "", open: false, on: {}, scrolled: 0, clicked: 0,
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener(kind, f) { this.on[kind] = f; }, classList: { add() {}, remove() {}, toggle() {} }, removeAttribute() {},
  pause() {}, scrollIntoView(how) { this.scrolled += 1; this.how = how; }, click() { this.clicked += 1; } });
const docOn = {};
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node, title: "songcharter",
  visibilityState: "visible", addEventListener(kind, f) { docOn[kind] = f; } };
els.options = Object.assign(node("form"), { querySelectorAll: () => [],
  elements: { solos: node("select"), takes: node("input") } });
const locks = [];
const lock = (type) => ({ type, released: false, on: {}, addEventListener(k, f) { this.on[k] = f; },
  release() { this.released = true; return Promise.resolve(); } });
let grant = null;   // a function that answers the next request, when the test holds it back
const navigator = { wakeLock: { request: (type) => { const l = lock(type); locks.push(l);
  if (grant === "hold") return new Promise((ok) => { grant = () => ok(l); });
  return Promise.resolve(l); } } };
const EST = { seconds: 241, takes: 4, device: "cuda", low_s: 246.3, high_s: 588.5, low_min: 4, high_min: 10 };
let job = { job: "j1", state: "running", upload: { name: "Some Song.mp3" }, started: 1000, now: 1000, estimate: EST };
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest: class {}, encodeURIComponent, console,
  navigator, setInterval() {}, clearInterval() {}, setTimeout() {}, TextDecoder,
  sessionStorage: { setItem() {}, getItem() { return null; } },
  fetch: async (path) => {
    if (path === "/api/jobs/current") return { status: 200, json: async () => JSON.parse(JSON.stringify(job)) };
    if (/^\/api\/jobs\/[^/]+\/results$/.test(path)) return { status: 200, json: async () => ({ job: job.job,
      installable: false, preview: { why: "it was turned off in the options" }, art: null, lyrics: null,
      listen: null }) };
    if (path === "/api/status") return { status: 200, json: async () => ({ device: { chosen: "cpu" }, problems: [],
      notes: [], job: null, update: UP }) };
    if (path === "/api/hello") return { status: 200, json: async () => ({ app: "songcharter", version: "0.3.1" }) };
    if (/^\/api\/jobs\/[^/]+\/events$/.test(path)) {   // a stream that stays open: the test hands the events in
      return { status: 200, body: { getReader: () => ({ read: () => new Promise(() => {}) }) } };
    }
    return { status: 404, json: async () => ({}) };
  } };
const UP = { version: "9.9.9", line: "curl x && bash install.sh", url: "https://example.invalid/r" };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const settle = async () => { for (let i = 0; i < 10; i++) await new Promise((r) => setImmediate(r)); };
const wake = () => vm.runInContext("state.wake && state.wake.type ? state.wake.type : String(state.wake)", ctx);
const running = () => vm.runInContext("state.running", ctx);
const ended = () => ({ title: document.title, line: els["stages-line"].hidden ? null : els["stages-line"].textContent,
  open: els["stages-box"].open, estimate: els["progress-estimate"].hidden, keep: els["progress-keep"].hidden,
  report: els["summary-box"].hidden ? null : els["summary-box"].open, update: els.update.hidden, wake: wake(),
  running: running(), done: els["done-screen"].hidden, cancel: els.cancel.hidden });
const out = {};
(async () => {
  await ctx.start();   // no job yet; an update is out
  await settle();
  out.idle = { update: els.update.hidden, title: document.title, version: vm.runInContext("state.version", ctx) };
  await ctx.attach();
  await settle();
  out.running = { title: document.title, update: els.update.hidden, estimate: els["progress-estimate"].textContent,
    estimateHidden: els["progress-estimate"].hidden, keep: els["progress-keep"].hidden, open: els["stages-box"].open,
    line: els["stages-line"].hidden, locks: locks.length, wake: wake(), running: running() };
  ctx.handle({ event: "stage_start", stage: "separate", index: 2, count: 8, detail: "", at: 1010 });
  out.stage = document.title;
  ctx.handle({ event: "take", index: 3, count: 4, seed: 303 });
  out.take = document.title;
  await ctx.showUpdate(UP);   // the update check's answer comes while it runs: still put away
  ctx.askForUpdate();
  await settle();
  out.later = els.update.hidden;
  locks[0].released = true;   // the tab hidden: the browser lets the lock go ...
  locks[0].on.release();
  document.visibilityState = "hidden";
  docOn.visibilitychange();
  await settle();
  out.hidden = { wake: wake(), locks: locks.length };
  document.visibilityState = "visible";   // ... and back in view, it is asked for again
  docOn.visibilitychange();
  await settle();
  out.back = { wake: wake(), locks: locks.length };
  docOn.visibilitychange();   // held already: not asked twice
  await settle();
  out.twice = locks.length;
  ctx.handle({ event: "result", ok: true, exit: 0, folder: "/x/Made-Up Band - Song", work: "/w", preview: null,
               summary: "gate: OK", at: 1763 });
  out.result = { ...ended(), released: locks[1].released, scrolled: els["done-screen"].scrolled,
                 how: els["done-screen"].how };
  await settle();
  out.results = { scrolled: els["done-screen"].scrolled, results: els.results.hidden };
  ctx.again();
  out.again = { title: document.title, update: els.update.hidden, running: running() };
  // a failed check: the build's report open
  job = { ...job, job: "j2", started: 2000 };
  await ctx.attach();
  await settle();
  ctx.handle({ event: "result", ok: false, exit: 1, folder: "/x/S.failed", work: "/w", preview: null,
               summary: "gate: FAILED", at: 2005 });
  out.failed = ended();
  // an error: the rows stay open, to show where it stopped
  job = { ...job, job: "j3", started: 3000, estimate: null };
  await ctx.attach(true);
  await settle();
  out.noEstimate = { text: els["progress-estimate"].textContent, hidden: els["progress-estimate"].hidden };
  ctx.handle({ event: "error", kind: "tool", message: "it broke", at: 3065 });
  out.error = ended();
  job = { ...job, job: "j4", started: 4000 };
  await ctx.attach(true);
  await settle();
  ctx.handle({ event: "cancelled", at: 4002 });
  out.cancelled = ended();
  // a job that ended before the page came (a reload): no lock asked for; the end comes again from its events
  job = { ...job, job: "j5", state: "done", started: 5000 };
  const asked = locks.length;
  await ctx.attach(true);
  await settle();
  out.reload = { asked: locks.length - asked, update: els.update.hidden };
  // the lock granted after the chart ended: let go at once
  job = { ...job, job: "j6", state: "running", started: 6000 };
  grant = "hold";
  await ctx.attach(true);
  ctx.handle({ event: "cancelled", at: 6001 });
  grant();
  await settle();
  out.race = { released: locks[locks.length - 1].released, wake: wake() };
  // no wake lock here (the fallback address), or one refused: the page goes on
  grant = null;
  navigator.wakeLock = undefined;
  job = { ...job, job: "j7" };
  await ctx.attach(true);
  await settle();
  out.none = { wake: wake(), title: document.title };
  navigator.wakeLock = { request: () => Promise.reject(new Error("NotAllowedError")) };
  docOn.visibilitychange();
  await settle();
  out.refused = wake();
  delete ctx.navigator;   // no navigator at all
  job = { ...job, job: "j8" };
  await ctx.attach(true);
  await settle();
  out.noNavigator = wake();
  out.texts = [EST, { ...EST, takes: 1, device: "cpu", seconds: 59.6, low_min: 1, high_min: 2 },
               { ...EST, takes: 0 }, { ...EST, seconds: null }, { ...EST, low_min: 0 }, null].map(ctx.estimateText);
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_follows_a_chart_and_lands_on_ready(tmp_path):
    """M7-10 (app.js in node with a stand-in DOM and wake lock): while a chart runs, the estimate under the title and
    the sentence on closing the tab, the tab's title on its stage and take, a screen wake lock (asked again when the
    tab is back in view, never twice), and the update box put away; at its end, the stages folded into "Charted in
    12 min 43 s" (open after an error), the title "Ready", the lock let go, the update box back, the build's report
    folded (open when the check failed), and the Done screen scrolled to the top of the window, again once its
    results are in. A page with no wake lock, or a refused one, goes on; a lock granted after the end is let go."""
    files = S.static_files()
    script = tmp_path / "progress.cjs"
    script.write_text(PROGRESS_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["idle"] == {"update": False, "title": "songcharter", "version": "0.3.1"}
    estimate = ("Usually about 4 to 10 minutes for a song of this length (4:01), with 4 guitar takes on the GPU. "
                "That is an estimate: a dense song takes longer, as the guitar's time grows with the notes it writes.")
    assert out["running"] == {"title": "Charting - songcharter", "update": True, "estimate": estimate,
                              "estimateHidden": False, "keep": False, "open": True, "line": True, "locks": 1,
                              "wake": "screen", "running": True}
    assert out["stage"] == "Separate the instruments - songcharter"
    assert out["take"] == "Guitar: take 3 of 4 - songcharter"
    assert out["later"] is True
    assert out["hidden"] == {"wake": "null", "locks": 1} and out["back"] == {"wake": "screen", "locks": 2}
    assert out["twice"] == 2
    assert out["result"] == {"title": "Ready - songcharter", "line": "Charted in 12 min 43 s", "open": False,
                             "estimate": True, "keep": True, "report": False, "update": False, "wake": "null",
                             "running": False, "done": False, "cancel": True, "released": True, "scrolled": 1,
                             "how": {"block": "start"}}
    assert out["results"] == {"scrolled": 2, "results": False}
    assert out["again"] == {"title": "songcharter", "update": False, "running": False}
    assert out["failed"]["title"] == "The check failed - songcharter" and out["failed"]["report"] is True
    assert out["failed"]["line"] == "Charted in 5 s" and out["failed"]["open"] is False
    assert out["noEstimate"] == {"text": "", "hidden": True}
    assert out["error"]["title"] == "It did not finish - songcharter" and out["error"]["open"] is True
    assert out["error"]["line"] == "Stopped after 1 min 05 s" and out["error"]["report"] is None
    assert out["error"]["wake"] == "null" and out["error"]["update"] is False
    assert out["cancelled"]["title"] == "Cancelled - songcharter" and out["cancelled"]["line"] == "Cancelled after 2 s"
    assert out["cancelled"]["open"] is False
    assert out["reload"] == {"asked": 0, "update": False}
    assert out["race"] == {"released": True, "wake": "null"}
    assert out["none"] == {"wake": "null", "title": "Charting - songcharter"} and out["refused"] == "null"
    assert out["noNavigator"] == "null"
    dense = "That is an estimate: a dense song takes longer, as the guitar's time grows with the notes it writes."
    assert out["texts"] == [
        estimate,
        f"Usually about 1 to 2 minutes for a song of this length (1:00), with 1 guitar take on the CPU. {dense}",
        "Usually about 4 to 10 minutes for a song of this length (4:01). That is an estimate.",
        f"Usually about 4 to 10 minutes for a song of this length, with 4 guitar takes on the GPU. {dense}",
        "", ""]


GONE_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [],
  value: "", open: false, on: {}, replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }, addEventListener(kind, f) { this.on[kind] = f; },
  classList: { add() {}, remove() {}, toggle() {} }, removeAttribute() {}, pause() {}, scrollIntoView() {}, click() {} });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node, title: "songcharter",
  visibilityState: "visible", addEventListener() {} };
const locks = [];
const navigator = { wakeLock: { request: async (type) => { const l = { type, released: false, addEventListener() {},
  release() { this.released = true; return Promise.resolve(); } }; locks.push(l); return l; } } };
const UP = { version: "9.9.9", line: "curl x && bash install.sh", url: "https://example.invalid/r" };
let job = { job: "j1", state: "running", upload: { name: "Some Song.mp3" }, started: 1000, now: 1000, estimate: null };
// the events' answers, one a call, the last one again when they run out: "404", "down" (nothing answers), "ended" (a
// stream that ends with no event), "open" (a stream that stays open)
let answers = ["open"], asked = 0;
let queue = null;   // GET /api/queue's answer from a songcharter started since; none: 404
const paths = [];   // the events' paths asked for
const stream = (read) => ({ status: 200, body: { getReader: () => ({ read }) } });
const ctx = { document, window: { addEventListener() {} }, XMLHttpRequest: class {}, encodeURIComponent, console,
  navigator, setInterval() {}, clearInterval() {}, TextDecoder,
  setTimeout(f, ms) { if (ms === 2000) setImmediate(f); },   // the events' retries, at once
  sessionStorage: { setItem() {}, getItem() { return null; } },
  fetch: async (path) => {
    if (path === "/api/jobs/current") return { status: 200, json: async () => JSON.parse(JSON.stringify(job)) };
    if (path === "/api/queue" && queue) return { status: 200, json: async () => JSON.parse(JSON.stringify(queue)) };
    if (!/^\/api\/jobs\/[^/]+\/events$/.test(path)) return { status: 404, json: async () => ({}) };
    if (!paths.includes(path)) paths.push(path);
    const a = answers[Math.min(asked, answers.length - 1)];
    asked += 1;
    if (a === "down") throw new TypeError("Failed to fetch");
    if (a === "404") return { status: 404, json: async () => ({ error: "no job yet" }) };
    if (a === "500") return { ...stream(() => Promise.resolve({ done: true })), status: 500 };   // with a body
    if (a === "ended") return stream(() => Promise.resolve({ done: true }));
    return stream(() => new Promise(() => {}));
  } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
vm.runInContext(`state.update = ${JSON.stringify(UP)}; state.version = "0.3.1";`, ctx);
const settle = async () => { for (let i = 0; i < 200; i++) await new Promise((r) => setImmediate(r)); };
const look = () => ({ title: document.title, running: vm.runInContext("state.running", ctx),
  held: locks.filter((l) => !l.released).length, update: els.update.hidden, done: els["done-screen"].hidden,
  heading: els["done-title"].textContent, text: els["done-text"].textContent, open: els["stages-box"].open,
  line: els["stages-line"].hidden ? null : els["stages-line"].textContent, cancel: els.cancel.hidden, asked });
const run = async (name, seq) => { answers = seq; asked = 0; job = { ...job, job: name };
  await ctx.attach(); await settle(); return look(); };
const out = { tries: vm.runInContext("FOLLOW_TRIES", ctx) };
(async () => {
  out.gone = await run("j1", ["404"]);   // the window closed, songcharter started again: no job, no list
  ctx.again();
  // the v0.5.0 review's install-01: the list a songcharter started since answers holds the song, waiting
  queue = { paused: "restart", restarted: 1, run: 1, entries: [{ id: "e1", run: 1, name: "Some Song.mp3",
                                                                 state: "waiting", job: null }] };
  out.listed = await run("j0", ["404"]);
  queue = { ...queue, entries: [{ ...queue.entries[0], name: "Other Song.mp3" }] };   // another song waits
  out.other = (await run("j0b", ["404"])).text;
  queue = null;
  ctx.again();
  const T = out.tries;
  out.down = await run("j2", ["down"]);   // nothing answers any more
  ctx.again();
  // a reconnect that works resets the count: T - 1 failures, a stream that ends, T - 1 failures, an open stream
  out.flaky = await run("j3", [...Array(T - 1).fill("down"), "ended", ...Array(T - 1).fill("down"), "open"]);
  vm.runInContext("state.follow += 1", ctx);   // put away (as "Chart another song" does): nothing more from it
  ctx.again();
  out.errors = await run("j4", ["500"]);   // an answer that is not the events counts as a failure too
  ctx.again();
  out.open = await run("j5", ["open"]);   // a chart that runs on: nothing ends
  out.paths = paths;
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_lets_go_when_songcharter_is_gone(tmp_path):
    """M7-10's review (F1): when songcharter's window is closed mid-chart, the chart stops. The page's events then get a
    404 (songcharter started again, with no job) or no answer at all; after FOLLOW_TRIES failed asks in a row (a
    working reconnect starts the count again), the page ends the chart: the screen's lock let go, not running, the
    tab's title "Stopped", the update notice back, the rows left open, and what to do. With no answer at all the
    window may still be open (the page lost it for a while, after the PC slept, while the chart runs on), so the text
    says to reload first, which reattaches, and then what to do if it was closed (the v0.4.0 gate's advisor). What to
    do once songcharter is started again (the v0.5.0 review's install-01): reload and press Carry on, as the song
    waits at the top of the list, unless the list it answers has no such song waiting, then chart it again; each
    chart's events asked by its own job id (correct-2; breaks: the old "chart the song again" text, follow() on
    /api/jobs/current/events)."""
    script = tmp_path / "gone.cjs"
    script.write_text(GONE_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    tries = out["tries"]
    assert tries == 10
    ended = {"title": "Stopped - songcharter", "running": False, "held": 0, "update": False, "done": False,
             "heading": "songcharter stopped", "open": True, "line": "The stages", "cancel": True}
    kept = "what it had worked out is kept, so it goes faster."
    assert out["gone"] == {**ended, "asked": 1, "text": "songcharter was closed while it charted (closing its "
                           f"window stops the chart) and has been started again. Chart the song again: {kept}"}
    # the v0.5.0 review's install-01: the song back at the top of the list is to be carried on, not charted twice
    carry = f"press Carry on: the song waits at the top of the list, and {kept}"
    assert out["listed"] == {**out["gone"], "text": "songcharter was closed while it charted (closing its window "
                             f"stops the chart) and has been started again. Reload this page (press F5) and {carry}"}
    assert out["other"] == out["gone"]["text"]   # another song waits: this one is to be charted again
    # M8-04 (the v0.4.0 gate's note): with nothing answering, the heading and the tab say so, not "stopped"
    assert out["down"] == {**ended, "title": "Not answering - songcharter", "heading": "songcharter is not answering",
                           "asked": tries, "text": "songcharter is not answering. If the songcharter window "
                           "is still open, reload this page (press F5) to follow the chart. If the window was "
                           "closed, which stops the chart, start songcharter again from the Start menu, then reload "
                           f"this page and {carry}"}
    running = {"title": "Charting - songcharter", "running": True, "held": 1, "update": True, "done": True,
               "cancel": False}
    assert {k: out["flaky"][k] for k in running} == running and out["flaky"]["asked"] == 2 * tries
    assert out["errors"] == {**out["down"], "asked": tries}
    assert {k: out["open"][k] for k in running} == running and out["open"]["asked"] == 1
    # the v0.5.0 review's correct-2: each chart's events by its own job id, never "current"
    assert out["paths"] == [f"/api/jobs/{j}/events" for j in ("j1", "j0", "j0b", "j2", "j3", "j4", "j5")]


def test_the_done_screen_puts_the_install_first_and_folds_the_rest():
    """M7-10's page: "Play it" first under "Ready", then the album art, the lyrics' line, the preview and Listen; the
    build's report in a details element; the stages in one, its summary line hidden while it runs; the sentence on
    closing the tab; the drop zone focusable; a favicon of its own, as a data: image the CSP allows."""
    html = S.static_files()["index.html"].decode()
    order = ['id="done-title"', 'id="export-box"', 'id="install"', 'id="look"', 'id="art"', 'id="lyrics-line"',
             'id="preview"', 'id="listen-box"', 'id="summary-box"', 'id="again"']
    assert [html.index(x) for x in order] == sorted(html.index(x) for x in order)
    assert '<details id="summary-box" hidden>\n      <summary id="summary-title">What the build reported</summary>\n      <pre id="summary">' \
           '</pre>\n    </details>' in html
    assert ('<details id="stages-box" open>\n      <summary id="stages-line" hidden></summary>\n      <ol id="stages">'
            '</ol>\n    </details>') in html
    assert html.index('id="progress-song"') < html.index('id="progress-estimate"') < html.index('id="progress-keep"') \
        < html.index('id="stages-box"')
    assert ('<p id="progress-keep" class="small">Keep the songcharter window open: closing it stops the chart. '
            'You can close this tab, though: start songcharter again from the Start menu to come back to the '
            'chart.</p>') in html
    assert '<div id="drop" class="drop">' in html
    icon = re.search(r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)">',
                     html)   # base64: the page's own guard finds no "http" in it (its SVG namespace is one)
    svg = base64.b64decode(icon[1]).decode()
    assert svg.startswith("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'>") and svg.endswith("</svg>")
    assert "href" not in svg and "url(" not in svg and "<script" not in svg   # a picture that loads nothing
    assert "img-src 'self' data:" in S.CSP


# ------------------------------------------------------------------------------------------------ Listen (M6-09)

def listen_chart(folder: Path, seconds: float = 3.0) -> None:
    """A made-up chart (Expert and Hard guitar, Expert drums) and a real song.ogg in place of BUILT's stand-ins."""
    from songcharter.chart import Chart, DrumHit, FretNote, SongInfo, Track, write_chart
    from songcharter.tempo import Tempo, TempoMap, TimeSignature
    tm = TempoMap(192, [Tempo(0, 120000)], [TimeSignature(0, 4)])
    guitar = [FretNote(192 * (i + 1), (i % 5,)) for i in range(4)]
    tracks = [Track("Expert", "Single", guitar), Track("Hard", "Single", guitar[:2]),
              Track("Expert", "Drums", [DrumHit(192, 0), DrumHit(384, 1)])]
    chart = Chart(SongInfo("Made-Up Song", "Made-Up Band"), tm, [(0, "intro")], tracks)
    (folder / "notes.chart").write_text(write_chart(chart), encoding="utf-8", newline="")
    t = np.arange(int(seconds * A.SAMPLE_RATE)) / A.SAMPLE_RATE
    y = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    A.encode_ogg(np.stack([y, y]), folder / "song.ogg")


def test_listen_renders_caches_and_serves_only_its_own_files(finished):
    ctx = finished
    job = ctx.run()
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["listen"]["parts"] == {} and "cannot read the chart" in res["listen"]["why"]   # BUILT's stand-in
    assert post(ctx, "/api/jobs/current/listen", {"part": "guitar", "level": "expert"})[0] == 400
    listen_chart(job.out)
    before = sorted(p.name for p in job.out.iterdir())
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["listen"] == {"parts": {"guitar": ["expert", "hard"], "drums": ["expert"]}}
    base = "/api/jobs/current/listen/"
    assert get(ctx, base + "guitar-expert.ogg")[0] == 404             # not rendered yet
    status, answer = post(ctx, "/api/jobs/current/listen", {"part": "guitar", "level": "expert"})
    assert status == 200 and answer["url"] == base + "guitar-expert.ogg" and answer["cached"] is False, answer
    made = list((ctx.work / "listen").iterdir())
    assert [p.name[:len("guitar-expert-")] for p in made] == ["guitar-expert-"] and made[0].suffix == ".ogg"
    assert sorted(p.name for p in job.out.iterdir()) == before          # nothing written into the song folder
    data = made[0].read_bytes()
    status, headers, body = get(ctx, answer["url"] + "?job=1")
    assert status == 200 and body == data and headers["Content-Type"] == "audio/ogg" and secure(headers)
    assert headers["Accept-Ranges"] == "bytes" and body[:4] == b"OggS"
    size = len(data)
    for spec, start, end in (("bytes=0-99", 0, 99), ("bytes=100-", 100, size - 1), ("bytes=-10", size - 10, size - 1),
                             (f"bytes=10-{size + 50}", 10, size - 1), ("bytes=-999999999", 0, size - 1)):
        status, headers, body = call(ctx.port, "GET", answer["url"], headers={"Range": spec})
        assert status == 206 and body == data[start:end + 1], spec
        assert headers["Content-Range"] == f"bytes {start}-{end}/{size}", spec
    for spec in (f"bytes={size}-", "bytes=-0", "bytes=50-10"):
        status, headers, _ = call(ctx.port, "GET", answer["url"], headers={"Range": spec})
        assert status == 416 and headers["Content-Range"] == f"bytes */{size}", spec
    for spec in ("bytes=0-1,5-6", "items=0-1", "bytes=-"):   # not one byte range: the whole file
        status, _, body = call(ctx.port, "GET", answer["url"], headers={"Range": spec})
        assert status == 200 and body == data, spec
    mtime = made[0].stat().st_mtime_ns
    status, again = post(ctx, "/api/jobs/current/listen", {"part": "guitar", "level": "expert"})
    assert status == 200 and again["cached"] is True and made[0].stat().st_mtime_ns == mtime
    # only parts, levels and names the server knows: a part or level the chart lacks, or any other value, is refused
    for value, why in (({"part": "bass", "level": "expert"}, "no bass on Expert"),
                       ({"part": "drums", "level": "hard"}, "no drums on Hard"),
                       ({"part": "../guitar", "level": "expert"}, "part is one of"),
                       ({"part": "guitar", "level": "expert/../../x"}, "part is one of"),
                       ({"part": ["guitar"], "level": "expert"}, "part is one of"), ({}, "part is one of")):
        status, answer = post(ctx, "/api/jobs/current/listen", value)
        assert status == 400 and why in answer["error"], value
    # a file in the work folder is served only when this server rendered it for this job, by its name
    (ctx.work / "listen" / "drums-expert-0123456789abcdef.ogg").write_bytes(b"OggS planted")
    (ctx.work / "listen" / "drums-expert.ogg").write_bytes(b"OggS planted")
    for name in ("drums-expert.ogg", "guitar-hard.ogg", made[0].name, "guitar-expert.ogg%00", "../pipeline.json",
                 "..%2Fpipeline.json", "%2e%2e%2fguitar-expert.ogg", "listen/guitar-expert.ogg", "",
                 "/etc/passwd", "GUITAR-EXPERT.OGG", "guitar-expert.ogg/", "guitar-expert"):
        assert get(ctx, base + name)[0] == 404, name
    status, answer = post(ctx, "/api/jobs/current/listen", {"part": "drums", "level": "expert"})
    assert status == 200 and answer["cached"] is False
    status, _, body = get(ctx, base + "drums-expert.ogg")
    assert status == 200 and body != b"OggS planted" and body[:4] == b"OggS"
    assert get(ctx, base + "guitar-expert.ogg")[0] == 200                # both of this job's
    # the next job's page does not get the last job's renders
    ctx.run()
    assert get(ctx, base + "guitar-expert.ogg")[0] == 404
    assert any("listen: guitar on expert rendered in" in line for line in ctx.lines)


def test_two_renders_of_one_part_at_once_both_answer(finished, monkeypatch):
    """Two tabs asking for the same part and level at once: one renders, the other waits for it and finds it (without
    the lock both render into the same temporary file, and one of them fails)."""
    from songcharter import listen
    ctx = finished
    job = ctx.run()
    listen_chart(job.out)
    real, calls = listen.render, []

    def slow(*a, **k):
        calls.append(a[1:3])
        time.sleep(0.5)
        return real(*a, **k)
    monkeypatch.setattr(listen, "render", slow)
    answers = [None, None]

    def ask(i):
        answers[i] = post(ctx, "/api/jobs/current/listen", {"part": "guitar", "level": "expert"})
    threads = [threading.Thread(target=ask, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert [a[0] for a in answers] == [200, 200], answers
    assert sorted(a[1]["cached"] for a in answers) == [False, True] and calls == [("guitar", "expert")]
    assert [p.name[:14] for p in (ctx.work / "listen").iterdir()] == ["guitar-expert-"]


def test_a_render_that_cannot_be_written_says_why(finished, monkeypatch):
    from songcharter import listen
    ctx = finished
    job = ctx.run()
    listen_chart(job.out)

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(listen, "cached", full)
    status, answer = post(ctx, "/api/jobs/current/listen", {"part": "guitar", "level": "expert"})
    assert status == 500 and answer["error"] == ("the guitar on Expert could not be made into sound: [Errno 28] No "
                                                 "space left on device"), answer
    assert not any("internal error" in line for line in ctx.lines)   # not logged as a bug


def test_a_chart_that_failed_its_gate_can_be_listened_to(finished):
    ctx = finished
    ctx.mode = "fail"
    job = ctx.run()
    listen_chart(job.out)
    res = json.loads(get(ctx, "/api/jobs/current/results")[2])
    assert res["ok"] is False and res["listen"]["parts"]["drums"] == ["expert"]
    status, answer = post(ctx, "/api/jobs/current/listen", {"part": "drums", "level": "expert"})
    assert status == 200 and get(ctx, answer["url"])[0] == 200


LISTEN_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [],
  value: "", attrs: {}, paused: true, played: 0,
  replaceChildren(...c) {   // a select keeps its value when an option has it, else takes the first
    this.children = c;
    if (this.tag === "listen-part" || this.tag === "listen-level") {
      if (!c.some((o) => o.value === this.value)) this.value = c.length ? c[0].value : "";
    }
  },
  append(...c) { this.children.push(...c); }, addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} },
  removeAttribute(k) { if (k === "src") this.src = undefined; },
  pause() { this.paused = true; }, play() { this.paused = false; this.played += 1; return Promise.resolve(); } });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node,
  addEventListener() {} };
const sent = [];
let answer = { status: 200, body: { url: "/api/jobs/current/listen/drums-expert.ogg", cached: false } };
const ctx = { document, window: { addEventListener() {} }, encodeURIComponent, console,
  fetch: async (path, init) => { sent.push({ path, method: init.method, headers: init.headers, body: init.body });
    return { status: answer.status, json: async () => answer.body }; },
  setInterval() {}, clearInterval() {}, setTimeout() {}, sessionStorage: { setItem() {}, getItem() { return null; } } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const opts = (id) => els[id].children.map((o) => [o.value, o.textContent]);
const out = {};
(async () => {
  ctx.renderListen({ parts: { guitar: ["expert", "hard"], drums: ["expert"] } }, "job 1");
  out.shown = { box: els["listen-box"].hidden, parts: opts("listen-part"), levels: opts("listen-level"),
                part: els["listen-part"].value, level: els["listen-level"].value, player: els["listen-audio"].hidden };
  els["listen-level"].value = "hard";
  els["listen-part"].value = "drums";
  ctx.listenLevels();
  out.drums = { levels: opts("listen-level"), level: els["listen-level"].value };
  await ctx.listenTo();
  out.sent = sent.slice();
  out.playing = { src: els["listen-audio"].src, hidden: els["listen-audio"].hidden, played: els["listen-audio"].played,
                  msg: els["listen-msg"].textContent, button: els.listen.disabled };
  answer = { status: 400, body: { error: "the chart in /x has no drums on Expert" } };
  await ctx.listenTo();
  out.refused = { msg: els["listen-msg"].textContent, player: els["listen-audio"].hidden,
                  src: els["listen-audio"].src === undefined, paused: els["listen-audio"].paused };
  answer = { status: 200, body: { url: "/api/jobs/current/listen/drums-expert.ogg", cached: true } };
  await ctx.listenTo();
  ctx.again();
  out.again = { paused: els["listen-audio"].paused, src: els["listen-audio"].src === undefined,
                player: els["listen-audio"].hidden };
  ctx.renderListen({ parts: { bass: ["medium", "easy"], drums: ["expert"] } }, "job 2");   // the next song's chart
  out.next = { parts: opts("listen-part"), levels: opts("listen-level"), part: els["listen-part"].value,
               level: els["listen-level"].value, box: els["listen-box"].hidden };
  ctx.renderListen({ parts: {}, why: "cannot read the chart" }, "job 2");
  out.none = { box: els["listen-box"].hidden };
  ctx.renderListen(null, "job 3");
  out.nothing = { box: els["listen-box"].hidden };
  console.log(JSON.stringify(out));
})();
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_offers_the_charts_parts_and_plays_the_render(tmp_path):
    """The Done screen's Listen control (app.js in node with a stand-in DOM): the parts and levels the results
    name, the guitar first; the levels follow the part; the button posts the part and level with the guard's header
    and plays the answer's URL (this job's); a refusal shows why and no player; "Chart another song" stops it; no
    parts, no control."""
    files = S.static_files()
    script = tmp_path / "listen.cjs"
    script.write_text(LISTEN_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(files["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["shown"] == {"box": False, "parts": [["guitar", "Guitar"], ["drums", "Drums"]],
                            "levels": [["expert", "Expert"], ["hard", "Hard"]], "part": "guitar", "level": "expert",
                            "player": True}
    assert out["drums"] == {"levels": [["expert", "Expert"]], "level": "expert"}
    assert len(out["sent"]) == 1 and out["sent"][0]["path"] == "/api/jobs/current/listen"
    assert out["sent"][0]["method"] == "POST" and out["sent"][0]["headers"]["X-Songcharter"] == "1"
    assert json.loads(out["sent"][0]["body"]) == {"part": "drums", "level": "expert"}
    assert out["playing"] == {"src": "/api/jobs/current/listen/drums-expert.ogg?job=job%201", "hidden": False,
                              "played": 1, "button": False,
                              "msg": "Drums on Expert, over the song. Listen for a tone that comes late or not at "
                                     "all, or tones where the song is quiet."}
    assert out["refused"] == {"msg": "the chart in /x has no drums on Expert", "player": True, "src": True,
                              "paused": True}
    assert out["again"] == {"paused": True, "src": True, "player": True}
    assert out["next"] == {"parts": [["bass", "Bass"], ["drums", "Drums"]], "levels": [["medium", "Medium"],
                           ["easy", "Easy"]], "part": "bass", "level": "medium", "box": False}
    assert out["none"] == {"box": True} and out["nothing"] == {"box": True}
    html = files["index.html"].decode()
    assert '<audio id="listen-audio" controls preload="auto" hidden></audio>' in html
    assert html.index('id="export-box"') < html.index('id="preview"') < html.index('id="listen-box"')   # M7-10


# ------------------------------------------------------------------------------------------------ M8-04: the UI pass

UI_PASS_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [],
  value: "", checked: false, open: false, title: "", href: "", src: "", on: {}, currentTime: 0,
  classes: new Set(), modal: 0,
  get classList() { const c = this.classes; return { add: (k) => c.add(k), remove: (k) => c.delete(k),
    toggle: (k, on) => (on ? c.add(k) : c.delete(k)) }; },
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener(kind, f) { this.on[kind] = f; }, removeAttribute(k) { this[k] = ""; }, pause() {},
  play() { return Promise.resolve(); }, scrollIntoView() {}, click() { if (this.on.click) this.on.click({}); },
  showModal() { this.open = true; this.modal += 1; }, close() { this.open = false; }, focus() {}, select() {},
  reset() {} });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node, title: "songcharter",
  visibilityState: "visible", addEventListener() {}, body: node("body") };
// the options form: the boxes and radios its selectors ask for, by name and value
const box = (name, value, checked) => Object.assign(node("input"), { name, value, checked, defaultChecked: checked });
const inputs = [box("instruments", "guitar", true), box("instruments", "bass", true), box("instruments", "drums", true),
  box("levels", "expert", true), box("levels", "hard", false), box("how", "quick", true), box("how", "best", false)];
const field = (value) => Object.assign(node("input"), { value });
const elements = { title: field(""), artist: field(""), album: field(""), year: field(""), genre: field(""),
  solos: field("labels"), solo_names: field(""), takes: field(""), device: field("auto"),
  preview: Object.assign(node("input"), { checked: true }), lyrics: field(""),
  stems: Object.assign(node("input"), { checked: false }), one_audio: Object.assign(node("input"), { checked: false }) };
els.options = Object.assign(node("form"), { elements,
  querySelectorAll(sel) { const m = /name=(\w+)\](:checked)?/.exec(sel);
    return inputs.filter((i) => i.name === m[1] && (!m[2] || i.checked)); },
  reset() { for (const i of inputs) i.checked = i.defaultChecked; elements.takes.value = ""; } });
const posted = [];
let openAnswer = [200, { opened: true }];
let job = { job: "j1", state: "running", upload: { name: "Song.mp3" }, started: 1000, now: 1000,
  estimate: { seconds: 412.4, takes: 4, device: "cuda", low_min: 9, high_min: 23 }, remaining: null };
const RESULTS = { job: "j1", state: "done", ok: true, folder: "/h/library/0123/Made-Up Band - A Song",
  name: "Made-Up Band - A Song", windows_path: "\\\\wsl.localhost\\Ubuntu\\h\\library\\0123\\Made-Up Band - A Song",
  installable: false, art: null, lyrics: null,
  listen: { parts: { guitar: ["expert", "hard"], drums: ["expert"] } },
  preview: { overview: "/p/overview.png", pages: ["/p/page_01.png", "/p/page_02.png", "/p/page_03.png"],
    page_s: 60, remarks: [],
    flags: ["guitar: gap 1:00.0-1:19.0 (5 measures)", "bass: gap 0:59.9-1:02.0 (1 measures)", "an odd line"],
    at: [{ part: "guitar", start: 60.0, page: 2 }, { part: "bass", start: 59.9, page: 1 }, null] } };
const ctx = { document, window: { addEventListener() {}, confirm: () => true }, XMLHttpRequest: class {},
  encodeURIComponent, console, setInterval() {}, clearInterval() {}, setTimeout() {}, TextDecoder,
  navigator: {}, sessionStorage: { setItem() {}, getItem() { return null; } },
  fetch: async (path, init) => {
    const body = init && init.body ? JSON.parse(init.body) : null;
    if (init && init.method === "POST") posted.push([path, body]);
    if (path === "/api/jobs/current") return { status: 200, json: async () => JSON.parse(JSON.stringify(job)) };
    if (/^\/api\/jobs\/[^/]+\/results$/.test(path)) return { status: 200, json: async () => RESULTS };
    // M8-10: the Done screen names its song by the job id the results gave
    if (path === "/api/jobs/j1/listen") return { status: 200, json: async () => ({ url: "/l/guitar-expert.ogg" }) };
    if (path === "/api/open") return { status: openAnswer[0], json: async () => openAnswer[1] };
    if (/^\/api\/jobs\/[^/]+\/events$/.test(path)) return { status: 200, body: { getReader: () => ({
      read: () => new Promise(() => {}) }) } };
    return { status: 404, json: async () => ({}) };
  } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
const how = () => inputs.filter((i) => i.name === "how" && i.checked).map((i) => i.value);
const out = {};
(async () => {
  await ctx.start();   // the page's listeners, as the browser starts it (no job yet)
  const up = { id: "u1", name: "Song.mp3", bytes: 4e6, tags: {}, origin: {} };
  // Best or Quick on a GPU: each with its minutes; what each sends
  ctx.fillOptions({ ...up, choices: { gpu: true, best: { takes: 4, low_min: 9, high_min: 23 },
                                      quick: { takes: 1, low_min: 4, high_min: 10 } } });
  out.gpu = { choice: els.choice.hidden, cpu: els["choice-cpu"].hidden, best: els["best-label"].textContent,
              quick: els["quick-label"].textContent, folded: ["more", "lyrics-box", "pictures-box"].map((i) => els[i].open) };
  out.filled = ctx.readOptions();
  inputs.find((i) => i.value === "quick").checked = true;
  inputs.find((i) => i.value === "best").checked = false;
  vm.runInContext("choose()", ctx);
  out.quick = ctx.readOptions();
  inputs.find((i) => i.value === "best").checked = true;
  inputs.find((i) => i.value === "quick").checked = false;
  vm.runInContext("choose()", ctx);
  out.bestAgain = ctx.readOptions();
  elements.takes.value = "3";
  vm.runInContext("typedTakes()", ctx);
  out.typed3 = { how: how(), takes: ctx.readOptions().takes };
  elements.takes.value = "1";
  vm.runInContext("typedTakes()", ctx);
  out.typed1 = how();
  elements.takes.value = "";
  vm.runInContext("typedTakes()", ctx);
  out.typedNone = how();
  elements.takes.value = "4";
  vm.runInContext("typedTakes()", ctx);
  out.typed4 = how();
  // the CPU: no choice, a line with its minutes; what it sends is the defaults
  ctx.fillOptions({ ...up, choices: { gpu: false, best: null, quick: { takes: 1, low_min: 12, high_min: 21 } } });
  out.cpu = { choice: els.choice.hidden, cpu: els["choice-cpu"].hidden, line: els["choice-cpu"].textContent,
              sent: ctx.readOptions() };
  ctx.fillOptions({ ...up, choices: { gpu: false, best: null, quick: null } });
  out.cpuNoMinutes = els["choice-cpu"].textContent;
  // the time left: struck first estimate, the line counted down on the server's clock
  job = { ...job, remaining: { from: 1264, low_s: 494.6, high_s: 769.0, takes_left: 3 }, now: 1264 };
  await ctx.attach();
  await settle();
  const left = () => ({ text: els["progress-remaining"].textContent, hidden: els["progress-remaining"].hidden,
                        struck: els["progress-estimate"].classes.has("struck") });
  out.left = left();
  vm.runInContext("state.offset += 300", ctx);   // five minutes on
  vm.runInContext("tick()", ctx);
  out.later = left();
  vm.runInContext("state.offset += 600", ctx);   // past the high end
  vm.runInContext("tick()", ctx);
  out.past = left();
  job = { ...job, remaining: { from: 2000, low_s: 19.9, high_s: 63.6, takes_left: 0 }, now: 2000 };
  await ctx.attach();
  await settle();
  out.guitarDone = left();
  job = { ...job, remaining: null, now: 3000 };
  await ctx.attach();
  await settle();
  out.none = left();
  job = { ...job, remaining: { from: 3264, low_s: 494.6, high_s: 769.0, takes_left: 3 } };
  ctx.handle({ event: "take", index: 2, count: 4, seed: 202, at: 3264 });   // the second take: the server is asked
  await settle();
  out.asked = left();
  job = { ...job, remaining: { from: 3400, low_s: 19.9, high_s: 63.6, takes_left: 0 }, now: 3400 };
  ctx.handle({ event: "stage_end", stage: "guitar", seconds: 400, cached: false, at: 3400 });   // asked again
  await settle();
  out.guitarEnded = left();
  // the end names the song; Open folder with the Windows path as its hover text
  ctx.handle({ event: "result", ok: true, exit: 0, folder: RESULTS.folder, work: "/w", preview: "/p", summary: "",
               at: 3500 });
  out.doneText = els["done-text"].textContent;
  out.builtBefore = els["built-row"].hidden;
  await settle();
  out.built = { hidden: els["built-row"].hidden, title: els["open-built"].title };
  openAnswer = [400, { error: "A Song's folder is not there any more: it was moved or deleted" }];
  els["open-built"].on.click({});
  await settle();
  out.refused = { hidden: els["built-msg"].hidden, text: els["built-msg"].textContent };
  openAnswer = [200, { opened: true }];
  els["open-built"].on.click({});
  await settle();
  out.openedLater = els["built-msg"].hidden;
  els["done-screen"].hidden = true;   // as after Add a song: the next chart's end opens it
  out.failedText = (ctx.handle({ event: "result", ok: false, exit: 1, folder: "/h/library/0123/A Song.failed",
                                 work: "/w", preview: null, summary: "", at: 3600 }), els["done-text"].textContent);
  await settle();
  // the flags: their start a link to the page that shows it, in the lightbox; Listen here for the parts it has
  ctx.renderListen(RESULTS.listen, "j1");
  ctx.renderPreview(RESULTS.preview, "j1");
  const items = els.flags.children;
  const linkOf = (li) => li.children.find((c) => c && c.tag === "a");
  const listenOf = (li) => li.children.find((c) => c && c.tag === "button");
  out.flags = items.map((li) => ({ link: linkOf(li) ? [linkOf(li).textContent, linkOf(li).title] : null,
    listen: !!listenOf(li), text: li.children.map((c) => (typeof c === "string" ? c : c.textContent)).join("") }));
  let prevented = 0;
  linkOf(items[0]).on.click({ button: 0, preventDefault() { prevented += 1; } });
  out.box = { open: els.lightbox.open, modal: els.lightbox.modal, src: els["lightbox-img"].src,
              title: els["lightbox-title"].textContent, prevented };
  els.lightbox.on.keydown({ key: "ArrowRight", preventDefault() {} });
  out.right = [els["lightbox-img"].src, els["lightbox-title"].textContent];
  els.lightbox.on.keydown({ key: "ArrowRight", preventDefault() {} });
  out.last = { src: els["lightbox-img"].src, next: els["lightbox-next"].disabled };
  linkOf(items[1]).on.click({ button: 0, ctrlKey: true, preventDefault() { prevented += 1; } });   // a new tab
  out.ctrl = { prevented, modal: els.lightbox.modal };
  els["lightbox-close"].on.click({});
  out.closed = els.lightbox.open;
  els["overview-link"].on.click({ button: 0, preventDefault() {} });
  out.overview = { src: els["lightbox-img"].src, prev: els["lightbox-prev"].disabled, open: els.lightbox.open,
                   title: els["lightbox-title"].textContent };
  els["listen-level"].value = "hard";   // chosen in the Listen box earlier: Listen here is on Expert
  listenOf(items[0]).on.click({});
  await settle();
  out.listen = { posted: posted.filter((p) => p[0].endsWith("/listen")), at: els["listen-audio"].currentTime,
                 part: els["listen-part"].value, level: els["listen-level"].value, box: els.lightbox.open };
  els["listen-audio"].currentTime = 0;
  els["listen-audio"].on.loadedmetadata();
  out.seekAgain = els["listen-audio"].currentTime;
  out.opened = posted.filter((p) => p[0] === "/api/open");
  // the Songs folder: the guess in the box, said to be a guess; a found folder as before
  const ch = (value) => vm.runInContext(`state.ch = ${JSON.stringify(value)}`, ctx);
  ch({ folder: null, windows_path: null, source: "not found", guess: "C:\\Users\\Made Up\\Documents\\Clone Hero\\Songs" });
  document.getElementById("ch-form").elements = { folder: field("") };
  ctx.renderCloneHero(false);
  out.guess = { form: els["ch-form"].hidden, value: els["ch-form"].elements.folder.value, where: els["ch-where"].textContent };
  ch({ folder: null, windows_path: null, source: "not found", guess: null });
  ctx.renderCloneHero(false);
  out.noGuess = { value: els["ch-form"].elements.folder.value, where: els["ch-where"].textContent };
  // the folder he gave is not there today: asked, the box folded, and Try again; it holds the folder when he changes it
  const chSays = () => ({ where: els["ch-where"].textContent, form: els["ch-form"].hidden, again: els["ch-again"].hidden,
    change: els["ch-change"].hidden, install: els.install.hidden });
  ch({ folder: null, windows_path: null, source: "saved folder missing", missing: "D:\\CH\\Songs", guess: "C:\\G" });
  ctx.renderCloneHero(false);
  out.missing = chSays();
  ctx.renderCloneHero(true);
  out.missingBox = { ...chSays(), value: els["ch-form"].elements.folder.value };
  // he gave the folder around it
  ch({ folder: "/mnt/d/CH/Songs", windows_path: "D:\\CH\\Songs", source: "saved", inner: true, guess: "C:\\G" });
  ctx.renderCloneHero(false);
  out.inner = chSays();
  ch({ folder: "/mnt/d/CH/Songs", windows_path: "D:\\CH\\Songs", source: "saved", guess: "C:\\G" });
  ctx.renderCloneHero(false);
  out.found = { form: els["ch-form"].hidden, where: els["ch-where"].textContent };
  ctx.renderCloneHero(true);
  out.editing = els["ch-form"].elements.folder.value;
  // a flag whose page is past the pages there are: its text without a link, and no TypeError (M8-04's review, F2)
  ctx.renderPreview({ ...RESULTS.preview, flags: ["guitar: gap 9:00.0-9:10.0 (2 measures)"],
                      at: [{ part: "guitar", start: 540, page: 9 }] }, "j1");
  out.pastEnd = els.flags.children.map((li) => li.children.map((c) => (typeof c === "string" ? c : c.tag)));
  out.rounding = JSON.parse(process.argv[3]).map(([lo, hi]) => ctx.roundMinutes(lo, hi));
  out.big = ctx.remainingText({ from: 0, low_s: 1900, high_s: 2300, takes_left: 1 }, 0);
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_ui_pass_page(tmp_path):
    """M8-04 (app.js in node with a stand-in DOM): Best or Quick on a GPU, each with its minutes, filling only the
    takes box, so Best sends today's defaults (no takes) and Quick takes 1, a typed number checking the matching choice
    or neither; on the CPU no choice and a line; the time left once the first take is timed, under the struck first
    estimate and counted down; the Done screen naming the song, not its Linux path, with Open folder ("built") and the
    Windows path as its hover text; each flag's start a link to its page in the lightbox (arrows, Close, a ctrl-click
    left to the browser) and Listen here from a second before it, on Expert; the Songs folder's guess said to be one."""
    script = tmp_path / "ui_pass.cjs"
    script.write_text(UI_PASS_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    from songcharter.ui import estimate as E
    grid = [(lo, hi) for lo in (0, 59, 60, 61, 119, 1799, 1800, 1861, 3000) for hi in (0, 61, 90, 1510, 1799, 1801,
                                                                                        1861, 2300, 3601)]
    done = subprocess.run(["node", str(script), str(app_js), json.dumps(grid)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["rounding"] == [list(E.round_minutes(lo, hi)) for lo, hi in grid]   # the page's copy of the rounding
    assert out["big"] == "About 30 to 40 more minutes, from how long the first guitar take took."
    defaults = {"instruments": ["guitar", "bass", "drums"], "levels": ["expert"], "solos": "labels", "device": "auto",
                "preview": True, "stems": False, "one_audio": False, "engine": "fretformer2"}   # M8-12: the stems off, the split audio on
    # the owner's decision of 2026-11-09: Quick (1 take) is the default, Best (4 takes) slower and only sometimes
    # better (break: Best checked first, or Quick sending --takes 1 and Best nothing, as before)
    assert out["gpu"] == {"choice": False, "cpu": True,
                          "best": ("Best chart (4 guitar takes, about 9 to 23 minutes): slower, and only sometimes "
                                   "better"),
                          "quick": "Quick chart (1 guitar take, about 4 to 10 minutes)",
                          "folded": [False, False, False]}
    assert out["filled"] == defaults and out["quick"] == defaults   # as filled, and Quick chosen: the defaults
    assert out["bestAgain"] == {**defaults, "takes": 4}
    assert out["typed3"] == {"how": [], "takes": 3} and out["typed1"] == ["quick"] and out["typedNone"] == ["quick"]
    assert out["typed4"] == ["best"]
    assert out["cpu"] == {"choice": True, "cpu": False, "sent": defaults,
                          "line": "This PC charts the guitar on the CPU, so it makes 1 guitar take: about 12 to 21 "
                                  "minutes for this song."}
    assert out["cpuNoMinutes"] == "This PC charts the guitar on the CPU, so it makes 1 guitar take."
    first = ", from how long the first guitar take took."
    assert out["left"] == {"text": f"About 8 to 13 more minutes{first}", "hidden": False, "struck": True}
    assert out["later"] == {"text": f"About 3 to 8 more minutes{first}", "hidden": False, "struck": True}
    assert out["past"] == {"text": "Nearly done, or taking longer than estimated.", "hidden": False, "struck": True}
    assert out["guitarDone"] == {"text": "About 1 to 2 more minutes: the guitar is done.", "hidden": False,
                                 "struck": True}
    assert out["none"] == {"text": "", "hidden": True, "struck": False}
    assert out["asked"] == {"text": f"About 8 to 13 more minutes{first}", "hidden": False, "struck": True}
    assert out["guitarEnded"] == {"text": "About 1 to 2 more minutes: the guitar is done.", "hidden": False,
                                  "struck": True}
    assert out["doneText"] == "Made-Up Band - A Song is charted and passed its check." and "/" not in out["doneText"]
    assert out["builtBefore"] is True
    assert out["built"] == {"hidden": False, "title": "\\\\wsl.localhost\\Ubuntu\\h\\library\\0123\\Made-Up Band - A Song"}
    assert out["failedText"] == ("A Song did not pass the check, so it is kept for a look (Open folder), not for "
                                 "Clone Hero.")
    assert out["flags"] == [
        {"link": ["1:00.0", "Page 2"], "listen": True, "text": "guitar: gap 1:00.0-1:19.0 (5 measures) Listen here"},
        {"link": ["0:59.9", "Page 1"], "listen": False, "text": "bass: gap 0:59.9-1:02.0 (1 measures)"},
        {"link": None, "listen": False, "text": "an odd line"}]
    assert out["box"] == {"open": True, "modal": 1, "src": "/p/page_02.png?job=j1", "title": "Page 2 of 3",
                          "prevented": 1}
    assert out["right"] == ["/p/page_03.png?job=j1", "Page 3 of 3"]
    assert out["last"] == {"src": "/p/page_03.png?job=j1", "next": True}
    assert out["ctrl"] == {"prevented": 1, "modal": 1}
    assert out["closed"] is False
    assert out["overview"] == {"src": "/p/overview.png?job=j1", "prev": True, "open": True, "title": "Overview"}
    assert out["pastEnd"] == [["guitar: gap 9:00.0-9:10.0 (2 measures)"]]
    assert out["listen"] == {"posted": [["/api/jobs/j1/listen", {"part": "guitar", "level": "expert"}]],
                             "at": 59, "part": "guitar", "level": "expert", "box": False}
    assert out["seekAgain"] == 59
    assert out["opened"] == [["/api/open", {"what": "built", "job": "j1"}]] * 2
    assert out["refused"] == {"hidden": False, "text": "A Song's folder is not there any more: it was moved or deleted"}
    assert out["openedLater"] is True   # a later open that works clears the refusal
    assert out["guess"]["form"] is False and out["guess"]["value"] == "C:\\Users\\Made Up\\Documents\\Clone Hero\\Songs"
    assert "The box holds a guess" in out["guess"]["where"] and "no folder is there" in out["guess"]["where"]
    assert out["noGuess"] == {"value": "", "where": "songcharter did not find your Clone Hero Songs folder: give it "
                                                    "below."}
    # breaks: Documents or the box taken for the missing folder; Install offered; the inner folder not said
    away = "Your Songs folder D:\\CH\\Songs is not there: is its drive connected? Connect it, then press Try again, or "
    assert out["missing"] == {"where": away + "give another folder.", "form": True, "again": False, "change": False,
                              "install": True}
    # (break: the button hidden while the box is open, and the line still naming it)
    assert out["missingBox"] == {"where": away + "give another folder below.", "form": False, "again": False,
                                 "change": True, "install": True, "value": "D:\\CH\\Songs"}
    assert out["inner"] == {"where": "Into D:\\CH\\Songs, the Songs folder inside the one you gave", "form": True,
                            "again": True, "change": False, "install": False}
    assert out["found"] == {"form": True, "where": "Into D:\\CH\\Songs"}
    assert out["editing"] == "D:\\CH\\Songs"
    html = S.static_files()["index.html"].decode()
    assert html.count('type="submit"') == 3   # "Chart it" at the top and at the end, and the Songs folder's form
    assert html.index('id="chart-top"') < html.index('name="title"') < html.index('id="chart"')
    for fold in ('<details id="more" class="fold">', '<details id="lyrics-box" class="fold">',
                 '<details id="pictures-box" class="fold">'):
        assert fold in html
    more = html[html.index('<details id="more"'):html.index("</details>", html.index('<details id="more"'))]
    assert 'name="takes"' in more and 'name="device"' in more and 'name="preview"' in more
    assert html.count("<dialog") == 1 and 'id="lightbox"' in html


def test_open_folder_built_opens_the_results_own_folder_only(finished, tmp_path, monkeypatch):
    """M8-04 item 5: POST /api/open {"what": "built"} opens the current result's folder, before any install and for a
    build that failed its check too (it is for a look); the page never names a path: any other `what` (a path among
    them) is refused, and a path beside "built" is not read. The results carry the folder's Windows path, the button's
    hover text."""
    from songcharter import wsl
    ctx = finished
    assert post(ctx, "/api/open", {"what": "built"})[0] == 400   # no job yet
    job = ctx.run()
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "distro", lambda: "Ubuntu")
    opened = []
    monkeypatch.setattr(wsl, "open_url", lambda target: opened.append(target) or True)
    windows = "\\\\wsl.localhost\\Ubuntu" + str(job.out).replace("/", "\\")
    status, answer = post(ctx, "/api/open", {"what": "built", "path": str(tmp_path)})
    assert status == 200 and answer == {"opened": True, "path": str(job.out), "windows_path": windows}
    assert opened == [windows]
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["windows_path"] == windows
    for what in (str(job.out), str(tmp_path), "../built", "Built", None, ["built"]):
        status, answer = post(ctx, "/api/open", {"what": what})
        assert status == 400 and answer["error"] == "what is one of song, exports, built, earlier, replaced", what
    assert opened == [windows]
    ctx.mode = "fail"
    job = ctx.run()
    status, answer = post(ctx, "/api/open", {"what": "built"})
    assert status == 200 and answer["path"] == str(job.out) and opened[-1].endswith(job.out.name)
    shutil.rmtree(job.out)
    status, answer = post(ctx, "/api/open", {"what": "built"})   # by the song's name, never the Linux path
    assert status == 400 and answer["error"] == f"{job.out.name}'s folder is not there any more: it was moved or deleted"
    assert str(job.out.parent) not in answer["error"]


def test_the_results_link_each_flag_to_a_page_there_is(finished):
    """M8-04's review, F2: the results route counts the preview's pages for the flags' links: with three pages, flags
    at a page's edges link to the page that shows them, and one past the last page to the last, never a page the
    route does not serve (the page would find no picture for it)."""
    ctx = finished
    ctx.run()
    preview = ctx.work / "preview"
    (preview / "page_03.png").write_bytes(b"\x89PNG")
    flags = ["guitar: gap 0:59.9-1:02.0 (1 measures)", "bass: gap 1:00.0-1:04.0 (2 measures)",
             "drums: notes in silence 1:59.9-2:01.0 (1 measures)", "guitar: gap 2:00.0-2:10.0 (3 measures)",
             "bass: notes after audio 3:30.0-3:31.0 (1 measures)", "no Hard level"]
    pipeline = json.loads((ctx.work / "pipeline.json").read_text(encoding="utf-8"))
    pipeline["preview"]["flags"] = flags
    (ctx.work / "pipeline.json").write_text(json.dumps(pipeline), encoding="utf-8")
    pv = json.loads(get(ctx, "/api/jobs/current/results")[2])["preview"]
    assert len(pv["pages"]) == 3 and pv["flags"] == flags
    assert [a and (a["part"], a["start"], a["page"]) for a in pv["at"]] == [
        ("guitar", 59.9, 1), ("bass", 60.0, 2), ("drums", 119.9, 2), ("guitar", 120.0, 3), ("bass", 210.0, 3), None]
    for a in pv["at"]:
        if a:
            assert get(ctx, pv["pages"][a["page"] - 1])[0] == 200


def test_a_flag_links_to_the_page_that_shows_its_start():
    """M8-04 item 6: floor(start / page seconds) + 1, a page showing [(n - 1) * 60, n * 60) s; a flag on a page's edge
    is on the next page, one past the last page on the last, a negative start on the first; the start read from the
    flag's text (preview.Flag's form); the page length is preview.render_pages' default, which the pipeline uses."""
    import inspect
    from songcharter import preview
    assert S.PAGE_S == inspect.signature(preview.render_pages).parameters["page_s"].default == 60.0
    edges = {0.0: 1, 59.9: 1, 59.99: 1, 60.0: 2, 60.1: 2, 119.9: 2, 120.0: 3, 179.9: 3, 180.0: 3, 1e6: 3, -1.0: 1}
    assert {s: S.flag_page(s, 3) for s in edges} == edges
    assert S.flag_page(10.0, 0) is None and S.flag_page(10.0, 1) == 1
    assert S.flag_page(45.0, 3, page_s=30.0) == 2
    flag = preview.Flag("bass", "rings past its sustain", 605.34, 609.0, 1)
    assert str(flag) == "bass: rings past its sustain 10:05.3-10:09.0 (1 measures)"
    assert S.flag_at(str(flag), 11) == {"part": "bass", "start": 605.3, "page": 11}
    assert S.flag_at("guitar: gap 1:00.0-1:19.0 (5 measures)", 4) == {"part": "guitar", "start": 60.0, "page": 2}
    assert S.flag_at("drums: notes after audio 3:59.9-4:02.0 (1 measures)", 4)["page"] == 4
    assert S.flag_at("guitar: gap 0:12-0:16", 4)["start"] == 12.0   # whole seconds read too
    for text in ("no Hard level", "vocals: gap 0:12.0-0:16.0 (2 measures)", "guitar: gap 0:12.0", ""):
        assert S.flag_at(text, 4) is None, text


def test_the_songs_folders_guess_is_always_given(finished, tmp_path, monkeypatch):
    """M8-04 item 7: /api/clonehero gives `guess` (<Documents>\\Clone Hero\\Songs as Windows names it) whether or not a
    Songs folder is found (clonehero.describe gives it only when none is), so the page's field can start from it;
    nothing read from Clone Hero's own settings. Without Documents, no guess."""
    from songcharter import wsl
    ctx = finished
    assert json.loads(get(ctx, "/api/clonehero")[2])["guess"] is None   # not in WSL: no Documents
    mnt = tmp_path / "mnt" / "c"
    documents = mnt / "Users" / "Made Up" / "Documents" / "Clone Hero" / "Songs"
    monkeypatch.setattr(wsl, "MNT_C", mnt)
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    ctx.app._documents = (documents,)
    guess = "C:\\Users\\Made Up\\Documents\\Clone Hero\\Songs"
    found = json.loads(get(ctx, "/api/clonehero")[2])
    assert found["folder"] is None and found["guess"] == guess
    other = mnt / "Games" / "Songs"
    other.mkdir(parents=True)
    assert post(ctx, "/api/clonehero", {"folder": str(other)})[0] == 200
    found = json.loads(get(ctx, "/api/clonehero")[2])
    assert found["folder"] == str(other) and found["source"] == "saved" and found["guess"] == guess
    documents.mkdir(parents=True)
    found = json.loads(get(ctx, "/api/clonehero")[2])
    assert found["guess"] == guess


@pytest.mark.parametrize("doctor, gpu", [
    ({"device": {"chosen": "cuda"}, "guitar_device": "cuda"}, True),
    ({"device": {"chosen": "cuda"}, "guitar_device": None}, True),
    ({"device": {"chosen": "cuda"}, "guitar_device": "cpu"}, False),   # autochart's CUDA provider did not load
    ({"device": {"chosen": "cpu"}, "guitar_device": "cpu"}, False),
    ({"device": {"chosen": None}}, False)])
def test_best_or_quick_offered_on_the_gpu_with_each_ones_estimate(tmp_path, doctor, gpu):
    """M8-04 item 8, with the owner's decision of 2026-11-09 (1 take is the default on the GPU too): the upload's
    `choices`: on a PC that charts the guitar on the GPU, Quick (every option at its default: 1 take) and Best (4
    takes), each estimate.for_job's range for this song; elsewhere no choice, and Quick's range (1 take) for the line;
    and what each choice sends is the command line's own: Quick no --takes (the pipeline's 1), Best --takes=4
    (break: the default back to 4 takes: Quick's range is 4 takes')."""
    from songcharter.ui import estimate as E
    app = S.App(tmp_path, report=lambda: {**DOCTOR, **doctor})
    c = app.choices(241.0)
    auto, guitar = doctor["device"]["chosen"], doctor.get("guitar_device")
    assert c["gpu"] is gpu
    assert c["quick"] == E.for_job(241.0, J.parse_options({}), auto, guitar)
    assert c["best"] == (E.for_job(241.0, J.parse_options({"takes": 4}), auto, guitar) if gpu else None)
    if auto is not None:
        assert c["quick"]["takes"] == 1
    if gpu:
        assert c["best"]["takes"] == 4 and c["quick"]["high_s"] < c["best"]["low_s"] * 2
        assert (c["quick"]["low_min"], c["quick"]["high_min"]) == (2, 7)   # a 4-minute song: the guide's minutes
    none = app.choices(None)
    assert (none["gpu"], none["best"], none["quick"], none["new"]) == (gpu, None, None, None)
    quick = J.chart_command(Path("s.wav"), Path("out"), J.parse_options({}), None)
    best = J.chart_command(Path("s.wav"), Path("out"), J.parse_options({"takes": 4}), None)
    assert not any(a.startswith("--takes") for a in quick) and best == quick + ["--takes=4"]
    html = S.static_files()["index.html"].decode()   # Quick checked, first; Best said to be slower
    assert html.index('value="quick" checked>') < html.index('value="best">') and 'value="best" checked' not in html
    assert ">Best chart (4 guitar takes): slower, and only sometimes better</span>" in html
    assert 'placeholder="default: 1 (Best chart: 4)"' in html


# ------------------------------------------------------------------------------------------------ the queue (M8-10)

def test_a_finished_songs_routes_by_its_job_id_after_the_next_has_started(finished, tmp_path, monkeypatch):
    """M8-10: a finished song's Done screen (Look) after the next song is the current job: its results, preview,
    install, zip, Listen and Open folder by its job id (`current` stays the latest), and after a restart too, from
    queue.json; an id that is no job's 404."""
    ctx = finished
    first = ctx.run()
    status, ctx.upload = upload(ctx, song(tmp_path / "t.wav", 2.0), "Other Song.wav")
    assert status == 200
    second = ctx.run()
    assert ctx.app.jobs.current is second and first.id != second.id and first.out != second.out
    status, _, body = get(ctx, f"/api/jobs/{first.id}/results")
    res = json.loads(body)
    assert status == 200 and res["job"] == first.id and res["folder"] == str(first.out) and res["installable"]
    assert res["preview"]["overview"] == f"/api/jobs/{first.id}/preview/overview.png"
    assert get(ctx, res["preview"]["pages"][0])[0] == 200
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["folder"] == str(second.out)
    snap = json.loads(get(ctx, f"/api/jobs/{first.id}")[2])
    assert snap["state"] == "done" and snap["events"][-1]["event"] == "result" and snap["kept"] is True
    for path in ("/api/jobs/20000101-000000/results", "/api/jobs/x/results", "/api/jobs/../current/results",
                 "/api/jobs/20000101-000000/events", f"/api/jobs/{first.id}/nope",
                 f"/api/jobs/{first.id}/preview/x.png",
                 f"/api/jobs/{first.id}/art/album.jpg", f"/api/jobs/{first.id}/listen/guitar-expert.ogg"):
        assert get(ctx, path)[0] == 404, path
    # its album art by its own job id too, as the preview and Listen (the v0.5.0 review's tests-3; break: the art's URL
    # on "current", which is the next song's while it charts)
    (first.out / "album.jpg").write_bytes(b"\xff\xd8\xffmade-up")
    art = json.loads(get(ctx, f"/api/jobs/{first.id}/results")[2])["art"]["album_art"]
    assert art == f"/api/jobs/{first.id}/art/album.jpg" and get(ctx, art)[2] == b"\xff\xd8\xffmade-up"
    songs = tmp_path / "Songs"
    songs.mkdir()
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    status, answer = post(ctx, f"/api/jobs/{first.id}/install", {"replace": False})
    assert status == 200 and answer["installed"] == str(songs / first.out.name)
    status, answer = post(ctx, f"/api/jobs/{first.id}/export/zip")
    assert status == 200 and answer["name"].startswith(first.out.name) and answer["name"].endswith(".zip")
    from songcharter import wsl
    monkeypatch.setattr(wsl, "open_url", lambda url: True)
    status, answer = post(ctx, "/api/open", {"what": "built", "job": first.id})
    assert status == 200 and answer["path"] == str(first.out)
    status, answer = post(ctx, "/api/open", {"what": "built", "job": "../x"})   # not an id: refused (M8-13)
    assert status == 400 and answer["error"] == "job is a chart's id: no such chart"
    assert post(ctx, "/api/open", {"what": "built"})[1]["path"] == str(second.out)   # none: the current one
    listen_chart(first.out)
    status, answer = post(ctx, f"/api/jobs/{first.id}/listen", {"part": "guitar", "level": "expert"})
    assert status == 200 and answer["url"] == f"/api/jobs/{first.id}/listen/guitar-expert.ogg", answer
    status, headers, body = get(ctx, answer["url"])
    assert status == 200 and headers["Content-Type"] == "audio/ogg" and body[:4] == b"OggS"
    assert get(ctx, "/api/jobs/current/listen/guitar-expert.ogg")[0] == 404   # the second's: none rendered
    # after a restart: the list from queue.json, and Look and Install by the job's id
    again = S.App(ctx.home, jobs=J.Jobs(ctx.home), log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR)
    kept = again.queue.job(first.id)
    assert kept is not None and again.jobs.current is None
    assert S.results(kept, first.id)["folder"] == str(first.out) and again.queue.snapshot()["paused"] is None
    assert [e["state"] for e in again.queue.snapshot()["entries"]] == ["ready", "ready"]


def test_a_look_open_on_a_song_the_list_has_dropped_keeps_working(finished, tmp_path, monkeypatch):
    """The v0.5.0 review's correct-1: song A's Done screen (Look) is open by A's job id; Clear the list (or the trim)
    takes A out of the list. Its results, preview, album art, snapshot, Install, the zip, Open folder and Listen by
    A's id still answer, through its chart in the library (the server's own record of A's folder, never a path from
    the page), named by A's id; an id that was never a job's stays 404, and a chart deleted since is said gone by its
    name (break: Handler._job without Queue.dropped_chart: 404 and "no finished chart yet")."""
    from songcharter import cache, wsl
    ctx = finished
    root = tmp_path / "cache"
    monkeypatch.setattr(ctx.app, "_cache_root", root)
    songs = tmp_path / "Songs"
    songs.mkdir()
    assert post(ctx, "/api/clonehero", {"folder": str(songs)})[0] == 200
    first = ctx.run()
    work = root / "work" / f"song-{first.upload['id']}"   # its work folder in the cache, as a real chart's is
    work.mkdir(parents=True)
    cache.mark(work, Path("s.wav"), first.upload["id"], None)
    (work / "preview").mkdir()
    (work / "preview" / "overview.png").write_bytes(b"\x89PNG\r\n\x1a\nmade-up")
    (work / "pipeline.json").write_text(json.dumps({"assemble": {"folder": str(first.out), "ok": True},
                                                    "preview": {"ok": True, "flags": [], "remarks": []}}))
    (first.out / "album.jpg").write_bytes(b"\xff\xd8\xffmade-up")
    listen_chart(first.out)
    status, ctx.upload = upload(ctx, song(tmp_path / "t.wav", 2.0), "Other Song.wav")
    second = ctx.run()
    assert post(ctx, "/api/queue/clear")[0] == 200 and ctx.app.queue.snapshot()["entries"] == []
    assert ctx.app.queue.job(first.id) is None   # out of the list
    status, _, body = get(ctx, f"/api/jobs/{first.id}/results")
    res = json.loads(body)
    assert status == 200 and res["job"] == first.id and res["folder"] == str(first.out) and res["installable"]
    assert res["preview"]["overview"] == f"/api/jobs/{first.id}/preview/overview.png"
    assert get(ctx, res["preview"]["overview"])[2] == b"\x89PNG\r\n\x1a\nmade-up"
    assert res["art"]["album_art"] == f"/api/jobs/{first.id}/art/album.jpg"
    assert get(ctx, res["art"]["album_art"])[2] == b"\xff\xd8\xffmade-up"
    snap = json.loads(get(ctx, f"/api/jobs/{first.id}")[2])
    assert snap["job"] == first.id and snap["events"][-1]["folder"] == str(first.out)
    status, answer = post(ctx, f"/api/jobs/{first.id}/install", {"replace": False})
    assert status == 200 and answer["installed"] == str(songs / first.out.name)
    assert post(ctx, f"/api/jobs/{first.id}/export/zip")[0] == 200
    monkeypatch.setattr(wsl, "open_url", lambda url: True)
    status, answer = post(ctx, "/api/open", {"what": "built", "job": first.id})
    assert status == 200 and answer["path"] == str(first.out)
    status, answer = post(ctx, f"/api/jobs/{first.id}/listen", {"part": "guitar", "level": "expert"})
    assert status == 200 and answer["url"] == f"/api/jobs/{first.id}/listen/guitar-expert.ogg", answer
    assert get(ctx, answer["url"])[2][:4] == b"OggS"
    assert json.loads(get(ctx, "/api/jobs/current/results")[2])["folder"] == str(second.out)   # current unchanged
    assert get(ctx, "/api/jobs/20000101-000000/results")[0] == 404   # never a job's: as before
    shutil.rmtree(first.out)   # deleted in Windows since: said by its name, as for a library chart
    status, answer = post(ctx, f"/api/jobs/{first.id}/install", {"replace": True})
    assert status == 400 and answer["error"] == (f"{first.out.name}'s folder is not there any more: it was moved or "
                                                 "deleted")
    assert get(ctx, f"/api/jobs/{first.id}/results")[0] == 404


def test_a_looks_preview_is_its_own_charts_not_a_later_versions(finished):
    """v0.5.0's gate: version 2 of a song (M8-14's "Chart it differently": the same song, so the same work folder)
    leaves that folder's preview and pipeline.json its own. Version 1's Look by its job id (its entry in the list,
    and after a restart) then has no preview and says why, and its preview route 404s; it has none of version 2's
    lyrics counts, art source or stems' why either, only its own folder's album art; version 2's, the latest
    chart's, by its id and as `current`, keeps its own; a record naming version 1's folder by another spelling of
    its path gives version 1 its preview back, and version 2 none. Listen still plays version 1's own chart. (Breaks:
    results without later_chart; the record still read for the rest; the preview route without it; the paths
    compared unresolved.)"""
    ctx = finished
    first = ctx.run()
    second = ctx.run({"seed": 1})
    assert first.id != second.id and second.out == first.out.parent / "v2" / first.out.name
    pipeline = json.loads((ctx.work / "pipeline.json").read_text(encoding="utf-8"))   # the run's record: version 2's
    pipeline["assemble"] = {"config": str(ctx.work / "assemble.json"), "ok": True, "folder": str(second.out)}
    pipeline["lyrics"] = {"given": True, "added": True, "words": 5, "chart": {"phrases": 2},
                          "confidence": {"low": False}}   # version 2's record: its lyrics, art and stems
    pipeline["art"] = {"album_art": {"from": "given"}}
    pipeline["stems"] = {"saved": False, "why": "Made-up: the disk filled."}
    (ctx.work / "pipeline.json").write_text(json.dumps(pipeline), encoding="utf-8")
    for out in (first.out, second.out):   # each folder's own album art, which stays its own
        (out / "album.jpg").write_bytes(b"\xff\xd8\xffmade-up")
    pages = ("overview.png", "page_01.png", "page_02.png")
    res = json.loads(get(ctx, f"/api/jobs/{first.id}/results")[2])
    assert res["folder"] == str(first.out) and res["installable"]
    assert res["preview"] == {"why": "it went with a later chart of this song (Look at that one in Your charts)"}
    assert res["lyrics"] is None and res["stems"] is None   # read as if there were no record: none of version 2's
    assert res["art"] == {"album_art": f"/api/jobs/{first.id}/art/album.jpg", "album_from": None,
                          "background": False}
    for name in pages:
        assert get(ctx, f"/api/jobs/{first.id}/preview/{name}")[0] == 404, name
    for ref in (second.id, "current"):
        res = json.loads(get(ctx, f"/api/jobs/{ref}/results")[2])
        assert res["folder"] == str(second.out)
        assert res["lyrics"]["words"] == 5 and res["art"]["album_from"] == "given"
        assert res["stems"] == {"why": "Made-up: the disk filled."}
        assert res["preview"]["flags"] == ["guitar: gap 0:12.0-0:16.0 (2 measures)"]
        assert res["preview"]["overview"] == f"/api/jobs/{ref}/preview/overview.png"
        for name in pages:
            assert get(ctx, f"/api/jobs/{ref}/preview/{name}")[0] == 200, (ref, name)
    again = S.App(ctx.home, jobs=J.Jobs(ctx.home), log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR)
    kept = again.queue.job(first.id)   # after a restart: from queue.json
    assert kept is not None and S.results(kept, first.id)["preview"] == {"why": S.LATER_CHART}
    assert "overview" in S.results(again.queue.job(second.id), second.id)["preview"]
    listen_chart(first.out)   # Listen renders the job's own folder over the song (the work folder keeps the render)
    status, answer = post(ctx, f"/api/jobs/{first.id}/listen", {"part": "guitar", "level": "expert"})
    assert status == 200 and answer["url"] == f"/api/jobs/{first.id}/listen/guitar-expert.ogg", answer
    pipeline["assemble"]["folder"] = str(second.out.parent / ".." / first.out.name)   # version 1's, resolved
    (ctx.work / "pipeline.json").write_text(json.dumps(pipeline), encoding="utf-8")
    assert "overview" in json.loads(get(ctx, f"/api/jobs/{first.id}/results")[2])["preview"]
    assert get(ctx, f"/api/jobs/{first.id}/preview/overview.png")[0] == 200
    assert json.loads(get(ctx, f"/api/jobs/{second.id}/results")[2])["preview"] == {"why": S.LATER_CHART}
    assert get(ctx, f"/api/jobs/{second.id}/preview/overview.png")[0] == 404


def test_the_queues_endpoints_are_behind_the_guards(finished, monkeypatch):
    """Every new endpoint answers only as 127.0.0.1 or localhost, and every POST needs X-Songcharter: 1 and this
    page's Origin: refused, nothing changes; with them, each answers."""
    ctx, port = finished, finished.port
    job = ctx.run()
    gets = ["/api/queue", f"/api/jobs/{job.id}", f"/api/jobs/{job.id}/results",
            f"/api/jobs/{job.id}/preview/overview.png"]
    posts = ["/api/queue/pause", "/api/queue/carry-on", "/api/queue/clear", "/api/queue/remove",
             f"/api/jobs/{job.id}/install", f"/api/jobs/{job.id}/export/zip", f"/api/jobs/{job.id}/listen"]
    for path in gets:
        assert call(port, "GET", path, host=f"evil.example:{port}")[0] == 403, path
        assert call(port, "GET", path)[0] == 200, path
    for path in posts:
        for headers, host in (({"Origin": f"http://127.0.0.1:{port}"}, None),
                              ({"X-Songcharter": "1", "Origin": "http://evil.example"}, None),
                              ({"X-Songcharter": "1"}, None), (guarded(port), f"evil.example:{port}")):
            assert call(port, "POST", path, b"{}", headers, host=host)[0] == 403, (path, headers, host)
    assert len(ctx.app.queue.snapshot()["entries"]) == 1 and not (ctx.home / "exports").exists()
    assert post(ctx, "/api/queue/pause")[0] == 409   # none waits
    assert post(ctx, "/api/queue/remove", {"entry": "nope"})[0] == 409
    status, q = post(ctx, "/api/queue/carry-on")
    assert status == 200 and [e["job"] for e in q["entries"]] == [job.id]
    status, q = post(ctx, "/api/queue/remove", {"entry": q["entries"][0]["id"]})
    assert status == 200 and q["entries"] == []
    assert json.loads(J.queue_path(ctx.home).read_text(encoding="utf-8"))["entries"] == []
    assert post(ctx, "/api/queue/clear")[0] == 200
    # the disk measured before each song the queue starts: under doctor's MIN_FREE, why
    monkeypatch.setattr(device, "refresh_disk", lambda r: r)
    (ctx.home / "doctor.json").write_text(json.dumps({**DOCTOR, "disk": {"home_free_mb": 90000,
                                                                         "windows_c_free_mb": 900}}))
    assert ctx.app.disk_low() == ("C: is nearly full (under 6 GB free), so the queue is paused: free some space, "
                                  "then Carry on")
    (ctx.home / "doctor.json").write_text(json.dumps({**DOCTOR, "disk": {"home_free_mb": 90000,
                                                                         "windows_c_free_mb": None}}))
    assert ctx.app.disk_low() is None
    # WSL's own disk (and the only one measured on a Linux install without C:), the v0.5.0 review's tests-5 (break:
    # home_free_mb left out of App.disk_low: each song fails in turn on a full disk instead)
    (ctx.home / "doctor.json").write_text(json.dumps({**DOCTOR, "disk": {"home_free_mb": 900,
                                                                         "windows_c_free_mb": None}}))
    assert ctx.app.disk_low() == ("WSL's disk is nearly full (under 6 GB free), so the queue is paused: free some "
                                  "space, then Carry on")


QUEUE_PAGE = r"""
const vm = require("vm"), fs = require("fs");
const els = {};
const node = (tag) => ({ tag, hidden: false, textContent: "", className: "", disabled: false, children: [], value: "",
  open: false, on: {}, replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); },
  addEventListener(kind, f) { this.on[kind] = f; }, classList: { add() {}, remove() {}, toggle() {} },
  removeAttribute() {}, pause() {}, scrollIntoView() {}, click() {} });
const document = { getElementById: (id) => els[id] || (els[id] = node(id)), createElement: node, title: "songcharter",
  visibilityState: "visible", addEventListener() {} };
const field = (value) => ({ value, placeholder: "", checked: true, disabled: false, addEventListener() {} });
const META = ["title", "artist", "album", "year", "genre"];
els.options = Object.assign(node("form"), { querySelectorAll: () => [],
  reset() { for (const k of META) this.elements[k].value = ""; this.elements.lyrics.value = ""; },
  elements: { title: field(""), artist: field(""), album: field(""), year: field(""), genre: field(""),
    solos: field("labels"), takes: field(""), device: field("auto"), preview: field(""), stems: { checked: false }, one_audio: { checked: false }, lyrics: field(""),
    solo_names: field("") } });
const locks = [];
const navigator = { wakeLock: { request: async (type) => { const l = { type, released: false, addEventListener() {},
  release() { this.released = true; return Promise.resolve(); } }; locks.push(l); return l; } } };
let xhr = null;
class XMLHttpRequest {
  constructor() { this.on = {}; this.upload = { addEventListener() {} }; xhr = this; }
  open(method, path) { this.path = path; } setRequestHeader() {} send(f) { this.sent = f; }
  addEventListener(kind, f) { this.on[kind] = f; }
}
const EST = { seconds: 200, takes: 1, device: "cpu", low_s: 120, high_s: 300, low_min: 2, high_min: 5 };
const entry = (id, state, job, extra) => ({ id, run: 1, name: `${id}.mp3`, chart: null, state, job, estimate: EST,
  error: null, ...extra });
let queue = { paused: null, run: 1, entries: [], left: null };
let job = null;
const posted = [];
let started = 0;
let jobsAnswers = null;   // the next POST /api/jobs answers, when a test sets them
const ok = (value) => ({ status: 200, json: async () => JSON.parse(JSON.stringify(value)) });
const ctx = { document, window: { addEventListener() {}, confirm: () => true }, XMLHttpRequest, encodeURIComponent,
  console, navigator, setInterval() {}, clearInterval() {}, setTimeout(f) { setImmediate(f); }, TextDecoder,
  sessionStorage: { setItem() {}, getItem() { return null; } },
  fetch: async (path, init) => {
    const body = init && init.body ? JSON.parse(init.body) : null;
    if (init && init.method === "POST") posted.push([path, body]);
    if (path === "/api/jobs" && init.method === "POST" && jobsAnswers) {
      const a = jobsAnswers.shift();
      return { status: a.status, json: async () => a.body };
    }
    if (path === "/api/jobs" && init.method === "POST") {
      started += 1;
      return { status: 202, json: async () => (started === 1 ? { job: "j1", state: "charting" } :
                                                                  { job: null, state: "waiting" }) };
    }
    if (path === "/api/queue") return ok(queue);
    if (path.startsWith("/api/queue/")) return ok(queue);
    if (path === "/api/jobs/current") return ok(job);
    if (path === "/api/jobs/j1") return ok({ job: "j1", state: "done", events: [{ event: "result", ok: true,
      folder: "/h/library/x/Made-Up Band - First", summary: "gate: OK", at: 1100 }] });
    if (path.endsWith("/results")) return ok({ job: path.split("/")[3], installable: false, preview: { why: "off" },
      art: null, lyrics: null, listen: null, folder: "/x/y" });
    if (path.endsWith("/install")) return ok({ installed: "/s", windows_path: null, replaced: null, note: null });
    if (/^\/api\/jobs\/[^/]+\/events$/.test(path)) return { status: 200, body: { getReader: () => ({
      read: () => new Promise(() => {}) }) } };
    return { status: 404, json: async () => ({}) };
  } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const settle = async () => { for (let i = 0; i < 60; i++) await new Promise((r) => setImmediate(r)); };
const rows = () => els["queue-list"].children.map((li) => ({ cls: li.className, name: li.children[0].textContent,
  state: li.children[2].textContent, buttons: li.children[3].children.map((b) => b.textContent) }));
const out = {};
(async () => {
  // a drop of two songs: uploaded in turn, one shared form
  ctx.uploadFiles([{ name: "First.mp3" }, { name: "Second.mp3" }]);
  out.first = els["upload-name"].textContent;
  xhr.status = 200;
  xhr.responseText = JSON.stringify({ id: "a".repeat(16), name: "First.mp3", bytes: 2e6, tags: {}, origin: {},
                                      choices: { gpu: true, best: { ...EST, takes: 4 }, quick: EST } });
  xhr.on.load();
  out.second = els["upload-name"].textContent;
  xhr.status = 200;
  xhr.responseText = JSON.stringify({ id: "b".repeat(16), name: "Second.mp3", bytes: 3e6, tags: {}, origin: {} });
  xhr.on.load();
  out.form = { shown: !els["options-screen"].hidden, names: els["song-names"].children.map((c) => c.textContent),
    namesHidden: els["song-names"].hidden, song: els["song-box"].hidden, lyrics: els["lyrics-box"].hidden,
    pictures: els["pictures-box"].hidden, button: els.chart.textContent, best: els["best-label"].textContent,
    head: els["song-name"].textContent };
  els.options.elements.title.value = "Not Sent";
  els.options.elements.lyrics.value = "zorp";
  out.options = ctx.readOptions();
  // Chart them: both sent, the first starts, and the page follows it with the list's place in the title
  queue = { paused: null, run: 1, entries: [entry("a", "charting", "j1"), entry("b", "waiting", null)],
            left: { low_s: 4200, high_s: 12000, songs: 2 } };
  job = { job: "j1", state: "running", upload: { name: "First.mp3" }, started: 1000, now: 1000, estimate: EST };
  await ctx.chartIt({ preventDefault() {} });
  await settle();
  out.sent = posted.filter((p) => p[0] === "/api/jobs").map((p) => p[1].upload.slice(0, 1));
  out.running = { title: document.title, locks: locks.length, rows: rows(), left: els["queue-left"].textContent,
    actions: els["queue-actions"].hidden,
    keep: els["queue-keep"].hidden, pause: els.pause.hidden, box: els["queue-box"].hidden };
  out.awake = { two: els["queue-awake"].hidden };
  ctx.handle({ event: "take", index: 3, count: 4, seed: 3 });
  out.take = document.title;
  // the update notice is held while a song waits, as while one charts
  vm.runInContext("state.later = false", ctx);
  ctx.renderUpdate({ version: "9.9.9", line: "x", url: "https://example.invalid" }, "0.1.0");
  out.update = els.update.hidden;
  // the first ends: the server starts the second; the page follows it, the screen kept awake
  queue = { ...queue, entries: [entry("a", "ready", "j1", { chart: "Made-Up Band - First" }),
                                 entry("b", "charting", "j2")] };
  job = { ...job, job: "j2", upload: { name: "Second.mp3" }, started: 1200 };
  ctx.handle({ event: "result", ok: true, folder: "/h/library/x/Made-Up Band - First", summary: "gate: OK",
               at: 1100 });
  await settle();
  out.next = { title: document.title, followed: vm.runInContext("state.job.job", ctx), released: locks[0].released,
    locks: locks.length, done: els["done-screen"].hidden, rows: rows() };
  // Look at the first while the second charts: its own Done screen, by its job id; Install from it, and from the list
  await ctx.look("j1");
  await settle();
  out.look = { title: els["done-title"].textContent, done: els["done-screen"].hidden, shown:
    vm.runInContext("state.shown", ctx), again: els.again.textContent, running: vm.runInContext("state.running", ctx) };
  await ctx.install(false);
  const msg = node("span");
  await ctx.installFrom({ job: "j1", name: "a.mp3" }, msg);
  out.installs = posted.filter((p) => p[0].endsWith("/install")).map((p) => p[0]);
  out.installMsg = msg.textContent;
  ctx.again();   // back to the chart
  out.back = { done: els["done-screen"].hidden, progress: els["progress-screen"].hidden };
  // the second ends, nothing waits: the Done screen, the lock let go, the title counts the evening
  queue = { ...queue, entries: [queue.entries[0], entry("b", "not_finished", "j2", { error: "it broke" })],
            left: null };
  ctx.handle({ event: "error", kind: "tool", message: "it broke\nmore", at: 1300 });
  await settle();
  out.end = { title: document.title, released: locks[0].released, done: els["done-screen"].hidden,
              rows: rows(), keep: els["queue-keep"].hidden, actions: els["queue-actions"].hidden };
  out.awake.done = els["queue-awake"].hidden;
  // a restart with three songs waiting: paused, with Carry on and Clear the list
  ctx.setQueue({ paused: "restart", restarted: 3, run: 2, left: { low_s: 600, high_s: 1500, songs: 3 },
                 entries: ["c", "d", "e"].map((x) => ({ ...entry(x, "waiting", null), run: 2 })) });
  ctx.renderUpdate({ version: "9.9.9", line: "x", url: "https://example.invalid" }, "0.1.0");   // songs wait
  out.restart = { text: els["queue-paused-text"].textContent, banner: els["queue-paused"].hidden,
    clear: els["queue-clear"].hidden, left: els["queue-left"].textContent, actions: els["queue-actions"].hidden,
    update: els.update.hidden, running: vm.runInContext("state.running", ctx) };
  await ctx.carryOn();
  await ctx.clearList();
  out.queuePosts = posted.filter((p) => p[0].startsWith("/api/queue/")).map((p) => p[0]);
  ctx.setQueue({ ...queue, paused: "failures", entries: [entry("f", "waiting", null)] });
  out.failures = els["queue-paused-text"].textContent;
  ctx.setQueue({ ...queue, paused: "disk", why: "C: is nearly full (under 6 GB free), so the queue is paused: free some space, then Carry on", entries: [entry("f", "waiting", null)] });
  out.disk = els["queue-paused-text"].textContent;
  ctx.setQueue({ ...queue, paused: "problem", entries: [entry("f", "waiting", null)] });
  out.problem = [els["queue-paused-text"].textContent, els["queue-paused"].hidden];
  // a song that waits for the one charting gets no lyrics: said beside the box
  ctx.setQueue({ ...queue, paused: null, entries: [entry("g", "charting", "j9")] });
  out.awake.one = els["queue-awake"].hidden;
  ctx.fillOptions({ name: "One.mp3", bytes: 1e6, tags: {}, origin: {} });
  out.lyrics = { wait: els["lyrics-wait"].hidden, disabled: els.options.elements.lyrics.disabled,
                 song: els["song-box"].hidden, button: els.chart.textContent };
  out.hours = [5, 59, 60, 70, 200].map(ctx.hoursMinutes);
  // the review (P-F1): songs refused when several are added (the list full) are said above the list, where the
  // page lands, until the next drop
  queue = { paused: null, run: 3, max: 1, left: null, entries: [{ ...entry("h", "charting", "j3"), run: 3 },
                                                                 { ...entry("i", "waiting", null), run: 3 }] };
  job = { job: "j3", state: "running", upload: { name: "H.mp3" }, started: 2000, now: 2000, estimate: EST };
  jobsAnswers = [{ status: 202, body: { job: "j3", state: "charting" } }, { status: 202, body: { job: null } },
                 { status: 409, body: { error: "1 song is waiting already: add more once some are charted" } }];
  vm.runInContext(`state.uploads = ${JSON.stringify(["H", "I", "J"].map((x) => ({ id: x, name: `${x}.mp3` })))}`, ctx);
  ctx.show("options-screen");
  await ctx.chartIt({ preventDefault() {} });
  await settle();
  out.note = { text: els["queue-note"].textContent, hidden: els["queue-note"].hidden,
               progress: els["progress-screen"].hidden };
  // S-S1: Cancel names the job the page shows
  await ctx.cancel();
  out.cancel = posted.filter((p) => p[0].endsWith("/cancel")).map((p) => p[0]);
  // a refused upload among several is said on the shared form (P-F3); the next drop clears the note
  queue = { ...queue, max: 20 };
  await ctx.refreshQueue();
  ctx.uploadFiles([{ name: "One.mp3" }, { name: "Bad.mp3" }, { name: "Two.mp3" }]);
  out.noteAfter = els["queue-note"].hidden;
  for (const [status, body] of [[200, { id: "1", name: "One.mp3", bytes: 1e6 }], [415, { error: "not audio" }],
                                [200, { id: "2", name: "Two.mp3", bytes: 1e6 }]]) {
    xhr.status = status;
    xhr.responseText = JSON.stringify(body);
    xhr.on.load();
  }
  out.uploadRefused = { text: els["note-text"].textContent, hidden: els["note-line"].hidden || els.notice.hidden,
                        shown: !els["options-screen"].hidden };
  // P-F2: the next song starts while he fills the form: followed, the form kept; the lyrics' lock follows the end
  queue = { ...queue, entries: [{ ...entry("h", "ready", "j3"), run: 3 }, { ...entry("i", "charting", "j4"), run: 3 }] };
  job = { ...job, job: "j4", started: 2100 };
  ctx.handle({ event: "result", ok: true, folder: "/h/library/x/H", summary: "gate: OK", at: 2050 });
  await settle();
  out.kept = { options: els["options-screen"].hidden, progress: els["progress-screen"].hidden,
               followed: vm.runInContext("state.job.job", ctx), locked: els.options.elements.lyrics.disabled };
  queue = { ...queue, entries: [queue.entries[0], { ...entry("i", "ready", "j4"), run: 3 }] };
  ctx.handle({ event: "result", ok: true, folder: "/h/library/x/I", summary: "gate: OK", at: 2200 });
  await settle();
  out.ended = { options: els["options-screen"].hidden, done: els["done-screen"].hidden,
                locked: els.options.elements.lyrics.disabled, wait: els["lyrics-wait"].hidden };
  // Look from the form switches to the Look's own screen
  await ctx.look("j1");
  await settle();
  out.lookScreens = { options: els["options-screen"].hidden, done: els["done-screen"].hidden };
  // a song another tab started, while this page follows none: followed (P-F3), under the Look he has open
  queue = { ...queue, entries: [...queue.entries, { ...entry("k", "charting", "j7"), run: 3 }] };
  job = { ...job, job: "j7", started: 2300 };
  await ctx.refreshQueue();
  await settle();
  out.elsewhere = { followed: vm.runInContext("state.job.job", ctx), title: document.title,
                    progress: els["progress-screen"].hidden, done: els["done-screen"].hidden };
  // S-S2: a song whose pasted lyrics a restart lost says so
  ctx.setQueue({ paused: "restart", restarted: 1, run: 3, entries: [{ ...entry("z", "waiting", null), lyrics_lost: true }] });
  out.lost = els["queue-list"].children[0].children[5].textContent;
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_queues_several_songs_and_follows_them_one_after_the_other(tmp_path):
    """M8-10 (app.js in node with a stand-in DOM): a drop of two songs uploads them in turn into one shared form (no
    Song fields, lyrics or pictures, each song's own tags); Chart them sends both, follows the first with "1 of 2" in
    the tab's title, the whole queue's estimate and the keep-awake line, and holds the update notice while a song
    waits; when the first ends the page follows the second, the wake lock kept; Look shows the first's own Done
    screen by its job id while the second charts, and Install works from it and from the list; at the end, the
    title counts the evening and the lock goes. A restart's pause, the failures' and the disk's say so, with Carry
    on and Clear the list; a song that would wait gets no lyrics, said beside the box."""
    script = tmp_path / "queue.cjs"
    script.write_text(QUEUE_PAGE, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["first"] == "Uploading First.mp3 (1 of 2)…" and out["second"] == "Uploading Second.mp3 (2 of 2)…"
    assert out["form"] == {"shown": True, "names": ["First.mp3 (2.0 MB)", "Second.mp3 (3.0 MB)"],
                           "namesHidden": False, "song": True, "lyrics": True, "pictures": True,
                           "button": "Chart them",
                           "best": "Best charts (4 guitar takes): slower, and only sometimes better",
                           "head": "2 songs, charted one after the other with these options:"}
    assert "title" not in out["options"] and "lyrics" not in out["options"] and out["options"]["device"] == "auto"
    assert out["sent"] == ["a", "b"]
    assert out["running"] == {"title": "1 of 2: Charting - songcharter", "locks": 1, "actions": True, "left":
                              "All 2 songs: about 1 h 10 min to 3 h 20 min more", "keep": False, "pause": False,
                              "box": False, "rows": [
                                  {"cls": "charting", "name": "a.mp3", "state": "Charting now", "buttons": []},
                                  {"cls": "waiting", "name": "b.mp3", "buttons": ["Remove"],
                                   "state": "Waiting (usually about 2 to 5 minutes)"}]}
    assert out["take"] == "1 of 2: Guitar: take 3 of 4 - songcharter" and out["update"] is True
    assert out["next"] == {"title": "2 of 2: Charting - songcharter", "followed": "j2", "released": False,
                           "locks": 1, "done": True, "rows": [
                               {"cls": "ready", "name": "Made-Up Band - First", "state": "Ready",
                                "buttons": ["Install", "Look"]},
                               {"cls": "charting", "name": "b.mp3", "state": "Charting now", "buttons": []}]}
    assert out["look"] == {"title": "Ready", "done": False, "shown": "j1", "again": "Back to the chart",
                           "running": True}
    assert out["installs"] == ["/api/jobs/j1/install", "/api/jobs/j1/install"]
    assert out["installMsg"] == "Installed into /s. In Clone Hero, open Settings > General and press Scan Songs."
    assert out["back"] == {"done": True, "progress": False}
    assert out["end"]["title"] == "1 ready, 1 did not finish - songcharter" and out["end"]["released"] is True
    assert out["end"]["done"] is False and out["end"]["keep"] is True and out["end"]["actions"] is False
    assert out["end"]["rows"][1]["state"] == "Did not finish: it broke"
    assert out["end"]["rows"][1]["buttons"] == ["Try again", "Look"]
    assert out["restart"] == {"text": "3 songs were waiting when songcharter closed. Carry on charts them; Clear the "
                              "list lets them go.", "banner": False, "clear": False, "actions": True,
                              "left": "All 3 songs: about 10 min to 25 min more", "update": True, "running": False}
    assert out["queuePosts"] == ["/api/queue/carry-on", "/api/queue/clear"]
    assert out["failures"] == ("Two songs in a row did not finish, so the queue is paused: see why with Look. Try "
                               "again charts that song now, then the rest; Carry on charts the rest without it.")
    assert out["disk"].startswith("C: is nearly full")
    assert out["problem"] == ["songcharter had a problem starting the next song, so the queue is paused. Press Carry on.",
                              False]
    assert out["lyrics"] == {"wait": False, "disabled": True, "song": False, "button": "Chart it"}
    assert out["hours"] == ["5 min", "59 min", "1 h", "1 h 10 min", "3 h 20 min"]
    # the advisor's finding 7 on v0.5.0: with 2 songs this evening, one of them to chart, the line on keeping the PC
    # awake shows; with 1 song, or once all have finished, it does not (break: the line never shown, or shown for one)
    assert out["awake"] == {"two": False, "done": True, "one": True}
    html = S.static_files()["index.html"].decode()
    assert ('<p id="queue-awake" hidden>Keep your PC awake while these chart: in Windows Settings, set Sleep to Never '
            'for now.</p>') in html
    # the review's fixes
    assert out["note"] == {"text": "1 song was not added (1 is waiting already): J.mp3. Drop it again once some are "
                           "charted.", "hidden": False, "progress": False}
    assert out["cancel"] == ["/api/jobs/j3/cancel"] and out["noteAfter"] is True
    assert out["uploadRefused"] == {"text": "Bad.mp3: not audio",
                                    "hidden": False, "shown": True}
    assert out["kept"] == {"options": False, "progress": True, "followed": "j4", "locked": True}
    assert out["ended"] == {"options": False, "done": True, "locked": False, "wait": True}
    assert out["lookScreens"] == {"options": True, "done": False}
    assert out["elsewhere"] == {"followed": "j7", "title": "3 of 3: Charting - songcharter", "progress": True,
                                "done": False}
    assert out["lost"] == ("Its pasted lyrics were not kept when songcharter closed: add it again with its lyrics, or "
                           "chart it without.")
    html = S.static_files()["index.html"].decode()
    assert html.count(' multiple></label>') == 2   # the drop zone and Add songs
    assert html.index('id="progress-screen"') < html.index('id="queue-box"') < html.index('id="done-screen"')
    assert '<button type="button" id="again">Add a song</button>' in html


# QUEUE_PAGE's stand-in DOM and server with a flow of its own: between()'s wait for the next song, and the time left
BETWEEN_FLOW = r"""
(async () => {
  queue = { paused: null, run: 1, left: null, entries: [entry("a", "charting", "j1"), entry("b", "waiting", null)] };
  job = { job: "j1", state: "running", upload: { name: "a.mp3" }, started: 1000, now: 1000, estimate: EST };
  ctx.setQueue(queue);
  await ctx.attach();
  await settle();
  // A's result comes a second or so before its process exits, which the server waits for before it records the end:
  // the list read just after it still has A charting; the next read has B charting
  const base = ctx.fetch, asked = [];
  let reads = 0;
  ctx.fetch = async (path, init) => {
    if (path === "/api/queue" && ++reads === 2) {
      queue = { ...queue, entries: [entry("a", "ready", "j1"), entry("b", "charting", "j2")] };
      job = { ...job, job: "j2", upload: { name: "b.mp3" }, started: 1100 };
    }
    if (/\/events$/.test(path)) asked.push(path);
    return base(path, init);
  };
  ctx.handle({ event: "result", ok: true, folder: "/h/library/x/A", summary: "gate: OK", at: 1090 });
  await settle();
  out.between = { followed: vm.runInContext("state.job.job", ctx), reads, events: asked };
  // a time-left answer that is the song before's (a GET /api/jobs/current sent before it ended) is not shown
  const rem = { from: 1000, low_s: 60, high_s: 120, low_min: 1, high_min: 2, takes_left: 0 };
  job = { ...job, job: "j1", remaining: rem };
  await ctx.askRemaining();
  out.stale = vm.runInContext("state.remaining", ctx);
  job = { ...job, job: "j2" };
  await ctx.askRemaining();
  out.fresh = vm.runInContext("state.remaining && state.remaining.high_s", ctx);
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_waits_for_the_next_song_and_never_shows_the_last_songs_time_left(tmp_path):
    """The v0.5.0 review's tests-6 (app.js in node, QUEUE_PAGE's stand-ins): after A's result, between() follows the
    next song only once the list has a song charting that is not A (break: any charting song: the page attaches A
    again, which still reads as charting while its process exits, and replays its events); askRemaining drops an
    answer for another job than the one followed (break: its job check left out: the last song's time left shows on
    the next)."""
    script = tmp_path / "between.cjs"
    script.write_text(QUEUE_PAGE[:QUEUE_PAGE.index("(async () => {")] + BETWEEN_FLOW, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["between"] == {"followed": "j2", "reads": 2, "events": ["/api/jobs/j2/events"]}
    assert out["stale"] is None and out["fresh"] == 120


# QUEUE_PAGE's stand-ins: one song ends while "current" is already another's (a gap that spanned a whole song)
ENDED_FLOW = r"""
(async () => {
  ctx.setQueue({ paused: null, run: 1, left: null, entries: [entry("a", "charting", "j1")] });
  job = { job: "j1", state: "running", upload: { name: "a.mp3" }, started: 1000, now: 1000, estimate: EST };
  await ctx.attach();
  await settle();
  job = { ...job, job: "j2", upload: { name: "b.mp3" } };   // what /api/jobs/current says by now
  const base = ctx.fetch, asked = [];
  ctx.fetch = async (path, init) => { if (path.endsWith("/results")) asked.push(path); return base(path, init); };
  ctx.setQueue({ paused: null, run: 1, left: null, entries: [entry("a", "ready", "j1"), entry("b", "ready", "j2")] });
  ctx.handle({ event: "result", ok: true, folder: "/h/library/x/Made-Up Band - First", summary: "gate: OK", at: 1100 });
  await settle();
  out.ended = { asked, title: els["done-title"].textContent, text: els["done-text"].textContent,
                shown: vm.runInContext("state.shown", ctx) };
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_done_screen_loads_the_results_of_the_song_that_ended(tmp_path):
    """The v0.5.0 review fixes, F2: the Done screen of the song whose end the page just read loads that song's
    results by its job id, not "current", which after a gap spanning a whole song is the next one's (break:
    closedNow's loadResults() with no id: song A's title over song B's results)."""
    script = tmp_path / "ended.cjs"
    script.write_text(QUEUE_PAGE[:QUEUE_PAGE.index("(async () => {")] + ENDED_FLOW, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["ended"] == {
        "asked": ["/api/jobs/j1/results"], "title": "Ready", "shown": "j1",
        "text": "Made-Up Band - First is charted and passed its check."}


# QUEUE_PAGE's stand-ins again: a song the server refuses (already in the list), sent from the top "Chart it"
REFUSED_FLOW = r"""
(async () => {
  const err = document.getElementById("options-error"), seen = [];
  err.scrollIntoView = (how) => seen.push(how || null);
  ctx.setQueue({ paused: null, run: 1, left: null, entries: [entry("a", "charting", "j1")] });
  vm.runInContext('state.uploads = [{ id: "a", name: "a.mp3" }]', ctx);
  ctx.show("options-screen");
  jobsAnswers = [{ status: 400, body: { error: "This song is already in the list: it is charting now." } }];
  await ctx.chartIt({ preventDefault() {} });
  await settle();
  out.refused = { text: err.textContent, hidden: err.hidden, scrolled: [...seen], form: !els["options-screen"].hidden };
  els.options.elements.takes.value = "2.5";   // the form's own check, the same way
  await ctx.chartIt({ preventDefault() {} });
  out.takes = { text: err.textContent, scrolled: seen.length };
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_refused_song_is_said_where_he_sees_it(tmp_path):
    """The v0.5.0 review fixes: the form's error sits under it, a screen below the top "Chart it" at 700 px, so a
    refusal ("This song is already in the list") is scrolled into view, the form kept (break: the error shown where
    it is, out of sight)."""
    script = tmp_path / "refused.cjs"
    script.write_text(QUEUE_PAGE[:QUEUE_PAGE.index("(async () => {")] + REFUSED_FLOW, encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_bytes(S.static_files()["app.js"])
    done = subprocess.run(["node", str(script), str(app_js)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    assert out["refused"] == {"text": "This song is already in the list: it is charting now.", "hidden": False,
                              "scrolled": [{"block": "center"}], "form": True}
    assert out["takes"] == {"text": "Guitar takes is a whole number: 1, or 3 or more.", "scrolled": 2}


def test_a_cancel_by_id_after_its_song_ended_is_refused_and_the_list_full_says_so(served, monkeypatch):
    """M8-10's review S-S1 through the API: song A ends, the server starts B; POST /api/jobs/<A>/cancel answers 409
    "that chart has ended" and B charts on; /api/jobs/<B>/cancel cancels it. With QUEUE_MAX 1, the third of three
    songs is refused (409, "1 song is waiting already")."""
    ctx, port = served, served.port
    ups = [upload(ctx, song(ctx.home / f"{n}.wav", 1.0 + n / 10), f"Song {n}.wav")[1] for n in range(4)]
    ctx.mode = "slow"
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": ups[0]["id"]}).encode(), guarded(port))
    a = json.loads(body)["job"]
    ctx.mode = "hang"   # B's chart, when the server starts it
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": ups[1]["id"]}).encode(), guarded(port))[0] == 202
    deadline = time.monotonic() + 20
    while ctx.app.jobs.current.id == a or ctx.app.jobs.current.state != "running":
        assert time.monotonic() < deadline
        time.sleep(0.02)
    b = ctx.app.jobs.current
    status, _, body = call(port, "POST", f"/api/jobs/{a}/cancel", b"", guarded(port))
    assert status == 409 and json.loads(body)["error"] == "that chart has ended"
    assert b.state == "running" and ctx.app.jobs.current is b
    monkeypatch.setattr(J, "QUEUE_MAX", 1)
    assert call(port, "POST", "/api/jobs", json.dumps({"upload": ups[2]["id"]}).encode(), guarded(port))[0] == 202
    status, _, body = call(port, "POST", "/api/jobs", json.dumps({"upload": ups[3]["id"]}).encode(), guarded(port))
    assert status == 409 and json.loads(body)["error"].startswith("1 song is waiting already")
    status, _, body = call(port, "POST", f"/api/jobs/{b.id}/cancel", b"", guarded(port))
    assert status == 200 and json.loads(body) == {"job": b.id, "state": "cancelled"}
