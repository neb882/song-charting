#!/usr/bin/env python3
"""The fair test's measures: what onset F1 cannot see (it gives 1.000 to a human chart whose frets are shuffled).

usage:
  python feel.py --ref <refs/ID/ref> --cand <chart folder> [--part guitar|bass|drums] [--pad-seconds X] --json OUT
  python feel.py compare --sc JSON... --f3 JSON... [--set SET.json] [--out <song>/<part>...]

Expert only. Both charts are read, and the candidate's audio is aligned with <refs/ID>/input.wav, by score.py's own
functions. Without --part, every part the reference has is measured. A part the candidate lacks scores 0: give --part
for a folder that holds one part.

The pairing under every measure but F1@50: the audio's offset removed, then onsets one to one, nearest first, within
50 ms, no pair crossing another in time.
  f1_50       score.py's onset F1 at 50 ms, its own matching; exact_lane is its exact_lane_agreement
  hand        guitar, bass. A transition is two neighbouring onsets of one chart. The human's is hit when both onsets
              are paired, the partners are neighbours too, the second onset is a single or a chord in both and the mean
              fret (open = -1) goes the same way in both. F1 = 2 x hits / (human + candidate transitions).
              floor: the same for the candidate's times with one fret held
  pads        drums. F1 over single hits: the paired onset holds the same pad with the same cymbal flag, both charts as
              heard (heard())
  cymbals     drums. Of the human's hi-hat (yellow), ride (blue) and crash (green) hits paired one cymbal to one, the
              share on the same cymbal; none for a chart with under 10 such pairs of that cymbal
  repeats     of the human's measures that are exactly the one before (eval/m8/lanes-drums/measure.py's definition: each
              chart on its own measure lines, a 1/48 grid), the share where the candidate's measure at that time repeats
              too; extra: the candidate's repeats where the human makes none
  lag         candidate minus human in ms, before the offset is removed but without the lead-in songcharter puts in
              front (report.json's lead_in.pad_seconds, or --pad-seconds): the median, and the slope in ms a minute

compare takes both arms' files for all songs; several files of one song and part in an arm are its seeds and are
averaged; a measure one of them lacks is not compared on that song. It prints the tables and, part by part, the verdict
by RULE and GUARDS over all songs and again without the songs flagged as contaminated (F3's exact_lane above 0.60 on
guitar or bass): the last line, in bold, stands only where the two agree.
  No verdict on a part while a chart of it is missing: a song only one arm has, a run fewer than the arm's others, a
  part the chart lacks, and with --set ({"labels": {song: {"parts": [...]}}}, what the human charted) a song neither
  arm has. --out names a song whose engine crashed twice on a part: it leaves both arms there, and the report says so.
  A human drum chart that marks no cymbals leaves the drums, named: every right cymbal would count as wrong.
"""
import argparse
import bisect
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import score as S  # noqa: E402

TOL = 0.050
GRID = 48
CYMBALS = {'hihat': 2, 'ride': 3, 'crash': 4}
MIN_CYMBALS = 10
FLAG_LANE = 0.60
EPS = 1e-9


# ------------------------------------------------------------------------------------------------- pairing
def pair(rt, ct, tol=TOL):
    """[(i, j)] in time order: one to one, the nearest first, within tol, no pair crossing one already made."""
    near = []
    for i, t in enumerate(rt):
        for j in range(bisect.bisect_left(ct, t - tol - EPS), bisect.bisect_right(ct, t + tol + EPS)):
            near.append((round(abs(ct[j] - t), 7), i, j))
    pairs = []
    for _, i, j in sorted(near):
        k = bisect.bisect_left(pairs, (i, -1))
        if (k == 0 or pairs[k - 1][1] < j) and (k == len(pairs) or (pairs[k][0] > i and pairs[k][1] > j)):
            pairs.insert(k, (i, j))
    return pairs


# ------------------------------------------------------------------------------------------------- the measures
def f1(hits, n_ref, n_cand):
    return 2 * hits / (n_ref + n_cand) if n_ref + n_cand else None


def is_chord(o):
    return len(set(o['lanes'])) > 1


def moves(a, b):
    return int(np.sign(np.mean(sorted(set(b['lanes']))) - np.mean(sorted(set(a['lanes'])))))


def hand(ro, co, pairs):
    to = dict(pairs)
    hits = 0
    for i in range(len(ro) - 1):
        j = to.get(i)
        if j is None or to.get(i + 1) != j + 1:
            continue
        hits += is_chord(ro[i + 1]) == is_chord(co[j + 1]) and moves(ro[i], ro[i + 1]) == moves(co[j], co[j + 1])
    n_ref, n_cand = max(0, len(ro) - 1), max(0, len(co) - 1)
    return {'f1': f1(hits, n_ref, n_cand), 'hits': hits, 'n_ref': n_ref, 'n_cand': n_cand}


def one_fret(co):
    return [{**o, 'lanes': [0]} for o in co]


def heard(notes):
    """Drum notes with the disco-flip sections as heard. scan-chart flags red and yellow notes there 'disco': the red is
    the hi-hat and the yellow, tom or cymbal, is the snare. 'discoNoflip' notes are already as heard."""
    out = []
    for n in notes:
        if 'disco' in n['flags'] and n['type'] in ('redDrum', 'yellowDrum'):
            red = n['type'] == 'redDrum'
            n = {**n, 'type': 'yellowDrum' if red else 'redDrum', 'flags': ['cymbal'] if red else []}
        out.append(n)
    return out


def pads(ro, co, pairs):
    hits = sum(len(set(ro[i]['pads']) & set(co[j]['pads'])) for i, j in pairs)
    n_ref, n_cand = (sum(len(set(o['pads'])) for o in ons) for ons in (ro, co))
    return {'f1': f1(hits, n_ref, n_cand), 'hits': hits, 'n_ref': n_ref, 'n_cand': n_cand}


def cymbals(ro, co, pairs):
    def of(o):
        return sorted({lane for lane, cymbal in o['pads'] if cymbal})
    out = {}
    for name, lane in CYMBALS.items():
        human = sum(lane in of(o) for o in ro)
        got = [of(co[j])[0] == lane for i, j in pairs if of(ro[i]) == [lane] and len(of(co[j])) == 1]
        out[name] = {'kept': sum(got) / len(got) if len(got) >= MIN_CYMBALS else None, 'n': len(got), 'human': human}
    return out


def measures(sc, notes, part, shift_ms):
    """[(start s, middle s, pattern)] a measure of the chart's own time signatures, to its last note's; a pattern is the
    set of (lane, cymbal, slot of GRID)."""
    res = sc['resolution']
    tempos = sorted(sc['tempos'], key=lambda x: x['tick'])
    ticks = [x['tick'] for x in tempos]

    def secs(tick):
        tp = tempos[max(bisect.bisect_right(ticks, tick) - 1, 0)]
        return (tp['msTime'] + (tick - tp['tick']) * 60000.0 / (tp['beatsPerMinute'] * res) + shift_ms) / 1000.0
    last = max(n['tick'] for n in notes)
    sigs = sorted(sc.get('timeSignatures') or [], key=lambda x: x['tick']) or [
        {'tick': 0, 'numerator': 4, 'denominator': 4}]
    lines = []
    for k, ts in enumerate(sigs):
        step = ts['numerator'] * res * 4.0 / ts['denominator']
        stop = sigs[k + 1]['tick'] if k + 1 < len(sigs) else None
        tick = float(ts['tick'])
        while tick <= last and (stop is None or tick < stop):
            lines.append((tick, step if stop is None else min(step, stop - tick)))
            tick += step
    starts = [tick for tick, _ in lines]
    pats = [set() for _ in lines]
    lane_of = S.DRUM_LANE if part == 'drums' else S.GUITAR_LANE
    for n in notes:
        k = bisect.bisect_right(starts, n['tick']) - 1
        if n['type'] not in lane_of or k < 0:
            continue
        slot = int(round((n['tick'] - lines[k][0]) / lines[k][1] * GRID))
        if slot >= GRID and k + 1 < len(lines):
            k, slot = k + 1, 0
        pats[k].add((lane_of[n['type']], 'cymbal' in n['flags'], slot))
    return [(secs(t), secs(t + ln / 2), frozenset(p)) for (t, ln), p in zip(lines, pats)]


def repeats(rm, cm):
    def is_repeat(ms, k):
        return bool(ms[k][2]) and ms[k][2] == ms[k - 1][2]

    def at(ms, t):
        """Does the measure of ms at time t repeat? None before its second measure, no after its last."""
        k = bisect.bisect_right([m[0] for m in ms], t) - 1
        if k < 1:
            return None
        end = ms[-1][0] + 2 * (ms[-1][1] - ms[-1][0])
        return t < end and is_repeat(ms, k)
    there = [at(cm, rm[k][1]) for k in range(1, len(rm)) if is_repeat(rm, k)]
    there = [x for x in there if x is not None]
    extra = sum(not at(rm, cm[k][1]) for k in range(1, len(cm)) if is_repeat(cm, k))
    return {'kept': sum(there) / len(there) if there else None, 'human': len(there), 'extra': extra}


def lag(rt, ct, pairs, raw_ms):
    """raw_ms: what the offset's removal took off the candidate's times, less its lead-in."""
    if not pairs:
        return {'median_ms': None, 'slope_ms_per_min': None}
    err = np.array([(ct[j] - rt[i]) * 1000 + raw_ms for i, j in pairs])
    at = np.array([rt[i] / 60 for i, _ in pairs])
    return {'median_ms': float(np.median(err)),
            'slope_ms_per_min': float(np.polyfit(at, err, 1)[0]) if at[-1] > at[0] else None}


def part_measures(rsc, csc, part, lag_ms=0.0, pad_s=0.0):
    """Every measure of one Expert part of two scans (score.py's scan()); None when the human has not charted it."""
    key = (part, 'expert')
    rtr, ctr = S.tracks_by_key(rsc), S.tracks_by_key(csc)
    if key not in rtr:
        return None
    if key not in ctr:
        zero = {'missing': True, 'f1_50': 0.0}
        return {**zero, 'pads': {'f1': 0.0}} if part == 'drums' else {**zero, 'hand': {'f1': 0.0}, 'floor': 0.0}
    rs, cs = S.chart_delay_ms(rsc)[0], S.chart_delay_ms(csc)[0] - lag_ms
    # F1@50 as score.py's main() makes it: over the span of every part of the reference
    notes = [n for t in rtr.values() for n in t]
    span = ((min(n['ms'] for n in notes) + rs) / 1000.0,
            (max(n['ms'] + (n.get('msLength') or 0) for n in notes) + rs) / 1000.0)
    ro, co = S.onsets(rtr[key], rs, part), S.onsets(ctr[key], cs, part)
    inside = [o for o in co if span[0] - S.SPAN_MARGIN <= o['t'] <= span[1] + S.SPAN_MARGIN]
    marked = rsc.get('drumType') == 1
    old = S.track_metrics(ro, inside, part, span, marked, csc.get('drumType') == 1)
    out = {'missing': False, 'f1_50': old['onset_50ms']['f1'], 'n_ref': len(ro), 'n_cand': len(co),
           'n_cand_outside_ref': len(co) - len(inside)}
    rn, cn = rtr[key], ctr[key]
    if part == 'drums':
        rn, cn = heard(rn), heard(cn)
        ro, co = S.onsets(rn, rs, part), S.onsets(cn, cs, part)
    rt, ct = [o['t'] for o in ro], [o['t'] for o in co]
    pairs = pair(rt, ct)
    out['n_pairs'] = len(pairs)
    if part == 'drums':
        out['marked'] = marked
        out['pads'], out['cymbals'] = pads(ro, co, pairs), cymbals(ro, co, pairs)
    else:
        out['exact_lane'] = old['exact_lane_agreement']['value']
        out['hand'], out['floor'] = hand(ro, co, pairs), hand(ro, one_fret(co), pairs)['f1']
    out['repeats'] = repeats(measures(rsc, rn, part, rs), measures(csc, cn, part, cs))
    out['lag'] = lag(rt, ct, pairs, lag_ms - 1000 * pad_s)
    return out


# ------------------------------------------------------------------------------------------------- one chart
def audio_lag(ref_wav, cand, warns):
    """score.py's one constant offset in ms, or None with a warning."""
    x = S.try_decode(ref_wav, warns) if os.path.isfile(ref_wav) else None
    c = S.load_mix(cand, S.audio_files(cand), warns)
    if x is None or c is None or len(c) < 5 * S.SR or np.sqrt(np.mean(c ** 2)) < 1e-5:
        warns.append('no audio to align: the lead-in alone is taken off')
        return None
    r = S.align(x, c)
    if r['windows_peak_ge_0.3'] < 3 or r['lag_mad_ms'] > 2.0:
        warns.append('weak audio alignment: %d/%d windows, MAD %.1f ms'
                     % (r['windows_peak_ge_0.3'], len(r['windows']), r['lag_mad_ms']))
    return r['lag_ms']


def shown(v, fmt='%.3f'):
    return '-' if v is None else fmt % v


def line(part, m):
    if m is None:
        return '%s: the human has no Expert %s' % (part, part)
    if m['missing']:
        return '%s: MISSING in the candidate, scored 0' % part
    bits = ['F1@50 %.3f' % m['f1_50']]
    if part == 'drums':
        bits.append('pads %s' % shown(m['pads']['f1']))
        bits += ['%s kept %s (%d)' % (k, shown(v['kept'], '%.2f'), v['n']) for k, v in m['cymbals'].items()]
    else:
        bits.append('hand %s (floor %s)' % (shown(m['hand']['f1']), shown(m['floor'])))
        bits.append('exact lane %s' % shown(m['exact_lane']))
    r = m['repeats']
    bits.append('repeats kept %s of %d, extra %d' % (shown(r['kept'], '%.2f'), r['human'], r['extra']))
    bits.append('lag %s ms, %s ms/min' % (shown(m['lag']['median_ms'], '%+.1f'),
                                         shown(m['lag']['slope_ms_per_min'], '%+.2f')))
    return '%s: %s' % (part, ' | '.join(bits))


def measure_main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ref', required=True, help="the reference chart's folder, <refs/ID>/ref, beside input.wav")
    ap.add_argument('--cand', required=True, help='the chart folder to measure')
    ap.add_argument('--part', choices=S.INSTRUMENTS)
    ap.add_argument('--pad-seconds', type=float, help="the lead-in, when the folder's report.json does not say it")
    ap.add_argument('--json', required=True, metavar='OUT')
    a = ap.parse_args(argv)
    ref = os.path.abspath(a.ref)
    cand, warns = S.find_chart_folder(os.path.abspath(a.cand))
    pad_s = a.pad_seconds
    report = os.path.join(cand, 'report.json')
    if pad_s is None and os.path.isfile(report):
        with open(report, encoding='utf-8') as f:
            pad_s = (json.load(f).get('lead_in') or {}).get('pad_seconds')
    pad_s = pad_s or 0.0
    rsc, csc = S.scan(ref), S.scan(cand)
    if csc.get('parseError'):
        warns.append('the candidate chart failed to parse')
    lag_ms = audio_lag(os.path.join(os.path.dirname(ref), 'input.wav'), cand, warns)
    if lag_ms is None:
        lag_ms = 1000 * pad_s
    out = {'song': os.path.basename(os.path.dirname(ref)), 'offset_ms': lag_ms, 'pad_seconds': pad_s,
           'warnings': warns, 'parts': {}}
    for part in [a.part] if a.part else S.INSTRUMENTS:
        m = part_measures(rsc, csc, part, lag_ms, pad_s)
        if m:
            out['parts'][part] = m
            if not m.get('marked', True):
                warns.append("the human's drums mark no cymbals: pads and cymbals mean nothing here")
        if m or a.part:
            print('%s %s' % (out['song'], line(part, m)))
    for w in warns:
        print('%s warning: %s' % (out['song'], w))
    with open(a.json, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=1)


# ------------------------------------------------------------------------------------------------- compare
# part -> (the deciding measure, the mean d must be above, its interval's lower end must be above)
RULE = {'guitar': ('hand', None, 0.0), 'bass': ('f1_50', 0.0, -0.02), 'drums': ('pads', 0.0, -0.02)}
# part -> {measure: the mean d must not be below}
GUARDS = {'guitar': {'f1_50': -0.02}, 'bass': {'hand': -0.02},
          'drums': {'f1_50': -0.02, 'crash kept': -0.05, 'ride kept': -0.05}}
READ = {'f1_50': lambda m: m['f1_50'], 'hand': lambda m: m['hand']['f1'], 'pads': lambda m: m['pads']['f1'],
        'floor': lambda m: m['floor'], 'exact lane': lambda m: m['exact_lane'],
        'hihat kept': lambda m: m['cymbals']['hihat']['kept'], 'ride kept': lambda m: m['cymbals']['ride']['kept'],
        'crash kept': lambda m: m['cymbals']['crash']['kept'], 'repeats kept': lambda m: m['repeats']['kept'],
        'extra repeats': lambda m: m['repeats']['extra'], 'lag ms': lambda m: m['lag']['median_ms'],
        'slope ms/min': lambda m: m['lag']['slope_ms_per_min']}
STRINGS = ('f1_50', 'hand', 'floor', 'exact lane', 'repeats kept', 'extra repeats', 'lag ms', 'slope ms/min')
COLUMNS = {'guitar': STRINGS, 'bass': STRINGS,
           'drums': ('f1_50', 'pads', 'hihat kept', 'ride kept', 'crash kept', 'repeats kept', 'extra repeats',
                     'lag ms', 'slope ms/min')}


def interval(d):
    """The paired t's 95 % interval of the mean of d, or None under two songs."""
    if len(d) < 2:
        return None
    from scipy import stats
    half = float(stats.t.ppf(0.975, len(d) - 1)) * float(np.std(d, ddof=1)) / len(d) ** 0.5
    return float(np.mean(d)) - half, float(np.mean(d)) + half


def bootstrap(d, n=10000):
    """The percentile bootstrap's 95 % interval of the mean of d (songs resampled, a fixed seed)."""
    if len(d) < 2:
        return None
    means = np.random.default_rng(0).choice(d, (n, len(d))).mean(axis=1)
    return tuple(float(x) for x in np.percentile(means, [2.5, 97.5]))


def verdict(part, d):
    """d: {measure: [F3 minus SC, a song each]}. -> (the verdict, the names of the broken guards)."""
    measure, mean_over, low_over = RULE[part]
    broken = [g for g, bar in GUARDS[part].items() if d.get(g) and np.mean(d[g]) < bar - EPS]
    ci = interval(d[measure])
    if ci is None:
        return 'CANNOT TELL', broken
    if ci[1] < -EPS:
        return 'KEEP SC', broken
    if ci[0] > low_over + EPS and (mean_over is None or np.mean(d[measure]) > mean_over + EPS):
        if not broken:
            return 'ADOPT F3', broken
        if all(g.endswith(' kept') for g in broken):
            return 'CANNOT TELL: hits yes, cymbal names no', broken
    return 'CANNOT TELL', broken


def load(files):
    """{(song, part): [the part's measures, a file each]}, and the warnings."""
    runs, warns = {}, []
    for name in files:
        with open(name, encoding='utf-8') as f:
            j = json.load(f)
        warns += ['%s: %s' % (j['song'], w) for w in j['warnings']]
        for part, m in j['parts'].items():
            runs.setdefault((j['song'], part), []).append(m)
    return runs, warns


def values(ms, measure):
    """The measure in each run (None where a run has none), and their mean, None unless every run has it."""
    v = [READ[measure](m) for m in ms]
    return v, None if None in v else float(np.mean(v))


def contaminated(ms):
    """Is the mean exact lane of the runs that have one above FLAG_LANE?"""
    lanes = [m['exact_lane'] for m in ms if not m['missing'] and m['exact_lane'] is not None]
    return bool(lanes) and np.mean(lanes) > FLAG_LANE


def compare(sc_files, f3_files, charted=None, crashed=()):
    """The report's lines. charted: {(song, part)} the human charted, or None for what the files hold; crashed: the
    (song, part) pairs left out."""
    (sc, w1), (f3, w2) = load(sc_files), load(f3_files)
    arms = {'SC': sc, 'F3': f3}
    out = ['warning, SC: ' + w for w in w1] + ['warning, F3: ' + w for w in w2]
    most = {arm: max(map(len, runs.values()), default=1) for arm, runs in arms.items()}
    every = set(sc) | set(f3)
    if charted is not None:
        out += ['warning: %s %s is not in the set and is left out' % k for k in sorted(every - charted)]
        every = charted
    out += ['warning: --out %s/%s names nothing here' % k for k in sorted(set(crashed) - every)]
    out.append('runs a song: SC %(SC)d, F3 %(F3)d' % most)
    flagged = sorted({s for (s, part), ms in f3.items() if part != 'drums' and contaminated(ms)})
    out.append("flagged as contaminated (F3's exact lane above %.2f on guitar or bass): %s"
               % (FLAG_LANE, ', '.join(flagged) or 'none'))
    for part in S.INSTRUMENTS:
        total = sorted(s for s, p in every if p == part)
        if not total:
            continue
        crash = [s for s in total if (s, part) in crashed]
        unmarked = [s for s in total if not all(m.get('marked', True) for runs in arms.values()
                                                for m in runs.get((s, part), []))]
        gone = {}
        for s in total:
            if s not in crash + unmarked:
                got = {arm: sum(not m['missing'] for m in runs.get((s, part), [])) for arm, runs in arms.items()}
                gone[s] = ['%s %s (%d of %d runs)' % (arm, s, n, most[arm]) for arm, n in got.items()
                           if n < most[arm]]
        songs = [s for s in gone if not gone[s]]
        out += ['', '## %s, %d of %d songs (F3: the mean, then each run)' % (part, len(songs), len(total))]
        if crash:
            out += ['', '%d left out, an engine crashed on it twice: %s' % (len(crash), ', '.join(crash))]
        if unmarked:
            out += ['', '%d left out, the human marks no cymbals: %s' % (len(unmarked), ', '.join(unmarked))]
        out += ['', '| song | %s |' % ' | '.join('%s: SC / F3' % c for c in COLUMNS[part]),
                '|%s' % ('---|' * (1 + len(COLUMNS[part])))]
        d = {s: {} for s in songs}
        for s in songs:
            cells = []
            for c in COLUMNS[part]:
                a, (runs, b) = values(sc[s, part], c)[1], values(f3[s, part], c)
                if a is not None and b is not None:
                    d[s][c] = b - a
                cells.append('%s / %s (%s)' % (shown(a), shown(b), ' '.join(shown(x) for x in runs)))
            out.append('| %s%s | %s |' % (s, ' (flagged)' if s in flagged else '', ' | '.join(cells)))
        if any(gone.values()):
            out += ['', '%s: **NO VERDICT**, charts missing: %s' % (part, ', '.join(sum(gone.values(), [])))]
            continue
        words, blind = [], []
        for name, chosen in (('all songs', songs), ('without flagged songs', [s for s in songs if s not in flagged])):
            col = {c: [d[s][c] for s in chosen if c in d[s]] for c in COLUMNS[part]}
            decides, guards = RULE[part][0], GUARDS[part]
            word, broken = verdict(part, col)
            words.append(word)
            unseen = [g for g in guards if not col[g]]
            blind += [g for g in unseen if g not in blind]
            said = '. Not measured: ' + ', '.join(unseen) if unseen else ''
            out += ['', '%s, %s: %s. Broken guards: %s%s' % (part, name, word, ', '.join(broken) or 'none', said)]
            for c in [decides, *guards]:
                ci, bs = interval(col[c]), bootstrap(col[c])
                out.append('- %s (%s), F3 minus SC: %s' % (
                    c, 'decides' if c == decides else 'guard, not below %.2f' % guards[c],
                    'not measured' if not col[c] else 'mean %+.4f, %d songs, 95 %% t %s, bootstrap %s' % (
                        np.mean(col[c]), len(col[c]), *('[%+.4f, %+.4f]' % x if x else '-' for x in (ci, bs)))))
        final = words[0] if words[0] == words[1] else (
            'CANNOT TELL: the two readings differ (all songs: %s; without flagged songs: %s)' % tuple(words))
        out += ['', '%s: **%s**%s' % (part, final, ' (not measured: %s)' % ', '.join(blind) if blind else '')]
    return out


def song_part(text):
    song, _, part = text.rpartition('/')
    if not song or part not in S.INSTRUMENTS:
        raise argparse.ArgumentTypeError('%r is not <song>/<guitar|bass|drums>' % text)
    return song, part


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] != ['compare']:
        return measure_main(argv)
    ap = argparse.ArgumentParser(prog='feel.py compare')
    ap.add_argument('--sc', nargs='+', required=True, metavar='JSON', help="songcharter's files")
    ap.add_argument('--f3', nargs='+', required=True, metavar='JSON', help="the other engine's files, every seed's")
    ap.add_argument('--set', metavar='SET.json', help='what the human charted: a song neither arm has is missed too')
    ap.add_argument('--out', nargs='+', type=song_part, default=[], metavar='SONG/PART',
                    help='an engine crashed twice on it: left out of both arms, and said')
    a = ap.parse_args(argv[1:])
    charted = None
    if a.set:
        with open(a.set, encoding='utf-8') as f:
            charted = {(s, p) for s, v in json.load(f)['labels'].items() if not v.get('spare') for p in v['parts']}
    print('\n'.join(compare(a.sc, a.f3, charted, set(a.out))))


if __name__ == '__main__':
    main()
