# The new engine's module (f3-inside, order 2)

Branch `f3-engine`, from main 4d3cc65. Guitar and bass (drums run the same way) can now be made with Fretformer 3 by calling
`songcharter.engines.fretformer3.generate`. Nothing calls it yet: no option, no page entry, no change to what a chart run does.

## What was built

| file | what |
|---|---|
| `songcharter/engines/fretformer3.py` | writes the engine's job, runs the engine's own command once a part, checks its answer, keeps the charts, writes the beat list |
| `songcharter/engines/fretformer3_settings.json` | the fair test's settings, one job a part (package data) |
| `songcharter/engines/fretformer3_threads.cjs` | the thread preload: 3 threads for every model session (package data) |
| `pyproject.toml` | one line: the two data files go into the package |
| `tests/test_fretformer3.py` | 82 tests with a stand-in engine run by the real node (52 before the review) |
| `docs/DESIGN.md` | §2.7 "The new engine", and a row in §2.0's table |

## Done when

| line | what shows it (tests/test_fretformer3.py unless said) |
|---|---|
| a good run | `test_a_good_run_gives_each_part_and_one_beat_list`, `test_drums_run_the_same_way`; the six songs below |
| a part with no notes | `test_a_part_with_no_notes_is_left_out_and_said`; the real engine on 20 s of clicks: guitar and drums made, "bass: the engine found no notes (is the bass silent?): the part is left out" |
| no beat found | `test_no_beat_found_stops_and_names_the_other_engine`; the real engine on 20 s of silence: "The new engine found no beat in this song, so it cannot chart it. Choose "The one from 0.5" and chart it again." |
| a missing model | `test_a_missing_model_is_said_before_anything_runs`, `test_a_model_lost_while_it_ran_is_a_missing_file`, `test_a_node_that_is_not_there_is_a_missing_file` |
| a failed job | `test_a_failed_job_says_the_engines_words_without_folders`, `test_an_engine_that_cannot_start_is_a_failed_one`, `test_a_run_that_says_it_is_done_without_a_chart_is_a_failed_one` |
| a kill | `test_a_killed_engine_is_most_likely_out_of_memory` (SIGKILL) |
| a timeout | `test_an_engine_that_takes_too_long_is_stopped` (and its process is gone) |
| the job names work/decode.wav | `test_the_job_names_the_decode_and_the_engine_folder` |
| the settings are the fair test's | `test_the_settings_are_the_fair_tests` (a hash of the settings for each part). Here: the module's whole job equals 124 of the fair test's and run.py's job files (guitar, bass, drums; several seeds), apart from the job's id, its date and the engine folder |
| beats from the chart's tempo map | `test_the_beats_are_the_charts_tempo_map` |
| different SyncTracks refused | `test_parts_on_different_beats_are_refused`; `test_a_kept_part_on_older_beats_is_made_again` |
| a second call from the kept files | `test_a_second_call_answers_from_the_kept_files`; on the six songs under 1 s each |
| another seed reuses stems and beats | `test_another_seed_reuses_the_stems_and_the_beats` |
| another install or device does not | `test_another_install_or_device_reuses_nothing` (since the review, every input of the key: Review fixes below) |
| the package holds the two data files | `test_the_built_package_holds_the_two_data_files` (builds the wheel and compares the bytes) |
| check 3a | below |

## Check 3a: the module against run.py

**12 of 12 chart files are byte-identical.** Bar: byte-identical. Nothing was tuned.

| song | part | notes | bytes | run.py's SHA-256 | the module's | equal |
|---|---|---|---|---|---|---|
| all_the_small_things | guitar | 683 | 25826 | `c2a70872f9d4` | `c2a70872f9d4` | yes |
| all_the_small_things | bass | 663 | 16076 | `f8846fbfb3e2` | `f8846fbfb3e2` | yes |
| take_me_out | guitar | 872 | 24678 | `267443a59fbf` | `267443a59fbf` | yes |
| take_me_out | bass | 701 | 17650 | `2b59addb5c8b` | `2b59addb5c8b` | yes |
| drunk_drivers | guitar | 610 | 22605 | `dc496614648a` | `dc496614648a` | yes |
| drunk_drivers | bass | 499 | 14920 | `b4071526910d` | `b4071526910d` | yes |
| creep | guitar | 886 | 20813 | `be0ee1707c8d` | `be0ee1707c8d` | yes |
| creep | bass | 459 | 13820 | `a0fb9732bb30` | `a0fb9732bb30` | yes |
| kimochi_warui | guitar | 1253 | 42147 | `d21fc8c69faf` | `d21fc8c69faf` | yes |
| kimochi_warui | bass | 466 | 14384 | `5040d6bac419` | `5040d6bac419` | yes |
| lucretia | guitar | 1443 | 34644 | `3a5e878a18ce` | `3a5e878a18ce` | yes |
| lucretia | bass | 1131 | 25585 | `7c253d78fa5e` | `7c253d78fa5e` | yes |

Same machine and boot, processor, 3 threads, the engine's seed 1, both sides through `tools/heavy.sh`, 15:27 to 16:33 UTC on
2026-12-24. The two sides differ on purpose where songcharter will differ from the fair test:

| | run.py | the module |
|---|---|---|
| input | the song's original WAV | songcharter's own decode, work/decode.wav |
| ffmpeg | 6.1.1 | 9.0.2 (the one songcharter's Python brings) |
| node | 22.24.0 | 24.24.0 |
| engine folder | the test's | `src3/` and `models3/` with only the files `needed()` lists |

A song took the module 150 to 416 s for both parts (the times include other work on the machine) and under 1 s from the kept
files. The module ran from a copy made just before the last edit to it: that edit (and a comment) only turns a missing node into a plain
message (`diff` shows one `try`). Thread count on the real engine: a logger behind the preload saw 3 threads on all 19
model sessions of a guitar and bass run. Files: `check3a/compare.txt`, `side_run.log`, `side_b.log`, `charts/`, `sideB/*/f3/`,
`threads.txt`.

## What the real engine taught

1. **The list of files was wrong, and only the real engine said so.** The beat finder does not start on the processor without
   its two graphics-card files (`md_beat_core.onnx`, `md_beat_frontend.onnx`, 82 MB): it looks for them before it chooses
   their processor versions (read in its code). They are in `needed()` now. **For order 3:** the download must have them.
   `needed(parts)` was proven by runs from a folder with only the listed models in it (guitar, bass and drums).
2. **This engine never says "No beat was found".** On silence it finds 0 beats and then fails in its note stage with a technical
   line. The module goes by the number of beats.
3. A second of a pure tone gives beats but no notes in any part: `Song.parts` is empty. **For order 4:** that needs its own
   sentence; the module does not stop.
4. The engine puts its own default in for a setting it does not take, and another beat finder if md-beat is absent, without
   failing. The module compares the answer with what was asked and refuses the run.
5. The beats of a chart's tempo map and those in timing.json are not the same: up to 2 ms apart on the six songs. The downbeats
   come from timing.json and lie up to 20 ms from the nearest beat (8 to 39 a song by more than 5 ms). **For order 1:** match a
   downbeat to its nearest beat, not to an equal one.

## Faults planted

One at a time in a copy of the tree, the test file run on each (`order2/faults.py`, results in `faults.log`, `faults2.log`).
49 faults, all caught in the end. One was missed at first (refused parts stayed kept): the test now looks at the kept files.

| fault | first test that fails |
|---|---|
| a part without notes stays in | `test_a_part_with_no_notes_is_left_out_and_said` |
| no beat is an ordinary failure | `test_no_beat_found_stops_and_names_the_other_engine[how2]` |
| a finished run without beats is taken | `test_no_beat_found_stops_and_names_the_other_engine[how0]` |
| the engine's own no-beat words are not read | `test_no_beat_found_stops_and_names_the_other_engine[how3]` |
| files are not looked for before the run | `test_a_missing_model_is_said_before_anything_runs` |
| files are not looked for after a failure | `test_a_model_lost_while_it_ran_is_a_missing_file` |
| folders stay in the engine's words | `test_a_failed_job_says_the_engines_words_without_folders` |
| stderr is not read | `test_an_engine_that_cannot_start_is_a_failed_one` |
| a kill is an ordinary failure | `test_a_killed_engine_is_most_likely_out_of_memory` |
| the time limit does nothing | the run never ends: `test_an_engine_that_takes_too_long_is_stopped` |
| the time limit is not told apart | `test_an_engine_that_takes_too_long_is_stopped` |
| a Ctrl+C leaves the engine running | `test_whatever_ends_songcharter_early_stops_the_engine` |
| a full disk is an ordinary failure | `test_a_full_disk_is_said` |
| a chart cut short is not said | `test_a_chart_that_stops_early_is_kept_with_a_warning` |
| a done run without a chart is taken | `test_a_run_that_says_it_is_done_without_a_chart_is_a_failed_one` |
| other settings are taken | `test_a_run_with_other_settings_than_asked_is_refused[how0-temperature]` |
| another beat finder is taken | `test_a_run_with_other_settings_than_asked_is_refused[how2-beat` |
| another device is taken | `test_a_run_with_other_settings_than_asked_is_refused[how3-webgpu]` |
| the device is not pinned in the environment | `test_the_job_names_the_decode_and_the_engine_folder` |
| the job names another file | `test_the_job_names_the_decode_and_the_engine_folder` |
| a setting changed | `test_the_settings_are_the_fair_tests` |
| the seed goes in one place | `test_the_settings_are_the_fair_tests` |
| the app's seed 0 is the engine's 0 | `test_a_good_run_gives_each_part_and_one_beat_list` |
| the preload sets no threads | `test_the_job_names_the_decode_and_the_engine_folder` |
| the preload takes any thread count | `test_the_preload_refuses_a_thread_count_that_is_none[]` |
| the beats are timing.json's | `test_the_beats_are_the_charts_tempo_map` |
| one beat short | `test_the_beats_are_the_charts_tempo_map` |
| no downbeats | `test_the_beats_are_the_charts_tempo_map` |
| different tempo maps are taken | `test_parts_on_different_beats_are_refused` |
| a kept part on older beats is not made again | `test_a_kept_part_on_older_beats_is_made_again` |
| nothing is answered from the kept files | `test_a_part_with_no_notes_is_left_out_and_said` |
| damaged kept charts are used | `test_a_damaged_kept_file_is_made_again[notes.chart]` |
| the kept files' key is not looked at | `test_another_song_is_made_again` |
| each seed has a cache of its own | `test_another_seed_reuses_the_stems_and_the_beats` |
| the cache folder does not carry the install | `test_another_install_or_device_reuses_nothing[onnxruntime]` |
| the cache folder does not carry the device | `test_another_install_or_device_reuses_nothing[device]` |
| the catalog is not in the install's key | `test_another_install_or_device_reuses_nothing[weights]` |
| onnxruntime is not in the install's key | `test_another_install_or_device_reuses_nothing[onnxruntime]` |
| the package leaves the preload out | `test_the_built_package_holds_the_two_data_files` |
| the package leaves the settings out | `test_the_built_package_holds_the_two_data_files` |
| the beat finder's list is short again | `test_the_one_list_names_what_a_run_needs` |
| another module uses it | `test_it_is_not_offered_anywhere_yet` |
| report.json gets a path | `test_a_good_run_gives_each_part_and_one_beat_list` |
| a seed below 0 is taken | `test_a_call_that_cannot_be_right_is_refused[bad3]` |
| node not there is a traceback | `test_a_node_that_is_not_there_is_a_missing_file` |
| the run's own files stay | `test_a_good_run_gives_each_part_and_one_beat_list` |
| refused parts stay kept | `test_parts_on_different_beats_are_refused` |
| the refused beats stay in the cache | `test_parts_on_different_beats_are_refused` |
| the job asks for the stems | `test_the_settings_are_the_fair_tests` |

## Checks

| check | result |
|---|---|
| `python -m pytest tests/test_fretformer3.py` (after main was merged in) | 52 passed in 7.77s |
| the same with `tests/test_engines_autochart.py tests/test_install.py` (before the merge) | 173 passed in 89.24s |
| GitHub, 663ed95 (before main was merged in), run 51616943997 | green: Linux suite 2021 passed, 6 skipped (none of this order's); Linux hooks; Windows |
| GitHub, 1aa4abf (the branch's end, main merged in) | green, run 51627203318: Linux suite 2050 passed, 6 skipped; Linux hooks; Windows |
| `scan_added.py` before each push, and the commit messages read | 0 found |
| nothing written under the fair test's folder: a hash over every file's name, size and time, before and after | equal |

## Not run, not known

- **A graphics card.** The module runs on the processor only (`DEVICES`); "another device" is a stand-in test.
- **Windows and WSL.** Nothing here was run on the friend's or the owner's system. The stand-in tests ran on GitHub's Linux.
- **Node 24.19.0 with the real engine:** the real runs used 24.24.0 (and 22.24.0 for run.py). GitHub's stand-in tests use 24.19.0.
- **Drums byte for byte:** drums ran once on the real engine (20 s of clicks), not compared with run.py.
- **Other seeds on the real engine:** 3a is engine seed 1 only, as ordered.
- **The full suite and a golden run here:** GitHub ran the suite. No module a chart goes through changed, so no golden run.
- A real kill for memory and a real full disk: stand-ins only.
- The charts were compared, not judged: nobody has played one.

## Review fixes

All five findings were reproduced first (on 1aa4abf) and fixed. None was refused. Commits 8052ab3 and 2fe0fbc.

| finding | before, as reproduced | now | test that fails without it |
|---|---|---|---|
| F3E-1: kept charts did not go with the engine's code | another program with the same version, manifest and catalog: both kept parts used again, both after a clean update and after one that brings our settings and leaves the old program | `install_key` hashes the program's code as it is on disk (every .cjs, .mjs, .js and .json in `engine`, `electron`, `config`, `shared`, and package.json; 22 to 28 ms). Both updates: nothing reused | `test_another_install_or_device_reuses_nothing` (program, a file it loads, a file not in the list, package.json), `test_another_program_makes_its_own_chart_and_beats` |
| F3E-2: five inputs of the key without a test | each removed: 51 of 51 pass | a case for each input | the same test (manifest, the three shared models, settings, preload), `test_another_model_of_one_part_makes_that_part_again` |
| F3E-3: six of the eight compared settings without a test | only seed and temperature compared: 51 of 51 pass | a case for each of the eight | `test_a_run_with_other_settings_than_asked_is_refused` |
| F3E-4: `needed()` did not name the program's files | the real program without `generationStages.cjs`: "failed", choose the older engine | `needed()` lists the 62 program files a run loads. The same loss: "missing", 1 file, "paste the install line again", and nothing runs | `test_a_lost_file_of_the_program_is_a_missing_file`, `test_the_one_list_names_what_a_run_needs`, `test_the_list_names_every_file_the_program_loads` |
| F3E-5: a folder with a space stayed in the engine's words | "... not found: A Person/song charter/models3/..." | "... not found: manifest.json"; an apostrophe in a name and file:// paths too | `test_a_folder_with_a_space_in_its_name_is_not_said_either` |

**The list of 62 was checked on the real engine.** From a folder with only these 62 of the program's 715 files it made guitar, bass and
drums of 20 s of clicks: three charts and the beat list byte-identical to those from the whole program. The first try failed: following
the imports alone had missed `engine/lib/onnx/package.json`, which says what a folder stands for. That failed run also showed a second
fault: what the engine tells only as an event was lost ("The engine's own words: none"). Fixed, with
`test_what_the_engine_tells_only_as_it_runs_is_said_too`. `test_the_list_names_every_file_the_program_loads` follows the real program's
imports; it is skipped where the program is not there (GitHub), and passed here with SONGCHARTER_AUTOCHART set. Run it when the commit moves.

**Faults:** the 49 from before (the two about the key rewritten for the new code) and 26 new ones, one at a time: 74 caught, 1 missed (the
key reads only the `engine` folder). The test now adds a file to each of the four folders, and that fault is caught (`fixes/faults.log`,
`faults2.log`; the reproductions are in `fixes/repro.log` and `fixes/mut/mut.log`).

**What stays as it is:**
- Of onnxruntime-node only package.json is looked for. Another lost file of that package still ends as "failed".
- `Song.record()` names our settings' commit, also where an update left the old program on disk; `install` tells the two apart.
- `_plain` drops the first of two unquoted paths with only words between them: it would rather lose a word than show a folder.
- The reviewer's `mut.log` has other faults the tests do not catch that it did not report as findings (such as the exit code or the old
  job folder not looked at). They were not looked into.
- Check 3a was not run again: the job, the settings and the command are unchanged.

**Checks:** `python -m pytest tests/test_fretformer3.py` with the real program there: 82 passed in 14.63s. `scan_added.py` before each push:
0 found (it first found three made-up home paths in the new tests; they were replaced before anything was pushed). GitHub: run 51637450766 on 2fe0fbc is green (Linux suite 2079 passed, 7 skipped; Linux hooks; Windows). One of the skipped is this order's: the test that needs the real program. The run on 8052ab3 was cancelled by the next push.

## For the next orders

- **Order 3:** its list on f3-install holds all 62 program files `needed()` now names (compared here). Check the installer's list against `fretformer3.needed(fretformer3.PARTS)` and its commit against
  `fretformer3.settings()["appCommit"]`. The folders are `src3/`, `models3/` and `node_modules/`.
- **Order 4:** refuse to run this engine while runtime.json says that `engine3` is not ready: otherwise a chart the old program made is
  recorded under the new commit. `Song.record()` is what report.json can take (no paths). `EngineError.reason` is a word for the page; it is not
  called `kind`, because cli.py reads an attribute of that name. `test_it_is_not_offered_anywhere_yet` is to be deleted there.
- **Order 1:** the engine's downbeats are not exactly on the beats of its tempo map; see 5 above.
