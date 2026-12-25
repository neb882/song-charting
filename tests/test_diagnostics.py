"""songcharter.diagnostics and `songcharter diagnostics`: the bundle holds the settings, the newest logs and the newest
work folders' reports, and never audio (by name or by its first bytes), a chart, a picture, a stem or a file over
5 MB; nor a word of lyrics a person pasted. packaging/ci/check_no_audio.py passes on it unpacked."""
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from songcharter import cache, cli
from songcharter import diagnostics as D
from songcharter.pipeline import Options, chart

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "packaging" / "ci" / "check_no_audio.py"
WAV_HEAD = b"RIFF\x24\x00\x00\x00WAVEfmt "
DOCUMENTS = {"registry": "%USERPROFILE%\\Documents", "windows": "C:\\Users\\J\u251c\u2562rg\\Documents",   # mojibake
             "linux": None}


def check_no_audio():
    spec = importlib.util.spec_from_file_location("check_no_audio", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path: Path, data: bytes | str, age: float = 0.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    if age:
        t = time.time() - age
        os.utime(path, (t, t))
    return path


def work_folder(root: Path, name: str, used: float, built: Path) -> Path:
    """A work folder as a chart leaves it: the reports, and the audio, stems and previews never to be bundled."""
    w = root / "work" / f"{name}-{'0' * 16}"
    write(w / cache.MARKER, json.dumps({"songcharter": "0.1.0", "used": used, "input": "/x/song.mp3"}))
    write(w / "pipeline.json", json.dumps({"assemble": {"folder": str(built), "ok": True},
                                           "preview": {"ok": True, "flags": ["guitar: gap 0:12.0-0:16.0 (2 measures)"],
                                                       "flags_by_kind": {"gap": 1}, "remarks": [],
                                                       "traceback": "not this"},
                                           "fallbacks": [{"stage": "separate", "to": "cpu"}]}))
    write(w / "assemble.json", json.dumps({"output": str(built)}))
    write(w / "decode.wav", WAV_HEAD + b"\0" * 64)
    write(w / "stems" / "abc" / "vocals.wav", WAV_HEAD + b"\0" * 64)
    write(w / "preview" / "overview.png", b"\x89PNG\r\n\x1a\n")
    write(w / "art" / "album.jpg", b"\xff\xd8\xff\xe0 a person's picture")   # M4-11's pictures
    write(w / "art" / "background.jpg", b"\xff\xd8\xff\xe0 a person's photo")
    write(built / "album.jpg", b"\xff\xd8\xff\xe0 a person's picture")
    write(built / "background.jpg", b"\xff\xd8\xff\xe0 a person's photo")
    write(built / "report.json", json.dumps({"gate": {"ok": True}, "name": name}))
    write(built / "notes.chart", '[Events]\r\n{\r\n  0 = E "lyric zorp"\r\n}\r\n')
    write(built / "song.ogg", b"OggS" + b"\0" * 64)
    return w


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home inside the user's (a made-up Linux home: written ~ in the zip) and a cache outside it, with everything
    the bundle may and may not take."""
    monkeypatch.setenv("HOME", str(tmp_path / "users" / "madeup"))
    h = tmp_path / "users" / "madeup" / ".songcharter"
    write(h / "doctor.json", json.dumps({"ok": True, "wsl": {"documents": DOCUMENTS}}))
    write(h / "runtime" / "runtime.json", json.dumps({"lane": "cpu"}))
    write(h / "ui.json", json.dumps({"clone_hero_songs": "/mnt/c/Songs"}))
    write(h / "logs" / "renamed.log", WAV_HEAD + b"\0" * 64, age=50)         # a WAV with a log's name: the newest
    write(h / "logs" / "big.log", b"x" * (6 * 10 ** 6), age=60)              # 6 MB
    for i in range(9):                                        # job-00 is the third newest, job-08 the 11th
        write(h / "logs" / f"job-{i:02d}.log", f"log {i}\n", age=100 + i * 10)
    write(h / "logs" / "oldest.log", "too old\n", age=10_000)                # the 12th
    write(h / "logs" / "shot.png", b"\x89PNG\r\n\x1a\n")
    write(h / "logs" / "song.ogg", b"OggS")
    write(h / "uploads" / ("0" * 16) / "song.wav", WAV_HEAD)
    write(h / "uploads" / ("1" * 16) / "cover.png", b"\x89PNG\r\n\x1a\n a person's picture")
    root = tmp_path / "cache"
    for i in range(6):                                        # w5 is the newest; w0 is the sixth, left out
        work_folder(root, f"w{i}", 1_000 + i, h / "library" / str(i) / f"Song {i}")
    return h, root


def bundle(h, root, tmp_path, **kw) -> zipfile.ZipFile:
    kw.setdefault("report", lambda: {"ok": True, "now": True})
    kw.setdefault("clonehero_info", lambda home: {"folder": "/mnt/c/Songs", "windows_path": "C:\\Songs",
                                                  "source": "saved", "under_onedrive": False, "guess": None})
    out = D.bundle(h, tmp_path / "out" / "d.zip", cache_root=root, **kw)
    assert out == tmp_path / "out" / "d.zip" and [p.name for p in out.parent.iterdir()] == ["d.zip"]
    return zipfile.ZipFile(out)


def test_the_bundle_holds_the_reports_and_never_audio(home, tmp_path):
    h, root = home
    z = bundle(h, root, tmp_path)
    names = sorted(z.namelist())
    logs = sorted(f"logs/job-{i:02d}.log" for i in range(8))   # with renamed.log and big.log, the newest 10
    works = [f"work/w{i}-{'0' * 16}/{f}" for i in range(1, 6)
             for f in ("assemble.json", "pipeline.json", "preview.json", "report.json", cache.MARKER)]
    assert names == sorted(["MANIFEST.txt", "clonehero.json", "doctor-now.json", "doctor.json", "runtime/runtime.json",
                            "ui.json", *logs, *works])
    for name in names:
        data = z.read(name)
        assert len(data) <= D.MAX_BYTES and not data.startswith((b"RIFF", b"OggS", b"\x89PNG", b"\xff\xd8\xff"))
        assert b"lyric" not in data and b"a person's" not in data, name   # no chart, no picture
    assert json.loads(z.read("doctor-now.json")) == {"ok": True, "now": True}
    ch = json.loads(z.read("clonehero.json"))
    assert ch == {"folder": "/mnt/c/Songs", "windows_path": "C:\\Songs", "source": "saved", "under_onedrive": False,
                  "documents": DOCUMENTS | {"windows": "C:\\Users\\<user>\\Documents"}}   # the profile's name: out
    assert json.loads(z.read(f"work/w5-{'0' * 16}/preview.json")) == {
        "ok": True, "flags": ["guitar: gap 0:12.0-0:16.0 (2 measures)"], "flags_by_kind": {"gap": 1}, "remarks": []}
    assert json.loads(z.read(f"work/w5-{'0' * 16}/report.json"))["name"] == "w5"
    manifest = z.read("MANIFEST.txt").decode("utf-8")
    assert "home: ~/.songcharter\n" in manifest and f"cache: {root}\n" in manifest   # the cache outside the home
    assert "~/.songcharter/logs/renamed.log: audio: it starts with a RIFF header (WAV)" in manifest
    assert "~/.songcharter/logs/big.log: 6000000 bytes, over 5000000" in manifest
    assert str(h) not in manifest and D.NAMES_LINE in manifest
    listed = manifest.split("\nNever in this file")[0]
    for never in ("job-08.log", "oldest.log", "shot.png", "song.ogg", "w0-", "uploads", "notes.chart", "stems",
                  "album.jpg", "background.jpg", "cover.png"):
        assert never not in listed, never   # never picked, so never even looked at
    # check_no_audio.py on it, unpacked and as the zip it is
    unpacked = tmp_path / "unpacked"
    z.extractall(unpacked)
    for target in (unpacked, tmp_path / "out" / "d.zip"):
        run = subprocess.run([sys.executable, str(CHECK), str(target)], capture_output=True, text=True)
        assert run.returncode == 0, run.stdout + run.stderr


def test_never_by_name_size_or_first_bytes():
    for name in ("a.WAV", "b.ogg", "c.flac", "d.mp3", "e.m4a", "f.opus", "g.aac", "h.wma", "i.aif", "j.aiff",
                 "notes.chart", "Notes.Chart", "x.chart", "y.mid", "overview.png", "album.jpg", "background.JPEG",
                 "cover.webp", "Album.PNG"):
        assert D.refused(name) is not None, name
    assert D.refused("album.jpg") == "a picture (JPEG)" and D.refused("c.webp") == "a picture (WebP)"
    # a picture by its first bytes, whatever its name (a WebP is RIFF: refused as audio's header)
    assert D.refused("album.json", b"\xff\xd8\xff\xe0\x00\x10JFIF") == "a picture: it starts with a JPEG header"
    assert D.refused("x.log", b"\x89PNG\r\n\x1a\n") == "a picture: it starts with a PNG header"
    assert D.refused("x.txt", b"RIFF\0\0\0\0WEBPVP8 ") is not None
    assert D.refused("x.log", size=D.MAX_BYTES + 1) and D.refused("x.log", size=D.MAX_BYTES) is None
    for head in (WAV_HEAD, b"OggS", b"ID3\x04", b"fLaC", b"\x1a\x45\xdf\xa3", b"FORM\0\0\0\0AIFF",
                 b"\0\0\0\x20ftypM4A ", b"\xff\xfb\x90", b"\xff\xfe{\0"):
        assert D.refused("x.json", head) is not None, head
    assert D.refused("x.json", b'{"ok": true}') is None and D.refused("x.log", b"") is None


def test_the_audio_test_is_check_no_audios():
    ci = check_no_audio()
    assert D.AUDIO_EXTENSIONS == ci.AUDIO_EXTENSIONS and D.MAGIC == ci.MAGIC
    for head in (WAV_HEAD, b"OggS", b"FORM\0\0\0\0AIFC", b"\0\0\0\x18ftypisom", b"\xff\xf1", b"\xff\xfe", b"{}",
                 b"\xff\x00", b"PK\x03\x04"):
        assert (D.magic_reason(head) is None) == (ci.magic_reason(head) is None), head


def test_a_failing_report_and_an_empty_home(tmp_path):
    z = bundle(tmp_path / "nothing", tmp_path / "no-cache", tmp_path, report=lambda: 1 / 0,
               clonehero_info=lambda home: {"folder": None})
    assert sorted(z.namelist()) == ["MANIFEST.txt", "clonehero.json", "doctor-now.json"]
    assert json.loads(z.read("doctor-now.json")) == {"error": "ZeroDivisionError: division by zero"}
    assert json.loads(z.read("clonehero.json")) == {"folder": None, "documents": None}
    assert "left out (why):\n  nothing" in z.read("MANIFEST.txt").decode()


def test_songcharter_diagnostics(home, tmp_path, monkeypatch, capsys):
    h, root = home
    monkeypatch.setenv("SONGCHARTER_HOME", str(h))
    monkeypatch.setenv("SONGCHARTER_CACHE", str(root))
    monkeypatch.setattr(D, "_quick_report", lambda: {"ok": True, "quick": True})
    from songcharter import wsl
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    out = tmp_path / "d" / "bundle.zip"
    assert cli.main(["diagnostics", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert f"diagnostics: {out}" in printed and "no audio" in printed and "in Windows" not in printed
    with zipfile.ZipFile(out) as z:
        assert json.loads(z.read("doctor-now.json")) == {"ok": True, "quick": True}
        assert f"work/w5-{'0' * 16}/pipeline.json" in z.namelist()
    # in WSL it also prints the Windows path
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "distro", lambda: "Ubuntu")
    monkeypatch.setattr(wsl, "onedrive_roots", lambda: [])
    monkeypatch.setattr(wsl, "shell_folder", lambda name: None)
    assert cli.main(["diagnostics", "--out", str(out)]) == 0
    assert "in Windows: \\\\wsl.localhost\\Ubuntu" + str(out).replace("/", "\\") in capsys.readouterr().out
    # a place it cannot write: exit 2, one line
    (tmp_path / "file").write_text("x")
    assert cli.main(["diagnostics", "--out", str(tmp_path / "file" / "d.zip")]) == 2
    assert capsys.readouterr().err.startswith("songcharter: error: cannot write")


# ------------------------------------------------------------------------------------------------ the user's name

def test_no_file_in_the_zip_names_the_user(tmp_path, monkeypatch):
    """v0.5.0's gate: the zip the friend sends named him in its paths. Each spelling of his folders in a log, a
    pipeline.json (JSON with its \\u escapes, and a repr inside it), a report.json (JSON with non-ASCII as it is),
    clonehero.json (made here) and the manifest: no made-up name is left in any file, every JSON file loads, each path
    is still there with ~ or <user>, Windows' own Public folder stays, the cache outside the home stays as it is, and
    the manifest says so (breaks: no scrub of a copied file, of the JSON made here or of the manifest; any one
    spelling's pattern; JSON's \\u escapes; doubled backslashes)."""
    linux_home = tmp_path / "users" / "madeup"
    monkeypatch.setenv("HOME", str(linux_home))
    h, root = linux_home / ".songcharter", tmp_path / "cache"
    spelled = {   # each spelling of his folders: as it is written in the zip
        f"{linux_home}/Music/Fixture Band - Song.flac": "~/Music/Fixture Band - Song.flac",
        "C:\\Users\\Made Up\\Documents\\Clone Hero\\Songs": "C:\\Users\\<user>\\Documents\\Clone Hero\\Songs",
        "c:\\users\\madeup\\AppData\\Local": "c:\\users\\<user>\\AppData\\Local",
        "C:/Users/M\u00e0deup/Downloads/Fixture Band - Song.mp3": "C:/Users/<user>/Downloads/Fixture Band - Song.mp3",
        "/mnt/c/Users/Made Up/Music/Fixture Band - Song.mp3": "/mnt/c/Users/<user>/Music/Fixture Band - Song.mp3",
        "\\\\wsl.localhost\\Fixture\\home\\madeup\\.sc": "\\\\wsl.localhost\\Fixture\\home\\<user>\\.sc",
        "\\\\wsl$\\Fixture\\home\\M\u00e0deup\\charts": "\\\\wsl$\\Fixture\\home\\<user>\\charts",
        "C:\\Users\\Public\\Documents": "C:\\Users\\Public\\Documents"}   # Windows' own folder: no name in it
    built = h / "library" / "0" / "Fixture Band - Song"
    w = work_folder(root, "w0", 1_000, built)
    write(h / "logs" / "ui.log", "".join(f"songcharter ui: {p}\n" for p in spelled))
    write(w / "pipeline.json", json.dumps({"assemble": {"folder": str(built), "ok": True}, "inputs": list(spelled),
                                           "error": f"OSError: {list(spelled)!r}"}))   # \u escapes; a repr in JSON
    write(built / "report.json", json.dumps({"name": "w0", "paths": list(spelled)}, ensure_ascii=False))
    z = bundle(h, root, tmp_path, clonehero_info=lambda home: {
        "folder": "/mnt/c/Users/madeup/Documents/Clone Hero/Songs",
        "windows_path": "C:\\Users\\madeup\\Documents\\Clone Hero\\Songs"})
    for name in z.namelist():
        text = z.read(name).decode("utf-8")
        for who in ("madeup", "Made Up", "M\u00e0deup", "M\\u00e0deup"):
            assert who not in text, (name, who)
        if name.endswith(".json"):
            json.loads(text)
    log = z.read("logs/ui.log").decode("utf-8")
    assert log == "".join(f"songcharter ui: {p}\n" for p in spelled.values())
    pipeline = json.loads(z.read(f"work/{w.name}/pipeline.json"))
    assert pipeline["inputs"] == list(spelled.values()) and pipeline["error"] == f"OSError: {list(spelled.values())!r}"
    assert pipeline["assemble"]["folder"] == "~/.songcharter/library/0/Fixture Band - Song"
    assert json.loads(z.read(f"work/{w.name}/report.json"))["paths"] == list(spelled.values())
    assert json.loads(z.read("clonehero.json"))["windows_path"] == "C:\\Users\\<user>\\Documents\\Clone Hero\\Songs"
    manifest = z.read("MANIFEST.txt").decode("utf-8")
    assert "home: ~/.songcharter\n" in manifest and f"cache: {root}\n" in manifest
    assert f"  logs/ui.log  {len(log.encode())}  ~/.songcharter/logs/ui.log\n" in manifest
    assert D.NAMES_LINE in manifest.splitlines()


def bash_q(*words: str, locale: str) -> str:
    """The words as bash's own `printf %q ` writes them (packaging/linux/install.sh's record(), whose command `script`
    puts on an install log's first line): in the C locale a name that is not ASCII is $'...' with its bytes in octal."""
    return subprocess.run(["bash", "-c", "printf '%q ' \"$@\"", "_", *words], capture_output=True, check=True,
                          env={**os.environ, "LC_ALL": locale}).stdout.decode("utf-8")


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
def test_a_shell_quoted_path_names_nobody_either(tmp_path, monkeypatch, locale):
    """An install from his Downloads folder: the log's first line has the command shell-quoted, a name with spaces, an
    apostrophe and an accent in it. Nothing of the name stays, in the log or in JSON that quotes the line, and every path
    goes on after it as it was (breaks: only the first word gone; the bytes in octal kept; the rest of the path eaten; a
    folder that begins with a space taken for more of the name)."""
    who = "Tess Orla O'Bri\u00e9n"
    linux_home = tmp_path / "users" / who
    monkeypatch.setenv("HOME", str(linux_home))
    h = linux_home / ".songcharter"
    rest = "Downloads/sc 0.6 (try)"
    paths = [f"/mnt/c/Users/{who}/{rest}", f"C:\\Users\\{who}\\{rest}", f"C:/Users/{who}/{rest}",
             f"\\\\wsl.localhost\\Fixture\\home\\{who}\\{rest}", f"{linux_home}/{rest}", f"/mnt/c/Users/Default User/{rest}"]
    line = bash_q("bash", "install.sh", *paths, locale=locale)
    assert ("\\303\\251" in line) == (locale == "C") and "O\\'Bri" in line
    python = " ".join(shlex.quote(x) for x in paths)
    first = f'Script started on 2026-01-01 00:00:00+00:00 [COMMAND="{line}" TERM="xterm" COLUMNS="80" LINES="30"]\n'
    write(h / "logs" / "install-20260101-000000.log", first + "it failed\r\n")
    write(h / "logs" / "ui.log", python + "\n" + "\n".join(paths) + "\n")
    write(h / "doctor.json", json.dumps({"ran": line, "python": python}))
    z = bundle(h, tmp_path / "cache", tmp_path)
    inside = {n: z.read(n).decode("utf-8") for n in z.namelist()}
    for name, text in inside.items():
        for part in ("Tess", "Orla", "Bri", "303", "251", "\u00e9", "u00e9"):
            assert part not in text.replace("20260101", ""), (name, part, text)
    log, doctor = inside["logs/install-20260101-000000.log"], json.loads(inside["doctor.json"])
    quoted = rest if locale == "C" else "Downloads/sc\\ 0.6\\ \\(try\\)"   # $'...' has no need of more backslashes
    for text in (log, doctor["ran"]):
        assert text.count(f"<user>/{quoted}") == 2 and text.count(f"<user>\\\\{quoted}") == 2, text
        assert text.count(f"~/{quoted}") == 1, text
        assert "Default\\ User" in text   # Windows' own folder
    assert doctor["python"].count(f"<user>/{rest}") == 2 and doctor["python"].count(f"<user>\\{rest}") == 2
    assert doctor["python"].count(f"~/{rest}") == 1
    assert D.scrub("cp '/mnt/c/Users/Tess O'\\''Bri/x' 'C:\\Users\\Tess O'\\''Bri\\x'", None) == (
        "cp '/mnt/c/Users/<user>/x' 'C:\\Users\\<user>\\x'")   # as he types it himself
    # a folder that begins with a space or a bracket is no part of the name
    for text in ("C:\\Users\\tess\\ music\\x", "C:\\Users\\tess\\(x)\\y"):
        assert D.scrub(text, None) == text.replace("tess", "<user>")
        assert D.scrub(json.dumps(text), None) == json.dumps(text).replace("tess", "<user>")


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
@pytest.mark.parametrize("who", ["tess", "Tess Orla", "\u0141ukasz Tess", "(Tess) Orla", "'Tess", "Tess \u0141"])
def test_a_shell_quoted_name_in_every_kind_of_path(who, locale):
    """bash's %q of each kind of path, `\\\\wsl$` among them (it quotes the $ too), with names that begin with what a shell
    escapes: the whole name goes and the rest stays, as it is and inside JSON, and so does the path itself in JSON that
    is inside JSON (breaks: `wsl$` never found; the first bytes of the name taken for the separator, and the rest of it kept)."""
    rest = "Qdl/Qx"
    for path, sep in ((f"/mnt/c/Users/{who}/{rest}", "/"), (f"C:/Users/{who}/{rest}", "/"),
                      (f"C:\\Users\\{who}\\{rest}", "\\\\"), (f"\\\\wsl$\\Fixture\\home\\{who}\\{rest}", "\\\\"),
                      (f"\\\\wsl.localhost\\Fixture\\home\\{who}\\{rest}", "\\\\")):
        line = bash_q("run", path, "next words", locale=locale)
        begins = line[:re.search("(?i)users|home", line).end()]
        end = "' " if "$'/" in line or "$'C" in line or "$'\\" in line else " "
        after = "next\\ words "
        wanted = f"{begins}{sep}<user>{sep}{rest}{end}{after}"
        assert D.scrub(line, None) == wanted
        assert D.scrub(json.dumps(line), None) == json.dumps(wanted)
        plain, wanted = json.dumps(path), json.dumps(path.replace(who, "<user>"))
        assert D.scrub(plain, None) == wanted and D.scrub(json.dumps(plain), None) == json.dumps(wanted)


def test_the_line_after_a_path_that_ends_at_the_name_stays():
    """A log's lines inside JSON: the \\n after the name is no escape of a shell's, so the text after it is kept, for each
    kind of path (break: the rest of the text eaten with the name)."""
    for path in ("/mnt/c/Users/tess", "C:/Users/tess", "C:\\Users\\tess", "\\\\wsl.localhost\\Fixture\\home\\tess"):
        for sep in ("\n", "\t", "\r\n"):
            text = f"made {path}{sep}next line says why it failed, and more"
            for quoted in (text, json.dumps({"tail": text}), json.dumps(json.dumps({"tail": text}))):
                assert D.scrub(quoted, None) == quoted.replace("tess", "<user>")


def test_the_guard_and_the_sizes_are_judged_on_what_is_written(tmp_path, monkeypatch):
    """A log under MAX_BYTES on disk that <user> takes over it stays out; the manifest gives each file's size as
    written (breaks: `refused` or the size on the bytes read)."""
    monkeypatch.setenv("HOME", str(tmp_path / "users" / "madeup"))
    monkeypatch.setattr(D, "MAX_BYTES", 1000)
    h = tmp_path / "sc"
    write(h / "logs" / "grows.log", "C:\\Users\\mu\\x\n" * 70)                       # 980 bytes, 1,260 written
    write(h / "logs" / "shrinks.log", f"{tmp_path}/users/madeup/x\n" * 5, age=10)    # "~/x\n" * 5: 20 bytes written
    z = bundle(h, tmp_path / "cache", tmp_path)
    assert "logs/grows.log" not in z.namelist() and z.read("logs/shrinks.log") == b"~/x\n" * 5
    manifest = z.read("MANIFEST.txt").decode("utf-8")
    assert f"  {h / 'logs' / 'grows.log'}: 1260 bytes, over 1000\n" in manifest
    assert f"  logs/shrinks.log  20  {h / 'logs' / 'shrinks.log'}\n" in manifest


def test_what_is_not_his_folder_stays(monkeypatch):
    """Another folder beside the home, a bare name, a profile already written so: as they are; no home to hide at the
    root folder (breaks: the home matched inside a longer name; <user> written again)."""
    monkeypatch.setenv("HOME", "/fixture/home/madeup")
    home = D.home_pattern()
    assert D.scrub("/fixture/home/madeup2/x /fixture/home/madeup.old /fixture/home/madeup-x /fixture/home/madeup. "
                   "madeup C:\\Users\\<user>\\x", home) == (
        "/fixture/home/madeup2/x /fixture/home/madeup.old /fixture/home/madeup-x ~. madeup C:\\Users\\<user>\\x")
    monkeypatch.setenv("HOME", "/")
    assert D.home_pattern() is None


def test_the_home_as_json_writes_it_and_by_its_real_path(tmp_path, monkeypatch):
    """A home whose name is not ASCII, as JSON escapes it, and by its real path when HOME is a link to it: ~ too
    (breaks: the home only as HOME spells it)."""
    real = tmp_path / "users" / "Màdeup"
    real.mkdir(parents=True)
    (tmp_path / "link").symlink_to(real)
    monkeypatch.setenv("HOME", str(tmp_path / "link"))
    home = D.home_pattern()
    text = json.dumps({"real": f"{real}/x", "link": f"{tmp_path}/link/x"})   # Màdeup
    assert "\\u00e0" in text and D.scrub(text, home) == '{"real": "~/x", "link": "~/x"}'
    assert D.scrub(f"{real}/x", home) == "~/x"


# ------------------------------------------------------------------------------------------------ an install's log

def bars(done: int, width: int) -> str:
    """uv's block of bars as it writes it: each line padded to the terminal's width, no line feed between them, then
    the cursor back up over them; the next block first erases these rows, going down over them."""
    rows = [" Preparing packages... (0/2)", *(f"\x1b[2m{name}\x1b[0m \x1b[32m{'-' * done}\x1b[0m {done} MiB/9 MiB"
                                             for name in ("torch", "numpy"))]
    shown = [len(D._CONTROL.sub("", r)) for r in rows]
    return "".join(r + " " * (width - n) for r, n in zip(rows, shown, strict=True)) + (
        "\x1b[2A\r" + "\x1b[2K\x1b[1B\r" * 2 + "\x1b[2K\x1b[2A")


def console(width: int, home: Path, redraws: int = 3) -> str:
    """What `script` records of an install, by hand after a real one of uv 0.13.5 at 80 and 100 columns."""
    return (f'Script started on 2026-01-01 00:00:00+00:00 [COMMAND="bash {home}/install.sh" TERM="xterm" '
            f'COLUMNS="{width}" LINES="30"]\n'
            f"{'x' * (width - 10)} {home}/.local/share\r\nContinue? [Y/n] yn\b \b\r\n"
            "\x1b[2mResolved 2 packages\x1b[0m\r\n" + "".join(bars(n % 10, width) for n in range(redraws)) +
            "\x1b[2K\x1b[1mPrepared\x1b[0m 2 packages\r\n\x1b]0;a title\x07fetch x: 5 MB\rfetch x: 10 MB\x1b[K\r\n"
            "songcharter: it failed\r\n")


@pytest.mark.parametrize("width", [80, 100])
def test_an_installs_log_goes_in_as_the_terminal_showed_it(tmp_path, monkeypatch, width):
    """No control character, no redrawn bar, no home path, not even one the terminal broke over two rows; a log over
    MAX_BYTES of redrawn bars goes in too (breaks: the raw bytes; the size on the disk; no wrapping, which leaves
    bars or eats lines; a wrapped line written as two)."""
    home = tmp_path / "users" / "madeup"
    monkeypatch.setenv("HOME", str(home))
    h = home / ".songcharter"
    shown = (f"{'x' * (width - 10)} ~/.local/share\nContinue? [Y/n] y\nResolved 2 packages\nPrepared 2 packages\n"
             "fetch x: 10 MB\nsongcharter: it failed\n")
    write(h / "logs" / "install-20260101-000000.log", console(width, home))
    big = write(h / "logs" / "install-20260102-000000.log", console(width, home, redraws=26_000))
    assert D.MAX_BYTES < big.stat().st_size < D.SCREEN_BYTES
    z = bundle(h, tmp_path / "cache", tmp_path)
    for name in ("logs/install-20260101-000000.log", "logs/install-20260102-000000.log"):
        text = z.read(name).decode("utf-8")
        assert text.split("\n", 1)[1] == shown and "madeup" not in text and 'COMMAND="bash ~/install.sh"' in text
    monkeypatch.setattr(D, "SCREEN_BYTES", 200)   # only the end of an even bigger one
    text = D.console_log(big).decode("utf-8")
    assert text.startswith(f"(the first {big.stat().st_size - 200} bytes are left out)\n")
    assert text.endswith("Prepared 2 packages\nfetch x: 10 MB\nsongcharter: it failed\n")


def test_the_screen_of_odd_input():
    """A log cut anywhere, or a program's own control sequences, never stops the zip."""
    text = console(20, Path("/fixture/madeup"))
    for cut in range(len(text)):
        D.screen(text[cut:], 20)
        D.screen(text[:cut])
    assert D.screen("a\x1b[99999999Bb\x1b[99999999Gc\x1b[2Jd").count("\n") == 1000
    assert D.screen("one\ntwo\x1b[1Aup\x1b[J") == "oneup" and D.screen("a\tb\x1b[1Kc") == "         c"


# ------------------------------------------------------------------------------------------------ the lyrics

sys.path.insert(0, str(Path(__file__).parent))
from test_lyrics import TEXT, WORDS, with_lyrics  # noqa: E402
from test_pipeline import write_song  # noqa: E402


def test_no_pasted_word_reaches_the_bundle(tmp_path, monkeypatch):
    """A chart with lyrics (test_pipeline's stand-in engines, the real lyrics stage around a stand-in aligner, the
    real assemble), as the UI makes it: the bundle of its home and cache holds pipeline.json, assemble.json and
    report.json, which count the lyrics, and not one of their words."""
    h, root = tmp_path / "home", tmp_path / "cache"
    monkeypatch.setenv("SONGCHARTER_CACHE", str(root))
    write_song(tmp_path / "song.flac")
    out = h / "library" / "0123456789abcdef" / "Fixture Band - Song"
    result = chart(tmp_path / "song.flac", out, Options(takes=1, lyrics=TEXT, preview=False),
                   engines=with_lyrics()(), log=lambda line: None, sampler=None)
    assert result.ok and result.lyrics["added"]
    assert any(w.encode() in (out / "notes.chart").read_bytes() for w in WORDS)   # the chart has them
    write(h / "logs" / "job-20261104-101010.log", f"songcharter ui job x: python -m songcharter.cli chart song.flac "
                                                  f"--out={out} --events --lyrics=/dev/fd/5\n")
    z = bundle(h, root, tmp_path)
    work = f"work/{result.work.name}"
    assert {f"{work}/pipeline.json", f"{work}/assemble.json", f"{work}/report.json"} <= set(z.namelist())
    assert json.loads(z.read(f"{work}/pipeline.json"))["lyrics"]["words"] == 14
    for name in z.namelist():
        data = z.read(name)
        assert not any(w.encode() in data for w in WORDS), name
