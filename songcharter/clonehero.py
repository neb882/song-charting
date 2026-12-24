"""Clone Hero's Songs folder on Windows, seen from WSL, and a built song folder put into it (M4-06, DESIGN.md 4.5).

    folder, source = clonehero.songs_folder(home)        # (Path, "saved" | "documents"); None: "not found", or
                                                         # "saved folder missing"
    clonehero.set_songs_folder(home, r"C:\\Users\\Jörg\\Documents\\Clone Hero\\Songs")   # InputError: missing, not writable
    done = clonehero.install(song_folder, songs, home)   # Exists (409: ask), Blocked (403: the zip; 507: full)
    clonehero.in_clone_hero(home, folder)(song, notes)   # "in", "changed" or None: the lists' mark
    clonehero.export_zip(song_folder, home)              # $SONGCHARTER_HOME/exports/<name>.zip

songcharter runs in WSL and Clone Hero on Windows, so the Songs folder is reached under /mnt/c (drvfs), where
Windows' rules apply: the names (cache.safe_name made the song folder's), the timestamps and modes drvfs refuses, and
the programs that hold a new folder for a moment (OneDrive's sync, antivirus).

  * **Where** (`songs_folder`): the folder saved in $SONGCHARTER_HOME/ui.json ("clone_hero_songs"), "saved", and only
    that one once there is one: on a drive that is not there today it is (None, "saved folder missing") and the page
    asks, as a chart put into Documents instead is one Clone Hero never shows. With none saved, in WSL,
    <Documents>\\Clone Hero\\Songs when it exists, with Documents from the registry (wsl.shell_folder("Personal"), so
    it follows OneDrive when that has moved Documents), "documents"; else (None, "not found"). Clone Hero's own
    settings.ini is not read in v0.1: its keys are unverified (M4-08).
  * **Saving one** (`set_songs_folder`): a Linux path, or a Windows one (C:\\..., \\\\server\\...: wsl.to_linux),
    quotes around it dropped (Explorer's "Copy as path" adds them); refused (InputError) when it does not exist or a
    file cannot be written and deleted there; saved to ui.json atomically. The folder around the Songs folder means
    the Songs folder in it (`inner_songs`): Clone Hero reads no other.
  * **Installing** (`install`): into songs/<the song folder's name>.
      - **What is there already** (`_place`), our own by its marks (song.ini says charter = songcharter, and it holds
        report.json): songs/<name> and our charts of the same song under other names (below). This very chart, every
        file but report.json byte for byte (`holds`): `already`, and nothing is written (our leftovers for its name go,
        below). A chart of the same song file (`song_id`): Exists "same", and replace=True replaces it in its own
        folder. A chart of another file of the same song: Exists "file", and replace=True replaces that one, or
        keep_both=True keeps it. Another song in songs/<name>, or a folder songcharter did not make: Exists ("other",
        or `ours` False), never replaced, and keep_both=True goes beside it. Keep both is songs/<name> (2), or the
        next number free.
      - A chart in Songs somebody **changed by hand** (`changed_by_hand`) is replaced only when the request says that
        the person was told (edited=True); else Exists says it, `edited`.
      - **Our charts of the same song under another name** (`older_charts`, M5-13): each folder at the top of
        songs that is ours and whose song.ini has the same name and artist as the new chart's (`song_of`: compared
        without case, runs of spaces as one); not hidden, not a link, and not songs/<name> itself (a name that
        differs only in case is that folder on drvfs, another one on ext4). v0.1.0 cut the library folder's name at
        40 characters and M5-06 at 80, so a song charted under v0.1.0 whose "Artist - Title" ran longer is in songs
        under v0.1.0's cut, and Clone Hero would list the song twice; a folder of ours the person renamed is one
        too, as is one put beside another by Keep both. Of the same song file they count as the existing chart: Exists
        (ours) names the first (songs/<name> itself when it is one) and says whether that one was changed by hand; with
        replace=True it goes to replaced/, and with it each other one that is unchanged for certain, as a same-name one
        does, after the new chart is in place (renamed aside to .<the new name>.songcharter-<8 hex>.old, so a move that
        fails is a leftover the next install clears). One the question did not name that was, or may have been, changed
        by hand stays in songs, and `note` says so. A folder without our marks, or one of ours with another song in it
        (a v0.1.0 cut two songs share), is never touched. The cost: one look at each folder in songs (report.json), and song.ini read in our own.
      - The copy goes to songs/.<name>.songcharter-<8 hex>.tmp, contents only (shutil.copyfile, never copystat: not
        shutil.copytree, which copies each folder's timestamps and modes, what drvfs refuses). Its report.json is
        written without the account's name (`shareable`), as in the zip.
      - When replacing, the old folder is renamed aside in songs (.<name>.songcharter-<8 hex>.old), the copy renamed
        into place, then the old one moved to $SONGCHARTER_HOME/replaced/<yyyyMMdd-HHmmss>/<name> (shutil.move: from
        /mnt/c to ext4). Renaming aside first keeps the old chart in Songs when the new one cannot be put in place:
        a failed rename into place renames it back.
      - **Every rename under songs is retried** for about 5 s (RENAME_TRIES 10, RENAME_WAIT_S 0.5 apart) on a
        PermissionError or an OSError with errno EACCES, EBUSY or EPERM: OneDrive's sync and antivirus can hold a
        new folder briefly, and through WSL that shows as one of these. Still failing, or failing otherwise (the
        copy too): **Blocked**, the temporary folder removed. The server then makes the zip and offers it, but for a
        full drive (`full`: ENOSPC, EDQUOT), where it says so: another copy of the song is no help. When the
        older chart cannot be put back either, Blocked names its .old folder (`old`).
      - **Our own leftovers** for this name (`leftovers`: .<name>.songcharter-<8 hex>.tmp or .old, each a real
        folder that is_ours), from a blocked replace, a temporary folder Windows would not let go, or a run that
        stopped halfway, are dealt with on the next install of that name that goes ahead or is `already`: a .old goes to
        $SONGCHARTER_HOME/replaced/ as a replaced chart would, a .tmp is deleted. Anything else is never touched.
  * **What was put where** (`installs`): $SONGCHARTER_HOME/state/installed.json, each folder in Songs with its chart's
    id, song file, files' SHA-256 and notes.chart's time and size. The page's lists read "In Clone Hero" from it
    (`in_clone_hero`), with one look at each folder recorded, so one deleted in Windows, or half deleted, is no
    longer in.
  * **Under OneDrive** (`under_onedrive`): whether a path lies under one of wsl.onedrive_roots() (compared without
    case, as drvfs and Windows do). The page says so when a write is blocked; the diagnostics record it.
  * **Windows' name for a path** (`windows_path`, in WSL): X:\\... for /mnt/x/..., \\\\wsl.localhost\\<distro>\\...
    for the Linux side; None outside WSL.
"""
from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import secrets
import shutil
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from . import wsl
from .errors import InputError
from .runtime import file_sha256

UI_FILE = "ui.json"                  # in $SONGCHARTER_HOME: the UI's settings
KEY = "clone_hero_songs"             # ui.json's key for the Songs folder
RENAME_TRIES = 10                    # each rename under the Songs folder, about 5 s in all
RENAME_WAIT_S = 0.5
RETRY_ERRNOS = (errno.EACCES, errno.EBUSY, errno.EPERM)
FULL_ERRNOS = (errno.ENOSPC, errno.EDQUOT)
SAVED_MISSING = "saved folder missing"   # songs_folder's source when the folder saved is not there today
INSTALLED = ("state", "installed.json")  # under $SONGCHARTER_HOME: what install() put where (`installs`)
REPLACED = "replaced"                # $SONGCHARTER_HOME/replaced/<stamp>/<name>: the charts a replace moved out
EXPORTS = "exports"                  # $SONGCHARTER_HOME/exports/<name>.zip
CHARTER = "songcharter"              # song.ini's charter in a folder songcharter built
_SONG_ID = re.compile(r"[0-9a-f]{16}")
_WORK_SONG = re.compile(r"-([0-9a-f]{16})[\\/][^\\/]+$")
_WINDOWS_OWN = {"thumbs.db", "desktop.ini"}   # assemble._HARMLESS_FILES
_WINDOWS = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")   # C:\..., C:/..., \\server\share or \\wsl.localhost\...
_CHARTER_LINE = re.compile(r"^\s*charter\s*=\s*(.*?)\s*$", re.MULTILINE | re.IGNORECASE)
_LEFTOVER = re.compile(r"^\.(?P<name>.+)\.songcharter-(?P<tag>[0-9a-f]{8})\.(?P<kind>tmp|old)$")


class Exists(Exception):
    """A chart is in the way, so it is for the person to say: the server answers 409. `ours`: songcharter built it (it
    may be replaced). `relation`: what ours holds against the new chart (`relation`: "same", "file" or "other"; None
    when it is not ours). `edited`: whether it was changed since (`changed_by_hand`; None: cannot be told)."""

    def __init__(self, target: Path, ours: bool, relation: str | None = None, edited: bool | None = None):
        super().__init__(f"{target} exists" + ("" if ours else ", and songcharter did not make it"))
        self.target, self.ours, self.relation, self.edited = target, ours, relation, edited


class Blocked(Exception):
    """The copy or a rename did not finish (the module docstring): `full` when the Songs folder's drive is full (507),
    else Windows did not let it, and the server offers the zip (403). `old`: the .old folder the older chart stays in
    when it could not be put back, else None."""

    def __init__(self, why: str, target: Path, old: Path | None = None, full: bool = False):
        super().__init__(why)
        self.why, self.target, self.old, self.full = why, target, old, full


@dataclass(frozen=True)
class Installed:
    target: Path                     # the chart's folder in Songs
    replaced: Path | None = None     # where the older chart went, when one was replaced (the first, of several)
    note: str | None = None          # what did not go as planned after the install itself (the older chart's move),
                                     # and where the other older charts went, when there were several
    already: bool = False            # this very chart was there: nothing was written into Songs


# ------------------------------------------------------------------------------------------------ ui.json

def ui_file(home: Path) -> Path:
    return Path(home) / UI_FILE


def read_ui(home: Path) -> dict:
    """ui.json's settings, {} when there is none or it does not read as an object."""
    try:
        data = json.loads(ui_file(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_ui(home: Path, data: dict) -> None:
    """ui.json written whole, through a .part file and a rename."""
    path = ui_file(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)


# ------------------------------------------------------------------------------------------------ the Songs folder

def windows_path(path: Path | str | None) -> str | None:
    """`path` as Windows names it, in WSL: X:\\rest for <the drive mounts>/x/rest (wsl.MNT_C's parent, /mnt), else
    \\\\wsl.localhost\\<distro>\\path; None outside WSL (or without a distro name for a Linux-side path)."""
    if path is None or not wsl.is_wsl():
        return None
    p = Path(path)
    try:
        rel = p.relative_to(wsl.MNT_C.parent)
    except ValueError:
        rel = None
    if rel is not None and rel.parts and len(rel.parts[0]) == 1 and rel.parts[0].isalpha():
        return rel.parts[0].upper() + ":\\" + "\\".join(rel.parts[1:])
    distro = wsl.distro()
    return "\\\\wsl.localhost\\" + distro + str(p).replace("/", "\\") if distro else None


def documents_songs() -> Path | None:
    """<Documents>/Clone Hero/Songs in WSL (Documents from the registry: wsl.shell_folder("Personal")), whether it
    exists or not; None outside WSL or when Documents cannot be read."""
    if not wsl.is_wsl():
        return None
    docs = wsl.shell_folder("Personal")
    return docs / "Clone Hero" / "Songs" if docs is not None else None


def _is_dir(path: Path) -> bool:
    """Path.is_dir, False too when the drive under it cannot be read (an OSError pathlib lets through)."""
    try:
        return path.is_dir()
    except OSError:
        return False


def saved_folder(home: Path) -> Path | None:
    """The Songs folder ui.json holds, there or not; None when none was saved."""
    saved = read_ui(home).get(KEY)
    return Path(saved) if isinstance(saved, str) and saved else None


def inner_songs(path: Path) -> Path:
    """The folder Clone Hero reads when a person gives the one around it: `path`'s own Songs folder (in any case)
    when `path` is not named Songs itself and has one, else `path`."""
    if path.name.casefold() == "songs":
        return path
    if _is_dir(path / "Songs"):
        return path / "Songs"
    try:
        found = sorted(p for p in path.iterdir() if p.name.casefold() == "songs" and p.is_dir())
    except OSError:
        found = []
    return found[0] if found else path


def songs_folder(home: Path, documents: Callable[[], Path | None] = documents_songs) -> tuple[Path | None, str]:
    """The Songs folder and where it came from: ("saved" | "documents"); (None, SAVED_MISSING) when the one saved is
    not there (its drive is not connected, say): never another one in its place; or (None, "not found")."""
    saved = saved_folder(home)
    if saved is not None:
        return (inner_songs(saved), "saved") if _is_dir(saved) else (None, SAVED_MISSING)
    guess = documents()
    if guess is not None and _is_dir(guess):
        return guess, "documents"
    return None, "not found"


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def under_onedrive(path: Path | str, roots: Iterable[Path] | None = None) -> bool:
    """Whether `path` is one of the OneDrive folders Windows names (wsl.onedrive_roots(), or `roots`) or lies under
    one, compared without case."""
    p = _fold(str(Path(path)))
    for root in (wsl.onedrive_roots() if roots is None else roots):
        r = _fold(str(Path(root))).rstrip("/")
        if r and (p == r or p.startswith(r + "/")):
            return True
    return False


def to_linux_path(text: str) -> Path:
    """What a person typed or pasted as the Songs folder, as a Linux path: quotes and spaces around it dropped; a
    Windows path through wsl.to_linux. InputError when it is empty, relative, or a Windows path WSL cannot turn."""
    raw = text.strip().strip('"').strip()
    if not raw:
        raise InputError("give the Songs folder's path")
    if _WINDOWS.match(raw):
        linux = wsl.to_linux(raw)
        if linux is None:
            raise InputError(f"{raw} is a Windows path, and WSL could not turn it into one of its own (wslpath): "
                             "is this songcharter running in WSL?")
        return linux
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise InputError(f"{raw} is not a whole path: give it from the drive, like C:\\Users\\you\\Documents\\Clone "
                         "Hero\\Songs")
    return path


def set_songs_folder(home: Path, text: str) -> Path:
    """Save the Songs folder (`text`: to_linux_path, or the Songs folder inside it: inner_songs) to ui.json, once it
    exists and a file can be written and deleted there; InputError otherwise. The folder as saved."""
    path = to_linux_path(text)
    if not _is_dir(path):
        raise InputError(f"{text.strip()} does not exist (or is not a folder): start Clone Hero once, or check the "
                         "path")
    path = inner_songs(path)
    probe = path / f".songcharter-probe-{secrets.token_hex(4)}"
    try:
        probe.write_bytes(b"songcharter checks it can write here\n")
        probe.unlink()
    except OSError as e:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        raise InputError(f"songcharter cannot write into {text.strip()} ({e.strerror or type(e).__name__})") from None
    data = read_ui(home)
    data[KEY] = str(path)
    write_ui(home, data)
    return path


# ------------------------------------------------------------------------------------------------ installing

def is_ours(folder: Path) -> bool:
    """Whether songcharter built `folder`: its song.ini says charter = songcharter, and it holds report.json."""
    if not (folder / "report.json").is_file():
        return False
    try:
        text = (folder / "song.ini").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return False
    m = _CHARTER_LINE.search(text)
    return bool(m) and m.group(1).strip().lower() == CHARTER


def song_of(folder: Path) -> tuple[str, str] | None:
    """The song a song folder holds, as Clone Hero lists it: its song.ini's (name, artist), each folded (NFC,
    without case, runs of spaces as one), from the first line of each key; None when song.ini cannot be read, or
    has no name (or an empty one) or no artist line."""
    try:
        text = (Path(folder) / "song.ini").read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    found: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        key = key.strip().lower()
        if sep and key in ("name", "artist") and key not in found:
            found[key] = _fold(" ".join(value.split()))
    if not found.get("name") or "artist" not in found:
        return None
    return found["name"], found["artist"]


def older_charts(songs: Path | str, song_folder: Path | str) -> list[Path]:
    """Our older charts, in `songs` under another name, of the song in `song_folder` (the module docstring): each
    real folder at the top of `songs` (not a link), not hidden (a leading dot), not songs/<song_folder's name>
    itself (that name, or one that differs only in case and is the same folder, as drvfs and Windows find it), that
    is_ours and holds the same song (song_of); by name."""
    song = song_of(Path(song_folder))
    if song is None:
        return []
    target = Path(songs) / Path(song_folder).name
    try:
        with os.scandir(songs) as it:
            entries = sorted(it, key=lambda e: e.name)
    except OSError:
        return []
    found = []
    for e in entries:
        if e.name.startswith(".") or e.name == target.name:
            continue
        if _fold(e.name) == _fold(target.name) and _same_folder(e.path, target):
            continue
        try:
            real_folder = e.is_dir(follow_symlinks=False)
        except OSError:
            continue
        folder = Path(e.path)
        if real_folder and is_ours(folder) and song_of(folder) == song:
            found.append(folder)
    return found


def song_id(folder: Path) -> str | None:
    """The song file a chart of ours was made from, by the first 16 hex of its SHA-256: report.json's `pipeline.song`,
    or, in a chart from before that was written, the end of its work folder's name in the config's audio path
    (work/<name>-<16 hex>/decode.wav); None when neither says."""
    try:
        report = json.loads((Path(folder) / "report.json").read_text(encoding="utf-8"))
        song = (report.get("pipeline") or {}).get("song")
        if isinstance(song, str) and _SONG_ID.fullmatch(song):
            return song
        m = _WORK_SONG.search(report["config"]["audio"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return m[1] if m else None


def relation(new: Path, there: Path) -> str:
    """What the chart in `there` is to the one in `new`: "same", a chart of the same song file; "file", of another file
    of the same song (name and artist, song_of); "other", of another song. When a chart does not say its song file
    (song_id), the same name and artist count as the same."""
    a, b, x, y = song_id(new), song_id(there), song_of(new), song_of(there)
    if a is not None and a == b:
        return "same"
    if x is not None and y is not None and x != y:
        return "other"
    return "file" if a is not None and b is not None else "same"


def holds(there: Path, new: Path) -> bool:
    """Whether the folder `there` holds this very chart: every file of `new` but report.json (its paths are written
    without the account's name on the way into Songs), byte for byte. A file of the person's beside them is his."""
    try:
        pairs = [(p, Path(there) / p.name) for p in _chart_files(Path(new))]
        return bool(pairs) and all(a.stat().st_size == b.stat().st_size for a, b in pairs) and all(
            file_sha256(a) == file_sha256(b) for a, b in pairs)
    except OSError:
        return False


def _chart_files(folder: Path) -> list[Path]:
    """A song folder's files but report.json, by name."""
    return sorted(p for p in folder.iterdir() if p.is_file() and p.name != "report.json")


def shareable(report: Path) -> str:
    """The text of a song folder's report.json as it may leave this PC: the account's name scrubbed from the paths a
    chart from before assemble.shareable_report holds."""
    from .diagnostics import home_pattern, scrub   # it imports this module
    return scrub(report.read_text(encoding="utf-8", errors="surrogateescape"), home_pattern())


# ------------------------------------------------------------------------------------------------ what was installed

def installs(home: Path | str) -> dict[str, dict]:
    """<home>/state/installed.json: {the chart's folder in Songs: {"chart" (its library id, or None), "song" (song_id),
    "notes" (its notes.chart's SHA-256), "stat" (the installed one's time and size), "files" ({name: SHA-256} of the
    chart's own but report.json), "time"}}; {} when there is none or it cannot be read."""
    try:
        data = json.loads(Path(home).joinpath(*INSTALLED).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def _stat(folder: Path) -> list[int] | None:
    try:
        st = (folder / "notes.chart").stat()
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def record_install(home: Path | str, target: Path, src: Path, chart: str | None) -> None:
    """`target`, which holds the chart in `src`, into the record (`installs`), and the folders out of it that are gone
    from a Songs folder that is there; nothing is written when the record says just that already. A record that cannot
    be written costs a mark in the lists, not the install."""
    path = Path(home).joinpath(*INSTALLED)
    kept = {k: v for k, v in installs(home).items() if _is_dir(Path(k)) or not _is_dir(Path(k).parent)}
    part = path.with_name(path.name + ".part")
    try:
        files = {p.name: file_sha256(p) for p in _chart_files(src)}
        row = {"chart": chart, "song": (chart or "").partition(":")[0] or song_id(src),
               "notes": files.get("notes.chart"), "stat": _stat(target), "files": files}
        was = kept.get(str(target), {})
        if {k: was.get(k) for k in row} == row:
            return
        kept[str(target)] = {**row, "time": round(time.time(), 1)}
        path.parent.mkdir(parents=True, exist_ok=True)
        part.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
        os.replace(part, path)
    except OSError:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)


def changed_by_hand(home: Path | str, folder: Path) -> bool | None:
    """Whether somebody changed, added or removed a file in a chart of ours in Songs: not when it is as it was
    installed (`installs`) or as it was built (assemble.as_built); None when neither can be told."""
    files = installs(home).get(str(folder), {}).get("files")
    if isinstance(files, dict):
        try:
            now = {p.name for p in folder.iterdir() if p.name != "report.json" and p.name.lower() not in _WINDOWS_OWN}
            if now == set(files) and all(file_sha256(folder / n) == sha for n, sha in files.items()):
                return False
        except OSError:
            return None
    from .assemble import as_built   # numpy and the build load with it
    built = as_built(folder)
    return not built if built is not None else True if isinstance(files, dict) else None


def in_clone_hero(home: Path | str, songs: Path | None) -> Callable[[str | None, str | None], str | None]:
    """A look-up for the page's lists: (song, notes) -> "in" when the chart of that song file whose notes.chart has
    that SHA-256 (or its start) is in the Songs folder, "changed" when it was put there and its notes.chart has been
    changed since, else None, as when a file of the chart's is gone from there. From the record (`installs`), with one
    look at each recorded folder and never a walk through Songs: reading it is slow from WSL. A notes.chart whose time
    or size moved is read again."""
    found: list[tuple[str | None, str, str]] = []
    for name, row in installs(home).items() if songs is not None else ():
        folder, notes, files = Path(name), row.get("notes"), row.get("files")
        if folder.parent != songs or not isinstance(notes, str):
            continue
        try:
            if not set(files if isinstance(files, dict) else ()) <= set(os.listdir(folder)):
                continue
            stat = _stat(folder)
            same = stat == row.get("stat") or file_sha256(folder / "notes.chart") == notes
        except OSError:   # deleted in Windows, or by Clone Hero
            continue
        found.append((row.get("song"), notes, "in" if same else "changed"))

    def look(song: str | None, notes: str | None) -> str | None:
        states = {state for s, n, state in found if notes and n.startswith(notes) and (s is None or s == song)}
        return "in" if "in" in states else "changed" if states else None
    return look


def _same_folder(a: Path | str, b: Path | str) -> bool:
    """Whether two paths name one folder (os.path.samefile), False when either cannot be looked at."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def retryable(e: OSError) -> bool:
    """An error a moment's wait may cure (the module docstring)."""
    return isinstance(e, PermissionError) or e.errno in RETRY_ERRNOS


def retry(action: Callable[[], object], what: str, target: Path, sleep: Callable[[float], None] = time.sleep):
    """`action()`, tried RENAME_TRIES times RENAME_WAIT_S apart while it fails retryably; Blocked (with `what` and
    the last error) when it still fails, or fails otherwise."""
    for attempt in range(RENAME_TRIES):
        try:
            return action()
        except OSError as e:
            if not retryable(e):
                raise Blocked(f"{what} failed: {e.strerror or type(e).__name__}", target,
                              full=e.errno in FULL_ERRNOS) from None
            if attempt == RENAME_TRIES - 1:
                raise Blocked(f"{what} was refused {RENAME_TRIES} times in about "
                              f"{RENAME_TRIES * RENAME_WAIT_S:.0f} s: {e.strerror or type(e).__name__}",
                              target) from None
            sleep(RENAME_WAIT_S)
    raise AssertionError("unreachable")


def copy_contents(src: Path, dst: Path) -> None:
    """`src`'s files and folders into the new folder `dst`, contents only: shutil.copyfile, no copystat."""
    os.mkdir(dst)
    for entry in sorted(src.iterdir()):
        if entry.is_dir() and not entry.is_symlink():
            copy_contents(entry, dst / entry.name)
        elif entry.is_file():
            shutil.copyfile(entry, dst / entry.name)


def _remove(folder: Path, sleep: Callable[[float], None]) -> None:
    """Delete our temporary folder, retried like a rename; left (it starts with a dot) when it still cannot go."""
    def rm() -> None:
        try:
            shutil.rmtree(folder)
        except FileNotFoundError:
            pass
    try:
        retry(rm, "deleting the temporary folder", folder, sleep)
    except Blocked:
        pass


def leftovers(songs: Path, name: str) -> list[tuple[str, Path]]:
    """Our own leftovers for the song folder `name` in `songs`: ("tmp" | "old", path) for each
    .<name>.songcharter-<8 hex>.tmp or .old that is a real folder (not a link) and is_ours, by name."""
    try:
        entries = sorted(Path(songs).iterdir())
    except OSError:
        return []
    found = []
    for p in entries:
        m = _LEFTOVER.match(p.name)
        if m and m["name"] == name and p.is_dir() and not p.is_symlink() and is_ours(p):
            found.append((m["kind"], p))
    return found


def _to_replaced(old: Path, home: Path | str, name: str, stamp: str) -> Path:
    """Move an older chart (a .old folder in Songs) to $SONGCHARTER_HOME/replaced/<stamp>/<name> (<stamp>-<its 8
    hex> when that is taken); where it went. shutil.move: from /mnt/c to ext4, a copy and a delete."""
    dest = Path(home) / REPLACED / stamp / name
    if dest.exists():
        m = _LEFTOVER.match(old.name)
        dest = Path(home) / REPLACED / f"{stamp}-{m['tag'] if m else secrets.token_hex(4)}" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(dest))
    return dest


def _tidy(songs: Path, name: str, home: Path | str, stamp: str, sleep: Callable[[float], None]
          ) -> tuple[list[Path], list[str]]:
    """Deal with our leftovers for `name` (the module docstring): where each .old went, and a note for each, the ones
    that stay last."""
    moved, notes = [], []
    for kind, p in leftovers(songs, name):
        if kind == "tmp":
            _remove(p, sleep)
            if p.exists():
                notes.append(f"songcharter's temporary folder {p} could not be deleted")
            continue
        try:
            moved.append(_to_replaced(p, home, name, stamp))
        except OSError as e:
            notes.append(f"an older chart stays in {p}: moving it into {Path(home) / REPLACED} failed "
                         f"({e.strerror or type(e).__name__})")
    return moved, [f"an older chart left in Songs went to {p}" for p in moved] + notes


def _free(songs: Path, name: str) -> Path:
    """songs/<name>, or the first free songs/<name> (2), (3), ...: where Keep both puts a chart."""
    n, folder = 1, songs / name
    while folder.exists() or folder.is_symlink():
        n += 1
        folder = songs / f"{name} ({n})"
    return folder


def _place(src: Path, songs: Path, home: Path | str, replace: bool, keep_both: bool, edited: bool
           ) -> tuple[Path, list[Path], list[str]]:
    """Where `src` goes in Songs, the charts there it replaces, and a note for each other chart of the song file that
    stays as the person may have changed it; Exists when that is for the person to say (the module docstring, "What is
    there already")."""
    target = songs / src.name
    there = target.exists() or target.is_symlink()
    ours = there and target.is_dir() and not target.is_symlink() and is_ours(target)
    kind = {f: relation(src, f) for f in ([target] if ours else []) + older_charts(songs, src)}
    for how in ("same", "file"):
        found = [f for f, k in kind.items() if k == how]
        if not found or (how == "file" and keep_both):
            continue
        named = found[0]   # the one the question names, and Replace is for
        changed = changed_by_hand(home, named)
        if not replace or (changed and not edited):
            raise Exists(named, True, how, changed)
        # each other file of the song he kept is a chart of its own; of this file, only what nobody changed goes too
        rest = {f: changed_by_hand(home, f) for f in found[1:]} if how == "same" else {}
        stay = [f"another chart of this song, {f.name}, stays in Clone Hero: it "
                f"{'was' if c else 'may have been'} changed by hand" for f, c in rest.items() if c is not False]
        return (named if there and target not in found else target,
                [named, *(f for f, c in rest.items() if c is False)], stay)
    if there and not keep_both:
        raise Exists(target, ours, kind.get(target), changed_by_hand(home, target) if ours else None)
    return _free(songs, src.name), [], []


def install(song_folder: Path | str, songs: Path | str, home: Path | str, replace: bool = False, *,
            keep_both: bool = False, edited: bool = False, chart: str | None = None,
            rename: Callable[[Path, Path], None] = os.rename, sleep: Callable[[float], None] = time.sleep,
            now: float | None = None) -> Installed:
    """Put the song folder into the Songs folder (the module docstring). InputError when either is not a folder;
    Exists (409) when a chart is in the way and neither `replace` nor `keep_both` answers for it, or the one to
    replace was changed by hand and `edited` does not say the person knows; Blocked (403, or 507 when the drive is
    full) when it does not finish. `chart`: the library's id of this chart, for the record (`record_install`).
    `rename` and `sleep` are os.rename's and time.sleep's stand-ins for tests. Our leftovers for the name go first
    (_tidy), also when the chart is there `already`, the older charts under other names last (_replace_older); `note`
    says what of them stays, or where an older chart went."""
    src, songs = Path(song_folder), Path(songs)
    if not src.is_dir():
        raise InputError(f"the song folder {src} does not exist")
    if not _is_dir(songs):
        raise InputError(f"the Songs folder {songs} does not exist")
    named = songs / src.name
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() if now is None else now))
    ours = [named] if named.is_dir() and not named.is_symlink() and is_ours(named) else []
    for folder in ours + older_charts(songs, src):
        if holds(folder, src):
            record_install(home, folder, src, chart)
            moved, notes = _tidy(songs, folder.name, home, stamp, sleep)
            return Installed(folder, moved[0] if moved else None, "; ".join(notes) or None, already=True)
    target, older, stay = _place(src, songs, home, replace, keep_both, edited)
    name, existed = target.name, target in older
    older = [f for f in older if f != target]
    moved, notes = _tidy(songs, name, home, stamp, sleep)
    tag = secrets.token_hex(4)
    tmp = songs / f".{name}.songcharter-{tag}.tmp"
    try:
        copy_contents(src, tmp)
        if (tmp / "report.json").is_file():
            (tmp / "report.json").write_text(shareable(src / "report.json"), encoding="utf-8",
                                             errors="surrogateescape")
    except OSError as e:
        _remove(tmp, sleep)
        raise Blocked(f"writing into the Songs folder failed: {e.strerror or type(e).__name__}", target,
                      full=e.errno in FULL_ERRNOS) from None
    old = songs / f".{name}.songcharter-{tag}.old" if existed else None
    try:
        if old is not None:
            retry(lambda: rename(target, old), "moving the older chart aside", target, sleep)
        try:
            retry(lambda: rename(tmp, target), "the rename into place", target, sleep)
        except Blocked as e:
            if old is not None:
                try:
                    retry(lambda: rename(old, target), "putting the older chart back", target, sleep)
                except Blocked:
                    raise Blocked(f"{e.why}; putting the older chart back was refused too, so it is in {old} for "
                                  "now: the next install of this song moves it to songcharter's replaced folder",
                                  target, old) from None
            raise
    except Blocked:
        _remove(tmp, sleep)
        raise
    first = None   # where the older chart went (the first, of several)
    if old is not None:
        try:
            first = _to_replaced(old, home, name, stamp)
        except OSError as e:
            notes.append(f"the older chart stays in {old}: moving it into {Path(home) / REPLACED} failed "
                         f"({e.strerror or type(e).__name__}); the next install of this song tries again")
    for folder in older:
        went, why = _replace_older(folder, songs, name, home, stamp, rename, sleep)
        if went is None:
            notes.append(why)
        elif first is None:
            first = went
        else:
            notes.append(f"another older chart of this song, {folder.name}, went to {went}")
    notes += stay
    record_install(home, target, src, chart)
    return Installed(target, first if first is not None else (moved[0] if moved else None), "; ".join(notes) or None)


def _replace_older(folder: Path, songs: Path, name: str, home: Path | str, stamp: str,
                   rename: Callable[[Path, Path], None], sleep: Callable[[float], None]) -> tuple[Path | None, str]:
    """One of older_charts out of Songs, once the new chart `name` is in place: renamed aside (retried) to
    .<name>.songcharter-<8 hex>.old, then moved to replaced/<stamp>/<its own name>. (where it went, "") or (None,
    why it stays)."""
    aside = songs / f".{name}.songcharter-{secrets.token_hex(4)}.old"
    try:
        retry(lambda: rename(folder, aside), "moving an older chart of this song aside", folder, sleep)
    except Blocked as e:
        return None, (f"{e.why}: it stays in {folder}, and Clone Hero lists the song twice until that folder is "
                      "deleted")
    try:
        return _to_replaced(aside, home, folder.name, stamp), ""
    except OSError as e:
        return None, (f"an older chart of this song stays in {aside}: moving it into {Path(home) / REPLACED} failed "
                      f"({e.strerror or type(e).__name__}); the next install of this song tries again")


def export_zip(song_folder: Path | str, home: Path | str) -> Path:
    """$SONGCHARTER_HOME/exports/<name>.zip of the song folder (package.zip_folder: the folder itself inside it, to
    extract into Songs), written through a .part file so a download never gets half of one."""
    from .package import zip_folder   # numpy loads with it
    src = Path(song_folder)
    folder = Path(home) / EXPORTS
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{src.name}.zip"
    part = folder / f".{src.name}.zip.{secrets.token_hex(4)}.part"
    try:
        zip_folder(src, part)
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out


def describe(home: Path, documents: Callable[[], Path | None] = documents_songs,
             roots: Callable[[], Iterable[Path]] | None = None) -> dict:
    """{"folder", "windows_path", "source", "under_onedrive", "guess", "missing"}: the Songs folder for the page and
    the diagnostics; `guess` (a Windows path) prefills the page's field when none is found, `missing` is the folder
    saved when it is not there today. `roots`: the OneDrive folders (default wsl.onedrive_roots)."""
    guess = documents()
    folder, source = songs_folder(home, lambda: guess)
    found = folder is not None
    gone = saved_folder(home) if source == SAVED_MISSING else None
    return {"folder": str(folder) if found else None, "windows_path": windows_path(folder),
            "source": source, "under_onedrive": under_onedrive(folder, roots() if roots else None) if found else None,
            "missing": None if gone is None else windows_path(gone) or str(gone),
            "guess": windows_path(guess) if folder is None and guess is not None else None}
