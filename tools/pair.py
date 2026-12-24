"""Two charts of one song as two Clone Hero folders that differ in the chart alone, for a blind test by playing.

    python tools/pair.py A B --audio SONG --part drums --out DIR --key FILE [--seed N]

A and B: a finished song folder, a .zip of one, or a folder with only a notes.chart. DIR gets "Title (1)" and
"Title (2)", in an order drawn at random, and DIR.zip beside it holds both. Which is which goes to FILE alone.

  * **Kept**, exactly: the part's Expert notes as Clone Hero plays them (cymbals, 2x kicks, accents, ghosts; frets,
    sustains, HOPOs, taps), the tempo map and the time signatures. **Taken out** of both: everything else (star power,
    solos, fills, roll lanes, sections, events, lyrics, the other parts and levels, Moonscraper's `A` anchors). The
    [Events] block is dropped before anything parses its lines.
  * **The audio** is SONG once, encoded once, after a silence of `lead` samples that is the same in both. A chart's own
    zero is somewhere else in each (songcharter puts silence in front of the song and writes it into song.ogg, the
    other engine does not; a chart can also have an Offset or a delay). So in both, what comes before the chart's first
    measure line inside the song (`first_measure`; no note does) gives way to whole empty measures from tick 0, at the
    one tempo that brings that line to its moment (`make_chart`). That is the only place the difference goes. The
    tempo is a multiple of 0.001 BPM, which moves a chart by under 0.1 ms.
  * **The silence a chart was made with** is measured, its folder's audio against SONG (`silence`), which also shows
    that both are the same song. A folder without audio: report.json's lead_in, else none.
  * **Resolutions** that differ are both written at their least common multiple: every tick stays whole.
  * **The gate** is songcharter's own (assemble.verify_folder, scan-chart with it). What it says of the things taken out
    is not a failure (TAKEN_OUT); any other error is, and then nothing is written.

songcharter's readers and writers, where they are exact: importers' block splitter, line parser and note rules (they keep
ticks), TempoMap, write_chart, write_ini, encode_ogg, verify_folder. Where they are not: importers.read_song gives
seconds, so it only checks the result (`check_same`); FretNote has one length for a whole chord, so `Chord` writes each
fret's own; package.build_song_folder encodes for each folder, and zip_folder takes one folder and the files' own dates.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import math
import os
import random
import secrets
import shutil
import stat
import sys
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import numpy as np

if __package__ in (None, ""):   # run as a script: songcharter is beside tools/
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from songcharter import audio as A
from songcharter import importers as I
from songcharter.assemble import (CHART_INSTRUMENT, LEAD_S, SELF_CHECK_S, _read_ini, find_scan_chart,
                                  verify_folder)
from songcharter.cache import safe_name
from songcharter.chart import Chart, DrumHit, FretNote, SongInfo, Track, write_chart
from songcharter.errors import InputError, SongcharterError, ToolError
from songcharter.ini import write_ini
from songcharter.tempo import Tempo, TempoMap, TimeSignature
from songcharter.timed import TimedPart

CHARTER = "Blind test"
# the gate's errors that speak of what this tool takes out of both charts alike, and of nothing a player needs (no star
# power and no drum fills are named too, but as reduce.STYLE_NOTES: never an error)
TAKEN_OUT = {"noSections"}
FIELDS = ("name", "artist", "album", "genre", "year")
UNKNOWN = {"", "unknown", "unknown artist", "unknown album", "unknown title", "unknown genre", "unknown year"}
ZIP_BYTES, ZIP_FILES = 1 << 30, 1000    # what a .zip may unpack to
MAX_RESOLUTION = 100_000                # the common multiple's limit: a long song's ticks stay under 2^31
END_SHARE = 0.25                        # the charts' last notes may lie this share of the song apart
EARLY_S = 0.05                          # a note this little before the song's first sample is a rounded one
DATE = (2000, 1, 1, 12, 0, 0)           # every file's date
DATE_S = 946_728_000                    # the same, in UTC


@dataclass(frozen=True)
class Chord(FretNote):
    """A FretNote with a length for each fret."""
    lengths: tuple[int, ...] = ()

    def lines(self) -> list[tuple[int, str]]:
        marks = [5] * self.flip + [6] * self.tap
        return [(self.tick, f"N {f} {n}") for f, n in zip(self.frets, self.lengths)] + [
            (self.tick, f"N {m} 0") for m in marks]


@dataclass
class Source:
    """One of the two charts, as read."""
    label: str                      # "A" or "B"
    info: dict[str, str]            # FIELDS, "" where unknown
    tempo: TempoMap                 # its own, tick 0 at 0 s
    notes: list                     # DrumHit or Chord, at the chart's own ticks
    played: TimedPart               # the same notes as Clone Hero plays them, in seconds of the chart's own audio
    offset: float                   # seconds the chart's tick 0 comes after its audio's start
    pad: int                        # samples of silence its audio has in front of the song
    sha256: dict[str, str]          # what went in

    def song_time(self, tick: int) -> float:
        """The second of the song a tick falls on."""
        return self.tempo.tick_to_sec(tick) + self.offset - self.pad / A.SAMPLE_RATE

    def first_measure(self) -> int:
        """The tick of the first measure line inside the song; the last one before the first note when that is earlier."""
        note = min(n.tick for n in self.notes)
        lines = self.tempo.measure_starts(note)
        return next((t for t in lines if self.song_time(t) >= -SELF_CHECK_S), lines[-1])


def sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# ------------------------------------------------------------------------------------------------ reading

def unpack(archive: Path, dest: Path) -> None:
    """A .zip into `dest`: no path out of it, no links, at most ZIP_FILES files and ZIP_BYTES bytes (counted as they
    are written, whatever the .zip says)."""
    left = ZIP_BYTES
    try:
        with zipfile.ZipFile(archive) as z:
            if len(z.infolist()) > ZIP_FILES:
                raise InputError(f"{archive.name} holds too many files to be one song.")
            for info in z.infolist():
                parts = PurePosixPath(info.filename).parts
                if info.filename.startswith("/") or any(p == ".." or "\\" in p or ":" in p for p in parts):
                    raise InputError(f"{archive.name} is not safe to unpack: a file in it points outside its folder.")
                kind = stat.S_IFMT(info.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise InputError(f"{archive.name} is not safe to unpack: it holds a link, not only files.")
                target = dest.joinpath(*parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as out:
                    while block := src.read(1 << 20):
                        left -= len(block)
                        if left < 0:
                            raise InputError(f"{archive.name} is too big to be one song.")
                        out.write(block)
    except (zipfile.BadZipFile, EOFError, zlib.error, lzma.LZMAError, RuntimeError) as e:   # damaged, or a password
        if isinstance(e, SongcharterError):
            raise
        raise InputError(f"{archive.name} cannot be unpacked: it may be damaged or have a password.") from e


def find_folder(path: Path, label: str, work: Path) -> Path:
    """The folder that holds the chart: `path`, or the one inside the .zip `path`, unpacked into `work`."""
    if path.is_dir():
        folder = path
    elif path.is_file() and zipfile.is_zipfile(path):
        unpack(path, work)
        found = sorted(p.parent for p in work.rglob("*") if p.is_file() and p.suffix.lower() in (".chart", ".mid"))
        if len(set(found)) > 1:
            raise InputError(f"{label}: {path.name} holds more than one song. Give a .zip with one.")
        folder = found[0] if found else work
    else:
        raise InputError(f"{label}: there is no song folder or .zip at {path}.")
    try:
        chart = I._find_chart(folder)
    except FileNotFoundError:
        chart = None
    if chart is None or chart.name != "notes.chart":   # with a notes.mid, that is the one Clone Hero plays
        raise InputError(f"{label}: {path} is not a chart this can use: it needs a notes.chart"
                         f"{'' if chart is None else f', and the game would play {chart.name}'}.")
    return folder


def silence(folder: Path, song: np.ndarray, label: str) -> int | None:
    """The samples of silence the folder's audio has in front of `song` (fewer than 0: the start is cut off), to the
    sample; None when the folder has no audio. Another song is an InputError."""
    own = A.decode_song_audio(folder)
    if own is None:
        return None

    def coarse() -> int:   # the best lag over the whole song, to 10 samples
        a, b = (x.mean(axis=0)[:x.shape[1] // 10 * 10].reshape(-1, 10).mean(axis=1) for x in (song, own))
        n = 1 << math.ceil(math.log2(len(a) + len(b)))
        c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
        k = int(np.argmax(c))
        return 10 * (k if k < len(b) else k - n)

    def offsets(k: int):
        return A.measure_offset(A.pad_front(song, k) if k >= 0 else song[:, -k:], own)

    for guess in (lambda: own.shape[1] - song.shape[1], coarse):   # songcharter's own files: exactly the first
        k = guess()
        if abs(k) >= song.shape[1]:
            continue
        rows = offsets(k)
        if rows:
            k += round(float(np.median([r[1] for r in rows])))
            if A.SyncReport(offsets(k), 0).ok:
                return k
    raise InputError(f"{label}: the audio in its folder is not the song you gave with --audio. Both charts must be of "
                     "that song, in the same version.")


def _pad(folder: Path, song: np.ndarray, charter: str, label: str) -> int:
    measured = silence(folder, song, label)
    if measured is not None:
        return measured
    if (folder / "report.json").is_file():
        try:
            return int(json.loads((folder / "report.json").read_text(encoding="utf-8"))["lead_in"]["pad_samples"])
        except (ValueError, KeyError, TypeError) as e:
            raise InputError(f"{label}: its report.json cannot be read. Give the whole song folder.") from e
    if charter.casefold() == "songcharter":   # made with silence in front, and nothing left says how much
        raise InputError(f"{label}: this chart's folder has lost its audio, so nothing says where the song starts in "
                         "it. Give the whole song folder.")
    return 0


def _hits(groups) -> list[DrumHit]:
    return [DrumHit(n.tick, n.lane, bool(n.flags & I._CYMBAL), bool(n.flags & I._DOUBLE_KICK),
                    bool(n.flags & I._ACCENT), bool(n.flags & I._GHOST)) for g in groups for n in g.notes]


def _chords(groups) -> list[Chord]:
    out = []
    for g in groups:
        kept = [n for n in g.notes if n.lane != I.OPEN] or g.notes   # as the reader: an open with frets is dropped
        out.append(Chord(g.notes[0].tick, tuple(n.lane for n in kept), max(n.length for n in kept), g.forced,
                         bool(g.notes[0].flags & I._TAP), tuple(n.length for n in kept)))
    return out


def read_source(path: Path, label: str, part: str, song: np.ndarray, work: Path) -> Source:
    folder = find_folder(path, label, work)
    chart_file, ini_file = folder / "notes.chart", folder / "song.ini"
    try:
        blocks = I._chart_sections(I._decode(chart_file.read_bytes()))
    except InputError as e:
        raise InputError(f"{label}: {path} cannot be read ({e}).") from e
    track = f"Expert{CHART_INSTRUMENT[part]}"
    text = "\n".join(line for name in ("Song", "SyncTrack", track) if name in blocks     # and never [Events]
                     for line in (f"[{name}]", "{", *blocks[name], "}"))
    try:
        ini = _read_ini(ini_file) if ini_file.is_file() else {}
    except UnicodeDecodeError as e:
        raise InputError(f"{label}: its song.ini cannot be read.") from e
    mods = I.read_ini_modifiers(ini_file) if ini_file.is_file() else I.ChartModifiers()
    try:
        raw = I._parse_chart(text)
        played = I._build(I._parse_chart(text), "chart", mods, 0.0, label).parts.get((part, "expert"))
    except InputError as e:
        raise InputError(f"{label}: {path} cannot be read ({e}).") from e
    if played is None:
        raise InputError(f"{label}: {path} has no {part} on Expert.")
    if not isinstance(raw.resolution, int) or raw.resolution <= 0:
        raise InputError(f"{label}: this chart counts a beat in {raw.resolution} steps, which is not a whole number.")
    groups = I._by_tick(raw.tracks[0].events)
    if part == "drums":
        if any(e.type == I._E.FIVE_GREEN_DRUM for g in groups for e in g):
            raise InputError(f"{label}: this chart is for five-lane drums. Give one for four lanes.")
        groups = I._resolve_drums(groups, I._PRO, "chart")
    else:
        groups = I._resolve_frets(groups, I.ChartModifiers(), raw.resolution, "chart")
    I._fix_note_overlaps(groups)
    meta = dict(m.groups() for m in map(I._RE_META.fullmatch, blocks.get("Song", [])) if m)
    info = {}
    for key in FIELDS:
        given = (ini.get(key, ""), meta.get(key.capitalize(), "").strip(", "))
        info[key] = next((v for v in given if v.strip().casefold() not in UNKNOWN), "")
    signatures = [TimeSignature(*s) for s in sorted(raw.signatures)]
    if not signatures or signatures[0].tick:
        signatures.insert(0, TimeSignature(0, 4))   # what the game plays before the first
    try:
        tempo = TempoMap(raw.resolution, [Tempo(t, round(bpm * 1000)) for t, bpm in raw.tempos], signatures)
    except (ValueError, ZeroDivisionError) as e:
        raise InputError(f"{label}: this chart's tempo or time signatures cannot be written as they are ({e}).") from e
    used = [chart_file, *([ini_file] if ini_file.is_file() else []), *A.song_audio_files(folder)]
    return Source(label, info, tempo, _hits(groups) if part == "drums" else _chords(groups), played,
                  mods.delay_ms / 1000 if mods.delay_ms else raw.offset,
                  _pad(folder, song, meta.get("Charter", ""), label),
                  ({path.name: sha256(path)} if path.is_file() else {}) | {f.name: sha256(f) for f in used})


# ------------------------------------------------------------------------------------------------ one song?

def check_fit(sources: list[Source], seconds: float) -> None:
    """Both charts lie inside the song, and they end near each other."""
    last = []
    for s in sources:
        times = [n.time - s.pad / A.SAMPLE_RATE for n in s.played.notes]
        ends = [n.end - s.pad / A.SAMPLE_RATE for n in s.played.notes if getattr(n, "end", None) is not None]
        last.append(max(times))
        early = min(times) < -EARLY_S
        if early or max(times + ends) > seconds:
            raise InputError(f"{s.label}: this chart does not fit the song: it has notes "
                             f"{'before the song starts' if early else 'after the song ends'}. "
                             "Check that both charts and the audio are of the same song.")
    if abs(last[0] - last[1]) > END_SHARE * seconds:
        raise InputError(f"The two charts do not look like the same song: one ends at {min(last):.0f} s and the other "
                         f"at {max(last):.0f} s. Check that both are of the song you gave with --audio.")


# ------------------------------------------------------------------------------------------------ writing

def song_info(sources: list[Source]) -> SongInfo:
    """One set of names for both folders, whichever chart came first: those of the chart that knows more, its gaps
    filled from the other."""
    ranked = sorted((s.info for s in sources), key=lambda i: (-sum(map(bool, i.values())), list(i.values())))
    best = {k: next((i[k] for i in ranked if i[k]), "") for k in FIELDS}
    return SongInfo(best["name"] or "Song", *(best[k] or "Unknown" for k in FIELDS[1:]), charter=CHARTER)


def make_chart(source: Source, info: SongInfo, part: str, lead: int, resolution: int) -> Chart:
    """The source's notes and tempo map at `resolution`, a multiple of its own, on audio with `lead` samples of silence:
    from its first measure line on as they are, and before that whole measures of the same time signature that last
    from 0 to that line, at the nearest tempo to the chart's own there."""
    own, cut = source.tempo, source.first_measure()
    scale, seconds = resolution // own.resolution, lead / A.SAMPLE_RATE + source.song_time(cut)
    tempo = [t for t in own.tempos if t.tick <= cut][-1]
    signature = own.time_signature_at(cut)
    beats = 4 * signature.numerator / signature.denominator
    measures = max(1, round(seconds * tempo.bpm / 60 / beats))
    front = measures * own.measure_length(signature) * scale

    def moved(tick: int) -> int:
        return front + (tick - cut) * scale

    tempos = [Tempo(0, round(measures * beats * 60_000 / seconds)), Tempo(front, tempo.bpm_milli)]
    tempos += [Tempo(moved(t.tick), t.bpm_milli) for t in own.tempos if t.tick > cut]
    signatures = [replace(signature, tick=0)] + [replace(s, tick=moved(s.tick)) for s in own.time_signatures
                                                 if s.tick > cut]
    notes = [replace(n, tick=moved(n.tick)) if isinstance(n, DrumHit) else
             replace(n, tick=moved(n.tick), length=n.length * scale, lengths=tuple(x * scale for x in n.lengths))
             for n in source.notes]
    return Chart(info, TempoMap(resolution, tempos, signatures, anchors=False),
                 tracks=[Track("Expert", CHART_INSTRUMENT[part], notes)])


def check_same(source: Source, folder: Path, part: str, lead: int) -> None:
    """The written chart, read back, plays what the source plays, each note within SELF_CHECK_S of the same moment of
    the song."""
    def rows(p: TimedPart | None, start: float) -> list[tuple[list[float], tuple]]:
        if p is None:
            return []
        if part == "drums":
            return [([n.time - start], (n.pad, n.cymbal, n.double_kick, n.accent, n.ghost)) for n in p.notes]
        return [([n.time - start] + ([] if n.end is None else [n.end - start]), (n.frets, n.hopo, n.tap))
                for n in p.notes]

    want = rows(source.played, source.pad / A.SAMPLE_RATE)
    got = rows(I.read_song(folder).parts.get((part, "expert")), lead / A.SAMPLE_RATE)
    if len(want) != len(got) or any(
            a[1] != b[1] or len(a[0]) != len(b[0]) or any(abs(x - y) > SELF_CHECK_S for x, y in zip(a[0], b[0]))
            for a, b in zip(want, got)):
        raise InputError(f"{source.label}: this chart relies on settings in its song.ini that change how its notes are "
                         "played, so it cannot be put beside the other one fairly.")


def gate(folder: Path, chart: Chart, lead: int, samples: int, label: str) -> list[str]:
    """The kinds the gate named and let pass. An error of a kind that is not in TAKEN_OUT is an InputError."""
    issues = verify_folder(folder, chart, lead / A.SAMPLE_RATE, samples / A.SAMPLE_RATE, scan_chart=True)
    bad = [i for i in issues if i.error and i.kind not in TAKEN_OUT]
    if bad:
        raise InputError(f"{label}: this chart does not pass songcharter's own checks, so it cannot be tested: "
                         + "; ".join(f"{i.message}{'' if i.time is None else f' (at {i.time:.1f} s)'}" for i in bad[:3]))
    return sorted({i.kind for i in issues})


def zip_pair(root: Path, name: str, path: Path) -> None:
    """The folders of `root` as name/<folder>/<file>, every entry with the same date."""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as z:
        for f in sorted(root.rglob("*")):
            if f.is_file():
                info = zipfile.ZipInfo(f"{name}/{f.relative_to(root).as_posix()}", DATE)
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                z.writestr(info, f.read_bytes())


def check_paths(out: Path, archive: Path, key: Path) -> None:
    if key.resolve().is_relative_to(out.resolve()) or key.resolve() == archive.resolve():
        raise InputError("The key says which chart is which, so it must not lie in the folder you send. Give --key "
                         "another place.")
    if key.exists():
        raise InputError(f"There is already a file at {key}. Give --key a new name, so no earlier answer is lost.")
    if not key.parent.is_dir():
        raise InputError(f"There is no folder {key.parent} for the key.")
    if archive.exists() or out.is_file() or (out.is_dir() and any(out.iterdir())):
        raise InputError(f"{out} or {archive.name} is already there. Give --out a new name.")


def make_pair(a: Path, b: Path, audio: Path, part: str, out: Path, key: Path, seed: int | None = None) -> list[Path]:
    """Writes the pair, its .zip and the key; returns the two folders and the .zip."""
    out, key = Path(os.path.abspath(out)), Path(os.path.abspath(key))
    archive = out.with_name(out.name + ".zip")
    check_paths(out, archive, key)
    if not Path(audio).is_file():
        raise InputError(f"There is no audio file at {audio}. Give the song itself with --audio.")
    if find_scan_chart()[0] is None:
        raise ToolError(f"The charts cannot be checked: {find_scan_chart()[1]}.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pair-", dir=out.parent) as tmp:
        work, stage = Path(tmp), Path(tmp) / "pair"
        song = A.decode_song(audio)
        sources = []
        for path, label in ((a, "A"), (b, "B")):
            (work / label).mkdir()
            sources.append(read_source(Path(path), label, part, song, work / label))
        check_fit(sources, song.shape[1] / A.SAMPLE_RATE)
        resolution = math.lcm(*(s.tempo.resolution for s in sources))
        if resolution > MAX_RESOLUTION:
            raise InputError(f"The two charts count time in steps that do not go together ({sources[0].tempo.resolution} "
                             f"and {sources[1].tempo.resolution} to a beat), so their notes cannot both be kept exactly.")
        # both have at least LEAD_S of empty measures in front, so no first note comes too soon
        lead = math.ceil((LEAD_S - min(0.0, *(s.song_time(s.first_measure()) for s in sources))) * A.SAMPLE_RATE)
        info = song_info(sources)
        cymbals = any(getattr(n, "cymbal", False) for s in sources for n in s.notes)

        padded = A.pad_front(song, lead)
        A.encode_ogg(padded, work / "song.ogg")
        sync = A.verify_sync(padded, work / "song.ogg")
        if not sync.ok:
            raise ToolError(f"The audio could not be written in step with the charts: {sync.summary()}")

        seed = secrets.randbits(64) if seed is None else seed
        order = sources if random.Random(seed).random() < 0.5 else sources[::-1]
        answers = {}
        for number, source in enumerate(order, 1):
            named = replace(info, name=f"{info.name} ({number})")
            folder = stage / f"{safe_name(info.name)} ({number})"
            folder.mkdir(parents=True)
            chart = make_chart(source, named, part, lead, resolution)
            (folder / "notes.chart").write_text(write_chart(chart), encoding="utf-8", newline="")
            (folder / "song.ini").write_text(write_ini(chart, pro_drums=cymbals), encoding="utf-8", newline="")
            shutil.copyfile(work / "song.ogg", folder / "song.ogg")
            check_same(source, folder, part, lead)
            passed = gate(folder, chart, lead, padded.shape[1], source.label)
            answers[folder.name] = {"chart": source.label, "from": str(a if source.label == "A" else b),
                                    "sha256": source.sha256, "silence_samples": source.pad,
                                    "notes_chart_sha256": sha256(folder / "notes.chart"), "gate_named": passed}
        for p in [*stage.rglob("*"), stage]:
            os.utime(p, (DATE_S, DATE_S))
        zip_pair(stage, out.name, work / "pair.zip")
        answer = {"part": part, "seed": seed, "lead_samples": lead, "audio_sha256": sha256(Path(audio)),
                  "folders": answers}
        with open(key, "x", encoding="utf-8") as f:   # first: a pair without its key is worth nothing
            json.dump(answer, f, indent=1)
        try:
            if out.is_dir():
                out.rmdir()
            os.replace(stage, out)
            os.replace(work / "pair.zip", archive)
        except OSError:
            key.unlink()
            raise
    return [*(out / name for name in answers), archive]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pair.py", description="Two charts of one song, for a blind test by playing.")
    p.add_argument("a", type=Path, metavar="A", help="a song folder, a .zip of one, or a folder with a notes.chart")
    p.add_argument("b", type=Path, metavar="B", help="the other chart of the same song")
    p.add_argument("--audio", type=Path, required=True, help="the whole song")
    p.add_argument("--part", choices=sorted(CHART_INSTRUMENT), required=True)
    p.add_argument("--out", type=Path, required=True, help="the new folder for the two song folders")
    p.add_argument("--key", type=Path, required=True, help="the new file that says which is which; do not send it")
    p.add_argument("--seed", type=int, help="draw the same order again")
    args = p.parse_args(argv)
    try:
        made = make_pair(args.a, args.b, args.audio, args.part, args.out, args.key, args.seed)
    except (SongcharterError, OSError) as e:
        print(f"pair: {e}", file=sys.stderr)
        return 2
    print(*made, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
