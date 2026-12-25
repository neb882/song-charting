# Order 6b: the new engine's parts are not trimmed by their stem (f3-trim)

Branch `f3-trim`, head 6c7b177, on main 8849a99, reviewed, both findings fixed. Songs by label. The counting scripts and their logs are not in the
repository; the second reading of the 24 songs is in `f3-proof.md`, its rows in `f3-proof-rows-2.csv`.

## The answer

- The new engine's guitar and bass now keep every note over a silent stem. The old engine's parts and ADTOF's drums lose the same onsets as before.
- **"Take a note away only where the whole song is silent" is not built.** It would take 0 of 201,861 onsets in 228 kept charts.
- The six public songs, through the mended check: **everything held.** 22 of 22 files, 17,381 onsets, 0 unexplained, 0 added.
- **The second reading of the 24 songs: everything held.** Guitar, app minus the engine's file: +0.0003 (-0.0001 to +0.0009); reading 1 had
  -0.0048 (-0.0112 to +0.0007). It is no fresh test: the trim was changed because of these songs.
- **What it costs:** on a song like f01, where the guitar rests while others play, the engine's stray notes come back: 137 there, 4 of them with a
  human partner. Its guitar falls from .7774 to .7557, under v0.5.0's .7691. Nothing in the app warns of it.

## What changed, and the test that covers it

| change | where | test |
|---|---|---|
| The pipeline writes `"trim_silence": false` for the new engine's parts, and for no other | `pipeline._new_engine_stage` | `test_pipeline_fretformer3.py::test_each_part_is_trimmed_by_its_stem_unless_the_new_engine_wrote_it`, `test_its_beats_are_the_grid_...` |
| With that key the run's warning goes too; the count stays in report.json | `assemble.py` | `test_assemble.py::test_a_silent_stem_takes_a_placed_parts_notes_only_with_its_trim_...` (both ways) |
| The preview drops "notes in silence", and the threshold's line, for a part whose report.json says `trim_silence` false. A report that does not say it is flagged as before; gaps are untouched | `preview._silence_ok`, `flags`, `render_overview` | `test_preview.py::test_notes_in_silence_are_no_flag_...` (6 cases), `test_pipeline_fretformer3.py::test_the_preview_takes_report_jsons_word_for_it` |
| The check has no rule `trim`: a note gone in a silent stem is unexplained, and a trim recorded on an engine part fails the check even if it took nothing. The bars are as they were | `eval/app_engine_check.py` | `test_app_engine_check.py::test_a_note_gone_in_a_silent_stem_is_unexplained`, `test_a_trim_of_the_engines_part_fails_even_where_it_took_nothing` |

One key carries all three effects, and report.json already recorded it, so there is no new field. A config written by hand with `trim_silence: false`
on another part also loses its warning; the pipeline never writes that.

## The rule for a silent song, counted before it was built

| charts | files | onsets | taken |
|---|---|---|---|
| six public songs, seeds 1 to 8 | 96 | 74,336 | 0 |
| the 24 songs, seeds 1 to 4 | 132 | 127,525 | 0 |

No human chart was read. Ordinary songs can't speak for padded files, so two were made: 45 s of digital silence before, in the middle and after, seed 1,
through the real engine.

| song | guitar onsets | bass onsets | in the three silences |
|---|---|---|---|
| all_the_small_things | 684 | 669 | 0 |
| take_me_out | 920 | 694 | 0 |

So the rule would have had nothing to do there either. Two songs, one seed. Hiss, crowd noise and clicks were not tried; the rule would not catch those
anyway.

## The six public songs

| measure | songs | mean | 95 % | bar | |
|---|---|---|---|---|---|
| guitar F1@50, app minus the engine's file (primary) | 6 | +0.0001 | +0.0000 to +0.0002 | above -0.005 | HOLDS |
| guitar hand, the same | 6 | -0.0008 | -0.0034 to +0.0011 | above -0.01 | HOLDS |
| bass F1@50, the same | 5 | +0.0002 | +0.0000 to +0.0005 | above -0.005 | HOLDS |
| ADTOF drums F1@50, app minus v0.5.0 | 5 | +0.0033 | +0.0004 to +0.0065 | above -0.01 | HOLDS |
| ADTOF hits moved over 25 ms, app minus v0.5.0 | 5 | -1.05 points | -2.26 to -0.06 | below +3 points | HOLDS |

- Back in the charts: 3 and 4 guitar notes on drunk_drivers, 59 and 1 on kimochi_warui, 7 bass notes on kimochi_warui (seed 2).
- What they do to F1: drunk_drivers guitar .9173 to .9187; **kimochi_warui guitar .7343 to .7301 and bass .8619 to .8557, both worse.**
- On these six songs the trim was a small gain (the guitar row +0.0005 with it, +0.0001 without). The case for leaving it off is the 24 songs, not these.
- The golden charts of the joined 0.6.0 code show the same two songs, and more on kimochi_warui's bass: `f3-proof.md`, "At the landing".

## The five trimmed songs of the 24, guitar F1@50

| song | reading 1 | reading 2 | the engine's file | notes back, both seeds | with a human partner |
|---|---|---|---|---|---|
| f01 | .7774 | .7557 | .7557 | 137 | 4 |
| f03 | .7811 | .8161 | .8161 | 203 | 151 |
| f09 | .8198 | .8410 | .8416 | 88 | 67 |
| f11 | .7660 | .8125 | .8125 | 93 | 80 |
| f13 | .8119 | .8525 | .8525 | 100 | 100 |

The decision stands on balance: 402 of the 621 notes have a human partner. 114 of f01's 137 stand outside the human's guitar part.

## The advisor's points

1. **Keep a neutral mark over silent stems: not built.** The test proposed was the partner share per song outside the 24, dropping the mark if no song
   with many such notes is under about 40 %. Only two public songs have such guitar notes: drunk_drivers 97.4 % of 77, kimochi_warui 60.5 % of 1,018. By that
   test the mark goes, but two songs are thin. Among the 24, f01 is at 6.0 % of 134 and f10 at 38.5 % of 26; the other seven with more than 4 such notes are at
   74.7 % or more. kimochi_warui's bass is at 0 of 25. The count is in report.json, so a mark can be added later without charting again.
2. **State the harm: taken**, above and in DESIGN 2.8. To overturn the decision one would need many songs like f01 outside the 24. The rule to try there:
   silence in the guitar, other and piano stems together. Not tested here.
3. **Padded files: taken as a measurement**, above.
4. **The second reading is a wiring check: taken**, above.
5. **Test what the decision names: taken.** New bass, old guitar and bass, ADTOF's drums under both engines, and the mixed build are in one test.

## The review, the planted faults and the tests

- The review's two findings were gaps in tests, not in the app: the check's verdict did not depend, in any test, on a trim that is only recorded; and
  no test charted a guitar of several takes with the trim. Both tests now fail with their fault.
- 22 of 22 planted faults were caught, one at a time in a copy of the branch, and 2 of 2 for the review's findings: the trim back on or off for the
  wrong parts, the warning or the count gone, the preview's flags, the check's own reading of a trim.
- test_pipeline_fretformer3 54 passed, test_app_engine_check 81, test_proc 8, test_assemble 125, test_preview 30, none skipped. The full suite on
  GitHub, on all the code (6a50038): 2,472 passed, 7 skipped.

## Not done, not measured

- No golden run in this order. The old engine's sameness rests on the tests above and on the suite; the reviewer's runs of two golden
  configurations gave the same charts.
- No picture of the preview was looked at. Nobody has played a chart.
- What is left between the app and the engine's file (f06 +.0023, f15 +.0055, f09 -.0006, f19 bass +.0011) was not traced to single notes.
