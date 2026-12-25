"""The install's second half (M4-03), run by packaging/linux/install.sh in the environment uv made: Node,
scan-chart, autochart's engine with its models (and, on a GPU lane, onnxruntime-node's CUDA provider), the
pipeline's models, the new guitar and bass engine, then runtime.json and doctor.json.

    python -m songcharter.runtime setup --home H --app A --lane cpu|cu126|cu132 --lane-reason TEXT
    python -m songcharter.runtime check --home H          # verifies what setup made, downloading nothing

  * **The layout.** H ($SONGCHARTER_HOME, ~/.local/share/songcharter) holds runtime/: node/ (Node 24.19.0),
    scan-chart/ (scan.cjs and its node_modules), autochart/ (src/, the engine at its pinned commit; models/; our
    driver ac_headless.cjs and its node_modules; src3/ and models3/, the new engine's), runtime.json, and state/ (downloads in progress, install.done). The
    pipeline's models go to the per-user cache, ~/.cache/songcharter/models (hf/ for the hub's, adtof/), where the
    pipeline looks for them.
  * **Rerunnable.** Each step first checks its result (a version, a stamp, every file's size and SHA-256) and is done
    at once when it is there. Otherwise it makes it again through a `.part` file or folder renamed into place last, so
    a run cut off anywhere leaves nothing half made that counts as made; `fetch` resumes a download. npm's packages
    are made in a folder beside the one in use and swapped in whole (`_npm_ci`), so a failed update leaves the older
    ones working; a hub model or ADTOF's weights that are not as their hash says are deleted and downloaded again.
    uv has no such care: `packages ENVIRONMENT` prints what of it is not whole (`damaged_packages`) for install.sh.
  * **A lost line and a lost host** (order 9). Each file of songcharter's own has a list of addresses (the _URLS below),
    one size and one hash for all of them: `fetch` goes on to the next when one is gone, broken or wrong, and gives up
    on a dropping line only after ATTEMPTS tries in a row that bring nothing new. When every address says the file is
    gone, or gives another file twice, no rerun can help, so the last line says to look for a newer version (Gone)
    instead of "Run the same command again".
  * **runtime.json** is written last, atomically, once every step has its result: the launcher (launch.py) reads it,
    so a first install that has not finished is never taken for one that has. An update leaves the older one's until
    then: the launcher still starts songcharter, and the page and doctor say that the update did not finish
    (its "songcharter" is not the code's version). doctor.json follows, with the launcher's environment.
  * **autochart's archive** is GitHub's zip of the pinned commit. Its bytes are not promised stable, so the zip is not
    hashed: every file in it is checked against the app's packaging/autochart/engine-files.sha256 (path, size and
    SHA-256; none missing, none extra). $SONGCHARTER_AUTOCHART_URL names a mirror of the same archive (a machine that
    cannot reach GitHub's archives, such as the dev container); the check makes a mirror unable to change a byte.
  * **The CUDA provider**, two libraries npm's package leaves out, is in the NuGet package onnxruntime-node's own
    installer would fetch (Microsoft.ML.OnnxRuntime.Gpu.Linux 1.27.0, 212 MB). That installer neither resumes nor
    retries, and exits 0 when the line drops, so the package comes through `fetch` (its own size and hash) and the two
    libraries out of it, each checked too. They are kept in runtime/cuda-provider and hard-linked into node_modules,
    which `npm ci` empties whenever its lock changes. On the cpu lane they are removed; on cu126 they are installed
    too, though they need CUDA 13 (cu132) to load, so the switch to cu132 after a driver update downloads less.
  * **allin1's folds** are a part an install can do without: gone from the hub, they are a warning that says what
    is lost (runtime.json's `warnings`, doctor's notes and install.sh's closing summary), not a failed install.
  * **The new engine**, Fretformer 3 for guitar and bass, charts when nobody chooses, since 0.6.0; the one from 0.5
    stands beside it for one more release. It is autochart's program at a newer commit (src3/) and its models (models3/,
    1 GB), pinned by the app's packaging/autochart/engine3-files.sha256 and models3-files.sha256, sharing Node and
    onnxruntime-node. It is the last step and may fail for any reason: the install then ends well with the older
    engine, says what is missing (`warnings`, and `engine3` in runtime.json: {"ready", "missing"}), and the next run
    fetches only that. Until then the page charts with the older engine and says so, and `songcharter chart` stops and
    names both ways on. $SONGCHARTER_AUTOCHART3_URL is a mirror of its archive, as $SONGCHARTER_AUTOCHART_URL is of the
    other's.
  * **Exit status** of setup: 0 ok; 1 doctor found problems (doctor.json lists them); 2 a step failed (`songcharter:
    <step> failed: <one line>. Run the same command again to continue.`, or Gone's words, also written to
    $SONGCHARTER_FAILURE when install.sh sets it); 3 a bug, with its traceback and that line. check: 0, or 2 with each
    step that failed.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import errno
import functools
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.error
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

from .errors import SongcharterError, ToolError
from .updates import REPO

LANES = ("cpu", "cu126", "cu132")
GPU_LANES = ("cu126", "cu132")
NODE_VERSION = "24.19.0"      # autochart's own pin (its scripts/runtime-artifacts.json), as the SHA-256 and size
NODE_FILE = f"node-v{NODE_VERSION}-linux-x64.tar.gz"
# Every _URLS is a file's addresses in the order they are tried: ones its publisher runs, seen to serve the pinned bytes
# (2026-12-24). A copy anywhere else is one more line here; the size and hash are the same for all, so an address cannot
# change a byte. (ADTOF's are in engines/adtof.py; the hub's models have the hub alone.)
NODE_URLS = (f"https://nodejs.org/dist/v{NODE_VERSION}/{NODE_FILE}",)
NODE_SHA256 = "f625d97cd707df4ff96254916fbc5ff014f09c09effe5a1e0ca8f6d41a8789d4"
NODE_SIZE = 57_409_532
AUTOCHART_COMMIT = "b5a41e8e44db84d4c7288c946cf35aa2264dcbf5"   # packaging/autochart/make_engine_list.py's
AUTOCHART_URLS = (f"https://github.com/dvar0/autochart/archive/{AUTOCHART_COMMIT}.zip",)
ENGINE_LIST = "packaging/autochart/engine-files.sha256"          # in the app folder
DRIVER_FILES = ("ac_headless.cjs", "package.json", "package-lock.json")   # from the app's eval/tools/autochart
SCAN_FILES = ("scan.cjs", "package.json", "package-lock.json")            # from the app's tools/scan-chart
MODELS_COMPONENT = "fretformer-2-onnx"   # in the engine's catalog.json: Fretformer 2, as fetch_models.sh fetches it
MODELS_URLS = (   # folders: each file's path in the catalog follows
    "https://huggingface.co/Dvaro/autochart-models/resolve/8a88855d745f0b508f68ac606d7cbdac2878c87d",)
# The new engine, Fretformer 3 (step_engine3), beside the one above in the same folder: its program in src3/, its models
# in models3/; Node and onnxruntime-node are shared. Both lists are packaging/autochart/make_engine_list.py's.
AUTOCHART3_COMMIT = "ced7d2aa2e259afe7066792d9693fb4859a5e28e"
AUTOCHART3_URLS = (f"https://github.com/dvar0/autochart/archive/{AUTOCHART3_COMMIT}.zip",)
ENGINE3_LIST = "packaging/autochart/engine3-files.sha256"    # every file of src3/
MODELS3_LIST = "packaging/autochart/models3-files.sha256"    # every file of models3/, the licence texts too
_AUDIO3 = ("https://huggingface.co/Dvaro/autochart-audio/resolve/281029d5adc4edb099aadabb151fe74e37e998d9",)
_PARTS3 = ("https://huggingface.co/Dvaro/fretformer-3/resolve/3776d0f0152b0dcf79ff202dde3dca71a49461d9",)
MODELS3_URLS = {   # models3/'s folders -> theirs: each file's path in the list follows
    "melsplit-1": _AUDIO3, "mel-80-1": _AUDIO3, "md-beat-1": _AUDIO3, "f3-guitar-1": _PARTS3, "f3-bass-1": _PARTS3}
ENGINE3_NAMES = {   # what a person reads for src3/ and each folder of models3/
    "src3": "program", "melsplit-1": "model that separates the instruments", "mel-80-1": "listening model",
    "md-beat-1": "beat model", "f3-guitar-1": "guitar model", "f3-bass-1": "bass model", "licenses": "licence texts"}
ORT_BIN = "node_modules/onnxruntime-node/bin/napi-v6/linux/x64"   # in runtime/autochart
# the CUDA provider's NuGet package, as onnxruntime-node's script/install-metadata.js names it (tests/test_runtime.py
# compares the two: another onnxruntime-node needs another package, size and hashes here)
ORT_VERSION = "1.27.0"
PROVIDER_PACKAGE = "Microsoft.ML.OnnxRuntime.Gpu.Linux"
PROVIDER_URLS = (   # NuGet's package store, then its website's download, which another host serves
    f"https://api.nuget.org/v3-flatcontainer/{PROVIDER_PACKAGE.lower()}/{ORT_VERSION}/"
    f"{PROVIDER_PACKAGE.lower()}.{ORT_VERSION}.nupkg",
    f"https://www.nuget.org/api/v2/package/{PROVIDER_PACKAGE}/{ORT_VERSION}")
PROVIDER_SHA256 = "b3c00b65eabf9d17ee038f49fae4f126cd28c0ccfc91deab556307497c71ee7b"
PROVIDER_SIZE = 211_908_180
PROVIDER_IN_PACKAGE = "runtimes/linux-x64/native"
PROVIDER = {"libonnxruntime_providers_cuda.so":     # each library's SHA-256 and size
                ("0d3171e422fc7b554cb05af69009b519beec03d6084ebe924782307b29338f39", 251_623_184),
            "libonnxruntime_providers_shared.so":
                ("c6a12593396095f5670160e284c35d1700b7708cf3037b7042e2a5200ccae772", 14_632)}
# the package's third library, which nothing uses: never taken out; one its installer left (0.5.1 and older) goes on
# the cpu lane
PROVIDER_OTHER = ("libonnxruntime_providers_tensorrt.so",)
MB, GB = 10 ** 6, 10 ** 9
STAMP = ".songcharter-npm"   # in a folder npm ci filled: its lock's SHA-256 and Node's version
NPM_CI = ("ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund")   # no audit or funding request either
PROGRESS_BYTES = 50 * 10 ** 6   # fetch prints a line every 50 MB
TIMEOUT_S = 60.0                # fetch's socket timeout
ATTEMPTS = 4                    # fetch's tries in a row that bring nothing new, each resuming the last
KEPT_BYTES = 10 ** 5            # a try that adds this much to the .part is not counted: the line drops, but it works
RETRY_PAUSE_S = 2.0             # the pause before retry n is n times this
KEEP_FREE = GB                  # what the new engine's download leaves free on the disk
HUB_CHUNK = 1 << 16             # the hub's client writes this much at a time (hub_settings)
# the answers that say the file is gone, or closed to us, for good: 451 is a legal takedown's (GitHub's for one)
GONE_CODES = (401, 403, 404, 410, 451)
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
GONE = ("this version of songcharter can no longer be installed, because a file it needs was removed or changed by its "
        f"publisher. Look for a newer version at {RELEASES_PAGE}")


class StepFailed(ToolError):
    """A step that could not make its result: the message is its one line."""


class Refused(StepFailed):
    """An address that answered with one of GONE_CODES."""


class DiskFull(StepFailed):
    """Too little free disk for a download that the install can do without; `disk`: which one, as a person reads it."""

    def __init__(self, message: str, disk: str):
        super().__init__(message)
        self.disk = disk


class Gone(StepFailed):
    """A file no address has any more: running the same command again cannot help, so main() does not say to. The
    addresses and their answers are said before it is raised."""

    def __init__(self):
        super().__init__(GONE)


def _say(text: str) -> None:
    print(text, flush=True)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def file_ok(path: Path, sha: str | None, size: int | None = None) -> bool:
    """Whether `path` is a file of that size and SHA-256 (each None is not checked)."""
    try:
        if not path.is_file() or (size is not None and path.stat().st_size != size):
            return False
    except OSError:
        return False
    return sha is None or file_sha256(path) == sha


def offline() -> bool:
    return os.environ.get("SONGCHARTER_OFFLINE") == "1"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _write_json(path: Path, data: dict) -> None:
    """`path` written atomically: through path.part and os.replace."""
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, path)


def _rmtree(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


# ------------------------------------------------------------------------------------------------ fetch

def _total(response, have: int) -> int | None:
    """The whole file's size from a response to a request that starts at `have`."""
    m = re.match(r"bytes \d+-\d+/(\d+)", response.headers.get("Content-Range") or "")
    if m:
        return int(m.group(1))
    length = response.headers.get("Content-Length")
    return have + int(length) if length and length.isdigit() else None


def download_part(url: str, part: Path | str, size: int | None = None, *, name: str | None = None,
                  say: Callable[[str], None] = _say, attempts: int = ATTEMPTS, timeout: float = TIMEOUT_S,
                  pause: Callable[[float], None] = time.sleep) -> Path:
    """`url` into `part`: the downloader every download of songcharter's own goes through (fetch, and the lyrics
    aligner's weights in engines/lyrics.py). Resumed with a Range request where `part` holds a start (a server that
    ignores Range sends the whole file again), with a `timeout`-s socket timeout, until `attempts` tries in a row have
    brought nothing new: a try that takes `part` KEPT_BYTES past the most it has held starts the count again, so a line
    that drops every few MB still brings a file of any size. Its lines (`name`: the file's, by default `part`'s name
    without .part): `fetch <name>: <N> MB` (or `resuming at`) first, one every 50 MB, and `fetch <name>: done, <N> MB`
    once it is whole, so every download ends with one (ADTOF's and the lyrics aligner's weights too: M5-08). It is whole
    once it holds `size` bytes, or the length the server gives (Content-Length or Content-Range): a body that ends short
    of that is a cut connection and is tried again, never taken for the file; so is one that breaks off mid-chunk
    (http.client's IncompleteRead). A body that goes on past `size` is another file: it is read no further and left for
    the caller's check to refuse, as a line that drops past `size` would otherwise be asked again for ever. Raises
    Refused at once for GONE_CODES, StepFailed at once for another 4xx but 408 and 429, else after the last try, from
    the last try's error (disk_error reads it). It checks no SHA-256 and renames nothing (the caller does both), and a
    part left by a failure is resumed by the next call."""
    part = Path(part)
    name = name or part.name.removesuffix(".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    tries, most = 0, part.stat().st_size if part.is_file() else 0
    while True:
        have = part.stat().st_size if part.is_file() else 0
        if size is not None and have > size:
            part.unlink()
            have = most = 0   # an earlier run's: this one's downloads stop past `size` below
        if size is not None and have == size:
            break
        headers = {"User-Agent": "songcharter-install", **({"Range": f"bytes={have}-"} if have else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                if have and r.status != 206:   # the server ignored the Range: the whole file again
                    have = 0
                total = _total(r, have)
                if total is None and size is not None:
                    total = size
                of = "?" if total is None else str(total // MB)
                say(f"fetch {name}: resuming at {have // MB} of {of} MB" if have else f"fetch {name}: {of} MB")
                t0, done = time.monotonic(), have
                mark = (have // PROGRESS_BYTES + 1) * PROGRESS_BYTES
                with open(part, "ab" if have else "wb") as f:
                    # read1: what has come, at once, so a cut loses nothing that arrived (read(n) drops a part-filled n)
                    for block in iter(lambda: r.read1(1 << 16), b""):
                        f.write(block)
                        done += len(block)
                        if size is not None and done > size:
                            break
                        if done >= mark:
                            rate = (done - have) / MB / max(time.monotonic() - t0, 1e-6)
                            say(f"fetch {name}: {done // MB} of {of} MB, {rate:.1f} MB/s")
                            mark = (done // PROGRESS_BYTES + 1) * PROGRESS_BYTES
            if total is None or done >= total or (size is not None and done > size):
                break
            error, cause = f"the connection closed at {done} of {total} bytes", None
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:   # nothing after `have`: the .part is whole
                break
            if e.code in GONE_CODES:
                raise Refused(f"could not download {url}: HTTP {e.code} {e.reason}") from e
            if 400 <= e.code < 500 and e.code not in (408, 429):   # no use asking again
                raise StepFailed(f"could not download {url}: HTTP {e.code} {e.reason}") from e
            error, cause = f"HTTP {e.code} {e.reason}", e
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
            # a timeout, a reset, no network; HTTPException for a chunked response cut mid-chunk (IncompleteRead) and
            # the other ends http.client sees that are not OSErrors
            error, cause = f"{type(e).__name__}: {getattr(e, 'reason', None) or e}", e
        now = part.stat().st_size if part.is_file() else 0
        if now >= most + KEPT_BYTES:
            tries, most = 0, now
        else:
            tries += 1
        if tries >= attempts:
            raise StepFailed(f"could not download {url} ({attempts} tries): {error}") from cause
        say(f"fetch {name}: {error}; trying again")
        pause(RETRY_PAUSE_S * tries)
    say(f"fetch {name}: done, {part.stat().st_size // MB} MB")
    return part


def fetch(urls: str | Sequence[str], dest: Path | str, sha256: str | None, size: int | None = None, *,
          check: Callable[[Path], str | None] | None = None, say: Callable[[str], None] = _say,
          attempts: int = ATTEMPTS, timeout: float = TIMEOUT_S, pause: Callable[[float], None] = time.sleep) -> Path:
    """The file at any of `urls` (one address, or several of the same file, tried in order) downloaded to `dest` through
    dest.part (download_part: resumed, retried, its lines and the done line), then checked and renamed into place. The
    check is its size and SHA-256, where given, and `check(path)`, which returns what is wrong with the file, or None:
    the same for every address, so none can bring another file. A `dest` already there and right is kept, with no
    request. SONGCHARTER_OFFLINE=1 refuses the download.

    A wrong file is deleted and downloaded once more from the start (its .part may have been a bad line's, or another
    address's); wrong again, that address is given up. So is one that answers with GONE_CODES, at once, and one that
    fails otherwise (download_part). Raises Gone when every address was gone or wrong; StepFailed when one failed in a
    way that may pass, as running the same command again may then help."""
    dest = Path(dest)
    urls = (urls,) if isinstance(urls, str) else tuple(urls)

    def wrong(path: Path) -> str | None:
        got_size = path.stat().st_size
        if size is not None and got_size != size:
            held = got_size if got_size < size else f"more than {size}"   # download_part stops a longer one
            return f"the file has {held} bytes, not the pinned {size}"
        if sha256 is not None and (got := file_sha256(path)) != sha256:
            return f"the file has SHA-256 {got}, not the pinned {sha256}"
        return check(path) if check is not None else None

    if dest.is_file() and wrong(dest) is None:
        return dest
    if offline():
        raise StepFailed(f"{dest.name} is not here and SONGCHARTER_OFFLINE=1 forbids downloading it")
    part, passing = dest.with_name(dest.name + ".part"), None
    for i, url in enumerate(urls):
        if i:
            say(f"fetch {dest.name}: trying the next address")
        try:
            for last in (False, True):
                download_part(url, part, size, name=dest.name, say=say, attempts=attempts, timeout=timeout, pause=pause)
                problem = wrong(part)
                if problem is None:
                    os.replace(part, dest)
                    return dest
                part.unlink()
                say(f"fetch {dest.name}: {problem} ({url}){'' if last else '; downloading it again from the start'}")
        except Refused as e:
            say(f"fetch {dest.name}: {e}")
        except StepFailed as e:
            passing = e
            say(f"fetch {dest.name}: {e}")
    if passing is not None:
        raise passing
    raise Gone()


# ------------------------------------------------------------------------------------------------ the packages uv installed

def damaged_packages(env: Path) -> list[str]:
    """The packages in the environment `env` whose files are not on the disk as they were installed: each dist-info's
    RECORD (every file's path and size) against the disk, about half a second for 26,000 files. `uv sync` looks only at
    which dist-infos are there, so a package it was stopped in, half linked, counts as installed for good. A path that
    two packages bring may have either's size (the last one linked wins). A dist-info whose RECORD is gone or cut short
    is deleted here, and its package named: an update stopped while it removed the older version leaves the one, a uv
    stopped while it wrote the RECORD the other (without its last newline, or with a row of fewer than three fields; one
    cut exactly between two rows reads as whole), and uv can take neither away. No environment there: []."""
    broken, files, sizes = set(), {}, {}   # names; package -> its files; file -> the sizes it may have
    for info in sorted(Path(env).glob("lib/python3*/site-packages/*.dist-info")):
        name, site = info.name.split("-")[0], info.parent
        try:
            text = (info / "RECORD").read_text(encoding="utf-8")
            rows = [row for row in csv.reader(text.splitlines()) if row]
        except (OSError, ValueError, csv.Error):
            text, rows = "", []
        if (not text.endswith("\n") or any(len(row) != 3 for row in rows)
                or not any(row[0] == f"{info.name}/METADATA" for row in rows)):
            broken.add(name)
            _rmtree(info)
            continue
        for row in rows:
            path = os.path.normpath(os.path.join(site, row[0]))
            files.setdefault(name, []).append(path)
            sizes.setdefault(path, set()).add(int(row[2]) if row[2].isdigit() else None)

    def there(path: str) -> bool:
        try:
            size = os.stat(path).st_size
        except OSError:
            return False
        return size in sizes[path] or None in sizes[path]

    return sorted(broken | {name for name, paths in files.items() if not all(map(there, paths))})


# ------------------------------------------------------------------------------------------------ the engine list

def read_list(path: Path) -> dict[str, tuple[str, int]]:
    """engine-files.sha256: {path: (sha256, size)}, from its `<sha256>  <size>  <path>` lines."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            sha, size, rel = line.split("  ", 2)
            out[rel] = (sha, int(size))
    return out


def check_tree(root: Path, expected: dict[str, tuple[str, int]]) -> list[str]:
    """What differs between the files under `root` and the list: each listed file that is missing, of another size
    or SHA-256, or not a plain file, and each file (or symlink) the list does not hold. [] when they match."""
    found: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames + [d for d in dirnames if (Path(dirpath) / d).is_symlink()]:
            p = Path(dirpath) / name
            found[p.relative_to(root).as_posix()] = p
    problems = []
    for rel, (sha, size) in expected.items():
        p = found.get(rel)
        if p is None:
            problems.append(f"missing: {rel}")
        elif p.is_symlink():
            problems.append(f"not a plain file: {rel}")
        elif p.stat().st_size != size:
            problems.append(f"changed: {rel} ({p.stat().st_size} bytes, not {size})")
        elif file_sha256(p) != sha:
            problems.append(f"changed: {rel} (another SHA-256)")
    problems += [f"extra: {rel}" for rel in sorted(set(found) - set(expected))]
    return problems


def extract_zip(archive: Path, dest: Path) -> None:
    """A GitHub archive (one top folder) into `dest`, the top folder dropped; a path that would leave `dest` is
    refused."""
    with zipfile.ZipFile(archive) as z:
        tops = {PurePosixPath(i.filename).parts[0] for i in z.infolist() if i.filename.strip("/")}
        if len(tops) != 1:
            raise StepFailed(f"{archive.name} has {len(tops)} top folders, not one")
        for info in z.infolist():
            rel = PurePosixPath(info.filename).parts[1:]
            if not rel:
                continue
            if info.filename.startswith("/") or any(p in ("", ".", "..") or "\\" in p for p in rel):
                raise StepFailed(f"{archive.name} holds an unsafe path: {info.filename!r}")
            target = dest.joinpath(*rel)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


# ------------------------------------------------------------------------------------------------ the steps

@dataclass
class Setup:
    home: Path
    app: Path
    lane: str
    lane_reason: str = ""
    download: bool = True                     # False: `check`, which verifies only
    say: Callable[[str], None] = _say
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run
    done: dict = field(default_factory=dict)  # step name -> when it was done or verified
    warnings: list = field(default_factory=list)   # what this install goes without (runtime.json's, doctor's notes)
    engine3: dict | None = None               # step_engine3's: {"ready", "missing"} (runtime.json's)

    @property
    def runtime(self) -> Path:
        return self.home / "runtime"

    @property
    def downloads(self) -> Path:
        return self.runtime / "state" / "downloads"

    @property
    def node(self) -> Path:
        return self.runtime / "node" / "bin" / "node"

    @property
    def autochart(self) -> Path:
        return self.runtime / "autochart"

    @property
    def provider(self) -> Path:
        """onnxruntime-node's CUDA provider, outside its node_modules (step_provider)."""
        return self.runtime / "cuda-provider"

    def need(self, what: str) -> None:
        """Refuses to make `what` again when only checking, or when offline."""
        if not self.download:
            raise StepFailed(f"{what} is missing or not as pinned")
        if offline():
            raise StepFailed(f"{what} is missing or not as pinned, and SONGCHARTER_OFFLINE=1 forbids downloading it")


def _node_version(s: Setup) -> str | None:
    try:
        proc = s.run([str(s.node), "--version"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return (proc.stdout or "").strip() if proc.returncode == 0 else None


def step_node(s: Setup) -> None:
    """Node 24.19.0 in runtime/node, from nodejs.org's tarball (pinned SHA-256 and size)."""
    if _node_version(s) == f"v{NODE_VERSION}":
        return
    s.need(f"Node {NODE_VERSION}")
    tarball = fetch(NODE_URLS, s.downloads / NODE_FILE, NODE_SHA256, NODE_SIZE, say=s.say)
    part = s.runtime / "node.part"
    _rmtree(part)
    part.mkdir(parents=True)
    with tarfile.open(tarball) as t:
        t.extractall(part, filter="data")
    inner = part / NODE_FILE.removesuffix(".tar.gz")
    if not inner.is_dir():
        raise StepFailed(f"{NODE_FILE} does not hold {inner.name}/")
    _rmtree(s.runtime / "node")
    os.replace(inner, s.runtime / "node")
    _rmtree(part)
    tarball.unlink()
    got = _node_version(s)
    if got != f"v{NODE_VERSION}":
        raise StepFailed(f"{s.node} --version printed {got!r}, not v{NODE_VERSION}")


def _copy_files(s: Setup, src: Path, dest: Path, names: tuple[str, ...]) -> None:
    """The named files from `src` into `dest`, each copied only when its bytes differ (`check` copies nothing)."""
    for name in names:
        if not (src / name).is_file():
            raise StepFailed(f"the app has no {src / name}")
        if not (dest / name).is_file() or (dest / name).read_bytes() != (src / name).read_bytes():
            if not s.download:
                raise StepFailed(f"{dest / name} is not the app's")
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src / name, dest / name)


def _stamp(package: Path) -> str:
    return f"{file_sha256(package / 'package-lock.json')} node-v{NODE_VERSION}\n"


def _npm_ci(s: Setup, package: Path, folder: Path, ready: str, what: str) -> None:
    """`folder`/node_modules as `npm ci --omit=dev --ignore-scripts --no-audit --no-fund` makes it, with our Node's npm,
    from the app's `package` folder (its package.json and lock), unless the stamp in `folder` says it was made for this
    lock and `ready` (a path in `folder` that npm ci makes) is there. npm ci deletes node_modules before it downloads,
    so it runs in <folder>.npm, which holds only those two files, and node_modules is swapped in once it is whole: a
    download that fails, or an install closed in it, leaves the older one working. npm_config_loglevel=error (M5-08):
    npm's warnings ("npm warn deprecated") are not shown, its errors are, and its debug log in the cache still has every
    line. Both locks take every package from npm's registry (tests/test_runtime.py): a git dependency's repository can
    be deleted, as scan-chart 8.0.1's was in November 2026, and then no new install works."""
    stamp, want, work = folder / STAMP, _stamp(package), folder.with_name(folder.name + ".npm")
    if s.download:
        _rmtree(work)   # a stopped run's
    if stamp.is_file() and stamp.read_text(encoding="utf-8") == want and (folder / ready).exists():
        return
    s.need(what)
    _copy_files(s, package, work, ("package.json", "package-lock.json"))
    npm = s.runtime / "node" / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
    # npm's cache (its tarballs, and its debug logs in _logs) in runtime/state, which uninstall removes either way; the
    # default, ~/.npm, it never would (M4-05). Kept after a failure, for the log npm's last line names and for the
    # tarballs a rerun reuses; deleted once the new packages are in.
    cache = s.runtime / "state" / "npm-cache"
    env = {**os.environ, "PATH": f"{s.node.parent}{os.pathsep}{os.environ.get('PATH', '')}",
           "npm_config_update_notifier": "false", "npm_config_cache": str(cache), "npm_config_loglevel": "error"}
    proc = s.run([str(s.node), str(npm), *NPM_CI], cwd=str(work), env=env)
    if proc.returncode != 0:
        raise StepFailed(f"npm ci for {what} exited {proc.returncode} (its output above names its log, kept in {cache})")
    if not (work / ready).exists():
        raise StepFailed(f"npm ci for {what} left no {ready}")
    folder.mkdir(parents=True, exist_ok=True)
    stamp.unlink(missing_ok=True)   # from here to the stamp's new text a stop means npm ci again, from its cache
    if (folder / "node_modules").exists():
        os.replace(folder / "node_modules", work / "older")
    os.replace(work / "node_modules", folder / "node_modules")
    stamp.write_text(want, encoding="utf-8")
    _rmtree(cache)
    _rmtree(work)


def step_scan_chart(s: Setup) -> None:
    """scan-chart in runtime/scan-chart: its packages, then the app's scan.cjs and package files, which need them."""
    package, folder = s.app / "tools" / "scan-chart", s.runtime / "scan-chart"
    if not s.download:   # `check` names a file that is not the app's first
        _copy_files(s, package, folder, SCAN_FILES)
    _npm_ci(s, package, folder, "node_modules/scan-chart/package.json", "scan-chart's packages")
    _copy_files(s, package, folder, SCAN_FILES)


def get_engine(s: Setup, src: Path, listing: dict[str, tuple[str, int]], commit: str, urls: Sequence[str],
               what: str) -> None:
    """autochart's archive of `commit`, from `urls`, unpacked as the folder `src`, every file checked against `listing`
    (read_list): through <src>.part, so the folder there stays until the new one is whole."""
    problems = check_tree(src, listing) if src.is_dir() else [f"no {src.name}/"]
    if not problems:
        return
    s.need(f"{what} ({problems[0]})")
    part = src.with_name(src.name + ".part")

    def unpacked(archive: Path) -> str | None:   # into <src>.part; what is wrong with it
        _rmtree(part)
        try:
            extract_zip(archive, part)
        except (zipfile.BadZipFile, EOFError, zlib.error) as e:
            return f"it is not a whole zip: {e}"
        except StepFailed as e:   # another archive altogether, or an unsafe path
            return str(e)
        differs = check_tree(part, listing)
        return f"it differs from songcharter's list of its files: {len(differs)} files, {'; '.join(differs[:3])}" if differs else None

    try:
        archive = fetch(urls, s.downloads / f"autochart-{commit}.zip", None, check=unpacked, say=s.say)
    except (StepFailed, OSError):
        _rmtree(part)
        raise
    archive.unlink()
    _rmtree(src)
    os.replace(part, src)


def step_autochart(s: Setup) -> None:
    """autochart's engine at the pinned commit in runtime/autochart/src (every file checked against the list), our
    driver and its package files, npm ci, and the CUDA provider on a GPU lane (removed on the cpu lane)."""
    mirror = os.environ.get("SONGCHARTER_AUTOCHART_URL")
    get_engine(s, s.autochart / "src", read_list(s.app / ENGINE_LIST), AUTOCHART_COMMIT,
               (mirror,) if mirror else AUTOCHART_URLS, "autochart's engine")
    package = s.app / "eval" / "tools" / "autochart"
    if not s.download:
        _copy_files(s, package, s.autochart, DRIVER_FILES)
    keep_provider(s)   # before a new node_modules takes the place of the one that may hold it
    _npm_ci(s, package, s.autochart, "node_modules/onnxruntime-node/package.json",
            "autochart's packages (onnxruntime-node)")
    _copy_files(s, package, s.autochart, DRIVER_FILES)
    step_provider(s)


def provider_ok(folder: Path) -> bool:
    """Whether `folder` holds the CUDA provider's two libraries as pinned."""
    return all(file_ok(folder / name, sha, size) for name, (sha, size) in PROVIDER.items())


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _link(src: Path, dest: Path) -> None:
    """`dest` as a hard link to `src` (a copy where the disk has none), made beside it and renamed into place."""
    if _same_file(src, dest):   # renaming one link over another of the same file would leave both
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.unlink(missing_ok=True)
    try:
        os.link(src, part)
    except OSError:
        shutil.copyfile(src, part)
    os.replace(part, dest)


def keep_provider(s: Setup) -> bool:
    """Whether the CUDA provider is in s.provider (runtime/cuda-provider) as pinned, once an install that has it only in
    node_modules (0.5.1 and older) has had it linked there. It writes nothing on the cpu lane or for `check`."""
    if provider_ok(s.provider):
        return True
    linked = s.autochart / ORT_BIN
    if not s.download or s.lane not in GPU_LANES or not provider_ok(linked):
        return False
    for name in PROVIDER:
        _link(linked / name, s.provider / name)
    return True


def step_provider(s: Setup) -> None:
    """onnxruntime-node's CUDA provider: on a GPU lane its two libraries in runtime/cuda-provider, taken out of the NuGet
    package when they are not there, and linked into node_modules; on the cpu lane removed from both."""
    linked = s.autochart / ORT_BIN
    if s.lane not in GPU_LANES:
        if not s.download:   # `check` changes nothing
            return
        _rmtree(s.provider)
        for name in (*PROVIDER, *PROVIDER_OTHER):
            if (linked / name).exists():
                (linked / name).unlink()
                s.say(f"removed {name} (the cpu lane has no CUDA provider)")
        return
    if not s.download and provider_ok(linked):
        return
    package = s.downloads / f"{PROVIDER_PACKAGE.lower()}.{ORT_VERSION}.nupkg"
    if not keep_provider(s):
        s.need("onnxruntime-node's CUDA provider")
        fetch(PROVIDER_URLS, package, PROVIDER_SHA256, PROVIDER_SIZE, say=s.say)
        s.provider.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(package) as z:
            for name, (sha, size) in PROVIDER.items():
                part = s.provider / (name + ".part")
                with z.open(f"{PROVIDER_IN_PACKAGE}/{name}") as src, open(part, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
                if not file_ok(part, sha, size):
                    got = file_sha256(part)
                    part.unlink()
                    raise StepFailed(f"the CUDA provider's {name} in the NuGet package is {got}, not the pinned {sha}")
                os.replace(part, s.provider / name)
    if s.download:
        package.unlink(missing_ok=True)   # also one an install killed just here left
    for name, (sha, size) in PROVIDER.items():
        if not (_same_file(s.provider / name, linked / name) or file_ok(linked / name, sha, size)):
            if not s.download:   # offline it is linked all the same: that downloads nothing
                s.need("onnxruntime-node's CUDA provider in node_modules")
            _link(s.provider / name, linked / name)


def model_files(s: Setup) -> list[dict]:
    """The Fretformer 2 component's files in the engine's catalog.json: {"path", "size", "sha256", "source"}."""
    catalog = json.loads((s.autochart / "src" / "engine" / "catalog.json").read_text(encoding="utf-8"))
    comps = catalog["components"]
    comps = comps if isinstance(comps, list) else list(comps.values())
    for comp in comps:
        if comp.get("id") == MODELS_COMPONENT:
            return comp["files"]
    raise StepFailed(f"autochart's catalog.json has no {MODELS_COMPONENT}")


def step_models(s: Setup) -> None:
    """autochart's models in runtime/autochart/models, each file by its size and SHA-256 from the catalog: the remote
    ones from the hub at the pinned revision, the bundled licences copied from the engine (as fetch_models.sh)."""
    for f in model_files(s):
        dest = s.autochart / "models" / f["path"]
        if file_ok(dest, f["sha256"], f["size"]):
            continue
        if f["source"] == "bundled-license":
            src = s.autochart / "src" / "engine" / f["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            if not file_ok(dest, f["sha256"], f["size"]):
                raise StepFailed(f"the bundled {f['path']} is not as the catalog pins it")
            continue
        s.need(f"autochart's model {f['path']}")
        fetch([f"{url}/{f['path']}" for url in MODELS_URLS], dest, f["sha256"], f["size"], say=s.say)


def disk_error(e: BaseException) -> OSError | None:
    """The error of this PC's own disk or files that made a step fail, or None for the line's, the server's or none: an
    OSError that a step let through (download_part turns all of the network's into StepFailed), or the cause of
    download_part's StepFailed when it is no network error. OpenSSL numbers its errors as errno does, so the type goes
    first."""
    if isinstance(e, OSError):
        return e
    cause = e.__cause__
    if not isinstance(cause, OSError) or isinstance(cause, (urllib.error.URLError, ssl.SSLError)):
        return None
    of_disk = (errno.ENOSPC, errno.EDQUOT, errno.EIO, errno.EROFS, errno.EACCES, errno.EPERM)
    return cause if cause.errno in of_disk else None


def free_disk(path: Path) -> tuple[int, str]:
    """The free bytes a download into `path` has, and which disk has them: its own or, in WSL, drive C: when that has
    less, as WSL's disk grows on it (install.sh's check_disk looks at both too)."""
    from . import wsl
    free = [(shutil.disk_usage(path).free, "the disk")]
    if wsl.is_wsl() and wsl.MNT_C.is_dir():
        with contextlib.suppress(OSError):
            free.append((shutil.disk_usage(wsl.MNT_C).free, "drive C:"))
    return min(free)


def engine3_lists(s: Setup) -> tuple[dict[str, tuple[str, int]], dict[str, tuple[str, int]]]:
    """The new engine's files, as read_list gives them: src3/'s and models3/'s."""
    return read_list(s.app / ENGINE3_LIST), read_list(s.app / MODELS3_LIST)


def _model3_ok(s: Setup, rel: str, pin: tuple[str, int]) -> bool:
    """Whether models3/`rel` is there as pinned; one that cannot be read is not, so it is named and downloaded again."""
    try:
        return file_ok(s.autochart / "models3" / rel, *pin)
    except OSError:
        return False


def engine3_missing(s: Setup) -> list[str]:
    """What of the new engine is not in runtime/autochart as pinned: "src3 (<the first difference>)" and each file of
    models3/. It downloads nothing, and what cannot be read counts as missing."""
    src, (program, models) = s.autochart / "src3", engine3_lists(s)
    try:
        differs = check_tree(src, program) if src.is_dir() else ["it is not here"]
    except OSError as e:
        differs = [f"it cannot be read: {e.strerror or type(e).__name__}"]
    return ([f"src3 ({differs[0]})"] if differs else []) + [
        f"models3/{rel}" for rel, pin in models.items() if not _model3_ok(s, rel, pin)]


def engine3_names(missing: Sequence[str], files: bool = False) -> list[str]:
    """engine3_missing's entries by the names a person reads, each part once; with `files` (doctor's) also which files,
    or how many when they are more than two."""
    parts: dict[str, list[str]] = {}
    for entry in missing:
        rel = entry.removeprefix("models3/")
        part, _, file = ("src3", "", "") if rel == entry else rel.partition("/")
        parts.setdefault(part, []).extend([file] if file else [])
    return [ENGINE3_NAMES[part] + (f" ({', '.join(held) if len(held) <= 2 else f'{len(held)} files'})"
                                   if files and held else "") for part, held in parts.items()]


def _get_engine3(s: Setup) -> None:
    mirror = os.environ.get("SONGCHARTER_AUTOCHART3_URL")
    program, pins = engine3_lists(s)
    get_engine(s, s.autochart / "src3", program, AUTOCHART3_COMMIT, (mirror,) if mirror else AUTOCHART3_URLS,
               "the new engine's program")
    models = s.autochart / "models3"
    wanted = {rel: pin for rel, pin in pins.items() if not _model3_ok(s, rel, pin)}
    if wanted:
        s.need(f"the new engine's {next(iter(wanted))}")
        # install.sh has checked the disk, but a download that fills it would take runtime.json and the charts with it
        size, (free, disk) = sum(size for _, size in wanted.values()), free_disk(s.autochart)
        if free < size + KEEP_FREE:
            raise DiskFull(f"the new engine needs {size / GB:.1f} GB and {KEEP_FREE / GB:.0f} GB to spare, and "
                           f"{free / GB:.1f} GB are free on {disk}", disk)
    for rel, (sha, size) in wanted.items():
        folder, _, name = rel.partition("/")
        if folder != "licenses":
            fetch([f"{url}/{rel}" for url in MODELS3_URLS[folder]], models / rel, sha, size, say=s.say)
            continue
        (models / folder).mkdir(parents=True, exist_ok=True)   # the engine brings them: they stay beside the models
        shutil.copyfile(s.autochart / "src3" / "engine" / folder / name, models / rel)


def step_engine3(s: Setup) -> None:
    """The new engine, Fretformer 3, for guitar and bass: its program (runtime/autochart/src3, every file checked) and
    its models with their licence texts (runtime/autochart/models3, each by its size and SHA-256). It runs last and may
    fail: whatever keeps it from being whole (a file that is gone, a line that is lost, a full disk, a file that cannot
    be saved or read), the install goes on with the engine it has. What is missing is then said in s.warnings
    (runtime.json, doctor's notes, install.sh's summary) and listed in runtime.json's `engine3`, and the next run
    fetches only that. A bug is none of these and ends the install as in any step. `check` fails it as any other
    step."""
    if not s.download:
        _get_engine3(s)
        return
    missing, why = [], None
    try:
        _get_engine3(s)
    except (StepFailed, OSError) as e:
        if not isinstance(e, Gone):   # its words are for an install that ends here; the warning says what is gone
            s.say(f"the new engine: {e}")
        missing, why = engine3_missing(s), e
    s.engine3 = {"ready": not missing, "missing": missing}
    if missing:
        s.warnings.append(engine3_lost(missing, why))
        s.say(f"warning: {s.warnings[-1]}")


def engine3_lost(missing: Sequence[str], why: BaseException) -> str:
    """What a person reads when the install goes on without the whole new engine."""
    if isinstance(why, Gone):
        so = ("because its publisher removed or changed a file. There is nothing you need to do: a newer version of "
              "songcharter may bring it back")
    elif isinstance(why, DiskFull) or (own := disk_error(why)) and own.errno in (errno.ENOSPC, errno.EDQUOT):
        so = (f"because {why.disk if isinstance(why, DiskFull) else 'the disk'} is nearly full. Free some space, then "
              "paste the install line again: it fetches only these")
    elif own:
        so = (f"because this PC could not read or save a file ({own.strerror or type(own).__name__}). Restart the PC, "
              "then paste the install line again: it fetches only these. If this message comes back, send it to the "
              "person who helps you with songcharter")
    else:
        so = "because the download did not finish. Paste the install line again: it fetches only these"
    return (f"the new guitar and bass engine (Fretformer 3) is not whole on this PC. Until it is, songcharter's page "
            f"charts your songs with \"The one from 0.5\", the engine it used before. Missing: the "
            f"{', the '.join(engine3_names(missing))}, {so}.")


def hf_home() -> Path:
    from .cache import user_cache
    return user_cache() / "models" / "hf"


SEPARATION, SECTIONS = "htdemucs_6s", "harmonix-all"   # the pipeline's models the install fetches from the hub
# allin1's 8 folds are 11.2 MB (DESIGN.md 4.2): fold 0, which model "auto" runs on every device since M6-10, and
# 9.8 MB that only a model asked for reads. Kept: about 0.1 % of a GPU lane's downloads, and the installed app
# reads the hub offline (launch.environment), so a model asked for (harmonix-all, say) is there only if fetched now
SECTIONS_LOST = ("the part that finds a song's sections (allin1) could not be installed, because its file was removed "
                 "by its publisher or is not on this PC. Charts still work, but the names of the sections you see "
                 "while playing will be rough guesses. There is nothing you need to do.")


@contextlib.contextmanager
def hub_quiet():
    """The hub's logger ("huggingface_hub") at ERROR while the install's downloads run (M5-08). Its warnings are not
    shown: the hub's server sends one in an X-HF-Warning header, "You are sending unauthenticated requests to the HF
    Hub. Please set a HF_TOKEN ...", which huggingface_hub (utils/_http.py, _warn_on_warning_headers) logs as a
    warning, and a dropped connection's "Trying to resume download" before it tries again. Its errors are shown, and
    every failure still raises, so it still ends as StepFailed. Never a token or a login."""
    logger = logging.getLogger("huggingface_hub")
    level = logger.level
    logger.setLevel(max(level, logging.ERROR))
    try:
        yield
    finally:
        logger.setLevel(level)


@contextlib.contextmanager
def hub_settings():
    """The hub's client set to outlast a line that drops, while the install's downloads run. By itself it fetches a big
    file through hf_xet, which fails at a cut and keeps nothing; its plain download goes on after a cut from what it has
    written, but writes 10 MiB at a time, so a line cut more often than that starts at zero each time and never ends.
    With hf_xet off and HUB_CHUNK at a time it goes on nearly from the cut, and gives up only after tries in a row that
    bring nothing. It reads both settings at each download, so setting them here is enough."""
    from huggingface_hub import constants
    before = constants.HF_HUB_DISABLE_XET, constants.DOWNLOAD_CHUNK_SIZE
    constants.HF_HUB_DISABLE_XET, constants.DOWNLOAD_CHUNK_SIZE = True, HUB_CHUNK
    try:
        yield
    finally:
        constants.HF_HUB_DISABLE_XET, constants.DOWNLOAD_CHUNK_SIZE = before


def hub_labels() -> dict[tuple[str, str], str]:
    """(repository, file) -> the name a person reads in the hub downloads' lines: "htdemucs_6s, file 2 of 2",
    "allin1 fold 3 of 8"."""
    from . import separate
    from .engines import sections
    spec = separate.MODELS[SEPARATION]
    out = {(spec.repo, f): f"{SEPARATION}, file {i} of {len(spec.files)}" for i, f in enumerate(spec.files, 1)}
    folds = sections.ALLIN1_MODELS[SECTIONS]
    out.update({(sections.ALLIN1_REPO, sections.ALLIN1_FOLDS[fold][0]): f"allin1 fold {i} of {len(folds)}"
                for i, fold in enumerate(folds, 1)})
    return out


def hub_pins() -> dict[tuple[str, str], str]:
    """(repository, file) -> the SHA-256 the pipeline's loaders check it against."""
    from . import separate
    from .engines import sections
    spec = separate.MODELS[SEPARATION]
    return {**{(spec.repo, f): sha for f, sha in spec.files.items()},
            **{(sections.ALLIN1_REPO, f): sha for f, sha in
               (sections.ALLIN1_FOLDS[fold] for fold in sections.ALLIN1_MODELS[SECTIONS])}}


def hub_refused(e: BaseException | None) -> int | None:
    """The status in `e`, an error of the hub's client, when the hub's answer was one of GONE_CODES, else None. Some of
    its errors hold the response; one that says to check the connection has the real one as its cause."""
    while e is not None:
        code = getattr(getattr(e, "response", None), "status_code", None)
        if code is not None:
            return code if code in GONE_CODES else None
        e = e.__cause__
    return None


def _drop_cached(path: str) -> None:
    """A file of the hub's cache deleted: the file itself and its link."""
    for p in {Path(path).resolve(), Path(path)}:
        p.unlink(missing_ok=True)


def said_downloads(get: Callable[..., str], labels: dict[tuple[str, str], str], say: Callable[[str], None] = _say,
                   pins: dict[tuple[str, str], str] | None = None, local: bool = False) -> Callable[..., str]:
    """`get` (hf_hub_download with the cache's settings) with our own lines in place of the hub's bars (which
    HF_HUB_DISABLE_PROGRESS_BARS turns off): for each file it downloads, `fetch <label>: <N> MB` first, when the hub
    gives its size, and `fetch <label>: done, <N> MB` once it is there. A file already in the cache says nothing, unless
    it is not `pins`': then it is damaged (this PC's disk, a stop), and is deleted and downloaded again, but not when
    `local` (only checking, or offline), which leaves it to the loader's own check. The size comes from the hub's dry
    run (`dry_run=True`: a metadata request, none for a file the cache has at the pinned commit); its errors are the
    download's own. As `fetch` does: a file the hub no longer has (hub_refused) is Gone, and one just downloaded that is
    not `pins`' is deleted (first, so that no later run finds it in the cache) and downloaded once more, then Gone."""
    def download(repo_id: str, filename: str, **kw) -> str:
        label, pin = labels.get((repo_id, filename), filename), (pins or {}).get((repo_id, filename))
        try:
            info = get(repo_id, filename, dry_run=True, **kw)
            if not info.will_download:
                path = get(repo_id, filename, **kw)
                if local or pin is None or file_sha256(Path(path)) == pin:
                    return path
                say(f"fetch {label}: the file on this PC is damaged; downloading it again")
                _drop_cached(path)
                info = get(repo_id, filename, dry_run=True, **kw)
            if info.file_size is not None:
                say(f"fetch {label}: {info.file_size // MB} MB")
            for again in ({}, {"force_download": True}):
                path = get(repo_id, filename, **again, **kw)
                if pin is None or (got := file_sha256(Path(path))) == pin:
                    break
                _drop_cached(path)
                say(f"fetch {label}: the file has SHA-256 {got}, not the pinned {pin}"
                    f"{'' if again else '; downloading it again from the start'}")
            else:
                raise Gone()
        except StepFailed:
            raise
        except Exception as e:
            code = hub_refused(e)
            if code is None:
                raise
            say(f"fetch {label}: the model hub answered HTTP {code} for {filename} of {repo_id}")
            raise Gone() from e
        say(f"fetch {label}: done, {Path(path).stat().st_size // MB} MB")
        return path
    return download


def get_folds(s: Setup, get: Callable[..., str]) -> None:
    """allin1's Harmonix folds, each checked. One the hub no longer has (Gone), or that is not here and may not be
    downloaded, does not fail the install: without the fold that model "auto" runs, songs get librosa's sections
    (engines/sections.py), which s.warnings says; without another, only a model asked for by name is lost. A failure that
    may pass (a dropped line, the hub down) fails the step as any other."""
    from huggingface_hub.errors import LocalEntryNotFoundError

    from .engines import sections
    local, lost = not s.download or offline(), []
    for fold in sections.ALLIN1_MODELS[SECTIONS]:
        try:
            sections.checkpoint_paths(fold, get)
        except Gone:
            lost.append(fold)
        except LocalEntryNotFoundError:
            if not local:
                raise
            lost.append(fold)
    if sections.AUTO_MODEL in lost:
        s.warnings.append(SECTIONS_LOST)
        s.say(f"warning: {SECTIONS_LOST}")
    elif lost:
        s.say(f"allin1: {len(lost)} of its 8 folds are not to be had; songcharter uses the first one, which is here")


def step_pipeline_models(s: Setup) -> None:
    """The pipeline's models, through its own pinned, hash-checked loaders, into the per-user cache: the separation's
    (htdemucs_6s), allin1's Harmonix folds (get_folds: the one part that may be missing) and ADTOF's weights. The hub's
    with our lines (said_downloads), no bars and no warnings (hub_quiet), and over a line that drops (hub_settings);
    ADTOF's through fetch, whose lines it has."""
    os.environ["HF_HOME"] = str(hf_home())   # before the hub's client is imported: it reads them then
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"   # bars as wide as the terminal (M4-08): said_downloads' lines
    local = not s.download or offline()
    import httpx2   # what the hub's client asks with: its errors are not OSErrors
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import EntryNotFoundError

    from . import separate
    from .engines import adtof
    get = said_downloads(functools.partial(hf_hub_download, cache_dir=str(hf_home() / "hub"), local_files_only=local),
                         hub_labels(), s.say, hub_pins(), local)

    def no_download(url: str, dest: Path) -> None:
        raise StepFailed(f"the ADTOF weights are missing or damaged ({url} not downloaded: only checking)")

    try:
        with hub_quiet(), hub_settings():
            separate.model_paths(SEPARATION, get)
            get_folds(s, get)
        adtof.weights_path(download=no_download if local else None)
    except StepFailed:   # ours already: said_downloads' and ADTOF's
        raise
    except (OSError, ValueError, RuntimeError, EntryNotFoundError, httpx2.HTTPError) as e:   # the hub's, and its line's
        raise StepFailed(f"{type(e).__name__}: {str(e).strip().splitlines()[0] if str(e).strip() else ''}") from e


def bad_models(home: Path) -> list[str]:
    """The installed copy's model files that are missing or damaged (size and SHA-256), by the names a person reads;
    doctor's look (device.components). It downloads nothing. A fold of allin1 the install went without (get_folds) is
    not counted: fold 0 when runtime.json's warnings say so, the others, which only a model asked for by name needs,
    whenever they are missing; a damaged one is. Nor is what runtime.json's `engine3` lists as missing (`without`
    says it)."""
    from huggingface_hub import try_to_load_from_cache

    from . import separate
    from .engines import adtof, sections
    runtime = json.loads(runtime_file(home).read_text(encoding="utf-8"))
    s = Setup(Path(home), Path(runtime["app"]), runtime.get("lane") or "", download=False)
    out = []
    try:
        out += [f"the guitar and bass model's {f['path']}" for f in model_files(s)
                if not file_ok(s.autochart / "models" / f["path"], f["sha256"], f["size"])]
    except (OSError, ValueError, KeyError, StepFailed):
        pass   # no engine: autochart's own problem says so
    if isinstance(engine3 := runtime.get("engine3"), dict):   # an older version's install has none
        bad = [x for x in engine3_missing(s) if x not in (engine3.get("missing") or [])]
        out += [f"the new engine's {name}" for name in engine3_names(bad, files=True)]
    revisions = {separate.MODELS[SEPARATION].repo: separate.MODELS[SEPARATION].revision,
                 sections.ALLIN1_REPO: sections.ALLIN1_REVISION}
    auto = (sections.ALLIN1_REPO, sections.ALLIN1_FOLDS[sections.AUTO_MODEL][0])
    without = SECTIONS_LOST in (runtime.get("warnings") or [])
    for (repo, file), sha in hub_pins().items():
        path = try_to_load_from_cache(repo, file, cache_dir=str(hf_home() / "hub"), revision=revisions[repo])
        if not isinstance(path, str) or not Path(path).is_file():
            if repo == sections.ALLIN1_REPO and ((repo, file) != auto or without):
                continue
        elif file_ok(Path(path), sha):
            continue
        out.append(hub_labels()[repo, file])
    if not file_ok(adtof.models_dir() / "adtof" / adtof.WEIGHTS.file, adtof.WEIGHTS.sha256, adtof.WEIGHTS.size):
        out.append("the drum model")
    return out


def without(home: Path) -> list[str]:
    """What the install in `home` goes without, in runtime.json's words: doctor's notes."""
    return list(json.loads(runtime_file(home).read_text(encoding="utf-8")).get("warnings") or [])


STEPS: list[tuple[str, Callable[[Setup], None]]] = [
    ("node", step_node), ("scan-chart", step_scan_chart), ("autochart", step_autochart),
    ("autochart's models", step_models), ("the pipeline's models", step_pipeline_models),
    ("the new engine", step_engine3)]   # last: it may fail, and the rest is whole by then


# ------------------------------------------------------------------------------------------------ runtime.json

def runtime_file(home: Path) -> Path:
    return Path(home) / "runtime" / "runtime.json"


def runtime_record(s: Setup) -> dict:
    """runtime.json's content once every step is done."""
    import imageio_ffmpeg

    from . import __version__
    allin1 = s.runtime / "allin1" / "bin" / "python"
    return {"version": 1, "songcharter": __version__, "app": str(s.app), "home": str(s.home), "lane": s.lane,
            "lane_reason": s.lane_reason, "python": sys.executable,
            "allin1_python": str(allin1) if allin1.exists() else None, "node": str(s.node),
            "scan_chart": str(s.runtime / "scan-chart" / "scan.cjs"), "autochart": str(s.autochart),
            "ffmpeg": imageio_ffmpeg.get_ffmpeg_exe(), "hf_home": str(hf_home()), "models_complete": True,
            "engine3": s.engine3, "steps": dict(s.done), "warnings": list(s.warnings)}


def set_allin1(home: Path, keep: bool) -> bool:
    """runtime.json's allin1_python set to allin1's Python (`keep`, when it is there) or null, for the memory rule
    (wslsetup); whether that changed it. No runtime.json: nothing to change."""
    path = runtime_file(home)
    if not path.is_file():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    python = Path(home) / "runtime" / "allin1" / "bin" / "python"
    want = str(python) if keep and python.exists() else None
    if data.get("allin1_python") == want:
        return False
    data["allin1_python"] = want
    _write_json(path, data)
    return True


def doctor(home: Path, say: Callable[[str], None] = _say) -> int:
    """device.report(full=True) with the launcher's environment, into H/doctor.json, what this install goes without
    (runtime.json's warnings) among its notes, which install.sh's closing summary prints; 0 when ok, 1 with problems."""
    from . import device, launch
    runtime = json.loads(runtime_file(home).read_text(encoding="utf-8"))
    os.environ.update(launch.environment(runtime))
    report = device.report(full=True, models=False)   # setup's steps have just checked every model file
    report["notes"] = [*(report.get("notes") or []), *(runtime.get("warnings") or [])]
    _write_json(Path(home) / "doctor.json", report)
    n = len(report["problems"])
    say("doctor: OK" if report["ok"] else f"doctor: {n} problem{'s' * (n != 1)} (in {Path(home) / 'doctor.json'})")
    return 0 if report["ok"] else 1


def setup(s: Setup, steps: list[tuple[str, Callable[[Setup], None]]] | None = None) -> int:
    """Every step, then runtime.json (last), then doctor. Raises StepFailed (with .step set) for a step that fails."""
    if s.lane not in LANES:
        raise StepFailed(f"no torch lane is chosen ({s.lane!r}): it is one of {', '.join(LANES)}")
    for name, fn in steps if steps is not None else STEPS:
        s.say(f"-- {name}")
        try:
            fn(s)
        except (SongcharterError, OSError) as e:
            e.step = name
            raise
        s.done[name] = _now()
    s.runtime.mkdir(parents=True, exist_ok=True)
    _write_json(runtime_file(s.home), runtime_record(s))
    return doctor(s.home, s.say)


def check(home: Path, say: Callable[[str], None] = _say,
          steps: list[tuple[str, Callable[[Setup], None]]] | None = None) -> int:
    """Every step's result verified, nothing downloaded: 0 when all hold, 2 otherwise (each failure said)."""
    path = runtime_file(home)
    if not path.is_file():
        say(f"songcharter: check failed: {path} is missing: run the install line again")
        return 2
    r = json.loads(path.read_text(encoding="utf-8"))
    s = Setup(Path(home), Path(r["app"]), r["lane"], r.get("lane_reason") or "", download=False, say=say)
    failed = 0
    for name, fn in steps if steps is not None else STEPS:
        try:
            fn(s)
            say(f"{name}: ok")
        except (SongcharterError, OSError) as e:
            failed += 1
            say(f"{name}: FAILED: {e}")
    say("check: OK" if not failed else f"check: {failed} step{'s' * (failed != 1)} failed: run the install line again")
    return 0 if not failed else 2


def say_failed(line: str) -> None:
    """The one failure line, last on stderr; also into $SONGCHARTER_FAILURE when install.sh set it, which is how it
    knows the line was said (install.sh's `helper`: any other end of a helper gets its own line)."""
    print(line, file=sys.stderr, flush=True)
    if os.environ.get("SONGCHARTER_FAILURE"):
        try:
            Path(os.environ["SONGCHARTER_FAILURE"]).write_text(line + "\n", encoding="utf-8")
        except OSError:
            pass


def _one_line(e: BaseException) -> str:
    lines = [x.strip() for x in str(e).splitlines() if x.strip()]
    return lines[0] if lines else type(e).__name__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m songcharter.runtime",
                                     description="The install's second half (install.sh runs it).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("setup", help="Node, scan-chart, autochart and its models, the pipeline's models, the new "
                                     "engine, runtime.json")
    p.add_argument("--home", type=Path, required=True)
    p.add_argument("--app", type=Path, required=True)
    p.add_argument("--lane", required=True)
    p.add_argument("--lane-reason", default="")
    c = sub.add_parser("check", help="verify what setup made, downloading nothing")
    c.add_argument("--home", type=Path, required=True)
    k = sub.add_parser("packages", help="the packages of an environment whose files are missing or cut short, on a line")
    k.add_argument("env", type=Path)
    args = parser.parse_args(argv)
    if args.command == "packages":
        print(" ".join(damaged_packages(args.env)))
        return 0
    if args.command == "check":
        return check(args.home.expanduser().absolute())
    s = Setup(args.home.expanduser().absolute(), args.app.expanduser().absolute(), args.lane, args.lane_reason)
    try:
        return setup(s)
    except (SongcharterError, OSError) as e:
        line = f"songcharter: {getattr(e, 'step', 'setup')} failed: {_one_line(e)}"
        say_failed(line if isinstance(e, Gone) else f"{line}. Run the same command again to continue.")
        return 2
    except KeyboardInterrupt:
        say_failed("songcharter: setup failed: interrupted. Run the same command again to continue.")
        return 2
    except Exception:  # noqa: BLE001  a bug: its traceback, then the line install.sh ends with
        traceback.print_exc()
        say_failed("songcharter: setup failed: an internal error (a bug: please report it with the traceback above). "
                   "Run the same command again to continue.")
        return 3


if __name__ == "__main__":
    sys.exit(main())
