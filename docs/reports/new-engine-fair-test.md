# The fair test: Fretformer 3 against v0.5.0 on 24 songs newer than its weights

2026-12-23 to 24. Rules fixed before any song was charted; the verdict read once, when all 24 were charted by both engines.
Songs are f01 to f24: all first charted by people after the new engine's weights were published. Their names stay private.

## Result

| part | rule's verdict | what decided, new minus v0.5.0 (mean, 95 % interval) | without the 4 flagged songs |
|---|---|---|---|
| guitar | **take the new engine** | hand movement +0.134 [+0.076, +0.191], 24 songs | +0.125 [+0.056, +0.194], 20 songs |
| bass | **take the new engine** | F1@50 +0.173 [+0.086, +0.259], 9 songs | +0.229 [+0.092, +0.366], 5 songs |
| drums | **cannot tell**: hits yes, cymbal names no | pads +0.091 [+0.054, +0.127], 13 songs | +0.089 [+0.050, +0.130], 12 songs |

- Guitar's timing score rose too: F1@50 +0.054 [+0.027, +0.080], 24 songs. Bass's hand movement: +0.215 [+0.106, +0.324], 9 songs.
- Drums' guard on the ride broke: ride kept -0.067 [-0.328, +0.194], 11 songs (allowed: -0.05). Crash kept: +0.340 [+0.067, +0.613], 10 songs.
  F1@50 +0.046 [+0.026, +0.066], 13 songs. By the rules a drummer's ear settles the drums, from pairs that do not say which is which.
- On the public songs measured before, the new engine kept fewer crashes than v0.5.0: two songs made that. Here it keeps many more.

## What was compared

v0.5.0 as published, on a CPU, one take, its defaults. The new engine: autochart's app at the commit the test pinned, its own beats, seeds
1 and 2, its figure the mean of the two. Expert only, both charts read by the same tools (`eval/scorer/feel.py`, `score.py`). "Hand movement"
is an F1 over neighbouring notes: the same kind, moving the same way on the neck as the human's. "Pads" is an F1 over single hits with the
right pad and cymbal. A song is flagged when the new engine's exact frets agree with the human's more than 0.60: more than two people do,
so it may have seen the song. No engine crashed and no song was left out. v0.5.0's own final check refused one good chart (f24), scored
all the same; that fault is fixed on main.

## Checks on the result

Three checks were made after the verdict: one recomputed it, one tried to refute it, one looked at the cymbals.

- **The numbers are right.** Code written from the rules alone gives the same verdicts and the same 578 song figures to three decimals.
  Every chart, song file and script is the one the rules had fixed.
- **The win could not be refuted.** It holds with one seed or the other, any one song left out, the offset fitted again, 30 or 100 ms in
  place of 50, open notes dropped, and the empty stretches of either engine cut out.
- **Bass is a timing win only.** With both notes hit, the direction is right 0.76 of the time for both engines. The rise in its hand score
  comes from the timing.
- **Guitar's timing gain is more of the human's notes, at the same precision** (recall 0.81 to 0.90, precision 0.82 to 0.83). Thinned to
  equal counts, timing is level and the hand still gains: +0.087 [+0.020, +0.153]. In the 10 densest seconds F1 goes from 0.77 to 0.86.
- **The flag for a song the engine may have seen is weak.** The engine's own second run passes it on 7 of 24 guitar songs only. No sign of an
  auto-made human chart was found (tempo maps, notes in silent places), and the hand gain holds without the 4, 8 or 12 songs most like
  the engine's. Without all 13 with any likeness it is +0.072 [-0.019, +0.162]; that cut also takes out songs the engine simply does well.
- **The ride guard rests on one song.** On f08 the new engine plays nearly every ride on the hi-hat (1.00 to 0.06). Without it the ride is
  +0.020. Counted over all hits the two are level (0.65 against 0.64 and 0.68), and the new engine is right more often when it says ride
  (0.74 against 0.54): v0.5.0 keeps rides partly by calling half the crashes ride. Eleven songs can show a ride gap of about 0.36, so a
  guard of 0.05 would break by chance one time in three. The verdict stays as the rules gave it; its cymbal half is weak evidence.
- **Where it goes wrong on the ride**, a whole passage is usually on one wrong lane, so a button that moves a passage could mend it. Two
  thirds of the lost ride hits are single accents outside such passages. v0.5.0's cymbal names mend f08 and little else, and used
  everywhere they take the crash gain away.
- **Repeats:** no loss shown on guitar. On drums the new engine repeats measures a little too often (0.14 of measures, the human 0.10,
  v0.5.0 0.05), mostly by missing a small variation.
- **It can still be poor on a song:** f07's guitar is at 0.51 to 0.55, and f13 has a 22-second hole. Of 48 guitar charts, 2 are more than
  0.05 below v0.5.0 on timing. All five timing losses are songs where it writes at least a tenth more notes than the human.

## Limits

- Nobody has played one of the new engine's charts yet. These are agreements with one person's chart, not fun.
- 9 bass songs, 5 without the flagged ones: a large gap only.
- v0.5.0 ran on a CPU with one take; on the friend's graphics card its take differs from run to run.
- The human charts could themselves have been started from an automatic chart; packages that say so were left out beforehand.

## Song by song (* flagged)

### Guitar
| song | f1_50 v0.5.0 / new | hand v0.5.0 / new | floor v0.5.0 / new | exact lane v0.5.0 / new | lag ms v0.5.0 / new |
|---|---|---|---|---|---|
| f01 | 0.77 / 0.76 | 0.55 / 0.39 | 0.02 / 0.03 | 0.17 / 0.05 | -4.8 / 2.0 |
| f02 | 0.91 / 0.94 | 0.35 / 0.70 | 0.33 / 0.36 | 0.09 / 0.30 | -0.8 / 3.6 |
| f03 | 0.67 / 0.82 | 0.18 / 0.33 | 0.04 / 0.03 | 0.15 / 0.23 | -7.2 / 7.3 |
| f04 * | 0.85 / 0.82 | 0.08 / 0.25 | 0.17 / 0.14 | 0.06 / 0.18 | 4.0 / 4.0 |
| f05 | 0.80 / 0.87 | 0.07 / 0.44 | 0.09 / 0.09 | 0.07 / 0.34 | -0.7 / 10.1 |
| f06 | 0.87 / 0.91 | 0.07 / 0.11 | 0.05 / 0.06 | 0.10 / 0.07 | -8.1 / 1.2 |
| f07 | 0.58 / 0.53 | 0.15 / 0.17 | 0.03 / 0.03 | 0.18 / 0.27 | -13.7 / -4.1 |
| f08 | 0.80 / 0.84 | 0.47 / 0.56 | 0.04 / 0.04 | 0.29 / 0.37 | 4.0 / 19.8 |
| f09 | 0.66 / 0.84 | 0.11 / 0.22 | 0.12 / 0.30 | 0.21 / 0.27 | 0.3 / 5.6 |
| f10 | 0.82 / 0.88 | 0.48 / 0.58 | 0.01 / 0.02 | 0.29 / 0.46 | -1.0 / 6.5 |
| f11 | 0.66 / 0.81 | 0.15 / 0.51 | 0.24 / 0.32 | 0.06 / 0.45 | -8.4 / -0.5 |
| f12 | 0.89 / 0.93 | 0.71 / 0.69 | 0.59 / 0.58 | 0.34 / 0.55 | -12.5 / -16.0 |
| f13 | 0.78 / 0.85 | 0.34 / 0.32 | 0.10 / 0.13 | 0.12 / 0.12 | -18.7 / -4.3 |
| f14 | 0.84 / 0.82 | 0.31 / 0.29 | 0.03 / 0.06 | 0.17 / 0.23 | -6.9 / -8.0 |
| f15 | 0.92 / 0.95 | 0.38 / 0.68 | 0.11 / 0.12 | 0.30 / 0.32 | -5.1 / -0.7 |
| f16 | 0.93 / 0.94 | 0.48 / 0.57 | 0.18 / 0.18 | 0.18 / 0.32 | -6.5 / 4.0 |
| f17 | 0.83 / 0.88 | 0.51 / 0.54 | 0.05 / 0.06 | 0.27 / 0.48 | -14.7 / -7.1 |
| f18 | 0.80 / 0.90 | 0.28 / 0.45 | 0.03 / 0.10 | 0.17 / 0.22 | -15.0 / -3.8 |
| f19 * | 0.82 / 0.87 | 0.31 / 0.54 | 0.16 / 0.23 | 0.27 / 0.60 | -10.9 / 6.5 |
| f20 | 0.80 / 0.94 | 0.28 / 0.56 | 0.18 / 0.23 | 0.29 / 0.35 | -4.7 / -5.5 |
| f21 * | 0.82 / 0.78 | 0.30 / 0.45 | 0.36 / 0.29 | 0.26 / 0.33 | -6.1 / 4.4 |
| f22 * | 0.85 / 0.94 | 0.41 / 0.57 | 0.05 / 0.08 | 0.26 / 0.33 | -7.9 / -2.1 |
| f23 | 0.86 / 0.96 | 0.30 / 0.52 | 0.24 / 0.41 | 0.29 / 0.47 | -2.4 / 6.5 |
| f24 | 0.76 / 0.78 | 0.18 / 0.24 | 0.09 / 0.08 | 0.11 / 0.15 | -16.7 / -2.0 |

### Bass
| song | f1_50 v0.5.0 / new | hand v0.5.0 / new | floor v0.5.0 / new | exact lane v0.5.0 / new | lag ms v0.5.0 / new |
|---|---|---|---|---|---|
| f01 | 0.68 / 0.92 | 0.26 / 0.66 | 0.19 / 0.55 | 0.35 / 0.34 | -4.4 / 2.3 |
| f04 * | 0.83 / 0.98 | 0.56 / 0.88 | 0.48 / 0.78 | 0.31 / 0.64 | 2.7 / 3.8 |
| f07 | 0.43 / 0.81 | 0.05 / 0.27 | 0.03 / 0.20 | 0.34 / 0.31 | -13.6 / -4.6 |
| f08 | 0.80 / 0.88 | 0.45 / 0.46 | 0.12 / 0.16 | 0.46 / 0.48 | 6.7 / 21.0 |
| f10 | 0.68 / 0.92 | 0.20 / 0.43 | 0.07 / 0.13 | 0.23 / 0.23 | -1.4 / 6.2 |
| f13 | 0.61 / 0.81 | 0.22 / 0.44 | 0.20 / 0.43 | 0.32 / 0.45 | -18.7 / -5.6 |
| f19 * | 0.86 / 0.89 | 0.46 / 0.51 | 0.29 / 0.36 | 0.41 / 0.45 | -11.3 / 8.0 |
| f21 * | 0.78 / 0.97 | 0.41 / 0.80 | 0.27 / 0.52 | 0.53 / 0.63 | -6.3 / 4.5 |
| f22 * | 0.81 / 0.85 | 0.48 / 0.56 | 0.18 / 0.22 | 0.45 / 0.65 | -7.1 / -1.8 |

### Drums
| song | f1_50 v0.5.0 / new | pads v0.5.0 / new | hihat kept v0.5.0 / new | ride kept v0.5.0 / new | crash kept v0.5.0 / new | repeats kept v0.5.0 / new | extra repeats v0.5.0 / new |
|---|---|---|---|---|---|---|---|
| f01 | 0.93 / 0.96 | 0.73 / 0.87 | 0.88 / 1.00 | 0.20 / 0.32 | 0.25 / 0.93 | 0.00 / 0.00 | 1.0 / 11.0 |
| f02 | 0.95 / 1.00 | 0.83 / 0.90 | 0.83 / 0.87 | 0.43 / 0.17 | 0.61 / 0.75 | 0.60 / 1.00 | 2.0 / 7.0 |
| f03 | 0.77 / 0.83 | 0.34 / 0.55 | 0.95 / 1.00 | 0.00 / 0.00 | - | 0.16 / 0.56 | 0.0 / 6.5 |
| f07 | 0.85 / 0.92 | 0.76 / 0.85 | 0.95 / 0.94 | 0.44 / 0.85 | 0.78 / 0.38 | 0.00 / 0.00 | 0.0 / 2.5 |
| f08 | 0.90 / 0.98 | 0.78 / 0.78 | 0.98 / 0.99 | 1.00 / 0.06 | 0.12 / 0.91 | 0.00 / 0.78 | 0.0 / 26.0 |
| f10 | 0.87 / 0.89 | 0.71 / 0.80 | 0.97 / 0.94 | 0.42 / 0.94 | 0.51 / 0.87 | 0.00 / 0.77 | 2.0 / 10.0 |
| f12 | 0.98 / 0.97 | 0.87 / 0.90 | 0.76 / 0.91 | 0.94 / 0.89 | 0.23 / 0.69 | 0.22 / 0.78 | 3.0 / 7.5 |
| f13 | 0.96 / 0.97 | 0.91 / 0.93 | 1.00 / 1.00 | - | 0.03 / 0.15 | - | 15.0 / 0.0 |
| f14 | 0.96 / 0.98 | 0.86 / 0.90 | 0.90 / 0.89 | 0.84 / 0.89 | 0.63 / 0.64 | 0.33 / 0.50 | 2.0 / 6.0 |
| f15 | 0.93 / 0.98 | 0.83 / 0.92 | 0.88 / 0.98 | 0.95 / 0.63 | 0.13 / 0.93 | - | 0.0 / 4.0 |
| f18 | 0.90 / 0.98 | 0.67 / 0.80 | 0.15 / 0.70 | 0.62 / 0.51 | 0.37 / 0.81 | 0.00 / 0.80 | 0.0 / 3.0 |
| f21 * | 0.97 / 0.99 | 0.85 / 0.96 | 1.00 / 1.00 | - | - / 0.82 | 0.23 / 0.54 | 26.0 / 21.5 |
| f23 | 0.88 / 0.98 | 0.56 / 0.72 | 0.01 / 0.21 | 0.21 / 0.04 | - | 0.00 / 0.00 | 0.0 / 0.0 |
