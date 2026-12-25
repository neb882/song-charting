"""songcharter.clonehero on temporary folders, with stand-ins for the wsl functions: where the Songs folder is found,
saving one (a Windows path, a missing or unwritable folder), the install (409, a replace of our own folder, another
charter's refused, renames retried, Blocked), OneDrive, Windows' names for paths, and the zip. Nothing here needs
Windows."""
import errno
import json
import os
import shutil
import zipfile
from pathlib import Path

import pytest

from songcharter import clonehero as C
from songcharter import wsl
from songcharter.errors import InputError
from songcharter.runtime import file_sha256

FILES = ("notes.chart", "song.ini", "song.ogg", "report.json")
NAME = "Zorp Blen - Quiv Dree"


def built(root: Path, name: str = NAME, charter: str = "songcharter", body: str = "v1", song: str = "Quiv Dree",
          artist: str | None = None) -> Path:
    """A song folder as songcharter builds it (the four files; song.ogg is only its header and a word). song.ini
    has `song` as its name, and an artist line only when `artist` is given."""
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "notes.chart").write_text(f"[Song]\r\n{{\r\n  Name = \"{body}\"\r\n}}\r\n", encoding="utf-8")
    by = "" if artist is None else f"artist = {artist}\r\n"
    (folder / "song.ini").write_text(f"[song]\r\nname = {song}\r\n{by}charter = {charter}\r\n", encoding="utf-8")
    (folder / "song.ogg").write_bytes(b"OggS" + body.encode())
    (folder / "report.json").write_text(json.dumps({"gate": {"ok": True}, "body": body}), encoding="utf-8")
    return folder


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """WSL with C: under tmp_path/mnt/c, Documents in the registry at C:\\Users\\Jorg\\OneDrive\\Documents (moved by
    OneDrive), and OneDrive's root named by Windows."""
    mnt = tmp_path / "mnt"
    c = mnt / "c"
    docs = c / "Users" / "Jorg" / "OneDrive" / "Documents"
    docs.mkdir(parents=True)
    monkeypatch.setattr(wsl, "MNT_C", c)
    monkeypatch.setattr(wsl, "is_wsl", lambda: True)
    monkeypatch.setattr(wsl, "distro", lambda: "Ubuntu")
    asked = []

    def to_linux(winpath):
        asked.append(winpath)
        if len(winpath) >= 3 and winpath[1] == ":" and winpath[2] in "\\/":
            return mnt / winpath[0].lower() / Path(*winpath[3:].replace("\\", "/").split("/"))
        return None

    monkeypatch.setattr(wsl, "to_linux", to_linux)
    monkeypatch.setattr(wsl, "shell_folder", lambda name: docs if name == "Personal" else None)
    monkeypatch.setattr(wsl, "onedrive_roots", lambda: [c / "Users" / "Jorg" / "OneDrive"])
    home = tmp_path / "home"
    home.mkdir()
    return type("W", (), {"mnt": mnt, "c": c, "docs": docs, "home": home, "asked": asked})


# ------------------------------------------------------------------------------------------------ where

def test_the_songs_folder_is_found_in_order(windows, tmp_path):
    home = windows.home
    assert C.songs_folder(home) == (None, "not found")   # Documents has no Clone Hero/Songs yet
    songs = windows.docs / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    assert C.songs_folder(home) == (songs, "documents")
    saved = tmp_path / "elsewhere" / "Songs"
    saved.mkdir(parents=True)
    C.write_ui(home, {C.KEY: str(saved), "other": 1})
    assert C.songs_folder(home) == (saved, "saved")
    (home / "ui.json").write_text("not json", encoding="utf-8")
    assert C.songs_folder(home) == (songs, "documents") and C.read_ui(home) == {}
    info = C.describe(home)
    assert info == {"folder": str(songs), "windows_path": "C:\\Users\\Jorg\\OneDrive\\Documents\\Clone Hero\\Songs",
                    "source": "documents", "under_onedrive": True, "guess": None, "missing": None}


def test_a_saved_folder_that_is_not_there_is_asked_about(windows, monkeypatch):
    """A Songs folder on a drive that is not connected today: never Documents in its place, where Clone Hero does not
    look (break: songs_folder going on to documents()). describe names the folder saved, and Documents' as the guess;
    connected again, it is used as before. A drive that answers with an error is a drive that is not there."""
    documents = windows.docs / "Clone Hero" / "Songs"
    documents.mkdir(parents=True)
    songs = windows.mnt / "d" / "Games" / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    assert C.set_songs_folder(windows.home, "D:\\Games\\Clone Hero\\Songs") == songs
    (windows.mnt / "d").rename(windows.mnt / "unplugged")
    assert C.songs_folder(windows.home) == (None, C.SAVED_MISSING)
    assert C.describe(windows.home) == {
        "folder": None, "windows_path": None, "source": "saved folder missing", "under_onedrive": None,
        "missing": "D:\\Games\\Clone Hero\\Songs",
        "guess": "C:\\Users\\Jorg\\OneDrive\\Documents\\Clone Hero\\Songs"}
    (windows.mnt / "unplugged").rename(windows.mnt / "d")
    assert C.songs_folder(windows.home) == (songs, "saved") and C.describe(windows.home)["missing"] is None

    def gone(self):
        raise OSError(errno.ENODEV, "No such device")

    monkeypatch.setattr(Path, "is_dir", gone)
    assert C.songs_folder(windows.home) == (None, C.SAVED_MISSING)


@pytest.mark.parametrize("inner", ["Songs", "songs"])
def test_the_folder_around_songs_means_the_songs_in_it(windows, inner):
    """He gives ...\\Clone Hero: its Songs folder, in any case, is the one saved and installed into. One named Songs
    is taken as it is, a Songs folder inside it or not, and so is a folder with none. A parent folder saved by an
    earlier version is read as its Songs folder too (breaks: no inner_songs in set_songs_folder; in songs_folder; any
    folder inside taken for the Songs folder, so that every install goes into his first song's)."""
    parent = windows.c / "Games" / "Clone Hero"
    (parent / inner).mkdir(parents=True)
    assert C.set_songs_folder(windows.home, "C:\\Games\\Clone Hero") == parent / inner
    assert C.read_ui(windows.home) == {C.KEY: str(parent / inner)} and not list((parent / inner).iterdir())
    C.write_ui(windows.home, {C.KEY: str(parent)})
    assert C.songs_folder(windows.home) == (parent / inner, "saved")
    (parent / inner / "Songs").mkdir()
    assert C.set_songs_folder(windows.home, str(parent / inner)) == parent / inner
    other = windows.c / "Games" / "Rhythm"
    other.mkdir()
    assert C.set_songs_folder(windows.home, str(other)) == other
    for song in ("Another Band - Old One", "Some Band - Older One"):   # a Songs folder by another name, with his songs
        (other / song).mkdir()
    assert C.set_songs_folder(windows.home, str(other)) == other and C.songs_folder(windows.home) == (other, "saved")


def test_outside_wsl_only_the_saved_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(wsl, "is_wsl", lambda: False)
    monkeypatch.setattr(wsl, "shell_folder", lambda name: pytest.fail("no registry outside WSL"))
    assert C.songs_folder(tmp_path) == (None, "not found") and C.documents_songs() is None
    assert C.windows_path(tmp_path) is None
    info = C.describe(tmp_path, roots=lambda: [])
    assert info == {"folder": None, "windows_path": None, "source": "not found", "under_onedrive": None, "guess": None,
                    "missing": None}


def test_the_guess_prefills_the_field_when_nothing_is_found(windows):
    info = C.describe(windows.home)
    assert info["folder"] is None and info["source"] == "not found"
    assert info["guess"] == "C:\\Users\\Jorg\\OneDrive\\Documents\\Clone Hero\\Songs"


def test_windows_names_for_paths(windows, tmp_path):
    assert C.windows_path(windows.c / "Users" / "Jorg") == "C:\\Users\\Jorg"
    assert C.windows_path(windows.mnt / "d" / "Games" / "Clone Hero") == "D:\\Games\\Clone Hero"
    assert C.windows_path(windows.c) == "C:\\"
    assert C.windows_path(Path("/home/sc/.local/share/songcharter/exports")) == \
        "\\\\wsl.localhost\\Ubuntu\\home\\sc\\.local\\share\\songcharter\\exports"
    assert C.windows_path(None) is None


# ------------------------------------------------------------------------------------------------ saving one

def test_a_windows_path_is_turned_into_mnt_c(windows):
    songs = windows.docs / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    typed = '  "C:\\Users\\Jorg\\OneDrive\\Documents\\Clone Hero\\Songs"  '   # as Explorer's "Copy as path" gives it
    assert C.set_songs_folder(windows.home, typed) == songs
    assert windows.asked == ["C:\\Users\\Jorg\\OneDrive\\Documents\\Clone Hero\\Songs"]
    assert C.read_ui(windows.home) == {C.KEY: str(songs)}
    assert C.songs_folder(windows.home) == (songs, "saved")
    assert not list(songs.iterdir()) and not list(windows.home.glob("*.part"))   # the probe went, so did ui.json's .part
    # a Linux path as it is; other settings in ui.json stay
    C.write_ui(windows.home, {**C.read_ui(windows.home), "theme": "dark"})
    other = windows.c / "Games" / "Songs"
    other.mkdir(parents=True)
    assert C.set_songs_folder(windows.home, str(other)) == other
    assert C.read_ui(windows.home) == {C.KEY: str(other), "theme": "dark"}


@pytest.mark.parametrize("typed, why", [
    ("C:\\Users\\Jorg\\Documents\\Clone Hero\\Songs", "does not exist"),
    ("/nowhere/Clone Hero/Songs", "does not exist"),
    ("Clone Hero/Songs", "is not a whole path"),
    ("   ", "give the Songs folder's path"),
    ("\\\\server\\share\\Songs", "WSL could not turn it"),
])
def test_a_missing_folder_is_refused(windows, typed, why):
    with pytest.raises(InputError, match=why):
        C.set_songs_folder(windows.home, typed)
    assert not (windows.home / "ui.json").exists()


def test_a_folder_that_cannot_be_written_is_refused(windows, monkeypatch):
    songs = windows.docs / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    real = Path.write_bytes

    def refuse(self, data):
        if self.name.startswith(".songcharter-probe-"):
            raise PermissionError(errno.EACCES, "Permission denied")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", refuse)
    with pytest.raises(InputError, match="cannot write into .*Permission denied"):
        C.set_songs_folder(windows.home, str(songs))
    assert not (windows.home / "ui.json").exists() and not list(songs.iterdir())


# ------------------------------------------------------------------------------------------------ installing

def contents(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def no_temporaries(songs: Path) -> bool:
    return not [p for p in songs.iterdir() if p.name.startswith(".")]


def test_install_then_409_then_replace_our_own(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = built(tmp_path / "library1")
    done = C.install(v1, songs, home, now=1_700_000_000)
    assert done.target == songs / NAME and done.replaced is None and done.note is None
    assert contents(done.target) == contents(v1) and sorted(contents(done.target)) == sorted(FILES)
    assert no_temporaries(songs)
    v2 = built(tmp_path / "library2", body="v2")
    with pytest.raises(C.Exists) as e:
        C.install(v2, songs, home)
    assert e.value.ours is True and e.value.target == songs / NAME and e.value.relation == "same"
    assert contents(songs / NAME) == contents(v1)
    done = C.install(v2, songs, home, replace=True, now=1_700_000_000)
    assert contents(songs / NAME) == contents(v2)
    stamp = done.replaced.parent.name
    assert done.replaced == home / "replaced" / stamp / NAME and len(stamp) == 15 and stamp[8] == "-"
    assert contents(done.replaced) == contents(v1)   # the older chart, whole
    assert no_temporaries(songs) and sorted(p.name for p in songs.iterdir()) == [NAME]


@pytest.mark.parametrize("make", ["another charter", "no report.json", "a file"])
def test_a_folder_songcharter_did_not_make_is_never_replaced(tmp_path, make):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    if make == "another charter":
        built(songs, charter="Harmonix")
    elif make == "no report.json":
        built(songs)
        (songs / NAME / "report.json").unlink()
    else:
        (songs / NAME).write_text("x")
    before = sorted(str(p) for p in songs.rglob("*"))
    src = built(tmp_path / "library")
    for replace in (False, True):
        with pytest.raises(C.Exists) as e:
            C.install(src, songs, home, replace=replace)
        assert e.value.ours is False and "songcharter did not make it" in str(e.value)
    assert sorted(str(p) for p in songs.rglob("*")) == before and not (home / "replaced").exists()


def test_is_ours_reads_song_ini_as_clone_hero_does(tmp_path):
    folder = built(tmp_path)
    assert C.is_ours(folder)
    (folder / "song.ini").write_text("\ufeff[Song]\nName = x\nCHARTER=SongCharter  \n", encoding="utf-8")
    assert C.is_ours(folder)
    (folder / "song.ini").write_text("[song]\ncharter = songcharter fan\n", encoding="utf-8")
    assert not C.is_ours(folder)
    (folder / "song.ini").unlink()
    assert not C.is_ours(folder)


def test_the_copy_has_no_copystat(tmp_path, monkeypatch):
    """drvfs under /mnt/c refuses the timestamps and modes copystat sets: the copy must not call it."""
    def refuse(*a, **k):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    for name in ("copystat", "copy2", "copymode", "copytree"):
        monkeypatch.setattr(shutil, name, refuse)
    songs = tmp_path / "Songs"
    songs.mkdir()
    src = built(tmp_path / "library")
    (src / "extra").mkdir()
    (src / "extra" / "album.png").write_bytes(b"png")
    done = C.install(src, songs, tmp_path / "home")
    assert (done.target / "song.ogg").read_bytes() == b"OggSv1" and (done.target / "extra" / "album.png").read_bytes() == b"png"


def failing_rename(failures: int = 0, err: int = errno.EBUSY, kind=OSError, aside: int = 0, back: int = 0):
    """os.rename that refuses, with `err`, the rename into place (a .tmp to the target) `failures` times, the rename
    of the older chart aside (the target to a .old) `aside` times, and its put-back (a .old to the target) `back`
    times; then renames."""
    calls = []
    refusals = {"into place": failures, "aside": aside, "back": back}
    seen = dict.fromkeys(refusals, 0)

    def rename(src, dst):
        s, d = Path(src).name, Path(dst).name
        calls.append((s, d))
        which = "into place" if s.endswith(".tmp") else "aside" if d.endswith(".old") else "back"
        seen[which] += 1
        if seen[which] <= refusals[which]:
            raise kind(err, os.strerror(err))
        os.rename(src, dst)

    return rename, calls


def test_a_rename_that_fails_three_times_with_ebusy_then_succeeds_installs(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    rename, calls = failing_rename(3)
    slept = []
    done = C.install(built(tmp_path / "library"), songs, home, rename=rename, sleep=slept.append)
    assert len(calls) == 4 and slept == [C.RENAME_WAIT_S] * 3
    assert sorted(contents(done.target)) == sorted(FILES) and no_temporaries(songs)


@pytest.mark.parametrize("err, kind", [(errno.EBUSY, OSError), (errno.EACCES, PermissionError),
                                       (errno.EPERM, OSError), (errno.EACCES, OSError)])
def test_a_rename_that_always_fails_is_blocked_and_leaves_no_tmp(tmp_path, err, kind):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    src = built(tmp_path / "library")
    rename, calls = failing_rename(10 ** 6, err, kind)
    slept = []
    with pytest.raises(C.Blocked) as e:
        C.install(src, songs, home, rename=rename, sleep=slept.append)
    assert len(calls) == C.RENAME_TRIES == 10 and sum(slept) == pytest.approx(4.5)   # about 5 s
    assert "the rename into place was refused 10 times" in e.value.why and e.value.target == songs / NAME
    assert list(songs.iterdir()) == []   # no .tmp, nothing half there
    # the server then makes the zip: the song folder itself inside it, ready to extract into Songs
    zipped = C.export_zip(src, home)
    assert zipped == home / "exports" / f"{NAME}.zip"
    with zipfile.ZipFile(zipped) as z:
        assert sorted(z.namelist()) == sorted(f"{NAME}/{f}" for f in FILES)
        assert z.read(f"{NAME}/song.ogg") == b"OggSv1"
    assert [p.name for p in (home / "exports").iterdir()] == [f"{NAME}.zip"]   # no .part left


def test_another_error_is_blocked_at_once(tmp_path):
    songs = tmp_path / "Songs"
    songs.mkdir()
    rename, calls = failing_rename(10 ** 6, errno.ENOSPC)
    with pytest.raises(C.Blocked, match="No space left"):
        C.install(built(tmp_path / "library"), songs, tmp_path / "home", rename=rename, sleep=lambda s: None)
    assert len(calls) == 1 and list(songs.iterdir()) == []


def test_a_copy_windows_refuses_is_blocked(tmp_path, monkeypatch):
    """Controlled Folder Access, say: the first file written is refused."""
    songs = tmp_path / "Songs"
    songs.mkdir()

    def refuse(src, dst, **k):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(shutil, "copyfile", refuse)
    with pytest.raises(C.Blocked, match="writing into the Songs folder failed: Permission denied"):
        C.install(built(tmp_path / "library"), songs, tmp_path / "home", sleep=lambda s: None)
    assert list(songs.iterdir()) == []


def test_a_blocked_replace_keeps_the_older_chart(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    old = C.install(built(tmp_path / "library1"), songs, home).target
    before = contents(old)
    rename, calls = failing_rename(10 ** 6)
    with pytest.raises(C.Blocked):
        C.install(built(tmp_path / "library2", body="v2"), songs, home, replace=True, rename=rename,
                  sleep=lambda s: None)
    assert calls[0][1].endswith(".old") and calls[-1][0].endswith(".old") and calls[-1][1] == NAME   # put back
    assert contents(songs / NAME) == before and no_temporaries(songs) and not (home / "replaced").exists()


def test_a_songs_folder_with_a_space_and_umlauts(windows):
    songs = windows.c / "Users" / "Jörg" / "Documents" / "Jörg's Söngs" / "Clone Hero" / "Songs"
    songs.mkdir(parents=True)
    saved = C.set_songs_folder(windows.home, "C:\\Users\\Jörg\\Documents\\Jörg's Söngs\\Clone Hero\\Songs")
    assert saved == songs and C.songs_folder(windows.home) == (songs, "saved")
    assert json.loads((windows.home / "ui.json").read_text(encoding="utf-8"))[C.KEY] == str(songs)
    src = built(windows.home / "library", name="Jörg's Bänd - Söng (Live)")
    done = C.install(src, songs, windows.home)
    assert done.target == songs / "Jörg's Bänd - Söng (Live)" and sorted(contents(done.target)) == sorted(FILES)
    assert C.windows_path(done.target) == ("C:\\Users\\Jörg\\Documents\\Jörg's Söngs\\Clone Hero\\Songs\\"
                                           "Jörg's Bänd - Söng (Live)")
    assert C.describe(windows.home)["under_onedrive"] is False


def test_under_onedrive(tmp_path):
    root = tmp_path / "c" / "Users" / "Jorg" / "OneDrive - Contoso"
    roots = [tmp_path / "c" / "Users" / "Jorg" / "OneDrive", root]
    assert C.under_onedrive(root / "Documents" / "Clone Hero" / "Songs", roots)
    assert C.under_onedrive(root, roots)
    assert C.under_onedrive(Path(str(root).lower()) / "Documents", roots)   # drvfs and Windows ignore case
    assert not C.under_onedrive(tmp_path / "c" / "Users" / "Jorg" / "OneDriveX" / "Songs", roots)
    assert not C.under_onedrive(tmp_path / "c" / "Users" / "Jorg" / "Documents", roots)
    assert not C.under_onedrive(root / "Songs", [])


def dot_folders(songs: Path) -> list[str]:
    return sorted(p.name for p in songs.iterdir() if p.name.startswith("."))


def test_the_rename_aside_refused_three_times_then_succeeding(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(C.install(built(tmp_path / "library1"), songs, home).target)
    rename, calls = failing_rename(aside=3)
    slept = []
    done = C.install(built(tmp_path / "library2", body="v2"), songs, home, replace=True, rename=rename,
                     sleep=slept.append)
    assert [d.endswith(".old") for _, d in calls] == [True] * 4 + [False] and slept == [C.RENAME_WAIT_S] * 3
    assert contents(done.target)["song.ogg"] == b"OggSv2" and contents(done.replaced) == v1
    assert dot_folders(songs) == [] and done.note is None


def test_the_put_back_refused_three_times_then_succeeding(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(C.install(built(tmp_path / "library1"), songs, home).target)
    rename, calls = failing_rename(10 ** 6, back=3)
    slept = []
    with pytest.raises(C.Blocked) as e:
        C.install(built(tmp_path / "library2", body="v2"), songs, home, replace=True, rename=rename,
                  sleep=slept.append)
    assert e.value.old is None and "putting the older chart back" not in e.value.why
    assert [c[0].endswith(".old") for c in calls].count(True) == 4 and len(slept) == 9 + 3
    assert sorted(p.name for p in songs.iterdir()) == [NAME] and contents(songs / NAME) == v1


def test_a_move_to_replaced_that_fails_still_installs_with_a_note(tmp_path, monkeypatch):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(C.install(built(tmp_path / "library1"), songs, home).target)

    def refused(src, dst):
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(shutil, "move", refused)
    done = C.install(built(tmp_path / "library2", body="v2"), songs, home, replace=True, now=1_700_000_000)
    [old] = dot_folders(songs)
    assert old.endswith(".old") and contents(songs / old) == v1 and contents(done.target)["song.ogg"] == b"OggSv2"
    assert done.replaced is None and done.note.startswith(f"the older chart stays in {songs / old}: moving it into "
                                                          f"{home / 'replaced'} failed (Input/output error)")
    # the next install of that name moves it to replaced/, as the replace would have
    monkeypatch.undo()
    v2 = contents(done.target)
    done = C.install(built(tmp_path / "library3", body="v3"), songs, home, replace=True, now=1_700_000_000)
    assert dot_folders(songs) == [] and contents(done.target)["song.ogg"] == b"OggSv3"
    went = sorted(p for p in (home / "replaced").rglob(NAME))
    assert sorted(contents(p)["song.ogg"] for p in went) == [b"OggSv1", b"OggSv2"]
    assert contents(done.replaced) == v2 and f"an older chart left in Songs went to " in done.note


def test_a_blocked_replace_that_cannot_put_back_names_the_old_folder(tmp_path):
    """The rename into place and the put-back both refused: the older chart stays whole in its .old folder, which
    Blocked names; the next install (a retry) puts the new chart in place and moves the .old to replaced/."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(C.install(built(tmp_path / "library1"), songs, home).target)
    rename, _ = failing_rename(10 ** 6, back=10 ** 6)
    v2 = built(tmp_path / "library2", body="v2")
    with pytest.raises(C.Blocked) as e:
        C.install(v2, songs, home, replace=True, rename=rename, sleep=lambda s: None)
    [old] = dot_folders(songs)   # the .tmp went
    assert e.value.old == songs / old and old.endswith(".old") and contents(songs / old) == v1
    assert "the rename into place was refused 10 times" in e.value.why and str(songs / old) in e.value.why
    assert "putting the older chart back was refused too" in e.value.why and not (songs / NAME).exists()
    done = C.install(v2, songs, home, now=1_700_000_000)   # "try again"
    assert sorted(p.name for p in songs.iterdir()) == [NAME] and contents(done.target)["song.ogg"] == b"OggSv2"
    assert contents(done.replaced) == v1 and done.replaced.parent.parent == home / "replaced"
    assert done.note == f"an older chart left in Songs went to {done.replaced}"


def test_our_own_leftovers_go_and_nothing_else_is_touched(tmp_path):
    """A run that stopped halfway leaves our .old and .tmp: the next install of that name moves the .old to
    replaced/ and deletes the .tmp. Another charter's, a partial copy, another song's, a name that is not ours and a
    link are left as they are."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    ours_old = built(songs, name=f".{NAME}.songcharter-0123abcd.old", body="v0")
    built(songs, name=f".{NAME}.songcharter-4567cdef.tmp", body="v1")
    keep = [built(songs, name=f".{NAME}.songcharter-89abcdef.old", charter="Harmonix"),
            built(songs, name=f".Other Song.songcharter-0123abcd.tmp"),
            built(songs, name=f".{NAME}.songcharter-xyz.tmp"),
            built(songs, name=f".{NAME}.songcharter-0123abcd.bak"),
            built(songs, name=f"{NAME}.songcharter-0123abcd.old")]
    partial = songs / f".{NAME}.songcharter-00000000.tmp"
    partial.mkdir()
    (partial / "notes.chart").write_text("x")
    link = songs / f".{NAME}.songcharter-11111111.old"
    link.symlink_to(built(tmp_path / "elsewhere", body="linked"))
    keep += [partial, link]
    before = {p: sorted(x.name for x in p.iterdir()) for p in keep}
    v0 = contents(ours_old)
    done = C.install(built(tmp_path / "library", body="v2"), songs, home, now=1_700_000_000)
    assert contents(done.target)["song.ogg"] == b"OggSv2" and contents(done.replaced) == v0
    assert sorted(p.name for p in songs.iterdir()) == sorted([NAME, *(p.name for p in keep)])
    assert {p: sorted(x.name for x in p.iterdir()) for p in keep} == before
    assert (tmp_path / "elsewhere" / NAME / "song.ogg").read_bytes() == b"OggSlinked"
    assert C.leftovers(songs, NAME) == []


# ------------------------------------------------------------------------------------------------ older charts (M5-13)

BAND, TITLE = "Imaginary Band Name", "A Made Up Song Title (Live at Nowhere)"   # made up
LONG = f"{BAND} - {TITLE}"                     # the library folder's name since M5-06 (cut at 80: whole)
V01 = "Imaginary Band Name - A Made Up Song Tit"   # v0.1.0's: its safe_name cut "Artist - Title" at 40, in a word


def long_song(root: Path, name: str = LONG, body: str = "v1", **kw) -> Path:
    return built(root, name=name, body=body, **{"song": TITLE, "artist": BAND, **kw})


def names(songs: Path) -> list[str]:
    return sorted(p.name for p in songs.iterdir())


def test_a_chart_installed_under_v010s_cut_of_the_name_is_the_older_chart(tmp_path):
    """The release gate advisor's finding 1: v0.1.0 installed the song as V01, today's name is LONG. The install
    finds V01 as the older chart (409, ours, naming it), and a replace moves it to replaced/ under its own name, so
    Clone Hero lists the song once."""
    from songcharter import cache
    from songcharter.ui.jobs import LIBRARY_NAME_MAX
    assert cache.safe_name(LONG, LIBRARY_NAME_MAX) == LONG and len(V01) == 40 and LONG.startswith(V01)
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(long_song(songs, name=V01))
    new = long_song(tmp_path / "library", body="v2")
    with pytest.raises(C.Exists) as e:
        C.install(new, songs, home)
    assert e.value.ours is True and e.value.target == songs / V01
    assert names(songs) == [V01] and contents(songs / V01) == v1 and not (home / "replaced").exists()
    done = C.install(new, songs, home, replace=True, now=1_700_000_000)
    assert names(songs) == [LONG] and contents(done.target) == contents(new)
    stamp = done.replaced.parent.name
    assert done.replaced == home / "replaced" / stamp / V01 and contents(done.replaced) == v1 and done.note is None


@pytest.mark.parametrize("make", ["another charter", "no report.json", "a link to ours", "hidden"])
def test_the_same_song_in_a_folder_without_our_marks_is_never_touched(tmp_path, make):
    """A person's folder under v0.1.0's cut of the name, holding the same song (name and artist) but not our marks,
    stays as it is, as does a link to one of ours and a hidden folder (a leading dot); the install goes ahead
    without asking."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    if make == "another charter":
        other = long_song(songs, name=V01, charter="Made Up Charter")
    elif make == "no report.json":
        other = long_song(songs, name=V01)
        (other / "report.json").unlink()
    elif make == "a link to ours":
        other = songs / V01
        other.symlink_to(long_song(tmp_path / "elsewhere"))
    else:
        other = long_song(songs, name=f".{V01}")
    before = contents(other)
    done = C.install(long_song(tmp_path / "library", body="v2"), songs, home)
    assert done.replaced is None and done.note is None and not (home / "replaced").exists()
    done = C.install(long_song(tmp_path / "library2", body="v3"), songs, home, replace=True)   # over the v2 just in
    assert done.replaced.name == LONG and contents(done.replaced)["song.ogg"] == b"OggSv2" and done.note is None
    assert names(songs) == sorted([LONG, other.name]) and contents(other) == before
    assert [p.name for p in (home / "replaced").glob("*/*")] == [LONG]
    assert make != "a link to ours" or other.is_symlink()


@pytest.mark.parametrize("song, artist, folder", [
    ("A Made Up Song Tithe", BAND, V01),                    # another song v0.1.0 cut to the same name
    ("A Made Up Song Title (Studio)", BAND, f"{BAND} - A Made Up Song Title (Studio)"),
    (TITLE, "Another Made Up Band", f"Another Made Up Band - {TITLE}"),
    (TITLE, None, V01),                                     # no artist line: not a song.ini of ours to match
    ("", BAND, V01),                                        # no name
])
def test_another_song_of_ours_is_never_touched(tmp_path, song, artist, folder):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    other = built(songs, name=folder, song=song, artist=artist)
    before = contents(other)
    done = C.install(long_song(tmp_path / "library", body="v2"), songs, home)   # no 409: nothing to replace
    assert done.replaced is None and names(songs) == sorted([LONG, folder]) and contents(other) == before
    done = C.install(long_song(tmp_path / "library2", body="v3"), songs, home, replace=True)
    assert contents(other) == before and names(songs) == sorted([LONG, folder])
    assert [p.name for p in (home / "replaced").glob("*/*")] == [LONG]   # the first install's, only


def test_the_same_names_chart_and_older_ones_under_other_names_all_go(tmp_path):
    """songs/LONG of ours, v0.1.0's V01 and a copy of ours the person renamed (its song.ini in other case and
    spacing), all the same song and as built: the 409 names LONG; the replace moves all three to replaced/, LONG's
    first (the answer's `replaced`), the others named in the note."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    olds = {n: contents(chart(songs, None, name=n, body=body, song=song, artist=artist)) for n, body, song, artist in (
        (LONG, "v1", TITLE, BAND), (V01, "v0", TITLE, BAND),
        ("My copy", "v-1", TITLE.lower(), " imaginary  BAND name "))}
    new = long_song(tmp_path / "library", body="v2")
    with pytest.raises(C.Exists) as e:
        C.install(new, songs, home)
    assert e.value.target == songs / LONG and e.value.ours is True and names(songs) == sorted(olds)
    done = C.install(new, songs, home, replace=True, now=1_700_000_000)
    assert names(songs) == [LONG] and contents(done.target) == contents(new)
    stamp = home / "replaced" / done.replaced.parent.name
    assert done.replaced == stamp / LONG and {p.name: contents(p) for p in stamp.iterdir()} == olds
    assert done.note == (f"another older chart of this song, {V01}, went to {stamp / V01}; another older chart of "
                         f"this song, My copy, went to {stamp / 'My copy'}")


def test_a_name_that_differs_only_in_case_is_the_target_where_case_is_ignored(tmp_path, monkeypatch):
    """On ext4 a folder of ours named as LONG but for case is another folder, an older chart; on drvfs (case
    ignored: samefile says so) it is songs/LONG itself, which the install's own replace deals with."""
    songs = tmp_path / "Songs"
    songs.mkdir()
    variant = long_song(songs, name=LONG.lower())
    new = long_song(tmp_path / "library", body="v2")
    assert C.older_charts(songs, new) == [variant]
    monkeypatch.setattr(os.path, "samefile", lambda a, b: Path(a).name.lower() == Path(b).name.lower())
    assert C.older_charts(songs, new) == []
    monkeypatch.setattr(os.path, "samefile", lambda a, b: False)
    assert C.older_charts(songs, new) == [variant]


def test_an_older_chart_windows_will_not_let_go_stays_with_a_note(tmp_path):
    """The new chart is in place; V01 cannot be renamed aside (EBUSY, every try): it stays whole, and the note says
    Clone Hero lists the song twice until it is deleted."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(long_song(songs, name=V01))

    def rename(src, dst):
        if Path(src).name == V01:
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        os.rename(src, dst)

    slept = []
    done = C.install(long_song(tmp_path / "library", body="v2"), songs, home, replace=True, rename=rename,
                     sleep=slept.append)
    assert names(songs) == sorted([LONG, V01]) and contents(songs / V01) == v1 and done.replaced is None
    assert contents(done.target)["song.ogg"] == b"OggSv2" and len(slept) == C.RENAME_TRIES - 1
    assert done.note == (f"moving an older chart of this song aside was refused {C.RENAME_TRIES} times in about 5 s: "
                         f"{os.strerror(errno.EBUSY)}: it stays in {songs / V01}, and Clone Hero lists the song twice "
                         "until that folder is deleted")


def test_an_older_chart_whose_move_fails_is_a_leftover_the_next_install_clears(tmp_path, monkeypatch):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1 = contents(long_song(songs, name=V01))

    def refused(src, dst):
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(shutil, "move", refused)
    done = C.install(long_song(tmp_path / "library", body="v2"), songs, home, replace=True, now=1_700_000_000)
    [aside] = dot_folders(songs)
    assert aside.startswith(f".{LONG}.songcharter-") and aside.endswith(".old") and contents(songs / aside) == v1
    assert names(songs) == sorted([LONG, aside]) and done.replaced is None
    assert done.note == (f"an older chart of this song stays in {songs / aside}: moving it into {home / 'replaced'} "
                         "failed (Input/output error); the next install of this song tries again")
    monkeypatch.undo()
    v2 = contents(done.target)
    done = C.install(long_song(tmp_path / "library2", body="v3"), songs, home, replace=True, now=1_700_000_000)
    assert names(songs) == [LONG] and contents(done.target)["song.ogg"] == b"OggSv3"
    went = sorted(contents(p)["song.ogg"] for p in (home / "replaced").rglob(LONG))
    assert went == [b"OggSv1", b"OggSv2"] and "an older chart left in Songs went to " in done.note


# ------------------------------------------------------------------------------------------------ what is there already

A, B = "a" * 16, "b" * 16   # two song files


def chart(root: Path, song_file: str | None, **kw) -> Path:
    """A song folder as one is built now: report.json with the song file's id and the other files' SHA-256."""
    folder = built(root, **{"artist": "Zorp Blen", **kw})
    files = {p.name: file_sha256(p) for p in folder.iterdir() if p.name != "report.json"}
    (folder / "report.json").write_text(json.dumps({"pipeline": {"song": song_file}, "files": files,
                                                    "gate": {"ok": True}}), encoding="utf-8")
    return folder


def tree(folder: Path) -> dict:
    """Every path under a folder with its bytes and its time."""
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for p in sorted(folder.rglob("*"))}


def asked(src: Path, songs: Path, home: Path, **kw) -> tuple:
    with pytest.raises(C.Exists) as e:
        C.install(src, songs, home, **kw)
    return e.value.target.name, e.value.ours, e.value.relation, e.value.edited


def test_the_same_chart_again_asks_nothing_and_writes_nothing(tmp_path):
    """The very chart that is in Clone Hero, installed again (replace or not): `already`, with the Songs folder as it
    was to the byte and the time, and nothing in replaced/. So for a chart an earlier version installed (no record:
    it is made then), one with a file of the person's beside it, and one under another name (breaks: no `holds`; a
    `holds` of notes.chart alone, which calls a chart with another picture the same)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    src = chart(tmp_path / "library", A)
    target = C.install(src, songs, home, chart=f"{A}:{NAME}").target
    (target / "video.mp4").write_bytes(b"his own")
    before, record = tree(songs), C.installs(home)
    for replace in (False, True):
        done = C.install(src, songs, home, replace=replace, chart=f"{A}:{NAME}")
        assert (done.target, done.already, done.replaced, done.note) == (target, True, None, None)
    assert tree(songs) == before and not (home / "replaced").exists() and C.installs(home) == record
    (home / "state" / "installed.json").unlink()
    target.rename(songs / "Renamed")
    assert C.install(src, songs, home, chart=f"{A}:{NAME}").target == songs / "Renamed"
    assert C.installs(home)[str(songs / "Renamed")]["notes"] == file_sha256(src / "notes.chart")
    notes = (src / "notes.chart").read_bytes()
    (src / "notes.chart").write_bytes(notes[:-2] + b"~\n")   # another chart of the same size
    assert asked(src, songs, home)[:3] == ("Renamed", True, "same")
    (src / "notes.chart").write_bytes(notes)
    (src / "album.jpg").write_bytes(b"another picture")
    assert asked(src, songs, home)[:3] == ("Renamed", True, "same")


def test_the_same_chart_again_moves_out_an_older_one_left_hidden(tmp_path, monkeypatch):
    """An older chart left hidden in Songs, as its move to replaced/ found no room: the same chart installed again is
    `already`, and moves it out and says where; with still no room it says that it stays (break: no _tidy there)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    v1, new = contents(C.install(chart(tmp_path / "l1", A), songs, home).target), chart(tmp_path / "l2", A, body="v2")

    def full(src, dst):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    monkeypatch.setattr(shutil, "move", full)
    C.install(new, songs, home, replace=True)
    [old] = dot_folders(songs)
    done = C.install(new, songs, home)
    assert done.already and done.replaced is None and done.note.startswith(f"an older chart stays in {songs / old}: ")
    monkeypatch.undo()
    done = C.install(new, songs, home)
    assert done.already and names(songs) == [NAME] and contents(done.replaced) == v1
    assert done.note == f"an older chart left in Songs went to {done.replaced}"


def test_another_file_of_the_song_and_another_song_can_be_kept_beside(tmp_path):
    """Two files of one song, and two songs whose folders have one name: each is asked about for what it is, Keep both
    puts it beside as "<name> (2)", and a later version of either replaces its own folder alone. Another song is never
    replaced, whatever is asked (breaks: `relation` always "same"; keep_both taking songs/<name>; `_place` replacing
    every folder of the song)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    one, two = chart(tmp_path / "l1", A), chart(tmp_path / "l2", B, body="live")
    other = chart(tmp_path / "l3", "c" * 16, body="other", song="Quiv Dree Two")
    C.install(one, songs, home)
    assert asked(two, songs, home) == (NAME, True, "file", False)
    assert C.install(two, songs, home, keep_both=True).target.name == f"{NAME} (2)"
    assert asked(other, songs, home) == (NAME, True, "other", False)
    before = tree(songs)
    assert asked(other, songs, home, replace=True, edited=True) == (NAME, True, "other", False)
    assert tree(songs) == before
    assert C.install(other, songs, home, keep_both=True).target.name == f"{NAME} (3)"
    for src, folder in ((one, NAME), (two, f"{NAME} (2)"), (other, f"{NAME} (3)")):
        assert C.holds(songs / folder, src) and C.install(src, songs, home).already
    # a later version of each goes where its earlier one is, and only that one moves out
    later = ((B, "Quiv Dree", f"{NAME} (2)"), ("c" * 16, "Quiv Dree Two", f"{NAME} (3)"), (A, "Quiv Dree", NAME))
    for i, (sid, song, folder) in enumerate(later):
        newer = chart(tmp_path / f"n{i}", sid, body=f"newer {i}", song=song)
        assert asked(newer, songs, home) == (folder, True, "same", False)
        done = C.install(newer, songs, home, replace=True)
        assert done.target == songs / folder and done.replaced.name == folder and C.holds(songs / folder, newer)
    assert names(songs) == [NAME, f"{NAME} (2)", f"{NAME} (3)"] and len(list((home / "replaced").glob("*/*"))) == 3
    # a third file of the song: Replace is for the one it was asked about
    third = chart(tmp_path / "l4", "d" * 16, body="third")
    assert asked(third, songs, home) == (NAME, True, "file", False)
    assert C.install(third, songs, home, replace=True).target == songs / NAME
    assert names(songs) == [NAME, f"{NAME} (2)", f"{NAME} (3)"]


def test_a_folder_of_another_maker_can_be_kept_beside_and_is_never_touched(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    before = contents(built(songs, charter="Someone"))
    src = chart(tmp_path / "library", A)
    assert asked(src, songs, home, replace=True) == (NAME, False, None, None)
    assert C.install(src, songs, home, keep_both=True).target == songs / f"{NAME} (2)"
    assert contents(songs / NAME) == before and C.install(src, songs, home).already


def test_a_chart_changed_by_hand_is_not_replaced_without_the_word(tmp_path):
    """A chart in Songs edited by hand (Moonscraper): Exists says so, `replace` alone is refused again, and `edited`
    lets it go, whole, to replaced/. Known from the record of the install, else from the build's own list of its files;
    a chart with neither (from before the list) says None and is replaced as before. A file added is a change too
    (breaks: no check of `edited` in _place; changed_by_hand without as_built)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    new = chart(tmp_path / "new", A, body="v2")
    for i, (change, record) in enumerate((("notes.chart", True), ("notes.chart", False), ("mine.txt", True))):
        target = C.install(chart(tmp_path / f"v{i}", A, body=f"v1 {i}"), songs, home, replace=True).target
        assert asked(new, songs, home) == (NAME, True, "same", False)
        if not record:
            (home / "state" / "installed.json").unlink()
        (target / change).write_text("his notes", encoding="utf-8")
        before = contents(target)
        assert asked(new, songs, home) == (NAME, True, "same", True)
        assert asked(new, songs, home, replace=True) == (NAME, True, "same", True) and contents(target) == before
        done = C.install(new, songs, home, replace=True, edited=True, now=1_700_000_000 + i)
        assert contents(done.replaced) == before and C.holds(target, new)
    shutil.rmtree(songs / NAME)
    (home / "state" / "installed.json").unlink()
    built(songs, artist="Zorp Blen")
    assert asked(new, songs, home) == (NAME, True, "same", None)
    assert C.install(new, songs, home, replace=True).replaced is not None


MINE = "My easy version"


@pytest.mark.parametrize("mine, first, stays", [
    ("changed", "as built", "was"), ("not known", "as built", "may have been"), ("as built", "as built", None),
    ("changed", "changed", "was"), ("as built", "changed", None)])
def test_replace_takes_out_what_the_question_names_and_no_other_changed_chart(tmp_path, mine, first, stays):
    """Two charts of one song file in Songs, the plain-named one and the person's copy under a name of his own: the
    question is about the plain-named one, `edited` too; Replace takes his copy out with it only when nobody changed
    it, else it stays as it is and the note says so (breaks: every chart of the song replaced; `edited` True for the
    chart named when only the other one was changed; the note left out)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    named = C.install(chart(tmp_path / "v1", A), songs, home).target
    shutil.copytree(named, songs / MINE)
    if mine == "not known":   # as v0.5.1 wrote it: no list of the files
        (songs / MINE / "report.json").write_text(json.dumps({"pipeline": {"song": A}}), encoding="utf-8")
    for state, folder in ((mine, songs / MINE), (first, named)):
        if state != "as built":
            (folder / "notes.chart").write_text("his notes", encoding="utf-8")
    his, new = contents(songs / MINE), chart(tmp_path / "v2", A, body="v2")
    assert asked(new, songs, home) == (NAME, True, "same", first == "changed")
    if first == "changed":
        assert asked(new, songs, home, replace=True) == (NAME, True, "same", True)
    done = C.install(new, songs, home, replace=True, edited=first == "changed")
    assert done.target == named and C.holds(named, new) and done.replaced.name == NAME
    if stays:
        assert contents(songs / MINE) == his and names(songs) == [MINE, NAME]
        assert done.note == f"another chart of this song, {MINE}, stays in Clone Hero: it {stays} changed by hand"
    else:
        assert names(songs) == [NAME] and contents(done.replaced.with_name(MINE)) == his and MINE in done.note
    assert C.install(new, songs, home).already


def test_the_song_file_of_a_chart(tmp_path):
    """song_id: the plain field, or the end of the work folder's name in the config's path (a chart from before the
    field, whichever separator); relation falls back to the name and the artist when either chart has none."""
    folder = chart(tmp_path / "x", A)
    assert C.song_id(folder) == A
    for audio, want in ((f"/home/me/cache/work/Quiv-{B}/decode.wav", B), (f"C:\\w\\Quiv-{B}\\decode.wav", B),
                        ("decode.wav", None), ("/work/quiv/decode.wav", None), (7, None)):
        (folder / "report.json").write_text(json.dumps({"config": {"audio": audio}, "pipeline": {"seed": 0}}),
                                            encoding="utf-8")
        assert C.song_id(folder) == want, audio
    for text in ("no json", "[]", "{}"):
        (folder / "report.json").write_text(text, encoding="utf-8")
        assert C.song_id(folder) is None
    assert C.relation(chart(tmp_path / "y", A), folder) == "same"   # nothing says otherwise: asked as before
    assert C.relation(chart(tmp_path / "z", A, song="Another"), folder) == "other"
    assert C.relation(chart(tmp_path / "w", B, song="Another"), chart(tmp_path / "v", B)) == "same"


# ------------------------------------------------------------------------------------------------ the record

def test_in_clone_hero_is_what_is_really_there(tmp_path):
    """The lists' mark: "in" for the chart whose notes are there, "changed" once its notes.chart was changed in Songs,
    None for another version of the song, another song file, a folder deleted since, or another Songs folder. A
    notes.chart written again as it was is still "in" (breaks: no look at the folder; the time alone)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    one, two = chart(tmp_path / "l1", A), chart(tmp_path / "l2", B, body="two", song="Two", name="Two")
    notes = {f: file_sha256(f / "notes.chart")[:16] for f in (one, two)}
    assert C.in_clone_hero(home, songs)(A, notes[one]) is None
    C.install(one, songs, home)
    C.install(two, songs, home)
    look = C.in_clone_hero(home, songs)
    assert (look(A, notes[one]), look(B, notes[two]), look(B, notes[one]), look(A, "0" * 16), look(A, None)) == (
        "in", "in", None, None, None)
    assert C.in_clone_hero(home, tmp_path)(A, notes[one]) is None and C.in_clone_hero(home, None)(A, notes[one]) is None
    there = songs / NAME / "notes.chart"
    text = there.read_bytes()
    there.write_bytes(text)
    os.utime(there, ns=(1, 1))
    assert C.in_clone_hero(home, songs)(A, notes[one]) == "in"
    there.write_bytes(text + b"\n")
    assert C.in_clone_hero(home, songs)(A, notes[one]) == "changed"
    # a delete that stopped half way: the chart without its sound is not in the game (break: notes.chart alone asked)
    (songs / "Two" / "song.ogg").unlink()
    assert C.in_clone_hero(home, songs)(B, notes[two]) is None
    shutil.rmtree(songs / "Two")
    assert C.in_clone_hero(home, songs)(B, notes[two]) is None
    # the next install takes the deleted folder out of the record; one on a drive that is not there today stays
    away = tmp_path / "away" / "Songs"
    away.mkdir(parents=True)
    C.install(two, away, home)
    away.parent.rename(tmp_path / "unplugged")
    C.install(chart(tmp_path / "l3", A, body="v2"), songs, home, replace=True, edited=True)
    assert set(C.installs(home)) == {str(songs / NAME), str(away / "Two")}


def test_a_record_that_is_behind_is_put_right_by_the_next_install(tmp_path, monkeypatch):
    """The same fix made in Songs and in the library, or a replace whose record was not written: Install says `already`,
    and the lists say "in" after it (break: recorded again only for another chart id)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    src, cid = chart(tmp_path / "l1", A), f"{A}:{NAME}"
    target = C.install(src, songs, home, chart=cid).target
    for folder in (src, target):
        (folder / "notes.chart").write_text("the same fix", encoding="utf-8")

    def mark(folder):
        return C.in_clone_hero(home, songs)(A, file_sha256(folder / "notes.chart"))

    assert mark(src) is None and C.install(src, songs, home, chart=cid).already and mark(src) == "in"
    new = chart(tmp_path / "l2", A, body="v2")
    with monkeypatch.context() as m:
        m.setattr(C, "record_install", lambda *a: None)
        C.install(new, songs, home, replace=True, edited=True, chart=cid)
    assert mark(new) is None and C.install(new, songs, home, chart=cid).already and mark(new) == "in"


def test_a_record_that_cannot_be_read_or_written_costs_no_install(tmp_path):
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    (home / "state" / "installed.json.part").mkdir(parents=True)   # a write of it fails
    src = chart(tmp_path / "library", A)
    (home / "state" / "installed.json").write_text("[1]", encoding="utf-8")
    assert C.install(src, songs, home).target == songs / NAME
    assert C.installs(home) == {} and C.install(src, songs, home).already


# ------------------------------------------------------------------------------------------------ a full drive, a name

@pytest.mark.parametrize("err, full", [(errno.ENOSPC, True), (errno.EDQUOT, True), (errno.EACCES, False)])
def test_a_full_drive_is_not_a_blocked_one(tmp_path, monkeypatch, err, full):
    """The copy or a rename that finds no room: Blocked with `full`, the temporary folder gone and the chart that was
    there still there (break: `full` left out of the copy's or of retry's)."""
    home, songs = tmp_path / "home", tmp_path / "Songs"
    songs.mkdir()
    C.install(chart(tmp_path / "l1", A), songs, home)
    before, new = tree(songs), chart(tmp_path / "l2", A, body="v2")

    def refuse(*a):
        raise OSError(err, os.strerror(err))

    with pytest.raises(C.Blocked) as e:
        C.install(new, songs, home, replace=True, rename=refuse, sleep=lambda s: None)
    assert e.value.full is full
    monkeypatch.setattr(shutil, "copyfile", refuse)
    with pytest.raises(C.Blocked) as e:
        C.install(new, songs, home, replace=True)
    assert e.value.full is full and tree(songs) == before


def test_an_older_charts_paths_lose_the_name_on_the_way_out(tmp_path, monkeypatch):
    """A chart from before report.json's paths were shortened: the copy in Songs and the zip hold no account name (the
    Linux home's, a Windows profile's), report.json still reads, the chart in the library is as it was, and the same
    chart again is still `already` (breaks: copy_contents alone; zip_folder writing the file as it is)."""
    home, songs = tmp_path / "zqxhome", tmp_path / "Songs"
    songs.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    src = built(home / "library")
    paths = [f"{home}/cache/work/Quiv-{A}/decode.wav", "/".join(("C:", "Users", "zqxwin", "Music", "x"))]
    (src / "report.json").write_text(json.dumps({"config": {"audio": paths[0]}, "folder": paths[1], "é": "ü"},
                                                ensure_ascii=False), encoding="utf-8")
    before = contents(src)
    target = C.install(src, songs, home).target
    with zipfile.ZipFile(C.export_zip(src, home)) as z:
        zipped = {n.split("/")[1]: z.read(n) for n in z.namelist()}
    for got in (contents(target), zipped):
        assert sorted(got) == sorted(before) and not any(b"zqx" in data for data in got.values())
        assert json.loads(got["report.json"]) == {"config": {"audio": f"~/cache/work/Quiv-{A}/decode.wav"},
                                                  "folder": "C:/Users/<user>/Music/x", "é": "ü"}
    assert contents(src) == before and C.song_id(target) == A and C.install(src, songs, home).already
