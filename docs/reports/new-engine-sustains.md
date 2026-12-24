# Does the shortest-sustain rule take away sustains a human would chart?

2026-12-24. Code: the branch at 78d27a5, unchanged. Bars: BRIEF.md, fixed before the numbers.

## Verdict: cannot tell. By the bars, the rule stays.

Of the engine's sustains that the rule makes plain and that have a human partner, the human sustains **0.600, 95 % interval
[0.413, 0.792]: 753 of 1,255**, 24 songs, seed 1. The share is exactly on the 60 % bar (753 / 1,255 = 0.6), but the interval's low
end is not over 50 %. Seed 2: 0.643 [0.467, 0.801], 879 of 1,367: also cannot tell.

"Without a partner", left out: 208 of the 1,463 made plain (seed 2: 240 of 1,607).

What 24 songs can show: the interval is about 0.19 either way (standard error 0.105, from the same resampling). The low end passes 50 %
only from a share of about 0.69; a true share has to be about 0.79 to be told from 0.50 four times in five (0.50 + 2.8 standard errors).

## The rule

`quantize.sustain_kept`: on Expert a sustain stays only if it is at least **0.75 beat and at least 200 ms** long. The beat is the engine's own. On
these songs that is a median of 356 ms, up to 750 ms (f24); the 200 ms decides only above 225 BPM (f19).

What else shortens or drops a sustain on a placed part:
- **The cut before the next note**, made first: a sustain ends at least 1/4 beat and at least 85 ms before the next note. So a note whose
  next one is under 1 beat away can never hold a sustain (1,005 of the 1,255; the human sustains 590 of them). Of the 1,463, 1,168 were too short as the engine wrote them; 295 only
  after this cut.
- The clip at the audio's end (in the measurement; it changed no count here: every total equals the quantizer's own).
- The silent-stem trim and the 20 ms spacing drop whole notes, not sustains. The trim was not run (it needs the stems); no note was lost to spacing.

## How

`measure.py` sends each engine chart through the worktree's own code for a part with `"place": "given"`; nothing of the rule is rewritten there.
Human and engine charts are read by the scorer's `scan_notes.cjs` and paired by `score.pair` within 50 ms with the fair test's offsets (all 0.0 ms).
Choices I made: a chord is one note and its sustain is its longest; the share pools notes; the interval draws whole songs (numpy, seed 1, 10,000 draws,
percentiles).

Checks:
- f01 by hand: the engine's chart text has 750 guitar and 656 bass notes, 60 and 50 with a sustain; the reader says the same, and scan-chart's own counts give
  the same note totals (it does not count sustains). The human charts were not opened as text (LIMITS.md): there, songcharter's importer and the scorer's
  reader give the same notes (a chord as one) and sustains on every guitar and bass chart of both sets, and scan-chart's own note counts agree. `check_reader.txt`.
- The six public songs give 279 of 791, the seam report's figure, and the kept sustains equal its finished charts on 11 of 11 parts.
- The rule written again from its text agrees on 9,523 of 9,612 sustains; the other 89 lie on the 0.75 beat line itself (rounding, beats of about 340 ms).

## Beside it (seed 1; not deciding)

| of the engine's sustains, the human also sustains | made plain by the rule | kept by the rule |
|---|---|---|
| all | 0.600 [0.413, 0.792], 753 of 1,255 | 0.778 [0.674, 0.870], 1,914 of 2,461 |
| guitar | 0.552 [0.344, 0.787], 491 of 890 | 0.835 [0.750, 0.888], 1,355 of 1,623 |
| bass (9 songs) | 0.718 [0.487, 0.881], 262 of 365 | 0.667 [0.350, 0.909], 559 of 838 |
| engine length under 1/4 beat | none | none |
| 1/4 to 1/2 beat | 0.450 [0.235, 0.685], 232 of 515 | none |
| 1/2 to 1 beat | 0.753 [0.617, 0.878], 445 of 591 | 0.745 [0.619, 0.871], 1,215 of 1,631 |
| 1 beat and over | 0.510 [0.210, 0.946], 76 of 149 | 0.842 [0.736, 0.915], 699 of 830 |
| six public songs | 0.336 [0.031, 1.000], 79 of 235 | 0.862 [0.661, 0.952], 419 of 486 |

For scale: where the engine itself wrote a plain note, the human sustains 0.066 (1,570 of 23,802).
The public figure is one song: kimochi_warui's guitar is 143 of the 235, 1 of them a human sustain. Seed 2 gives 0.709 [0.110, 0.986], 73 of 103.

**Agreement on sustain or plain, all 27,518 paired notes**

| | agree | sustains in both / only ours / only the human's | F1 on sustains |
|---|---|---|---|
| rule on | 0.896 | 1,914 / 547 / 2,323 | 0.572 |
| shortest-sustain floor off, cut before the next note still on | 0.905 | 2,666 / 1,035 / 1,571 | 0.672 |
| both off, as the engine wrote it | 0.905 | 2,667 / 1,049 / 1,570 | 0.671 |

Floor off minus on: agreement +0.010 [-0.010, +0.026], F1 on sustains +0.100 [+0.046, +0.171] (seed 2: +0.014 [-0.004, +0.032], +0.120 [+0.052, +0.213]). The F1
comparison was added after the first numbers and is no bar.

**Cut before the next note.** Shortened by any amount: 2,142 sustains, 1,889 paired; the human lets it ring over his next note in 72 (0.038 [0.003, 0.086]).
Held past the next note by the engine: 212, 182 paired; the human does so in 39 (0.214 [0.000, 0.608]).

**The humans' own shortest sustain, in their own beats, by chart:** median 0.594, range 0.234 to 0.833 (33 charts; guitar 0.518, bass 0.750). 11 of 33 charts
have none under 0.75 beat and 23 none under 0.5. The 5th percentile's median is 0.750. So a third of the charts look as if they keep a floor like ours, and
most have few sustains under it. Where the rule removed a sustain the human charted, the human's is 0.755 beat at the median; 200 of 753 are under 0.75.

## By song (seed 1)

Human sustain / paired; "shortest" is the human's, in his beats. Seed 2's table is in `raw.txt`.

| part | made plain | kept | shortest | | part | made plain | kept | shortest |
|---|---|---|---|---|---|---|---|---|
| f01 guitar | 25/37 | 13/17 | 0.505 | | f13 guitar | 0/0 | 212/227 | 0.796 |
| f01 bass | 36/39 | 11/11 | 0.500 | | f13 bass | 0/9 | 30/219 | 0.750 |
| f02 guitar | 3/4 | 94/107 | 0.369 | | f14 guitar | 2/14 | 129/150 | 0.531 |
| f03 guitar | 4/9 | 0/0 | 0.359 | | f15 guitar | 55/66 | 9/9 | 0.755 |
| f04 guitar | 0/0 | 47/60 | 0.750 | | f16 guitar | 0/0 | 2/7 | 0.719 |
| f04 bass | 0/0 | 41/48 | 0.667 | | f17 guitar | 65/87 | 135/143 | 0.370 |
| f05 guitar | 46/286 | 15/36 | 0.391 | | f18 guitar | 52/55 | 25/32 | 0.234 |
| f06 guitar | 0/1 | 72/88 | 0.302 | | f19 guitar | 3/11 | 19/22 | 0.667 |
| f07 guitar | 24/36 | 15/16 | 0.625 | | f19 bass | 34/88 | 0/16 | 0.750 |
| f07 bass | 77/88 | 41/41 | 0.750 | | f20 guitar | 42/50 | 91/100 | 0.573 |
| f08 guitar | 14/25 | 15/46 | 0.760 | | f21 guitar | 0/5 | 37/43 | 0.833 |
| f08 bass | 16/27 | 76/106 | 0.573 | | f21 bass | 0/0 | 41/43 | 0.750 |
| f09 guitar | 8/19 | 6/29 | 0.339 | | f22 guitar | 2/3 | 136/158 | 0.500 |
| f10 guitar | 7/11 | 160/173 | 0.594 | | f22 bass | 65/79 | 124/139 | 0.750 |
| f10 bass | 34/35 | 195/215 | 0.594 | | f23 guitar | 14/14 | 38/38 | 0.333 |
| f11 guitar | 59/65 | 32/32 | 0.380 | | f24 guitar | 50/70 | 17/19 | 0.250 |
| f12 guitar | 16/22 | 36/71 | 0.797 | |  | | |  |

## What could make it wrong

- **A few songs carry it.** f05's guitar is 286 of the 1,255, and the human sustains only 46 of them: the engine wrote 384 sustains there, the human 91. Without f05 the
  share is 0.730; without f07, 0.576. Each song one vote: 0.587 (22 songs; 13 at 0.6 or more, 8 under 0.5).
- **The engine's beat is not always the human's.** On 7 songs (f01, f07, f15, f16, f18, f20, f24) it is longer, on five of them twice as long, so there the rule asks for up to 1.5 of the
  human's beats. Those songs give 0.819 (361 of 441), the other 17 give 0.482 [0.289, 0.759] (392 of 814). Seed 2: 0.824 and 0.501. I split them after seeing the
  result: a lead, not a finding. It also means the length rows mix two kinds of beat.
- **The pairing is loose on purpose** (any fret, 50 ms). At 30 ms the share is 0.597, at 100 ms 0.595. Without the 4 songs the fair test flagged as perhaps seen by the engine: 0.607
  [0.393, 0.811].
- **Four of the 33 human charts are .mid** (f07 and f13), where the reader itself drops sustains of about 1/3 beat or less. That can only lower the share.
  It could touch 133 of the 1,255 cases (f07's 124, f13's 9).
- "Sustain" here is yes or no. Whether the lengths agree, or whether such short sustains are nice to play, was not measured. One human chart a song is one person's taste.
- Not run: the silent-stem trim, the lower levels, a finished song folder of any of the 24 songs. Timing scores (F1@50) are not touched: the rule moves no note.

## Files (all in sustains)

`env.sh` (paths), `measure.py` -> `raw.txt`, `run.log`, `rows.csv` (one line a note, labels only); `check_reader.py` -> `check_reader.txt`; `extra.py` -> `extra.txt` and `extra2.py` ->
`extra2.txt` (the checks and the split by beat, written after the first numbers).
