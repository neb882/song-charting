# Order 6: are the app's guitar and bass what the fair test measured?

Branch f3-proof, head 941af0f, five commits on a9b45cb. The 24 songs were read **once** (reading 1, 25 December 2026, 00:40 to 03:41 UTC), after the
review's findings were fixed and pushed. Songs by label; the rows are in `f3-proof-rows.csv` beside this report, all tables in the scratch folder's `fair24/result.md`.

## The answer

- **The notes are the engine's.** Check 1 holds: 66 of 66 files, 63,967 onsets, 0 unexplained, 0 added.
- **The primary row of check 2 fails.** Our own rules cost guitar 0.0048 F1@50 on average, and the interval reaches -0.0112 (bar: above -0.005).
  The other four rows hold.
- **The rule that costs it is the trim** ("no notes where the guitar stem is silent at the song's two ends"). It acted on guitar in 5 of the 24 songs:
  four lost 0.022 to 0.046, one gained 0.022.
- It is a guard that failed, not the win: guitar is .8514 in the app, .8562 in the engine's own file, .8026 in v0.5.0.
- Measure lines: .777 against v0.5.0's .730. **The trigger is not hit.**
- Leaving out the notes over silence: **not worth building**. It would cost guitar 0.030.
- This is reading 1. The trim has since been turned off for the new engine's parts, and the same bars were read again: "The second reading", at the end.

What to do about the trim is not decided here. The plan has a rule for a failed hand row only, and hand holds.

## The bars, as fixed before any number (PLAN.md section 3, and the brief's "Added at the start")

**Check 1:** every onset is present within 5 ms, with the same frets and strum/HOPO/tap state, except those a named rule removed or changed
(silent-stem trim, clip, chord limits, 20 ms spacing), listed per song. 0 unexplained, 0 added. No human chart is read.

**Check 2:** the seeds averaged, the songs resampled (10,000 draws, seed 1); the bar is on the 95 % interval's worse end, as in the next table. If hand
fails and the chord limits are the cause, the limits go off for F3's parts.

**Measure lines:** no bar. Trigger: if the app's mean is below v0.5.0's, the bar-phase rule is looked into before order 8, and the owner hears it.

**Notes over silence:** guitar F1@50 without them minus with them. Worth building: mean at least +0.005 and low end above 0. Not: high end below +0.005.

## Check 2

| measure | songs | mean | 95 % | bar | verdict |
|---|---|---|---|---|---|
| guitar F1@50, app minus F3's file (primary) | 24 | -0.0048 | -0.0112 to +0.0007 | above -0.005 | **FAILS** |
| guitar hand, the same | 24 | -0.0021 | -0.0061 to +0.0015 | above -0.01 | **HOLDS** |
| bass F1@50, the same | 9 | -0.0001 | -0.0006 to +0.0004 | above -0.005 | **HOLDS** |
| ADTOF drums F1@50, app minus v0.5.0 | 13 | +0.0193 | +0.0084 to +0.0314 | above -0.01 | **HOLDS** |
| ADTOF hits moved over 25 ms, app minus v0.5.0 | 13 | -5.50 points | -9.15 to -2.34 | below +3 points | **HOLDS** |

- The primary row's interval was made again with other code: the same ends.
- Our two reference arms repeat the fair test: F3's file minus v0.5.0 is +.0536 on guitar and +.1726 on bass, as in its verdict.
- The chord limits acted in one file of 66 (f15 guitar, seed 2, 20 chords); alone they change hand by 0.0000.
- The moved share is 3.0 % against 8.5 %. Read off the charts themselves it is the same within 0.1 points on every song.

**Where the guitar's loss sits** (from the table of the one reading; nothing more was opened on these songs):

| song | trimmed, seed 1 / 2 | between | F1 app | F1 F3's file | difference |
|---|---|---|---|---|---|
| f11 | 47 / 46 | 6.7 and 221.2 s | .7660 | .8125 | -.0464 |
| f13 | 50 / 50 | 8.8 and 24.7 s | .8119 | .8525 | -.0405 |
| f03 | 105 / 98 | 2.1 and 183.0 s | .7811 | .8161 | -.0351 |
| f09 | 49 / 39 | 165.8 and 181.0 s | .8198 | .8416 | -.0218 |
| f01 | 59 / 78 | 3.7 and 242.8 s | .7774 | .7557 | +.0217 |

These five make -.0051 of the mean; the other 19 songs make +.0003 (f06 +.0023 and f15 +.0055, where no onset was taken; the rest 0). The two seeds agree on every one
of the five.

## Why, looked for on the public songs only (`fix/cause.py`, `fix/cause.log`)

The trim asks the guitar stem alone. It took 67 guitar notes on the public songs (two songs, both seeds). At those notes that stem is 44 to 62 dB
under its loud level (medians by file), while the "other" stem is within 3 dB of that level: the separation had put what plays there into another stem.

| song, seed 1 / 2 | the trim took | of them with a human partner | a trim that asked guitar, other and piano together would take |
|---|---|---|---|
| drunk_drivers | 3 / 4 | 1 / 2 | 0 / 0 |
| kimochi_warui | 59 / 1 | 15 / 1 | 5 / 0 |

So the rule's reason, "the instrument has stopped", was wrong on both public songs where it acted. Whether its *result* is wrong differs by song: on
kimochi_warui, seed 1, the chart was better without those notes. Six songs do not show that another rule would be better, and that table is no
proposal. That the same thing happened on f03, f09, f11 and f13 is likely, not shown. A changed rule needs its own bar, and songs other than these 24 to choose it on.

## Check 1

**Holds:** 66 of 66 files (24 guitars and 9 basses, two seeds), 63,967 onsets, 0 unexplained, 0 added, at most 3.0 ms apart. Counts agree with report.json's in every file.

| rule | how often, by file (seed 1 / 2) |
|---|---|
| trim | f01 guitar 59 / 78, f03 guitar 105 / 98, f09 guitar 49 / 39, f11 guitar 47 / 46, f13 guitar 50 / 50, f08 bass 0 / 4 |
| chord limits | f15 guitar 0 / 20 |
| clip, 20 ms spacing, a state after a rule | 0 |

Read the verdict with the trim's counts: check 1 calls a trimmed note explained, whether or not the rule was right to take it. Check 2 is what saw it.

The app's own gate refused none of the 48 charts. In all 48 the audio is where the lead-in says, no stage fell back, and allin1 made the sections.

## Measure lines (no bar)

Mean .777, v0.5.0 .730: **trigger not hit.** Better in 12 songs, the same in 8, worse in 4:

| | songs, app / v0.5.0 |
|---|---|
| worse | f12 .832 / 1.000, f17 .981 / 1.000, f20 .552 / 1.000, f24 .470 / 1.000 |
| most better | f08 1.000 / .000, f13 .915 / .653, f15 .641 / .404, f14 .726 / .593 |

One song (f08) makes .042 of the .047 between the means. Without it the two are about level (.767 and .762).

## Notes over silence

**Not worth building.** Guitar F1@50 without them minus with them: **-0.0298 (-0.0645 to -0.0043)**, 24 songs. The test is the one behind the app's warning (25 dB under the
stem's 95th percentile), and each count is report.json's own.

- 74.5 % of the 2,816 notes over silence have a human partner, against 85.6 % of the others (both seeds). 4.4 % of the human's notes would be lost.
- Largest changes: f03 -0.317 (593 and 545 of its 977 and 913 notes stand over silence), f09 -0.207; up f01 +0.032.
- 13 of the 24 songs have none. Bass, 9 songs, no bar: -0.0012 (-0.0021 to -0.0004), 32 such notes in all, 84.4 % with a human partner.
- It says the same as the trim's failure: a silent guitar stem is weak evidence that no guitar is charted there.

## Shown without a bar

- **Metronome beside F1** (means): guitar .747 beside .851, bass .770 beside .894, drums .815 beside .930. On guitar, f03, f08, f16 and f21
  score lower than the metronome.
- **Constant offset** (mean of the songs' median lateness): guitar +1.3 ms, bass +3.9, drums +0.6; v0.5.0 -6.9, -5.9, -6.4. Largest: f08, 20 ms late on all three.
- **The four songs counted twice as fast** (f08, f13, f16, f19), guitar notes a second, app / v0.5.0:

| song | Hard | Medium | Easy |
|---|---|---|---|
| f08 | 3.49 / 3.19 | 2.37 / 2.15 | 1.18 / 1.16 |
| f13 | 2.16 / 2.53 | 1.41 / 1.71 | 0.77 / 0.96 |
| f16 | 3.70 / 3.71 | 1.92 / 1.87 | **1.71 / 0.94** |
| f19 | 2.83 / 3.10 | 1.44 / 1.60 | 0.76 / 0.84 |

  f16's Easy has 82 % more notes than v0.5.0's. (The plan's 22 % was against the same notes on a halved grid.) Drums on Hard rise too: f08 3.78 / 2.62, f13 3.70 / 2.11.
  v0.5.0's lower levels are made here from its Expert, as its charts of these songs have Expert only.
- **Pictures looked at** (seed 1): f11, the most lost, has two gaps where the level (guitar, other and piano together) is high and no notes stand, at 0:18 and
  0:45, and several stretches marked as notes in silence, the longest at 2:16. f07, the lowest F1 (.529), looks ordinary: notes throughout, no gap.

## The review's findings

All six were reproduced (`fix/reproduce.log`, `fix/reproduce-mut.log`), fixed in 941af0f, none refused.

| finding | now | test that fails without it |
|---|---|---|
| 1 wiring untested | in the whole-song test the human, both engine seeds and v0.5.0 have different notes; each arm's F1 is worked out there and compared | the whole-song test; test_each_seed_is_held_..., test_each_count_of_report_json_..., test_charts_of_another_app_..., test_stop_ends_the_run_... |
| 2 audio lag overruled | scored at the measured lag; over 2 ms off the lead-in is in the first line and exit 1; no measured lag, no number | the whole-song test, test_audio_off_its_lead_in_... |
| 3 wrong doubled songs | chosen by the app's tempo over v0.5.0's, 1.8 to 2.2 | test_the_lower_levels_are_shown_..., the whole-song test |
| 4 trim explained by the app | the script's own span, chord and HOPO rules; the trim's count and place beside the verdict | test_a_wrong_trim_in_the_app_..., test_the_scripts_own_rules_..., test_what_the_trim_took_... |
| 5 refused charts "held" | "The bars held, N of the charts refused by the app's own gate", exit 1 | test_a_chart_the_apps_gate_refuses_... |
| 6 fallback not said | such a chart is not kept; `run` does not start without allin1's Python | test_a_report_of_another_run_..., test_without_allin1_... |

The stems' levels are still assemble.frame_levels', so a fault there would fool both; the docstring says so.

**Planted faults** (`fix/mut2.py`, `fix/mut2.log`), one at a time in a copy: 27 of 27 caught, the review's R1 to R14 and 13 on the fixes. Before the fixes R4 and R5
were planted again and passed unseen, as the review says. The first part's faults (57 in the script, and those in copies of real charts) were not planted again.

**The six public songs, measured again** with the mended script (their charts are the first part's, as the app has not changed): every number the same, everything
holds, exit 0. Check 1: 22 of 22 files, 17,381 onsets, 0 unexplained, 0 added. Guitar F1 +0.0005 (-0.0006 to +0.0021), hand -0.0006, bass +0.0014, drums +0.0033, moved
hits -1.05 points; lines .994 against .886. They missed what the 24 showed: the trim cost little there. The first part's report is `report-part1.md`.

**Tests:** `python -m pytest tests/test_app_engine_check.py`: 82 passed, 0 skipped (2.4 min). **CI** on 941af0f, run 51696150550: suite 2,398 passed, 7 skipped, none of
them this order's (2 need allin1, 1 the engine's program, 1 onnxruntime-node, 3 LnkParse3); hooks and windows green.
https://github.com/neb882/song-charting/actions/runs/51696150550

## Not covered

- Whether the charts are fun, and sustains. Nobody has played one.
- The engine did not run: these are its kept files. Check 3 (the app runs it as the test did) passed in order 4; its end-to-end table was not run, as ordered.
- Paths no song took, tested on made-up charts only: a note dropped by the clip or the 20 ms rule, a state changed after a rule, a chart the gate refuses.
- The graphics card, and the owner's PC.
- The lower levels against a human chart; the drums' cymbals.
- The branch is on a9b45cb. Whatever landed on main after it was not in the app that was measured.

## What could make it wrong

- **24 songs, 5 of them trimmed.** The primary row rests on those five. The plan gave this row a 52 % chance to pass with no loss at all if songs spread three times as
  wide as the public ones. So the failure means a loss of 0.005 is not ruled out; the mean itself is just inside the bar, and the interval includes 0.
- The human charts are one person's choice each. A trimmed note without a partner may still have been played, and the reverse.
- Two seeds of one boot of the engine. The trim depends on the separation, which was made here once a song.
- Anyone who now changes the trim because of f03, f09, f11 and f13 has used these songs: a second reading after that can't be as clean as this one.

**Cost:** 117 minutes in the heavy lock (211 to 417 s a song), at most 0.79 GB of work at a time, no stop and no failed song. Scanned before the push: 2,088 lines, 0 found.

## At the landing (the orchestrator, 2026-12-25)

- The script and the fixes after its review are read in full. The primary row, hand, bass, drums and the notes over silence were worked out again
  from the per-song rows with other code: the same means, the interval's ends within 0.0004.
- **What follows for the trim, decided before anything new was measured:** a silent guitar stem does not say that the guitar has stopped, on the new
  engine's parts. They are no longer trimmed by their stem. At most the whole song's level may take a note away: before anything plays, or
  after everything has stopped. That rule has no number chosen on these songs. The old engine keeps its trim: there 0.159 of the trimmed
  notes had a human partner (docs/reports/M8-video-review3.md).
- **That is right on balance, not on every song**: of the trimmed guitar notes .74 (f03), .76 (f09), .86 (f11) and 1.00 (f13) had a human
  partner, but only .03 on f01 (4 of 137), and 15 of 59 on the public kimochi_warui, seed 1. (Counted in the second reading; this note first
  had estimates from the F1s, .85 for f09 and .15 for f01.) A song like those two gets its unsupported notes back, and f01's row falls to about .756. The loss of taking out every note over silence (-0.030) also
  comes mostly from two songs, f03 and f09. A rule to try on other songs: silence in the guitar, other and piano stems together.
  Added on 2026-12-25: with the trim gone, the joined 0.6.0 code (decb1f1) charts three of the six public songs otherwise (the golden diff, Expert
  F1@50): kimochi_warui guitar .752 to .745 and bass .522 to .490 (59 and 39 more notes), drunk_drivers guitar .913 to .914, take_me_out bass
  .931 to .932; pooled, guitar .9029 to .9008 and bass .9154 to .9102. So two songs of the thirty lose from it, f01 and kimochi_warui.
- The same bars are then read a second time on these songs, and the report will say so. That reading can show that our rules
  take nothing away any more; it cannot be a fresh test of a trim.
- With this commit the install hook's list of files that a healthy install may change also names `uv-cache.key.part` (a file being replaced),
  which stopped one run on GitHub by chance.

## The second reading (order 6b, 2026-12-25)

Branch f3-trim: the new engine's guitar and bass are no longer trimmed by their stem, and check 1 has no rule `trim` any more: a note gone in a silent
stem is unexplained. The app at 6a50038 (main 8849a99 with that change), the same 24 songs, the same kept engine files, the same bars, once, after the
change's review. 06:50 to 08:54 UTC, 124 minutes in the lock. No score was looked at before the last song was measured.

**Everything held.** Our own rules take nothing away from the new engine's guitar and bass on these songs.

| measure | songs | bar | reading 1 | reading 2 | |
|---|---|---|---|---|---|
| guitar F1@50, app minus F3's file (primary) | 24 | above -0.005 | -0.0048 (-0.0112 to +0.0007) **FAILS** | +0.0003 (-0.0001 to +0.0009) | **HOLDS** |
| guitar hand, the same | 24 | above -0.01 | -0.0021 (-0.0061 to +0.0015) | +0.0004 (-0.0003 to +0.0016) | **HOLDS** |
| bass F1@50, the same | 9 | above -0.005 | -0.0001 (-0.0006 to +0.0004) | +0.0001 (+0.0000 to +0.0004) | **HOLDS** |
| ADTOF drums F1@50, app minus v0.5.0 | 13 | above -0.01 | +0.0193 (+0.0084 to +0.0314) | the same | **HOLDS** |
| ADTOF hits moved over 25 ms, app minus v0.5.0 | 13 | below +3 points | -5.50 (-9.15 to -2.34) | the same | **HOLDS** |

| | reading 1 | reading 2 |
|---|---|---|
| check 1: files, the engine's onsets | 66 of 66, 63,967 | 66 of 66, 63,967 |
| the app's onsets | 63,342 | 63,967 |
| unexplained / added / counts that disagree | 0 / 0 / 0 | 0 / 0 / 0 |
| taken by the trim | 621 guitar, 4 bass | no such rule, and no report.json records one |
| changed by the chord limits | f15 guitar, seed 2: 20 | the same |
| clip, 20 ms spacing, a state after a rule | 0 | 0 |
| largest shift | 3.0 ms | 3.0 ms |
| guitar F1@50: app, F3's file, v0.5.0 | .8514, .8562, .8026 | .8565, .8562, .8026 |
| bass F1@50: app, F3's file, v0.5.0 | .8935, .8936, .7210 | .8937, .8936, .7210 |
| measure lines (no bar): app, v0.5.0 | .777, .730, trigger not hit | the same, in every song |
| notes over silence, guitar, without minus with | -0.0298 (-0.0645 to -0.0043) | -0.0349 (-0.0740 to -0.0049): not worth building |

The gate refused no chart, all audio is where the lead-in says, and no stage fell back. No chart warns of a silent stem on guitar or bass. The means and intervals were
worked out again with other code: the same. Only the six parts that had been trimmed have other numbers than in reading 1; every other row is the same to the last digit.

**Said beforehand, and what came:**

| said | came |
|---|---|
| the primary row lands within 0.002 of 0 | +0.0003 |
| f01's guitar falls back to about .756 | .7557 |
| check 1's trim column is empty | there is none; 0 unexplained |

**The five trimmed songs, guitar F1@50.** The last three columns are both seeds together:

| song | app, reading 1 | app, reading 2 | F3's file | v0.5.0 | notes back | inside the human's guitar part | with a human partner |
|---|---|---|---|---|---|---|---|
| f01 | .7774 | **.7557** | .7557 | .7691 | 137 | 23 | 4 |
| f03 | .7811 | .8161 | .8161 | .6671 | 203 | 180 | 151 |
| f09 | .8198 | .8410 | .8416 | .6611 | 88 | 73 | 67 |
| f11 | .7660 | .8125 | .8125 | .6553 | 93 | 93 | 80 |
| f13 | .8119 | .8525 | .8525 | .7757 | 100 | 100 | 100 |

- Four songs gain .021 to .047. **f01 loses .022, as expected, and is now below v0.5.0 on guitar**, with f04, f07, f14 and f21, which already were.
- 402 of the 621 notes that came back have a partner (.65). On f01 it is 4 of 137: 114 of them stand before the human's guitar part starts or after it ends. That is a larger
  harm on f01 than was estimated before this reading, not another balance.
- What is left of the differences (f06 +.0023, f15 +.0055, f09 -.0006, f19 bass +.0011) was there before the change, apart from f09's, which the trim had
  covered. The onsets are the engine's in all four, so it is where they stand, at most 3.0 ms apart. No single note was traced.

**What it can show, and what not:**
- It is **no fresh test.** These songs showed the fault, so that the row holds now says nothing new about how good the trim's removal is.
- It can be believed for the one question it asks, whether our rules still take something away: check 1 finds the engine's notes in the app's chart one by one, so the two arms
  can hardly differ. It shows that the switch reaches every chart, on 24 songs more than the six public ones.
- It does not show that no trim is right on new songs. The case for that is reading 1's five songs, four to one, and on the public kimochi_warui the
  notes that came back made the chart a little worse. Nothing in the app tells a song like f01 from the others.
- The engine did not run here; these are its kept files, two seeds. Nobody has played a chart, and no picture was looked at in this reading.
- The rows are in `f3-proof-rows-2.csv`, beside reading 1's.
