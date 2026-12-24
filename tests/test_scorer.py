"""eval/scorer/score.py against answers worked out by hand: one small made-up song (guitar with a fast run, bass, pro
drums that can carry a disco flip, no even gaps), and edited copies of its chart. The song is at 125 BPM and 480 ticks a
beat, so a tick is a millisecond and a note at 3450 is at 3.450 s. eval/scorer/plant_faults.py plants one fault at a
time in the measuring tools and runs their tests: each fault must fail one."""
import numpy as np
import pytest

from eval import golden as G
from eval.scorer import plant_faults as PF
from eval.scorer import score as SC
from songcharter import audio as A

# time: frets. The run is 12 notes 80 ms apart: natural HOPOs but for its first note; every other gap is a strum's
RUN = dict(zip(range(5000, 5960, 80), [(f,) for f in (0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 4, 3)]))
GUITAR = {2000: (0,), 2310: (1,), 2750: (2, 3), 3450: (0,), 3830: (4,), 4500: (-1,), **RUN,
          6500: (0, 1), 7110: (3,), 7550: (2,)}                                                     # 21 onsets
BASS = {2000: (0,), 2600: (1,), 3150: (1,), 3500: (2,), 4200: (0,), 5000: (3,), 5480: (2,), 6100: (-1,), 6500: (0,),
        7550: (1,)}                                                                                 # 10 onsets
# time: pads as heard. K kick, S snare; Y B G toms; y b g cymbals (hi-hat, ride, crash)
DRUMS = {2000: "Ky", 2240: "y", 2480: "Sy", 2720: "y", 2960: "Kb",
         4000: "Ky", 4240: "y", 4480: "Sy", 4720: "y", 4960: "Ky", 5200: "S", 5440: "y",            # written flipped
         6000: "Kg", 6300: "Y", 6480: "B", 6700: "G", 7000: "S", 8000: "Kg"}
# 18 onsets, 26 hits: 6 kicks, 4 snares, 10 hi-hats and a yellow tom, a ride and a blue tom, 2 crashes and a green tom
FLIP = (4000, 6000)
PAD = {"K": (0,), "S": (1,), "Y": (2,), "B": (3,), "G": (4,), "y": (2, 66), "b": (3, 67), "g": (4, 68)}
FLIPPED = {"S": (2,), "y": (1,)}        # as a flipped section writes them: the snare a yellow tom, the hi-hat a red


def moved(part, ms):
    return {t + ms: x for t, x in part.items()}


def chart_text(guitar=GUITAR, bass=BASS, drums=DRUMS, flip=None, forced=(), sync=("0 = B 125000",)):
    """notes.chart; drums None leaves the part out (guitar and bass too). flip: (from, to), the flipped section."""
    def frets(part):
        return [(t, f"N {7 if f < 0 else f} 0") for t, fs in part.items() for f in fs]
    tracks = {"ExpertSingle": guitar and frets(guitar) + [(t, "N 5 0") for t in forced],
              "ExpertDoubleBass": bass and frets(bass)}
    if drums:
        inside = lambda t: flip and flip[0] <= t < flip[1]   # noqa: E731
        ev = [(flip[0], "E [mix_3_drums0d]"), (flip[1], "E [mix_3_drums0]")] if flip else []
        ev += [(t, f"N {n} 0") for t, hits in drums.items() for h in hits
               for n in (FLIPPED.get(h, PAD[h]) if inside(t) else PAD[h])]
        tracks["ExpertDrums"] = ev
    body = "".join("[%s]\n{\n%s}\n" % (name, "".join(f"  {t} = {e}\n" for t, e in sorted(ev, key=lambda x: x[0])))
                   for name, ev in tracks.items() if ev)
    return ("[Song]\n{\n  Resolution = 480\n}\n[SyncTrack]\n{\n  0 = TS 4\n%s}\n"
            % "".join(f"  {line}\n" for line in sync) + body)


def noise(seconds, silence=0.0):
    """Noise never repeats, so an alignment has one answer."""
    y = (0.2 * np.random.default_rng(3).standard_normal(int(seconds * A.SAMPLE_RATE))).astype(np.float32)
    y = np.concatenate([np.zeros(int(silence * A.SAMPLE_RATE), np.float32), y])
    return np.stack([y, y])


def folder(path, text, audio=None, delay=0):
    path.mkdir(parents=True)
    (path / "notes.chart").write_text(text)
    (path / "song.ini").write_text("[song]\nname = Made Up Song\nartist = Made Up Band\npro_drums = True\n"
                                   + (f"delay = {delay}\n" if delay else ""))
    if audio is not None:
        A.write_wav(audio, path / "song.wav")
    return path


@pytest.fixture(scope="module")
def score(tmp_path_factory):
    """score(text, ref="plain", audio=None, delay=0) -> score.py's whole result for that chart against the made-up
    song; ref="flipped": the same song, its drums written with the disco flip."""
    try:
        script = str(G.scan_chart_script())
        G.node()
    except G.Refused as e:
        pytest.skip(f"scan-chart is not here ({e})")
    base = tmp_path_factory.mktemp("scorer")
    for name, flip in (("plain", None), ("flipped", FLIP)):
        folder(base / name / "ref", chart_text(flip=flip))
        A.write_wav(noise(10), base / name / "input.wav")
    made = []

    def run(text, *extra, ref="plain", audio=None, delay=0):
        cand = folder(base / f"cand{len(made)}", text, audio, delay)
        made.append(cand)
        return SC.main(["--ref", str(base / ref), "--cand", str(cand), "--input", str(base / ref / "input.wav"),
                        "--out", str(base / "out.json"), *extra])
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SONGCHARTER_SCAN_CHART", script)
        yield run


def count(prf):
    return prf["matched"], prf["n_ref"], prf["n_cand"]


def late(d, part):
    """The constant found and the rest of score.py's timing line for one part."""
    t = d["tracks"][f"{part}/expert"]["timing"]
    return t["offset_ms"], t["median_ms"], t["spread_ms"], t["slope_ms_per_min"], t["n_pairs"]


def small(d):
    """The numbers of one result, every measure of every part: what each row below states whole."""
    beat = d["tempo_map"]
    out = {"beats": (count(beat["beat_f1_70ms"]), count(beat["downbeat_f1_70ms"])),
           "missing": d["ref_tracks_missing_in_cand"]}
    for key, t in d["tracks"].items():
        ins = key.split("/")[0]
        out[ins] = {"@50": count(t["onset_50ms"]), "@100": count(t["onset_100ms"]),
                    "lanes": t["exact_lane_agreement"]["value"]}
        if ins == "drums":
            out[ins]["pads"] = {k: count(v) for k, v in t["pads_50ms"].items()}
            out[ins]["cymbals"] = (t["cymbal_tom_agreement_ybg"]["value"], t["cymbal_tom_agreement_ybg"]["n_matched"])
        else:
            out[ins]["direction"] = t["lane_direction_agreement"]["value"]
            out[ins]["state"] = t["state_agreement"]["value"]
    return out


def same():
    """The song against itself: everything right. Its span is 2.0 s to 8.0 s: 12 beats, from 2.40 to 7.68 s, and the
    measures at 3.84, 5.76 and 7.68 s."""
    def frets(n):
        return {"@50": (n, n, n), "@100": (n, n, n), "lanes": 1.0, "direction": 1.0, "state": 1.0}
    return {"beats": ((12, 12, 12), (3, 3, 3)), "missing": [], "guitar": frets(21), "bass": frets(10),
            "drums": {"@50": (18, 18, 18), "@100": (18, 18, 18), "lanes": 1.0,
                      "pads": {"kick": (6, 6, 6), "red": (4, 4, 4), "yellow": (11, 11, 11), "blue": (2, 2, 2),
                               "green": (3, 3, 3)}, "cymbals": (1.0, 16)}}


def but(**parts):
    """same(), but for these numbers of these parts; a part given as None is gone."""
    out = same()
    for part, changes in parts.items():
        out[part] = {**out[part], **changes} if isinstance(changes, dict) else changes
    return {k: v for k, v in out.items() if v is not None}


def swapped(old, new):
    return {t: p.translate(str.maketrans(old, new)) for t, p in DRUMS.items()}


# On the tempo map whose first beat is 200 (or 100) ms too long, a tick from the second beat on is 200 (100) ms later
LONG = {200: ("0 = B 88235", "480 = B 125000"), 100: ("0 = B 103448", "480 = B 125000")}


def rows():
    """name: (the edited chart; the human's chart, if not the plain one, the silence in front of the audio in s and
    song.ini's delay in ms; the answer)."""
    yield "itself", chart_text(), {}, same()
    yield "itself, with a disco flip", chart_text(flip=FLIP), {"ref": "flipped"}, same()
    yield "the human's disco flip written as heard", chart_text(), {"ref": "flipped"}, same()
    # the audio starts 200 ms late, and the notes and beats with it: all is right, whether the ticks or song.ini say so
    yield "audio and notes 200 ms on", chart_text(sync=LONG[200]), {"silence": 0.2}, same()
    yield "audio 200 ms on, the delay in song.ini", chart_text(), {"silence": 0.2, "delay": 200}, same()
    # At 50 ms nothing matches but 11 notes of the run, each with the human's next one, 20 ms after it. The last drum
    # onset, a kick and a crash at 8.06 s, is after the span: unmatched there, it costs nothing. The 60 ms taken off,
    # every fret, state and cymbal is right
    yield "every note 60 ms late", chart_text(*(moved(p, 60) for p in (GUITAR, BASS, DRUMS))), {}, but(
        guitar={"@50": (11, 21, 21)}, bass={"@50": (0, 10, 10)},
        drums={"@50": (0, 18, 17), "pads": {"kick": (0, 6, 5), "red": (0, 4, 4), "yellow": (0, 11, 11),
                                            "blue": (0, 2, 2), "green": (0, 3, 2)}})
    # 40 ms after the run's third note: one onset too many, and every other note is still all right
    yield "one more note inside the run", chart_text({**GUITAR, 5200: (4,)}), {}, but(
        guitar={"@50": (21, 21, 22), "@100": (21, 21, 22)})
    # 1 of 21 onsets. Orange to red: still up from the green before it, and down to the open note after it
    yield "one fret moved, the direction kept", chart_text({**GUITAR, 3830: (1,)}), {}, but(guitar={"lanes": 0.9524})
    # orange to green: level where it was up, 1 of 20 pairs
    yield "one fret moved, a direction lost", chart_text({**GUITAR, 3830: (0,)}), {}, but(
        guitar={"lanes": 0.9524, "direction": 0.95})
    yield "the run strummed", chart_text(forced=list(RUN)[1:]), {}, but(guitar={"state": 0.4762})    # 11 of 21 wrong
    # 10 of the 18 onsets hold a kick or a snare, and no kick is within 50 ms of a snare
    yield "kick and snare swapped", chart_text(drums=swapped("KS", "SK")), {}, but(
        drums={"lanes": 0.4444, "pads": {**same()["drums"]["pads"], "kick": (0, 6, 4), "red": (0, 4, 6)}})
    yield "every cymbal a tom", chart_text(drums=swapped("ybg", "YBG")), {}, but(drums={"cymbals": (0.1875, 16)})  # 3
    # An 8th note is 240 ms: 25 of them. Within 50 ms: 3830, 6500 and 4 of the run. Within 100 ms also 2310, 3450,
    # 4500 and 7110. Right by chance: the two greens of the 6; three of the 6 are strums; no two of them are neighbours
    yield "a metronome of green 8ths", chart_text({t: (0,) for t in range(2160, 8000, 240)}), {}, but(
        guitar={"@50": (6, 21, 25), "@100": (10, 21, 25), "lanes": 0.3333, "direction": None, "state": 0.5})
    yield "no bass", chart_text(bass=None), {}, but(bass=None, missing=["bass/expert"])
    # the notes' ticks 100 earlier keep their times; 13 beats and 4 measures (one at 2.02 s) in the span, all 100 ms off
    yield "the beat lines 100 ms late", chart_text(*(moved(p, -100) for p in (GUITAR, BASS, DRUMS)), sync=LONG[100]), \
        {}, but(beats=((0, 12, 13), (0, 3, 4)))


ROWS = {name: row for name, *row in rows()}


@pytest.mark.parametrize("name", ROWS)
def test_each_edited_copy_gives_its_hand_worked_answer(score, name):
    text, more, want = ROWS[name][0], dict(ROWS[name][1]), ROWS[name][2]
    if "silence" in more:
        more = {"audio": noise(10, more.pop("silence")), **more}
    assert small(score(text, **more)) == want


def test_the_constant_the_notes_are_late_by_is_its_own_result(score):
    """Found to the millisecond, said in the summary, and none for a grid that follows nothing."""
    on_time = score(chart_text())
    assert late(on_time, "guitar") == (0.0, 0.0, 0.0, 0.0, 21) and "x1.0, notes +0.0 ms, fast" in on_time["summary"]
    for ms in (58, -30, 100, -100):
        d = score(chart_text(moved(GUITAR, ms), moved(BASS, ms), moved(DRUMS, ms)))
        for part, n in (("guitar", 21), ("bass", 10), ("drums", 18)):
            assert late(d, part) == (ms, ms, 0.0, 0.0, n)
        assert f"notes {ms:+.1f} ms | drums" in d["summary"]
    # 10 ms early and late in turn: on time as a whole, and 10 ms from it at every note
    d = score(chart_text(bass={t + 10 * (-1) ** k: f for k, (t, f) in enumerate(BASS.items())}))
    assert late(d, "bass")[:3] == (0.0, 0.0, 10.0)
    d = score(chart_text({t: (0,) for t in range(2160, 8000, 240)}))
    assert late(d, "guitar")[0] is None and "notes off by no one constant" in d["summary"]


@pytest.mark.parametrize("ms", [0, 30, 58, -58])
def test_the_constant_is_found_among_missing_wrong_and_loose_notes(ms):
    """400 made-up onsets, 15 % of them missing, 12 % as many added and each up to 15 ms off: the constant within
    1.5 ms, and the pairs are the true ones."""
    r = np.random.default_rng(5)
    ref = 2.0 + np.cumsum(r.choice([0.11, 0.125, 0.25, 0.375, 0.5], 400))
    kept = [i for i in range(400) if r.random() >= 0.15]
    cand = [(ref[i] + r.uniform(-0.015, 0.015) + ms / 1000, i) for i in kept]
    cand += [(ref[i] + 0.06 + ms / 1000, None) for i in r.choice(399, 48, replace=False)]
    times, true = zip(*sorted(cand, key=lambda x: x[0]))
    found = SC.constant_offset(ref, times)
    assert found * 1000 == pytest.approx(ms, abs=1.5)
    pairs = SC.pair(ref, np.array(times) - found)
    assert sum(true[j] == i for i, j in pairs) >= 0.99 * len(kept) and SC.constant_offset([], []) is None


def test_the_metronome_stands_beside_every_f1(score):
    """The guitar's onsets are 21, from 2.00 s to 7.55 s. 8ths: 23 lines (2.16 to 7.44 s), 6 of them within 50 ms of an
    onset of their own and 10 within 100 ms. 16ths: 47 lines (2.04 to 7.56 s), 16 and 18 (all but 4.50 s and 4 of the
    run's 12; all but 3 of the run's), the better of the two. The drums' 18, to 8.00 s: 16ths, 17 of 51 lines within
    50 ms; 8ths, 17 of 25 within 100 ms. The candidate has no say in it: its own beat lines are
    100 ms late here, its notes where they were."""
    d = score(chart_text({t - 40: (0,) for t in GUITAR}, moved(BASS, -100), moved(DRUMS, -100), sync=LONG[100]),
              "--windows", "3")
    beside = {part: {k: (*count(v), v["grid"], v["f1"]) for k, v in d["tracks"][f"{part}/expert"]["metronome"].items()}
              for part in ("guitar", "drums")}
    assert beside == {"guitar": {"onset_50ms": (16, 21, 47, "16ths", 0.4706), "onset_100ms": (18, 21, 47, "16ths", 0.5294)},
                      "drums": {"onset_50ms": (17, 18, 51, "16ths", 0.4928), "onset_100ms": (17, 18, 25, "8ths", 0.7907)}}
    assert "guitar/expert F1@50 0.524 (metronome 0.471) @100 1.000 (0.529)" in d["summary"]
    # the first of the windows (all are 1.0), 2.0 to 5.0 s: 6 onsets, 4 of them on 12 lines (8ths); 16ths give 12 of 30
    assert d["summary_windows"].startswith("lowest 3-s window F1@100: guitar/expert 1.000 at 0:02.0 (metronome 0.444)")


def without_run(**notes):
    return {**{t: f for t, f in GUITAR.items() if t not in RUN}, **{t: (0,) for t in notes["run"]}}


@pytest.mark.parametrize("name, run, moved_by, counts, peak, placed", [
    ("the run itself", RUN, 0, (12, 12, 1.0), 12, 1.0),
    ("the run 60 ms late with all the rest", RUN, 60, (12, 12, 1.0), 12, 1.0),
    ("every other note of it", list(RUN)[::2], 0, (12, 6, 0.5), 6, 0.6667),                  # 2 x 6 / 18
    # 23 notes, 40 ms apart: they are all there, and as many again: 2 x 12 / 35
    ("twice the notes", range(5000, 5881, 40), 0, (12, 23, 1.9167), 23, 0.6857),
    # as many notes, every one right for F1@50 and none within 25 ms
    ("its notes 35 ms early and late in turn", [t + 35 * (-1) ** k for k, t in enumerate(RUN)], 0, (12, 12, 1.0), 12, 0.0),
])
def test_a_fast_run_has_an_answer_for_how_many_and_one_for_where(score, name, run, moved_by, counts, peak, placed):
    d = score(chart_text(guitar=moved(without_run(run=run), moved_by)))
    t, f = d["tracks"]["guitar/expert"], d["tracks"]["guitar/expert"]["fast_runs"]
    assert (f["stretches"], f["seconds"]) == (1, 1.0)                       # 0.88 s and 62.5 ms at either end
    assert (f["notes"]["ref"], f["notes"]["cand"], f["notes"]["ratio_cand_ref"]) == counts
    assert f["peak_1s"] == {"ref": 12, "cand": peak} and f["placement_25ms"]["f1"] == placed
    if "in turn" in name:
        assert t["onset_50ms"]["f1"] == 1.0
    assert f"fast runs x{counts[2]} placed {placed:.3f} (evenly spread 0." in d["summary"]
    assert d["tracks"]["bass/expert"]["fast_runs"] is None


def test_evenly_spread_notes_are_the_null_for_where():
    """Ten notes 125 ms apart, 1.25 s of them: ten spread evenly keep one distance from them all, -62.5 to 62.5 ms, and
    25 ms or less for 2 in 5 starts. Seven notes, or a gap of 126 ms after five, make no fast run."""
    ten = [1.0 + 0.125 * k for k in range(10)]
    got = SC.fast_runs(ten, [t + 0.03 for t in ten])
    assert got["placement_25ms"] == {**SC.prf(0, 10, 10), "even": 0.4} and got["seconds"] == 1.25
    assert SC.fast_runs(ten, [])["placement_25ms"] == {**SC.prf(0, 10, 0), "even": 0.0}
    assert SC.fast_runs(ten[:7], ten) is None and SC.fast_runs(ten[:5] + [t + 0.001 for t in ten[5:]], ten) is None
    two = SC.fast_runs(ten + [t + 60 for t in ten], ten)                    # the second one missed
    assert (two["stretches"], two["notes"]) == (2, {"ref": 20, "cand": 10, "ratio_cand_ref": 0.5})


def test_a_disco_flip_is_read_as_heard_and_what_was_written_is_kept(score, tmp_path):
    """In the section a red is the hi-hat, and a yellow, tom or cymbal, the snare. After it, and in a section marked
    noflip, the notes stand as written."""
    text = chart_text(guitar=None, bass=None, drums={2000: "KS", 2500: "Y", 3000: "y", 3500: "b", 4500: "S", 5500: "Sy"})
    for first, event in (("2000 = N 0 0", "drums0d"), ("4500 =", "drums0"), ("5500 = N 1", "drums0dnoflip")):
        text = text.replace(f"  {first}", f"  {int(first[:4]) - 100} = E [mix_3_{event}]\n  {first}")
    d = SC.scan(str(folder(tmp_path / "x", text)))
    t, = d["tracks"]
    assert [(n["tick"], n["type"], n["flags"], n.get("rawType"), n.get("rawFlags")) for n in t["notes"]] == [
        (2000, "kick", [], None, None), (2000, "yellowDrum", ["cymbal"], "redDrum", ["tom", "disco"]),
        (2500, "redDrum", ["tom"], "yellowDrum", ["tom", "disco"]),
        (3000, "redDrum", ["tom"], "yellowDrum", ["cymbal", "disco"]), (3500, "blueDrum", ["cymbal"], None, None),
        (4500, "redDrum", ["tom"], None, None), (5500, "redDrum", ["tom", "discoNoflip"], None, None),
        (5500, "yellowDrum", ["cymbal", "discoNoflip"], None, None)]
    assert t["discoFlipped"] == SC.disco_flips(d) == 3


def test_the_flipped_notes_are_counted_and_printed(score):
    """The made-up song's section holds 6 hi-hats and 2 snares; its 2 kicks stand as they are."""
    d = score(chart_text(), ref="flipped")
    assert d["disco_flipped_notes"] == {"ref": 8, "cand": 0}
    assert "disco-flipped drum notes read as heard: 8 ref, 0 cand" in d["summary"]
    assert "disco" not in score(chart_text())["summary"]


@pytest.mark.parametrize("fault", PF.FAULTS, ids=[f.name for f in PF.FAULTS])
def test_every_kept_fault_can_still_be_planted(fault):
    """plant_faults.py finds its place in today's code: once, and not already so."""
    assert (PF.ROOT / fault.file).read_text(encoding="utf-8").count(fault.old) == 1 and fault.new != fault.old
