"""The page in a real browser (headless Chrome, tests/chrome.py) against the real server: it keeps what he is looking
at while songs end and start, takes a drop on any screen, and brings the right screen to the top. The charts are a
stand-in program's (CHART: the real event stream and folder shapes, no engine), which ends a song when the test says
so; everything else is the server's own, the Listen renders too. Made-up names only."""
import json
import math
import os
import re
import struct
import subprocess
import sys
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
from songcharter.ui import jobs as J
from songcharter.ui import server as S

DOCTOR = {"device": {"chosen": "cuda", "reason": None}, "gpu": {"name": "Made-Up GPU", "vram_mb": 12288},
          "guitar_device": "cuda", "guitar_reason": None, "notes": [], "ok": True,
          "cpu": {"logical": 4, "threads_default": 3}, "problems": [], "components": {}}
# argv: the control folder, the song file, the chart's folder, the work folder. <control>/<title>.end holds how that
# song ends ("ok", "fail", "stop"): the chart waits for the file, but for "ok" when <control>/run is there
CHART = r'''
import json, shutil, sys, time
from pathlib import Path
control, song, out, work = map(Path, sys.argv[1:5])
artist, _, title = out.name.partition(" - ")

def ev(**e):
    sys.stderr.write("@@songcharter " + json.dumps(e) + "\n")
    sys.stderr.flush()

ev(event="plan", stages=["decode", "guitar", "assemble", "preview"])
for k, stage in enumerate(("decode", "guitar"), 1):
    ev(event="stage_start", stage=stage, index=k, count=4, detail=song.name)
    if stage == "guitar":
        ev(event="take", index=1, count=1, seed=1, pids=[])
        end = control / (title + ".end")
        while not end.exists() and not (control / "run").exists():
            time.sleep(0.02)
        how = end.read_text() if end.exists() else "ok"
    ev(event="stage_end", stage=stage, seconds=1.0, cached=False, detail="done")
if how == "stop":
    ev(event="error", exit=2, message="The guitar's GPU run failed. Close programs that use the GPU and chart it again.")
    sys.exit(2)
ok = how == "ok"
if not ok:
    out = out.with_name(out.name + ".failed")
shutil.copytree(control / "Song", out, dirs_exist_ok=True)
(out / "song.ini").write_text(f"[song]\nname = {title}?\nartist = {artist}\ncharter = songcharter\n", encoding="utf-8")
few = ["drums: no Medium level, none of the part's notes fit it", "drums: no Easy level, none of the part's notes fit it"]
(out / "report.json").write_text(json.dumps({"gate": {"ok": ok}, "audio_files": ["song.ogg"], "warnings": few,
    "tracks": {"guitar": {"expert": {"onsets": 40}}}, "config": {"parts": [{"instrument": "guitar"}]}}))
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
            work = self.cache / "work" / f"song-{Path(out).parent.name}"
            work.mkdir(parents=True, exist_ok=True)
            J.cache.mark(work, Path(song), Path(out).parent.name, None)
            return [sys.executable, str(script), str(self.control), str(song), str(out), str(work)]

        self.jobs = lambda: J.Jobs(self.home, command=command, env={**os.environ, "PYTHONPATH": str(root)})
        self.serve()

    def serve(self):
        """The server, on the port it had before when it starts again."""
        self.app = S.App(self.home, jobs=self.jobs(), log=S.Log(None, console=lambda t: None), report=lambda: DOCTOR,
                         cache_root=self.cache)
        self.servers = S.bind(self.app, [self.port])
        self.port = self.servers[0].server_address[1]

    def stop(self):
        self.app.jobs.shutdown()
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
        (self.control / f"{name}.end").write_text(how)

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
        self.b.wait("!document.getElementById('progress-screen').hidden && state.running")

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
    import threading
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
    import threading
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
    b.wait("state.running")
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
