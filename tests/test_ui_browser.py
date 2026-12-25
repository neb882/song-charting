"""The page in a real browser (headless Chrome, tests/chrome.py) against the real server: it keeps what he is looking
at while songs end and start, takes a drop on any screen, and brings the right screen to the top. The charts are a
stand-in program's (CHART: the real event stream and folder shapes, no engine), which ends a song when the test says
so; everything else is the server's own, the Listen renders too. Made-up names only."""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

import chrome
import songcharter
from songcharter import wsl
from songcharter.audio import ffmpeg_exe
from songcharter.ui import feedback, remembered
from songcharter.ui import jobs as J
from songcharter.ui import server as S

DOCTOR = {"device": {"chosen": "cuda", "reason": None}, "gpu": {"name": "Made-Up GPU", "vram_mb": 12288},
          "guitar_device": "cuda", "guitar_reason": None, "notes": [], "ok": True,
          "cpu": {"logical": 4, "threads_default": 3}, "problems": [], "components": {}}
# argv: the control folder, the song file, the chart's folder, the work folder, the engine. <control>/<title>.end holds
# how that song ends ("ok", "fail", "stop", "gpu", or an error's own words): the chart waits for the file, but for "ok"
# when <control>/run is there; <control>/<title>.share what the new engine says of its work, "<share> <doing>"
CHART = r'''
import json, shutil, sys, time
from pathlib import Path
control, song, out, work = map(Path, sys.argv[1:5])
new, said = sys.argv[5] == "fretformer3", ""
artist, _, title = out.name.partition(" - ")

def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n")
    sys.stderr.flush()

ev(event="plan", stages=["decode", "guitar", "assemble", "preview"])
for k, stage in enumerate(("decode", "guitar"), 1):
    ev(event="stage_start", stage=stage, index=k, count=4, detail=song.name)
    if stage == "guitar":
        if not new:
            ev(event="take", index=1, count=1, seed=1, pids=[])
        end, share = (control / (title + x) for x in (".end", ".share"))
        while not end.exists() and not (control / "run").exists():
            time.sleep(0.02)
            now = share.read_text() if new and share.exists() else ""
            if now != said:
                said = now
                ev(event="progress", stage=stage, part="guitar", index=1, count=2, doing=now.split(" ", 1)[1],
                   share=float(now.split(" ", 1)[0]))
        how = end.read_text() if end.exists() else "ok"
    ev(event="stage_end", stage=stage, seconds=1.0, cached=False, detail="done")
if how == "stop":
    ev(event="error", kind="tool", exit=2, message="The guitar's run was stopped. Close other programs and chart it again.")
    sys.exit(2)
if how == "gpu":
    ev(event="error", kind="gpu", exit=2, message="The guitar's GPU run failed. Close programs that use the GPU and chart "
       "it again. If it fails again, set Device to CPU.\n\nautochart seed 1 failed (exit 1):\nengine line one")
    sys.exit(2)
if how not in ("ok", "fail"):
    ev(event="error", kind="input", exit=2, message=how)
    sys.exit(2)
ok = how == "ok"
if not ok:
    out = out.with_name(out.name + ".failed")
shutil.copytree(control / "Song", out, dirs_exist_ok=True)
(out / "song.ini").write_text(f"[song]\nname = {title}?\nartist = {artist}\ncharter = songcharter\n", encoding="utf-8")
few = ["drums: no Medium level, none of the part's notes fit it", "drums: no Easy level, none of the part's notes fit it"]
(out / "report.json").write_text(json.dumps({"gate": {"ok": ok}, "audio_files": ["song.ogg"], "warnings": few,
    "tracks": {"guitar": {"expert": {"onsets": 40}}}, "config": {"parts": [{"instrument": p} for p in ("guitar", "bass")[:1 + new]]},
    **({"pipeline": {"fretformer3": {"version": "made-up-3"}}} if new else {})}))
(work / "preview").mkdir(parents=True, exist_ok=True)
for name in ("overview.png", "page_01.png"):
    shutil.copy(control / "picture.png", work / "preview" / name)
(work / "pipeline.json").write_text(json.dumps({"assemble": {"folder": str(out), "ok": ok}, "warnings": [],
    "preview": {"ok": True, "flags": ["guitar: gap 0:08.0-0:12.0 (2 measures)"], "remarks": []}}))
ev(event="result", ok=ok, exit=0 if ok else 1, folder=str(out), title=title + "?", artist=artist, work=str(work),
   preview=str(work / "preview"), stems=None, earlier=None,
   summary=f"{out.name}: gate {'OK' if ok else 'FAILED'}\nwarning: " + "\nwarning: ".join(few))
sys.exit(0 if ok else 1)
'''


def png(path: Path, w: int = 640, h: int = 240) -> None:
    rows = b"".join(b"\0" + b"".join(bytes((40 + x * 60 // w, 90 + (x // 16 % 5) * 25, 214)) for x in range(w))
                    for _ in range(h))

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


def wav(path: Path, seconds: float, hz: float) -> Path:
    n = int(seconds * 8000)
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 8000, n, "NONE", None))
        f.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * hz * k / 8000))) for k in range(n)))
    return path


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """What every test's songs and charts are copied from: the song files, an album's folder, one chart's folder."""
    root = tmp_path_factory.mktemp("made")
    control = root / "control"
    (control / "Song").mkdir(parents=True)
    sound = wav(root / "sound.wav", 24, 220)
    subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(sound), "-ar", "44100", "-ac",
                    "2", "-c:a", "libvorbis", str(control / "Song" / "song.ogg")], check=True)
    notes = "".join(f"  {k * 480} = N {k % 5} 0\r\n" for k in range(2, 42))
    (control / "Song" / "notes.chart").write_text(
        "[Song]\r\n{\r\n  Resolution = 480\r\n  Offset = 0\r\n}\r\n[SyncTrack]\r\n{\r\n  0 = TS 4\r\n  0 = B 120000\r\n}"
        "\r\n[Events]\r\n{\r\n}\r\n[ExpertSingle]\r\n{\r\n" + notes + "}\r\n", encoding="utf-8", newline="")
    png(control / "picture.png")
    songs = {}
    for k, name in enumerate(("Glass Harbour", "Moth Parade", "Tin Lanterns", "Slow Comet", "Paper Tides")):
        songs[name] = wav(root / f"The Placeholders - {name}.wav", 0.5, 200 + 40 * k)
    album = root / "Made-Up Album"
    (album / "Disc 2").mkdir(parents=True)
    for k, name in enumerate(("10 - Low Orbit.wav", "2 - High Tide.wav", "Disc 2/1 - Hidden.wav"), 7):
        wav(album / name, 0.5, 200 + 40 * k)
    (album / "cover.jpg").write_bytes(b"not a song")
    empty = root / "Box Set"
    (empty / "Disc 1").mkdir(parents=True)
    wav(empty / "Disc 1" / "1 - Inside.wav", 0.5, 700)
    (root / "notes.txt").write_text("not a song", encoding="utf-8")
    return SimpleNamespace(control=control, songs=songs, album=album, box_set=empty, text=root / "notes.txt",
                           cover=album / "cover.jpg")


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    exe = chrome.find()
    if exe is None:
        if os.environ.get("CI"):   # the runner has one: these checks never go missing there unseen
            pytest.fail("no Chrome on the CI runner")
        pytest.skip("no Chrome on this machine")
    b = chrome.Chrome(exe, tmp_path_factory.mktemp("chrome"))
    yield b
    b.close()


class Page:
    """The page on a server of its own, with the browser on it."""

    def __init__(self, tmp_path: Path, made, browser):
        self.home, self.control, self.made, self.b = tmp_path / "home", tmp_path / "control", made, browser
        self.home.mkdir()
        (self.home / "doctor.json").write_text(json.dumps(DOCTOR), encoding="utf-8")
        self.control.mkdir()
        for p in made.control.iterdir():
            (self.control / p.name).symlink_to(p)
        script = tmp_path / "chart.py"
        script.write_text(CHART, encoding="utf-8")
        self.cache, self.port, self.app, self.servers = tmp_path / "cache", 0, None, []
        root = Path(songcharter.__file__).resolve().parents[1]

        def command(song, out, options, threads):
            key = Path(song).parent.name   # the upload's, for every version of the song
            work = self.cache / "work" / f"song-{key}"
            work.mkdir(parents=True, exist_ok=True)
            J.cache.mark(work, Path(song), key, None)
            return [sys.executable, str(script), str(self.control), str(song), str(out), str(work), options.engine]

        self.jobs = lambda: J.Jobs(self.home, command=command, env={**os.environ, "PYTHONPATH": str(root)})
        self.serve()

    def serve(self):
        """The server, on the port it had before when it starts again."""
        self.app = S.App(self.home, jobs=self.jobs(), log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR,
                         cache_root=self.cache)
        self.servers = S.bind(self.app, [self.port])
        self.port = self.servers[0].server_address[1]

    def stop(self):
        self.app.queue.shutdown()   # the queue's, or the next waiting song starts and nobody ends it
        for s in self.servers:
            s.shutdown()
            s.server_close()
        self.servers = []

    def open(self, width=1280, height=860, dark=False):
        self.b.errors.clear()
        self.b.size(width, height, dark)
        self.b.goto(f"http://127.0.0.1:{self.port}/")
        self.b.wait("state.status !== null")
        return self.b

    def song(self, name):
        return self.made.songs[name]

    def end(self, name, how="ok"):
        part = self.control / f"{name}.part"   # put there whole: the chart reads it as soon as it is there
        part.write_text(how)
        os.replace(part, self.control / f"{name}.end")

    def share(self, name, share, doing):
        """The new engine says how much of its work on the song is done, and what it is doing."""
        part = self.control / f"{name}.part"
        part.write_text(f"{share} {doing}")
        os.replace(part, self.control / f"{name}.share")

    def not_ended(self, name):
        """The song's next chart waits for its end again."""
        (self.control / f"{name}.end").unlink()

    def press(self, name, button):
        """A button of a song's row in Your songs, clicked."""
        find = f"""[...document.querySelectorAll("#queue-box li")].filter((li) => li.checkVisibility() &&
          li.innerText.includes({json.dumps(name)})).flatMap((li) => [...li.querySelectorAll("button")])
          .find((b) => b.innerText === {json.dumps(button)})"""
        self.b.wait(find)
        self.b.js("document.querySelectorAll('#pressed').forEach((b) => b.removeAttribute('id'))")
        self.b.js(f"void ({find}.id = 'pressed')")
        self.b.click("#pressed")

    def entry(self, name):
        return next(e for e in self.app.queue.snapshot()["entries"] if name in e["name"])

    def ended(self, name, state="ready", timeout=20):
        deadline = time.monotonic() + timeout
        while self.entry(name)["state"] != state:
            assert time.monotonic() < deadline, self.app.queue.snapshot()
            time.sleep(0.05)

    def chart(self, *names, wait=True):
        """Songs dropped and sent with Chart it, as he does it."""
        self.b.drag([self.song(n) for n in names])
        self.b.wait("!document.getElementById('options-screen').hidden && state.up === null")
        self.b.click("#chart-top")
        self.charting()

    def charting(self):
        """Until his own press has gone to the progress screen: `state.running` may come first, from the list's read,
        and be over already for a chart that ends at once."""
        self.b.wait("!document.getElementById('progress-screen').hidden && "
                    "document.activeElement.id === 'progress-title'")

    def hold(self, method, path):
        """The page's requests with this method, whose path ends so, get their answers only at `let_go`."""
        self.b.js("""window.held ? 0 : void (() => { const real = window.fetch; window.held = [];
          window.fetch = async (path, init) => { const r = await real(path, init), h = window.holding;
            if (h && init.method === h[0] && String(path).endsWith(h[1])) await new Promise((ok) => held.push(ok));
            return r; }; })()""")
        self.b.js(f"window.holding = {json.dumps([method, path])}")

    def let_go(self):
        self.b.js("(async () => { window.holding = null; held.splice(0).forEach((ok) => ok()); "
                  "await new Promise((ok) => setTimeout(ok, 300)); })()")

    def cut(self, monkeypatch):
        """Nothing answers the page while the chart runs on (as when the PC slept): the server's sockets closed and
        the events' stream cut, the page's tries for it 50 ms apart, not 2 s."""
        real, self.down = J.Job.wait_events, True

        def wait_events(job, after, timeout):
            r = real(job, after, 0.1 if self.down else timeout)
            if self.down:
                raise ConnectionResetError("cut")
            return r

        monkeypatch.setattr(J.Job, "wait_events", wait_events)
        self.b.js("void (() => { const real = window.setTimeout; "
                  "window.setTimeout = (f, ms, ...a) => real(f, ms === 2000 ? 50 : ms, ...a); })()")
        for s in self.servers:
            s.shutdown()
            s.server_close()
        cond = self.app.jobs.current.cond
        with cond:
            cond.notify_all()

    def back(self, again=False):
        """It answers again: the same songcharter, or one started since (`again`: the old one's window was closed)."""
        if again:
            self.app.queue.shutdown()
        self.down = False
        if again:
            self.serve()
        else:
            self.servers = S.bind(self.app, [self.port])
        self.b.js("void poll()")
        self.b.wait("document.getElementById('lost').hidden && state.missed === 0 && !state.polling")

    def look(self, name):
        """Look on a finished song, in its row of Your songs."""
        find = f"""[...document.querySelectorAll("#queue-box li")].filter((li) => li.checkVisibility() &&
          li.innerText.includes({json.dumps(name)})).flatMap((li) => [...li.querySelectorAll("button")])
          .find((b) => b.innerText === "Look")"""
        self.b.wait(find)
        self.b.js("document.querySelectorAll('#pressed').forEach((b) => b.removeAttribute('id'))")
        self.b.js(f"void ({find}.id = 'pressed')")
        self.b.js("document.getElementById('results').hidden = true")   # shown again once this Look's are in
        self.b.click("#pressed")
        self.b.wait(f"document.getElementById('done-text').innerText.includes({json.dumps(name)}) && "
                    "!document.getElementById('results').hidden")


@pytest.fixture
def page(tmp_path, monkeypatch, made, browser):
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    monkeypatch.setenv("SONGCHARTER_RELEASES_URL", "http://127.0.0.1:9/releases.json")   # no real API
    p = Page(tmp_path, made, browser)
    yield p
    browser.goto("about:blank")
    p.stop()
    assert browser.errors == []


PLAYING = "[...document.querySelectorAll('audio')].filter((a) => !a.paused && !a.ended).length"
SCREENS = """["drop-screen", "options-screen", "progress-screen", "done-screen"].filter((id) =>
  document.getElementById(id).getClientRects().length)"""
AT = "(() => { const r = document.getElementById(%s).getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; })()"


def on_top(b, heading: str) -> bool:
    """The heading is in the window, near its top, with the focus."""
    top, bottom, height = b.js(AT % json.dumps(heading))
    return 0 <= top < 120 and bottom <= height and b.js("document.activeElement.id") == heading


def test_a_look_stays_while_the_next_song_ends(page):
    """Three songs; Look and Listen on the first, a spot half typed, while the second ends and the third starts and
    ends: the screen, its place in the window, the one sound and the spot stay; one line says each song is ready; its
    Look goes there and the sound stops; back on the first song, the spot is there."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job && state.job.upload.name.includes('Moth')")
    page.look("Glass Harbour")
    assert on_top(b, "done-title") and b.text("#done-text").startswith("Glass Harbour? by The Placeholders is charted")
    b.click("#listen")
    b.wait(f"{PLAYING} === 1")
    b.click("#played summary")
    b.wait("document.querySelector('#played .spot-at')")
    b.click("#played .spot-at")
    b.type("1:2")
    b.click("#played .spot-reasons input")
    b.click("#played .spot-note-input")
    b.type("half typed")
    b.click("#played .spot-at")
    b.js("window.kept = document.querySelector('#played .spot-at')")

    def same():
        assert b.text("#done-text").startswith("Glass Harbour?") and b.js(PLAYING) == 1
        assert b.js("[document.activeElement === kept, kept.isConnected, kept.value]") == [True, True, "1:2"]
        assert "done-screen" in b.js(SCREENS)
        return b.js("kept.getBoundingClientRect().top")

    before = same()
    page.end("Moth Parade")
    page.ended("Moth Parade")
    b.wait("state.job.upload.name.includes('Tin') && state.running")
    assert b.text("#ready-line").startswith("Moth Parade? is ready: Look") and b.text("#said").startswith("Moth Parade?")
    assert abs(same() - before) < 2
    page.end("Tin Lanterns")
    page.ended("Tin Lanterns")
    b.wait("!state.running && document.getElementById('ready-text').innerText.includes('Tin Lanterns?')")
    assert abs(same() - before) < 2 and b.text("#again") == b.text("#again-top") == "Add a song"
    b.click("#ready-look")
    b.wait("document.getElementById('done-text').innerText.includes('Tin Lanterns?')")
    assert b.js(PLAYING) == 0 and not b.shown("#notice") and on_top(b, "done-title")
    b.wait("!queueCharting()")   # the last song's end is on the list: its rows are not made again under the click
    page.look("Glass Harbour")
    b.wait("document.querySelector('#played .spot-at')")   # its box is open again, with what he typed
    assert b.js("[...document.querySelectorAll('#played .spot-form input')].map((i) => i.type === 'text' ? i.value : i.checked)"
                "")[:2] == ["1:2", True]
    assert b.js("document.querySelector('#played .spot-note-input').value") == "half typed"


def test_the_ways_out_of_the_done_screen_stop_the_sound(page, monkeypatch):
    """Back to the chart, a Look at another song, a song dropped and Add a song each leave the Done screen: nothing
    plays after it. A Listen still being made when he looks at another song never plays there, and the other song's
    Listen button works."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    page.end("Glass Harbour")
    page.end("Moth Parade")
    page.ended("Moth Parade")
    b.wait("state.job && state.job.upload.name.includes('Tin')")

    def listening(name):
        page.look(name)
        b.click("#listen")
        b.wait(f"{PLAYING} === 1")

    listening("Glass Harbour")
    assert b.text("#again-top") == "Back to the chart"
    b.click("#again-top")
    b.wait("document.getElementById('done-screen').hidden")
    assert b.js(PLAYING) == 0 and on_top(b, "progress-title")
    listening("Glass Harbour")
    page.look("Moth Parade")
    assert b.js(PLAYING) == 0
    # a slow Listen: its answer comes once another song is shown
    asked, go, real = threading.Event(), threading.Event(), S.listen.cached

    def slow(*a):
        asked.set()
        go.wait(20)
        return real(*a)

    monkeypatch.setattr(S.listen, "cached", slow)
    b.click("#listen")
    assert asked.wait(10)
    page.look("Glass Harbour")
    assert b.js("document.getElementById('listen').disabled") is False
    asks = b.js("performance.getEntriesByType('resource').filter((r) => r.name.endsWith('/listen')).length")
    go.set()
    b.wait("performance.getEntriesByType('resource').filter((r) => r.name.endsWith('/listen')).length === "
           f"{asks + 1}")
    time.sleep(0.3)
    assert b.js(PLAYING) == 0 and not b.shown("#listen-audio") and not b.shown("#listen-msg")
    monkeypatch.setattr(S.listen, "cached", real)
    b.click("#listen")
    b.wait(f"{PLAYING} === 1")
    b.drag([page.song("Slow Comet")])   # a drop on the Done screen goes to the options
    b.wait("!document.getElementById('options-screen').hidden")
    assert b.js(PLAYING) == 0 and on_top(b, "options-title")
    # a song that ends under the form: no Look, which would drop the form, until he leaves it
    page.end("Tin Lanterns")
    b.wait("document.getElementById('ready-text').innerText.startsWith('Tin Lanterns?')")
    assert b.text("#ready-text") == "Tin Lanterns? is ready. It is in your songs below." and not b.shown("#ready-look")
    b.click("#other-song")
    assert b.text("#ready-text") == "Tin Lanterns? is ready:" and on_top(b, "drop-title")
    b.click("#ready-look")
    b.wait("!document.getElementById('done-screen').hidden && !document.getElementById('results').hidden")
    b.click("#listen")
    b.wait(f"{PLAYING} === 1")
    b.click("#again")
    b.wait("!document.getElementById('drop-screen').hidden")
    assert b.js(PLAYING) == 0 and on_top(b, "drop-title")


def test_a_drop_on_every_screen_does_something_or_says_why_not(page):
    """On the start, options, progress and Done screens: a song goes to the options; a folder's songs too, in track
    order, its picture and the folder inside it left; a folder with songs only further in, a text file, a picture and
    a link are each refused in words he can see. The page never navigates away; the overlay is there for files only,
    and gone after; each drop clears the last one's words."""
    b = page.open()
    names = "[...document.querySelectorAll('#song-names li')].map((li) => li.firstChild.textContent.split(' (')[0])"
    said = "[...document.querySelectorAll('#drop-error, #note-text')].map((e) => e.innerText).join('')"

    def to_drop():
        pass

    def to_options():
        b.drag([page.song("Slow Comet")])
        b.wait("adding()")

    def to_progress():
        page.chart("Glass Harbour")

    def to_done():
        page.chart("Glass Harbour")
        page.end("Glass Harbour")
        b.wait("!document.getElementById('results').hidden")

    for screen, go in (("drop-screen", to_drop), ("options-screen", to_options), ("progress-screen", to_progress),
                       ("done-screen", to_done)):
        def fresh():
            page.app.jobs.shutdown()
            page.app.queue.entries.clear()
            for f in page.control.glob("*.end"):
                f.unlink()
            b.js("sessionStorage.clear()")
            page.stop()
            page.serve()
            page.open()
            go()
            assert screen in b.js(SCREENS), screen

        fresh()
        b.drag([page.song("Moth Parade")], drop=False)
        assert b.shown("#drop-over") and "Drop to add" in b.text("#drop-over")
        # refused, in words, with the screen as it was
        for files, items, words in (
                ([page.made.box_set], (), "no song file in the folder Box Set. songcharter does not look in the folders"),
                ([page.made.text], (), "notes.txt: that is not a song file songcharter takes"),
                ([page.made.cover], (), "That is a picture, not a song"),
                ((), [{"mimeType": "text/uri-list", "data": "https://example.com/song"}], "is a link or text, not a file"),
                ((), [{"mimeType": "text/plain", "data": "a song's name"}], "is a link or text, not a file")):
            b.drag(files, items)
            b.wait(f"{said}.includes({json.dumps(words)})")
            now = b.js(said)
            assert now.count("\n") == 0 and words in now, (screen, now)   # the last one's words went
            assert screen in b.js(SCREENS) and not b.shown("#drop-over"), (screen, words)
            assert words in b.js("document.getElementById('said').textContent")
        b.drag((), [{"mimeType": "text/uri-list", "data": "https://example.com/song"}], drop=False)
        b.wait(f"{said}.includes('is a link or text, not a file')")
        assert not b.shown("#drop-over")
        b.leave()
        # a song
        b.drag([page.song("Moth Parade")])
        b.wait("adding() && !state.up")
        assert b.js(said) == "" and on_top(b, "options-title") or screen == "options-screen"
        want = ["The Placeholders - Slow Comet.wav"] if screen == "options-screen" else []
        if want:
            assert b.js(names) == [*want, "The Placeholders - Moth Parade.wav"]
        else:
            assert b.text("#song-name").startswith("The Placeholders - Moth Parade.wav") and not b.shown("#song-names")
        # a folder
        fresh()
        b.drag([page.made.album, page.made.text])
        b.wait("adding() && state.uploads.length > 1 && !state.up")
        assert b.js(names) == [*want, "2 - High Tide.wav", "10 - Low Orbit.wav"], screen
        assert "Left out, as it is not a song file: notes.txt." in b.js(said)
        assert b.js("location.pathname") == "/"


def test_text_dropped_into_a_field_is_the_browsers_own(page):
    """A link dragged over the Title field is no mistake: no refusal, and the field takes it."""
    b = page.open()
    b.drag([page.song("Glass Harbour")])
    b.wait("adding()")
    r = b.js("(() => { const r = document.querySelector('input[name=title]').getBoundingClientRect(); "
             "return [r.left + 40, r.top + r.height / 2]; })()")
    b.drag((), [{"mimeType": "text/plain", "data": "Dropped Words"}], at=r)
    b.wait("document.querySelector('input[name=title]').value.includes('Dropped Words')")
    assert not b.shown("#notice")
    b.drag([page.song("Moth Parade")], at=r)   # a song's file is a song there too
    b.wait("state.uploads.length === 2")


def test_a_drop_during_an_upload_joins_it_and_the_form_keeps_what_he_typed(page, monkeypatch):
    """A second drop while the first uploads: both songs, one form. A third onto the form: it joins, what he typed
    stays; taken out again, the first song's own title as he wrote it. A song there already is not there twice. The
    list's limit counts before anything is uploaded."""
    b = page.open()
    asked, go, real = threading.Event(), threading.Event(), S.Handler._upload

    def slow(self):
        asked.set()
        go.wait(20)
        return real(self)

    monkeypatch.setattr(S.Handler, "_upload", slow)
    b.drag([page.song("Glass Harbour")])
    assert asked.wait(10)
    b.drag([page.made.text])
    b.wait("document.getElementById('drop-error').innerText.startsWith('notes.txt: that is not a song file')")
    b.drag([page.song("Moth Parade")])
    b.wait("document.getElementById('upload-name').innerText.includes('(1 of 2)')")
    assert not b.shown("#drop-error")   # the last drop's words went
    assert "drop-screen" in b.js(SCREENS)
    go.set()
    b.wait("adding() && !state.up")
    assert b.js("state.uploads.map((u) => u.tags.name)") == ["Glass Harbour", "Moth Parade"]
    remove = "document.querySelector('#song-names li:last-child button').id = 'out'"
    b.js(remove)
    b.click("#out")
    assert b.js("state.uploads.length") == 1 and b.shown("#song-box") and b.text("#chart-top") == "Chart it"
    b.js("document.querySelector('input[name=title]').value = 'My Own Title'")
    b.js("document.querySelector('input[name=levels][value=hard]').checked = true")
    b.drag([page.song("Tin Lanterns"), page.song("Glass Harbour")])
    b.wait("state.uploads.length === 2 && !state.up")
    assert b.text("#chart-top") == "Chart them" and b.shown("#song-many") and not b.shown("#song-box")
    b.drag([page.song("Glass Harbour")])
    b.wait("document.getElementById('note-text').innerText === 'That song is here already.'")
    b.js(remove)
    b.click("#out")
    assert b.js("document.querySelector('input[name=title]').value") == "My Own Title"
    assert b.js("document.querySelector('input[name=levels][value=hard]').checked") is True
    b.drag([page.song("Tin Lanterns")])   # the first song out: the form is the other one's, not with its title
    b.wait("state.uploads.length === 2 && !state.up")
    b.js("document.querySelector('#song-names li button').id = 'first'")
    b.click("#first")
    assert b.js("document.querySelector('input[name=title]').value") == "Tin Lanterns"
    # the limit, before the upload
    monkeypatch.setattr(J, "QUEUE_MAX", 2)
    b.js("refreshQueue()")
    sent = "performance.getEntriesByType('resource').filter((r) => r.name.endsWith('/api/upload')).length"
    before = b.js(sent)
    b.drag([page.song(n) for n in ("Slow Comet", "Paper Tides", "Moth Parade")])
    b.wait("state.uploads.length === 2 && !state.up")
    assert b.js(sent) == before + 1
    assert b.text("#note-text") == ("The list takes 2 songs at a time, so only the first one is here. Drop the other 2 "
                                    "again once some are charted: The Placeholders - Paper Tides.wav, The Placeholders "
                                    "- Moth Parade.wav.")
    b.drag([page.song("Paper Tides")])
    b.wait("document.getElementById('note-text').innerText.startsWith('The list is full (2 songs): drop it again')")


def test_his_own_press_brings_its_screen_to_the_top(page):
    """Three charts in Your charts and in Your songs, at 1280 by 860: Chart it, Add a song (at the Done screen's top
    and its end), Look and Another song each put the heading of the screen they go to in the window, with the focus;
    a song that ends by itself takes the focus from nobody. The finished songs of an earlier evening are folded."""
    b = page.open()
    (page.control / "run").touch()
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    page.ended("Tin Lanterns")
    b.wait("!document.getElementById('results').hidden && state.charts.length === 3")
    assert b.js("document.activeElement.id") != "done-title"   # it came by itself
    assert b.js("document.querySelectorAll('#queue-list > li').length") == 3 and not b.shown("#queue-earlier")
    b.js("scrollTo(0, document.body.scrollHeight)")
    b.click("#again")
    assert on_top(b, "drop-title")
    (page.control / "run").unlink()
    b.js("scrollTo(0, 0)")
    b.drag([page.song("Slow Comet")])
    b.wait("adding()")
    assert on_top(b, "options-title")
    b.js("document.getElementById('chart').scrollIntoView({ block: 'center' })")
    b.click("#chart")
    page.charting()
    assert on_top(b, "progress-title")
    assert b.js("document.querySelectorAll('#queue-list > li').length") == 1
    assert b.text("#queue-earlier-title") == "Earlier songs (3)" and not b.shown("#queue-earlier-list li")
    b.click("#queue-earlier-title")
    page.look("Moth Parade")
    assert on_top(b, "done-title")
    b.js("scrollTo(0, 0)")
    b.click("#again-top")
    assert on_top(b, "progress-title")
    page.end("Slow Comet", "stop")
    b.wait("document.getElementById('done-title').innerText === 'It did not finish'")
    b.click("#again-top")
    assert on_top(b, "drop-title")


def test_ready_says_what_is_not_in_the_chart_and_the_songs_own_name(page):
    """The lines under Ready, with the build's report still folded; the title as the song has it (its folder cannot
    hold a "?") on the Done screen and in the lists."""
    b = page.open()
    page.chart("Glass Harbour")
    page.end("Glass Harbour")
    b.wait("!document.getElementById('results').hidden && state.charts && state.charts.length")
    assert b.text("#left-out") == ("There is no Medium or Easy level for the drums part: it has too few notes to make "
                                   "them.")
    assert b.shown("#summary-box") and not b.shown("#summary")
    assert b.text("#done-text") == "Glass Harbour? by The Placeholders is charted and passed its check."
    b.wait("document.querySelector('#queue-list .queue-name').innerText === 'Glass Harbour?'")
    assert b.js("document.querySelector('#queue-list .queue-name').title") == "The Placeholders - Glass Harbour"
    assert b.text("#queue-list .chart-artist") == b.text("#charts-list .chart-artist") == "The Placeholders"


def test_one_banner_while_songcharter_does_not_answer(page, monkeypatch):
    """Two reads of the list in a row without an answer: one banner, in the window wherever he has scrolled; one
    alone is nothing. songcharter started again: the banner goes by itself. Another version of it: the page loads
    itself again, but not under a form he is filling."""
    b = page.open()
    b.js("window.first = true")
    page.stop()
    b.js("poll()")
    assert not b.shown("#lost")
    b.js("poll()")
    b.js("scrollTo(0, document.body.scrollHeight)")
    top, bottom, height = b.js(AT % '"lost"')
    assert b.text("#lost").startswith("songcharter does not answer.") and 0 <= top and bottom <= height
    page.serve()
    b.js("poll()")
    assert not b.shown("#lost") and b.js("window.first") is True
    b.drag([page.song("Glass Harbour")])
    b.wait("adding()")
    monkeypatch.setattr(S, "__version__", "999.0.0")
    b.js("poll()")
    time.sleep(0.3)
    assert b.js("window.first") is True and b.js("adding()")
    b.click("#other-song")
    b.js("void poll()")
    b.wait("window.first === undefined && state.status !== null")


def spot(b, box, at="1:28", note="far too dense here"):
    """A spot half typed in the "How did it play?" of `box`, the cursor in its note."""
    b.click(f"{box} summary")
    b.wait(f"document.querySelector('{box} .spot-at')")
    b.click(f"{box} .spot-at")
    b.type(at)
    b.click(f"{box} .spot-note-input")
    b.type(note)
    assert b.js("document.activeElement.className") == "spot-note-input"


# The field he types in, 10 px over the window's foot or the lines there, watched before every frame: `moves`, where its
# top was in the window, and `unseen`, the frames in which it was not in the window whole or something lay over it
WATCH = """void (() => {
  const el = document.activeElement, line = document.getElementById("notice");
  scrollBy(0, el.getBoundingClientRect().bottom - (line.hidden ? innerHeight : line.getBoundingClientRect().top) + 10);
  window.watched = { moves: [], unseen: [] };
  const look = () => {
    const r = el.getBoundingClientRect(), x = r.left + 20, top = Math.round(r.top);
    if (top !== watched.moves.at(-1)) watched.moves.push(top);
    if (![r.top + 2, r.bottom - 2].every((y) => document.elementFromPoint(x, y) === el)) watched.unseen.push(top);
    requestAnimationFrame(look);
  };
  look();
})()"""


def stayed(b, up=True):
    """The field was seen in every frame, and moved once at most: up, to clear the line that says the song is ready
    (not `up`: no such line came, and it did not move)."""
    b.js("new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
    seen = b.js("watched")
    assert seen["unseen"] == [], seen
    # each change may leave a part of a pixel, as the browser scrolls by whole ones: 5 px over a song's end is nothing to
    # see, and the smallest jump of the faults planted was 17
    clear = [y for y in seen["moves"] if abs(y - seen["moves"][0]) > 5]
    if not up:
        assert clear == [], seen
        return
    assert clear and max(clear) - min(clear) <= 5 and max(clear) < seen["moves"][0], seen


def test_a_spot_typed_in_your_charts_stays_when_the_last_song_ends(page):
    """He marks a spot in Your charts, the progress screen open, and the last song ends: no Done screen comes over
    him, the cursor stays in the field, a line says the song is ready, and the card says it has finished. The spot
    saved leaves no draft: nothing holds the page back from loading itself again for it."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 1")
    spot(b, "#charts-list .feedback")
    b.js(WATCH)
    page.end("Moth Parade")
    b.wait("!state.running && !document.getElementById('ready-line').hidden")
    assert b.js(SCREENS) == ["progress-screen"] and b.text("#ready-text") == "Moth Parade? is ready:"
    assert b.js("[document.activeElement.className, document.activeElement.value]") == ["spot-note-input",
                                                                                      "far too dense here"]
    assert b.text("#progress-title") == "Finished"
    b.wait("state.charts.length === 2 && !queueCharting()")   # the new chart's row is above it now, the list at rest
    stayed(b)   # still where he can see it, all the time
    b.js("void (document.activeElement.closest('.feedback').id = 'mine')")
    assert b.js("state.drafts.size") == 1
    b.js("document.getElementById('mine').scrollIntoView({ block: 'center' })")   # the ready line is over the reasons
    b.click("#mine .spot-reasons input")
    b.js("void ([...document.querySelectorAll('#mine button')].find((x) => x.innerText === 'Mark it').id = 'mark')")
    b.click("#mark")
    b.wait("document.querySelector('#mine .spots li')")
    assert b.js("state.drafts.size") == 0 and b.js("document.querySelector('#mine .spot-at').value") == ""


@pytest.mark.parametrize("height", [860, 1080, 1200])
@pytest.mark.parametrize("paused", [False, True])
def test_a_spot_typed_in_your_charts_stays_when_the_next_song_starts(page, height, paused):
    """The same with a song to come: its stages, the lists and the new chart's row come and go above the field, which
    stays where he sees it; so too when the list was paused meanwhile and the next song does not start."""
    b = page.open(height=height)
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 1")
    spot(b, "#charts-list .feedback")
    b.js(WATCH)
    if paused:   # in another tab: this page learns it once the song has ended
        page.hold("GET", "/api/queue")
        page.app.queue.pause()
    page.end("Moth Parade")
    if paused:
        b.wait("document.getElementById('progress-title').innerText === 'Starting the next song…'")
        page.ended("Moth Parade")
        b.js("refreshStatus()")   # as askForUpdate does: its answer holds the list too
        page.let_go()
        b.wait("document.getElementById('progress-title').innerText === 'Paused' && state.charts.length === 2")
    else:
        b.wait("state.job.upload.name.includes('Tin') && state.running && state.charts.length === 2 && "
               "document.querySelectorAll('#stages .running').length === 1 && state.stages.guitar.started")
    stayed(b)
    assert b.js("document.activeElement.value") == "far too dense here"


def test_the_page_does_not_scroll_against_him(page):
    """He scrolls the field he typed in half under the ready line, to see what is above it: what comes next from the
    server leaves the page where he put it."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 1")
    spot(b, "#charts-list .feedback")
    page.end("Moth Parade")
    b.wait("state.charts.length === 2 && !queueCharting()")
    top = "Math.round(document.activeElement.getBoundingClientRect().top)"
    b.js("scrollBy(0, document.activeElement.getBoundingClientRect().top + 15 - "
         "document.getElementById('notice').getBoundingClientRect().top)")
    was = b.js(top)
    b.js("refreshQueue()")
    b.js("refreshCharts()")
    assert b.js(top) == was and b.js("document.activeElement.value") == "far too dense here"


def library(page, name, parts, old_spots=()):
    """A finished chart of these instruments in Your charts, from another day: its row's box, as a selector."""
    key = f"{len(list((page.home / 'library').glob('*'))) + 1:016x}"
    folder = page.home / "library" / key / f"The Placeholders - {name}"
    shutil.copytree(page.made.control / "Song", folder)
    (folder / "song.ini").write_text(f"[song]\nname = {name}\nartist = The Placeholders\ncharter = songcharter\n",
                                     encoding="utf-8")
    (folder / "report.json").write_text(json.dumps({
        "gate": {"ok": True}, "audio": {"duration": 24.0}, "config": {"parts": [{"instrument": p} for p in parts]}}))
    if old_spots:   # as songcharter 0.5 saved them: no instrument
        path = feedback.path_for(page.home, f"{key}:{folder.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "chart": f"{key}:{folder.name}", "rating": 2, "spots": [
            {"id": f"{k:08x}", "at": at, "reasons": reasons, "note": note}
            for k, (at, reasons, note) in enumerate(old_spots)], "notes_sha": feedback.notes_id(folder),
            "updated": 1.0, "earlier": []}), encoding="utf-8")
    return key


def test_the_seventh_chart_does_not_fold_the_list_over_a_spot(page):
    """Your charts, open by itself with six charts, is folded from the seventh on. Not while he types a spot in it, whose
    next keys would go nowhere: it stays open until the list is read after he has left the field."""
    for k in range(6):
        library(page, f"Old Song {k + 1}", ["guitar"])
    b = page.open()
    fold = "document.getElementById('charts-fold').open"
    b.wait(f"state.charts.length === 6 && {fold}")
    page.chart("Glass Harbour", "Moth Parade")
    b.wait("state.job.upload.name.includes('Glass') && state.running")
    b.js("""void ([...document.querySelectorAll("#charts-list > li")].find((li) => li.innerText.includes("Old Song 3"))
         .querySelector(".feedback").id = "mine")""")
    spot(b, "#mine")
    b.js(WATCH)
    page.end("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 7")
    b.type(" and here")
    assert b.js("[document.activeElement.className, document.activeElement.value]") == ["spot-note-input",
                                                                                      "far too dense here and here"]
    stayed(b)
    b.js("refreshCharts()")   # read once more under his hand, and no answer on its way when he leaves
    assert b.js(fold) and b.js("document.activeElement.className") == "spot-note-input"
    b.click("#progress-title")   # he leaves the field: nothing folds under his hand
    assert b.js("document.activeElement.id") == "progress-title" and b.js(fold)
    page.end("Moth Parade")   # the next chart folds the list, as it always did
    b.wait(f"state.charts.length === 8 && !{fold}")
    b.click("#charts-title")
    assert b.js("document.querySelector('#mine .spot-note-input').value") == "far too dense here and here"


@pytest.mark.parametrize("height", [950, 1600])
def test_a_spot_stays_when_the_time_left_comes(page, height):
    """The next song charts, the line says the last one is ready, and he types a spot just above it: the time left, which
    comes with the second guitar take, does not push the field under that line."""
    library(page, "Old Song", ["guitar"])
    b = page.open(height=height)
    page.chart("Glass Harbour", "Moth Parade")
    b.wait("state.job.upload.name.includes('Glass') && state.running && state.charts.length === 1")
    spot(b, "#charts-list .feedback")
    page.end("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 2 && "
           "document.querySelectorAll('#stages .running').length === 1 && state.stages.guitar.started")
    assert b.text("#ready-text") == "Glass Harbour? is ready:" and not b.shown("#progress-remaining")
    b.js(WATCH)
    page.app.jobs.current.add({"event": "take", "index": 2, "count": 2, "seed": 2, "pids": []})
    b.wait("!document.getElementById('progress-remaining').hidden")
    stayed(b, up=False)


@pytest.mark.parametrize("height", [860, 1080])
def test_a_spot_stays_when_a_new_version_is_out(page, monkeypatch, height):
    """Nothing charts, and he types a spot: the box that says a new songcharter is out comes over it only once the page
    has asked which version runs, and pushes the field nowhere."""
    library(page, "Old Song", ["guitar"])
    b = page.open(height=height)
    b.wait("state.charts.length === 1")
    spot(b, "#charts-list .feedback")
    b.js(WATCH)
    real = S.App.status
    monkeypatch.setattr(S.App, "status", lambda app: {**real(app), "update": {
        "version": "999.0.0", "line": "curl x", "url": "https://example.com", "news": ["A made-up line."]}})
    assert b.js("state.version") is None   # not asked for until there is an update
    b.js("refreshStatus()")
    b.wait("document.getElementById('update').checkVisibility()")
    stayed(b, up=False)
    assert b.js("document.activeElement.value") == "far too dense here"


def spot_box(b, name, as_id):
    """The "How did it play?" of a chart in Your charts, opened, its element named `as_id`."""
    b.js(f"""void ([...document.querySelectorAll("#charts-list > li")].find((li) => li.innerText.includes(
         {json.dumps(name)})).querySelector(".feedback").id = {json.dumps(as_id)})""")
    b.click(f"#{as_id} summary")
    b.wait(f"document.querySelector('#{as_id} .spot-at')")


def ticks(b, box, of):
    """The words by the ticks of a spot form that can be seen, and those ticked."""
    return b.js(f"""(() => {{ const l = [...document.querySelectorAll("{box} .spot-{of} label")]
      .filter((x) => x.checkVisibility()); return [l.map((x) => x.innerText.trim()),
      l.filter((x) => x.firstChild.checked).map((x) => x.innerText.trim())]; }})()""")


def tick(b, box, words):
    b.js("document.querySelectorAll('#ticked').forEach((x) => x.removeAttribute('id'))")
    b.js(f"""void ([...document.querySelectorAll("{box} .spot-form label")].find((x) =>
         x.innerText.trim() === {json.dumps(words)}).firstChild.id = "ticked")""")
    b.click("#ticked")


def mark(b, box):
    b.js("document.querySelectorAll('#mark').forEach((x) => x.removeAttribute('id'))")
    b.js(f"void ([...document.querySelectorAll('{box} button')].find((x) => x.innerText === 'Mark it').id = 'mark')")
    b.click("#mark")


COMMON = ["Missing notes", "Extra notes", "Off the beat", "Hard to read", "Great part"]
DRUMS = ["Wrong drum or cymbal", "Missing notes", "Extra notes", "The pattern changes from bar to bar", "Off the beat",
         "Hard to read", "Great part"]


def test_a_spot_says_which_instrument(page):
    """A chart of three instruments: the form asks which, says so when none is chosen, offers the drums their own
    reasons and no chords, and lists the spot with its instrument; a reason that goes with the change of instrument
    is not sent; a rating saved keeps the instrument chosen, whatever the last spot's was; the next chart's form
    starts with the last one chosen. A chart of one instrument asks nothing. An older songcharter's spots read
    "Instrument not said" (breaks: the radios missing; a hidden reason still ticked; the old spot called the
    guitar's; the last spot's instrument taken over the one chosen, which sends a drum complaint as the guitar's)."""
    for name, parts, old in (("Three Kites", ("guitar", "bass", "drums"), [(8, ["too_many_chords"], None)]),
                             ("Two Kites", ("guitar", "drums"), ()), ("One Kite", ("drums",), [(5, ["great"], None)])):
        library(page, name, parts, old)
    b = page.open()
    b.wait("state.charts && state.charts.length === 3")
    spot_box(b, "Three Kites", "three")
    assert b.text("#three .spots").startswith("0:08 Instrument not said: Too many chords")
    assert ticks(b, "#three", "parts") == [["Guitar", "Bass", "Drums"], []]
    assert ticks(b, "#three", "reasons") == [COMMON, []]   # until one is chosen: what can be said of all three
    b.click("#three .spot-at")
    b.type("0:12")
    tick(b, "#three", "Great part")
    mark(b, "#three")
    assert b.text("#three .feedback-msg") == "Choose the instrument."
    tick(b, "#three", "Guitar")
    assert ticks(b, "#three", "reasons") == [["Too many chords", *COMMON], ["Great part"]]
    tick(b, "#three", "Too many chords")
    tick(b, "#three", "Drums")
    assert ticks(b, "#three", "reasons") == [DRUMS, ["Great part"]]
    tick(b, "#three", "Great part")   # taken back: the chords, hidden now, are not a reason any more
    mark(b, "#three")
    assert b.text("#three .feedback-msg") == "Tick at least one reason."
    tick(b, "#three", "Wrong drum or cymbal")
    remembered.keep_spot_part(page.home, "guitar")   # as a spot marked in another window: the rating's answer has it
    b.js("void ([...document.querySelectorAll('#three button.rate')][3].id = 'four')")
    b.click("#four")
    b.wait("document.querySelector('#three summary').innerText.includes('4 of 5')")
    assert ticks(b, "#three", "parts")[1] == ["Drums"]   # the form made again, what is typed in it kept
    assert ticks(b, "#three", "reasons") == [DRUMS, ["Wrong drum or cymbal"]]
    mark(b, "#three")
    b.wait("document.querySelectorAll('#three .spots li').length === 2")
    assert "0:12 Drums: Wrong drum or cymbal" in b.text("#three .spots")
    assert ticks(b, "#three", "parts")[1] == ["Drums"] and ticks(b, "#three", "reasons") == [DRUMS, []]
    spot_box(b, "Two Kites", "two")
    assert ticks(b, "#two", "parts") == [["Guitar", "Drums"], ["Drums"]]
    assert ticks(b, "#two", "reasons") == [DRUMS, []]
    spot_box(b, "One Kite", "one")
    assert ticks(b, "#one", "parts") == [[], []] and ticks(b, "#one", "reasons") == [DRUMS, []]
    assert b.text("#one .spots").startswith("0:05 Great part")   # one instrument: nothing to say of which
    assert "which instrument" in b.text("#three .spot-form") and "which instrument" not in b.text("#one .spot-form")
    b.click("#one .spot-at")
    b.type("0:20")
    tick(b, "#one", "The pattern changes from bar to bar")
    mark(b, "#one")
    b.wait("document.querySelectorAll('#one .spots li').length === 2")
    spots = [x for r in feedback.all_records(page.home) for x in r["spots"]]
    assert sorted((x["at"], x["part"], x["reasons"]) for x in spots) == [
        (5, None, ["great"]), (8, None, ["too_many_chords"]), (12, "drums", ["wrong_drum"]),
        (20, "drums", ["pattern_changes"])]


def ticked(b):
    """The options form's habits, as they stand."""
    return b.js("""(() => { const f = document.getElementById("options"), on = (n) => [...f.querySelectorAll(
      `[name=${n}]`)].filter((x) => x.checked).map((x) => x.value);
      return { instruments: on("instruments"), levels: on("levels"), how: on("how"), takes: f.elements.takes.value,
        one_audio: f.elements.one_audio.checked, stems: f.elements.stems.checked }; })()""")


FIRST_TIME = {"instruments": ["guitar", "bass", "drums"], "levels": ["expert"], "how": ["quick"], "takes": "",
              "one_audio": False, "stems": False}


def test_a_second_song_starts_as_last_time_and_says_so(page):
    """Order 10's third "done when", in the browser: the first song's form has the defaults and no line; charted with
    other options, the next song's form starts with them and says "As last time: ..." by the top "Chart it"; a change
    makes it "Last time: ...", in its place; "Back to the defaults" puts every option back, leaves the song's title,
    lyrics and picture, takes the line away and never lands on "Chart it"; charted so, the next form says nothing;
    the device is not remembered (breaks: the form not filled in; the line missing, or said of a form he has
    changed; the title or the picture lost; Best ticked with the takes left empty, which charts Quick)."""
    b = page.open()
    b.drag([page.song("Glass Harbour")])
    b.wait("!document.getElementById('options-screen').hidden && state.up === null")
    assert not b.shown("#last-time") and ticked(b) == FIRST_TIME
    for css in ("[name=instruments][value=bass]", "[name=levels][value=hard]", "[name=one_audio]",
                "[name=how][value=best]"):
        b.click(f"#options {css}")
    b.js("void (document.getElementById('options').elements.device.value = 'cpu')")
    b.click("#chart-top")
    page.charting()
    b.drag([page.song("Moth Parade"), page.song("Slow Comet")])   # two together: one form
    b.wait("!document.getElementById('options-screen').hidden && state.up === null")
    line = "Guitar and Drums, Expert and Hard, one audio file, Best chart. Back to the defaults"
    assert b.text("#last-time") == f"As last time: {line}"
    last = {"instruments": ["guitar", "drums"], "levels": ["expert", "hard"], "how": ["best"], "takes": "4",
            "one_audio": True, "stems": False}
    assert ticked(b) == last and b.js("document.getElementById('options').elements.device.value") == "auto"
    assert b.js("document.getElementById('last-time').getBoundingClientRect().bottom <= "
                "document.getElementById('chart-top').getBoundingClientRect().top")
    top = b.js("document.getElementById('song-box').getBoundingClientRect().top")
    b.click("#options [name=instruments][value=bass]")
    assert b.text("#last-time") == f"Last time: {line}"
    assert b.js("document.getElementById('song-box').getBoundingClientRect().top") == top
    b.click("#options [name=instruments][value=bass]")
    assert b.text("#last-time") == f"As last time: {line}"
    b.click("#other-song")
    b.drag([page.song("Moth Parade")])
    b.wait("!document.getElementById('options-screen').hidden && state.up === null && state.uploads.length === 1")
    assert b.text("#last-time") == f"As last time: {line}"
    b.js("""void ((f) => { f.title.value = "My Own Title"; f.lyrics.value = "zib zab"; f.device.value = "cpu"; })(
         document.getElementById("options").elements)""")
    b.js("""void document.createElement("canvas").toBlob((png) => { const d = new DataTransfer();
         d.items.add(new File([png], "Made-Up Cover.png", { type: "image/png" }));
         const file = document.getElementById("album_art-file");
         file.files = d.files; file.dispatchEvent(new Event("change")); })""")
    b.wait("state.images.album_art")
    cover = b.js("state.images.album_art")
    b.click("#to-defaults")
    assert b.js("readOptions().album_art") == cover   # his picture is the song's, not a habit
    assert ticked(b) == FIRST_TIME and not b.shown("#last-time")
    assert b.js("((f) => [f.title.value, f.artist.value, f.lyrics.value, f.device.value])("
                "document.getElementById('options').elements)") == ["My Own Title", "The Placeholders", "zib zab", "auto"]
    assert b.js("document.activeElement.id") == "options-title"
    assert b.text("#said") == "The options are back to the defaults."
    b.js("void (document.getElementById('options').elements.lyrics.value = '')")
    b.click("#chart-top")
    page.charting()
    b.drag([page.song("Tin Lanterns")])
    b.wait("!document.getElementById('options-screen').hidden && state.up === null")
    assert not b.shown("#last-time") and ticked(b) == FIRST_TIME


def test_carry_on_keeps_the_form_he_is_filling(page):
    """The list paused after the song, new songs dropped on the form: Carry on under it charts the list, and the form,
    its songs and what he typed stay; the card, out of sight, says Paused until then."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    b.click("#pause")
    page.end("Glass Harbour")
    b.wait("!document.getElementById('results').hidden && !document.getElementById('queue-paused').hidden")
    assert b.text("#progress-title") == "Paused"
    b.drag([page.song("Tin Lanterns")])
    b.wait("adding() && !state.up")
    b.js("document.querySelector('input[name=title]').value = 'My Own Title'")
    b.click("#carry-on")
    b.wait("state.running && state.job.upload.name.includes('Moth')")
    assert b.js(SCREENS) == ["options-screen"] and b.js("state.uploads.length") == 1
    assert b.js("document.querySelector('input[name=title]').value") == "My Own Title"
    assert page.entry("Moth Parade")["state"] == "charting"
    assert b.js("document.getElementById('progress-title').textContent") == "3. Charting"
    b.click("#chart-top")   # and it can be sent, after the one that charts
    page.charting()
    assert page.entry("Tin Lanterns")["state"] == "waiting" and "Moth" in b.text("#progress-song")


@pytest.mark.parametrize("then", ["carry on", "clear"])
def test_songcharter_closed_and_started_again_under_the_form(page, monkeypatch, then):
    """songcharter's window closed while it charts, with the form open, and started again: the form stays, and one line
    says what happened and where the song waits. Carry on charts it, the form still there, and the line goes, as it
    does when he clears the list."""
    b = page.open()
    page.chart("Glass Harbour")
    b.drag([page.song("Tin Lanterns")])
    b.wait("adding() && !state.up")
    page.cut(monkeypatch)
    b.wait("!state.running")
    page.back(again=True)
    says = ("songcharter was closed while it charted The Placeholders - Glass Harbour.wav, and has been started again. "
            "The song waits in your songs below: press Carry on there.")
    b.wait("!document.getElementById('note-line').hidden")
    assert b.text("#note-text") == says and b.js(SCREENS) == ["options-screen"]
    b.js("poll()")
    assert b.text("#note-text") == says   # the list still waits
    if then == "clear":
        b.click("#queue-clear")
        b.wait("!entries().length")
    else:
        b.click("#carry-on")
        b.wait("state.running")
    assert not b.shown("#note-line") and b.js(SCREENS) == ["options-screen"] and b.js("state.uploads.length") == 1


@pytest.mark.parametrize("then", ["charting", "ended", "closed"])
def test_a_chart_the_page_lost_is_followed_again_under_a_look(page, monkeypatch, then):
    """A finished song open while songcharter does not answer for as long as the page tries. When it answers, the
    screen stays, and the page follows the chart again: still charting (the tab, the card and the buttons say so, no
    update box asks him to close the window, and its end is said), ended meanwhile (said), or stopped with its
    songcharter (said, with where it waits)."""
    real = S.App.status
    monkeypatch.setattr(S.App, "status", lambda app: {**real(app), "update": {
        "version": "999.0.0", "line": "curl x", "url": "https://example.com"}})
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running")
    page.look("Glass Harbour")
    b.js("window.first = true")
    b.js("refreshStatus()")
    page.cut(monkeypatch)
    b.wait("document.title === 'Not answering - songcharter'")
    assert b.js("document.getElementById('progress-title').textContent") == "Not answering"
    assert b.js("state.update.version") == "999.0.0" and not b.shown("#update")   # the chart may run on
    if then == "ended":
        page.end("Moth Parade")
        page.ended("Moth Parade")
    page.back(again=then == "closed")
    if then == "charting":
        b.wait("state.running && document.title.includes('Guitar')")
        assert b.text("#again-top") == "Back to the chart" and not b.shown("#update")
        assert b.js("state.stages.guitar.li.className") == "stage running"
        page.end("Moth Parade")
    if then == "closed":
        b.wait("!document.getElementById('note-line').hidden")
        assert b.text("#note-text").endswith("The song waits in your songs below: press Carry on there.")
        assert b.js("document.title") == "Stopped - songcharter"
    else:
        b.wait("!document.getElementById('ready-line').hidden")
        assert b.text("#ready-text") == "Moth Parade? is ready:"
        assert b.js("document.title") == "2 ready - songcharter"
        b.wait("document.getElementById('update').checkVisibility()")   # the update's box is back once all is charted
    assert b.text("#done-text").startswith("Glass Harbour?") and b.js("window.first") is True
    assert b.text("#again-top") == "Add a song"


def test_a_chart_the_page_lost_brings_it_back_by_a_reload(page, monkeypatch):
    """With nothing of his open, the page that gave up on a chart says so, and loads itself again at the first answer,
    which follows the chart; with a spot half typed in Your charts it follows it without that."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    b.wait("state.job.upload.name.includes('Moth') && state.running && state.charts.length === 1")
    b.js("window.first = true")
    page.cut(monkeypatch)
    b.wait("document.getElementById('done-title').innerText === 'songcharter is not answering'")
    page.back()
    b.wait("window.first === undefined && state.status !== null && state.running")
    assert b.js(SCREENS) == ["progress-screen"]
    b.js("window.first = true")
    spot(b, "#charts-list .feedback")
    b.js("document.activeElement.blur()")
    page.cut(monkeypatch)
    b.wait("document.getElementById('done-title').innerText === 'songcharter is not answering'")
    page.back()
    b.wait("state.running && document.title.includes('Guitar')")
    assert b.js("window.first") is True and b.js(SCREENS) == ["progress-screen"] and b.js("state.drafts.size") == 1


def test_a_paused_queue_does_not_say_the_next_song_starts(page):
    """Two songs in a row that do not finish pause the list: the card says Paused, as the list does, not that the next
    song starts; at the very end it says so too."""
    b = page.open()
    for name in ("Glass Harbour", "Moth Parade"):
        page.end(name, "stop")
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    b.wait("!document.getElementById('queue-paused').hidden && !state.running")
    assert b.text("#progress-title") == "Paused" and b.text("#done-title") == "It did not finish"
    assert b.text("#queue-paused-text").startswith("Two songs in a row did not finish")
    b.click("#carry-on")
    page.charting()
    page.end("Tin Lanterns", "stop")   # only now: ended before Carry on is answered, it never gets the progress screen
    b.wait("!state.running")
    assert b.text("#progress-title") == "Stopped"


def test_an_answer_for_another_song_is_dropped(page, tmp_path, monkeypatch):
    """Two Looks, the first one's answer the later; a Look, its results held back, then another; a Songs folder
    refused, an Install (done, and asking to replace) and a zip answered once another song is shown; a Look answered
    once a dropped song's form is there: each time the screen stays the one he went to last, with nothing of the other
    song's on it."""
    songs = tmp_path / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    b = page.open()
    (page.control / "run").touch()
    page.chart("Glass Harbour", "Moth Parade")
    b.wait("!document.getElementById('results').hidden && !state.running && "
           "entries().every((e) => e.state === 'ready')")
    # a folder refused, and the stems' zip refused, once another song is shown
    page.look("Glass Harbour")
    b.wait("document.getElementById('ch-form').checkVisibility()")
    b.click("#ch-form input")
    b.type("not a folder")
    page.hold("POST", "/api/clonehero")
    b.click("#ch-save")
    b.wait("held.length === 1")
    b.js("window.holding = ['POST', '/export/stems']")
    b.js("void exportStems()")
    b.wait("held.length === 2")
    page.look("Moth Parade")
    b.wait("document.getElementById('ch-form').checkVisibility()")
    page.let_go()
    assert not b.shown("#ch-error") and b.js("document.getElementById('stems-msg').textContent") == ""
    b.js("void exportStems()")   # refused on its own song's screen, it is said
    b.wait("document.getElementById('stems-msg').textContent.length > 30")
    b.click("#ch-form input")
    b.type("not a folder")
    b.click("#ch-save")
    b.wait("document.getElementById('ch-error').checkVisibility()")
    assert b.js(f"api('POST', '/api/clonehero', {{ folder: {json.dumps(str(songs))} }}).then((r) => r.status)") == 200
    glass, moth = page.entry("Glass Harbour")["job"], page.entry("Moth Parade")["job"]

    def shows_moth():
        assert b.text("#done-text").startswith("Moth Parade?")
        assert b.js(f"state.shown === {json.dumps(moth)} && state.listen.job === {json.dumps(moth)}")
        assert not b.shown("#install-msg") and not b.shown("#install-buttons button") and not b.shown("#export-msg")

    page.hold("GET", glass)
    b.js(f"void look({json.dumps(glass)})")
    b.wait("held.length === 1")
    page.look("Moth Parade")
    page.let_go()
    shows_moth()
    page.hold("GET", f"{glass}/results")
    b.js(f"void look({json.dumps(glass)})")
    b.wait("held.length === 1")
    page.look("Moth Parade")
    page.let_go()
    shows_moth()
    [chart] = (page.home / "library").glob("*/The Placeholders - Glass Harbour/notes.chart")
    for path, button in (("/install", "#install"), ("/install", "#install"), ("/export/zip", "#zip")):
        page.look("Glass Harbour")
        b.wait("document.getElementById('install').checkVisibility()")
        page.hold("POST", path)
        b.click(button)
        b.wait("held.length === 1")
        page.look("Moth Parade")
        b.wait("document.getElementById('install').checkVisibility()")
        page.let_go()
        shows_moth()
        assert b.js("['install', 'zip'].every((id) => !document.getElementById(id).disabled)")
        chart.write_bytes(chart.read_bytes() + b"\r\n")   # charted again: the second install asks to replace
    assert [p.name for p in songs.iterdir()] == ["The Placeholders - Glass Harbour"]
    b.click("#install")   # and Moth Parade's own answers are there
    b.wait("document.getElementById('install-text').innerText.startsWith('Installed into ')")
    page.hold("GET", glass)
    b.js(f"void look({json.dumps(glass)})")
    b.wait("held.length === 1")
    b.drag([page.song("Tin Lanterns")])
    b.wait("adding() && !state.up")
    page.let_go()
    assert b.js(SCREENS) == ["options-screen"] and b.js("state.uploads.length") == 1


def test_install_asks_the_right_question_and_the_lists_say_in_clone_hero(page, tmp_path):
    """Install as he does it: the folder around Songs given, the inner one named; "In Clone Hero" on the song's row in
    both lists, "changed by hand" once he edited it there, gone once he deleted it; a second Install asks nothing; the
    questions on the row and on the Done screen, with Keep both beside another maker's folder, and a question that
    stays when the list is made again; a Songs folder whose drive is away named, on the row and on the Done screen, and
    Try again once it is back (breaks: any of them; window.confirm, which this browser never answers)."""
    songs = tmp_path / "drive" / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    page.end("Glass Harbour")
    page.ended("Glass Harbour")
    page.look("Glass Harbour")
    b.wait("document.getElementById('ch-form').checkVisibility()")
    b.click("#ch-form input")
    b.type(str(songs.parent))
    b.click("#ch-save")
    b.wait("document.getElementById('install').checkVisibility()")
    assert b.text("#ch-where") == f"Into {songs}, the Songs folder inside the one you gave"
    glass = songs / "The Placeholders - Glass Harbour"

    def install():
        b.click("#install")
        b.wait("!document.getElementById('install').disabled && !document.getElementById('install-msg').hidden")
        return b.text("#install-text"), b.js("[...document.querySelectorAll('#install-buttons button')].map((x) => "
                                             "x.innerText)")

    def row(name, box="queue-box"):
        """The song's row: its state, what Install said there and its buttons."""
        return b.js(f"""(() => {{ const li = [...document.querySelectorAll("#{box} li")].find((x) =>
          x.querySelector(".queue-name").innerText.includes({json.dumps(name)}));
          const m = li.querySelector(".queue-msg");
          return [li.querySelector(".queue-state").innerText, m.checkVisibility() ? m.firstChild.textContent : "",
            [...m.querySelectorAll("button")].map((x) => x.innerText)]; }})()""")

    def marked(name, mark):
        """Back from Windows: both lists say `mark` of the song."""
        b.js("void window.dispatchEvent(new Event('focus'))")
        b.wait(f"[...document.querySelectorAll('#queue-box li, #charts-box li')].filter((li) => "
               f"li.querySelector('.queue-name').innerText.includes({json.dumps(name)})).map((li) => "
               f"li.querySelector('.in-game').textContent).join('|') === {json.dumps(f'{mark}|{mark}')}")

    def press_and_read(name, button, starts):
        page.press(name, button)
        b.wait(f"[...document.querySelectorAll('#queue-box .queue-msg')].some((m) => "
               f"m.textContent.startsWith({json.dumps(starts)}))")
        return row(name)

    scan = "In Clone Hero, open Settings > General and press Scan Songs."
    assert install() == (f"Installed into {glass}.\n{scan}", [])
    marked("Glass Harbour", "\u00a0· In Clone Hero")
    assert install()[0].startswith(f"It is in Clone Hero already, in {glass}.")
    # edited in the game's folder: the lists say so, and the row asks, and still does when Moth Parade ends
    with (glass / "notes.chart").open("a") as f:
        f.write("// my own fix\r\n")
    marked("Glass Harbour", "\u00a0· In Clone Hero, changed by hand")
    state, msg, buttons = press_and_read("Glass Harbour", "Install", "Glass Harbour? is in Clone Hero already")
    assert msg.endswith("That chart was changed by hand: if you replace it, those changes leave the game. songcharter "
                        "keeps the changed chart.") and buttons == ["Replace it", "Leave it"]
    page.end("Moth Parade")
    page.ended("Moth Parade")
    b.wait("entries().every((e) => e.state === 'ready') && !state.running")
    b.click("#ready-close")   # the foot's line that Moth Parade is ready, over the buttons below
    assert row("Glass Harbour") == [state, msg, buttons]
    assert press_and_read("Glass Harbour", "Leave it", "Not installed")[2] == []
    assert "my own fix" in (glass / "notes.chart").read_text()
    # the same question on the Done screen, answered
    page.look("Glass Harbour")
    text, buttons = install()
    assert text.startswith(f"This song is in Clone Hero already ({glass})") and "changed by hand" in text
    assert buttons == ["Replace it", "Leave it"]
    b.click("#install-buttons button")
    b.wait("document.getElementById('install-text').innerText.startsWith('Installed into ')")
    assert b.text("#install-buttons") == "Open the older chart"
    marked("Glass Harbour", "\u00a0· In Clone Hero")
    [kept] = (page.home / "replaced").glob("*/*/notes.chart")
    assert "my own fix" in kept.read_text() and "my own fix" not in (glass / "notes.chart").read_text()
    # another maker's folder of that name stays, and Keep both puts ours beside it
    theirs = songs / "The Placeholders - Moth Parade"
    theirs.mkdir()
    (theirs / "song.ini").write_text("[song]\ncharter = Someone\n", encoding="utf-8")
    assert "songcharter did not make it" in press_and_read("Moth Parade", "Install", "A folder named like")[1]
    assert press_and_read("Moth Parade", "Keep both", "Installed into ")[1].startswith(f"Installed into {theirs} (2).")
    assert [p.name for p in theirs.iterdir()] == ["song.ini"]
    marked("Moth Parade", "\u00a0· In Clone Hero")
    # the drive away, and back
    songs.parents[1].rename(tmp_path / "away")
    says = press_and_read("Moth Parade", "Install", "Your Songs folder")
    assert says[1].startswith(f"Your Songs folder {songs} is not there: is its drive connected?")
    assert says[2] == ["Try again"]
    marked("Moth Parade", "")
    page.look("Glass Harbour")
    b.wait("document.getElementById('ch-again').checkVisibility()")
    assert b.text("#ch-where").startswith(f"Your Songs folder {songs} is not there") and not b.shown("#install")
    assert b.shown("#ch-change") and not b.shown("#ch-form")
    b.click("#ch-change")   # the box for another folder: Try again, which the line names, is still there
    b.wait("document.getElementById('ch-form').checkVisibility()")
    assert "press Try again" in b.text("#ch-where") and b.shown("#ch-again")
    b.click("#ch-again")
    b.wait("document.getElementById('ch-still').checkVisibility()")
    (tmp_path / "away").rename(songs.parents[1])
    b.click("#ch-again")
    b.wait("document.getElementById('install').checkVisibility()")
    assert not b.shown("#ch-still") and not b.shown("#ch-again")
    assert press_and_read("Moth Parade", "Try again", "It is in Clone Hero already")[2] == []
    # deleted in Windows
    shutil.rmtree(glass)
    marked("Glass Harbour", "")
    assert install()[0].startswith(f"Installed into {glass}.")
    marked("Glass Harbour", "\u00a0· In Clone Hero")


def test_a_song_dropped_while_chart_it_is_sent_is_not_lost(page):
    """A song dropped as he presses Chart it, whose upload ends while the song is being added, while the list is read
    after that, or while the chart is asked for: it is on the form each time, and the first song charts."""
    b = page.open()
    for method, path, first, dropped in (("POST", "/api/jobs", "Glass Harbour", "Moth Parade"),
                                         ("GET", "/api/queue", "Tin Lanterns", "Slow Comet"),
                                         ("GET", "/api/jobs/current", "Paper Tides", "Moth Parade")):
        b.drag([page.song(first)])
        b.wait("adding() && !state.up")
        page.hold(method, path)
        b.click("#chart-top")
        b.wait("held.length > 0")
        b.drag([page.song(dropped)])
        b.wait(f"state.uploads.some((u) => u.name.includes({json.dumps(dropped)})) && !state.up")
        page.let_go()
        b.wait("state.running")
        assert b.js(SCREENS) == ["options-screen"], path
        assert b.js("state.uploads.map((u) => u.tags.name)") == [dropped], path
        assert page.entry(first)["state"] == "charting"
        page.end(first)
        page.ended(first)
        b.wait("!state.running")
        b.click("#other-song")


def test_a_song_dropped_while_songs_join_a_paused_list_is_not_lost(page):
    """The same with the list paused, where Chart it goes to the start screen: the form with the new song stays."""
    b = page.open()
    page.chart("Glass Harbour", "Moth Parade")
    b.click("#pause")
    page.end("Glass Harbour")
    b.wait("!state.running && !document.getElementById('queue-paused').hidden")
    b.drag([page.song("Tin Lanterns")])
    b.wait("adding() && !state.up")
    page.hold("GET", "/api/queue")
    b.click("#chart-top")
    b.wait("held.length > 0 && !state.uploads.length")
    b.drag([page.song("Slow Comet")])
    b.wait("state.uploads.length === 1 && !state.up")
    page.let_go()
    assert b.js(SCREENS) == ["options-screen"]
    assert b.js("state.uploads.map((u) => u.tags.name)") == ["Slow Comet"]
    assert page.entry("Tin Lanterns")["state"] == "waiting"


def test_another_version_does_not_load_the_page_over_what_he_does(page, monkeypatch):
    """songcharter of another version answers: the page waits with loading itself again while a spot is half typed on
    the Done screen (the cursor in it or not), while he listens, while a song uploads, while lyrics are pasted or the
    Songs folder typed, while "Chart it differently" waits for a song file, and while he types in Your charts; then
    it does."""
    b = page.open()
    page.chart("Glass Harbour")
    page.end("Glass Harbour")
    b.wait("!document.getElementById('results').hidden && !state.running && state.charts.length === 1")
    b.wait("document.getElementById('ch-form').checkVisibility()")
    b.js("window.first = true")
    monkeypatch.setattr(S, "__version__", "999.0.0")

    def stays(what):
        b.js("poll()")
        time.sleep(0.2)
        assert b.js("window.first") is True and b.js("state.serves") != "999.0.0", what

    b.js("state.polling = true")   # the page's own reads wait: these are the test's

    def read(what):
        b.js("state.polling = false")
        stays(what)
        b.js("state.polling = true")

    spot(b, "#played")
    read("the cursor in a spot")
    b.js("document.activeElement.blur()")
    read("a spot typed")
    b.click("#played .spot-reasons input")
    b.js("void ([...document.querySelectorAll('#played button')].find((x) => x.innerText === 'Mark it').id = 'mark')")
    b.click("#mark")
    b.wait("document.querySelector('#played .spots li')")
    assert b.js("state.drafts.size") == 0
    b.js("document.activeElement.blur()")
    b.click("#listen")
    b.wait(f"{PLAYING} === 1")
    read("the sound")
    b.js("stopListening()")
    b.click("#ch-form input")
    b.type("C:")
    b.js("document.activeElement.blur()")
    read("the Songs folder")
    b.js("renderCloneHero(false)")
    b.js("""void document.querySelector("#played .chart-again").append(Object.assign(document.createElement("textarea"),
         { value: "made-up words" }))""")
    read("the lyrics")
    b.js("document.querySelector('#played .chart-again').replaceChildren()")
    b.js("askForFile('x', { name: 'Glass Harbour?' })")
    read("the song file asked for")
    b.js("endAgain()")
    b.click("#charts-list .feedback summary")
    b.wait("document.querySelector('#charts-list .spot-at')")
    b.click("#charts-list .spot-at")
    read("a field of Your charts")
    b.js("document.activeElement.blur()")
    asked, go, real = threading.Event(), threading.Event(), S.Handler._upload

    def slow(handler):
        asked.set()
        go.wait(20)
        return real(handler)

    monkeypatch.setattr(S.Handler, "_upload", slow)
    b.drag([page.song("Moth Parade")])
    assert asked.wait(10)
    read("an upload")
    go.set()
    b.wait("adding() && !state.up")
    read("the form")
    b.click("#other-song")
    b.js("state.polling = false")
    b.js("void poll()")
    b.wait("window.first === undefined && state.status !== null")


def test_a_song_that_ends_during_an_upload_brings_no_screen(page, monkeypatch):
    """The song he follows ends while the next one's file uploads: no Done screen comes between the two, a line says
    it is ready."""
    b = page.open()
    page.chart("Glass Harbour")
    go, real = threading.Event(), S.Handler._upload
    monkeypatch.setattr(S.Handler, "_upload", lambda handler: (go.wait(20), real(handler))[1])
    b.drag([page.song("Moth Parade")])
    b.wait("state.up")
    page.end("Glass Harbour")
    b.wait("!state.running")
    screens, line = b.js(SCREENS), b.text("#ready-text")
    go.set()
    assert screens == ["progress-screen"] and line == "Glass Harbour? is ready:"
    b.wait("adding() && !state.up")


def test_a_drop_elsewhere_is_not_the_song_file_asked_for(page):
    """"Chart it differently" asked for a song's file, and he went back to the chart: a song dropped there is a new
    song, for the form. A folder the browser cannot read is refused in words."""
    b = page.open()
    page.chart("Glass Harbour")
    b.js("askForFile('x', { name: 'Slow Comet?' })")
    assert b.shown("#again-drop")
    b.click("#back")
    b.drag([page.song("Moth Parade")])
    b.wait("adding() && !state.up")
    assert b.js("state.again === null") and b.js("state.uploads.map((u) => u.tags.name)") == ["Moth Parade"]
    b.js("""takeDrop({ files: [new File([], "Shut")], items: [{ kind: "file", webkitGetAsEntry: () => ({ name: "Shut",
      isDirectory: true, createReader: () => ({ readEntries: (ok, no) => no(new Error("no")) }) }) }] })""")
    assert b.text("#note-text").startswith("Your browser could not read that folder")


def test_try_again_on_the_done_screen(page):
    """A song that did not finish: its Done screen has what to do, the engine's lines in a fold, Try again, and after a
    failure of the GPU's Try again on the CPU. Pressed, the same song charts in the row it had, with its options, and
    he follows it; a second failure offers it again, no CPU any more. A cancelled song: Chart it again. A chart that is
    ready offers neither."""
    b = page.open()
    b.drag([page.song("Glass Harbour")])
    b.wait("adding() && !state.up")
    b.js("document.querySelector('#options').elements.title.value = ''")
    b.click("#options input[name=title]")
    b.type("Glass Harbour")
    page.end("Glass Harbour", "gpu")
    b.click("#chart-top")
    b.wait("document.getElementById('done-title').innerText === 'It did not finish'")
    b.wait("!document.getElementById('retry-row').hidden")
    buttons = "[...document.querySelectorAll('#retry-row button')].map((x) => x.innerText)"
    assert b.js(buttons) == ["Try again", "Try again on the CPU (slower)"]
    assert "engine line one" not in b.text("#done-text") and b.text("#done-text").endswith("set Device to CPU.")
    assert b.shown("#summary-box") and b.text("#summary-title") == "What the engine said" and not b.shown("#summary")
    first = page.app.jobs.current
    page.not_ended("Glass Harbour")
    b.js("window.posts = 0, void (() => { const real = window.fetch; window.fetch = (p, i) => { "
         "if (String(p).endsWith('/retry')) posts += 1; return real(p, i); }; })()")
    b.js("void (() => { const x = document.querySelector('#retry-row .retry-cpu'); x.click(); x.click(); })()")
    page.charting()
    b.wait("state.job.job !== " + json.dumps(first.id))
    again = page.app.jobs.current
    assert b.js("posts") == 1 and len(page.app.queue.entries) == 1 and b.js(SCREENS) == ["progress-screen"]
    assert again.options.as_dict() == {**first.options.as_dict(), "device": "cpu"}
    page.end("Glass Harbour", "gpu")
    b.wait("document.getElementById('done-title').innerText === 'It did not finish' && state.shown === state.job.job && "
           "!document.getElementById('retry-row').hidden")
    assert b.js(buttons) == ["Try again"]   # it failed on the CPU too
    page.not_ended("Glass Harbour")
    b.click("#retry-row .retry")
    page.charting()
    b.click("#cancel")
    b.wait("document.getElementById('done-title').innerText === 'Cancelled' && !document.getElementById('retry-row').hidden")
    assert b.js(buttons) == ["Chart it again"]
    page.end("Glass Harbour")
    b.click("#retry-row .retry")
    b.wait("document.getElementById('done-title').innerText === 'Ready'")
    assert not b.shown("#retry-row") and len(page.app.queue.entries) == 1
    page.ended("Glass Harbour")   # its process exits a little after its result


def test_try_again_in_the_list(page):
    """In Your songs: a song that failed while others wait goes back to waiting in its place on Try again, once for a
    double click, and is charted before the songs under it. One that had lyrics asks for them first; what he pastes
    stays, with the focus, while a song ends. One whose file songcharter no longer has asks for the file."""
    b = page.open()
    page.end("Glass Harbour", "stop")
    page.chart("Glass Harbour", "Moth Parade", "Tin Lanterns")
    page.ended("Glass Harbour", "not_finished")
    page.not_ended("Glass Harbour")
    b.wait("entries()[0].state === 'not_finished' && entries()[1].state === 'charting'")
    # a double click, its second press on the button the row has by then
    b.js("""(async () => {
      const press = (label) => { const x = [...document.querySelectorAll("#queue-list li:first-child button")]
        .find((b) => b.innerText === label); if (x) x.click(); return !!x; };
      if (!press("Try again") || !press("Try again")) throw new Error("no Try again");
      while (!press("Remove")) await new Promise((ok) => setTimeout(ok, 5)); })()""")
    time.sleep(0.3)
    assert [e["state"] for e in page.app.queue.snapshot()["entries"]] == ["waiting", "charting", "waiting"]
    page.end("Moth Parade", "stop")   # the second in a row: the list pauses
    b.wait("state.queue.paused === 'failures' && !state.running")
    b.click("#carry-on")
    b.wait("state.running && state.job.upload.name.includes('Glass')")
    # its lyrics: the server's entry says it had some, as a chart that started at once with them would
    with page.app.queue._lock:
        page.app.queue._find(page.entry("Moth Parade")["id"])["lyrics"] = True
    b.wait("entries().some((e) => e.name.includes('Moth') && e.lyrics)")
    page.press("Moth Parade", "Try again")
    b.wait("document.activeElement.tagName === 'TEXTAREA'")
    assert "paste them again once nothing is charting" in b.text("#queue-list .chart-again")
    b.type("zorp quiv")
    page.end("Glass Harbour")
    page.end("Tin Lanterns")
    page.ended("Tin Lanterns")
    b.wait("entries().every((e) => e.state !== 'charting') && !state.running")
    assert b.js("[document.activeElement.tagName, document.activeElement.value]") == ["TEXTAREA", "zorp quiv"]
    shutil.rmtree(S.uploads_folder(page.home) / page.app.queue._find(page.entry("Moth Parade")["id"])["upload"]["id"])
    page.press("Moth Parade", "Chart it")
    b.wait("!document.getElementById('again-drop').hidden")
    assert "drop its song file again" in b.text("#again-drop-text") and on_top(b, "drop-title")
    b.drag([page.song("Slow Comet")])
    b.wait("document.getElementById('drop-error').innerText.startsWith('That is not the song file of')")
    page.not_ended("Moth Parade")
    b.drag([page.song("Moth Parade")])
    page.charting()
    assert page.app.jobs.current.options.lyrics == "zorp quiv" and not b.shown("#again-drop")
    page.end("Moth Parade")
    b.wait("document.getElementById('done-title').innerText === 'Ready'")
    page.ended("Moth Parade")
    assert [e["state"] for e in page.app.queue.snapshot()["entries"]] == ["ready"] * 3


def test_try_again_without_its_file_leaves_the_form_he_is_filling(page, monkeypatch):
    """Try again on a song whose file has gone, while the form for another is open: the form stays, with the title he
    typed, and the row says what to do first. So does an upload under way: its song is not taken for the one that has
    gone. Once that song is in the list, Try again asks for the file. (Before, the drop screen took the form's place,
    and nothing brought it back.)"""
    b = page.open()
    page.end("Glass Harbour", "stop")
    page.chart("Glass Harbour")
    page.ended("Glass Harbour", "not_finished")
    shutil.rmtree(S.uploads_folder(page.home) / page.app.queue._find(page.entry("Glass Harbour")["id"])["upload"]["id"])
    b.wait("document.getElementById('done-title').innerText === 'It did not finish'")
    go, real = threading.Event(), S.Handler._upload
    monkeypatch.setattr(S.Handler, "_upload", lambda self: (go.wait(30), real(self))[1])
    b.drag([page.song("Moth Parade")])
    b.wait("state.up")
    said = "[...document.querySelectorAll('#queue-list .queue-msg')].map((x) => x.innerText).join('')"
    page.press("Glass Harbour", "Try again")
    b.wait(f"{said}.includes('will ask you for it')")
    go.set()
    b.wait("adding() && !state.up")
    b.js("document.querySelector('#options').elements.title.value = ''")
    b.click("#options input[name=title]")
    b.type("My Typed Title")
    b.js("document.querySelectorAll('#queue-list .queue-msg').forEach((x) => { x.innerText = ''; })")
    page.press("Glass Harbour", "Try again")
    b.wait(f"{said}.includes('will ask you for it')")
    assert b.js(said) == ("songcharter no longer has the song file of The Placeholders - Glass Harbour.wav and will ask "
                          "you for it. First chart the song you are adding, then press Try again on this one.")
    assert b.js(SCREENS) == ["options-screen"] and b.js("adding()") and b.js("state.again === null")
    assert b.js("document.querySelector('#options').elements.title.value") == "My Typed Title"
    b.click("#chart-top")
    page.charting()
    assert page.app.jobs.current.options.metadata["title"] == "My Typed Title"
    b.js("document.getElementById('queue-earlier').open = true")   # a new evening: its row is folded with the last one's
    page.press("Glass Harbour", "Try again")
    b.wait("!document.getElementById('again-drop').hidden")
    assert b.js(SCREENS) == ["drop-screen"]


def test_the_keyboard_reaches_the_file_choosers(page):
    """The drop zone is no stop of its own: Tab goes to the file input itself, named by its button, which shows the
    focus; every chooser is one; and the page has one live region."""
    b = page.open()
    b.js("document.getElementById('drop-title').focus()")
    b.key("Tab", 9)
    assert b.js("document.activeElement.id") == "file"
    assert b.js("getComputedStyle(document.querySelector('#drop label')).outlineStyle") == "solid"
    assert b.js("document.activeElement.labels[0].innerText") == "Choose files"
    assert b.js("[...document.querySelectorAll('input[type=file]')].every((i) => !i.hidden && i.labels.length === 1)")
    assert b.js("document.querySelectorAll('[aria-live], [role=status], [role=alert]').length") == 1


# ------------------------------------------------------------------------------------------------ the colours

def _colours(css: str, dark: bool) -> dict[str, str]:
    light, dark_css = re.findall(r":root \{(.*?)\}", css, re.S)
    found = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", light))
    if dark:
        found.update(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", dark_css))
    return found


def _contrast(a: str, b: str) -> float:
    def light(c):
        parts = [int(c[k:k + 2], 16) / 255 for k in (1, 3, 5)]
        return sum(w * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
                   for w, x in zip((0.2126, 0.7152, 0.0722), parts, strict=True))

    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_every_text_colour_reads_on_what_is_under_it(dark):
    """At least 4.5 to 1 (WCAG AA) in both schemes for each pair the page uses; and no colour of its own beside the
    scheme's anywhere a text is coloured."""
    css = S.static_files()["app.css"].decode("utf-8")
    c = _colours(css, dark)
    pairs = [(text, under) for text in ("ink", "muted", "accent", "ok", "warn", "bad") for under in ("paper", "page")]
    pairs += [("on-accent", "accent"), ("warn", "warn-bg"), ("ink", "warn-bg"), ("accent", "warn-bg")]
    low = {p: round(_contrast(c[p[0]], c[p[1]]), 2) for p in pairs if _contrast(c[p[0]], c[p[1]]) < 4.5}
    assert low == {}
    assert _contrast("#000000", "#ffffff") == pytest.approx(21) and _contrast("#777777", "#ffffff") < 4.5
    assert re.findall(r"[^-]color:(?!\s*var\(--)[^;]*;", css) == []


def test_the_page_and_the_server_agree_on_what_a_song_file_is():
    js = S.static_files()["app.js"].decode("utf-8")
    html = S.static_files()["index.html"].decode("utf-8")
    songs = tuple(json.loads(re.search(r"const SONGS = (\[.*?\]);", js, re.S)[1]))
    images = tuple(json.loads(re.search(r"const IMAGES = (\[.*?\]);", js, re.S)[1]))
    assert songs == S.AUDIO and sorted(images) == sorted(S.ART.EXTENSIONS)
    assert html.count(f'accept="{",".join(S.AUDIO)}"') == 2 and html.count(f'accept="{",".join(images)}"') == 2
