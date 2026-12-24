# The seam in assemble: an engine's beats as the grid (order 1)

Branch `f3-seam`, from 0f991c1. Commits: 8f855ae (assemble), 8d8437a, 7ca5262 and 8d06fc9 (tests), 4916216
(DESIGN).
Files: `songcharter/assemble.py`, `tests/test_assemble.py`, `docs/DESIGN.md` (2.3 step 8, a bullet in 2.6). Nothing
sets the new keys yet.

## What it does

- `"beats": PATH` in the config: the file's beats are the grid. The beat finder and the octave pass do not run. The
  beats go on at their last period to the audio's end, without a warning.
- `"place": "given"` on a part: every note keeps its position in the beat, to the tick; no slots, offset, tap rule or
  fast-chord rule. The chord limits, sustain floor, spacing, silent-stem trim, clip and final check stay.
- Other parts snap to 8 straight and 6 triplet slots a beat, with their own offset measured on those beats.
- The bar phase: the file's downbeats vote, then allin1's by today's rule.
- Lyrics take the coarse slots at 2 times allin1's rate (within 10 %, 16 beats or more); without allin1's beats, over
  185 BPM.

## Done when

| line | shown by (tests/test_assemble.py) |
|---|---|
| without the keys, no new field | `test_a_build_without_given_beats_reports_nothing_new` (report.json). assemble.json: pipeline.py is not touched and the golden run's file has neither key; no test of its own. The six golden songs' report.json are identical to the baseline's |
| 16th-triplets, 1/32s, taps, fast chords keep places, frets, states | `test_a_part_written_on_the_given_beats_keeps_every_place_fret_and_state` |
| drums on the given beats, 8/6, no dense test | `test_the_other_parts_snap_to_the_given_beats_with_finer_slots` (the octave pass and beat finder raise if called) |
| beats ending 14 s early build without a warning | `test_given_beats_go_on_to_the_end_of_the_audio_without_a_warning` |
| missing, unsorted, one-beat, late-starting: InputError | `test_beats_no_grid_can_be_are_bad_input` (12 cases) |
| the first bar line follows the vote | `test_the_first_bar_line_follows_the_downbeats_vote`, `test_the_report_says_where_the_given_bar_phase_is_unsure` |
| lyrics: coarse at 2 times, at 174 BPM too; usual at 1 and 1.7 | `test_the_lyrics_slots_on_given_beats` (9 cases, the rule alone); `test_the_lyrics_take_the_coarse_slots_on_beats_at_twice_allin1s_rate` (a whole build, at 138 BPM) |
| the golden diff is empty | **the charts are identical, but the tool's diff is not empty: next section** |

Also tested: a source on other beats, and clashing keys, are refused.

## The golden charts

Run as asked: six songs, no `--rerun`, `--out .../golden/f3seam`, on the final assemble.py (it started at 4916216;
7ca5262 and 8d06fc9 change only tests), against
`.../golden/clonehero` (0f991c1, all six done). `eval.golden diff --expect none` **exits 1 with 4 UNEXPECTED**. All four
are about the runs, none about a song: the baseline reran drums and sections, mine did not, and the kept folders were
made by 49c751a43330, not by this code as the order supposed.

- The tool's own line: "Every song's results (hashes, counts, scores) identical: yes".
- My check: notes.chart, song.ini, song.ogg and the whole of report.json are the same on all six songs.
- An exit 0 needs this side run again with `--rerun drums,sections`: done at the landing, on the four orders together
  ("At the landing", at the end).

## The plan's table, on this code

The six public songs, the kept engine charts (seed 1), beats files written by the engine module's own `_write_beats`,
nothing patched. Source: `order1/run_six.log`, `order1/compare.log`.

| check | plan | this code |
|---|---|---|
| builds that pass the final check | 6 of 6 | 6 of 6, 0 errors, scan-chart run on each |
| guitar and bass onsets in | 8,627 | 8,627 |
| lost | 62 | 62 (59 and 3, where the guitar stem is silent) |
| frets changed | 69 | 69 (one song, the chord limits) |
| added / over 5 ms / states changed | 0 / 0 / 0 | 0 / 0 / 0; largest move 2.97 ms |
| guitar F1@50, hand | .9197, .5642 | .9197, .5642 |
| bass F1@50 | .9575 | .9575 |
| drums F1@50, F1@30 | .9653, .9565 | .9653, .9565 |
| drum hits moved over 25 ms; on finer slots | 2.5 %; 0.4 % | 2.5 %; 0.4 % |

No difference in these rows. The scores use the same scorer files as the plan's. The plan's bar-line row (F1 .994) was
not measured again; the phases are the trial's on all six songs (0, 0, 1, 0, 0, 0).

Not in the table: **sustains.** Our shortest-sustain rule makes 279 of the engine's 791 sustains on these 11 files plain
notes, 160 of them on one song's guitar. A sustain held over the next note is cut before it, by up to 2.4 s (one song's
bass; `order1/sus.py`). These rules stay on by the plan ("the owner may say otherwise"); no score covers them.

## Where it differs from the trial's patches

- The trial replaced the beats before the first bar line with evenly spaced ones (`plan_lead_in`). Notes can be there,
  so this code keeps those beats and fills the bar in front of them. Of the six, only lucretia starts off the bar.
- allin1's vote is applied after the engine's; the trial only printed it. Same phase on all six.

## Planted faults

36 faults in a copy of the branch (`order1/faults.py`, `order1/faults.log`), each run against the tests named for it. 35
were seen the first time. One was missed (a placeholder bar phase left in the record); 7ca5262 adds the check, and it
is seen now.

| area | faults, all seen |
|---|---|
| no new fields | both keys always in the config; `beats` always; offset mode |
| placed parts | tap rule on; fast-chord rule on; 8/6 slots; not placed; sustain ends left; offset applied |
| other parts | 4/3 slots; octave pass run; offset fixed at 0 |
| the grid | no extension; another period; a warning for the tail; even pickup beats |
| bar phase | engine's vote unused; allin1's unused; no flag; placeholder kept; the kick blamed |
| lyrics | usual slots always; loose rate test; tempo alone; never coarse without allin1 |
| refusals | one beat; late start; unsorted; missing file; not read before the audio; other beats; clashing keys; place without beats; place with an offset; any place |
| privacy | the beats file's whole path in report.json |

## Tests and CI

- `tests/test_assemble.py`: the 93 tests that were there passed on the new code (299 s), the 30 new ones passed in
  selected runs, with scan-chart, no skip shown. The finished file was not run whole here; CI does that.
- CI: run 51626954184 on 7ca5262, green: suite 2,028 passed, 6 skipped; all 9 Linux hooks and the Windows hook passed.
  The 6 skips are not this order's tests: 2 need allin1's Python, 1 an installed onnxruntime-node, 3 the LnkParse3
  package. The run on 4916216 was cancelled when the next push replaced it.

## Review fixes

One finding, minor. It stands and is fixed in 8d06fc9: a test only, `assemble.py` is unchanged since 8f855ae.

**seam-1: no test covered the silent-stem trim or the clip at the audio's end on a placed part.** Reproduced: with either
rule switched off for placed parts, all 31 given-beats tests passed. The new test,
`test_a_placed_part_is_still_trimmed_in_silence_and_clipped_at_the_audios_end`, charts the made-up song with

- a guitar stem that plays from 5 to 40 s: the guitar's notes outside that go, and no others;
- a placed bass without a stem, played on past the audio: its last sustain ends inside the audio, the note after it goes,
  the rest keep their places, and the final check passes.

The bass is there because the trim would remove a late guitar note before the clip saw it.

| fault (`order1/faults2.py`, `faults3.py`; `faults2.log`) | the 31 tests before | with the new test |
|---|---|---|
| no trim on a placed part | 31 passed | the new one fails |
| no clip on a placed part | 31 passed | the new one fails (noteAfterAudio) |
| the trim measured without the lead-in | not run | fails |
| the clip measured without the lead-in | not run | fails |
| trimmed by the drums' stem | not run | fails |

The 31 tests and the new one: 32 passed, with scan-chart, no skip. The other 92 tests in the file were not run again
here; CI ran them. CI: run 51633547906 on 8d06fc9, green: suite 2,029 passed, 6 skipped (the same six); all 9 Linux
hooks and the Windows hook passed. The branch's diff was scanned before the push: 0 found.

## For the later orders

- Order 4 writes `"beats"` and `"place": "given"`. `beats` with a beat hint or any `grid_` setting is refused; the
  pipeline's `"beat_hints": null` is fine. A placed part takes no takes, offset or time_shift.
- For a placed part `quantize.median_error` is about 0; the real move is in report.json's `parts.*.place`.
- Beside a beat line, the quantizer prefers the line to a 1/32 closer than 49 ms (above about 152 BPM), so a fast drum
  roll there can lose or shift a hit by a slot. It is the quantizer's own rule, left alone; found with made-up drums at
  160 and 174 BPM, not measured on songs. The made-up song is at 138 BPM for this reason.
- The beats go on at the last interval, as the plan says. On one song that interval is 3 % off its neighbours. No drum
  hit falls after the last beat on the six songs, so it was not seen to matter.

## Not run

- The full suite here (CI runs it). The golden run with `--rerun drums,sections`.
- The 24 fair-test songs, a fresh engine run, the engine's drums, and a song with lyrics on given beats.
- `f3-engine` was not merged or edited; its module was read, and its beats writer called by my script.

The diff against main was scanned before each push: 0 found.

## At the landing

The four orders together (this one, the engine's module, the install and the marked spots), on main at 4c2a9a4:

- **The golden charts:** six songs with `--rerun drums,sections`, against main's own run: `eval.golden diff --expect none` exits 0,
  no UNEXPECTED change. notes.chart and song.ini are byte-identical on all six.
- **Tests here:** 614 passed (the four orders' own test files and assemble's, the page's server, the install, the diagnostics and
  the docs), 1 skipped: the list of the engine's program files, which passed when run beside the real program.
