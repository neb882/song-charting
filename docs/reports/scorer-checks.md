# scorer-checks: the measuring tools check the right things (audit order 11)

Branch `scorer-checks`, from main e0a90c0. Merged after the fair test of the two engines was read, since its scorer had to stay fixed until then. Last commit 5bd98a5 (see Review fixes at the end). Before the review, at a454dd6, CI: linux and windows
green on a454dd6, https://github.com/neb882/song-charting/actions/runs/51542080093 (linux 38.6 min; suite: 1725 passed, 5
skipped, 1162 s; all 8 Linux hooks passed; windows 37 s). The clip's known answer was checked in it four times, in 30-install.sh
and three times in 50-e2e.sh: 120.00 BPM, drums F1 0.996, kick 0.983, snare and bass 1.000, 10.1 ms early, guitar 23 (the
longer second clip: kick 0.985, 10.5 ms early; its guitar count of 34 has no known answer and is only printed).
The run on f936200 was superseded and not read to its end.

## Commits

- 8b868b8 Tests: score.py against hand-worked answers, and the planted faults as a script
- 7966feb Scorer: disco flips are resolved once, where the notes are read
- 4d5943c Scorer: a note is compared with its nearest partner, the constant offset found first and printed
- e2a25c6 Scorer: a metronome's F1 beside every F1
- 12e8dfc Scorer: fast runs in two numbers, how many notes and whether they are in place
- 46bb403 Golden diff: a part that got worse exits 1, expected to change or not
- ee96d18 CI: the clip's chart is checked against the clip's own answer
- f936200, 68fb4bb, a454dd6 Docs (eval/README.md, DESIGN 3.1, 3.4, 3.6, the timing item of M5-99)
- 61ce9dc Baseline: the six songs' charts of f1b5934, read by today's scorer (its own commit)

## What changed, and the test that covers it

1. **Tests first.** `tests/test_scorer.py`: a made-up song (guitar, bass, pro drums with a disco section, irregular gaps,
   a fast run) and edited copies of its chart, each with its whole answer worked out by hand. Before the fixes five rows
   were wrong and marked so; all pass now and no mark is left. `eval/scorer/plant_faults.py` plants one fault at a time in
   a copy of the checkout and runs the tests there; `test_every_kept_fault_can_still_be_planted` (41 cases) fails when a fault's text is
   no longer in the code, so the script cannot go stale unseen.
2. **Disco flips** are resolved in `scan_notes.cjs`; the written pad stays beside (`rawType`, `rawFlags`), the count is
   printed. feel.py's own `heard()` is gone. Covered by the disco rows in test_scorer.py and three planted faults.
3. **Pairing.** The constant offset is found first (`constant_offset`: +-120 ms in 5-ms steps, most onsets within 25 ms,
   then the median), printed as its own number, and taken off for exact lanes, direction, note state, cymbals and fast
   runs only. Pairs are then feel.py's `pair` (nearest first, 50 ms, none crossing), moved to score.py with `lag`, `moves`
   and `EPS` and imported by feel.py. `match()` stays for counting. `timing` (offset, median, slope, spread, pairs)
   replaces `timing_err_ms_matched100`; stress.py and scorecard.py read it.
   `test_the_constant_is_found_among_missing_wrong_and_loose_notes` and the offset rows.
4. **The metronome** beside every F1@50 and F1@100, each window's F1, feel.py's line, golden's report and the stress table:
   the better of 8ths and 16ths on the human's own tempo map, called the best case for a chart that hears nothing.
5. **Fast runs** (8 or more human onsets, 125 ms apart at most): notes ratio and 1-s peak; F1@25 with the offset taken off,
   beside that of as many notes spread evenly over the same stretches.
6. **golden diff**: WORSE (a pooled F1@50 of a part and difficulty, or the pooled beat F1, down more than 0.002) exits 1,
   named by --expect or not; `--accept-drop guitar:expert=0.01` lets a meant fall through and report.json keeps it; a pass
   prints what the expected parts did; a F1 that moved on unchanged notes is named; two runs scored by different scorers
   say so, and the new `golden rescore RUN` brings the older one up to date. `tests/test_golden.py` (46).
7. **CI's clip**: make_clip.py writes `<clip>.json`; `check_gate.py FOLDER ANSWER.json` wants F1@50 of 0.95 on drums, kicks,
   snares and bass, the median under 30 ms, the tempo within 0.5 BPM, and exactly 23 Expert guitar onsets. Used by
   30-install.sh, 50-e2e.sh's `chart()` and the install canary. `packaging/ci/test_ci.py`. Measured before the bar was
   set, on a chart made here: 120.00 BPM, drums 0.996, kick 0.983, snare 1.000, bass 1.000, 10.1 ms early, guitar 23.

## Done when

- **Planted faults: 41 of 41 caught** at a454dd6 (list below; 15 more were added in the review, all caught), the audit's included.
- **A human chart against itself:** 1.0 (or 0 ms, or the same count) on all 1,973 values that score.py gives, over the 52
  tracks of the six songs, all difficulties, `--windows 30` included; take_me_out has 248 disco-flipped notes in it.
  feel.py on the human charts against themselves: the same (run at step 2 and 3).
- **Old and new numbers:** the table below. The baseline is renewed in its own commit, 61ce9dc.
- **golden diff:** a run against itself: "no UNEXPECTED change", exit 0. A copy with every other guitar onset removed,
  `--expect guitar`: `WORSE: guitar expert pooled F1@50 0.8527 -> 0.5624` (and hard, medium, easy), exit 1; it was exit 0
  before. With `--accept-drop guitar=0.4`: exit 0, the fall named.

## Old and new numbers (Expert; `old -> new` where it moved)

Charts: golden/wave1b (main at f1b5934). Old: that run's own scores/, by main's score.py. New: `golden rescore` of a copy.

| song | part | F1@50 | metronome @50 | F1@100 | metronome @100 | exact lanes | lane direction | strum/HOPO/tap state | cymbal/tom | timing error, ms (old: median of the +-100 ms match; new: of the pairs) | constant offset ms | fast runs: ratio | placed @25 (even) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kimochi_warui | guitar | 0.827 | 0.864 | 0.827 | 0.864 | 0.071 | 0.717 | 0.755 | - | -30.1 | -30.1 | - | - |
| kimochi_warui | bass | 0.758 | 0.297 | 0.758 | 0.297 | 0.402 | 0.869 | 0.969 | - | -29.1 | -29.1 | - | - |
| kimochi_warui | drums | 0.977 | 0.889 | 0.977 | 0.889 | 0.380 | 0.927 | - | 0.976 | -30.3 | -30.3 | - | - |
| drunk_drivers | guitar | 0.785 | 0.773 | 0.791 | 0.775 | 0.117 -> **0.115** | 0.576 -> **0.568** | 0.966 -> **0.966** | - | -10.4 -> **-10.4** | -10.5 | - | - |
| take_me_out | guitar | 0.909 | 0.774 | 0.916 | 0.774 | 0.150 | 0.667 -> **0.671** | 0.946 -> **0.945** | - | -4.8 -> **-4.9** | -4.9 | - | - |
| take_me_out | bass | 0.912 | 0.769 | 0.932 | 0.769 | 0.466 -> **0.471** | 0.871 -> **0.871** | 0.971 -> **0.970** | - | -4.7 -> **-4.7** | -4.7 | - | - |
| take_me_out | drums | 0.944 | 0.842 | 0.949 | 0.842 | 0.285 -> **0.487** | 0.787 -> **0.894** | - | 0.913 -> **0.997** | -3.8 -> **-4.3** | -4.3 | 0.477 | 0.463 (0.293) |
| all_the_small_things | guitar | 0.971 | 0.931 | 0.971 | 0.931 | 0.185 -> **0.188** | 0.698 -> **0.723** | 0.997 -> **1.000** | - | -1.8 -> **-1.5** | -1.5 | - | - |
| all_the_small_things | bass | 0.735 | 0.924 | 0.749 | 0.924 | 0.284 -> **0.288** | 0.832 -> **0.850** | 0.912 -> **0.904** | - | -2.7 -> **-1.9** | -1.9 | - | - |
| all_the_small_things | drums | 0.962 | 0.890 | 0.962 | 0.890 | 0.488 -> **0.512** | 0.810 -> **0.851** | - | 0.996 | -0.6 -> **-1.2** | -1.3 | 0.951 | 0.975 (0.484) |
| lucretia | guitar | 0.847 | 0.820 | 0.908 | 0.873 | 0.414 -> **0.408** | 0.695 -> **0.694** | 0.572 -> **0.579** | - | 0.1 -> **-2.1** | -2.2 | 0.604 | 0.487 (0.419) |
| lucretia | bass | 0.912 | 0.873 | 0.932 | 0.877 | 0.360 -> **0.358** | 0.742 -> **0.746** | 0.764 -> **0.761** | - | -1.5 | -1.7 | - | - |
| lucretia | drums | 0.968 | 0.828 | 0.986 | 0.832 | 0.850 -> **0.853** | 0.902 -> **0.909** | - | 1.000 | -1.2 -> **-1.3** | -1.5 | 0.700 | 0.471 (0.388) |
| creep | guitar | 0.774 | 0.676 | 0.864 | 0.676 | 0.252 -> **0.274** | 0.900 -> **0.859** | 0.976 -> **0.966** | - | 3.6 -> **-0.2** | -0.1 | 0.665 | 0.401 (0.370) |
| creep | bass | 0.689 | 0.574 | 0.691 | 0.574 | 0.319 -> **0.320** | 0.624 | 0.731 -> **0.730** | - | -1.1 -> **-1.1** | -1.1 | - | - |
| creep | drums | 0.960 | 0.929 | 0.963 | 0.929 | 0.923 -> **0.925** | 0.947 -> **0.946** | - | 1.000 | -0.2 -> **-0.4** | -0.4 | 0.692 | 0.455 (0.400) |

**Every onset F1 (50 and 100 ms), beat F1, density, chord/HOPO/tap/sustain share, jump and star power number is the same**
on all 52 tracks at every difficulty; the metronome, offset and fast-run columns are new. What moved, and why:

- **take_me_out drums** exact lanes 0.285 -> 0.487, direction 0.787 -> 0.894, cymbal/tom 0.913 -> 0.997, snare F1 0.533 ->
  0.981, yellow F1 0.408 -> 0.560: the human's 248 disco-flipped notes were read as written, not as heard. Its Hard, Medium
  and Easy have no flip and move by the pairing alone.
- **Every other exact-lane, direction and state move** (at most 0.024 but for the two next lines): a note is compared with
  its nearest partner within 50 ms, no longer with the first within 100 ms. Proof that the old pairing was the fault: the
  six human charts with 15 % of the notes dropped, 12 % added, 8 ms of jitter and shifted by 0, 30, 58 and -58 ms (24
  charts) should have exact lanes of 1; the old pairing gave 0.9145 on average (worst 0.765), the new 0.9999 (worst 0.998),
  the offset within about 1.1 ms each time.
- **creep guitar** direction 0.900 -> 0.859, exact lanes 0.252 -> 0.274: 142 of its 679 old pairs were 50 to 100 ms apart
  (F1@100 0.864 against F1@50 0.774), 133 of them where the human's next note is on the same fret, so that any neighbour
  agrees. 72 of those 142 notes of ours are now paired with that next note, which is nearer; the other 70 are no longer
  compared (679 pairs, now 609). The old pairs within 50 ms alone give 0.862.
- **all_the_small_things** drums direction 0.810 -> 0.851, exact 0.488 -> 0.512, guitar direction 0.698 -> 0.723: its fast
  drums and even guitar 8ths, a neighbour taken before the note itself.
- **Timing error:** the old median ran over the same wrong pairs (creep guitar 3.6 -> -0.2 ms, lucretia guitar 0.1 -> -2.1).
- **feel.py:** of its 314 numbers on the six songs, 8 moved, all `exact_lane`, which is score.py's own number passed on:
  all_the_small_things bass 0.2842 -> 0.2879, guitar 0.1853 -> 0.1882; creep bass 0.3194 -> 0.3203, guitar 0.2518 -> 0.2742;
  drunk_drivers guitar 0.1165 -> 0.1154; lucretia bass 0.3604 -> 0.3578, guitar 0.4139 -> 0.4082; take_me_out bass 0.4664 ->
  0.4707. The fault proved above is theirs too. None is near feel.py's 0.60 flag. `metronome_50` is a new key.
- **Baseline:** no F1 differs from the baseline of 2026-11-03; 36 of the 72 track hashes do, from the versions between.

What the new columns say: kimochi_warui's guitar and all_the_small_things' bass are below a metronome; kimochi's chart is
30 ms early as a whole on all three parts (unexplained, left open); creep's and lucretia's guitar have 0.60 to 0.67 of the
notes in fast runs, placed little better than an even spread.

### Hard, Medium, Easy

| song | part | F1@50 | metronome @50 | F1@100 | metronome @100 | exact lanes | lane direction | strum/HOPO/tap state | cymbal/tom | timing error, ms (old: median of the +-100 ms match; new: of the pairs) | constant offset ms | fast runs: ratio | placed @25 (even) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| take_me_out hard | guitar | 0.818 | 0.773 | 0.826 | 0.773 | 0.190 -> **0.192** | 0.592 -> **0.591** | 1.000 | - | -5.1 -> **-5.1** | -5.2 | - | - |
| take_me_out hard | bass | 0.861 | 0.751 | 0.868 | 0.751 | 0.492 -> **0.495** | 0.912 -> **0.911** | 0.998 | - | -4.9 | -4.8 | - | - |
| take_me_out hard | drums | 0.968 | 0.955 | 0.976 | 0.955 | 0.351 -> **0.348** | 0.838 -> **0.836** | - | 0.866 | -5.2 -> **-5.1** | -5.2 | - | - |
| all_the_small_things hard | guitar | 0.934 | 0.931 | 0.934 | 0.931 | 0.145 | 0.804 | 1.000 | - | -1.5 | -1.5 | - | - |
| all_the_small_things hard | bass | 0.895 | 0.898 | 0.897 | 0.898 | 0.299 -> **0.298** | 0.864 -> **0.863** | 1.000 | - | -1.9 -> **-1.9** | -1.9 | - | - |
| all_the_small_things hard | drums | 0.939 | 0.923 | 0.939 | 0.923 | 0.415 | 0.595 | - | 0.995 | -1.1 | -1.1 | - | - |
| lucretia hard | guitar | 0.651 | 0.692 | 0.720 | 0.736 | 0.296 -> **0.292** | 0.585 -> **0.595** | 0.760 -> **0.764** | - | -1.0 -> **-1.2** | -1.3 | - | - |
| lucretia hard | bass | 0.694 | 0.743 | 0.712 | 0.746 | 0.367 -> **0.364** | 0.728 -> **0.732** | 0.804 -> **0.801** | - | -1.4 | -1.6 | - | - |
| lucretia hard | drums | 0.874 | 0.754 | 0.886 | 0.755 | 0.799 -> **0.802** | 0.879 -> **0.889** | - | 1.000 | -1.4 -> **-1.4** | -1.6 | - | - |
| creep hard | guitar | 0.831 | 0.758 | 0.833 | 0.758 | 0.304 -> **0.305** | 0.857 -> **0.857** | 0.961 -> **0.961** | - | 0.0 -> **0.1** | 0.1 | - | - |
| creep hard | bass | 0.694 | 0.579 | 0.696 | 0.579 | 0.331 -> **0.332** | 0.642 | 0.825 -> **0.825** | - | -0.8 -> **-0.8** | -0.8 | - | - |
| creep hard | drums | 0.922 | 0.973 | 0.925 | 0.973 | 0.881 -> **0.883** | 0.878 -> **0.877** | - | 1.000 | -0.1 | -0.1 | 0.385 | 0.333 (0.283) |
| take_me_out medium | guitar | 0.722 | 0.637 | 0.727 | 0.637 | 0.273 -> **0.269** | 0.617 -> **0.610** | 1.000 | - | -4.9 -> **-4.9** | -5.0 | - | - |
| take_me_out medium | bass | 0.825 | 0.591 | 0.830 | 0.591 | 0.637 -> **0.634** | 0.857 -> **0.855** | 1.000 | - | -5.1 -> **-5.1** | -5.1 | - | - |
| take_me_out medium | drums | 0.858 | 0.809 | 0.861 | 0.809 | 0.427 -> **0.428** | 0.580 -> **0.583** | - | 0.760 | -4.6 -> **-4.6** | -4.6 | - | - |
| all_the_small_things medium | guitar | 0.971 | 0.603 | 0.971 | 0.603 | 0.211 | 0.804 | 1.000 | - | -1.7 | -1.7 | - | - |
| all_the_small_things medium | bass | 0.932 | 0.605 | 0.932 | 0.605 | 0.330 | 0.766 | 1.000 | - | -1.9 | -1.9 | - | - |
| all_the_small_things medium | drums | 0.928 | 0.685 | 0.928 | 0.685 | 0.458 | 0.745 | - | 0.994 | -1.6 | -1.6 | - | - |
| lucretia medium | guitar | 0.587 | 0.474 | 0.637 | 0.493 | 0.260 -> **0.264** | 0.536 -> **0.530** | 1.000 | - | -1.9 -> **-1.6** | -1.6 | - | - |
| lucretia medium | bass | 0.761 | 0.558 | 0.777 | 0.560 | 0.447 -> **0.449** | 0.738 -> **0.744** | 1.000 | - | -1.7 -> **-1.7** | -2.0 | - | - |
| lucretia medium | drums | 0.914 | 0.604 | 0.928 | 0.605 | 0.750 -> **0.758** | 0.769 -> **0.781** | - | 1.000 | -1.6 | -1.8 | - | - |
| creep medium | guitar | 0.795 | 0.752 | 0.798 | 0.752 | 0.420 -> **0.421** | 0.916 -> **0.915** | 1.000 | - | 0.8 -> **0.8** | 0.8 | - | - |
| creep medium | bass | 0.661 | 0.597 | 0.664 | 0.597 | 0.431 -> **0.429** | 0.595 | 1.000 | - | -1.2 -> **-1.2** | -1.2 | - | - |
| creep medium | drums | 0.825 | 0.977 | 0.829 | 0.977 | 0.904 -> **0.906** | 0.922 -> **0.922** | - | 1.000 | -0.1 -> **-0.1** | -0.0 | - | - |
| take_me_out easy | guitar | 0.523 | 0.471 | 0.530 | 0.471 | 0.429 -> **0.430** | 0.779 -> **0.771** | 1.000 | - | -6.3 -> **-6.4** | -6.4 | - | - |
| take_me_out easy | bass | 0.764 | 0.482 | 0.767 | 0.482 | 0.578 -> **0.584** | 0.894 -> **0.892** | 1.000 | - | -7.1 | -7.1 | - | - |
| take_me_out easy | drums | 0.680 | 0.708 | 0.682 | 0.708 | 0.574 -> **0.578** | 0.677 | - | 0.549 | -4.6 | -4.6 | - | - |
| all_the_small_things easy | guitar | 0.647 | 0.596 | 0.647 | 0.596 | 0.451 | 1.000 | 1.000 | - | -1.7 | -1.7 | - | - |
| all_the_small_things easy | bass | 0.642 | 0.605 | 0.642 | 0.605 | 0.527 | 0.727 | 1.000 | - | -2.0 | -2.0 | - | - |
| all_the_small_things easy | drums | 0.926 | 0.677 | 0.926 | 0.677 | 0.252 | 0.429 | - | 0.986 | -1.4 | -1.4 | - | - |
| lucretia easy | guitar | 0.613 | 0.336 | 0.646 | 0.348 | 0.684 -> **0.692** | 0.658 -> **0.660** | 1.000 | - | -1.4 -> **-1.0** | -0.9 | - | - |
| lucretia easy | bass | 0.726 | 0.361 | 0.732 | 0.363 | 0.498 | 0.632 -> **0.630** | 1.000 | - | -1.3 | -1.3 | - | - |
| lucretia easy | drums | 0.732 | 0.554 | 0.744 | 0.554 | 0.614 -> **0.610** | 0.683 -> **0.682** | - | 1.000 | -1.2 -> **-1.1** | -1.2 | - | - |
| creep easy | guitar | 0.704 | 0.528 | 0.704 | 0.528 | 0.712 | 0.914 | 1.000 | - | 0.8 | 0.8 | - | - |
| creep easy | bass | 0.641 | 0.507 | 0.645 | 0.507 | 0.415 -> **0.418** | 0.471 | 1.000 | - | -0.6 -> **-0.7** | -0.7 | - | - |
| creep easy | drums | 0.768 | 0.843 | 0.770 | 0.843 | 0.594 -> **0.596** | 0.598 | - | 1.000 | 0.2 -> **0.2** | 0.2 | - | - |

(drunk_drivers and kimochi_warui have a human Expert chart only.)

## Planted faults (41 of 41 caught at a454dd6, 15 more since: see Review fixes; `eval/scorer/plant_faults.py --list`)

Run in groups by name, each group after its tests passed without a fault; the tree was not run as one piece.

- score.py, the audit's: extra notes cost no precision; the audio's lag added; song.ini's delay ignored; F1@50 matched at
  100 ms; exact lanes always agree; direction always agrees; green and red swapped; kick and snare swapped; cymbals always
  agree; pads matched at 200 ms; beats matched at 200 ms. The first run, before the fixes, missed three; a row was added.
- Pairing, added: first within 100 ms; offset not taken off; offset added; cymbals with the offset left on; an offset found
  where there is none; the offset kept to 5-ms steps; pairs may cross.
- Metronome (4), fast runs (5), disco (3): 8ths alone, 16ths alone, the worse grid, a window's worst; placement at 50 ms,
  offset left on, a gap allowed, the even spread from one place, the ratio upside down; a flip left as written, a noflip
  section flipped, a flipped hi-hat a tom.
- golden (5): a worse F1 passes; WORSE at any fall; a part that is gone left out of the pool; --accept-drop takes any fall;
  a moved F1 on the same notes not noted.
- The clip (6): lead-in left on; no F1 bar; the kick may be any drum; an early chart passes; tempo not checked; guitar count
  not checked.

## Tests run here

test_scorer.py, test_feel.py, test_golden.py: 171 passed in 35 s. test_ci.py and test_eval_stress.py, the affected tests:
32 passed, 1 skipped; test_eval_stress.py whole once after step 3 (passed). Not run here: the full suite (CI's), a golden
run (the orchestrator's; no charting code is touched, `git diff --stat` shows nothing under songcharter/).

## Decisions

- The shared code lives in score.py, because feel.py already imported it. `hand`, `pads`, `cymbals` and `repeats` stay in
  feel.py alone; score.py does not repeat them. feel.py's own pairing still leaves the constant on, as its docstring
  fixes it: changing that would change the fair test's definition.
- Pairs within 50 ms by feel.py's `pair`, not the verdict's mutual nearest within 100 ms: the order says not to build a
  second one, and it was better in the 24 trials (0.9999 against 0.9943).
- No offset (null) when under half of the shorter chart agrees on one shift; then nothing is taken off.
- No metronome beside beat F1 (that grid is the human's own, so always 1.0) nor per-pad F1; no (score - floor)/(1 - floor),
  which the verdict calls noisy. The best-constant-shape null for guitar is feel.py's `floor` and is not repeated.
- The even-spread F1 is the mean over 20 starting places; one place alone gives a lucky or unlucky number.
- WORSE holds for any part, at 0.002. summary.json's format number stays: the new keys are additions.
- The clip's drums and bass are themselves an even 8th grid, so a metronome would pass their F1. Kick and snare are
  checked one by one for that reason, beyond the order.
- 75-update.sh and the Windows check still call check_gate.py without the answer: they test the update and the installer.
- The baseline has six songs, not seven: the owner's test song is not on this machine. eval/baseline/stress is not renewed:
  that needs a stress run. Its old summary compares by F1@50, which did not move, so the stress check still works.

## Not done, not measured

- No stress song, other real song or GPU take was scored with the new tools. No past result was scored again.
- The count of 23 guitar onsets held here and on CI's runner in this run; the canary workflow, which now checks it too, was
  not run.
- Whether kimochi_warui is 30 ms early by our chart or by its charter's sync was not looked at.

## Review fixes

Commits 5a385a9 (golden diff) and 5bd98a5 (tests and planted faults). CI: linux and windows green on 5bd98a5,
https://github.com/neb882/song-charting/actions/runs/51557556901 (linux 38.6 min; suite 1744 passed, 5 skipped, 1171 s; all 8
Linux hooks passed; windows 57 s). The clip's known answer was checked in it four times, with the numbers of the earlier run.

1. **scorer-checks-1, golden diff passed what it could not check: fixed.**
   - A song scored in one summary and not in the other is UNEXPECTED, exit 1, whichever side lacks the scores. `scores`
     alone is compared: has_ref can only differ together with it, or with a build that failed, which is a finding already.
   - A part that is gone from the new run is named in the console line, report.md and report.json (`gone`), human chart or not.
     Decision: named, not WORSE. Where the human charted no part, leaving it out may be the right change, and
     `--accept-drop` has no F1 there to measure a fall by. So drunk_drivers' bass gone with `--expect bass` still exits 0.
   - Added: when no song was scored in both runs (both reference sets without ref/, say), the console and report.md
     say "No F1 was compared". It exits 0: a run of the test song alone is a fair use.
   - The docstring, eval/README.md and DESIGN 3.6 say all this.
   - The review's cases on the baseline summary: guitar changed and nothing scored, exit 1 (6 findings); creep unscored,
     exit 1; drunk_drivers' bass gone, exit 0 and named; creep's bass gone, exit 1, WORSE as before; guitar Easy gone from
     every song, exit 1; a run against itself, exit 0 with the same line as before.
   - Tests: `test_a_song_scored_in_one_run_only_is_unexpected`, `test_a_part_that_is_gone_is_named_though_no_human_charted_it`.
2. **scorer-checks-2, the clip: three rows added to NOT_THE_CLIP.** The bass doubled (F1 0.667, 120 of 120 in place, 240
   charted), the clip at 121 BPM, and 60 BPM from second 16 on, the notes at their own seconds in both, so only the tempo
   line fails. check_gate.py needed no change.
3. **scorer-checks-3, golden's tests:** the real `score()` runs once against a stand-in score.py in whose result no two numbers
   are alike (`test_score_takes_each_number_from_its_place_in_score_pys_result`); WORSE on each of the four levels, and with
   that level gone from every song (`test_worse_holds_on_every_level_and_for_a_part_no_song_has_any_more`); a part's and its
   level's `--accept-drop` together, both ways round. The code was right.
4. **scorer-checks-4, whose tempo map:** the candidate of `test_the_metronome_stands_beside_every_f1` now has beat lines 100 ms
   late, its notes where they were; the metronome's counts are the same. The code was right.
5. **scorer-checks-5, offset and spread:** the offset test has 100 and -100 ms, and a bass 10 ms early and late in turn
   gives offset 0, median 0, spread 10. The code was right.
6. **scorer-checks-6, creep guitar's sentence: corrected above,** and counted again here: 679 old pairs, 142 over 50 ms, all
   142 gone, 72 new, 133 on a repeated fret. All 72 new pairs are one of those notes of ours with the human's next note.

**Faults planted: 15 new, 15 caught** (56 in plant_faults.py now): the 12 the review names (extra notes cost nothing, first
tempo alone, 5 BPM, tempo changes move no note; F1@50 from 100 ms, metronome from 100 ms, Medium and Easy never WORSE, a part
no song has, part-wide accept; the chart's own tempo map; offset within 60 ms, spread 0), and 3 for what golden diff now says (a song scored in one
run only passes, a part gone is not named, two runs without a score pass in silence). The older faults of golden (5), the clip (6) and the
metronome (4) were planted again, because their tests changed: 15 of 15 caught.
Then the whole script ran in one piece on 5bd98a5, through tools/heavy.sh: 56 of 56 caught, exit 0.

Tests here: test_golden.py, test_scorer.py, test_ci.py: 214 passed, 21 skipped (no PowerShell on this machine).
Scan: scan_added.py, 2550 added lines, 0 found, before the push; the new diff and messages were read too. Main had not moved.
No scorer, baseline or charting code changed, so the tables above stand.
