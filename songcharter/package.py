"""Assemble a Clone Hero song folder (and a zip of it) from a chart and the decoded song."""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import audio as A
from .chart import Chart, write_chart
from .errors import InputError, ToolError
from .ini import write_ini


SPLIT_PARTS = ("guitar", "bass", "drums")   # the parts whose stem gets a file of its own (<part>.ogg) when split
CONFIDENT = 0.9   # a split file's loud window must correlate this well with its own samples at no lag (`_shifted`;
                  # every one of the seven references' split files: 0.992 or better [M8-12's review])
BETTER = 0.05     # and no lag of a sample or more may correlate CONFIDENT or better and this much better than no lag;
                  # a tone's period away correlates as well as no lag (a stand-in's sine was "4410 samples off")
MAX_LAG_MS = 100  # audio.measure_offset's lag search
LOUD_DB = 30.0    # a window this far under the loudest one measured is too quiet to judge at no lag


@dataclass
class PackageResult:
    folder: Path
    sync: A.SyncReport                   # the folder's audio summed (song.ogg alone, or the split files) vs the mix
    files: tuple[str, ...] = ("song.ogg",)          # the audio files written, song.ogg first
    tracks: dict = field(default_factory=dict)      # per split file: its shifted windows, windows and length


def safe_folder_name(artist: str, name: str) -> str:
    raw = f"{artist} - {name}"
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if c in bad or ord(c) < 32 else c for c in raw).strip(" .")
    return cleaned or "song"


def _shifted(own: np.ndarray, decoded: np.ndarray, offsets: list, sample_rate: int, window_s: float = 1.0) -> list:
    """The windows of `offsets` (audio.measure_offset's, of `decoded` against `own`) where the file does not line up:
    (centre, lag, corr, corr at no lag) for a loud window (within LOUD_DB of the loudest) that correlates under
    CONFIDENT at no lag, which a shift beyond measure_offset's ±100 ms search reads as (M8-12's review: 120 to 500 ms
    late passed), and for a lag of a sample or more that correlates CONFIDENT or better and BETTER than no lag."""
    a, b, w = own.mean(axis=0), decoded.mean(axis=0), int(window_s * sample_rate)
    rows = []
    for centre, lag, corr in offsets:
        s = max(0, int(round(centre * sample_rate - w / 2)))
        x, y = a[s:s + w].astype(np.float64), b[s:s + w].astype(np.float64)
        n = min(len(x), len(y))
        at_zero = float(np.dot(x[:n], y[:n]) / (np.linalg.norm(x[:n]) * np.linalg.norm(y[:n]) + 1e-12))
        rows.append((centre, lag, corr, at_zero, float(np.sqrt(np.mean(x[:n] ** 2))) if n else 0.0))
    top = max((r[4] for r in rows), default=0.0)
    return [r[:4] for r in rows if (r[4] >= top * 10 ** (-LOUD_DB / 20) and r[3] < CONFIDENT)
            or (abs(r[1]) >= 1.0 and r[2] >= CONFIDENT and r[2] - r[3] > BETTER)]


def build_song_folder(out_dir, chart: Chart, song_audio: np.ndarray, pad_samples: int,
                      sample_rate: int = A.SAMPLE_RATE, difficulty: dict[str, int] | None = None,
                      album_art: Path | None = None, quality: float = 7.0,
                      background: Path | None = None, split: dict[str, np.ndarray] | None = None
                      ) -> PackageResult:
    """Write notes.chart, song.ini and song.ogg (the decode with `pad_samples` of silence in front), and copy
    `album_art` and `background` in as album<ext> and background<ext> when given.

    split: Clone Hero's multitrack audio (DESIGN.md 2.13): {part: its stem} for parts of SPLIT_PARTS, each stem on the
    decode's timeline (its length), written as <part>.ogg, and song.ogg is then the decode less those stems (the
    separation's residual, the vocals, piano and the rest stay in it). Each file has the same pad, length, rate and
    encoder settings, so played together they sum to the one-file song.ogg within the encoder's noise, and Clone
    Hero mutes a part's own file on a missed note.

    Raises if the audio does not line up with the samples the chart was made against: the files summed against the
    padded decode (`sync`, the same rule as one song.ogg's), and each split file against its own samples: its length,
    and no window shifted by a sample or more (`_shifted`).
    """
    folder = A.ensure_dir(out_dir)
    (folder / "notes.chart").write_text(write_chart(chart), encoding="utf-8", newline="")
    (folder / "song.ini").write_text(write_ini(chart, difficulty), encoding="utf-8", newline="")
    split = {k: split[k] for k in SPLIT_PARTS if k in (split or {})}
    rest = song_audio
    for name, stem in split.items():
        if stem.shape != song_audio.shape:
            raise ToolError(f"the {name} stem has shape {stem.shape}, not the song's {song_audio.shape}")
        rest = rest - stem
    padded = A.pad_front(song_audio, pad_samples)
    sources = {"song.ogg": rest, **{f"{k}.ogg": v for k, v in split.items()}}
    total, tracks = None, {}
    for name, samples in sources.items():
        own = A.pad_front(samples, pad_samples)
        A.encode_ogg(own, folder / name, sample_rate, quality)
        if not split:
            break
        decoded = A.decode(folder / name, sample_rate, own.shape[0])   # summed as it is read: one decode at a time
        if total is None:
            total = decoded.copy()
        else:
            if decoded.shape[1] > total.shape[1]:
                total = np.pad(total, ((0, 0), (0, decoded.shape[1] - total.shape[1])))
            total[:, :decoded.shape[1]] += decoded
        if name != "song.ogg":
            offsets = A.measure_offset(own, decoded, sample_rate)
            shifted = _shifted(own, decoded, offsets, sample_rate)
            tracks[name] = {"windows": len(offsets), "shifted": len(shifted),
                            "length_difference": int(decoded.shape[1] - own.shape[1])}
            if shifted or decoded.shape[1] != own.shape[1]:
                worst = min(shifted, key=lambda o: o[3]) if shifted else None
                why = (f"{decoded.shape[1] - own.shape[1]:+d} samples long" if worst is None else
                       f"{abs(worst[1]):.2f} samples off" if worst[2] >= CONFIDENT else
                       f"more than {MAX_LAG_MS} ms off (correlation {worst[3]:.2f} at no lag)")
                raise ToolError(f"{name} is out of sync with the chart: {why}")
        del decoded, own
    if split:
        sync = A.SyncReport(A.measure_offset(padded, total, sample_rate), total.shape[1] - padded.shape[1])
        what = "the song's audio files together are"
    else:
        sync = A.verify_sync(padded, folder / "song.ogg", sample_rate)
        what = "song.ogg is"
    if not sync.ok:
        raise ToolError(f"{what} out of sync with the chart: {sync.summary()}")
    for image, name in ((album_art, "album"), (background, "background")):
        if image is not None:
            suffix = Path(image).suffix.lower()
            if suffix not in (".png", ".jpg", ".jpeg"):
                raise InputError(f"{name} must be .png or .jpg")
            (folder / f"{name}{suffix}").write_bytes(Path(image).read_bytes())
    return PackageResult(folder, sync, tuple(sources), tracks)


def zip_folder(folder, zip_path) -> Path:
    """A zip holding the song folder itself, ready to extract into Clone Hero's Songs folder. A zip is for other people
    too, so the account's name is scrubbed from report.json (clonehero.shareable), the one file that could hold it."""
    from .clonehero import shareable
    folder, zip_path = Path(folder), Path(zip_path)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as z:
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.name == "report.json":
                z.writestr(zipfile.ZipInfo.from_file(f, f"{folder.name}/{f.name}"),
                           shareable(f).encode("utf-8", errors="surrogateescape"))
            elif f.is_file():
                z.write(f, f"{folder.name}/{f.name}")
    return zip_path
