"""tools/pair.py: two charts of one song as two folders that differ in the chart alone. The song is made-up noise, the
charts are written here line by line, and what a folder plays is read by scan-chart, not by the tool's own reader."""
import hashlib
import importlib.util
import json
import re
import stat
import subprocess
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from songcharter import audio as A
from songcharter.assemble import find_scan_chart, run_scan_chart
from songcharter.errors import InputError, ToolError

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pair", ROOT / "tools" / "pair.py")
pair = importlib.util.module_from_spec(spec)
sys.modules["pair"] = pair
spec.loader.exec_module(pair)

SONG_S = 24
PAD = 66150                       # 1.5 s of silence in front of chart A's audio, as songcharter puts it there
A_NOTES = [                       # song seconds, lines at that tick, as scan-chart names them
    (2.5, ["N 0 0", "N 4 0", "N 68 0"], [("greenDrum", "cymbal"), ("kick", "none")]),
    (3.0, ["N 1 0", "N 34 0"], [("redDrum", "accent")]),
    (3.5, ["N 32 0", "N 2 0", "N 66 0"], [("kick", "doubleKick"), ("yellowDrum", "cymbal")]),
    (4.0, ["N 3 0", "N 42 0"], [("blueDrum", "ghost tom")]),
    (20.0, ["N 1 0"], [("redDrum", "none")]),
]
B_NOTES = [
    (2.65, ["N 0 0"], [("kick", "none")]),
    (3.25, ["N 1 0", "N 40 0"], [("redDrum", "ghost")]),
    (19.45, ["N 3 0", "N 67 0"], [("blueDrum", "cymbal")]),
]
A_SONG = ['Name = "Made Up Tune"', 'Artist = "Nobody"', 'Charter = "songcharter"', "Offset = 0", "Resolution = 192",
          'MusicStream = "song.ogg"']
B_SONG = ['Name = "made up tune"', 'Artist = "Unknown Artist"', 'Charter = "OtherEngine"', "Offset = 0.25",
          "Resolution = 480", 'MediaType = "cd"']
A_SYNC = ["0 = TS 4", "0 = B 120000", "1536 = TS 3", "1536 = A 4000000", "1536 = B 120000"]
B_SYNC = ["0 = TS 4", "0 = B 100000"]


@pytest.fixture(autouse=True)
def tools():
    if find_scan_chart()[0] is None:
        pytest.skip(find_scan_chart()[1])


def noise(seed: int, seconds: float = SONG_S) -> np.ndarray:
    """A made-up song: low noise that swells and fades, no two seconds alike."""
    rng, n = np.random.default_rng(seed), int(seconds * A.SAMPLE_RATE)
    y = np.repeat(rng.normal(size=n // 20 + 1), 20)[:n] * (0.05 + 0.1 * np.abs(np.sin(np.arange(n) / 30000)))
    return np.stack([y, 0.8 * y]).astype(np.float32)


def text(song, sync, tracks: dict, events=()) -> str:
    blocks = {"Song": song, "SyncTrack": sync, "Events": events, **tracks}
    return "".join(f"[{k}]\r\n{{\r\n" + "".join(f"  {x}\r\n" for x in v) + "}\r\n" for k, v in blocks.items())


def a_tick(second: float) -> int:      # 120 BPM at 192, tick 0 1.5 s before the song
    return round((second + PAD / A.SAMPLE_RATE) * 2 * 192)


def b_tick(second: float) -> int:      # 100 BPM at 480, tick 0 at 0.25 s
    return round((second - 0.25) / 0.6 * 480)


def rows(notes, tick) -> list[str]:
    return [f"{tick(s)} = {line}" for s, lines, _ in notes for line in lines]


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    path = tmp_path_factory.mktemp("song") / "song.wav"
    A.write_wav(noise(1), path)
    return path


@pytest.fixture(scope="module")
def ours(tmp_path_factory):
    """A finished songcharter folder: padded audio in two files, every part, level and extra there is."""
    folder = tmp_path_factory.mktemp("a") / "Nobody - Made Up Tune"
    folder.mkdir()
    extras = [f"{a_tick(2.5)} = S 2 384", f"{a_tick(3.5)} = S 64 96", f"{a_tick(4.0)} = S 65 96",
              f"{a_tick(2.5)} = E solo", f"{a_tick(4.0)} = E soloend"]
    drums = rows(A_NOTES, a_tick)
    (folder / "notes.chart").write_bytes(text(A_SONG, A_SYNC, {
        "ExpertSingle": [f"{a_tick(2.5)} = N 2 0"], "ExpertDrums": sorted(drums + extras, key=lambda x: int(x.split()[0])),
        "HardDrums": drums[:3]}, ['960 = E "section Chorus 1"', '960 = E "phrase_start"', '970 = E "lyric dadada"',
                                  '1000 = E "phrase_end"']).encode())
    (folder / "song.ini").write_bytes(b"[song]\r\nname = Made Up Tune\r\nartist = Nobody\r\nalbum = Test Album\r\n"
                                      b"charter = songcharter\r\ndiff_drums = 5\r\npreview_start_time = 3000\r\n")
    y = A.pad_front(noise(1), PAD)
    A.encode_ogg(0.4 * y, folder / "drums.ogg")
    A.encode_ogg(0.6 * y, folder / "song.ogg")
    (folder / "report.json").write_text(json.dumps({"lead_in": {"pad_samples": PAD}}))
    (folder / "album.jpg").write_bytes(b"x")
    return folder


@pytest.fixture(scope="module")
def theirs(tmp_path_factory):
    """What the other engine writes without its app: a notes.chart and nothing else."""
    return write_b(tmp_path_factory.mktemp("b"))


def write_b(folder: Path, notes=None, song=B_SONG, sync=B_SYNC, track="ExpertDrums") -> Path:
    folder.mkdir(exist_ok=True)
    lines = rows(B_NOTES, b_tick) + [f"{b_tick(3.25)} = S 2 480"] if notes is None else notes
    (folder / "notes.chart").write_bytes(text(song, sync, {track: lines}).encode())
    return folder


def make(tmp: Path, a, b, song, part="drums", seed=0, name="set"):
    made = pair.make_pair(a, b, song, part, tmp / name, tmp / f"{name}.key.json", seed)
    key = json.loads((tmp / f"{name}.key.json").read_text())
    return {key["folders"][f.name]["chart"]: f for f in made[:2]}, key, made


@pytest.fixture(scope="module")
def made(tmp_path_factory, ours, theirs, song):
    if find_scan_chart()[0] is None:
        pytest.skip(find_scan_chart()[1])
    return make(tmp_path_factory.mktemp("made"), ours, theirs, song)


def played(folder: Path, lead: int, instrument="drums"):
    """(song second, [(note, flags)]) of every tick, and scan-chart's whole answer."""
    data = run_scan_chart(folder, find_scan_chart()[0])
    (track,) = data["tracks"]
    assert (track["instrument"], track["difficulty"]) == (instrument, "expert")
    ticks: dict = {}
    for n in track["notes"]:
        ticks.setdefault(n["ms"], []).append((n["type"], " ".join(sorted(n["flags"])) or "none"))
    return [(ms / 1000 - lead / A.SAMPLE_RATE, sorted(v)) for ms, v in sorted(ticks.items())], data


def flags(found, wanted) -> bool:      # "none" and "tom" are the same pad: a red, a kick or an uncymballed one
    plain = [(t, " ".join(x for x in f.split() if x not in ("tom", "none"))) for t, f in found]
    return plain == sorted((t, " ".join(x for x in f.split() if x not in ("tom", "none"))) for t, f in wanted)


def tree(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# ------------------------------------------------------------------------------------------------ the pair

def test_a_note_at_a_known_second_lands_there_in_both(made):
    """A's audio has 1.5 s of silence in front, B's chart an Offset of 0.25 s: every note of both is at its second of
    the song, after the same silence, with its own cymbals, 2x kicks, accents and ghosts."""
    folders, key, _ = made
    assert key["folders"][folders["A"].name]["silence_samples"] == PAD
    assert key["folders"][folders["B"].name]["silence_samples"] == 0
    for label, notes in (("A", A_NOTES), ("B", B_NOTES)):
        got, _ = played(folders[label], key["lead_samples"])
        assert [t for t, _ in got] == pytest.approx([s for s, _, _ in notes], abs=2e-4), label
        for (_, found), (_, _, wanted) in zip(got, notes):
            assert flags(found, wanted), label


def test_the_audio_is_the_whole_song_once_and_the_same_bytes(made, monkeypatch, tmp_path, ours, theirs, song):
    folders, key, _ = made
    one, two = (folders[x] / "song.ogg" for x in "AB")
    assert one.read_bytes() == two.read_bytes()
    want = A.pad_front(noise(1), key["lead_samples"])
    assert A.verify_sync(want, one).ok and A.decode(one).shape == want.shape
    calls, encode = [], A.encode_ogg
    monkeypatch.setattr(A, "encode_ogg", lambda *a, **k: (calls.append(1), encode(*a, **k)))
    make(tmp_path, ours, theirs, song)
    assert len(calls) == 1


def test_each_keeps_its_own_tempo_map_and_time_signatures(made):
    """A: 120 BPM, 3/4 from its third measure on. B: 100 BPM. Before their first measure line inside the song both have
    one empty measure, whatever silence they were made with."""
    folders, key, _ = made
    lead = key["lead_samples"] / A.SAMPLE_RATE
    for label, bpm, meters, line in (("A", 120, [(0, 4), (2.5, 3)], 0.5), ("B", 100, [(0, 4)], 0.25)):
        _, data = played(folders[label], key["lead_samples"])
        tempos = data["tempos"]
        assert tempos[0]["tick"] == 0 and {t["beatsPerMinute"] for t in tempos[1:]} == {bpm}, label
        assert tempos[1]["msTime"] / 1000 - lead == pytest.approx(line, abs=2e-4), label
        assert tempos[1]["tick"] == 4 * 960, label
        got = data["timeSignatures"]
        assert [t["numerator"] for t in got] == [n for _, n in meters], label
        if label == "A":
            assert got[1]["msTime"] / 1000 - lead == pytest.approx(2.5, abs=2e-4)


def test_a_tempo_map_that_changes_before_and_after_the_cut_is_kept(tmp_path, theirs, song):
    """A pickup bar of 2/4 at 100 BPM before the song starts, 6/8 at 120 from there, 90 BPM inside a measure, 4/4, 130.
    The first measure line inside the song is at 1.2 s, in 6/8: the empty measures before it are 6/8 too."""
    sync = ["0 = TS 2", "0 = B 100000", "960 = TS 6 3", "960 = B 120000", "4000 = B 90000", "8160 = TS 4",
            "12000 = B 130000"]
    notes = ["2880 = N 0 0", "2880 = N 1 0", "2880 = N 3 0", "2880 = N 67 0", "8160 = N 1 0", "14400 = N 2 0"]
    a = write_b(tmp_path / "a", notes, [x.replace("0.25", "-1.5") for x in B_SONG], sync)
    folders, key, _ = make(tmp_path, a, theirs, song)
    got, data = played(folders["A"], key["lead_samples"])
    assert [t for t, _ in got] == pytest.approx([1.7, 8.64444, 16.28547], abs=2e-4)     # worked out by hand
    assert [n for n, _ in got[0][1]] == ["blueDrum", "kick", "redDrum"]     # three on one tick, the blue a cymbal
    assert flags(got[0][1], [("kick", "none"), ("redDrum", "none"), ("blueDrum", "cymbal")])
    lead = key["lead_samples"] / A.SAMPLE_RATE

    def second(x):
        return x["msTime"] / 1000 - lead

    first, *tempos = data["tempos"]
    assert first["tick"] == 0
    assert [t["beatsPerMinute"] for t in tempos] == [120, 90, 130]
    assert [second(t) for t in tempos] == pytest.approx([1.2, 2.86667, 13.97778], abs=2e-4)
    meters = data["timeSignatures"]
    assert [(m["numerator"], m["denominator"]) for m in meters] == [(6, 8), (4, 4)] and meters[0]["tick"] == 0
    assert second(meters[1]) == pytest.approx(8.64444, abs=2e-4)
    assert tempos[0]["tick"] % (3 * data["resolution"]) == 0     # whole measures of 6/8 up to the line at 1.2 s


def test_everything_else_is_taken_out_of_both(made):
    folders, _, _ = made
    for folder in folders.values():
        assert sorted(p.name for p in folder.iterdir()) == ["notes.chart", "song.ini", "song.ogg"]
        chart = (folder / "notes.chart").read_text(encoding="utf-8")
        assert re.findall(r"^\[(\w+)\]", chart, re.M) == ["Song", "SyncTrack", "Events", "ExpertDrums"]
        assert re.search(r"\[Events\]\s*\{\s*\}", chart)
        assert re.findall(r"= ([A-Z]+) ", chart.split("[SyncTrack]")[1].split("[Events]")[0]).count("A") == 0
        assert set(re.findall(r"= ([A-Z]+) ", chart.split("[ExpertDrums]")[1])) == {"N"}


def test_the_events_never_reach_a_parser(tmp_path, ours, theirs, song, monkeypatch):
    """The block with the lyrics is dropped by its name; no line of it is matched, kept, printed or in the key."""
    seen, parse = [], pair.I._parse_chart
    monkeypatch.setattr(pair.I, "_parse_chart", lambda t: (seen.append(t), parse(t))[1])
    _, key, _ = make(tmp_path, ours, theirs, song)
    assert seen and not any("Chorus 1" in t or "phrase" in t or "dadada" in t for t in seen)
    assert "dadada" not in json.dumps(key)


def test_nothing_else_differs(made):
    """The same names, fields, charter and dates; only the number tells the two apart."""
    folders, _, (one, two, archive) = made
    assert (one.name, two.name) == ("Made Up Tune (1)", "Made Up Tune (2)")
    ini = [(f / "song.ini").read_text(encoding="utf-8") for f in (one, two)]
    assert "name = Made Up Tune (1)\n" in ini[0] and ini[0].replace("(1)", "(2)") == ini[1]
    assert "artist = Nobody\n" in ini[0] and "album = Test Album\n" in ini[0] and "pro_drums = True\n" in ini[0]
    head = [(f / "notes.chart").read_text(encoding="utf-8").split("[SyncTrack]")[0] for f in (one, two)]
    assert head[0].replace("(1)", "(2)") == head[1] and "Offset = 0\n" in head[0] and "Resolution = 960\n" in head[0]
    files = [p for f in (one, two) for p in (f, *f.iterdir())]
    assert len({p.stat().st_mtime for p in files}) == 1 and len({p.stat().st_mode for p in files if p.is_file()}) == 1
    for p in files:
        assert not re.search("songcharter|otherengine|autochart", p.name, re.I)
        if p.suffix in (".ini", ".chart"):
            assert not re.search("songcharter|otherengine|autochart", p.read_text(encoding="utf-8"), re.I), p
    with zipfile.ZipFile(archive) as z:
        assert len({i.date_time for i in z.infolist()}) == 1 and len({i.external_attr for i in z.infolist()}) == 1
        assert {n: z.read(n) for n in z.namelist()} == {f"set/{k}": v for k, v in tree(one.parent).items()}


def test_a_song_without_cymbals_in_one_chart_has_the_same_ini_in_both(tmp_path, ours, song):
    plain = write_b(tmp_path / "plain", [f"{b_tick(3.25)} = N 1 0", f"{b_tick(19.45)} = N 2 0"])
    folders, _, _ = make(tmp_path, ours, plain, song)
    one, two = ((folders[x] / "song.ini").read_text(encoding="utf-8") for x in "AB")
    assert re.sub(r"\(\d\)", "", one) == re.sub(r"\(\d\)", "", two)


# ------------------------------------------------------------------------------------------------ the draw and the key

def test_swapped_with_the_same_seed_only_the_charts_change_places(tmp_path, made, ours, theirs, song):
    _, _, (one, two, _) = made
    _, _, (three, four, _) = make(tmp_path, theirs, ours, song)
    chart = [re.sub(r"\(\d\)", "", (f / "notes.chart").read_text(encoding="utf-8")) for f in (one, two, three, four)]
    assert chart[0] == chart[3] and chart[1] == chart[2] and chart[0] != chart[1]
    for x, y in ((one, three), (two, four)):
        assert {k for k, v in tree(x).items() if v != tree(y)[k]} == {"notes.chart"}


def test_the_order_is_drawn(tmp_path, theirs, song, monkeypatch):
    """Both orders come up over the seeds, and a run without a seed draws a new one each time."""
    ours = write_b(tmp_path / "a")
    monkeypatch.setattr(pair, "gate", lambda *a: [])
    monkeypatch.setattr(pair.A, "encode_ogg", lambda y, path: Path(path).write_bytes(b""))
    monkeypatch.setattr(pair.A, "verify_sync", lambda *a: A.SyncReport([(0, 0, 1)], 0))
    first = {next(iter(make(tmp_path, ours, theirs, song, seed=s, name=f"s{s}")[1]["folders"].values()))["chart"]
             for s in range(6)}
    assert first == {"A", "B"}
    seeds = {make(tmp_path, ours, theirs, song, seed=None, name=f"n{i}")[1]["seed"] for i in range(2)}
    assert len(seeds) == 2


def test_the_key_is_in_its_file_alone(tmp_path, ours, theirs, song, capsys):
    out, key = tmp_path / "send", tmp_path / "which.json"
    args = [str(ours), str(theirs), "--audio", str(song), "--part", "drums", "--out", str(out), "--key", str(key)]
    assert pair.main([*args, "--seed", "3"]) == 0
    said = capsys.readouterr()
    assert said.out.splitlines() == [str(out / "Made Up Tune (1)"), str(out / "Made Up Tune (2)"), str(tmp_path / "send.zip")]
    assert said.err == ""
    answer = json.loads(key.read_text())
    assert sorted(f["chart"] for f in answer["folders"].values()) == ["A", "B"] and answer["seed"] == 3
    source = {f["chart"]: f["sha256"] for f in answer["folders"].values()}
    for label, folder in (("A", ours), ("B", theirs)):
        assert source[label]["notes.chart"] == hashlib.sha256((folder / "notes.chart").read_bytes()).hexdigest()
    assert answer["audio_sha256"] == hashlib.sha256(song.read_bytes()).hexdigest()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["send", "send.zip", "which.json"]


def refused(match, *args, **kwargs):
    with pytest.raises(InputError, match=match):
        pair.make_pair(*args, **kwargs)


def test_a_key_that_would_be_sent_or_lost_is_refused(tmp_path, ours, theirs, song):
    out = tmp_path / "set"
    out.mkdir()
    (tmp_path / "alias").symlink_to(out)
    for key in (out / "key.json", out / "deep" / "key.json", tmp_path / "alias" / "key.json", tmp_path / "set.zip"):
        refused("must not lie in the folder you send", ours, theirs, song, "drums", out, key)
    old = tmp_path / "old.json"
    old.write_text("an earlier answer")
    refused("already a file", ours, theirs, song, "drums", out, old)
    assert old.read_text() == "an earlier answer"
    refused("no folder", ours, theirs, song, "drums", out, tmp_path / "missing" / "key.json")
    (out / "mine.txt").write_text("x")
    refused("already there", ours, theirs, song, "drums", out, tmp_path / "key.json")
    assert (out / "mine.txt").read_text() == "x" and not (tmp_path / "key.json").exists()


# ------------------------------------------------------------------------------------------------ what goes in

def test_a_zip_gives_what_its_folder_gives(tmp_path, made, ours, theirs, song):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        for f in ours.iterdir():
            z.write(f, f"{ours.name}/{f.name}")
    _, key, (one, _, _) = make(tmp_path, tmp_path / "a.zip", theirs, song)
    assert tree(one.parent) == tree(made[2][0].parent)
    source = next(f["sha256"] for f in key["folders"].values() if f["chart"] == "A")
    assert source["a.zip"] == hashlib.sha256((tmp_path / "a.zip").read_bytes()).hexdigest()


@pytest.mark.parametrize("name,mode,match", [
    ("../out.txt", 0, "points outside"), ("/out.txt", 0, "points outside"), ("x\\..\\out.txt", 0, "points outside"),
    ("C:/out.txt", 0, "points outside"), ("song/link", stat.S_IFLNK | 0o777, "holds a link")])
def test_an_unsafe_zip_is_refused(tmp_path, theirs, song, name, mode, match):
    bad = tmp_path / "in" / "bad.zip"
    bad.parent.mkdir()
    with zipfile.ZipFile(bad, "w") as z:
        z.write(theirs / "notes.chart", "song/notes.chart")
        info = zipfile.ZipInfo(name)
        info.filename = name            # ZipInfo turns some of these into safe ones
        info.external_attr = mode << 16
        z.writestr(info, "/etc/hostname")
    refused(match, bad, theirs, song, "drums", tmp_path / "set", tmp_path / "key.json")
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["bad.zip", "in"]


def test_a_zip_too_big_damaged_or_of_two_songs_is_refused(tmp_path, theirs, song, monkeypatch):
    def zipped(name, *entries):
        with zipfile.ZipFile(tmp_path / name, "w", zipfile.ZIP_DEFLATED) as z:
            for entry, data in entries:
                z.writestr(entry, data)
        return tmp_path / name

    args = (theirs, song, "drums", tmp_path / "set", tmp_path / "key.json")
    chart = (theirs / "notes.chart").read_bytes()
    refused("more than one song", zipped("two.zip", ("x/notes.chart", chart), ("y/notes.chart", chart)), *args)
    refused("needs a notes.chart", zipped("none.zip", ("x/readme.txt", "hello")), *args)
    whole = zipped("cut.zip", ("x/notes.chart", chart))
    data = bytearray(whole.read_bytes())
    data[60:90] = bytes(30)
    whole.write_bytes(data)
    refused("cannot be unpacked", whole, *args)
    monkeypatch.setattr(pair, "ZIP_BYTES", 1000)
    refused("too big", zipped("big.zip", ("x/notes.chart", chart), ("x/big.txt", bytes(5000))), *args)
    monkeypatch.setattr(pair, "ZIP_FILES", 1)
    refused("too many files", zipped("many.zip", ("x/notes.chart", chart), ("x/b.txt", "b")), *args)


def test_a_missing_part_a_missing_song_and_a_midi_chart_are_refused(tmp_path, ours, theirs, song, capsys):
    out, key = tmp_path / "set", tmp_path / "key.json"
    refused("B: .* has no guitar on Expert", ours, theirs, song, "guitar", out, key)
    refused("no audio file", theirs, theirs, tmp_path / "none.wav", "drums", out, key)
    refused("no song folder", theirs, tmp_path / "nowhere", song, "drums", out, key)
    broken = tmp_path / "broken.wav"
    broken.write_text("not a song")
    refused("cannot read broken.wav", ours, theirs, broken, "drums", out, key)
    both = write_b(tmp_path / "both")
    (both / "notes.mid").write_bytes(b"MThd")
    refused("the game would play notes.mid", theirs, both, song, "drums", out, key)
    five = write_b(tmp_path / "five", [f"{b_tick(3.25)} = N 5 0"])
    refused("five-lane", theirs, five, song, "drums", out, key)
    args = [str(ours), str(theirs), "--audio", "none.wav", "--part", "drums", "--out", str(out), "--key", str(key)]
    assert pair.main(args) == 2
    assert capsys.readouterr().err.startswith("pair: There is no audio file")
    assert not out.exists() and not key.exists() and not (tmp_path / "set.zip").exists()


def test_two_different_songs_are_refused(tmp_path, ours, theirs, song):
    out, key = tmp_path / "set", tmp_path / "key.json"
    A.write_wav(noise(2), tmp_path / "other.wav")
    refused("A: the audio in its folder is not the song", ours, theirs, tmp_path / "other.wav", "drums", out, key)
    for seconds, match in ((SONG_S + 3, "after the song ends"), (9.25, "do not look like the same song")):
        b = write_b(tmp_path / f"b{seconds}", [f"{b_tick(s)} = N 1 0" for s in (3.25, seconds)])
        refused(match, theirs, b, song, "drums", out, key)
    early = write_b(tmp_path / "early", ["0 = N 1 0", f"{b_tick(19.45)} = N 1 0"],
                    [x.replace("0.25", "-0.5") for x in B_SONG])
    refused("before the song starts", theirs, early, song, "drums", out, key)


def test_the_silence_is_measured_or_read_and_never_guessed(tmp_path, ours, theirs, song):
    """Audio of another length than song plus silence (another tool's file, cut at the end) is searched; without audio
    report.json says it; a songcharter chart with neither is refused."""
    whole = noise(1)
    cut = tmp_path / "cut"
    cut.mkdir()
    A.write_wav(A.pad_front(whole, 12345)[:, :-50000], cut / "song.wav")
    assert pair.silence(cut, whole, "A") == 12345
    A.write_wav(whole[:, 4321:-7000], cut / "song.wav")
    assert pair.silence(cut, whole, "A") == -4321
    bare = tmp_path / "bare"
    bare.mkdir()
    for name in ("notes.chart", "report.json"):
        (bare / name).write_bytes((ours / name).read_bytes())
    assert pair.read_source(bare, "A", "drums", whole, tmp_path).pad == PAD
    (bare / "report.json").unlink()
    refused("has lost its audio", bare, theirs, song, "drums", tmp_path / "set", tmp_path / "key.json")


def test_a_delay_in_song_ini_counts_as_the_game_counts_it(tmp_path, ours, song):
    """song.ini's delay replaces the chart's Offset of 0.25 s."""
    b = write_b(tmp_path / "b")
    (b / "song.ini").write_text("[song]\nname = x\ndelay = 650\n")
    folders, key, _ = make(tmp_path, ours, b, song)
    got, _ = played(folders["B"], key["lead_samples"])
    assert [t for t, _ in got] == pytest.approx([s + 0.4 for s, _, _ in B_NOTES], abs=2e-4)


def test_resolutions_that_do_not_go_together_are_refused(tmp_path, theirs, song):
    """Never rounded: a common multiple out of reach, and a beat that is not a whole number of steps."""
    for value, match in (("100003", "do not go together"), ("192.5", "not a whole number")):
        b = write_b(tmp_path / value, song=[x.replace("480", value) for x in B_SONG],
                    notes=["500000 = N 1 0", "2500000 = N 1 0"] if value == "100003" else None)
        refused(match, theirs, b, song, "drums", tmp_path / "set", tmp_path / "key.json")


# ------------------------------------------------------------------------------------------------ the gate

def test_the_gate_forgives_only_what_was_taken_out(tmp_path, made, theirs, song):
    """No sections is this tool's doing and passes; two notes 5 ms apart are the chart's own and do not. Nothing is left
    of the refused pair."""
    assert all(f["gate_named"] == ["noSections"] for f in made[1]["folders"].values())
    b = write_b(tmp_path / "b", [f"{b_tick(3.25)} = N 1 0", f"{b_tick(3.25) + 4} = N 1 0", f"{b_tick(19.45)} = N 1 0"])
    refused("B: this chart does not pass songcharter's own checks", theirs, b, song, "drums", tmp_path / "set",
            tmp_path / "key.json")
    assert [p.name for p in tmp_path.iterdir()] == ["b"]


def test_a_sustain_under_encores_limit_is_refused_and_not_in_clone_heros_name(tmp_path, song):
    """The gate is songcharter's whole one, Encore's 200 ms for a sustain with it. Clone Hero plays a shorter one, so the
    message does not say that it is the game's rule."""
    a = guitar(tmp_path / "a")
    b = write_b(tmp_path / "b", ["2400 = N 0 134", "14400 = N 1 0"], track="ExpertSingle")     # 167 ms
    with pytest.raises(InputError, match=r"^B: .* songcharter's own checks.*Encore: 200 ms") as e:
        pair.make_pair(a, b, song, "guitar", tmp_path / "set", tmp_path / "key.json")
    assert "Clone Hero" not in str(e.value)


@pytest.mark.parametrize("fault", ["lost", "2 ms late", "no cymbal"])
def test_a_drum_note_that_is_not_the_sources_refuses_the_pair(tmp_path, ours, theirs, song, monkeypatch, fault):
    """What is written is read back and held against the source: the gate alone compares the chart with itself."""
    real = pair.make_chart

    def wrong(source, *args):
        chart = real(source, *args)
        if source.label == "B":
            notes = chart.tracks[0].notes
            last = notes.pop()     # the blue cymbal
            if fault != "lost":
                late = 3 if fault == "2 ms late" else 0     # ticks: 960 to a beat of 0.6 s
                notes.append(replace(last, tick=last.tick + late, cymbal=last.cymbal and fault != "no cymbal"))
        return chart

    monkeypatch.setattr(pair, "make_chart", wrong)
    refused("^B: this chart relies on", ours, theirs, song, "drums", tmp_path / "set", tmp_path / "key.json")
    assert not list(tmp_path.iterdir())


def test_audio_out_of_step_with_the_charts_refuses_the_pair(tmp_path, ours, theirs, song, monkeypatch):
    encode = A.encode_ogg
    monkeypatch.setattr(A, "encode_ogg", lambda y, path: encode(A.pad_front(y, 441)[:, :-441], path))     # 10 ms late
    with pytest.raises(ToolError, match="in step with the charts"):
        pair.make_pair(ours, theirs, song, "drums", tmp_path / "set", tmp_path / "key.json")
    assert not list(tmp_path.iterdir())


# ------------------------------------------------------------------------------------------------ guitar

GUITAR = ["{0} = N 0 0", "{1} = N 1 0", "{2} = N 2 0", "{2} = N 5 0", "{3} = N 3 0", "{3} = N 6 0", "{4} = N 0 960",
          "{4} = N 2 480", "{5} = N 7 0"]


def guitar(folder: Path, resolution=480) -> Path:
    ticks = [2400, 2560, 2720, 2880, 4800, 14400]    # 160 apart: hammer-ons by the game's own rule
    k = resolution / 480
    lines = [re.sub(r"(\d+)$", lambda m: str(round(int(m[1]) * k)) if int(m[1]) > 9 else m[1],
                    g.format(*(round(t * k) for t in ticks))) for g in GUITAR]
    return write_b(folder, lines, [x.replace("480", str(resolution)) for x in B_SONG], track="ExpertSingle")


def test_guitar_keeps_each_frets_length_and_how_it_is_played(tmp_path, song):
    a, b = guitar(tmp_path / "a"), guitar(tmp_path / "b", 192)
    folders, key, _ = make(tmp_path, a, b, song, "guitar")
    for folder in folders.values():
        got, data = played(folder, key["lead_samples"], "guitar")
        assert [t for t, _ in got] == pytest.approx([3.25, 3.45, 3.65, 3.85, 6.25, 18.25], abs=2e-4)
        assert [n for _, n in got] == [[("green", "strum")], [("red", "hopo")], [("yellow", "strum")],
                                       [("blue", "tap")], [("green", "strum"), ("yellow", "strum")],
                                       [("open", "strum")]]
        assert {n["type"]: n["length"] for n in data["tracks"][0]["notes"] if n["length"]} == {
            "green": 1920, "yellow": 960}


def test_a_chart_its_ini_plays_another_way_is_refused(tmp_path, song):
    """hopo_frequency changes which notes are hammer-ons, and the two folders share one song.ini."""
    a, b = guitar(tmp_path / "a"), guitar(tmp_path / "b")
    (b / "song.ini").write_text("[song]\nhopo_frequency = 100\n")
    refused("B: this chart relies on settings", a, b, song, "guitar", tmp_path / "set", tmp_path / "key.json")


def test_it_runs_as_a_script():
    done = subprocess.run([sys.executable, str(ROOT / "tools" / "pair.py"), "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "--key" in done.stdout
