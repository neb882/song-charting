# Order 4: shuffles keep their swing (branch shuffle-swing)

Commits 73c2232 (quantize.py, tests), 2113558 (DESIGN 2.6), on main 49c751a. Not closed: the golden diff and the real
shuffle are still to do (the orchestrator's and the owner's).

## What changed

`estimate_offset` takes the part's rules. It measures the phases at the 1/12-note level (a third of a beat) as well as
at the 16th level, and reads the offset there when that level is clearly more concentrated and the rules have triplet
slots. `quantize_part` and `quantize_song` pass their own rules. New: `QuantizeRules.offset_triplet_margin` = 0.05.

## Two departures from the order

1. **0.05 stays, but against c16^(9/16), not c16.** (c16, c12: the two levels' concentrations.) Timing jitter lowers a
   level's concentration by exp(-k^2 x const), k lines a beat, so a part of plain quarters is always more concentrated
   at the 12ths; c16^(9/16) is exactly what it shows there. Against c16 itself:
   - plain quarters go over +0.05 at 200 BPM with 10 and 15 ms of jitter (up to +0.12 and +0.19);
   - with a 30 to 55 ms lag at 200 BPM, 27 % of those runs then got an offset more than 10 ms wrong (main: none), since
     half a 1/12 is 50 ms there and the sign flips. Two sparse patterns: 13 % and 40 % at 15 ms of jitter;
   - on the references' grids doubled, five straight parts passed +0.05 and two offsets changed (Take Me Out's bass
     onsets, 0 to +19.3 ms; All the Small Things' drum stem, by 0.2 ms). With the power none passes; only Creep's human guitar does (+0.28), 0 to -0.9 ms.
   The rule is stricter than the order's, so it can only change fewer parts.
2. **The no-triplet condition does not reach `assemble._offset`.** That is the production path. It calls
   `estimate_offset(times, tempo, pad)` with no rules, and assemble.py is other orders' file, so I left it alone. The
   default rules have triplet slots, so the fix works there for every part. The one part without triplet slots, the bass
   on a doubled grid, may therefore read its offset at the 12ths, against the order's wording. Measured on made-up bass
   parts at 86 to 105 BPM on a doubled grid: straight parts the same, except quarters with 50 ms of jitter (4 of 60 runs
   differ, notes off unchanged at 13.3 %); a shuffle's offset is right instead of 19 to 45 ms wrong, and 50 % of its notes
   are off either way, as 8th slots cannot hold it. To honour the wording: pass `octave` to `_offset` and
   `part_rules(part, octave)` to `estimate_offset`. `offset_map`'s docstring still says only 16th-note phases.

## Results

Made-up parts, exact tempo map, 60 s each. Shuffles: 90 to 140 BPM by 10, lag -5 to +20 ms by 5, 10 seeds = 360 runs a
row. Share of notes more than 20 ms off, mean (worst run); then runs under 5 %.

| part | jitter | main | branch | runs under 5 % |
|---|---|---|---|---|
| shuffle | 5 ms | 28.7 (50) | 0.0 (0.0) | 39 % -> 100 % |
| shuffle | 10 ms | 28.2 (50) | 1.7 (3.3) | 27 % -> 100 % |
| shuffle + a triplet each 4th | 5 ms | 13.0 (56) | 0.0 (0.0) | 64 % -> 100 % |
| shuffle + a triplet each 4th | 10 ms | 22.9 (56) | 2.1 (5.2) | 31 % -> 93 % |
| shuffle, 40% plain quarters | 5 ms | 0.2 (1) | 0.1 (0.8) | 100 % -> 100 % |
| shuffle, 40% plain quarters | 10 ms | 6.5 (17) | 1.6 (5.2) | 47 % -> 98 % |
| shuffle half, quarters half | 5 ms | 0.0 (0) | 0.0 (0.0) | 100 % -> 100 % |
| shuffle half, quarters half | 10 ms | 4.1 (12) | 1.2 (5.0) | 68 % -> 98 % |
| shuffle half, straight 8ths half | 5 ms | 0.0 (0) | 0.0 (0.0) | 100 % -> 100 % |
| shuffle half, straight 8ths half | 10 ms | 1.6 (5) | 1.6 (5.1) | 98 % -> 98 % |
| 12/8 | 5 ms | 8.1 (55) | 0.0 (0.0) | 71 % -> 100 % |
| 12/8 | 10 ms | 18.6 (59) | 3.8 (8.3) | 23 % -> 73 % |
| swung pickups only (1 beat in 8) | 5 ms | 11.2 (11) | 11.2 (11.5) | 0 % -> 0 % |
| swung pickups only (1 beat in 8) | 10 ms | 11.2 (11) | 11.2 (11.5) | 0 % -> 0 % |

- "Pure shuffles under 5 %": holds in all 360 runs at 5 ms and all 360 at 10 ms.
- 12/8 improves but misses 5 % in 27 % of the runs at 10 ms of jitter. What is left was not traced.
- One swung beat in 8 is unchanged and stays off: by the triplet rule's own text a lone swung note never goes triplet
  (`triplet_min_notes` 2, `triplet_bridge` 3). Not changed here.

Real engines on the skeptic's rendered shuffles, exact beats, through `assemble._offset`:

| engine | main | branch |
|---|---|---|
| bass, shuffle 100 BPM | -27.1 ms; 0 of 97 swung notes on 2/3 | -2.1 ms; 97 of 97 |
| bass, shuffle 125 BPM | -21.5 ms; 0 of 121 | -1.5 ms; 121 of 121 |
| bass, 12/8 at 110 | 0.0 ms, all right | -0.6 ms, all right |
| guitar, shuffle 110 BPM, 14.8 s, 72 notes | 0.0 ms (not trusted) | -5.1 ms, same slot counts |

The guitar engine wrote about as many notes on 1/3 as on 2/3 there; that is its transcription, not the offset.

**Straight parts.** 8ths, 16ths (full and thinned), gallops both ways, 3-3-2, dotted, 8ths with a triplet beat in 4 or 8,
quarters with a rare 16th or 8th: 0 of 224 runs differ from main's own function in each of 36 rows (80 to 200 BPM, lag -20
to +45 ms, jitter 5, 10, 15 ms). Closest to flipping (needs +0.05): plain quarters +0.006, next -0.052.

**The six references**, on real grids from their cached drum stems. 38 onset lists: guitar and drum stem onsets (6
songs), the bass engine's raw onsets and ADTOF's peaks at one threshold (5 songs), human Expert note times. Every offset
is the same as main's and every guitar-rule tick list is the same. Largest c12 - c16^(9/16):

| song | largest | part |
|---|---|---|
| creep | -0.359 | bass engine |
| take_me_out | -0.379 | bass engine |
| all_the_small_things | -0.434 | bass engine |
| drunk_drivers | -0.488 | drum stem |
| kimochi_warui | -0.534 | bass engine |
| lucretia | -0.576 | bass engine |

So the closest is 0.41 from flipping. Against c16 itself the closest is -0.156 (creep's bass), 0.21 away.

## Tests and planted faults

`tests/test_quantize.py`: 92 passed. `tests/test_assemble.py -k halved_grids_offset`: 1 passed; a wider selection of that
file hit my 115 s limit with no result, so CI is the check there. Faults planted in a copy:

| fault | caught by |
|---|---|
| 12th level never used (main) | keeps_its_swing, without_triplet_slots, very_late_or_early |
| always used | straight_parts_offset and nine others |
| margin on c16 itself (the order's rule) | jitter_alone, straight_parts_offset |
| margin 0.5 | keeps_its_swing and three others |
| margin -0.3 | straight_parts_offset, jitter_alone |
| no-triplet rule ignored | without_triplet_slots |
| quantize_part drops its rules | without_triplet_slots |
| quantize_song drops its rules | without_triplet_slots |
| residual taken to 16th lines | keeps_its_swing, without_triplet_slots, very_late_or_early |
| the 16th level's concentration returned | without_triplet_slots |
| wrong sign of the 1/12 phase | not caught at first; test_a_very_late_or_early_shuffles_offset_is_found added, now caught |

The scan of the added lines found 0. CI: see the end.

## Not done, not measured

- The golden charts and a real shuffle before and after. No real recording of a shuffle was measured.
- The guitar engine's own takes on the references (none cached here; the stems' onsets stand in), and a real doubled song.
- Light swing and swung 16ths (no slot). assemble-8 (not part of this build).

Scripts and outputs (on the dev machine, not kept) (a: shuffles, b: straight, c: references, d: fast quarters on the order's rule, e: margin
forms, g: engines and doubled bass, mut: planted faults).

## CI

Run 51495882721 on 2113558, https://github.com/neb882/song-charting/actions/runs/51495882721: success, the linux and
the windows job. This order adds no CI hook; its tests run in the suite.

## Review fixes

Commits a85ddb3 (quantize.py, tests) and b27ed0a (DESIGN 2.6). assemble.py is untouched: another open branch
(keep-earlier) edits it.

### swing-1 (light swing scrambled): fixed

The 1/12 level now also has to fit. The part is snapped under both offsets (each only if `applies` trusts it, else no
offset), and the 1/12 one is kept when its mean squared snap error is at most 3/4 of the 16th level's
(`offset_triplet_fit`), or no larger (to (1 ms)²) and within `sigma_s`, 20 ms RMS.
- The finding's plain "smaller error wins" left 80 BPM at 0.60 5 ms worse than main and 70 BPM 6 ms worse. My bar, set
  before the threshold: no cell of tempo and swing with its upbeats over 1 ms further from where they were played than
  main's. 0.85 missed it (+1.8 ms at 70 BPM, 0.61); 0.75 holds. 0.75 alone put the offset of a shuffle with plain
  quarters every other beat up to 3 ms off, against that test's 2 ms, hence the second clause.
- Checked on two sets of seeds not used to choose it (500 on, 700 on), swings 0.55 to 0.62, 70 to 140 BPM, 5 and 10 ms of
  jitter: worst cell 0.2 ms over main. Mean ms from where the upbeats were played, share on the commonest slot, 5 ms jitter:

| BPM, swing | main | branch before | now |
|---|---|---|---|
| 70, 0.59 | 77, 100 % | 114, 64 % | 77, 100 % |
| 80, 0.59 | 68, 100 % | 94, 57 % | 68, 100 % |
| 100, 0.59 | 54, 100 % | 64, 49 % | 54, 100 % |
| 80, 0.60 | 80, 86 % | 96, 65 % | 80, 86 % |
| 90, 0.60 | 67, 91 % | 72, 44 % | 67, 91 % |
| 120, 0.60 | 50, 100 % | 37, 85 % | 45, 95 % |
| 80, 0.61 | 82, 72 % | 77, 50 % | 76, 56 % |
| 100, 0.61 | 55, 75 % | 40, 84 % | 41, 83 % |
| 80, 0.62 | 71, 70 % | 46, 82 % | 47, 81 % |

  Left as it is: from 0.605 at 90 BPM and 0.61 at 80 the upbeats end nearer on average but on more mixed slots than main's.
- The shuffle gains stay: the first table's shuffle, shuffle + triplet and 12/8 rows, same 360 runs, mean and worst
  the same to 0.1; pure shuffles under 5 % in every run. On seeds 700 on, 97 % of 120 pure-shuffle runs at 10 ms are
  under 5 % (worst 5.2 %), with the fix and without it: so "all 360" above was partly those seeds.
- Straight parts: 0 of 224 runs differ from main in each of the 36 rows. References: output identical to the
  first build's, every offset main's. Rendered bass shuffles: 218 of 218 swung notes on 2/3 still.

### swing-2 (sign flip of a fast late part): fixed for parts with plain quarters, not for pure shuffles

When the offset a whole 1/12 across zero puts more than 1.5 times as many onsets on beat lines and is within 60 ms, it is
taken. A coarser phase, as the finding suggests, cannot do it: a shuffle's beat-level phase is exactly on the tie. Both
signs of lag, 185/200/220 BPM, 8 ms of jitter; notes over 20 ms off, share of runs with an offset over 10 ms wrong:

| part, lag | main | branch before | now |
|---|---|---|---|
| quarters + a triplet beat in 16, 55 ms | 1.6 %, 0 % | 84.5 %, 100 % | 1.6 %, 0 % |
| ... in 8, 55 ms | 2.4 %, 0 % | 72.3 %, 100 % | 2.3 %, 0 % |
| ... in 4, 55 ms | 4.0 %, 0 % | 54.2 %, 100 % | 3.7 %, 0 % |
| shuffle every other beat, 55 ms | 32.6 %, 29 % | 83.5 %, 100 % | 2.0 %, 0 % |
| pure shuffle, 50 ms | 76.4 %, 100 % | 40.8 %, 50 % | 12.7 %, 21 % |
| pure shuffle, 55 ms | 78.7 %, 100 % | 75.1 %, 100 % | 26.6 %, 50 % |
| 12/8, 55 ms | 86.3 %, 100 % | 8.5 %, 100 % | 8.5 %, 100 % |
| shuffle, half its downbeats left out, 45 ms | 83.1 %, 100 % | 11.9 %, 8 % | 25.9 %, 33 % |

Open: a pure shuffle or 12/8 past half a 1/12 looks the same either way. The last row is worse than the branch before,
better than main: more upbeats than downbeats reads as a part a 1/12 off. Both need 167 BPM or more and 45 ms or more.

### swing-3 (the rules do not reach assemble): DESIGN corrected, code left

DESIGN 2.6 now says `assemble._offset` measures with the default rules, so the bass on a doubled grid can be read at the
1/12 level. The code change belongs in assemble.py, which keep-earlier is editing. Measured again, made-up bass parts on
a doubled grid, 60 runs a row: 8ths, 16ths, quarters and gallops all the same (before: 4 quarter runs differed); a
shuffle's offset 0.2 ms wrong instead of 45, half its notes off either way. To finish it after that merge: pass
`part_rules(part, octave)` through `_offset`, with a test on `_offset`.

### Tests and planted faults (tests/test_quantize.py, 103 passed; test_assemble -k halved_grids_offset, 1 passed)

| fault | caught by |
|---|---|
| no fit test (swing-1) | light_swings_upbeats |
| any smaller error is enough | light_swings_upbeats, slow_shuffle_with_no_lag |
| no 20 ms clause | keeps_its_swing, slow_shuffle_with_no_lag |
| no 1 ms slack | slow_shuffle_with_no_lag |
| fit test reversed | light_swings_upbeats and five others |
| an offset too large to apply compared as if applied | not caught at first; too_large_to_apply added, now caught |
| no step across zero (swing-2) | keeps_its_sign |
| always stepped | keeps_its_sign, fewer_downbeats |
| stepped the wrong way; wrong third counted | keeps_its_sign |
| no 60 ms limit on the step | fewer_downbeats |
| ratio 1; ratio 3 | fewer_downbeats; keeps_its_sign |
| 1/12 level never used (main) | keeps_its_swing, light_swings_upbeats and five others |
| margin on c16 itself; margin always passed | jitter_alone, straight_parts_offset |
| no-triplet rule ignored | no longer caught once the fit test was in; without_triplet_slots extended, now caught |

The first table's other faults (margin 0.5, margin -0.3, quantize_part or quantize_song dropping its rules, the residual
to 16th lines, the 16th level's concentration returned, the 1/12 phase's sign) were planted again: all caught.

CI: run 51511680582 on b27ed0a, https://github.com/neb882/song-charting/actions/runs/51511680582: success, linux and
windows. (The run on a85ddb3 was cancelled by that push.) The scan of the added lines (270) found 0.

Not done: the golden charts, a real shuffle or a real light swing, any real song above 167 BPM.
