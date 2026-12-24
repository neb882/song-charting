# Order 4: the pipeline runs the new engine (f3-pipeline)

Branch `f3-pipeline`, from 78d27a5 (main plus the four finished pieces). `songcharter chart --engine fretformer3` makes
guitar and bass with Fretformer 3, on its own beats; ADTOF's drums snap onto them. The default stays fretformer2, and with
it nothing changed: six golden songs, their charts, audio, song.ini and report.json are the same bytes as before.

## The command line

| line of the order | shown by |
|---|---|
| `--engine fretformer3\|fretformer2`, one switch | `test_the_command_line_names_both_words`; CI's real install (below) |
| the default is today's engine, byte for byte | `test_the_engine_is_todays_unless_the_word_is_typed`, `test_the_default_engine_leaves_no_word_of_there_being_two` (pipeline.json's options, the page's command, what the queue keeps); the golden diff (below), where report.json is byte-identical on six songs and pipeline.json differs only in the run's folder names, seconds and memory. The kept guitar and bass were still answered from their old cache keys |
| `--takes` above 1 typed is refused; from an old chart or queue it is dropped | `test_takes_with_the_new_engine_are_refused_when_typed`, `test_the_page_drops_a_number_of_takes_that_the_engine_has_not` |
| files not there, or runtime.json's `engine3` not ready: stop first, both ways on | `test_a_new_engine_that_is_not_whole_stops_before_anything_runs` (each state), `test_an_install_that_is_ready_or_not_this_one_goes_by_the_files` |
| a tempo or first beat typed by hand | there is nothing to decide: `chart` has no such option. The pipeline writes `"beat_hints": null`, which the seam takes |

**One thing beyond the order's letter:** the engine is also refused when runtime.json was written by another version of
songcharter than the one that runs, that is, an update that was cut off before its last step. The words are the same.

## What a run does

Tests are in `tests/test_pipeline_fretformer3.py`, with a stand-in for the engine that writes real chart files.

| line | shown by |
|---|---|
| its stage is where the guitar's was; no bass rules; decode.wav goes in; drums stay ADTOF's | `test_the_new_engine_makes_guitar_and_bass_and_the_drums_stay`; the real songs below |
| guitar, bass, drums, all: which engine, whose beats | `test_which_engine_runs_and_whose_beats`, `test_its_beats_are_the_grid_and_its_notes_keep_their_places`, `test_what_the_new_engine_does_not_need_is_not_asked_for` |
| a part without notes; no part with notes | `test_a_part_without_notes_is_left_out_and_the_other_goes_on`, `test_no_guitar_and_no_bass_leaves_the_drums`, `test_no_notes_at_all_has_its_own_sentence` |
| failures read as the module words them, exit 2, no traceback; `--engine fretformer2` named on the command line, the page's own words in the page | `test_a_failure_reads_as_the_module_words_it`, `test_a_failed_job_in_the_page_says_what_the_module_says` |
| progress, never back | `test_the_progress_lines`, `test_the_share_never_goes_back`; song A: 55 events, 0.0 to 1.0, in order |
| cancel and Ctrl+C stop the engine; the next run starts clean | `test_stopping_the_chart_stops_the_engine` (Ctrl+C and a stop signal), `test_cancel_in_the_page_stops_the_engine` |
| seeds, one take | `test_a_seed_is_one_other_chart` |
| report.json per part, no path; its readers | `test_the_record_says_what_made_it_and_holds_no_path`, `test_who_reads_a_report_reads_this_one` (page, preview, library, feedback, diagnostics zip) |
| scratch counted and pruned, paths short enough, nothing in the song folder | `test_its_scratch_is_counted`, `test_an_old_work_folder_goes_with_its_scratch`, `test_nothing_of_the_engine_is_in_the_song_folder`, `tests/test_cache.py` (258 characters at the longest on Windows, where 259 is the limit; the module's old folder name made 262) |

- On a PC with a graphics card the new engine still runs on the processor, by design; that is not recorded as a fallback
  (`test_on_a_graphics_card_the_engine_stays_on_the_processor`).

## 3b: the app against run.py

Two public songs, one as a WAV (A, 241 s) and one as an MP3 I encoded (B, 175 s), one boot (`order4/3b.log`, `strict.log`).

- **First run:** the four charts differed from run.py's in two lines only, `Name` and `Artist`: I had given the app a title,
  run.py writes the file's name. Every other line was the same.
- **Second run, with run.py's title and artist:** byte-identical, all four files (`cmp`). The transcription ran anew; the
  separated instruments and the beats were the app's own from the first run, not run.py's.

| | chart file, SHA-256 (first 16) | bytes |
|---|---|---|
| A guitar | 77e4bd3490d00803 | 24,673 |
| A bass | 9a7c5185d2298003 | 17,645 |
| B guitar | cccd79cd2b36ab80 | 25,729 |
| B bass | 1b0f730dc61b7d1e | 16,149 |

In that second run the song folder itself failed the final check, exit 1: scan-chart counts the artist "Unknown Artist" as
missing. That is its rule for any engine; run.py writes that name, so it had to be used here. The first run's folders pass.

**Shortest sustains, counted for order 1's figure:** of the engine's 130 sustains on the two songs, 37 become plain notes,
36 of them on A's bass (39 sustains; one more note is not in the chart). A guitar 0 of 63, B guitar 1 of 11, B bass 0 of 17
(`order4/sus.py`).

## Charts end to end

| | A | B | longest | looped |
|---|---|---|---|---|
| length | 241 s | 175 s | 288 s | 600 s (B, looped) |
| final check | OK, 0 errors | OK, 0 errors | OK, 0 errors | OK, 0 errors |
| guitar, onsets E/H/M/Ez | 872/640/367/311 | 684/517/345/174 | 1194/870/437/332 | 2385/1790/1198/607 |
| bass | 700/600/411/283 | 660/577/336/174 | 427/357/234/188 | 2376/2059/1195/611 |
| drums | 943/772/643/460 | 718/615/438/372 | 782/697/449/381 | 2487/2089/1501/1267 |
| split audio in step, worst | 0.00 samples | 0.00 | 0.00 | 0.00 |
| beats | 456 | 433 | 515 | 1477 (so in windows, over 1,280) |
| separate, s | 400 | 163 | 170 | 355 |
| drums / sections, s | 19 / 34 | 15 / 30 | 21 / 34 | 44 / 70 |
| **new engine, s** | 243 | 173 | 223 | 623 |
| assemble / preview, s | 49 / 25 | 31 / 22 | 47 / 23 | 111 / 69 |
| whole, s | 773 | 434 | 521 | 1282 |
| peak memory of the whole process tree | 3.87 GiB | 3.89 GiB | 4.27 GiB | 5.17 GiB |

All on 4 cores, CPU only, 3 threads; A and B had test files running beside them, so their seconds are high. Bar: under 8 GB.
Memory is the sum over every process, every half second (`order4/measure.py`, `*.mem.json`).

- I looked at A's preview, the overview and one page: notes stand on the beat lines and on the instruments' attacks in all
  three parts, the slow-down from about 142 to 105 BPM is followed, star power, solo and sections are in place.
- On the longest song 486 guitar and 202 bass notes stand where our separated instrument is silent, and the report warns.
  For the guitar it is the song: today's engine has 410 there. For the bass today's has 2, so the new engine writes
  bass there that our bass track does not hold. Not looked into further, and nothing was changed for it.

## Golden charts

**Without the new engine:** six songs, drums and sections run again, against `newengine1`: no change; 36 files (chart,
song.ini, four audio files) and six report.json byte-identical (`gold-base.log`).

**The new engine's entry:** `python -m eval.golden run --engine fretformer3 [--engine-files DIR]`.
- **Which songs:** the same six, so old and new can be put side by side.
- **Where the kept files live:** `$SONGCHARTER_GOLDEN/work-fretformer3/<id>/f3` unless `--engine-files` says otherwise: in the
  evaluation machine's own folder, never in the repository, as they hold a song's notes. The first run makes them, later runs are fed
  from them and never start the engine (a run that would is stopped, exit 2). For this order they are in
  `order4/golden-fretformer3`, since I may write nothing else under the golden folder. **To do at the landing:** move that
  folder to `$SONGCHARTER_GOLDEN/work-fretformer3`, or the next run makes its own.
- **How they are named:** the run's summary says `engine: fretformer3`, each song has a hash of the kept files, and the diff
  flags two runs of different engines, other kept files, and a module changed since the files were made.
- **Run twice:** first making the files (2,237 s for six songs), then fed from them (738 s, the engine not started). The diff
  of the two is empty (`gold-f3a.log`, `gold-f3b.log`, `gold-diffs.log`). All six songs pass the final check.
- **Old against new, for information** (`golden-old-new/report.md`; F1 at 50 ms, pooled; not a bar of this order, and six songs
  are few; the fair test decided the engine):

| Expert | songs | today | new engine |
|---|---|---|---|
| guitar | 6 | .853 | .903 |
| bass | 5 | .825 | .915 |
| drums (ADTOF on the new beats) | 5 | .962 | .965 |
| beats | 6 | .876 | .890 |

  Every lower level is higher too. One song got worse: kimochi_warui, guitar .827 to .752 and bass .758 to .522. It is
  the longest song above, the one whose bass and guitar stand where our tracks are silent. On creep, Hard guitar has 62 % of Expert's
  notes, just under the check's 63 %: a warning, not an error.

## CI

Run https://github.com/neb882/song-charting/actions/runs/51648340618 on e987b2c, the branch's last commit: **success** (Linux suite, Linux hooks,
Windows). All nine Linux hooks passed.

**The real install charts its clip with the new engine** (`30-install.sh`, 212 s in all; the step took 37 s, against 64 s for the same
clip with today's engine, which also had to separate it and find the drums and sections):
- 104 guitar notes, all of the clip's 104 chords (F1 1.000); today's engine finds 23. Bass 126 against the clip's 120 (F1
  .976); drums 119 (F1 .996). Everything 0.8 ms late at the median.
- The new engine's own stage took 28.5 s for 30 s of music. The final check passes: playable, 0 chart issues.

**What CI found, and what I changed.** On the first push the install hook failed. songcharter's own check passed the clip, but
`packaging/ci/check_gate.py` held it to today's engine: 23 guitar notes, and 120 BPM at every tempo marker. The new engine
hears all 104 chords (F1 1.000), and as its beat finder steps by 20 ms, the tempo it writes reads 117 to 123 from
beat to beat, while no beat line is more than 19.3 ms from the clip's beat. For a chart that report.json says the new engine made,
the check now wants the clip's 104 chords in place (F1 0.95), each beat line within 30 ms, and the middle tempo the clip's.
Today's engine is checked as before. The hook also makes sure that the new engine made that chart. **This is a change to a
check that failed, so it deserves the reviewer's eye:** those files are order 3's, which said they were ready for this order.

## Planted faults

46 faults, each planted alone in a copy of the tree (the last six in the worktree, put back), each caught:

| fault | file | result |
|---|---|---|
| beats not given to assemble | `songcharter/pipeline.py` | 2 errors |
| notes not marked given | `songcharter/pipeline.py` | 1 failed |
| bass rules run too | `songcharter/pipeline.py` | 1 error |
| the engine reads the input file, not decode.wav | `songcharter/pipeline.py` | 1 failed |
| the drums alone ask for the new engine's files | `songcharter/pipeline.py` | 1 failed |
| files asked for only when the engine runs | `songcharter/pipeline.py` | 1 failed |
| runtime.json not asked | `songcharter/engines/fretformer3.py` | 1 failed, 1 passed |
| a stopped update not seen | `songcharter/engines/fretformer3.py` | 1 failed, 3 passed |
| another folder's runtime.json counts | `songcharter/engines/fretformer3.py` | 1 failed, 2 passed |
| only one way on in the missing words | `songcharter/engines/fretformer3.py` | 1 failed |
| takes not refused | `songcharter/pipeline.py` | 1 failed |
| the page keeps the number of takes | `songcharter/ui/jobs.py` | 1 failed |
| the default engine named in the command | `songcharter/ui/jobs.py` | 1 failed |
| the default named in what the queue keeps | `songcharter/ui/jobs.py` | 1 failed |
| the default named in pipeline.json | `songcharter/pipeline.py` | 1 failed |
| no notes at all is the old sentence | `songcharter/pipeline.py` | 2 failed |
| drums alone with no warning | `songcharter/pipeline.py` | 1 failed |
| the engine's warnings lost | `songcharter/pipeline.py` | 1 failed |
| the page's words on the command line | `songcharter/cli.py` | 1 failed |
| the command line's words in the page | `songcharter/cli.py` | 2 failed, 2 passed |
| the share follows the engine back | `songcharter/pipeline.py` | 1 failed |
| no progress told | `songcharter/pipeline.py` | 1 failed |
| the seed not passed on | `songcharter/pipeline.py` | 1 failed |
| the record without the engine | `songcharter/pipeline.py` | 1 failed, 1 passed |
| a path in the record | `songcharter/pipeline.py` | 1 failed |
| the scratch in the work folder | `songcharter/pipeline.py` | 2 failed |
| torch's peak told for the engine's stage | `songcharter/pipeline.py` | 1 failed |
| today's engine still asked for | `songcharter/pipeline.py` | 1 failed |
| the cache folder's name as long as before | `songcharter/engines/fretformer3.py` | 1 failed |
| golden: the engine's files kept without --engine-files' folder | `eval/golden.py` | 1 failed |
| golden: kept files not fed | `eval/golden.py` | 1 failed |
| golden: its scratch kept | `eval/golden.py` | 1 failed |
| golden: an engine that ran unasked passes | `eval/golden.py` | 1 failed |
| golden: other engine files not flagged | `eval/golden.py` | 1 failed |
| golden: two engines not flagged | `eval/golden.py` | 1 failed |
| golden: the module's changes not seen | `eval/golden.py` | 1 failed |
| golden: --rerun bass taken | `eval/golden.py` | 1 failed |
| golden: --engine in every command | `eval/golden.py` | 1 failed |
| the engine outlives the chart | `songcharter/engines/fretformer3.py` | 2 failed, 1 passed |
| the new engine by default | `songcharter/cli.py` | 1 failed |
| CI: guitar not held to the chords | `packaging/ci` | 3 failed, 4 passed |
| CI: the middle tempo not looked at | `packaging/ci` | 3 failed, 4 passed |
| CI: beat lines not looked at | `packaging/ci` | 3 failed, 4 passed |
| CI: every chart taken for the new engine's | `packaging/ci` | 1 failed, 6 passed |
| CI: the new engine held to the old figures | `packaging/ci` | 7 failed |
| CI: the hook given a chart of today's engine | `packaging/ci` | exit 1 |

The first and third stopped the shared chart from being made at all, so every test that reads it stopped with an error.

## Tests

On CI (e987b2c): 2,295 passed, 7 skipped, and the CI tools' own 128 passed.

Skipped there: two in test_engines_sections.py (no allin1), one in test_runtime.py (no onnxruntime-node), three in
test_winshortcut.py and test_wslsetup.py (LnkParse3 is not in the suite's environment; 30-install.sh runs those two files
with it: 25 passed), and `test_the_list_names_every_file_the_program_loads`, which needs the real engine's program. I
ran that one here with it: 1 passed.

Run here with scan-chart: test_pipeline, test_pipeline_fretformer3 (41 tests, new), test_fretformer3, test_cache, test_ui_jobs, test_golden,
test_docs, test_seed, test_diagnostics, test_engine3_install, test_canary: all pass, 1 skipped (the same file-list test).
packaging/ci/test_ci.py: 107 passed, 21 skipped, all for want of PowerShell here; CI runs them.

## For order 5 and the orchestrator

- `progress` is a new event on the lines the page already reads; today's page ignores it. Order 5 can show it.
- "Chart it differently" on a chart the new engine made uses today's engine, as the page has no choice yet. The page's
  estimate of the time is today's engine's too.
- The tempo a player sees on the new engine's charts moves by a few BPM from beat to beat, as above. The
  beat lines stay within about 20 ms. That follows from taking its beats as they are (PLAN 2.1); how it looks in the game
  is for a player to say.
- The engine's kept files are not keyed on title and artist: a chart made again under another title uses the same notes.
- For the promise about repeats in the project's rules: the new engine gives the same bytes within one boot, not always after a restart
  (order 2). I changed neither the rules nor PROGRESS.json.

## Not run, or not sure

- Not run: a graphics card, Windows or WSL with the real engine (CI's Windows job runs its hooks, not a chart with it); the
  page's browser tests here (CI's suite has them); the weekly check's new step, which starts counting with the next release.
- The real engine was never stopped half way by hand: Ctrl+C, a stop signal and the page's cancel are tested with a stand-in process.
- Order 5's page is not built. `parse_options` and the job's command carry the word, and nothing offers it.
- Golden files, songs and charts of these runs are in `order4/` only; nothing of them is in the branch.
- The diff and every commit message were scanned (scan_added.py: 0 findings in 1,250 added lines), and read for names, paths, lyrics
  and model names.

## Review fixes

Six minor findings, all reproduced, all fixed or tested; none refused. Three commits on top of e987b2c, last 99465d6. (The
counts and the CI run above are e987b2c's.)

| finding | reproduced | now | test |
|---|---|---|---|
| chart-1, and failure's second: `--work` with the new engine | both breaks left the old tests green, as the reviewer said; the code was right | tested | `test_a_work_folder_of_the_persons_own_holds_the_engines_scratch` |
| chart-2: one part kept, one made again | the same; the code was right | tested | `test_one_part_made_again_is_not_a_cached_stage` |
| chart-3: runtime.py said "Nothing charts with it yet" | read | corrected; words only, no test | - |
| failure: a damaged manifest is a bug, exit 3; a node that is gone is found late | both tests failed before the fix | an empty file, a list that does not read and a node that is not there count as missing: exit 2 before anything runs, both ways on named. The words are now "missing or damaged". Pasting the install line again does repair it: the install checks each file's SHA-256 | `test_a_new_engine_that_is_not_whole_stops_before_anything_runs` (two new states), `test_a_file_cut_short_counts_as_missing`, `test_a_program_list_of_another_shape_is_no_bug`, `test_a_node_that_is_gone_is_found_out_with_the_files` |
| failure: the disk's words lost | the test failed before the fix; checked after it on a real 190 MB disk filled to the last byte, and with room freed: the module's sentence both times | pipeline.json that cannot be written is a warning, and no cut-short or earlier record stays | `test_a_disk_that_stays_full_says_so`, `test_a_finished_chart_stands_without_its_record` |
| the same finding's "possibly events.log" | yes, and three more: job.json, take.json and beats.json gave a bare "[Errno 28]" | the same sentence as when the engine finds the disk full | `test_a_disk_full_for_our_own_files_is_said_too` (all four) |
| failure's first: lyrics with the new engine | the break left the old tests green; the code was right | tested | `test_the_lyrics_are_in_a_chart_of_the_new_engine` |
| failure's third: the song's arrays held | the same | tested | `test_the_songs_arrays_are_let_go_before_the_engine_runs` |

**What changes without the option:** one rare case. A chart that is finished but whose pipeline.json cannot be written now ends
as a finished chart with a warning; before, it ended with exit 2 although the song folder was there. The page and the
diagnostics zip then have no record of that run.

**Limits:** a file cut short that is neither empty nor a list (half a model) is not seen before the run: that takes its
SHA-256, a gigabyte of reading before each chart. The engine then fails and names the other engine, exit 2; this follows
from how failures are worded, and was not run with a real half model.

**Planted faults,** each alone in a copy (`order4/fixes/faults.log`); without a fault the same tests pass (24):

| fault | file | result |
|---|---|---|
| --work has no scratch folder | `songcharter/pipeline.py` | 1 failed |
| --work, the scratch beside the song | `songcharter/pipeline.py` | 1 failed |
| the stage cached when one part was | `songcharter/pipeline.py` | 1 failed |
| lyrics skipped with the new engine | `songcharter/pipeline.py` | 1 failed |
| arrays held while the engine runs | `songcharter/pipeline.py` | 1 failed |
| a list that does not read is not seen | `songcharter/engines/fretformer3.py` | 3 failed, 9 passed |
| an empty file is not seen | `songcharter/engines/fretformer3.py` | 2 failed, 4 passed |
| a node that is gone is not seen | `songcharter/engines/fretformer3.py` | 2 failed, 6 passed |
| a list of another shape is a bug | `songcharter/engines/fretformer3.py` | 1 failed |
| the record hides how the run ended | `songcharter/pipeline.py` | 1 failed |
| the cut-short record is left | `songcharter/pipeline.py` | 1 failed |
| our own files: a full disk not told | `songcharter/engines/fretformer3.py` | 4 failed |
| the beats file: a full disk not told | `songcharter/engines/fretformer3.py` | 1 failed, 3 passed |

**Golden charts, without the new engine:** run again at 99465d6 against `newengine1`: no change, and all 42 files (chart,
song.ini, report.json, four audio files, six songs) byte-identical (`fixes/gold-base.log`). It replaced this order's own
earlier run in `golden/f3pipeline`.

**Golden charts, the new engine:** its module changed, so a diff would have flagged the kept files as another code's. I made them
again with the real engine at 99465d6 (1,679 s): every guitar and bass chart and every beats file is the same bytes as the first
ones, and so are all 42 files of the six song folders. timing.json differs in two lines, the run's folder and the
time of day, so the diff between the first run and this one says "the new engine's kept files are not the same" and exits 1
for that alone (`fixes/gold2.log`). **At the landing move `order4/golden-fretformer3` as said above: it now holds the new
files;** the first ones are in `order4/golden-fretformer3-e987b2c`.

**Tests here,** with scan-chart: test_pipeline_fretformer3 (48, then the two of the finished chart alone; 50 in the file),
test_fretformer3 (92, 1 skipped: it needs the real engine's program), test_pipeline 69, test_engine3_install 64, test_canary 31,
test_docs 4, test_golden 55, test_cache 53, test_diagnostics 13, test_ui_jobs 65: all pass.

**CI:** https://github.com/neb882/song-charting/actions/runs/51665629906 on 99465d6: success. 2,316 passed, 7 skipped (the same
seven as above), the CI tools' 128 passed, all nine Linux hooks and the Windows one passed; the real install charted
its clip with the new engine again (guitar 104, bass 126, drums 119, beat lines at most 19.3 ms off).

The branch's diff and messages were scanned before the push: 0 findings in 1,479 added lines. main has moved since (reports of orders
1 to 3); I did not merge it in.

## At the landing (the orchestrator, 2026-12-24)

- Read in full: the app's code, the golden tool, CI's check. main's three report commits merged in; nothing else changed after 99465d6.
- The old path: 18 files of the six golden songs (notes.chart, song.ini, report.json) compared again with the run before this order: the same bytes.
- **kimochi_warui's bass (.522 above, .933 in the first try of the engine) is the draw of the seed, not the app.** On one boot the engine run
  by hand gives the app's chart of that song byte for byte, and gives it from the original 16-bit WAV as well as from our float decode.
  Other seeds on the same song, bass F1@50: .490 (seed 1), .980, .665, .736; guitar .745, .827, .799, .743. The .933 was seed 1 too, before the
  machine restarted: a beat or two moved by one 20 ms step and the draw went another way. On the fair test's 24 songs one take's
  F1@50 has a standard deviation of 0.0185 within a song (guitar; bass 0.027 on 9 songs), the largest gap between two seeds 0.071 (0.096).
- So several takes may be worth more here than with the old engine: they cost about 30 s each and share one beat grid. That is being
  measured, with the bars fixed first.
- The new engine's kept golden files are in `$SONGCHARTER_GOLDEN/work-fretformer3`.
