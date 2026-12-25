"""What the page remembers from one song to the next: the options form's habits, and the instrument of the last spot
marked (audit order 10, DESIGN.md 4.5).

    remembered.keep(home, options, offered)     # a song was sent with these options (POST /api/jobs took it)
    remembered.form(home, offered)              # {"values", "defaults", "words"}: what the form starts with

  * **Where:** <home>/state/choices.json, on the server and not in the browser: the page's port can change from one
    start to the next, and a browser keeps its storage by the address.
  * **What:** CHOICES, a line each: one more habit is one more line there, and a field of that name in index.html's
    form (the page fills in and reads the fields by their names). Only what is a habit: never the device (a "CPU" tried
    once after a failure on the graphics card would make every later song slow, with no sign why), nor what belongs to
    one song (its title, lyrics, pictures, the names of its solo sections).
  * **What is no longer there:** a value this version does not know, or this PC does not offer (`offered`: the values
    it does, by the choice's key; all of them when it is not named), is read as the default, never an error; nor is a
    file that does not read. A choice with one value offered is not made here, so sending a song leaves it as it was
    kept (Best, on a PC whose graphics card is away for a day).
  * **The engine for guitar and bass** (order 5 of the new engine): "New" or "The one from 0.5" (`NAMES`, the page's
    words). `FIRST_ENGINE` is the one a person gets who chooses none, on the page and on the command line (cli.py), and
    the only line that says so. What is kept without an engine (a chart, a waiting song, a request from an older page)
    is the old one's, whatever comes first. `TAKES_ENGINES` are those that Quick and Best are for. A song sent without an engine (by a page from before there were two) leaves
    the habit as it was, and is charted by the old one (jobs.ChartOptions).
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from ..timed import DIFFICULTIES, INSTRUMENTS
from .estimate import BEST_TAKES

OLD, NEW = ENGINES = ("fretformer2", "fretformer3")   # pipeline.ENGINES (not imported: pipeline loads numpy)
FIRST_ENGINE = NEW                 # who charts when nobody chose: the form's first, and `songcharter chart`'s default
TAKES_ENGINES = (OLD,)             # those that Quick and Best (1 or 4 guitar takes) are for: the new one has no takes
NAMES = {NEW: "New", OLD: "The one from 0.5"}   # what the page, doctor's reader and the errors call them
FILE = ("state", "choices.json")   # <home>/state/choices.json
SPOT_PART = "spot_part"            # its key for the instrument of the last spot marked
_lock = threading.Lock()           # one change at a time (the server's request threads)


def listed(names: Sequence[str], last: str = "and") -> str:
    """The names as a sentence has them: "Guitar", "Guitar and Bass", "Guitar, Bass and Drums"."""
    names = [n.capitalize() for n in names]
    return f" {last} ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _how(options: Mapping[str, Any]) -> str | None:
    """Quick or Best, which the form sends as the number of guitar takes; None for a number typed (neither), or for an
    engine that has no takes to choose."""
    takes = options.get("takes")
    if options.get("engine", OLD) not in TAKES_ENGINES:
        return None
    return "quick" if takes in (None, 1) else "best" if takes == BEST_TAKES else None


@dataclass(frozen=True)
class Choice:
    key: str                          # its field's name in the form, and its key in the file
    values: tuple                     # what can be chosen, in the form's order
    default: Any                      # one of them, or a tuple of them where several can be ticked
    words: Callable[[Any], str]       # what "As last time: ..." says of a value that is not the default
    sent: Callable[[Mapping[str, Any]], Any] | None = None   # its value in the options sent, when not under its key
    fits: Callable[[Mapping[str, Any]], bool] | None = None  # whether it can be made with the values of the choices
    # above it: its default when not, so the form never starts as one that is refused
    named: Callable[[Mapping[str, Any]], bool] | None = None   # whether that line names it, by those values; None: yes


CHOICES = (
    Choice("instruments", INSTRUMENTS, INSTRUMENTS, lambda v: listed(v) + (" only" if len(v) == 1 else "")),
    Choice("levels", DIFFICULTIES, ("expert",), listed),
    Choice("one_audio", (False, True), False, lambda v: "one audio file"),
    Choice("stems", (False, True), False, lambda v: "the separated instruments saved too"),
    Choice("engine", (NEW, OLD), FIRST_ENGINE,
           lambda v: "the new one for guitar and bass" if v == NEW else "the one from 0.5 for guitar and bass",
           lambda options: options.get("engine"),
           # the drums alone: kept in the form, for when another part is ticked, but nothing to tell
           named=lambda values: "guitar" in values["instruments"] or "bass" in values["instruments"]),
    Choice("how", ("quick", "best"), "quick", lambda v: "Best chart", _how,
           lambda values: "guitar" in values["instruments"],   # they are takes of the guitar
           # with an engine that has none it is ticked out of sight, for when the other engine is, and is not sent
           named=lambda values: values["engine"] in TAKES_ENGINES),
)


def _fit(choice: Choice, values: Sequence, value: Any) -> Any:
    """The value as one of `values` (or a list of some of them, in their order), else None."""
    if isinstance(choice.default, tuple):
        return [x for x in values if x in value] or None if isinstance(value, list) else None
    return next((x for x in values if x == value and type(x) is type(value)), None)


def _read(home: Path) -> dict:
    try:
        kept = json.loads(Path(home).joinpath(*FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def _change(home: Path, new: Callable[[dict], dict]) -> None:
    """The file with `new`'s keys over its own, written whole through a temporary file; an OSError when it cannot be."""
    with _lock:
        kept = _read(home)
        now = {**kept, **new(kept)}
        if now == kept:
            return
        path = Path(home).joinpath(*FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.part")
        try:
            tmp.write_text(json.dumps(now, indent=1) + "\n", encoding="utf-8")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def form(home: Path, offered: Mapping[str, Sequence] | None = None) -> dict:
    """What the options form starts with: `values` (last time's, by the fields' names), `defaults` (what "Back to the
    defaults" puts there), and `words`, what of last time's is not the default ("Drums only, Expert and Hard"; "" for
    nothing)."""
    kept, values, defaults, words = _read(home), {}, {}, []
    for c in CHOICES:
        can = (offered or {}).get(c.key, c.values)
        default = _fit(c, can, list(c.default) if isinstance(c.default, tuple) else c.default)
        defaults[c.key] = can[0] if default is None else default
        last = _fit(c, can, kept.get(c.key)) if c.fits is None or c.fits(values) else None
        values[c.key] = defaults[c.key] if last is None else last
        if values[c.key] != defaults[c.key] and (c.named is None or c.named(values)):
            words.append(c.words(values[c.key]))
    said = ", ".join(words)
    return {"values": values, "defaults": defaults, "words": said[:1].upper() + said[1:]}


def keep(home: Path, options: Mapping[str, Any] | None, offered: Mapping[str, Sequence] | None = None) -> None:
    """A song was sent with `options` (as POST /api/jobs takes them: one missing is its default): the form's next start.
    A value that is none of a choice's (3 guitar takes, typed) leaves that choice as it was."""
    options = options or {}

    def new(kept: dict) -> dict:
        out = {}
        for c in CHOICES:
            can = (offered or {}).get(c.key, c.values)
            value = c.sent(options) if c.sent else options.get(c.key)
            if value is None and c.sent is None:
                value = list(c.default) if isinstance(c.default, tuple) else c.default
            fits = _fit(c, can, value)
            if len(can) > 1 and fits is not None:
                out[c.key] = fits
        return out

    _change(home, new)


def spot_part(home: Path) -> str | None:
    """The instrument chosen for the last spot marked, or None."""
    part = _read(home).get(SPOT_PART)
    return part if part in INSTRUMENTS else None


def keep_spot_part(home: Path, part: str) -> None:
    _change(home, lambda kept: {SPOT_PART: part})
