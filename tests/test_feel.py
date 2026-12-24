"""The fair test's measures (eval/scorer/feel.py): small charts worked by hand, a made-up song damaged in one way at a
time at three doses, the whole command through scan-chart, and the comparison's rule. Every chart is made up here."""
import json
import random

import numpy as np
import pytest

from eval import golden as G
from eval.scorer import feel as F
from eval.scorer import score as SC
from songcharter import audio as A

RES = 480           # ticks a beat; at 120 bpm a beat is 500 ms and a measure 2 s
FRET = {-1: "open", 0: "green", 1: "red", 2: "yellow", 3: "blue", 4: "orange"}
# K kick, D the second kick, S snare; Y B G toms; y b g cymbals (hi-hat, ride, crash)
PAD = {"K": ("kick", []), "D": ("kick", ["doubleKick"]), "S": ("redDrum", ["tom"]),
       "Y": ("yellowDrum", ["tom"]), "B": ("blueDrum", ["tom"]), "G": ("greenDrum", ["tom"]),
       "y": ("yellowDrum", ["cymbal"]), "b": ("blueDrum", ["cymbal"]), "g": ("greenDrum", ["cymbal"])}


def scan_of(part, events, bpm=120.0, numerator=4):
    """What score.py's scan() gives for a chart of one part. events: [(tick, frets or pads, ms late, extra flags)]."""
    notes = []
    for tick, what, *more in events:
        late, extra = (more + [0, []][len(more):])
        for x in what:
            kind, flags = PAD[x] if part == "drums" else (FRET[x], ["strum"])
            notes.append({"tick": tick, "ms": tick * 60000.0 / (bpm * RES) + late, "type": kind, "length": 0,
                          "msLength": 0, "flags": flags + extra})
    return {"resolution": RES, "tempos": [{"tick": 0, "msTime": 0.0, "beatsPerMinute": bpm}],
            "timeSignatures": [{"tick": 0, "numerator": numerator, "denominator": 4}], "drumType": 1,
            "tracks": [{"instrument": part, "difficulty": "expert", "notes": notes}]}


def score(part, ref, cand, **kw):
    return F.part_measures(scan_of(part, ref), cand if isinstance(cand, dict) else scan_of(part, cand), part, **kw)


def beats(*what):
    return [(480 * k, w) for k, w in enumerate(what) if w not in ((), "")]


# ------------------------------------------------------------------------------------------------ by hand

def test_pairs_are_the_nearest_one_to_one_within_50_ms_and_never_cross():
    assert F.pair([1.0], [0.96, 1.01]) == [(0, 1)]                 # the nearest, not the earliest
    assert F.pair([1.0, 1.03], [1.02]) == [(1, 0)]                 # one to one: the nearer human onset has it
    assert F.pair([1.0, 2.0], [1.05, 2.051]) == [(0, 0)]           # 50 ms is in, 51 ms is not
    # 0.000-0.001 is the nearest pair; 0.003 and -0.002 are 5 ms apart but would cross it
    assert F.pair([0.0, 0.003], [-0.002, 0.001]) == [(0, 1)]
    assert F.pair([1.0, 1.1, 1.2], [1.0, 1.1, 1.2]) == [(0, 0), (1, 1), (2, 2)]


def test_hand_agreement_by_hand():
    #        up    up     down    same      down to open   up
    ref = beats((0,), (1,), (2, 3), (0, 1), (0, 1), (-1,), (0,))
    # 6 transitions. The candidate: another fret but up (hit); up, but a single for the chord (miss); from there down to
    # a chord (hit); up where the human stays (miss); down to a single (hit); up to a chord for the single (miss).
    cand = beats((2,), (3,), (4,), (1, 2), (2, 3), (0,), (1, 2))
    h = score("guitar", ref, cand)["hand"]
    assert h == {"f1": 0.5, "hits": 3, "n_ref": 6, "n_cand": 6}
    # one more chord between the third and the fourth: that transition's partners are no longer neighbours, though the
    # extra chord moves as the human's does (2 hits), and the candidate has 7 transitions: 2 x 2 / (6 + 7)
    more = score("guitar", ref, sorted(cand + [(1200, (1, 2))]))["hand"]
    assert more == {"f1": 4 / 13, "hits": 2, "n_ref": 6, "n_cand": 7}
    # the fourth note left out: two human transitions have no partner (hits: the first and the down to a single)
    less = score("guitar", ref, cand[:3] + cand[4:])["hand"]
    assert less == {"f1": 4 / 11, "hits": 2, "n_ref": 6, "n_cand": 5}
    # a note long after the human's last one costs here, and not in F1@50, which score.py takes inside the human's span
    after = score("guitar", ref, cand + [(9600, (0,))])
    assert after["hand"]["n_cand"] == 7 and after["f1_50"] == 1.0 and after["n_cand_outside_ref"] == 1


def test_the_floor_is_the_candidates_times_with_one_fret_held():
    ref = beats((0,), (0,), (0,), (3,), (3, 4), (3, 4))   # same, same, up, up to a chord, same chord
    m = score("bass", ref, ref)
    assert m["hand"]["f1"] == 1.0 and m["floor"] == 2 * 2 / (5 + 5)


def test_pad_agreement_by_hand():
    ref = beats("Ky", "Sy", "Kb", "Y", "g")
    # Ky kept; the snare on a tom (1 of 2); the ride called a hi-hat (1 of 2); the tom called a cymbal; a crash missed;
    # one kick too many
    cand = beats("Ky", "Yy", "Ky", "y") + [(2160, "K")]
    assert score("drums", ref, cand)["pads"] == {"f1": 8 / 16, "hits": 4, "n_ref": 8, "n_cand": 8}


def test_a_double_kick_is_a_kick():
    assert score("drums", beats("K", "D", "KD"), beats("D", "K", "K"))["pads"] == {
        "f1": 1.0, "hits": 3, "n_ref": 3, "n_cand": 3}


def test_a_disco_flip_section_is_scored_as_heard():
    """There the human's red is the hi-hat and the yellow, tom or cymbal, the snare; elsewhere, and under
    'discoNoflip', the notes stand as written."""
    ref = [(0, "KS", 0, ["disco"]), (480, "Y", 0, ["disco"]), (960, "y", 0, ["disco"]), (1440, "S"), (1920, "Y"),
           (2400, "S", 0, ["discoNoflip"])]
    m = score("drums", ref, beats("Ky", "S", "S", "S", "Y", "S"))
    assert m["pads"] == {"f1": 1.0, "hits": 7, "n_ref": 7, "n_cand": 7} and m["cymbals"]["hihat"]["human"] == 1
    assert score("drums", ref, ref)["pads"]["f1"] == 1.0


def test_cymbals_kept_by_hand():
    ref = beats(*["y"] * 12, *["b"] * 10, *["g"] * 10)
    # hi-hats: 9 kept, 1 as a ride, 1 as a tom, 1 with a crash (the last two are not one cymbal to one)
    # rides: 5 kept, 5 as crashes; crashes: 9 kept, 1 as a tom, so only 9 are scored
    cand = beats(*["y"] * 9, "b", "Y", "yg", *["b"] * 5, *["g"] * 5, *["g"] * 9, "G")
    assert score("drums", ref, cand)["cymbals"] == {
        "hihat": {"kept": 0.9, "n": 10, "human": 12}, "ride": {"kept": 0.5, "n": 10, "human": 10},
        "crash": {"kept": None, "n": 9, "human": 10}}


def riff(*measures):
    """A measure for each letter: four quarter notes, the letter's own frets."""
    frets = {"a": (0, 1, 2, 3), "b": (3, 2, 1, 0), "c": (0, 0, 4, 4), "-": ()}
    return [(1920 * k + 480 * i, (f,)) for k, m in enumerate(measures) for i, f in enumerate(frets[m])]


def test_repeats_by_hand():
    # the human repeats in measures 1, 2 and 5; the candidate in 1, 4 and 5: 2 of 3 kept, one of its own
    r = score("guitar", riff(*"aaabcc"), riff(*"bbabbb"))["repeats"]
    assert r == {"kept": 2 / 3, "human": 3, "extra": 1}
    # silent measures repeat nothing, in either chart
    assert score("guitar", riff(*"aa--bb"), riff(*"aabbb"))["repeats"] == {"kept": 0.5, "human": 2, "extra": 2}
    # the same frets a sixteenth later in the measure are another measure
    late = [(t + (120 if 1920 <= t < 3840 else 0), f) for t, f in riff("a", "a")]
    assert score("guitar", riff("a", "a"), late)["repeats"]["kept"] == 0.0


def test_repeats_are_read_on_each_charts_own_measures():
    """The candidate's tempo map is at half speed: its measures hold two of the human's."""
    ref = riff(*"abababab")                             # no measure is the one before
    half = scan_of("guitar", [(t // 2, f) for t, f in ref], bpm=60.0)
    r = score("guitar", ref, half)["repeats"]
    assert r == {"kept": None, "human": 0, "extra": 3}  # its 4 measures are all alike


def test_the_lag_is_raw_but_for_the_lead_in():
    ref = beats(*[(k % 3,) for k in range(20)])
    # the notes 1500 ms on in the file (the audio says 1480), 1450 of it lead-in: they are 50 ms late
    cand = [(t, f, 1500) for t, f in ref]
    m = score("guitar", ref, cand, lag_ms=1480.0, pad_s=1.45)
    assert m["n_pairs"] == 20 and m["lag"]["median_ms"] == pytest.approx(50)
    assert m["lag"]["slope_ms_per_min"] == pytest.approx(0, abs=1e-6)
    # 2 ms later every second: 120 ms a minute (9.5 s: the median is 9.5)
    drift = [(t, f, 2 * t / 960) for t, f in ref]
    assert score("guitar", ref, drift)["lag"] == {"median_ms": pytest.approx(9.5),
                                                  "slope_ms_per_min": pytest.approx(120)}


def test_a_part_the_candidate_lacks_scores_0_and_one_the_human_lacks_is_not_scored():
    drums = scan_of("drums", beats("K", "S"))
    assert score("guitar", beats((0,), (1,)), drums) == {"missing": True, "f1_50": 0.0, "hand": {"f1": 0.0},
                                                         "floor": 0.0}
    assert F.part_measures(drums, drums, "bass") is None


# ------------------------------------------------------------------------------------------------ the damage test

DOSES = (0.15, 0.4, 0.8)


def made_up_guitar():
    r = random.Random(1)
    riffs = [[(240 * i, (r.randrange(5),) if r.random() < .8 else (r.randrange(2), 2 + r.randrange(3)))
              for i in range(8) if r.random() < .9] for _ in range(4)]
    return [(1920 * k + t, f) for k in range(40) for t, f in riffs[k // 5 % 4]]


def made_up_drums():
    bar = [(0, "Ky"), (240, "y"), (480, "Sy"), (720, "y"), (960, "Kb"), (1200, "b"), (1440, "Sb"), (1680, "Y")]
    return [(1920 * k + t, "Kg" if t == 0 and k % 3 == 0 else p) for k in range(40) for t, p in bar]


def damaged(ons, kind, dose):
    """A share of the chart damaged; a higher dose damages the same places and more."""
    r = random.Random(7)
    out = list(ons)
    order = r.sample(range(len(out)), len(out))
    some = order[:round(dose * len(out))]
    if kind == "frets shuffled":
        for i, j in zip(some, some[1:] + some[:1]):
            out[i] = (ons[i][0], ons[j][1])
    elif kind == "chords added":
        for i in some:
            if len(ons[i][1]) == 1:
                out[i] = (ons[i][0], (ons[i][1][0], (ons[i][1][0] + 1) % 5))
    elif kind == "notes added":
        out = sorted(out + [(ons[i][0] + 120, ons[i][1]) for i in some])
    elif kind == "pads swapped":
        out = [(t, p.translate(str.maketrans("KSY", "SKB")) if i in set(some) else p) for i, (t, p) in enumerate(ons)]
    elif kind == "rides called hi-hats":
        out = [(t, p.replace("b", "y") if i in set(some) else p) for i, (t, p) in enumerate(ons)]
    elif kind == "a note moved in some measures":
        for k in random.Random(7).sample(range(40), round(dose * 40)):
            i = next(i for i, (t, _) in enumerate(ons) if t // 1920 == k) + k % 5
            out[i] = (ons[i][0] + 60 + 20 * (k % 3), ons[i][1])
    elif kind == "all late":
        out = [(t, f, 50 * dose) for t, f in ons]
    return out


READ = {"f1_50": lambda m: m["f1_50"], "hand": lambda m: m["hand"]["f1"], "pads": lambda m: m["pads"]["f1"],
        "ride": lambda m: m["cymbals"]["ride"]["kept"], "crash": lambda m: m["cymbals"]["crash"]["kept"],
        "hihat": lambda m: m["cymbals"]["hihat"]["kept"], "repeats": lambda m: m["repeats"]["kept"],
        "on time": lambda m: 1 - abs(m["lag"]["median_ms"]) / 1000}


@pytest.mark.parametrize("part, kind, falls, stays", [
    ("guitar", "frets shuffled", ["hand"], ["f1_50", "on time"]),
    ("guitar", "chords added", ["hand"], ["f1_50", "on time"]),
    ("guitar", "notes added", ["hand", "f1_50"], ["on time"]),
    ("guitar", "a note moved in some measures", ["repeats"], ["on time"]),
    ("guitar", "all late", ["on time"], ["hand", "f1_50", "repeats"]),
    ("drums", "notes added", ["pads", "f1_50"], ["hihat", "ride", "crash", "on time"]),
    ("drums", "pads swapped", ["pads"], ["f1_50", "hihat", "ride", "crash", "on time"]),
    ("drums", "rides called hi-hats", ["ride", "pads"], ["f1_50", "hihat", "crash", "on time"]),
    ("drums", "a note moved in some measures", ["repeats"], ["hihat", "ride", "crash", "on time"]),
    ("drums", "all late", ["on time"], ["pads", "f1_50", "hihat", "ride", "crash", "repeats"]),
])
def test_each_measure_falls_with_its_own_damage_and_ignores_the_rest(part, kind, falls, stays):
    ons = made_up_guitar() if part == "guitar" else made_up_drums()
    runs = [score(part, ons, damaged(ons, kind, dose)) for dose in (0, *DOSES)]
    for name in falls:
        v = [READ[name](m) for m in runs]
        assert v[0] == 1.0 and v[0] > v[1] > v[2] > v[3], (name, v)
    for name in stays:
        v = [READ[name](m) for m in runs]
        assert v == pytest.approx([1.0] * 4, abs=1e-6), (name, v)


# ------------------------------------------------------------------------------------------------ the command

def chart_text(tracks):
    body = "".join("[%s]\n{\n%s}\n" % (name, "".join(f"  {t} = {e}\n" for t, e in sorted(events, key=lambda x: x[0])))
                   for name, events in tracks.items())
    return ("[Song]\n{\n  Resolution = 480\n}\n[SyncTrack]\n{\n  0 = TS 4\n  0 = B 120000\n}\n" + body)


def folder(path, text, y, audio="song.wav"):
    path.mkdir(parents=True)
    (path / "notes.chart").write_text(text)
    (path / "song.ini").write_text("[song]\nname = Made Up Song\nartist = Made Up Band\npro_drums = True\n")
    A.write_wav(np.stack([y, y]).astype(np.float32), path / audio)
    return path


@pytest.fixture
def scan_chart(monkeypatch):
    try:
        monkeypatch.setenv("SONGCHARTER_SCAN_CHART", str(G.scan_chart_script()))
        G.node()
    except G.Refused as e:
        pytest.skip(f"scan-chart is not here ({e})")


def test_the_command_reads_folders_disco_flips_and_the_lead_in(tmp_path, scan_chart, capsys):
    """Through scan-chart and the audio: the reference's disco section, songcharter's lead-in from report.json, a
    chart 20 ms late; F1@50 and the exact lanes are score.py's own."""
    noise = (0.2 * np.random.default_rng(3).standard_normal(24 * A.SAMPLE_RATE)).astype(np.float32)
    frets = [(960 + 480 * k, f"N {k % 5} 0") for k in range(40)]
    # a hat on every beat and a snare on every other one, written flipped from 960 to 10560: red is the hat there, and
    # the snare a yellow tom
    flip = lambda t: 960 <= t < 10560   # noqa: E731
    drums = [(960, "E [mix_3_drums0d]"), (10560, "E [mix_3_drums0]")]
    heard = []
    for k in range(40):
        t = 960 + 480 * k
        drums += [(t, "N 1 0")] if flip(t) else [(t, "N 2 0"), (t, "N 66 0")]
        heard += [(t, "N 2 0"), (t, "N 66 0")]
        if k % 2:
            drums.append((t + 240, "N 2 0" if flip(t) else "N 1 0"))
            heard.append((t + 240, "N 1 0"))
    ref = folder(tmp_path / "refs" / "x" / "ref", chart_text({"ExpertSingle": frets, "ExpertDrums": drums}), noise)
    A.write_wav(np.stack([noise, noise]), ref.parent / "input.wav")
    # a lead-in of 1.5 s = 1440 ticks; the notes 20 ms (19.2 ticks: 19) late, and a wrong fret in every tenth
    late = lambda ev, by: [(t + by, e) for t, e in ev]   # noqa: E731
    wrong = [(t, "N 7 0" if k % 10 == 9 else e) for k, (t, e) in enumerate(frets)]
    pad = np.zeros(int(1.5 * A.SAMPLE_RATE), np.float32)
    cand = folder(tmp_path / "cand", chart_text({"ExpertSingle": late(wrong, 1459), "ExpertDrums": late(heard, 1459)}),
                  np.concatenate([pad, noise]))
    (cand / "report.json").write_text(json.dumps({"lead_in": {"pad_seconds": 1.5}}))
    out = tmp_path / "out.json"
    F.main(["--ref", str(ref), "--cand", str(cand), "--json", str(out)])
    printed = capsys.readouterr().out.splitlines()
    d = json.loads(out.read_text())
    assert [x.split(":")[0] for x in printed] == ["x guitar", "x drums"] and list(d["parts"]) == ["guitar", "drums"]
    assert d["song"] == "x" and d["pad_seconds"] == 1.5 and d["offset_ms"] == pytest.approx(1500, abs=0.5)
    assert d["warnings"] == []
    for m in d["parts"].values():
        assert m["lag"]["median_ms"] == pytest.approx(19.8, abs=0.1)
    assert d["parts"]["drums"]["pads"] == {"f1": 1.0, "hits": 60, "n_ref": 60, "n_cand": 60}
    old = SC.main(["--ref", str(ref.parent), "--cand", str(cand), "--input", str(ref.parent / "input.wav"), "--out",
                   str(tmp_path / "old.json")])["tracks"]
    guitar = d["parts"]["guitar"]
    assert guitar["f1_50"] == old["guitar/expert"]["onset_50ms"]["f1"] == 1.0
    assert guitar["exact_lane"] == old["guitar/expert"]["exact_lane_agreement"]["value"] == 0.9
    # the reference against itself, and --part with --pad-seconds
    capsys.readouterr()
    F.main(["--ref", str(ref), "--cand", str(ref), "--part", "drums", "--pad-seconds", "0.25", "--json", str(out)])
    d = json.loads(out.read_text())
    assert list(d["parts"]) == ["drums"] and d["parts"]["drums"]["pads"]["f1"] == 1.0
    assert d["parts"]["drums"]["lag"]["median_ms"] == pytest.approx(-250, abs=0.5)
    F.main(["--ref", str(ref), "--cand", str(ref), "--part", "bass", "--json", str(out)])
    assert "the human has no Expert bass" in capsys.readouterr().out and json.loads(out.read_text())["parts"] == {}


# ------------------------------------------------------------------------------------------------ the comparison

def test_the_paired_t_interval_by_hand():
    # mean 0.2, sd 0.1, n 3: 4.302653 x 0.1 / sqrt(3) = 0.248414
    assert F.interval([0.1, 0.2, 0.3]) == pytest.approx((0.2 - 0.248414, 0.2 + 0.248414), abs=1e-5)
    assert F.interval([0.1]) is None and F.bootstrap([0.1]) is None
    lo, hi = F.bootstrap([0.0, 1.0] * 50)
    assert 0.38 < lo < 0.42 and 0.58 < hi < 0.62 and F.bootstrap([0.0, 1.0] * 50) == (lo, hi)


UP, DOWN, AROUND = [0.10, 0.12, 0.08, 0.11], [-0.10, -0.12, -0.08, -0.11], [0.2, -0.2, 0.1, -0.1]
TIE_UP = [0.01, 0.0, 0.01, 0.0]                      # mean 0.005, interval -0.004 to 0.014
TIE_DOWN = [-0.01, 0.0, -0.01, 0.002]                # mean -0.0045, interval -0.015 to 0.006


@pytest.mark.parametrize("part, d, word, broken", [
    ("guitar", {"hand": UP, "f1_50": [-0.02] * 4}, "ADOPT F3", []),                  # not below -0.02
    ("guitar", {"hand": UP, "f1_50": [-0.021] * 4}, "CANNOT TELL", ["f1_50"]),
    ("guitar", {"hand": TIE_UP, "f1_50": UP}, "CANNOT TELL", []),                    # guitar has to win
    ("guitar", {"hand": DOWN, "f1_50": UP}, "KEEP SC", []),
    ("guitar", {"hand": AROUND, "f1_50": UP}, "CANNOT TELL", []),
    ("bass", {"f1_50": TIE_UP, "hand": UP}, "ADOPT F3", []),                         # bass may tie upward
    ("bass", {"f1_50": TIE_DOWN, "hand": UP}, "CANNOT TELL", []),
    ("bass", {"f1_50": [0.2, -0.05, 0.1, 0.0], "hand": UP}, "CANNOT TELL", []),      # the lower end is under -0.02
    ("bass", {"f1_50": UP, "hand": [-0.03] * 4}, "CANNOT TELL", ["hand"]),
    ("bass", {"f1_50": DOWN, "hand": UP}, "KEEP SC", []),
    ("drums", {"pads": TIE_UP, "f1_50": UP, "ride kept": [-0.05], "crash kept": []}, "ADOPT F3", []),
    ("drums", {"pads": UP, "f1_50": UP, "ride kept": UP, "crash kept": [-0.2, 0.05]},
     "CANNOT TELL: hits yes, cymbal names no", ["crash kept"]),
    ("drums", {"pads": UP, "f1_50": DOWN, "ride kept": DOWN, "crash kept": UP}, "CANNOT TELL", ["f1_50", "ride kept"]),
    ("drums", {"pads": DOWN, "f1_50": UP, "ride kept": DOWN, "crash kept": UP}, "KEEP SC", ["ride kept"]),
    ("drums", {"pads": [0.3], "f1_50": [0.3]}, "CANNOT TELL", []),                   # one song has no interval
])
def test_the_rule_part_by_part(part, d, word, broken):
    assert F.verdict(part, d) == (word, broken)


def saved(path, song, hand, f1=0.9, lane=0.4, part="guitar", warnings=()):
    m = {"missing": False, "f1_50": f1, "exact_lane": lane, "hand": {"f1": hand}, "floor": 0.1,
         "repeats": {"kept": None, "human": 0, "extra": 1}, "lag": {"median_ms": 1.0, "slope_ms_per_min": 0.0}}
    path.write_text(json.dumps({"song": song, "warnings": list(warnings), "parts": {part: m}}))
    return str(path)


def test_compare_averages_the_seeds_and_reads_the_verdict_with_and_without_flagged_songs(tmp_path, capsys):
    sc = [saved(tmp_path / f"sc{k}", f"f0{k}", 0.5) for k in range(1, 6)]
    # f01 to f03 win by 0.1, 0.12 and 0.08 (the seeds' means); f04, whose lanes agree by 0.62 on average, and f05 (on
    # its bass) are flagged and lose
    f3 = [saved(tmp_path / f"f3{k}{s}", f"f0{k}", h + s * 0.02, lane=lane + s * 0.04)
          for k, h, lane in ((1, 0.59, 0.4), (2, 0.61, 0.4), (3, 0.57, 0.57), (4, 0.3, 0.6), (5, 0.3, 0.3))
          for s in (0, 1)]
    f3.append(saved(tmp_path / "bass5", "f05", 0.5, lane=0.7, part="bass", warnings=["weak audio alignment"]))
    F.main(["compare", "--sc", *sc, "--f3", *f3])
    out = capsys.readouterr().out
    assert "exact lane above 0.60 on guitar or bass): f04, f05\n" in out
    assert "warning, F3: f05: weak audio alignment" in out
    assert "runs a song: SC 1, F3 2\n" in out and "## guitar, 5 of 5 songs" in out
    assert "| f01 | 0.900 / 0.900 (0.900 0.900) | 0.500 / 0.600 (0.590 0.610) |" in out and "| f04 (flagged) |" in out
    assert "guitar, all songs: CANNOT TELL. Broken guards: none\n" in out
    assert "guitar, without flagged songs: ADOPT F3. Broken guards: none\n" in out
    assert ("\nguitar: **CANNOT TELL: the two readings differ "
            "(all songs: CANNOT TELL; without flagged songs: ADOPT F3)**") in out
    assert "- hand (decides), F3 minus SC: mean +0.1000, 3 songs, 95 % t [+0.0503, +0.1497]" in out
    assert "guitar: **NO VERDICT" not in out and "bass: **NO VERDICT**, charts missing: SC f05 (0 of 1 runs)" in out


@pytest.mark.parametrize("f3, flag, both, one", [
    # f1 to f4 clean, f5 and f6 flagged: the clean ones cannot tell, the flagged ones alone would decide
    ([0.52, 0.49, 0.53, 0.47, 0.9, 0.9], (5, 6), "CANNOT TELL", "CANNOT TELL"),
    ([0.62, 0.58, 0.64, 0.49, 0.6, 0.61], (1, 2, 3), "ADOPT F3", "CANNOT TELL"),
    ([0.38, 0.42, 0.36, 0.51, 0.4, 0.39], (1, 2, 3), "KEEP SC", "CANNOT TELL"),
    ([0.62, 0.58, 0.64, 0.61, 0.6, 0.61], (1, 2, 3), "ADOPT F3", "ADOPT F3"),
    ([0.38, 0.42, 0.36, 0.41, 0.4, 0.39], (1, 2, 3), "KEEP SC", "KEEP SC"),
])
def test_a_verdict_stands_only_with_and_without_the_flagged_songs(tmp_path, capsys, f3, flag, both, one):
    songs = range(1, 7)
    sc = [saved(tmp_path / f"sc{k}", f"f{k}", 0.5) for k in songs]
    new = [saved(tmp_path / f"f3{k}", f"f{k}", h, lane=0.7 if k in flag else 0.4) for k, h in zip(songs, f3)]
    F.main(["compare", "--sc", *sc, "--f3", *new])
    out = capsys.readouterr().out
    assert f"guitar, all songs: {both}." in out and f"guitar, without flagged songs: {one}." in out
    last = out.rstrip().splitlines()[-1]
    assert last == (f"guitar: **{both}**" if both == one else "guitar: **CANNOT TELL: the two readings differ "
                    f"(all songs: {both}; without flagged songs: {one})**")


def lacking(path, song, part="guitar"):
    """A chart without the part, as the measure command writes it."""
    m = {"missing": True, "f1_50": 0.0, "hand": {"f1": 0.0}, "floor": 0.0}
    path.write_text(json.dumps({"song": song, "warnings": [], "parts": {part: m}}))
    return str(path)


@pytest.mark.parametrize("arm, seeds, how", [
    ("SC", (0,), "part"), ("SC", (0,), "file"), ("F3", (0,), "part"), ("F3", (1,), "part"), ("F3", (1,), "file"),
    ("F3", (0, 1), "part"), ("F3", (0, 1), "file"), ("both", (0, 1), "file")])
def test_a_missing_chart_gives_its_part_no_verdict_until_it_is_named_out(tmp_path, capsys, arm, seeds, how):
    """The part is missing in the chart, or the chart was never made and has no file; in one seed or in both. Without
    it every reading would be ADOPT."""
    def made(which, k, seed, hand):
        path = tmp_path / f"{which}{k}{seed}"
        if k == 2 and arm in (which, "both") and seed in seeds:
            return [] if how == "file" else [lacking(path, "f2")]
        return [saved(path, f"f{k}", hand)]
    sc = sum((made("SC", k, 0, 0.3) for k in (1, 2, 3, 4)), [])
    f3 = sum((made("F3", k, s, 0.5) for k in (1, 2, 3, 4) for s in (0, 1)), [])
    sc += [saved(tmp_path / f"bs{k}", f"f{k}", 0.3, f1=0.7, part="bass") for k in (1, 2, 3)]
    f3 += [saved(tmp_path / f"bf{k}{s}", f"f{k}", 0.5, part="bass") for k in (1, 2, 3) for s in (0, 1)]
    want = tmp_path / "set.json"
    want.write_text(json.dumps({"labels": {
        **{f"f{k}": {"parts": ["guitar", "bass"] if k < 4 else ["guitar"]} for k in (1, 2, 3, 4)},
        "f9": {"parts": ["guitar"], "spare": True}}}))
    F.main(["compare", "--set", str(want), "--sc", *sc, "--f3", *f3])
    out = capsys.readouterr().out
    named = (["SC f2 (0 of 1 runs)"] if arm != "F3" else []) + (
        [f"F3 f2 ({2 - len(seeds)} of 2 runs)"] if arm != "SC" else [])
    assert f"\nguitar: **NO VERDICT**, charts missing: {', '.join(named)}\n" in out
    assert out.count("guitar: **") == 1 and "guitar, all songs" not in out      # and nothing after it
    assert "## guitar, 3 of 4 songs" in out and "| f2 | 0.900 / 0.900" not in out.split("## bass")[0]
    assert "\nbass: **ADOPT F3**\n" in out                                      # the next part still has its own
    F.main(["compare", "--set", str(want), "--sc", *sc, "--f3", *f3, "--out", "f2/guitar"])
    out = capsys.readouterr().out
    assert "1 left out, an engine crashed on it twice: f2\n" in out and "\nguitar: **ADOPT F3**\n" in out
    assert "mean +0.2000, 3 songs" in out


def test_the_set_says_which_songs_count(tmp_path, capsys):
    sc = [saved(tmp_path / f"sc{k}", f"f{k}", 0.3) for k in (1, 2, 3, 4)]
    f3 = [saved(tmp_path / f"f3{k}", f"f{k}", 0.5) for k in (1, 2, 3, 4)]
    want = tmp_path / "set.json"
    want.write_text(json.dumps({"labels": {f"f{k}": {"parts": ["guitar"]} for k in (1, 2, 3)}}))
    F.main(["compare", "--set", str(want), "--sc", *sc, "--f3", *f3, "--out", "f7/bass"])
    out = capsys.readouterr().out
    assert "warning: f4 guitar is not in the set and is left out" in out and "| f4 |" not in out
    assert "warning: --out f7/bass names nothing here" in out and "\nguitar: **ADOPT F3**\n" in out
    with pytest.raises(SystemExit):
        F.main(["compare", "--sc", *sc, "--f3", *f3, "--out", "f7"])


def test_a_song_is_flagged_by_the_seeds_that_have_the_part(tmp_path, capsys):
    sc = [saved(tmp_path / f"sc{k}", f"f{k}", 0.3) for k in (1, 2, 3)]
    f3 = [saved(tmp_path / f"f3{k}{s}", f"f{k}", 0.5, lane=0.9 if k == 1 else 0.6) for k in (1, 2, 3) for s in (0, 1)]
    lacking(tmp_path / "f311", "f1")
    F.main(["compare", "--sc", *sc, "--f3", *f3])
    assert "exact lane above 0.60 on guitar or bass): f1\n" in capsys.readouterr().out     # and 0.60 itself is not


def test_an_unmarked_human_drum_chart_leaves_the_drums(tmp_path, capsys):
    ref = scan_of("drums", made_up_drums())
    assert F.part_measures(ref, ref, "drums")["marked"] is True
    assert F.part_measures({**ref, "drumType": 0}, ref, "drums")["marked"] is False

    def drums(name, song, marked, pads):
        m = {"missing": False, "marked": marked, "f1_50": 0.9, "pads": {"f1": pads},
             "repeats": {"kept": None, "human": 0, "extra": 0},
             "cymbals": {k: {"kept": 0.9} for k in ("hihat", "ride", "crash")},
             "lag": {"median_ms": 0.0, "slope_ms_per_min": 0.0}}
        (tmp_path / name).write_text(json.dumps({"song": song, "warnings": [], "parts": {"drums": m}}))
        return str(tmp_path / name)
    sc = [drums(f"sc{k}", f"f{k}", k != 2, 0.5) for k in (1, 2, 3, 4)]
    f3 = [drums(f"f3{k}", f"f{k}", k != 2, 0.0 if k == 2 else 0.6) for k in (1, 2, 3, 4)]
    F.main(["compare", "--sc", *sc, "--f3", *f3])
    out = capsys.readouterr().out
    assert "1 left out, the human marks no cymbals: f2\n" in out and "\ndrums: **ADOPT F3**\n" in out


def test_a_cymbal_counts_only_where_every_run_of_both_arms_has_it(tmp_path, capsys):
    def drums(name, song, crash, ride):
        m = {"missing": False, "f1_50": 0.9, "pads": {"f1": 0.9}, "repeats": {"kept": None, "human": 0, "extra": 0},
             "cymbals": {"hihat": {"kept": 1.0}, "ride": {"kept": ride}, "crash": {"kept": crash}},
             "lag": {"median_ms": 0.0, "slope_ms_per_min": 0.0}}
        (tmp_path / name).write_text(json.dumps({"song": song, "warnings": [], "parts": {"drums": m}}))
        return str(tmp_path / name)
    sc = [drums(f"sc{k}", f"f0{k}", 0.5, None) for k in (1, 2, 3)]
    # f03's second seed has too few crashes: the song's 0.0 in the first must not break the guard
    f3 = [drums(f"f3{k}{s}", f"f0{k}", c, 0.1) for k, s, c in
          ((1, 0, 0.5), (1, 1, 0.5), (2, 0, 0.5), (2, 1, 0.5), (3, 0, 0.0), (3, 1, None))]
    F.main(["compare", "--sc", *sc, "--f3", *f3])
    out = capsys.readouterr().out
    assert "- crash kept (guard, not below -0.05), F3 minus SC: mean +0.0000, 2 songs" in out
    assert "drums, all songs: CANNOT TELL. Broken guards: none. Not measured: ride kept\n" in out
    assert "\ndrums: **CANNOT TELL** (not measured: ride kept)\n" in out
