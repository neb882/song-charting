"""A headless Chrome driven over its own debugging pipe (the DevTools protocol, NUL-separated JSON on two descriptors):
no package to install, on this machine or the CI runner, which has Google's Chrome. For tests/test_ui_browser.py."""
import base64
import json
import os
import select
import shutil
import subprocess
import time
from pathlib import Path

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")


def find() -> str | None:
    return os.environ.get("SONGCHARTER_CHROME") or next((p for p in map(shutil.which, NAMES) if p), None)


class Chrome:
    """One browser with one page. `size`, `dark` and `goto` set the page up; the rest acts as a person does, through
    the browser's own input (a click where the button is, a key, a drag from the desktop)."""

    def __init__(self, exe: str, profile: Path):
        to_read, self._w = os.pipe()
        self._r, to_write = os.pipe()
        flags = ["--headless=new", "--no-sandbox", "--disable-gpu", "--mute-audio", "--no-first-run",
                 "--disable-dev-shm-usage", "--disable-background-networking", "--disable-component-update",
                 "--no-default-browser-check", "--window-size=1280,860", f"--user-data-dir={profile}",
                 "--remote-debugging-pipe", "about:blank"]
        # the browser reads its descriptor 3 and writes its 4: bash puts the pipes there
        self.proc = subprocess.Popen(["bash", "-c", f'exec "$@" 3<&{to_read} 4>&{to_write}', "chrome", exe, *flags],
                                     pass_fds=(to_read, to_write), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(to_read)
        os.close(to_write)
        self._buf, self._n, self.errors, self.session = b"", 0, [], None
        self.dialog = True   # the answer to window.confirm
        target = self.send("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.send("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        for domain in ("Page", "Runtime", "Log"):
            self.send(f"{domain}.enable")

    def close(self) -> None:
        try:
            self.session = None
            self.send("Browser.close", timeout=5)
            self.proc.wait(5)
        except Exception:  # noqa: BLE001  it is stopped below whatever went wrong
            self.proc.kill()
            self.proc.wait(10)
        os.close(self._w)
        os.close(self._r)

    def _read(self, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        while b"\0" not in self._buf:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self._r], [], [], left)[0]:
                raise TimeoutError("the browser does not answer")
            some = os.read(self._r, 1 << 20)
            if not some:
                raise EOFError("the browser has gone")
            self._buf += some
        one, self._buf = self._buf.split(b"\0", 1)
        return json.loads(one)

    def _post(self, method: str, params: dict) -> int:
        self._n += 1
        msg = {"id": self._n, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        data = json.dumps(msg).encode() + b"\0"
        while data:
            data = data[os.write(self._w, data):]
        return self._n

    def send(self, method: str, timeout: float = 30, **params) -> dict:
        want = self._post(method, params)
        while True:
            msg = self._read(timeout)
            if msg.get("id") == want:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg["result"]
            kind, p = msg.get("method"), msg.get("params", {})
            if kind == "Runtime.exceptionThrown":
                d = p["exceptionDetails"]
                self.errors.append(d.get("exception", {}).get("description") or d.get("text"))
            elif kind == "Log.entryAdded" and p["entry"]["source"] == "security":
                self.errors.append(p["entry"]["text"])   # the page's Content-Security-Policy refused something
            elif kind == "Page.javascriptDialogOpening":
                self._post("Page.handleJavaScriptDialog", {"accept": self.dialog})

    # --- the page
    def size(self, width: int, height: int, dark: bool = False) -> None:
        self.send("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)
        self.send("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme",
                                                           "value": "dark" if dark else "light"}])

    def goto(self, url: str) -> None:
        self.send("Page.navigate", url=url)
        self.wait(f"location.href.startsWith({json.dumps(url)}) && document.readyState === 'complete'")

    def js(self, code: str):
        """The value of an expression in the page (a promise's, once it is there)."""
        r = self.send("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True, userGesture=False)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description") or str(r))
        return r["result"].get("value")

    def wait(self, code: str, timeout: float = 20) -> None:
        deadline = time.monotonic() + timeout
        while True:
            try:
                if self.js(f"!!({code})"):
                    return
            except RuntimeError:   # between two pages
                pass
            if time.monotonic() > deadline:
                raise AssertionError(f"not within {timeout} s: {code}\nthe page's errors: {self.errors}")
            time.sleep(0.05)

    def text(self, css: str) -> str:
        """What the page shows there: "" for a hidden element."""
        return self.js(f"(document.querySelector({json.dumps(css)}) || {{}}).innerText || ''")

    def shown(self, css: str) -> bool:
        """Whether it is there to see: not hidden, nor in a fold that is closed."""
        return self.js(f"(() => {{ const el = document.querySelector({json.dumps(css)}); "
                       "return !!el && el.checkVisibility() && el.getClientRects().length > 0; })()")

    def click(self, css: str) -> None:
        """A click with the mouse where the element is once it has stopped moving (an answer above it may still come
        in), scrolled to first only when it is out of the window."""
        at = self.js(f"""(async () => {{
          const el = document.querySelector({json.dumps(css)});
          if (!el) throw new Error("no such element");
          let r = null;
          for (let still = 0, covered = 0;;) {{
            const now = el.getBoundingClientRect();
            if (now.top < 0 || now.bottom > innerHeight) el.scrollIntoView({{ block: "center" }});
            still = r && now.top === r.top && now.left === r.left ? still + 1 : 0;
            r = now;
            if (still >= 3) {{
              const x = r.left + r.width / 2, y = r.top + r.height / 2, hit = document.elementFromPoint(x, y);
              if (hit && (el.contains(hit) || hit.contains(el))) return [x, y];
              if (++covered > 10) throw new Error("covered by " + (hit && hit.outerHTML.slice(0, 80)));
              still = 0;   // a line above came in just now: where it is then
            }}
            await new Promise((ok) => setTimeout(ok, 30));
          }} }})()""")
        for kind in ("mousePressed", "mouseReleased"):
            self.send("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left", clickCount=1)

    def type(self, text: str) -> None:
        self.send("Input.insertText", text=text)

    def key(self, key: str, code: int, text: str = "") -> None:
        extra = {"text": text} if text else {}
        self.send("Input.dispatchKeyEvent", type="keyDown", key=key, code=key, windowsVirtualKeyCode=code, **extra)
        self.send("Input.dispatchKeyEvent", type="keyUp", key=key, code=key, windowsVirtualKeyCode=code)

    def drag(self, files=(), items=(), at=(640, 300), drop: bool = True) -> None:
        """A drag from outside the page, as from Windows' own windows (`files`: paths, a folder's too) or from another
        tab (`items`: a link or a text), over the point `at`, and dropped there."""
        data = {"items": list(items), "files": [str(f) for f in files], "dragOperationsMask": 1}
        for kind in ("dragEnter", "dragOver", *(("drop",) if drop else ())):
            self.send("Input.dispatchDragEvent", type=kind, x=at[0], y=at[1], data=data)

    def leave(self) -> None:
        self.send("Input.dispatchDragEvent", type="dragCancel", x=0, y=0,
                  data={"items": [], "files": [], "dragOperationsMask": 1})

    def shot(self, path: Path, full: bool = False) -> None:
        data = self.send("Page.captureScreenshot", format="png", captureBeyondViewport=full)["data"]
        Path(path).write_bytes(base64.b64decode(data))
