#!/usr/bin/env python3
"""Score a candidate Clone Hero chart folder against a human reference chart.

usage:
  python score.py --ref <eval/refs/ID> --cand <candidate song folder> --input <audio file the tool was given> --out <json>
                  [--windows N] [--cand-audio FILE]

What it does
  1. Alignment. The candidate's audio (every audio file in its folder except crowd/preview, summed) is
     cross-correlated against <ref>/input.wav in ~9 one-second windows taken at the loudest spots
     (FFT normalised cross-correlation over +-max_shift s, parabolic peak fit); the median lag is used.
     lag > 0  means a sound at input.wav time t is at time t+lag in the candidate's audio.
     If the folder has no usable audio (none, silent, or < 5 s), lag = 0 and the output says so. An audio file
     ffmpeg cannot open (a package's stub stem) is skipped with a warning, the candidate's, --input or input.wav.
     --cand-audio FILE aligns that file instead of the folder's audio (a human chart's folder, whose audio is
     elsewhere).
     The chart's own delay is applied too: song.ini `delay` (ms, higher = later notes) if non-zero,
     otherwise the .chart [Song] Offset (s); this is how YARG / scan-chart read them.
        note time in input.wav timeline = scan-chart msTime + delay - lag
  2. Both charts are parsed with scan_notes.cjs (scan-chart 8.0.3, the parser Chorus Encore uses, given the
     song.ini chart modifiers as Clone Hero would). Drum notes in a disco-flip section are read as heard
     (scan_notes.cjs says how; disco_flipped_notes counts them in each chart's Expert drums).
  3. Metrics for every (instrument, difficulty) in guitar/bass/drums that has notes in both charts, restricted
     to the time span the reference chart covers (first ref note .. last ref note end, +-100 ms):
       onset P/R/F1 at +-50 and +-100 ms (one-to-one matching by time, a chord = one onset; no constant is taken off,
       so a chart that is late as a whole loses here),
       note density (onsets/s) and ratio cand/ref, chord share, HOPO share, tap share, sustain share,
       and for drums per-pad F1 at +-50 ms.
       metronome: the same F1s for a chart that listens to nothing, a note on every 8th or every 16th (the better of
         the two) of the human's own tempo map from the track's first note to its last. The human's map makes it the
         best case for a grid. An F1 says something about hearing the song only by what it is above this one.
     The measures that compare a note with its partner need the right partner, and in a fast run the first one within
     100 ms is often a neighbour. So they take the constant the notes are late by off first (constant_offset()), then
     pair the nearest onsets one to one within 50 ms (pair()):
       timing: that constant (offset_ms; null when there is no one constant), and the median, the spread (the median
         distance from it) and the slope of ours minus the human's, nothing taken off. The offset is a fault of its own,
         which a player feels: the summary prints it;
       lane-direction agreement (sign of lane change) on consecutive paired onsets, exact-lane agreement, and for
       drums cymbal-vs-tom agreement on paired yellow/blue/green hits.
       fast_runs: the stretches where the human plays 8 or more onsets in a row no more than 125 ms apart (none: null),
         our notes there with the constant taken off. Two questions, two answers:
           is it too thin or too full: the notes' ratio and the most notes in a second. The aim is a ratio of 1.0:
             more notes than the human's (above about 1.05) are no better than fewer;
           are the notes in the right places: F1 at 25 ms, beside `even`, the F1 of as many notes spread evenly over
             each stretch. At this speed any stream of notes lands near the human's: only what is above `even` was heard.
     Tempo map: quarter-note beat times of both tempo maps over the ref span, beat F1 at +-70 ms and the median
     absolute error from each ref beat to the nearest candidate beat (plus an octave-tolerant F1 for information);
     the downbeat F1 (the measure lines from each chart's time signatures, the same +-70 ms).
     Candidate scan-chart playable flag and issue counts.
     Also per track, the feel measures (docs/reports/feel.md), ours ("cand") and the ref's:
       density_peak_1s: the most onsets in any one-second window;
       state_agreement (guitar, bass): per paired onset, the share whose played state as scan-chart
         resolves it (tap, else HOPO, else strum) is the same in both charts, and the confusion counts;
       jumps (guitar, bass): the lanes between consecutive single notes (a histogram of 0..5 lanes), the share of
         big fast jumps (3 or more lanes under 100 ms) and the earth mover's distance between the two histograms;
       star_power_per_min and solo_share: phrases per minute and the share of the time under a solo, each chart
         over its own charted span (first note to last note end).
     --windows N: per track, F1@100 and its counts in each N-second window over the ref span (a matched pair
     counts in its ref onset's window) with the metronome's there, and the lowest window; one more line of the summary.
  4. Writes JSON to --out and prints a one-line summary (and the windows' line).
No lyrics, vocals or section names are read into the output.
"""
import argparse, bisect, json, os, shutil, subprocess, sys
from collections import Counter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCAN = os.path.join(HERE, 'scan_notes.cjs')
AUDIO_EXT = ('.ogg', '.opus', '.mp3', '.wav', '.flac', '.m4a')
SKIP_AUDIO = ('crowd', 'preview')
SR = 22050
INSTRUMENTS = ('guitar', 'bass', 'drums')
DIFFS = ('expert', 'hard', 'medium', 'easy')
GUITAR_LANE = {'open': -1, 'green': 0, 'red': 1, 'yellow': 2, 'blue': 3, 'orange': 4}
DRUM_LANE = {'kick': 0, 'redDrum': 1, 'yellowDrum': 2, 'blueDrum': 3, 'greenDrum': 4}
PAD_NAME = {0: 'kick', 1: 'red', 2: 'yellow', 3: 'blue', 4: 'green'}
SPAN_MARGIN = 0.100
BEAT_TOL = 0.070
PAIR_TOL = 0.050
OFFSET_MAX, OFFSET_STEP, OFFSET_TOL = 0.120, 0.005, 0.025
EPS = 1e-9


# ----------------------------------------------------------------------------------------------- io helpers
def scan(folder):
    p = subprocess.run(['node', SCAN, folder], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError('scan_notes.cjs failed on %s: %s' % (folder, p.stderr[-2000:]))
    return json.loads(p.stdout)


def has_chart(folder):
    try:
        return any(f.lower().endswith(('.chart', '.mid')) for f in os.listdir(folder)
                   if os.path.isfile(os.path.join(folder, f)))
    except OSError:
        return False


def find_chart_folder(cand):
    """The candidate folder itself, or the (first, sorted) sub-folder up to 3 levels down holding a chart."""
    if has_chart(cand):
        return cand, []
    found = []
    base = cand.rstrip('/').count('/')
    for root, dirs, _ in os.walk(cand):
        dirs.sort()
        if root.rstrip('/').count('/') - base > 3:
            dirs[:] = []
            continue
        if has_chart(root):
            found.append(root)
    if not found:
        raise SystemExit('no .chart/.mid under %s' % cand)
    warn = [] if len(found) == 1 else ['several chart folders under --cand; used %s' % found[0]]
    return found[0], warn


def audio_files(folder):
    out = []
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        if os.path.isfile(p) and f.lower().endswith(AUDIO_EXT) and os.path.splitext(f)[0].lower() not in SKIP_AUDIO:
            out.append(f)
    return out


def ffmpeg_exe():
    """ffmpeg from $FFMPEG, then PATH, then the imageio-ffmpeg wheel (songcharter.audio.ffmpeg_exe's order)."""
    exe = os.environ.get('FFMPEG') or shutil.which('ffmpeg')
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return 'ffmpeg'


def decode(path, sr=SR):
    raw = subprocess.run([ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', path, '-vn', '-ac', '1', '-ar', str(sr),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def try_decode(path, warns):
    """decode(path), or None with a warning when ffmpeg cannot open it or it holds no samples (a stub stem)."""
    try:
        y = decode(path)
    except subprocess.CalledProcessError:
        warns.append('skipped %s: ffmpeg cannot open it (%d bytes)' % (os.path.basename(path), os.path.getsize(path)))
        return None
    if not len(y):
        warns.append('skipped %s: no samples' % os.path.basename(path))
        return None
    return y


def load_mix(folder, files, warns=None):
    """The files summed; an unopenable or empty one skipped with a warning (None when none is left)."""
    warns = [] if warns is None else warns
    sigs = [y for y in (try_decode(os.path.join(folder, f), warns) for f in files) if y is not None]
    if not sigs:
        return None
    n = max(len(s) for s in sigs)
    mix = np.zeros(n)
    for s in sigs:
        mix[:len(s)] += s
    return mix


# ----------------------------------------------------------------------------------------------- alignment
def _movsum(x, w):
    c = np.concatenate([[0.0], np.cumsum(x)])
    return c[w:] - c[:-w]


def align(ref, cand, sr=SR, n_win=9, win_s=1.0, max_shift_s=30.0):
    """Lag (s) of cand relative to ref: a sound at ref time t is at cand time t + lag."""
    W = int(win_s * sr)
    S = int(max_shift_s * sr)
    hop = W // 4
    nfr = (len(ref) - W) // hop
    if nfr < 1:
        return None
    rms = np.array([np.sqrt(np.mean(ref[i * hop:i * hop + W] ** 2)) for i in range(nfr)])
    order = np.argsort(-rms)
    min_sep = max(5.0, len(ref) / sr / (n_win + 6)) * sr
    starts = []
    for i in order:
        s = i * hop
        if all(abs(s - t) >= min_sep for t in starts):
            starts.append(s)
        if len(starts) == n_win:
            break
    wins = []
    floor = 1e-4 * float(np.mean(cand ** 2)) * W     # local energy below -40 dB of the candidate's mean = no match
    for t0 in sorted(starts):
        r = ref[t0:t0 + W]
        lo = t0 - S
        seg = np.zeros(W + 2 * S)
        a, b = max(0, lo), min(len(cand), t0 + W + S)
        if b > a:
            seg[a - lo:b - lo] = cand[a:b]
        n = 1 << int(np.ceil(np.log2(len(seg) + W)))
        cc = np.fft.irfft(np.fft.rfft(seg, n) * np.conj(np.fft.rfft(r, n)), n)[:len(seg) - W + 1]
        le = _movsum(seg ** 2, W)
        den = np.sqrt(np.sum(r ** 2) * np.maximum(le, 1e-20))
        ncc = cc / den
        ncc[(le < floor) | (np.abs(ncc) > 1.01)] = 0      # silent stretches / numerical blow-ups
        k = int(np.argmax(ncc))
        d = 0.0
        if 0 < k < len(ncc) - 1:
            y0, y1, y2 = ncc[k - 1], ncc[k], ncc[k + 1]
            q = y0 - 2 * y1 + y2
            if q != 0:
                d = 0.5 * (y0 - y2) / q
        wins.append({'ref_time_s': round(t0 / sr, 3), 'lag_ms': round((k + d - S) / sr * 1000, 3),
                     'peak_ncc': round(float(ncc[k]), 4)})
    good = [w for w in wins if w['peak_ncc'] >= 0.3]
    use = good if len(good) >= 3 else wins
    lags = np.array([w['lag_ms'] for w in use])
    lag = float(np.median(lags))
    mad = float(np.median(np.abs(lags - lag)))
    return {'lag_ms': round(lag, 3), 'windows': wins, 'windows_used': len(use),
            'windows_peak_ge_0.3': len(good), 'lag_mad_ms': round(mad, 3)}


# ----------------------------------------------------------------------------------------------- chart helpers
def chart_delay_ms(sc):
    d = sc.get('delay') or 0
    if d:
        return float(d), 'song.ini delay'
    o = sc.get('chart_offset') or 0
    return float(o), ('chart Offset' if o else 'none')


def tracks_by_key(sc):
    out = {}
    for t in sc.get('tracks') or []:
        if t['instrument'] in INSTRUMENTS and t['difficulty'] in DIFFS and t['notes']:
            out[(t['instrument'], t['difficulty'])] = t['notes']
    return out


def disco_flips(sc):
    """The Expert drum notes scan_notes.cjs turned to what is heard (written with a disco flip)."""
    return sum(t.get('discoFlipped') or 0 for t in sc.get('tracks') or []
               if (t['instrument'], t['difficulty']) == ('drums', 'expert'))


def phrases_by_key(sc):
    """(instrument, difficulty) -> {'starPower': [...], 'solos': [...]} (scan_notes.cjs: tick, length, ms, msLength)."""
    return {(t['instrument'], t['difficulty']): {'starPower': t.get('starPower') or [], 'solos': t.get('solos') or []}
            for t in sc.get('tracks') or [] if t['instrument'] in INSTRUMENTS and t['difficulty'] in DIFFS}


def onsets(notes, shift_ms, instrument):
    """Group notes by tick -> list of onset dicts sorted by time (s, in input.wav timeline)."""
    lanes_map = DRUM_LANE if instrument == 'drums' else GUITAR_LANE
    g = {}
    for n in notes:
        o = g.setdefault(n['tick'], {'t': (n['ms'] + shift_ms) / 1000.0, 'lanes': [], 'flags': set(),
                                    'len_ticks': 0, 'pads': []})
        lane = lanes_map.get(n['type'])
        if lane is None:
            continue
        o['lanes'].append(lane)
        o['flags'].update(n['flags'])
        o['len_ticks'] = max(o['len_ticks'], n.get('length') or 0)
        if instrument == 'drums':
            o['pads'].append((lane, 'cymbal' in n['flags']))
    out = [o for o in g.values() if o['lanes']]
    out.sort(key=lambda o: o['t'])
    return out


def match(r, c, tol):
    """Maximum one-to-one matching of sorted times r, c within +-tol (greedy is optimal for equal windows)."""
    pairs = []
    j, n = 0, len(c)
    for i, t in enumerate(r):
        while j < n and c[j] < t - tol:
            j += 1
        if j < n and c[j] <= t + tol:
            pairs.append((i, j))
            j += 1
    return pairs


def pair(rt, ct, tol=PAIR_TOL):
    """[(i, j)] in time order: one to one, the nearest first, within tol, no pair crossing one already made. For what
    compares a note with its partner; match() is for counting."""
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


def constant_offset(rt, ct):
    """How late the whole candidate is (s): the shift, up to 120 ms either way, that brings the most onsets within
    25 ms (the smallest of equals), then the median error of those. None when not even half of the shorter chart comes
    within 25 ms: there is no one constant to take off."""
    rt, ct = np.asarray(rt), np.asarray(ct)
    steps = round(OFFSET_MAX / OFFSET_STEP)
    shifts = sorted((k * OFFSET_STEP for k in range(-steps, steps + 1)), key=abs)
    counts = [len(match(rt, ct - s, OFFSET_TOL)) for s in shifts]
    best = shifts[int(np.argmax(counts))]
    if 2 * max(counts) < min(len(rt), len(ct)) or not max(counts):
        return None
    return best + float(np.median([ct[j] - best - rt[i] for i, j in pair(rt, ct - best, OFFSET_TOL)]))


def lag(rt, ct, pairs, more_ms=0.0):
    """The candidate minus the human over the pairs, plus more_ms: the median, and the slope in ms a minute."""
    if not pairs:
        return {'median_ms': None, 'slope_ms_per_min': None}
    err = np.array([(ct[j] - rt[i]) * 1000 + more_ms for i, j in pairs])
    at = np.array([rt[i] / 60 for i, _ in pairs])
    return {'median_ms': float(np.median(err)),
            'slope_ms_per_min': float(np.polyfit(at, err, 1)[0]) if at[-1] > at[0] else None}


def moves(a, b):
    """Which way the mean fret goes from onset a to onset b: -1, 0 or 1 (open = -1)."""
    return int(np.sign(np.mean(sorted(set(b['lanes']))) - np.mean(sorted(set(a['lanes'])))))


def prf(n_match, n_ref, n_cand):
    p = n_match / n_cand if n_cand else 0.0
    r = n_match / n_ref if n_ref else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {'precision': round(p, 4), 'recall': round(r, 4), 'f1': round(f, 4), 'matched': n_match,
            'n_ref': n_ref, 'n_cand': n_cand}


def share(ons, pred):
    return round(sum(1 for o in ons if pred(o)) / len(ons), 4) if ons else None


def ratio(a, b):
    return round(a / b, 4) if (a is not None and b) else None


def n_cand_eff(pairs, ct, span):
    """Candidate events that count for precision: matched ones, plus unmatched ones inside the ref span
    (unmatched events in the +-tolerance margin just outside the span are not counted)."""
    mj = {j for _, j in pairs}
    return len(mj) + sum(1 for j, t in enumerate(ct) if j not in mj and span[0] <= t <= span[1])


GRIDS = {'8ths': 2, '16ths': 4}     # the metronome's: lines a quarter note


def metronome_times(tempo, rt):
    """{'8ths': times, '16ths': ...}: the lines of the human's tempo map (tempo: its scan and its shift in ms) from
    the track's first onset to its last."""
    sc, shift_ms = tempo
    return {name: beat_times(sc, rt[0] - PAIR_TOL, rt[-1] + PAIR_TOL, shift_ms, k) for name, k in GRIDS.items()}


def track_metrics(ro, co, instrument, span, ref_pro, cand_pro, windows=None, phrases=None, tempo=None):
    """Every metric of one track (the module docstring); `windows` (s) adds windows_100ms; `phrases` is
    {'ref': (notes, phrases, shift_ms), 'cand': (...)} for star_power_per_min and solo_share; `tempo`, the human's
    scan and its shift in ms, for the metronome."""
    rt = np.array([o['t'] for o in ro])
    ct = np.array([o['t'] for o in co])
    span_dur = span[1] - span[0]
    m = {}
    for tol in (0.050, 0.100):
        pairs = match(rt, ct, tol)
        m['onset_%dms' % int(tol * 1000)] = prf(len(pairs), len(rt), n_cand_eff(pairs, ct, span))
    grids = metronome_times(tempo, rt) if tempo else {}
    m['metronome'] = {'onset_%dms' % int(tol * 1000): max(
        ({**prf(len(match(rt, g, tol)), len(rt), len(g)), 'grid': name} for name, g in grids.items()),
        key=lambda x: x['f1'], default=None) for tol in (0.050, 0.100)}
    counted = match(rt, ct, 0.100)
    late = constant_offset(rt, ct)
    on_time = ct - (late or 0.0)
    pairs = pair(rt, on_time)
    lg = lag(rt, ct, pairs)
    m['timing'] = {'offset_ms': None if late is None else round(late * 1000, 2),
                   **{k: None if v is None else round(v, 2) for k, v in lg.items()},
                   'spread_ms': round(float(np.median([abs((ct[j] - rt[i]) * 1000 - lg['median_ms'])
                                                       for i, j in pairs])), 2) if pairs else None,
                   'n_pairs': len(pairs)}
    co_in = [o for o in co if span[0] <= o['t'] <= span[1]]
    m['n_notes'] = {'ref': int(sum(len(o['lanes']) for o in ro)), 'cand': int(sum(len(o['lanes']) for o in co_in))}
    dr, dc = len(ro) / span_dur, len(co_in) / span_dur
    m['density_onsets_per_s'] = {'ref': round(dr, 4), 'cand': round(dc, 4), 'ratio_cand_ref': ratio(dc, dr)}
    m['chord_share'] = {'ref': share(ro, lambda o: len(set(o['lanes'])) > 1),
                        'cand': share(co, lambda o: len(set(o['lanes'])) > 1)}
    if instrument != 'drums':
        m['hopo_share'] = {'ref': share(ro, lambda o: 'hopo' in o['flags']),
                           'cand': share(co, lambda o: 'hopo' in o['flags'])}
        m['tap_share'] = {'ref': share(ro, lambda o: 'tap' in o['flags']),
                          'cand': share(co, lambda o: 'tap' in o['flags'])}
        m['sustain_share'] = {'ref': share(ro, lambda o: o['len_ticks'] > 0),
                              'cand': share(co, lambda o: o['len_ticks'] > 0)}
    # lanes, on the pairs
    exact = [frozenset(ro[i]['lanes']) == frozenset(co[j]['lanes']) for i, j in pairs]
    m['exact_lane_agreement'] = {'value': round(float(np.mean(exact)), 4) if exact else None, 'n_matched': len(exact)}
    agree, n = 0, 0
    conf = Counter()
    for (i0, j0), (i1, j1) in zip(pairs, pairs[1:]):
        if i1 != i0 + 1:
            continue
        sr_, sc_ = moves(ro[i0], ro[i1]), moves(co[j0], co[j1])
        n += 1
        agree += sr_ == sc_
        conf['%+d/%+d' % (sr_, sc_)] += 1
    same = sum(v for k, v in conf.items() if k.startswith('+0/'))
    m['lane_direction_agreement'] = {'value': round(agree / n, 4) if n else None, 'n_pairs': n,
                                     'trivial_always_same_would_get': round(same / n, 4) if n else None,
                                     'confusion_ref/cand': dict(sorted(conf.items()))}
    if instrument == 'drums':
        pads = {}
        cym_all = {'agree': 0, 'n': 0}
        for lane in range(5):
            rp = np.array([o['t'] for o in ro for (l, _) in o['pads'] if l == lane])
            cp = np.array([o['t'] for o in co for (l, _) in o['pads'] if l == lane])
            rc = [cy for o in ro for (l, cy) in o['pads'] if l == lane]
            cc = [cy for o in co for (l, cy) in o['pads'] if l == lane]
            pp = match(rp, cp, 0.050)
            e = prf(len(pp), len(rp), n_cand_eff(pp, cp, span))
            if lane >= 2:
                near = pair(rp, cp - (late or 0.0))
                ag = sum(rc[i] == cc[j] for i, j in near)
                e['cymbal_tom_agreement'] = round(ag / len(near), 4) if near else None
                e['ref_cymbal_share'] = round(float(np.mean(rc)), 4) if rc else None
                e['cand_cymbal_share'] = round(float(np.mean(cc)), 4) if cc else None
                cym_all['agree'] += ag
                cym_all['n'] += len(near)
            pads[PAD_NAME[lane]] = e
        m['pads_50ms'] = pads
        m['cymbal_tom_agreement_ybg'] = {
            'value': round(cym_all['agree'] / cym_all['n'], 4) if cym_all['n'] else None, 'n_matched': cym_all['n'],
            'ref_pro_drums': ref_pro, 'cand_pro_drums': cand_pro,
            'note': None if cand_pro else 'candidate is not pro drums: all its Y/B/G hits count as toms'}
    feel_metrics(m, ro, co, co_in, on_time, pairs, counted, instrument, span, windows, phrases, grids)
    return m


# ----------------------------------------------------------------------------------------------- the feel measures
BIG_JUMP, FAST_S = 3, 0.100      # a big fast jump: 3 or more lanes between single notes under 100 ms apart
FAST_GAP, FAST_NOTES, FAST_TOL = 0.125, 8, 0.025     # a fast run: onsets in a row, no gap over 125 ms
FAST_PHASES = 20                 # where its evenly spread notes start: the mean over so many places
JUMP_BINS = 6                    # 0..5 lanes (open to orange is 5)


def density_peak(times, width=1.0):
    """The most onsets in any window [t, t + width) and its start (s), or (0, None)."""
    t = np.sort(np.asarray(times, dtype=float))
    if not len(t):
        return 0, None
    counts = np.searchsorted(t, t + width - 1e-9, side='left') - np.arange(len(t))
    k = int(np.argmax(counts))
    return int(counts[k]), round(float(t[k]), 3)


def played_state(o):
    return 'tap' if 'tap' in o['flags'] else 'hopo' if 'hopo' in o['flags'] else 'strum'


def state_agreement(ro, co, pairs):
    conf = Counter('%s/%s' % (played_state(ro[i]), played_state(co[j])) for i, j in pairs)
    same = sum(v for k, v in conf.items() if k.split('/')[0] == k.split('/')[1])
    return {'value': round(same / len(pairs), 4) if pairs else None, 'n_matched': len(pairs),
            'confusion_ref/cand': dict(sorted(conf.items()))}


def jump_stats(ons, minutes):
    """Lanes between consecutive single notes: the histogram (shares of 0..5 lanes) and the big fast jumps."""
    sizes, fast = [], 0
    for a, b in zip(ons, ons[1:]):
        if len(set(a['lanes'])) != 1 or len(set(b['lanes'])) != 1:
            continue
        d = abs(b['lanes'][0] - a['lanes'][0])
        sizes.append(d)
        fast += d >= BIG_JUMP and b['t'] - a['t'] < FAST_S
    n = len(sizes)
    hist = np.bincount(np.minimum(sizes, JUMP_BINS - 1), minlength=JUMP_BINS) / n if n else np.zeros(JUMP_BINS)
    return {'n_pairs': n, 'hist': [round(float(x), 4) for x in hist], 'big_fast': int(fast),
            'big_fast_share': round(fast / n, 4) if n else None,
            'big_fast_per_min': round(fast / minutes, 3) if minutes > 0 else None}


def window_scores(rt, ct, pairs, span, width, grids=()):
    """F1@100 in each `width`-s window over the ref span: a matched pair counts in its ref onset's window, an unmatched
    candidate onset in its own (one outside the span in none), as n_cand_eff counts them. grids: the metronome's times,
    whose best F1 in the window stands beside."""
    n = max(1, int(np.ceil((span[1] - span[0]) / width - 1e-9)))
    k_of = lambda t: min(n - 1, int((t - span[0]) // width))
    nr, nc, nm = np.zeros(n, int), np.zeros(n, int), np.zeros(n, int)
    for t in rt:
        if span[0] <= t <= span[1]:
            nr[k_of(t)] += 1
    mj = {j for _, j in pairs}
    for i, j in pairs:
        k = k_of(min(max(rt[i], span[0]), span[1]))
        nm[k] += 1
        nc[k] += 1
    for j, t in enumerate(ct):
        if j not in mj and span[0] <= t <= span[1]:
            nc[k_of(t)] += 1
    rows = []
    for k in range(n):
        f = 2 * nm[k] / (nr[k] + nc[k]) if nr[k] + nc[k] else None
        rows.append({'start_s': round(span[0] + k * width, 3), 'f1': None if f is None else round(f, 4),
                     'matched': int(nm[k]), 'n_ref': int(nr[k]), 'n_cand': int(nc[k])})
    if grids:
        others = [window_scores(rt, g, match(rt, g, 0.100), span, width)['windows'] for g in grids]
        for row, *same in zip(rows, *others):
            row['metronome'] = max((o['f1'] for o in same if o['f1'] is not None), default=None)
    scored = [r for r in rows if r['f1'] is not None]
    low = min(scored, key=lambda r: r['f1']) if scored else None
    return {'window_s': width, 'windows': rows,
            'lowest': None if low is None else {k: low[k] for k in ('start_s', 'f1', 'metronome') if k in low}}


def phrase_rates(notes, phr):
    """Star power phrases per minute and the solo share of a track, over its own charted span."""
    if not notes:
        return None, None
    a = min(n['ms'] for n in notes)
    b = max(n['ms'] + (n.get('msLength') or 0) for n in notes)
    if b <= a:
        return None, None
    sp = len(phr['starPower']) / ((b - a) / 60000.0)
    solo = sum(max(0.0, min(b, x['ms'] + (x.get('msLength') or 0)) - max(a, x['ms'])) for x in phr['solos'])
    return round(sp, 3), round(solo / (b - a), 4)


def fast_stretches(rt):
    """[(start, end)] s of the human's fast runs, half a gap beyond the first and last note: no other note is in one."""
    runs, first = [], 0
    for i in range(1, len(rt) + 1):
        if i == len(rt) or rt[i] - rt[i - 1] > FAST_GAP + EPS:
            if i - first >= FAST_NOTES:
                runs.append((rt[first] - FAST_GAP / 2, rt[i - 1] + FAST_GAP / 2))
            first = i
    return runs


def fast_runs(rt, ct):
    """rt, ct: the onsets' times, the constant offset taken off. None without a fast run."""
    runs = fast_stretches(rt)
    if not runs:
        return None
    nr = nc = hits = 0
    even = 0.0
    inside = ([], [])
    for a, b in runs:
        r, c = ([t for t in ts if a <= t <= b] for ts in (rt, ct))
        nr, nc, hits = nr + len(r), nc + len(c), hits + len(match(r, c, FAST_TOL))
        step = (b - a) / max(1, len(c))
        even += np.mean([len(match(r, [a + (k + (p + 0.5) / FAST_PHASES) * step for k in range(len(c))], FAST_TOL))
                         for p in range(FAST_PHASES)])
        inside[0].extend(r)
        inside[1].extend(c)
    return {'stretches': len(runs), 'seconds': round(float(sum(b - a for a, b in runs)), 2),
            'notes': {'ref': nr, 'cand': nc, 'ratio_cand_ref': ratio(nc, nr)},
            'peak_1s': dict(zip(('ref', 'cand'), (density_peak(x)[0] for x in inside))),
            'placement_25ms': {**prf(hits, nr, nc), 'even': round(2 * float(even) / (nr + nc), 4)}}


def feel_metrics(m, ro, co, co_in, on_time, pairs, counted, instrument, span, windows, phrases, grids):
    minutes = (span[1] - span[0]) / 60.0
    rp, rat = density_peak([o['t'] for o in ro])
    cp, cat = density_peak([o['t'] for o in co_in])
    m['fast_runs'] = fast_runs([o['t'] for o in ro], on_time)
    m['density_peak_1s'] = {'ref': rp, 'cand': cp, 'ref_at_s': rat, 'cand_at_s': cat}
    if instrument != 'drums':
        m['state_agreement'] = state_agreement(ro, co, pairs)
        jr, jc = jump_stats(ro, minutes), jump_stats(co_in, minutes)
        emd = (round(float(np.sum(np.abs(np.cumsum(np.array(jr['hist']) - np.array(jc['hist']))))), 4)
               if jr['n_pairs'] and jc['n_pairs'] else None)
        m['jumps'] = {'ref': jr, 'cand': jc, 'emd_lanes': emd,
                      'note': 'consecutive single notes; big fast: %d+ lanes under %d ms' % (BIG_JUMP, FAST_S * 1000)}
    if phrases:
        r = phrase_rates(*phrases['ref'])
        c = phrase_rates(*phrases['cand'])
        m['star_power_per_min'] = {'ref': r[0], 'cand': c[0]}
        m['solo_share'] = {'ref': r[1], 'cand': c[1]}
    if windows:
        rt = np.array([o['t'] for o in ro])
        ct = np.array([o['t'] for o in co])
        m['windows_100ms'] = window_scores(rt, ct, counted, span, windows, grids.values())


def beat_times(sc, t0, t1, shift_ms, per_beat=1):
    """The time (s, input.wav timeline) of every quarter note, or of `per_beat` lines in each, within [t0, t1]."""
    res = sc.get('resolution')
    tempos = sc.get('tempos') or []
    if not res or not tempos:
        return np.array([])
    tempos = sorted(tempos, key=lambda x: x['tick'])
    out = []
    k = 0
    ti = 0
    while True:
        tick = k * res / per_beat
        while ti + 1 < len(tempos) and tempos[ti + 1]['tick'] <= tick:
            ti += 1
        tp = tempos[ti]
        ms = tp['msTime'] + (tick - tp['tick']) * 60000.0 / (tp['beatsPerMinute'] * res)
        t = (ms + shift_ms) / 1000.0
        if t > t1:
            break
        if t >= t0:
            out.append(t)
        k += 1
        if k > 200000:
            break
    return np.array(out)


def downbeat_times(sc, t0, t1, shift_ms):
    """Every measure line's time (s, input.wav timeline) within [t0, t1]: from each time signature's tick, one
    measure (numerator x 4 / denominator quarter notes) after another until the next one; 4/4 from tick 0 when the
    chart has none."""
    res = sc.get('resolution')
    tempos = sorted(sc.get('tempos') or [], key=lambda x: x['tick'])
    if not res or not tempos:
        return np.array([])
    sigs = sorted(sc.get('timeSignatures') or [], key=lambda x: x['tick']) or [
        {'tick': 0, 'numerator': 4, 'denominator': 4}]
    def ticks_ms(tick):
        tp = next((x for x in reversed(tempos) if x['tick'] <= tick), tempos[0])
        return tp['msTime'] + (tick - tp['tick']) * 60000.0 / (tp['beatsPerMinute'] * res)
    out = []
    for k, ts in enumerate(sigs):
        step = ts['numerator'] * res * 4.0 / ts['denominator']
        stop = sigs[k + 1]['tick'] if k + 1 < len(sigs) else None
        tick, n = float(ts['tick']), 0
        while (stop is None or tick < stop) and step > 0 and n < 100000:
            t = (ticks_ms(tick) + shift_ms) / 1000.0
            if t > t1:
                break
            if t >= t0:
                out.append(t)
            tick += step
            n += 1
    return np.array(sorted(out))


def tempo_metrics(rsc, csc, span, ref_shift, cand_shift):
    rb = beat_times(rsc, span[0], span[1], ref_shift)
    cb = beat_times(csc, span[0] - BEAT_TOL, span[1] + BEAT_TOL, cand_shift)
    out = {'n_ref_beats': int(len(rb)), 'n_cand_beats': int(len(cb)),
           'cand_tempo_markers': len(csc.get('tempos') or []), 'ref_tempo_markers': len(rsc.get('tempos') or [])}
    if not len(rb) or not len(cb):
        out['beat_f1_70ms'] = None
        return out
    pairs = match(rb, cb, BEAT_TOL)
    out['n_cand_beats'] = n_cand_eff(pairs, cb, span)
    out['beat_f1_70ms'] = prf(len(pairs), len(rb), out['n_cand_beats'])
    idx = np.clip(np.searchsorted(cb, rb), 1, len(cb) - 1) if len(cb) > 1 else np.zeros(len(rb), int)
    near = np.minimum(np.abs(cb[idx] - rb), np.abs(cb[idx - 1] - rb)) if len(cb) > 1 else np.abs(cb[0] - rb)
    out['beat_median_abs_err_ms'] = round(float(np.median(near)) * 1000, 2)
    out['beat_count_ratio_cand_ref'] = ratio(out['n_cand_beats'], len(rb))
    # for information: best F1 if the candidate's grid is at double or half the ref tempo
    variants = {'same': rb}
    if len(rb) > 1:
        mid = (rb[:-1] + rb[1:]) / 2
        variants['ref_double'] = np.sort(np.concatenate([rb, mid]))
        variants['ref_half_even'] = rb[0::2]
        variants['ref_half_odd'] = rb[1::2]
    best = max(((k, prf(len(match(v, cb, BEAT_TOL)), len(v), n_cand_eff(match(v, cb, BEAT_TOL), cb, span))['f1'])
                for k, v in variants.items()),
               key=lambda x: x[1])
    out['beat_f1_70ms_octave_tolerant'] = {'f1': best[1], 'variant': best[0]}
    rd = downbeat_times(rsc, span[0], span[1], ref_shift)
    cd = downbeat_times(csc, span[0] - BEAT_TOL, span[1] + BEAT_TOL, cand_shift)
    if len(rd) and len(cd):
        dp = match(rd, cd, BEAT_TOL)
        out['downbeat_f1_70ms'] = prf(len(dp), len(rd), n_cand_eff(dp, cd, span))
    else:
        out['downbeat_f1_70ms'] = None
    return out


def issue_summary(sc):
    ci = sc.get('chartIssues') or []
    return {'playable': sc.get('playable'), 'n_chart_issues': len(ci),
            'chart_issues_by_type': dict(Counter(i.get('noteIssue') for i in ci)),
            'folder_issues': [i.get('folderIssue') for i in sc.get('folderIssues') or []],
            'metadata_issues': [i.get('metadataIssue') for i in sc.get('metadataIssues') or []],
            'parse_error': sc.get('parseError')}


# ----------------------------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ref', required=True, help='eval/refs/<id> folder (input.wav + ref/)')
    ap.add_argument('--cand', required=True, help='candidate song folder (or a folder containing one)')
    ap.add_argument('--input', required=True, help='the audio file the tool was given')
    ap.add_argument('--out', required=True)
    ap.add_argument('--max-shift', type=float, default=30.0, help='alignment search range, s (default 30)')
    ap.add_argument('--windows', type=float, metavar='N', help='F1@100 per N-second window over the ref span')
    ap.add_argument('--cand-audio', metavar='FILE', help="align this file instead of the candidate folder's audio")
    a = ap.parse_args(argv)
    if a.windows is not None and a.windows <= 0:
        ap.error('--windows takes a length in seconds above 0')
    warns = []
    ref_dir = os.path.abspath(a.ref)
    ref_wav = os.path.join(ref_dir, 'input.wav')
    cand_dir, w = find_chart_folder(os.path.abspath(a.cand))
    warns += w

    rsc = scan(os.path.join(ref_dir, 'ref'))
    csc = scan(cand_dir)
    if csc.get('parseError'):
        warns.append('candidate chart failed to parse: %s' % csc['parseError'])

    # ---- alignment
    x = try_decode(ref_wav, warns)
    if a.cand_audio:
        p = os.path.abspath(a.cand_audio)
        al = {'cand_audio_files': [p]}
        c = load_mix(os.path.dirname(p), [os.path.basename(p)], warns) if os.path.isfile(p) else None
    else:
        al = {'cand_audio_files': audio_files(cand_dir)}
        c = load_mix(cand_dir, al['cand_audio_files'], warns) if al['cand_audio_files'] else None
    lag_ms = 0.0
    if x is None:
        al['method'] = 'none: the reference audio cannot be read, lag assumed 0'
        warns.append(al['method'])
    elif al['cand_audio_files'] and c is None:
        al['method'] = 'none: no candidate audio file could be read, lag assumed 0'
        warns.append(al['method'])
    elif al['cand_audio_files']:
        if len(c) < 5 * SR or np.sqrt(np.mean(c ** 2)) < 1e-5:
            al['method'] = 'none: candidate audio is silent or shorter than 5 s, lag assumed 0'
            warns.append(al['method'])
        else:
            r = align(x, c, max_shift_s=a.max_shift)
            al.update(r)
            al['method'] = 'fft xcorr of 1 s windows vs input.wav'
            lag_ms = r['lag_ms']
            if r['windows_peak_ge_0.3'] < 3:
                warns.append('weak audio alignment: only %d/%d windows with ncc >= 0.3'
                             % (r['windows_peak_ge_0.3'], len(r['windows'])))
            if r['lag_mad_ms'] > 2.0:
                warns.append('alignment windows disagree (MAD %.1f ms)' % r['lag_mad_ms'])
    else:
        al['method'] = 'none: candidate folder has no audio, lag assumed 0'
        warns.append(al['method'])
    al['lag_ms'] = lag_ms
    inp = os.path.abspath(a.input)
    if os.path.realpath(inp) != os.path.realpath(ref_wav) and os.path.exists(inp):
        y = try_decode(inp, warns) if x is not None else None
        r2 = align(x, y, max_shift_s=min(a.max_shift, 5.0)) if y is not None else None
        al['input_vs_inputwav_lag_ms'] = r2 and r2['lag_ms']
    else:
        al['input_vs_inputwav_lag_ms'] = 0.0 if os.path.exists(inp) else None
    rdel, rsrc = chart_delay_ms(rsc)
    cdel, csrc = chart_delay_ms(csc)
    al['ref_delay_ms'] = rdel
    al['ref_delay_source'] = rsrc
    al['cand_delay_ms'] = cdel
    al['cand_delay_source'] = csrc
    ref_shift = rdel
    cand_shift = cdel - lag_ms
    al['cand_total_shift_ms'] = round(cand_shift, 3)

    # ---- tracks
    rtr, ctr = tracks_by_key(rsc), tracks_by_key(csc)
    rph, cph = phrases_by_key(rsc), phrases_by_key(csc)
    if not rtr:
        raise SystemExit('the reference chart in %s has no guitar, bass or drums notes to score against' % ref_dir)
    starts, ends = [], []
    for (ins, dif), notes in rtr.items():
        starts.append(min(n['ms'] for n in notes))
        ends.append(max(n['ms'] + (n.get('msLength') or 0) for n in notes))
    span = ((min(starts) + ref_shift) / 1000.0, (max(ends) + ref_shift) / 1000.0)
    lo, hi = span[0] - SPAN_MARGIN, span[1] + SPAN_MARGIN
    ref_pro = rsc.get('drumType') == 1
    cand_pro = csc.get('drumType') == 1
    if 2 in (rsc.get('drumType'), csc.get('drumType')):
        warns.append('five-lane drums present: lanes compared as kick/red/yellow/blue/green as scan-chart types them')
    flips = {'ref': disco_flips(rsc), 'cand': disco_flips(csc)}
    tracks = {}
    for ins in INSTRUMENTS:
        for dif in DIFFS:
            k = (ins, dif)
            if k not in rtr or k not in ctr:
                continue
            ro = onsets(rtr[k], ref_shift, ins)
            co = [o for o in onsets(ctr[k], cand_shift, ins) if lo <= o['t'] <= hi]
            n_out = len(onsets(ctr[k], cand_shift, ins)) - len(co)
            ph = {'ref': (rtr[k], rph.get(k) or {'starPower': [], 'solos': []}),
                  'cand': (ctr[k], cph.get(k) or {'starPower': [], 'solos': []})}
            tm = track_metrics(ro, co, ins, span, ref_pro, cand_pro, windows=a.windows, phrases=ph,
                               tempo=(rsc, ref_shift))
            tm['cand_onsets_outside_ref_span_dropped'] = n_out
            tracks['%s/%s' % k] = tm
    missing = sorted('%s/%s' % k for k in rtr if k not in ctr)
    extra = sorted('%s/%s' % k for k in ctr if k not in rtr)
    tempo = tempo_metrics(rsc, csc, span, ref_shift, cand_shift)

    out = {
        'ref': ref_dir, 'cand': cand_dir, 'cand_arg': os.path.abspath(a.cand), 'input': inp,
        'ref_span_s': [round(span[0], 3), round(span[1], 3)],
        'alignment': al,
        'tracks': tracks,
        'ref_tracks_missing_in_cand': missing,
        'cand_tracks_not_in_ref': extra,
        'tempo_map': tempo,
        'cand_scan': issue_summary(csc),
        'cand_drum_type': csc.get('drumType'), 'ref_drum_type': rsc.get('drumType'),
        'cand_chart_file': csc.get('chartFile'),
        'disco_flipped_notes': flips,
        'notes': ['drum onsets include 2x-kick (doubleKick) notes',
                  'lane, state and cymbal agreement pair the nearest onsets within 50 ms, timing.offset_ms taken off; '
                  'chords use the mean lane for direction',
                  'guitar lanes: open=-1, green..orange=0..4; drum lanes: kick, red, yellow, blue, green = 0..4'],
        'warnings': warns,
    }
    parts = ['%s vs %s' % (os.path.basename(ref_dir), os.path.basename(cand_dir.rstrip('/')))]
    parts.append('lag %+.1f ms%s' % (lag_ms, '' if al.get('windows') else ' (assumed)'))
    shown = set()
    for key in sorted(tracks, key=lambda s: (INSTRUMENTS.index(s.split('/')[0]), DIFFS.index(s.split('/')[1]))):
        t = tracks[key]
        if key.split('/')[0] in shown:      # one line per instrument: its hardest scored difficulty
            continue
        shown.add(key.split('/')[0])
        late = t['timing']['offset_ms']
        parts.append('%s F1@50 %.3f (metronome %.3f) @100 %.3f (%.3f) dens x%s, notes %s' % (
            key, t['onset_50ms']['f1'], t['metronome']['onset_50ms']['f1'], t['onset_100ms']['f1'],
            t['metronome']['onset_100ms']['f1'], t['density_onsets_per_s']['ratio_cand_ref'],
            'off by no one constant' if late is None else '%+.1f ms' % late))
        fast = t['fast_runs']
        if fast:
            parts[-1] += ', fast runs x%s placed %.3f (evenly spread %.3f)' % (
                fast['notes']['ratio_cand_ref'], fast['placement_25ms']['f1'], fast['placement_25ms']['even'])
    if tempo.get('beat_f1_70ms'):
        parts.append('beatF1 %.3f err %.1f ms' % (tempo['beat_f1_70ms']['f1'], tempo['beat_median_abs_err_ms']))
    cs = out['cand_scan']
    parts.append('playable %s, %d chart issues' % (cs['playable'], cs['n_chart_issues']))
    if any(flips.values()):
        parts.append('disco-flipped drum notes read as heard: %(ref)d ref, %(cand)d cand' % flips)
    if missing:
        parts.append('missing %s' % ','.join(missing))
    out['summary'] = ' | '.join(parts)
    if a.windows:
        low = []
        for key in sorted(tracks, key=lambda s: (INSTRUMENTS.index(s.split('/')[0]), DIFFS.index(s.split('/')[1]))):
            lw = tracks[key]['windows_100ms']['lowest']
            if key.split('/')[1] == 'expert' and lw:
                low.append('%s %.3f at %d:%04.1f (metronome %s)' % (
                    key, lw['f1'], lw['start_s'] // 60, lw['start_s'] % 60,
                    '-' if lw['metronome'] is None else '%.3f' % lw['metronome']))
        out['summary_windows'] = 'lowest %g-s window F1@100: %s' % (a.windows, ', '.join(low) or 'none')
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    with open(a.out, 'w') as f:
        json.dump(out, f, indent=1, default=float)
    print(out['summary'])
    if a.windows:
        print(out['summary_windows'])
    return out


if __name__ == '__main__':
    main()
