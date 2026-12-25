"""The UI's chart job: one at a time, as a child process group (proc.py), its events and log, its end state (M4-04).

    jobs = Jobs(home)
    job = jobs.start(upload, options, auto_device="cpu")   # JobRunning while one runs; InputError for bad options
    events, ended = job.wait_events(after=0, timeout=15)   # what the SSE stream sends
    jobs.cancel()                                          # the whole tree killed, assemble's staging deleted

  * **The command:** [sys.executable, "-m", "songcharter.cli", "chart", <upload>, "--out", <out>, "--events", ...]:
    every option one for one with the command line's (values as --flag=VALUE, so one that starts with "-" stays a
    value), with the server's environment (the launcher's) and PYTHONUTF8=1, in the server's working folder (so the
    child runs the server's own code). --threads is device.default_threads() when the options leave it empty and the
    device is the CPU (asked for, or "auto" where doctor found no CUDA).
  * **The output folder:** <home>/library/<the upload's 16 hex>/<cache.safe_name(f"{artist} - {title}")>, the artist
    and title as the chart will have them (the options', else the upload's tags or file name); a chart with another
    seed (M8-14, "Chart it differently": `seed` N, --seed=N) is version N + 1, in
    <home>/library/<16 hex>/v<N + 1>/<the same name>, beside the first and never over it. The same name is the first
    chart's folder's own (`name`, which "Chart it differently" gives: one path component, checked), not one made again
    from the metadata, which can differ from it (a several-song drop's chart is named from upload.json, its song.ini
    from the uploaded file's 40-character stem: the review's F1), so every version installs into one Clone Hero
    folder. The name is safe for
    Windows, as M4-06 copies the folder to /mnt/c, and at most LIBRARY_NAME_MAX (80) characters, cut at a word: it
    is the name the friend sees in Clone Hero's Songs folder and on the Done screen, so it is not held to the work
    folder's 40 (cache.NAME_MAX, for autochart's deep cache paths). Installed, its deepest path on the Windows side
    is clonehero.py's copy, C:\\Users\\<profile>\\Documents\\Clone Hero\\Songs\\.<name>.songcharter-<8 hex>.tmp\\
    background.jpg: 178 characters with a 20-character profile, 187 with OneDrive's Documents, under Windows' 259.
  * **The chart that was there** (`--keep-earlier=<home>/replaced`): a plain chart again goes into the first one's
    folder, and the build moves the earlier chart, whole, to <home>/replaced/<stamp>/<its name> when the new one
    takes its place (assemble._swap), never before, unless nobody touched it (assemble.as_built) and its files are
    the same. A chart that ends without a result after that (a cancel during the preview, a crash) puts it back
    (`put_back`), and so does the next start of a songcharter killed then (`stop_orphan`).
  * **Reading the child:** its stderr, with its stdout merged in (one ordered stream, and no pipe left unread), line
    by line (UTF-8, errors="replace"). Every line goes to <home>/logs/job-<yyyyMMdd-HHmmss>.log; each
    `@@songcharter <json>` line is an event, kept with "at" (the server's clock when it was read: the page's ticking
    times).
  * **The end state:** exit 0 or 1 gives `done` (the verdict is in the `result` event), 2 or 3 `failed` (its `error`
    event says why), a cancel `cancelled`. The events always end with one of `result`, `error` or `cancelled`, so the
    SSE stream always closes: when the child sent none (exit 2 or 3 without its error, a signal from elsewhere such as
    the kernel's out-of-memory killer, which is `failed`, not `cancelled`), the job adds an `error` with the log's
    last lines.
  * **Cancel:** proc.Tree.kill() (SIGTERM to the group, SIGKILL after 5 s), then the state `cancelled`, then the
    `.<name>.*.partial` folders beside the output (assemble's staging) are deleted. The work folder's caches stay, so
    the same song charts faster next time.
  * **Nothing left behind:** when a chart exits, whatever its group still runs is stopped before the job's end state
    is set, so before the next song starts (proc.Tree.end, on a thread of its own: an engine that outlives its chart
    may hold the pipe open, and the reader would wait for that). A chart whose closing event is out has `EXIT_S` to
    exit; then its tree is killed too, and its outcome stays what the event says.
  * **An orphan** (a second advisor's finding 7): the chart runs in a session of its own, so a server killed outright
    (SIGKILL, a crash: no SIGTERM, SIGHUP or Ctrl+C to clean up) leaves it running under init, and Carry on after the
    restart would start a second chart on the same work folder. <home>/state/chart.pid names the running chart (its
    pid, which is its process group's, and its start time from /proc), its server (pid and start time) and where the
    chart it replaced went, once it has, written when it starts and removed when it ends; `stop_orphan`, at the
    server's start once its port is bound, kills that group while its leader is still the process it names (a pid used
    again since is never touched) and its server is gone (one this start did not find keeps its chart: the v0.5.0
    re-review's R1). A leader that died before its engine leaves a group with no leader: that one is killed only when
    a member carries this chart's job id in the environment it was started with (`JOB_ENV`). Chosen over a parent-death
    signal (prctl PR_SET_PDEATHSIG): that signal follows the thread that started the child, and the server starts charts
    from request and queue threads that end at once, so it would kill every chart within moments.
  * **Lyrics** (M4-06, from M4-10): the page's pasted text (`lyrics`, None when the box is empty or blank) goes only
    into the chart. The job writes it into a memory file (memfd, Linux), which the child gets as an open file and
    reads as `--lyrics=/dev/fd/<n>`: nothing on disk, and the command line, the log, the job's options (`lyrics`:
    whether given) and every event name the file, never a word of it.
  * **Pictures** (M4-11): `album_art` and `background` are the paths of images uploaded through the page; the server
    puts them in for the page's upload ids (server.py: a path never comes from the page) and they become
    --album-art and --background. The job's options say whether each was given.
  * **Stems and the audio** (M8-12): `stems` (off by default) becomes --stems, the six stems as FLAC in
    "<the song folder> (stems)" beside it, whose staging folder a cancel deletes too; `one_audio` (off: Clone Hero's
    multitrack audio, the default) becomes --one-audio. Both are per song: the queue keeps them for a waiting song.
  * **The estimate** (M7-10): how long the chart usually takes (estimate.for_job, which the server works out from
    the upload's length, the options and the doctor summary), given to `start` and kept as it is in the job's
    snapshot (`estimate`, None without one) for the progress screen; and with it, the time left once the guitar's
    first take is timed (`remaining`: estimate.remaining from the estimate and the events' `at`, M8-04; None before,
    without an estimate, or when a bug in it is caught: the snapshot never fails for it).
  * **The queue** (M8-10, `Queue`, DESIGN.md 4.5): the server's waiting list over these jobs, still one child
    process group at a time. `Jobs.on_end` (on a thread of its own) tells it a job has ended, and it starts the next
    waiting song; <home>/state/queue.json keeps the list (no lyrics), and after a restart the queue waits for Carry
    on. A finished song that leaves the list (Clear the list, Remove, the trim) stays known by its job id through its
    chart in the library (`Queue.dropped_chart`, for the server's life), so a Look still open on it keeps working.
  * **The library** (M8-13, "Your charts", DESIGN.md 4.5): every chart the page has made stays in
    <home>/library/<16 hex>/<name>/ with its report.json, and `library` reads them all, newest first (report.json's
    time), for the page's list: the song.ini's name and artist, the gate's verdict, the audio (one file or split,
    M8-12), whether the stems were saved beside it, and whether Look can show it (`look`: the song's work folder is
    still in the cache, cache.by_key by the upload's 16 hex, the song file's key, and its pipeline.json says its last
    chart is this folder). A folder whose report.json cannot be read is listed by its name (`readable` false), never
    hidden; one without a report.json is not a chart. A chart's id is `<16 hex>:<its folder's name>` (`LIBRARY_ID`),
    looked up among the folders the library holds (`find_chart`), never made into a path; `Charted` is a chart as the
    routes by id take it (a `result` made from its folder), so Install, Open, the stems' zip and Look are the queue's
    own routes. Nothing here deletes a chart.
  * **Versions** (M8-14): a chart made with seed N > 0 is version N + 1, in <16 hex>/v<N + 1>/<name>/ (`VERSION_DIR`),
    with the id `<16 hex>:<name>:v<N + 1>`; the first keeps its folder and id. The library lists a song's versions
    together (its newest chart's time, then each newest first), each with its `version` and `seed` (report.json's
    `pipeline.seed`, else the folder's version less 1), and what "Chart it differently" needs: `guitar` (the chart has
    a guitar part: only it changes with the seed), `lyrics` (the chart had pasted lyrics, which are never kept) and
    `upload` (the song file's 16 hex). `rechart` turns a chart's report.json back into the page's options. The
    queue's duplicate rule keys on the upload and the seed, so a version is never refused as the same song.
  * **Two engines for guitar and bass** (the options' `engine`): a song charted by one and then by the other gets two
    charts, each in a folder of its own, as versions of the song. A song dropped again replaces the chart that the form
    made with its engine before (`form_seed`), never another version; an engine that has none gets version 1, or the
    next number where the other engine has that (server.App.placed). `chart_engine` reads which one made a chart; a chart
    from before there were two, and an entry or a page that names none, is the old one's. The new one has no takes: a
    number asked for is left out (remembered.TAKES_ENGINES).
"""
from __future__ import annotations

import glob
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .. import cache, device, proc
from ..clonehero import REPLACED
from ..errors import InputError
from . import estimate as estimates
from . import remembered
from ..timed import DIFFICULTIES, INSTRUMENTS

EVENT_PREFIX = "@@songcharter "   # cli.EVENT_PREFIX (not imported: the cli module is the child's)
CLOSING = ("result", "error", "cancelled")   # the events after which a job's stream ends
META_FLAGS = {"title": "--title", "artist": "--artist", "album": "--album", "year": "--year", "genre": "--genre"}
IMAGE_FLAGS = {"album_art": "--album-art", "background": "--background"}
LIBRARY_NAME_MAX = 80   # the library folder's name: at most this many UTF-16 code units (the module docstring)
OPTION_KEYS = (*META_FLAGS, "instruments", "levels", "solos", "engine", "takes", "device", "threads", "preview", "lyrics",
               *IMAGE_FLAGS, "stems", "one_audio", "seed", "name", "unheard")
TAIL_LINES = 8                     # the log's last lines in an error the job writes itself
EXIT_S = 30.0                      # and then this long before it is killed: a hang at exit holds the whole list
JOB_ENV = "SONGCHARTER_JOB"        # the job's id, in the environment of its chart and of all that chart starts
END_WAIT_S = 10.0                  # how long a new job waits for one whose closing event is out to exit
# an error the job writes itself (the child sent none) in plain words, for the queue's list (M8-10's review, P-F4;
# the Done screen keeps the whole message, with the log's last lines)
PLAIN_MEMORY = "Stopped: the PC ran short of memory, perhaps (Look shows the details)"
PLAIN_STOPPED = "Stopped by the system (Look shows the details)"
PLAIN_SILENT = "It stopped without saying why (Look shows the details)"
# after a crash once the new chart was in place (put_back)
KEPT_NEW = ("The new chart was already made: it is kept in songcharter's replaced folder, and the chart you had is back "
            "in its place.")


class JobRunning(Exception):
    """A job is running already (the server answers 409)."""


class NotRunning(Exception):
    """No job is running (cancel: 409)."""


def parse_line(line: str) -> dict | None:
    """The event in a `@@songcharter <json>` line (a JSON object with "event"), else None."""
    if not line.startswith(EVENT_PREFIX):
        return None
    try:
        event = json.loads(line[len(EVENT_PREFIX):])
    except ValueError:
        return None
    return event if isinstance(event, dict) and isinstance(event.get("event"), str) else None


@dataclass(frozen=True)
class ChartOptions:
    """The page's options, checked (`parse_options`): what pipeline.Options takes, and the song.ini values."""
    instruments: tuple[str, ...] = INSTRUMENTS
    levels: tuple[str, ...] = ("expert",)
    solos: str | tuple[str, ...] = "labels"
    takes: int | None = None
    device: str = "auto"
    threads: int | None = None
    preview: bool = True
    metadata: Mapping[str, str] = field(default_factory=dict)   # title, artist, album, year, genre: the non-blank
    lyrics: str | None = field(default=None, repr=False)       # the pasted text, None without: never shown, never kept
    album_art: str | None = None   # an uploaded image's path (the server's, for the page's upload id), None without
    background: str | None = None
    stems: bool = False       # also the six stems as FLAC beside the song folder (--stems, M8-12)
    one_audio: bool = False   # one song.ogg, not Clone Hero's multitrack audio (--one-audio, M8-12)
    seed: int = 0             # the guitar takes' seeds moved on by this (--seed, M8-14): version seed + 1
    # who charts guitar and bass (--engine, always passed): the old one for whoever names none (an entry or a page from
    # before there were two), whatever a person gets who chooses none (remembered.FIRST_ENGINE)
    engine: str = remembered.OLD
    name: str | None = None   # the library folder's name (a version's: its first chart's, folder_name), else made
    unheard: tuple[str, ...] = ()   # asked for once, and this engine heard nothing in them (--unheard; rechart)

    def as_dict(self) -> dict:
        """The options as the job's records show them: `lyrics` is whether some were given, never the text."""
        return {"instruments": list(self.instruments), "levels": list(self.levels),
                "solos": self.solos if isinstance(self.solos, str) else list(self.solos), "takes": self.takes,
                "device": self.device, "threads": self.threads, "preview": self.preview,
                "lyrics": self.lyrics is not None, "album_art": self.album_art is not None,
                "background": self.background is not None, "stems": self.stems, "one_audio": self.one_audio,
                "seed": self.seed, "name": self.name, **self.metadata,
                **({} if self.engine == remembered.OLD else {"engine": self.engine}),   # as before there were two
                **({"unheard": list(self.unheard)} if self.unheard else {})}


def _words(raw: Any, what: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise InputError(f"{what} is a list of names, not {raw!r}")
    return tuple(x.strip().lower() for x in raw)


def folder_name(raw: Any) -> str | None:
    """The `name` option (M8-14): a library folder's name as one path component, else an InputError; None for none.
    Not "." or "..", not hidden, no separator, colon or control character, at most 255 bytes, not a version folder's
    name (v2, ...) and not a failed build's (".failed"): the name a chart in the library already has."""
    if raw is None:
        return None
    if (not isinstance(raw, str) or not raw.strip() or raw != raw.strip() or raw in (".", "..") or raw.startswith(".")
            or any(c in raw for c in '/\\:') or any(ord(c) < 32 or ord(c) == 127 for c in raw)
            or not _writable(raw) or len(raw.encode("utf-8")) > 255 or VERSION_DIR.match(raw) or raw.endswith(FAILED)):
        raise InputError(f"name is a song folder's name, not {str(raw)[:90]!r}")
    return raw


def _writable(value: Any) -> bool:
    """Whether every text in a request's `value` can go into a file and onto a command line: UTF-8, with no NUL (a
    half of a surrogate pair comes through JSON)."""
    if isinstance(value, (list, tuple)):
        return all(map(_writable, value))
    if not isinstance(value, str):
        return True
    try:
        return b"\0" not in value.encode("utf-8")
    except UnicodeEncodeError:
        return False


def parse_options(raw: Any) -> ChartOptions:
    """The page's options (a JSON object; a missing key or null is the command line's default) checked as
    pipeline.Options.check() checks them; an InputError with its message otherwise."""
    from ..pipeline import Options   # numpy loads with it
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise InputError(f"options is an object, not {raw!r}")
    unknown = sorted(set(raw) - set(OPTION_KEYS))
    if unknown:
        raise InputError(f"unknown option(s): {', '.join(unknown)} (known: {', '.join(OPTION_KEYS)})")
    for key, value in raw.items():
        if key != "name" and not _writable(value):   # the option alone, never a lyric's words (`name`: folder_name)
            raise InputError(f"{key} holds a character that songcharter cannot write down: delete it, or type it again")
    meta = {}
    for key in META_FLAGS:
        value = raw.get(key)
        if value is not None and not isinstance(value, str):
            raise InputError(f"{key} is text, not {value!r}")
        if value and value.strip():
            meta[key] = " ".join(value.split())
    get = {k: raw[k] for k in OPTION_KEYS if raw.get(k) is not None}
    instruments = _words(get["instruments"], "instruments") if "instruments" in get else INSTRUMENTS
    unheard = _words(get["unheard"], "unheard") if "unheard" in get else ()
    levels = _words(get["levels"], "levels") if "levels" in get else ("expert",)
    solos = get.get("solos", "labels")
    if isinstance(solos, str):
        solos = solos.strip().lower()
    elif isinstance(solos, list) and all(isinstance(x, str) for x in solos):
        solos = tuple(" ".join(x.split()) for x in solos)
        if any("," in x for x in solos):
            raise InputError("a solo section's name cannot hold a comma (the command line separates names with them)")
    preview = get.get("preview", True)
    lyrics = get.get("lyrics")
    if lyrics is not None and not isinstance(lyrics, str):
        raise InputError(f"lyrics is text, not a {type(lyrics).__name__}")   # the type alone: never the words
    for key in IMAGE_FLAGS:
        if key in get and not isinstance(get[key], str):
            raise InputError(f"{key} is an uploaded image, not {get[key]!r}")
    engine, takes = get.get("engine", remembered.OLD), get.get("takes")
    if engine not in remembered.TAKES_ENGINES:
        takes = None   # it has no takes: a number here comes from an old chart or an old queue
    options = ChartOptions(instruments=instruments, levels=levels, solos=solos, takes=takes, engine=engine,
                           device=get.get("device", "auto"), threads=get.get("threads"), preview=preview,
                           metadata=meta, lyrics=lyrics if lyrics and lyrics.strip() else None,
                           album_art=get.get("album_art"), background=get.get("background"),
                           stems=get.get("stems", False), one_audio=get.get("one_audio", False),
                           seed=get.get("seed", 0), name=folder_name(get.get("name")), unheard=unheard)
    pipeline_meta = {"name" if k == "title" else k: v for k, v in meta.items()}
    Options(instruments=options.instruments, takes=options.takes, device=options.device, threads=options.threads,
            metadata=pipeline_meta, solos=options.solos, levels=options.levels, preview=options.preview,
            lyrics=options.lyrics, album_art=options.album_art, background=options.background, stems=options.stems,
            one_audio=options.one_audio, engine=options.engine, seed=options.seed, unheard=options.unheard).check()
    return options


def threads_for(options: ChartOptions, auto_device: str | None) -> int | None:
    """--threads: the options', else device.default_threads() when the run is on the CPU (asked for, or "auto"
    where the doctor summary's device is the CPU), else None (the libraries' own default)."""
    if options.threads is not None:
        return options.threads
    on_cpu = options.device == "cpu" or (options.device == "auto" and auto_device == "cpu")
    return device.default_threads() if on_cpu else None


def chart_command(song: Path, out: Path, options: ChartOptions, threads: int | None) -> list[str]:
    """`songcharter chart` for the job, every option as the command line takes it."""
    solos = options.solos if isinstance(options.solos, str) else ",".join(options.solos)
    levels = [d for d in DIFFICULTIES if d in options.levels]
    cmd = [sys.executable, "-m", "songcharter.cli", "chart", str(song), f"--out={out}", "--events",
           f"--instruments={','.join(options.instruments)}", f"--levels={','.join(levels)}", f"--solos={solos}",
           # by name, whichever it is: the command line's own default is another matter, and can change
           f"--device={options.device}", f"--engine={options.engine}"]
    if options.takes is not None:
        cmd.append(f"--takes={options.takes}")
    if options.seed:   # the default (0) is left out: the command line every earlier version gave
        cmd.append(f"--seed={options.seed}")
    if options.unheard:
        cmd.append(f"--unheard={','.join(options.unheard)}")
    if threads is not None:
        cmd.append(f"--threads={threads}")
    if not options.preview:
        cmd.append("--no-preview")
    if options.stems:
        cmd.append("--stems")
    if options.one_audio:
        cmd.append("--one-audio")
    cmd += [f"{flag}={options.metadata[key]}" for key, flag in META_FLAGS.items() if key in options.metadata]
    cmd += [f"{flag}={getattr(options, key)}" for key, flag in IMAGE_FLAGS.items() if getattr(options, key)]
    return cmd


def lyrics_file(text: str) -> int:
    """A memory file (memfd: in memory, never on disk) holding `text` as UTF-8, at its start: its descriptor, which the
    child reads as /dev/fd/<n>. Close-on-exec, so only a child it is passed to (pass_fds) gets it."""
    fd = os.memfd_create("songcharter-lyrics", os.MFD_CLOEXEC)
    try:
        view = memoryview(text.encode("utf-8"))
        while view:
            view = view[os.write(fd, view):]
        os.lseek(fd, 0, os.SEEK_SET)
    except BaseException:
        os.close(fd)
        raise
    return fd


def output_folder(home: Path, upload: Mapping[str, Any], options: ChartOptions) -> Path:
    """<home>/library/<the upload's id>/<cache.safe_name(f"{artist} - {title}", LIBRARY_NAME_MAX)>, or the options'
    `name` when given (a version's: its first chart's folder's name, M8-14); for a seed N > 0, version N + 1's:
    <home>/library/<the upload's id>/v<N + 1>/<the name>."""
    tags = upload.get("metadata") or {}
    artist = options.metadata.get("artist") or tags.get("artist") or "Unknown"
    title = options.metadata.get("title") or tags.get("name") or Path(upload["path"]).stem
    base = home / "library" / upload["id"]
    if options.seed:
        base = base / f"v{options.seed + 1}"
    return base / (options.name or cache.safe_name(f"{artist} - {title}", LIBRARY_NAME_MAX))


def partial_folders(out: Path) -> list[Path]:
    """assemble's staging folders for the output `out`, and the stems export's: .<name>.*.partial and
    .<name> (stems).*.partial beside it (the name escaped: a song's name keeps [ and ], which a glob reads as a
    character class)."""
    try:
        return sorted(p for name in (out.name, out.name + " (stems)")
                      for p in out.parent.glob(f".{glob.escape(name)}.*.partial") if p.is_dir())
    except OSError:
        return []


def _stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def _rmdir(folder: Path) -> None:
    """Delete `folder` when it is empty."""
    try:
        folder.rmdir()
    except OSError:
        pass


def pid_path(home: Path) -> Path:
    return Path(home) / "state" / "chart.pid"


def proc_start(pid: int) -> str | None:
    """The process's start time (/proc/<pid>/stat's 22nd field, clock ticks since boot), which a pid used again
    later does not share; None when there is no such process, or no /proc."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
    except OSError:
        return None
    fields = stat.rpartition(")")[2].split()   # from the 3rd field, the state
    return fields[19] if len(fields) > 19 else None


def job_members(pgid: int, job: str) -> bool:
    """Whether the process group `pgid` has a running member that job `job`'s chart started: in the session that chart
    led (its number the group's own) and with the job's id in its environment (`JOB_ENV`). A group whose number was
    given out again has none."""
    mark = f"{JOB_ENV}={job}".encode()
    try:
        names = [n for n in os.listdir("/proc") if n.isdigit()]
    except OSError:
        return False
    for name in names:
        try:
            stat = Path(f"/proc/{name}/stat").read_text(encoding="ascii", errors="replace")
            state, _, group, session = stat.rpartition(")")[2].split()[:4]
            if state != "Z" and group == session == str(pgid) and \
                    mark in Path(f"/proc/{name}/environ").read_bytes().split(b"\0"):
                return True
        except (OSError, ValueError):   # gone meanwhile, or another user's
            continue
    return False


def put_back(home: Path, event: Mapping[str, str], log: Callable[[str], None], finished: bool = False) -> Path | None:
    """A chart that ended without a result after its build took the earlier chart's place (its `earlier` event,
    `event`): the earlier one back where it was, and the new one away: into replaced/ (returned) when somebody has
    touched it since (assemble.as_built) or when it is to be kept (`finished`), else deleted. When a rename fails, both
    stay as they are. The song's work folder then holds the new chart's preview, so it stops claiming a chart."""
    from ..assemble import as_built, keep_folder   # numpy loads with it
    was, kept = Path(event["was"]), Path(event["folder"])
    aside, delete = was.with_name(f".{was.name}.{secrets.token_hex(4)}.partial"), not finished and as_built(was)
    try:
        if not delete:
            aside = keep_folder(home / REPLACED, was.name)
        os.rename(was, aside)
        try:
            os.rename(kept, was)
        except OSError:
            os.rename(aside, was)
            raise
    except OSError as e:
        log(f"the earlier chart stays in {kept}: it could not be put back ({e})")
        if aside.parent != was.parent:
            _rmdir(aside.parent)
        return None
    if delete:
        shutil.rmtree(aside, ignore_errors=True)
    _rmdir(kept.parent)
    _forget_look(was)
    log(f"the earlier chart is back in {was}" + ("" if delete else f"; the new one is kept in {aside}"))
    return None if delete else aside


def _forget_look(folder: Path) -> None:
    """The preview in the work folder of `folder`'s song deleted, and its pipeline.json made to name no chart
    (last_chart_is), so Look shows no other chart's pictures."""
    try:
        work = cache.by_key(cache.cache_root().expanduser(), upload_of(folder))
        if work is None:
            return
        shutil.rmtree(work / "preview", ignore_errors=True)
        path = work / "pipeline.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record.pop("assemble", None)
        record["preview"] = {}
        _write(path, json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def _write(path: Path, text: str) -> None:
    """`path` written whole, through a temporary file beside it."""
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def stop_orphan(home: Path, log: Callable[[str], None] | None = None,
                timeout: float = proc.KILL_TIMEOUT_S) -> int | None:
    """At the server's start (server._main, once its port is bound): a chart that chart.pid names and that still
    runs, its leader the very process that was started (its start time the same), whose server (chart.pid's
    `server`, with its start time) is gone, was left by a server killed outright; its whole process group gets
    SIGTERM, then SIGKILL after `timeout` s (the module docstring: an orphan). So does what is left of the group when
    its leader has gone, once a member proves to be that chart's (`job_members`). A server still running (one this start
    did not find: slow to answer, or on another --port) keeps its chart and chart.pid (the v0.5.0 re-review's R1).
    Otherwise the chart it was replacing goes back (chart.pid's `earlier`: `put_back`), and chart.pid goes, unless it
    names another chart by then. Returns the pid stopped, else None."""
    log = log or (lambda text: None)
    path, was = pid_path(home), None
    try:
        was = path.read_bytes()
        record = json.loads(was.decode("utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        record = None
    pid = record.get("pid") if isinstance(record, dict) else None
    server = record.get("server") if isinstance(record, dict) else None
    if (isinstance(server, int) and not isinstance(server, bool) and server > 1 and proc.alive(server)
            and proc_start(server) is not None and proc_start(server) == record.get("server_start")):
        return None   # its server is alive: not an orphan
    stopped, runs = None, False
    named = isinstance(pid, int) and not isinstance(pid, bool) and pid > 1
    if named and (isinstance(record.get("start"), str) and proc.alive(pid) and proc_start(pid) == record["start"]
                  or isinstance(record.get("job"), str) and job_members(pid, record["job"])):
        try:
            os.killpg(pid, signal.SIGTERM)   # its pid is its group's: a session of its own (proc.start)
            deadline = time.monotonic() + timeout
            while proc.group_alive(pid) and time.monotonic() < deadline:
                time.sleep(proc.POLL_S)
            if proc.group_alive(pid):
                os.killpg(pid, signal.SIGKILL)
            stopped = pid
        except ProcessLookupError:
            stopped = pid
        except OSError as e:
            runs = True
            log(f"a chart left running (pid {pid}) could not be stopped: {e}")
        if stopped is not None:
            log(f"a chart left running by a songcharter that was stopped outright (job {record.get('job')}, pid {pid}) "
                "was stopped; its song waits for Carry on")
    earlier = record.get("earlier") if isinstance(record, dict) else None
    if not runs and isinstance(earlier, dict) and all(isinstance(earlier.get(k), str) for k in ("was", "folder")):
        put_back(Path(home), earlier, lambda text: log(f"job {record.get('job')}: {text}"))
    try:
        if was is None or path.read_bytes() == was:
            path.unlink()
    except OSError:
        pass
    return stopped


@dataclass
class Job:
    id: str
    upload: dict
    options: ChartOptions
    command: list[str]
    out: Path
    log: Path
    started: float = field(default_factory=time.time)
    state: str = "running"                 # running, done, failed, cancelled
    events: list[dict] = field(default_factory=list)
    returncode: int | None = None
    ended: float | None = None
    tree: proc.Tree | None = None
    cancelling: bool = False
    tail: list[str] = field(default_factory=list)   # the log's last lines, for an error the job writes itself
    estimate: dict | None = None           # how long it usually takes (estimate.for_job), for the progress screen
    cond: threading.Condition = field(default_factory=threading.Condition)
    reader: threading.Thread | None = None

    def add(self, event: dict) -> None:
        with self.cond:
            self.events.append({**event, "at": round(time.time(), 3)})
            self.cond.notify_all()

    def wait_events(self, after: int, timeout: float) -> tuple[list[dict], bool]:
        """The events from index `after` on, waiting up to `timeout` s for one when there is none yet; and whether
        the job has ended (no more will come)."""
        with self.cond:
            if len(self.events) <= after and self.state == "running":
                self.cond.wait(timeout)
            return list(self.events[after:]), self.state != "running"

    def wait_end(self, timeout: float) -> bool:
        """Wait up to `timeout` s for the job to end (its closing event comes just before its process exits);
        whether it has."""
        with self.cond:
            return self.cond.wait_for(lambda: self.state != "running", timeout)

    def snapshot(self, events: bool = True) -> dict:
        with self.cond:
            out = {"job": self.id, "state": self.state, "upload": {"id": self.upload["id"],
                                                                   "name": self.upload.get("name")},
                   "options": self.options.as_dict(), "out": str(self.out), "log": str(self.log),
                   "started": self.started, "ended": self.ended, "exit": self.returncode, "now": time.time(),
                   "estimate": dict(self.estimate) if self.estimate else None, "remaining": self._remaining()}
            if events:
                out["events"] = list(self.events)
            return out

    def _remaining(self) -> dict | None:
        """The time left (estimate.remaining; the module docstring), with the condition held."""
        try:
            return estimates.remaining(self.estimate, self.events)
        except Exception:  # noqa: BLE001  the progress screen keeps the first estimate
            return None

    def result(self) -> dict | None:
        """The `result` event (chart --events: ok, exit, folder, title, artist, work, preview, summary), None before
        or without one."""
        with self.cond:
            return next((e for e in reversed(self.events) if e["event"] == "result"), None)

    def earlier(self) -> dict | None:
        """The `earlier` event (where the chart this one replaced went), None without one."""
        with self.cond:
            return next((e for e in reversed(self.events) if e["event"] == "earlier"), None)

    def _closed(self) -> bool:
        return any(e["event"] in CLOSING for e in self.events)

    def _has(self, kind: str) -> bool:
        return any(e["event"] == kind for e in self.events)


class Jobs:
    """The server's one job at a time. `command` builds the child's command line (chart_command; tests stand in a
    program of their own), `env` is its environment (default: the server's; PYTHONUTF8=1 and
    JOB_ENV are added)."""

    def __init__(self, home: Path, command: Callable[[Path, Path, ChartOptions, int | None], Sequence[str]] =
                 chart_command, env: Mapping[str, str] | None = None, log: Callable[[str], None] | None = None,
                 kill_timeout: float = proc.KILL_TIMEOUT_S, exit_timeout: float = EXIT_S):
        self.home = Path(home)
        self.command = command
        self.env = env
        self.log = log or (lambda text: None)
        self.kill_timeout = kill_timeout
        self.exit_timeout = exit_timeout
        self.current: Job | None = None
        self.on_end: Callable[[Job], None] | None = None   # the queue's (M8-10): called on a thread of its own
        self._lock = threading.Lock()

    def _ended(self, job: Job) -> None:
        """A job's end state is set: `on_end` runs on a thread of its own, so the reader thread and cancel() never
        wait on the queue's lock."""
        if self.on_end is not None:
            threading.Thread(target=self.on_end, args=(job,), name=f"songcharter-ended-{job.id}", daemon=True).start()

    def _log_path(self) -> tuple[str, Path]:
        folder = self.home / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = _stamp()
        name, n = stamp, 1
        while (folder / f"job-{name}.log").exists():
            n += 1
            name = f"{stamp}-{n}"
        return name, folder / f"job-{name}.log"

    def start(self, upload: Mapping[str, Any], options: Any, auto_device: str | None = None,
              estimate: Mapping[str, Any] | None = None) -> Job:
        """Start the chart of `upload` ({"id", "path", "name", "metadata"}) with the page's `options` (parse_options;
        an InputError for bad ones), with its `estimate` (the module docstring). JobRunning while a job runs; a job
        that has sent its result or error but whose process is still exiting (a second or so) is waited for first, up
        to END_WAIT_S, as the page offers the next song as soon as the result is in."""
        opts = options if isinstance(options, ChartOptions) else parse_options(options)
        with self._lock:
            current = self.current
            if current is not None and current.state == "running":
                with current.cond:
                    closed = current._closed()
                if closed:
                    current.wait_end(END_WAIT_S)
            if current is not None and current.state == "running":
                raise JobRunning(current.id)
            song = Path(upload["path"])
            out = output_folder(self.home, upload, opts)
            cmd = [str(c) for c in self.command(song, out, opts, threads_for(opts, auto_device))]
            fd = lyrics_file(opts.lyrics) if opts.lyrics is not None else None
            cmd.append(f"--keep-earlier={self.home / REPLACED}")
            try:
                if fd is not None:
                    cmd.append(f"--lyrics=/dev/fd/{fd}")
                job_id, log = self._log_path()
                job = Job(job_id, dict(upload), opts, cmd, out, log, estimate=dict(estimate) if estimate else None)
                env = {**(os.environ if self.env is None else self.env), "PYTHONUTF8": "1", JOB_ENV: job_id}
                out.parent.mkdir(parents=True, exist_ok=True)
                with open(log, "w", encoding="utf-8") as f:
                    f.write(f"songcharter ui job {job_id}: {' '.join(cmd)}\n")
                if fd is None:
                    job.tree = proc.start(cmd, env, None, subprocess.PIPE, subprocess.STDOUT)
                else:   # proc.start's, with the lyrics' memory file passed on
                    job.tree = proc.Tree(subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                          start_new_session=True, pass_fds=(fd,)))
            finally:
                if fd is not None:
                    os.close(fd)   # the child holds its own copy
            self._mark(job)
            job.reader = threading.Thread(target=self._read, args=(job,), name=f"songcharter-job-{job_id}",
                                          daemon=True)
            self.current = job
            job.reader.start()
            threading.Thread(target=job.tree.end, args=(self.kill_timeout,), name=f"songcharter-end-{job_id}",
                             daemon=True).start()
            self.log(f"job {job_id}: started on {upload.get('name') or song.name} (pid {job.tree.pid}), into {out}; "
                     f"log {log}")
            return job

    def _read(self, job: Job) -> None:
        """The child's lines into the log and the events, to its end; the end state always follows, even when the
        log cannot be written (a full disk: the lines are read on, so the child never blocks on a full pipe)."""
        assert job.tree is not None and job.tree.stdout is not None
        hung: threading.Timer | None = None
        try:
            log = open(job.log, "a", encoding="utf-8", errors="replace")
        except OSError:
            log = None
        try:
            for raw in job.tree.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if log is not None:
                    try:
                        log.write(line + "\n")
                        log.flush()
                    except OSError:
                        log = None
                event = parse_line(line)
                if event is not None:
                    job.add(event)
                    if event["event"] in ("earlier", "result"):
                        self._mark(job)
                    if event["event"] in CLOSING and hung is None:
                        hung = threading.Timer(self.exit_timeout, self._hung, args=(job,))
                        hung.daemon = True
                        hung.start()
                elif line.strip():
                    job.tail = (job.tail + [line])[-TAIL_LINES:]
        finally:
            if log is not None:
                try:
                    log.close()
                except OSError:
                    pass
            code = job.tree.end(self.kill_timeout)
            if hung is not None:
                hung.cancel()
            if job.tree.left:
                self.log(f"job {job.id}: the chart had exited ({code}) with a program of its own still running: "
                         "stopped")
            self._finish(job, code)

    def _hung(self, job: Job) -> None:
        """A chart whose closing event is out and that has not exited in `exit_timeout` s: its tree goes, and _read
        ends the job as the event says."""
        if job.state == "running" and job.tree is not None:
            self.log(f"job {job.id}: its {job.events[-1]['event']} is out, but it did not exit in "
                     f"{self.exit_timeout:g} s: stopped")
            job.tree.kill(self.kill_timeout)

    def _mark(self, job: Job) -> None:
        """<home>/state/chart.pid for the chart that has just started (the module docstring: an orphan), and again
        with its `earlier` event once it has one, until its result; a disk that cannot take it is logged, and the
        chart goes on."""
        assert job.tree is not None
        path = pid_path(self.home)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            _write(path, json.dumps({"pid": job.tree.pid, "start": proc_start(job.tree.pid), "job": job.id,
                                     "server": os.getpid(), "server_start": proc_start(os.getpid()),
                                     "earlier": None if job.result() else job.earlier()}) + "\n")
        except OSError as e:
            self.log(f"job {job.id}: {path} could not be written ({e})")

    def _unmark(self, job: Job) -> None:
        """chart.pid away once the job's chart has ended, when it names that chart."""
        path = pid_path(self.home)
        try:
            if job.tree is not None and json.loads(path.read_text(encoding="utf-8")).get("pid") == job.tree.pid:
                path.unlink()
        except (OSError, ValueError, AttributeError):
            pass

    def _finish(self, job: Job, code: int) -> None:
        """The end state from the exit code (a cancel's is set by cancel()). A chart that has sent its result is done,
        whatever its exit: the result comes after the build is in place."""
        self._unmark(job)
        with job.cond:
            job.returncode = code
            if job.cancelling or job.state != "running":
                return
            if job._has("result"):
                job.state = "done"
            else:
                kept = self._put_back(job, crashed=True)
                job.state = "failed"
                if not job._closed():
                    if code < 0:
                        try:
                            name = signal.Signals(-code).name
                        except ValueError:
                            name = f"signal {-code}"
                        why = f"the chart was stopped by {name}" + (" (by the system: out of memory, perhaps)"
                                                                    if -code == signal.SIGKILL else "")
                        kind = "tool"
                        plain = (PLAIN_MEMORY if -code == signal.SIGKILL else PLAIN_STOPPED)
                    else:
                        why, kind = f"the chart exited {code}", "tool" if code == 2 else "bug"
                        plain = PLAIN_SILENT
                    message = why + (":\n" + "\n".join(job.tail) if job.tail else "")
                    job.events.append({"event": "error", "kind": kind, "message": message, "plain": plain,
                                       "at": round(time.time(), 3)})
                if kept is not None:
                    i = max(i for i, e in enumerate(job.events) if e["event"] in CLOSING)
                    job.events[i] = {**job.events[i], "message": f"{job.events[i].get('message')}\n{KEPT_NEW}"}
            job.ended = time.time()
            job.cond.notify_all()
        self.log(f"job {job.id}: {job.state} (exit {code})")
        self._ended(job)

    def _put_back(self, job: Job, crashed: bool = False) -> Path | None:
        """`put_back` for a job that ended without a result, when it had replaced a chart. After a crash (not his own
        cancel) a new chart that passed its check is kept too."""
        event = job.earlier()
        if event is None:
            return None
        return put_back(self.home, event, lambda text: self.log(f"job {job.id}: {text}"),
                        finished=crashed and Path(event["was"]).name == job.out.name)

    def cancel(self, job_id: str | None = None) -> Job:
        """Kill the running job's whole tree (only when it is `job_id`'s, when one is given: a Cancel the page sent
        for a song that has ended since must not reach the next, M8-10's review S-S1), mark it cancelled, delete assemble's staging beside its output. A job
        whose result or error is out keeps that outcome (done, or failed), with no `cancelled`: its chart had ended,
        and its process was only exiting (about a second after the result) when the kill came. NotRunning when none
        runs, also for a second cancel while the first is at work (the lock is held throughout, so one cancel, one
        `cancelled` event, and no job starts until the staging is gone)."""
        with self._lock:
            job = self.current
            if job is None or job.state != "running" or job.tree is None or (job_id is not None and job.id != job_id):
                raise NotRunning()
            with job.cond:
                job.cancelling = True
            code = job.tree.kill(self.kill_timeout)
            if job.reader is not None:
                job.reader.join(timeout=10)   # the pipe closes with the last process of the group
            for folder in partial_folders(job.out):
                shutil.rmtree(folder, ignore_errors=True)
            self._unmark(job)
            with job.cond:
                job.returncode = code
                if not job._has("result"):
                    self._put_back(job)
                if job._has("result"):
                    job.state = "done"      # it finished before the kill reached it (or while it was exiting)
                elif job._has("error"):
                    job.state = "failed"    # so did this one, with its error
                else:
                    job.state = "cancelled"
                    job.events.append({"event": "cancelled", "at": round(time.time(), 3)})
                job.ended = time.time()
                job.cond.notify_all()
        self.log(f"job {job.id}: {job.state} (exit {code}); the work folder's caches stay")
        self._ended(job)
        return job

    def shutdown(self) -> None:
        """The server is stopping: a running job's tree goes."""
        try:
            self.cancel()
        except NotRunning:
            pass


# ------------------------------------------------------------------------------------------------ the queue (M8-10)

QUEUE_MAX = 20            # waiting songs at most [judgement: the design note's 6.]
KEEP_FINISHED = 50        # finished songs kept in the list and queue.json, the oldest dropped first [judgement]
FAILURES_PAUSE = 2        # this many songs in a row that do not finish pause the queue (exit 2 is often the machine)
STATES = ("waiting", "charting", "ready", "check_failed", "not_finished", "cancelled")
FINISHED = STATES[2:]
RETRIED = ("not_finished", "cancelled")   # the songs Try again takes (Queue.retry)
# why it takes no other
NOT_RETRIED = {"waiting": "This song waits in the list already: it is charted in its turn.",
               "charting": "This song is charting now.", "ready": "This song is charted already.",
               "check_failed": "This song is charted already: it did not pass its check."}
LYRICS_WAIT = ("Lyrics only for a song that starts at once: songcharter keeps pasted lyrics only while it uses them. "
               "Chart this song without them, or add it once nothing is charting.")
# a song added again while it waits or charts (the same upload and seed; the v0.5.0 review's install-01, M8-14): it
# would chart twice, into the same library folder. By where it is: charting, waiting (the list paused: after a
# restart, say), waiting
ALREADY = {"charting": "This song is already in the list: it is charting now.",
           "paused": "This song is already in the list: press Carry on to chart it.",
           "waiting": "This song is already in the list: it is charted in its turn."}


class QueueFull(Exception):
    """QUEUE_MAX songs wait already (the server answers 409)."""


class NotInQueue(Exception):
    """No such song in the list, the charting one (cancel it instead), or no song waiting to pause (409)."""


def queue_path(home: Path) -> Path:
    return Path(home) / "state" / "queue.json"


def entry_seed(options: Any) -> int:
    """A queue entry's seed (its options' `seed`, M8-14): 0 when it has none (an entry from before), or one that is
    not a whole number (checked when it starts)."""
    seed = options.get("seed") if isinstance(options, Mapping) else None
    return seed if isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0 else 0


def other_engine(options: Any, closing: Mapping[str, Any]) -> str | None:
    """The engine that a song which did not finish can be charted with instead, or None: the old one, where the new
    one's error names it as the way on (its files missing, no beat or no note found, a failure of its own; not a full
    disk or a stop for memory, which are put right first)."""
    said = str(closing.get("message") or "") if closing.get("event") == "error" else ""
    new = isinstance(options, Mapping) and options.get("engine") == remembered.NEW
    return remembered.OLD if new and remembered.NAMES[remembered.OLD] in said else None


def queued_uploads(home: Path) -> set[str]:
    """The uploads queue.json's waiting songs name (each song's file and its pictures): kept past the 7 days' pruning
    until their song is charted or removed."""
    try:
        data = json.loads(queue_path(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    keep: set[str] = set()
    for e in (data.get("entries") or []) if isinstance(data, dict) else []:
        if not _entry_ok(e) or e["state"] not in ("waiting", "charting"):
            continue
        keep.add(e["upload"]["id"])
        keep.update(v for k, v in e["options"].items() if k in IMAGE_FLAGS and isinstance(v, str))
    return keep


def _entry_ok(e: Any) -> bool:
    return (isinstance(e, dict) and isinstance(e.get("id"), str) and e.get("state") in STATES
            and isinstance(e.get("upload"), dict) and isinstance(e["upload"].get("id"), str)
            and isinstance(e.get("options"), dict) and isinstance(e.get("run"), int))


class Kept:
    """A finished song's job as the queue keeps it (its closing event and times): what the routes by job id need once
    it is not the current job, after a restart too (results, preview, art, listen, install, zip, Look)."""

    def __init__(self, entry: Mapping[str, Any]):
        self.entry = entry
        self.id: str = entry["job"]
        self.state: str = entry.get("job_state") or "failed"
        self.upload = entry["upload"]
        self.started = entry.get("started")
        self.ended = entry.get("ended")

    def result(self) -> dict | None:
        closing = self.entry.get("closing")
        return dict(closing) if isinstance(closing, dict) and closing.get("event") == "result" else None

    def snapshot(self, events: bool = True) -> dict:
        closing = self.entry.get("closing")
        out = {"job": self.id, "state": self.state, "upload": {"id": self.upload.get("id"),
                                                               "name": self.upload.get("name")},
               "options": dict(self.entry.get("options") or {}), "started": self.started, "ended": self.ended,
               "exit": None, "now": time.time(), "estimate": self.entry.get("estimate"), "remaining": None,
               "kept": True}
        if events:
            out["events"] = [dict(closing)] if isinstance(closing, dict) else []
        return out


class Queue:
    """The server's waiting list (M8-10, DESIGN.md 4.5): songs added with their options (checked when added), charted
    one after the other by `jobs` (its one child process group at a time), the next started by the server itself when
    one ends (Jobs.on_end), so a closed or hidden tab never stops the evening. Kept in <home>/state/queue.json (whole,
    through a temporary file), with no lyrics: a song that waits never has them (LYRICS_WAIT).

    `prepare(entry)` gives (the upload's record, the ChartOptions, the doctor's device) for a song about to start (an
    InputError when its file or a picture is gone); `disk_low()` a message when the disk is under device.MIN_FREE,
    else None, asked before each song the queue starts itself.

      * **A restart:** the song that was charting goes back to waiting at the top (its stages' and takes' caches stay),
        and with songs waiting the queue is paused ("restart") until Carry on or Clear the list.
      * **Cancel** (Jobs.cancel) ends the charting song only, as `cancelled`; the next starts.
      * **Pause** ("you"): the charting song finishes and none starts until Carry on.
      * **Two songs in a row that do not finish** (exit 2 or 3, killed, or a song that cannot start) pause the queue
        ("failures"); a failed check (exit 1) is a finished chart, "check_failed".
        A song that cannot be charted (the error's kind "song": its file cannot be read, or the new engine finds no beat
        or no notes in it) is not counted: the next song has its own.
      * **The disk** under device.MIN_FREE before a song: paused ("disk", with why).
      * **A bug** while the next song starts: paused ("problem"), so the page says so and Carry on goes on; never a
        list that stands still without a word.
      * **Try again** (`retry`) on a song that did not finish or was cancelled: the same row, with its own options.
    """

    def __init__(self, jobs: Jobs, home: Path, prepare: Callable[[dict], tuple[Mapping, ChartOptions, str | None]],
                 disk_low: Callable[[], str | None] = lambda: None, log: Callable[[str], None] | None = None):
        self.jobs = jobs
        self.path = queue_path(home)
        self.prepare = prepare
        self.disk_low = disk_low
        self.log = log or (lambda text: None)
        self._lock = threading.RLock()
        self.entries: list[dict] = []
        self.paused: str | None = None   # restart, you, failures, disk, problem; None: it goes on
        self.why: str | None = None      # the disk's message
        self.restarted = 0               # the songs that were waiting when songcharter closed
        self.failures = 0                # songs in a row that did not finish
        self.run = 0                     # the current evening's number: a song added to an idle queue starts one
        self.stopping = False
        self.dropped: dict[str, str] = {}   # a finished song's job id -> its chart's library id, once out of the list
        jobs.on_end = self._on_end
        self._load()

    def held(self) -> threading.RLock:
        """`with queue.held():` no song starts and no request changes or reads the list; each waits until it is over
        (the server's start, while it stops a chart that a killed songcharter left)."""
        return self._lock

    # --- queue.json
    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            self.log(f"queue: {self.path} could not be read ({e}): the list starts empty")
            return
        if not isinstance(data, dict):
            return
        self.entries = [e for e in data.get("entries") or [] if _entry_ok(e)]
        for e in self.entries:
            if e["state"] == "charting":   # stopped while it charted: back to waiting at the top
                self._back(e)
        run = data.get("run")
        self.run = run if isinstance(run, int) else max((e["run"] for e in self.entries), default=0)
        waiting = len(self._waiting())
        if waiting:
            self.paused, self.restarted = "restart", waiting
            self.log(f"queue: {waiting} song(s) were waiting when songcharter closed: paused until Carry on")

    def _save(self) -> None:
        tmp = self.path.with_name(self.path.name + ".part")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps({"version": 1, "run": self.run, "entries": self.entries}, indent=1,
                                      ensure_ascii=False, default=str) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except (OSError, ValueError) as e:   # a full disk, or a text that cannot be written: it goes on in memory
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            self.log(f"queue: {self.path} could not be written ({e})")

    # --- reading the list
    def _waiting(self) -> list[dict]:
        return [e for e in self.entries if e["state"] == "waiting"]

    def _charting(self) -> dict | None:
        return next((e for e in self.entries if e["state"] == "charting"), None)

    def _find(self, entry_id: Any) -> dict | None:
        return next((e for e in self.entries if e["id"] == entry_id), None)

    def job(self, job_id: str) -> Job | Kept | None:
        """The job of that id: the current one, else a finished song's as the queue keeps it; None for any other."""
        cur = self.jobs.current
        if cur is not None and cur.id == job_id:
            return cur
        with self._lock:
            entry = next((e for e in self.entries if e.get("job") == job_id and e["state"] in FINISHED), None)
            return Kept(entry) if entry is not None else None

    def snapshot_entries(self) -> list[dict]:
        """A copy of the list's entries as kept, their options among them (the server's next seed reads their seeds,
        M8-14)."""
        with self._lock:
            return [dict(e) for e in self.entries]

    def dropped_chart(self, job_id: str) -> str | None:
        """The library id of the chart a finished song made, once Clear the list, Remove or the trim has taken the
        song out of the list (`_drop`), for this server's life; None for any other id. A Done screen still open on
        that song (a Look) names it by its job id: its chart is a library chart, so the server finds it there
        (server.py's Handler._job; the v0.5.0 review's correct-1)."""
        with self._lock:
            return self.dropped.get(job_id)

    def _drop(self, gone: Sequence[dict]) -> None:
        """Songs leaving the list: each finished one's chart (its result's folder) recorded by its job id."""
        for e in gone:
            closing = e.get("closing") if isinstance(e.get("closing"), dict) else {}
            folder = closing.get("folder") if closing.get("event") == "result" else None
            if isinstance(e.get("job"), str) and folder:
                self.dropped[e["job"]] = chart_id(Path(str(folder)))

    def snapshot(self) -> dict:
        """GET /api/queue: {"paused", "why", "restarted", "run", "max", "entries", "left"} (DESIGN.md 4.5). An
        entry's `engine` is who charts its guitar and bass, null with neither."""
        with self._lock:
            self._settle()
            waiting = bool(self._waiting())
            by = {e["id"]: (e["options"].get("engine") or remembered.OLD) if
                  {"guitar", "bass"} & set(e["options"].get("instruments") or INSTRUMENTS) else None
                  for e in self.entries}
            return {"paused": self.paused if waiting else None, "why": self.why if waiting else None,
                    "restarted": self.restarted if waiting and self.paused == "restart" else 0,
                    "run": self.run, "max": QUEUE_MAX,
                    "entries": [{**self._public(e), "engine": by[e["id"]]} for e in self.entries],
                    "left": self._left()}

    @staticmethod
    def _public(e: dict) -> dict:
        closing = e.get("closing") if isinstance(e.get("closing"), dict) else {}
        folder = closing.get("folder") if closing.get("event") == "result" else None
        chart = Path(str(folder)).name if folder else None
        if chart and chart.endswith(".failed"):
            chart = chart[:-len(".failed")]
        titled = closing if folder else {}   # a result kept by an earlier build has neither: the page says `chart`
        message = (closing.get("plain") or closing.get("message")) if closing.get("event") == "error" else None
        return {"id": e["id"], "run": e["run"], "name": e["upload"].get("name"), "chart": chart,
                "library": chart_id(Path(str(folder))) if folder else None,   # its row in GET /api/library
                "title": titled.get("title"), "artist": titled.get("artist"), "state": e["state"],
                "version": entry_seed(e["options"]) + 1, "job": e.get("job"), "estimate": e.get("estimate"),
                "added": e.get("added"),
                "started": e.get("started"), "ended": e.get("ended"),
                "error": str(message).split("\n", 1)[0].rstrip(":") if message else None,
                "lyrics": bool(e.get("lyrics")), "lyrics_lost": bool(e.get("lyrics_lost")),
                "gpu": closing.get("kind") == "gpu" and e["options"].get("device") != "cpu",
                "other": other_engine(e["options"], closing)}

    def _left(self) -> dict | None:
        """The whole queue's time left: the waiting songs' ranges summed, with the charting song's time left (its
        re-estimate once a take is timed; before, its range less the time it has run), each at least 0; None with
        nothing to chart, or a song without an estimate."""
        waiting, charting = self._waiting(), self._charting()
        if not waiting and charting is None:
            return None
        low = high = 0.0
        for e in waiting:
            est = e.get("estimate") or {}
            if not isinstance(est.get("low_s"), (int, float)) or not isinstance(est.get("high_s"), (int, float)):
                return None
            low, high = low + est["low_s"], high + est["high_s"]
        if charting is not None:
            job = self.jobs.current
            if job is None or job.id != charting.get("job"):
                return None
            snap = job.snapshot(events=False)
            rem, est, now = snap.get("remaining") or {}, snap.get("estimate") or {}, time.time()
            if rem.get("from") is not None and rem.get("high_s") is not None:
                lo, hi = rem["low_s"] - (now - rem["from"]), rem["high_s"] - (now - rem["from"])
            elif isinstance(est.get("low_s"), (int, float)) and isinstance(est.get("high_s"), (int, float)):
                lo, hi = est["low_s"] - (now - job.started), est["high_s"] - (now - job.started)
            else:
                return None
            low, high = low + max(0.0, lo), high + max(0.0, hi)
        return {"low_s": round(low), "high_s": round(high), "songs": len(waiting) + (charting is not None)}

    # --- changing it
    def add(self, upload: Mapping[str, Any], options: Mapping[str, Any], estimate: Mapping[str, Any] | None = None,
            lyrics: str | None = None) -> tuple[dict, Job | None]:
        """A song at the end of the list, with the page's `options` as checked (the pictures as upload ids, no
        lyrics) and its estimate: (its entry, its job when it starts at once: nothing charting and none waiting).
        `lyrics` only for a song that starts at once, else an InputError (LYRICS_WAIT); QueueFull at QUEUE_MAX waiting;
        an InputError (ALREADY) for a song whose upload is already waiting or charting with the same seed (a finished
        one may be charted again; another seed is another version, M8-14); prepare's InputError, or JobRunning, for a
        song that cannot start at once (it is not kept). A chart whose result is out and whose process is still
        exiting is waited for first, as Jobs.start does."""
        self._let_exit()
        with self._lock:
            self._settle()
            self._not_listed(upload, options)
            waiting = self._waiting()
            now = self._charting() is None and not waiting
            self._room(now, waiting, lyrics)
            if now:   # a new evening
                self.run, self.failures, self.paused, self.why, self.restarted = self.run + 1, 0, None, None, 0
            entry = {"id": secrets.token_hex(6), "run": self.run,
                     "upload": {k: upload.get(k) for k in ("id", "name", "seconds")},
                     "options": self._options(options),
                     "estimate": dict(estimate) if estimate else None, "state": "waiting", "job": None,
                     "lyrics": lyrics is not None,   # whether it had some, never the text (S-S2)
                     "job_state": None, "added": time.time(), "started": None, "ended": None, "closing": None}
            self.entries.append(entry)
            job = None
            if now:
                try:
                    job = self._start(entry, lyrics)
                except BaseException:
                    self.entries.remove(entry)
                    raise
            try:
                self._trim()
                self._save()
            except BaseException:
                if job is None:   # refused: it must not wait in the list all the same
                    self.entries.remove(entry)
                raise
            self.log(f"queue: {entry['upload'].get('name')} " + (f"started (job {job.id})" if job else
                                                                 f"waits ({len(self._waiting())} waiting)"))
            return dict(entry), job

    @staticmethod
    def _options(options: Mapping[str, Any]) -> dict:
        """A song's options as the list keeps them: no lyrics, and the old engine left out, as before there were two."""
        return {k: v for k, v in options.items() if k != "lyrics" and (k, v) != ("engine", remembered.OLD)}

    def _let_exit(self) -> None:
        """A chart whose result is out and whose process is still exiting is waited for."""
        cur = self.jobs.current
        if cur is not None and cur.state == "running":
            with cur.cond:
                closed = cur._closed()
            if closed:
                cur.wait_end(END_WAIT_S)

    def _not_listed(self, upload: Mapping[str, Any], options: Mapping[str, Any]) -> None:
        """An InputError (ALREADY) when the same upload with the same seed waits or charts already."""
        seed = entry_seed(options)
        same = next((e for e in self.entries if e["state"] in ("waiting", "charting")
                     and e["upload"].get("id") == upload.get("id") and entry_seed(e["options"]) == seed), None)
        if same is not None:
            raise InputError(ALREADY["charting" if same["state"] == "charting" else
                                     "paused" if self.paused is not None else "waiting"])

    @staticmethod
    def _room(now: bool, waiting: Sequence[dict], lyrics: str | None) -> None:
        """What a song that cannot start at once (`now` false) is refused for: lyrics, or a full list."""
        if not now and lyrics is not None:
            raise InputError(LYRICS_WAIT)
        if not now and len(waiting) >= QUEUE_MAX:
            raise QueueFull(f"{QUEUE_MAX} song{' is' if QUEUE_MAX == 1 else 's are'} waiting already: add more "
                            "once some are charted")

    def retry(self, entry_id: Any, options: Mapping[str, Any], estimate: Mapping[str, Any] | None = None,
              lyrics: str | None = None) -> tuple[dict, Job | None]:
        """Try again: a song of the list that did not finish or was cancelled (else NotInQueue) charted again with
        `options` (its own: server.py's Handler._retry), in the row it has: (its entry, its job when it starts at once,
        which it does with nothing charting, whatever the list is paused for). A list that failures or the disk had
        paused goes on after it; one he paused, or a restart did, stays paused. While another song charts it waits in
        its place, without `lyrics`, as in `add`. A second press finds the song charting or waiting, so it is
        refused; a song that cannot start keeps its row as it was."""
        self._let_exit()
        with self._lock:
            self._settle()
            entry = self._find(entry_id)
            if entry is None:
                raise NotInQueue("That song is not in the list any more: drop it again.")
            if entry["state"] not in RETRIED:
                raise NotInQueue(NOT_RETRIED[entry["state"]])
            self._not_listed(entry["upload"], options)
            now = self._charting() is None
            self._room(now, self._waiting(), lyrics)
            low = self._low() if now and self.paused == "disk" else None
            if low:
                raise InputError(low)
            before = dict(entry)
            entry.update(state="waiting", run=self.run, options=self._options(options),
                         estimate=dict(estimate) if estimate else None, lyrics=lyrics is not None, job=None,
                         job_state=None, started=None, ended=None, closing=None)
            entry.pop("lyrics_lost", None)
            job = None
            if now:
                try:
                    job = self._start(entry, lyrics)
                except BaseException:
                    entry.clear()
                    entry.update(before)
                    raise
                self.failures = 0
                if self.paused in ("failures", "disk", "problem"):
                    self.paused, self.why = None, None
            self._save()
            self.log(f"queue: {entry['upload'].get('name')} again: " + (f"started (job {job.id})" if job else "waits"))
            return dict(entry), job

    def _start(self, entry: dict, lyrics: str | None = None) -> Job:
        upload, opts, auto = self.prepare(entry)
        if lyrics is not None:
            from dataclasses import replace
            opts = replace(opts, lyrics=lyrics)
        job = self.jobs.start(upload, opts, auto_device=auto, estimate=entry.get("estimate"))
        entry.update(state="charting", job=job.id, started=job.started)
        return job

    def pause(self) -> None:
        """Pause after this song: the charting one finishes, none starts until Carry on."""
        with self._lock:
            self._settle()
            if not self._waiting():
                raise NotInQueue("no song is waiting")
            self.paused, self.why = "you", None
            self.log("queue: paused after this song")

    def carry_on(self) -> None:
        with self._lock:
            self._settle()
            self.paused, self.why, self.restarted, self.failures = None, None, 0, 0
            self.log("queue: carry on")
            self._advance()
            self._save()

    def remove(self, entry_id: Any) -> None:
        """A waiting or finished song out of the list (its chart stays in the library); not the charting one."""
        with self._lock:
            self._settle()
            entry = self._find(entry_id)
            if entry is None:
                raise NotInQueue("no such song in the list")
            if entry["state"] == "charting":
                raise NotInQueue("that song is charting: cancel it instead")
            self.entries.remove(entry)
            self._drop([entry])
            if not self._waiting():
                self.paused, self.why, self.restarted = None, None, 0
            self._advance()   # a list that stands still for no reason goes on
            self._save()

    def clear(self) -> None:
        """Clear the list: every song but the charting one (their charts stay in the library)."""
        with self._lock:
            self._settle()
            self._drop([e for e in self.entries if e["state"] != "charting"])
            self.entries = [e for e in self.entries if e["state"] == "charting"]
            self.paused, self.why, self.restarted = None, None, 0
            self._save()
            self.log("queue: the list cleared")

    def shutdown(self) -> None:
        """The server is stopping: the charting song's tree goes (Jobs.shutdown), and the song goes back to waiting at
        the top, unless it had finished meanwhile."""
        with self._lock:
            self.stopping = True
        self.jobs.shutdown()
        with self._lock:
            entry = self._charting()
            if entry is not None:
                job = self.jobs.current
                if job is not None and job.id == entry.get("job") and job.state in ("done", "failed"):
                    self._record(entry, job)
                else:
                    self._back(entry)
            self._save()

    @staticmethod
    def _back(entry: dict) -> None:
        """The charting song back to waiting (the window closed, or a crash); its pasted lyrics, which were never
        kept, are said lost (`lyrics_lost`), so the page can say so (S-S2)."""
        entry.update(state="waiting", job=None, job_state=None, started=None, ended=None, closing=None)
        if entry.get("lyrics"):
            entry["lyrics_lost"] = True

    # --- one song's end, and the next
    def _on_end(self, job: Job) -> None:
        with self._lock:
            if self.stopping:
                return
            try:
                self._settle()
                self._advance()
            except Exception as e:  # noqa: BLE001  a bug here must not leave a list that stands still
                self.log(f"queue: internal error after job {job.id}: {type(e).__name__}: {e}")
                if self._charting() is None and self._waiting() and self.paused is None:
                    self.paused = "problem"

    def _settle(self) -> None:
        """The charting song's end recorded, once its job has ended (idempotent: the end's own thread or any request,
        whichever comes first)."""
        entry = self._charting()
        if entry is None or self.stopping:
            return
        job = self.jobs.current
        if job is not None and job.id == entry.get("job"):
            if job.state != "running":
                self._record(entry, job)
        else:   # never seen: its job is not the current one
            entry.update(state="not_finished", job_state="failed", ended=time.time(),
                         closing={"event": "error", "kind": "bug", "message": "songcharter lost this chart",
                                  "at": round(time.time(), 3)})
            self.failures += 1
            self._save()

    def _record(self, entry: dict, job: Job) -> None:
        with job.cond:
            closing = next((dict(e) for e in reversed(job.events) if e["event"] in CLOSING), None)
            state, ended = job.state, job.ended
        entry.update(job_state=state, ended=ended, closing=closing)
        if state == "done":
            entry["state"] = "ready" if (closing or {}).get("ok") else "check_failed"
            self.failures = 0
        elif state == "cancelled":
            entry["state"] = "cancelled"
            self.failures = 0
        else:
            entry["state"] = "not_finished"
            if (closing or {}).get("kind") != "song":   # a bad song says nothing about the next one
                self.failures += 1
        self.log(f"queue: {entry['upload'].get('name')}: {entry['state']}")
        self._pause_on_failures()
        self._save()

    def _low(self) -> str | None:
        """`disk_low`, or None when the disk could not be measured: no pause for that."""
        try:
            return self.disk_low()
        except Exception:  # noqa: BLE001
            return None

    def _pause_on_failures(self) -> None:
        if self.failures >= FAILURES_PAUSE and self._waiting() and self.paused is None:
            self.paused = "failures"
            self.log(f"queue: {self.failures} songs in a row did not finish: paused")

    def _advance(self) -> None:
        """Start the next waiting song, unless the queue is paused, stopping or charting; the disk is measured first."""
        while not self.stopping and self._charting() is None:
            waiting = self._waiting()
            if not waiting:
                self.paused, self.why, self.restarted = None, None, 0   # nothing left to pause
                return
            if self.paused is not None:
                return
            low = self._low()
            if low:
                self.paused, self.why = "disk", low
                self.log(f"queue: paused: {low}")
                self._save()
                return
            entry = waiting[0]
            try:
                self._start(entry)
            except JobRunning:   # a job outside the queue: its end comes back here
                return
            except Exception as e:  # noqa: BLE001  the song file or a picture gone, a full disk: the song's error
                message = str(e) if isinstance(e, InputError) else f"it could not start: {type(e).__name__}: {e}"
                entry.update(state="not_finished", job_state="failed", ended=time.time(),
                             closing={"event": "error", "kind": "input" if isinstance(e, InputError) else "tool",
                                      "message": message, "at": round(time.time(), 3)})
                self.failures += 1
                self.log(f"queue: {entry['upload'].get('name')} could not start: {message}")
                self._pause_on_failures()
                self._save()
                continue
            self._save()
            return

    def _trim(self) -> None:
        finished = [e for e in self.entries if e["state"] in FINISHED]
        gone = finished[:max(0, len(finished) - KEEP_FINISHED)]
        for e in gone:
            self.entries.remove(e)
        self._drop(gone)


# ------------------------------------------------------------------------------------------------ the library (M8-13)

LIBRARY = "library"                # <home>/library: every chart the page has made (output_folder)
UPLOAD_HEX = re.compile(r"^[0-9a-f]{16}$")   # a library folder's upload: cache.KEY_HEX hex characters
# a chart's id: its upload's 16 hex, its folder's name, and for version 2 on (M8-14) its version
LIBRARY_ID = re.compile(r"^([0-9a-f]{16}):([^/\\\x00:]+)(?::v([1-9][0-9]{0,6}))?$")
VERSION_DIR = re.compile(r"^v([2-9]|[1-9][0-9]{1,6})$")   # <16 hex>/v<N>/: version N's charts (N >= 2, M8-14)
STRINGS = ("guitar", "bass")       # the parts that one engine or the other charts (the drums have their own)
VERSIONS = ("state", "versions.json")   # <home>/state/versions.json (versions_kept)
FAILED = ".failed"                 # pipeline.failed_folder's suffix: a build the gate failed, kept for a look
STEMS_SUFFIX = " (stems)"          # pipeline.STEMS_SUFFIX (not imported: the pipeline is the child's)
SPLIT_FILES = ("guitar.ogg", "bass.ogg", "drums.ogg")   # package.SPLIT_PARTS' own files (M8-12)


def _charts_in(folder: Path) -> list[Path]:
    """The charts directly in `folder`: folders that hold a report.json (readable or not); not a hidden one
    (assemble's .partial staging), not a link."""
    try:
        folders = sorted(folder.iterdir())
    except OSError:
        return []
    return [f for f in folders if not f.name.startswith(".") and not f.is_symlink() and f.is_dir()
            and (f / "report.json").is_file()]


def chart_folders(home: Path) -> list[Path]:
    """The library's charts: <home>/library/<16 hex>/<name>/ folders that hold a report.json (readable or not), and
    the versions' in <16 hex>/v<N>/<name>/ (VERSION_DIR, M8-14); not a hidden one (assemble's .partial staging), not
    a link."""
    try:
        uploads = sorted((home / LIBRARY).iterdir()) if (home / LIBRARY).is_dir() else []
    except OSError:
        return []
    return [f for up in uploads if UPLOAD_HEX.match(up.name) and not up.is_symlink() and up.is_dir()
            for f in _song_charts(up)]


def _song_charts(up: Path) -> list[Path]:
    """One song file's charts, of its folder in the library (<16 hex>): version 1's, then the others'."""
    found = _charts_in(up)
    try:
        versions = sorted(v for v in up.iterdir() if VERSION_DIR.match(v.name) and not v.is_symlink()
                          and v.is_dir() and not (v / "report.json").exists())
    except OSError:
        return found
    for v in versions:
        found += _charts_in(v)
    return found


def edited_by_hand(home: Path, upload: str) -> bool:
    """Whether somebody changed, added or removed a file in a chart of this song file that a plain chart again would
    replace (each engine's own, `form_seed`), as assemble.as_built tells; a chart it cannot tell of (an older version's)
    does not count."""
    from ..assemble import as_built   # numpy loads with it
    made, kept = charts_of(home, upload), versions_kept(home)
    seeds = {form_seed(kept, upload, [(s, e) for s, e, _ in made], engine) for engine in remembered.ENGINES}
    return any(as_built(f) is False for s, _, f in made if s in seeds)


def charts_of(home: Path, upload: str) -> list[tuple[int, str | None, Path]]:
    """The library's charts of this song file: each one's seed as its folder has it (its version less 1), its engine
    (`chart_engine`) and its folder."""
    return [(version_of(f) - 1, chart_engine(read_report(f)), f) for f in chart_folders(home) if upload_of(f) == upload]


def versions_kept(home: Path) -> dict:
    """<home>/state/versions.json as it is ({} when it does not read): each upload's last seed that was a new number, and
    under `form_key` the one a song sent from the form got for its engine (server.App.keep_seed writes both)."""
    try:
        kept = json.loads(Path(home).joinpath(*VERSIONS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def form_key(upload: str, engine: str) -> str:
    return f"{upload} {engine}"


def form_seed(kept: dict, upload: str, made: Sequence[tuple[int, str | None]], engine: str) -> int | None:
    """The seed of a song sent from the form with `engine`, of the song's (seed, engine) pairs: the one the form gave this
    engine before (`kept`, versions_kept's), while its chart is there; else 0, as before there were two engines, unless
    a chart by the other one is there; None where it needs a new number. So the form replaces only what the form made,
    never a version that "Chart it differently" added. A chart with neither guitar nor bass (engine None) is in
    nobody's way."""
    own = kept.get(form_key(upload, engine))
    for seed in (own if type(own) is int else 0, 0):
        there = [e for s, e in made if s == seed]
        if all(e in (engine, None) for e in there) and (there or seed == 0):
            return seed
    return None


def version_of(folder: Path) -> int:
    """A library chart's version: N for one in <16 hex>/v<N>/ (M8-14), else 1."""
    m = VERSION_DIR.match(folder.parent.name)
    return int(m[1]) if m and UPLOAD_HEX.match(folder.parent.parent.name) else 1


def upload_of(folder: Path) -> str:
    """A library chart's upload: the 16 hex of the song file it was made from (its version folder's parent's name for
    version 2 on)."""
    return folder.parent.parent.name if version_of(folder) > 1 else folder.parent.name


def chart_id(folder: Path) -> str:
    """A library chart's id: `<its upload's 16 hex>:<its folder's name>` (a name has no ":", cache.safe_name), and
    `:v<N>` after it for version N >= 2 (M8-14)."""
    n = version_of(folder)
    return f"{upload_of(folder)}:{folder.name}" + (f":v{n}" if n > 1 else "")


def find_chart(home: Path, chart: Any) -> Path | None:
    """The library folder of that id, found among the folders the library holds (no path is made from the id); None
    for anything else."""
    if not isinstance(chart, str) or not LIBRARY_ID.match(chart):
        return None
    return next((f for f in chart_folders(home) if chart_id(f) == chart), None)


def _song_ini(folder: Path) -> dict[str, str]:
    """song.ini's [song] values by their lower-case keys; {} when it cannot be read."""
    try:
        lines = (folder / "song.ini").read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return {}
    out, section = {}, None
    for line in (x.strip() for x in lines):
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
        elif "=" in line and section == "song":
            key, _, value = line.partition("=")
            out[key.strip().lower()] = value.strip()
    return out


def song_named(folder: Path) -> dict[str, str | None]:
    """{"title", "artist"} as the chart in that folder has them (its song.ini's); None each when it cannot say."""
    ini = _song_ini(folder)
    return {"title": ini.get("name") or None, "artist": ini.get("artist") or None}


def _stems(folder: Path) -> Path | None:
    """The stems saved beside the song folder (pipeline.stems_folder: "<its name, without .failed> (stems)"), when
    that folder holds .flac files; else None."""
    base = folder.name[:-len(FAILED)] if folder.name.endswith(FAILED) else folder.name
    stems = folder.with_name(base + STEMS_SUFFIX)
    try:
        return stems if stems.is_dir() and not stems.is_symlink() and any(stems.glob("*.flac")) else None
    except OSError:
        return None


def last_chart_is(record: Any, folder: Path | str) -> bool | None:
    """Whether a work folder's pipeline.json (`record`) says its last chart (`assemble.folder`) is this folder, by
    their resolved paths. Two charts of one song share its work folder (the cache keys it by the song file), whose
    preview and flags are then the later one's: a re-chart with other options (M8-13), every version after the first
    (M8-14). None when the record does not say (no `assemble.folder` in it)."""
    try:
        made = Path(str(record["assemble"]["folder"]))
        return made.resolve() == Path(folder).resolve()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return None


def _work(folder: Path, root: Path | None) -> tuple[Path | None, dict]:
    """The song's work folder in the cache (cache.by_key, by the upload's 16 hex: the song file's key) and its
    pipeline.json, when that record's last chart is this folder (last_chart_is: otherwise a later chart of the same
    song has the work folder now); else (None, {})."""
    if root is None:
        return None, {}
    try:
        work = cache.by_key(root, upload_of(folder))
        if work is None:
            return None, {}
        record = json.loads((work / "pipeline.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        return None, {}
    return (work, record) if last_chart_is(record, folder) else (None, {})


def read_report(folder: Path) -> dict | None:
    """A chart's report.json, when it reads as a JSON object; else None."""
    try:
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return report if isinstance(report, dict) else None


def chart_seed(folder: Path, report: Any) -> int:
    """A chart's seed (M8-14): report.json's `pipeline.seed`, else its folder's version less 1 (a chart made before
    the seed was recorded is the default's)."""
    pipeline = report.get("pipeline") if isinstance(report, dict) else None
    seed = pipeline.get("seed") if isinstance(pipeline, dict) else None
    return seed if isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0 else version_of(folder) - 1


def chart_engine(report: Any) -> str | None:
    """Which engine charted a chart's guitar and bass: the new one when its record is in report.json's `pipeline`, the
    old one for every other chart (all from before there were two); None for a chart with neither part."""
    return _ran(report) if set(STRINGS) & set(_parts(report)) else None


def _ran(report: Any) -> str:
    """The engine that a chart's guitar and bass were asked of, whether or not it found any."""
    pipeline = report.get("pipeline") if isinstance(report, dict) else None
    return remembered.NEW if isinstance(pipeline, dict) and isinstance(pipeline.get(remembered.NEW), dict) else \
        remembered.OLD


def _parts(report: Any) -> list[str]:
    """The instruments a chart's report.json says it charted (its config's parts)."""
    config = report.get("config") if isinstance(report, dict) else None
    parts = config.get("parts") if isinstance(config, dict) else None
    return [p["instrument"] for p in parts or [] if isinstance(p, dict) and isinstance(p.get("instrument"), str)] \
        if isinstance(parts, list) else []


def silent_parts(report: Any) -> list[str]:
    """The guitar and the bass that a chart was asked for and does not have, as the engine heard nothing in them: from
    report.json's `pipeline.asked`. A chart from before that was recorded: from the parts the new engine found empty, or
    the old one's engines that ran. Two older charts cannot tell by themselves: a later version made by 0.5.1, which was
    asked only for the parts that the version before it had (`heard` looks at those), and a chart from 0.4, whose report
    has no `pipeline` and does not say that a part was asked for."""
    report = report if isinstance(report, dict) else {}
    pipeline = report.get("pipeline") if isinstance(report.get("pipeline"), dict) else {}
    asked = _asked(report).get("instruments")
    if not isinstance(asked, list):
        new, ran = (pipeline.get(k) if isinstance(pipeline.get(k), dict) else {} for k in (remembered.NEW, "engines"))
        empty = new.get("empty")
        asked = [*ran, *(empty if isinstance(empty, list) else [])]
    parts = _parts(report)
    return [p for p in STRINGS if p in asked and p not in parts]


def heard(folder: Path, report: Any) -> tuple[list[str], dict[str, list[str]]]:
    """What the song's charts in the library say of the guitar and the bass that this one does not have: those asked for
    that its engine heard nothing in (silent_parts, and for a chart without `pipeline.asked` also its engine's earlier
    versions'), and for each of these the engines that were asked for it, in any version, and heard nothing in it every
    time."""
    if set(STRINGS) <= set(_parts(report)):
        return [], {}
    song = [(version_of(f), read_report(f)) for f in _song_charts(folder.parents[1 if version_of(folder) > 1 else 0])]

    def silent(version: int, rec: Any) -> list[str]:
        lost = silent_parts(rec)
        if not isinstance(_asked(rec or {}).get("instruments"), list):
            lost += [p for v, r in song if v < version and _ran(r) == _ran(rec) for p in silent_parts(r)]
        return [p for p in STRINGS if p in lost and p not in _parts(rec)]

    def nothing(engine: str, part: str) -> bool:
        its = [(v, r) for v, r in song if _ran(r) == engine]
        return any(part in silent(v, r) for v, r in its) and not any(part in _parts(r) for _, r in its)

    mine = silent(version_of(folder), report)
    return mine, {p: [e for e in remembered.ENGINES if nothing(e, p)] for p in mine}


def _asked(report: Mapping[str, Any]) -> dict:
    pipeline = report.get("pipeline")
    asked = pipeline.get("asked") if isinstance(pipeline, dict) else None
    return asked if isinstance(asked, dict) else {}


def read_chart(folder: Path, root: Path | None) -> dict:
    """One chart of the library as GET /api/library lists it: {"id", "folder" (its folder's name), "name", "artist"
    (song.ini's; the folder's name when it has none), "time" (report.json's, seconds), "readable" (report.json read,
    with its gate), "ok" (the gate passed: Install), "audio" ("one", "split" or null), "stems" (saved beside it),
    "look" (the work folder is still in the cache: the preview and Listen), and since M8-14 "upload" (the song
    file's 16 hex), "version", "seed", "guitar" (it has a guitar part: "Chart it differently") and "lyrics" (it was
    made with pasted lyrics), "engine" (`chart_engine`; null when the report cannot be read), and of the guitar and the
    bass "parts" (those in it), "silent" (those asked for that the engine heard nothing in), "tried" (that engine, or
    the one that made the parts) and "heard_none" (of each silent part, the engines that never heard it: `heard`)}."""
    base = folder.name[:-len(FAILED)] if folder.name.endswith(FAILED) else folder.name
    try:
        when = (folder / "report.json").stat().st_mtime
    except OSError:
        when = None
    report = read_report(folder)
    parts, (silent, none) = _parts(report), heard(folder, report)
    gate = report.get("gate") if isinstance(report, dict) else None
    readable = isinstance(gate, dict) and isinstance(gate.get("ok"), bool)
    ini = _song_ini(folder)
    files = report.get("audio_files") if isinstance(report, dict) else None
    if isinstance(files, list) and files:   # M8-12's record of the files it wrote
        audio = "split" if len(files) > 1 else "one"
    else:   # an earlier build's, or no report: the files there
        audio = ("split" if any((folder / f).is_file() for f in SPLIT_FILES) else
                 "one" if (folder / "song.ogg").is_file() else None)
    return {"id": chart_id(folder), "folder": folder.name, "name": ini.get("name") or base,
            "artist": ini.get("artist") or None, "time": when, "readable": readable,
            "ok": readable and gate["ok"] is True and not folder.name.endswith(FAILED), "audio": audio,
            "stems": _stems(folder) is not None, "look": _work(folder, root)[0] is not None,
            "upload": upload_of(folder), "version": version_of(folder), "seed": chart_seed(folder, report),
            "guitar": readable and "guitar" in parts, "engine": chart_engine(report) if readable else None,
            "parts": [p for p in STRINGS if readable and p in parts], "silent": silent if readable else [],
            "heard_none": none if readable else {},
            "tried": _ran(report) if readable and (silent or chart_engine(report)) else None,
            "lyrics": readable and isinstance(report.get("lyrics"), dict)}


def library(home: Path, root: Path | None) -> list[dict]:
    """Every chart of the library (read_chart), a song's versions together (M8-14): the songs (their song file's
    upload) by their newest chart, newest first, and each song's charts newest first; one without a time last."""
    charts = [read_chart(f, root) for f in chart_folders(home)]
    newest: dict[str, float] = {}
    for c in charts:
        newest[c["upload"]] = max(newest.get(c["upload"], -1.0), c["time"] if c["time"] is not None else -1.0)
    return sorted(charts, key=lambda c: (newest[c["upload"]] < 0, -newest[c["upload"]], c["upload"],
                                         c["time"] is None, -(c["time"] or 0), -c["version"], c["id"]))


def rechart(report: Mapping[str, Any], engine: str | None = None, silent: Sequence[str] | None = None) -> dict:
    """The page's options (as POST /api/jobs takes them) that make a chart of the library again (M8-14, "Chart it
    differently") with `engine` (None: the one that made it), from its report.json: the instruments it charted (its
    config's parts: an engine that found no note left one out, as it would again) and, for the other engine, those that
    were asked for too (`silent`: read_chart's, or by default what the report alone says; for the same engine
    they are its `unheard`: only recorded, so that the new version still says so), the levels, the solos, one audio file or split, the song.ini's name, artist, album, genre and year (as given: the same song.ini, and the same folder name), the engine (named when it is the new
    one), the device and the takes asked for (report.json's `pipeline`; the defaults for a chart made before it was
    recorded). Not the seed (the caller's), the stems (they do not change with the seed: the first chart's are the
    same) or the pictures and lyrics (the caller's: an image given is the folder's own, the pasted lyrics were never
    kept). An InputError when the report does not say enough (no config, or no part)."""
    config = report.get("config") if isinstance(report.get("config"), dict) else None
    parts = _parts(report)
    if config is None or not parts:
        raise InputError("this chart's report.json does not say how it was made, so it cannot be charted again")
    pipeline = report.get("pipeline") if isinstance(report.get("pipeline"), dict) else {}
    device = (pipeline.get("device") or {}).get("asked") if isinstance(pipeline.get("device"), dict) else None
    takes = (pipeline.get("takes") or {}).get("asked") if isinstance(pipeline.get("takes"), dict) else None
    meta = config.get("metadata") if isinstance(config.get("metadata"), dict) else {}
    out: dict[str, Any] = {key: str(meta[name]) for key, name in (("title", "name"), ("artist", "artist"),
                                                                  ("album", "album"), ("genre", "genre"),
                                                                  ("year", "year"))
                           if isinstance(meta.get(name), (str, int)) and str(meta[name]).strip()}
    silent = silent_parts(report) if silent is None else list(silent)
    more = silent if engine not in (None, _ran(report)) else []
    out["instruments"] = [i for i in INSTRUMENTS if i in parts or i in more]
    if silent and not more:
        out["unheard"] = silent
    levels = config.get("levels")
    if isinstance(levels, list) and all(isinstance(x, str) for x in levels):
        out["levels"] = list(levels)
    # a chart without a guitar has them "off", whatever was asked for
    solos = _asked(report).get("solos") if "guitar" in silent else config.get("solos")
    if isinstance(solos, str) or isinstance(solos, list) and all(isinstance(x, str) for x in solos):
        out["solos"] = solos
    if isinstance(config.get("split_audio"), bool):
        out["one_audio"] = not config["split_audio"]
    if device in ("auto", "cpu", "cuda"):
        out["device"] = device
    if isinstance(takes, int) and not isinstance(takes, bool):
        out["takes"] = takes
    if (engine or chart_engine(report)) == remembered.NEW:
        out["engine"] = remembered.NEW
    return out


def again_engines(chart: Mapping[str, Any], new: bool) -> list[str]:
    """The engines a chart of the library (read_chart's) can be charted again with, its own first; `new`: the new one is
    ready on this PC. The old one's other versions differ in the guitar alone, so a chart of its own without one is not
    offered it. A chart left with the drums alone is offered the engine that was not `tried`."""
    own, tried = chart.get("engine"), chart.get("tried")
    can = [e for e in remembered.ENGINES if tried and (e != remembered.NEW or new) and
           (e != tried or own and (e == remembered.NEW or chart.get("guitar")))]
    return sorted(can, key=lambda e: e != own)


def offered_engines(chart: Mapping[str, Any], new: bool) -> list[str]:
    """What the page offers of `again_engines`: for a chart of the drums alone, not an engine that has heard nothing in the
    missing parts either (`heard_none`)."""
    can = again_engines(chart, new)
    return can if chart["parts"] else [e for e in can if any(e not in by for by in chart["heard_none"].values())]


class Charted:
    """A chart of the library as the routes by id take it (M8-13): its id, and a `result` made from its folder (the
    gate's verdict, the stems beside it, and the work folder and its preview while the cache keeps them), so Install,
    Open, the zips, the results and Listen are the queue's own routes."""

    def __init__(self, folder: Path, root: Path | None, job_id: str | None = None):
        self.folder = folder
        self.id = job_id or chart_id(folder)   # a finished song's job id when found through it (Queue.dropped_chart)
        self.state = "done"
        self.info = read_chart(folder, root)
        self.work, self.record = _work(folder, root)

    def result(self) -> dict:
        ok = self.info["ok"]
        preview = self.record.get("preview") if isinstance(self.record.get("preview"), dict) else {}
        stems = _stems(self.folder)
        return {"event": "result", "ok": ok, "exit": 0 if ok else 1, "folder": str(self.folder),
                "title": self.info["name"], "artist": self.info["artist"],
                "work": str(self.work) if self.work is not None else None,
                "preview": str(self.work / "preview") if self.work is not None and preview.get("ok") else None,
                "stems": str(stems) if stems is not None else None, "summary": None}

    def snapshot(self, events: bool = True) -> dict:
        out = {"job": self.id, "state": self.state, "upload": {"id": upload_of(self.folder), "name": None},
               "options": {}, "started": None, "ended": self.info["time"], "exit": 0 if self.info["ok"] else 1,
               "now": time.time(), "estimate": None, "remaining": None, "kept": True, "library": True}
        if events:
            out["events"] = [self.result()]
        return out
