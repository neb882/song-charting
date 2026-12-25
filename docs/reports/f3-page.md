# Order 5: the page offers the new engine (f3-page)

Branch `f3-page`, from a9b45cb. The options form asks who charts the guitar and bass, "New" or "The one from 0.5"; the old
one is still first, and one constant says so (`remembered.FIRST_ENGINE`). assemble.py, engines/, pipeline.py and packaging/
are untouched: the page needed no new word or field from them.

## The choice

| line of the order | shown by |
|---|---|
| both names, near Quick/Best, one line in plain words | `test_the_form_offers_both_engines` (a browser, both values of the constant), `test_the_two_engines_are_said_alike`; pictures `options-*` |
| Quick/Best and the takes only with the old one | the same test; `test_quick_and_best_go_with_the_old_engine` |
| one line in `remembered.CHOICES`; one that is gone falls back | `test_an_engine_that_is_gone_is_the_old_one`, `test_without_its_files_new_cannot_be_ticked` (browser) |
| no files: the old one ticked, New cannot be, one thing to do; doctor's words | `test_a_pc_without_the_new_engine_says_what_to_do`: the page shows the install's own sentence, the one doctor notes, and its own ("paste the install line again") only where the install left none |
| only drums: grey, not refused | `test_the_drums_alone_leave_the_choice_grey_and_in_place` (nothing on the page moves), `test_the_drums_alone_have_no_engine_to_choose` |
| the estimate, linear, per part; the old one's as it was | `test_the_new_engines_time_by_hand`, `test_the_measured_parts_fall_inside_the_new_range`, `test_a_job_for_the_new_engine`, `test_each_engine_has_its_own_time` |
| the same song with the other engine is another chart | `test_the_other_engines_chart_is_another_chart`, `test_a_song_first_charted_by_the_new_engine`, `test_both_engines_wait_side_by_side` |
| one constant for the default, both values tested | `test_one_line_says_which_engine_comes_first` (the module with that line written either way); every test file of the page run once with it at NEW (below) |
| Quick/Best could come back under the new engine by one constant | `remembered.TAKES_ENGINES`, read by the server, the page and the options' parser; `test_quick_and_best_go_with_the_old_engine` |

**Where the second chart goes.** The other engine's chart is the song's next version, `v<N>` under the first chart's folder
name, so Clone Hero has the two as versions. The same song sent again with the same engine replaces the version the form
made with that engine (corrected in "Review fixes").

## Afterwards

| line | shown by |
|---|---|
| "Chart it differently" keeps the chart's engine unless the other is chosen; a 0.5 chart of 4 takes; its words | `test_chart_it_differently_with_either_engine`, `test_two_charts_of_one_song_say_who_made_them` (browser) |
| a 0.5.1 queue entry with 4 takes | `test_the_state_folder_of_0_5_1_is_read_as_it_is`; and a real one (below) |
| the engine named only between two charts of a song | `test_the_library_says_which_engine_and_what_is_possible`, `test_two_charts_of_one_song_say_who_made_them` |
| a failed job: order 4's words, a button for the way on | `test_a_failed_song_can_go_to_the_other_engine`, `test_the_other_engine_never_replaces_a_good_chart`, `test_a_song_the_new_engine_cannot_chart_goes_on_with_the_other` (browser) |
| `progress`: what it does now, and the time left from its share | `test_the_page_shows_what_the_new_engine_is_doing` (browser), `test_the_time_left_from_how_fast_the_new_engine_goes`, `test_what_the_new_engines_cache_had_is_not_its_pace` |

The button is there where the engine's error names the old one: files missing, no beat, no notes, failed. Its errors for a
full disk, for running out of memory and for taking too long name another way on (free the disk, close programs), so they
have "Try again" alone.

## The credit and the words

- "Built with Autochart", linked: beside the choice, at the foot, in README.md: `test_the_credit_is_there` (as written) and
  `test_the_credit_is_seen_in_the_page` (seen in a browser at 1280 and 420, and no sideways scroll).
- README, the guide (the choice, the 1 GB, how to get missing files, one sentence on non-commercial use) and DESIGN 2.7 and
  4.5; CHANGES "Next" by widening its first line. `test_the_two_engines_are_said_alike` holds the three to the same words.

## Looked at

89 pictures, 23 states (22 at 1280 and 420, light and dark; the second tab once): `order5/shots`, made by `order5/shots.py` with the
real page and server and a stand-in for the chart program. No state scrolls sideways. I looked at each state in both widths
and both themes; the lower half of the long pages (Listen, Your charts) in light, and in dark for three
of the states. What the pictures changed:

- after "found no beat", Try again was the main button though the words say to choose the other: now the other comes first;
- "New charts on the CPU" read as "new charts": now `"New" works on the CPU, not on the GPU`;
- with the drums alone that line still gave New's minutes: hidden, its place kept.

Also run once by that script, not in the suite:

- **An old tab.** 0.5.1's own page (its files from the tag) on the new server with New first: its song went out with its
  4 takes and no engine, was charted by the old one, and it showed a chart by the new one without an error.
- **Two tabs** (two browsers), the same song with one engine each: both in the list, version 1 and version 2.
- **A 0.5.1 home**, made by 0.5.1's own code and page (`order5/old_home.py`): the finished song, its rating and marked spot
  were there, and the song that waited on 4 takes was charted with them by the old engine. 0.5.1 kept no choices.json (the
  page remembers since audit order 10), so there were no choices to read.

## Numbers

| what | value | from |
|---|---|---|
| New, the first part (guitar) | 27.2, 146.1, 200.5, 195.2, 510.8 s for songs of 30, 175, 241, 288, 600 s | order 4's take.json files (`3b/first`, `clip`, `long`) |
| New, the bass after it | 8.0, 26.4, 41.6, 27.6, 111.0 s | the same |
| the range used | first 0.30 to 1.00 s a second + 0 to 10 s; later 0.05 to 0.20 + 0 to 5 s | `estimate.NEW_FIRST`, `NEW_LATER` |
| the page, 241 s, a PC with a GPU | "about 2 to 8 minutes", called a first estimate | picture `options-new` |
| the time left, 0.7 to 1.4 of its own pace | held the truth on 69 of 72 looks; the misses up to 7 s, in the shortest song | order 2's check 3a event files (`order5/left.py`) |

One more run, which shared the machine with others, took 1.16 s a second and is outside the range. The low end is a guess at
a faster desktop. The friend's PC is not measured.

## Tests

`python -m pytest tests/<file>`, each file by itself, none skipped (Chrome, ffmpeg and scan-chart were there): ui_engine 28
(new), ui_estimate 70, ui_remembered 31, ui_server 94, ui_browser 33, ui_queue 22, ui_jobs 65, ui_library 14, ui_feedback 79,
docs 5. pipeline_fretformer3: 49 passed and 1 failed; that test was corrected and passed alone, the file not run whole again.

With `FIRST_ENGINE = NEW` on a copy: the same ten files, one test failed, which took the old engine first for granted; it now
says so, and ui_engine passes whole both ways.

## Planted faults

48, on a copy (`order5/faults.py`, `faults.log`, `faults2.log`). 45 were caught at once. The other three:

- the takes sent by the page with New: I had named the wrong test, and no other looked at it. A line in the browser test does.
- **the form's default written beside the constant: nothing caught it.** `test_one_line_says_which_engine_comes_first` is new.
- **Best forgotten while New is chosen: nothing caught it.** A line more in `test_quick_and_best_go_with_the_old_engine`.

All three are caught now. The faults, by line: the choice 0 to 14, the estimate 15 to 21, folders and the list 22 to 26, progress
27 to 29, afterwards 30 to 41, the credit and the words 42 to 47.

## GitHub

The pushed head eea22a8, run https://github.com/neb882/song-charting/actions/runs/51682139220: **green** (windows, linux
hooks, linux suite: 2365 passed, 7 skipped, and 128 passed in the job's first step). The seven: two want an allin1 Python,
one the new engine's program, one onnxruntime-node, three LnkParse3; none is in a test file of the page.

The run before it, on 38b2a80 (https://github.com/neb882/song-charting/actions/runs/51679928651), failed in linux (hooks);
its suite was cancelled unfinished by the next push. `packaging/ci/linux.d/30-install.sh` stopped at "the healthy install
changed the files above", naming `uv-cache.key.part`. This branch changes nothing in packaging/, and the same hook passed on
the next push, which only added tests and docs. As I read it (not reproduced): the hook ends an install by closing its window;
if that falls between install.sh writing `uv-cache.key.part` and renaming it, the file is left, the next install uses it up,
and the hook's list of allowed changes names only `uv-cache.key`. It can fail any branch now and then. Allowing
`uv-cache.key.part` in that list would end it; packaging/ was not mine to touch.

## Not run, not sure

- No real chart by the new engine was made through the page here; the browser runs use a stand-in for the chart program.
  Order 4's real charts and CI's real install went by the command line.
- No golden run: the charting path is not touched. The full suite ran only on GitHub.
- Nothing was run on Windows or in WSL, and no other browser than Chrome.
- The page's header still says "guitar on the GPU" on a PC with one, which is true of the old engine only. The line under the
  choice says where New works. Order 8 may want the header to say it too.
- **For order 8:** the engine of every song sent from the form is remembered, the default too. Whoever charted with a build
  between this and order 8 keeps "The one from 0.5" after the constant changes, and sees "As last time". The friend's 0.5.1
  remembers nothing, so he gets the new default.

## Review fixes

Ten findings, state-1 to state-4 and six on the words, their tests and the credit. Every one was right; none is refused.
Each was seen failing before its fix, by its new test or by the planted fault it names.

| finding | what was done | shown by |
|---|---|---|
| **state-1** (major): Try again replaced the other engine's good chart | Try again, whoever charts, looks at the song's charts and at its songs that wait or chart. Where the other engine has that version, it gets one of its own. The wrong "already in the list" is gone too | `test_a_plain_try_again_never_replaces_the_other_engines_chart` (failed and cancelled, both ways round, the rating kept), `test_a_plain_try_again_while_the_other_engines_song_waits` (charting, waiting); picture `retried-both-kept` |
| state-2: version 1 deleted, the kept version 2 replaced | the form replaces only the version that the form made with that engine; versions.json keeps its number. Version 1 deleted is made anew, as on main | `test_a_version_kept_on_purpose_is_never_replaced_from_the_form` |
| state-3, words-panel: the engine could be lost unseen | tests only; the code was right | `test_the_engine_chosen_in_the_panel_goes_all_the_way` (with and without lyrics, the file dropped again), `test_the_way_on_keeps_its_engine_when_the_file_is_asked_for`, `test_a_chart_whose_engine_is_gone_offers_the_other` |
| state-4: Best lost by one song with New | the form keeps Best ticked out of sight with New: not sent, not named | `test_best_is_back_with_the_one_from_0_5` (browser), `test_quick_and_best_go_with_the_old_engine` |
| **words-timing** (major): "its timing is closer" | gone from the page, README, the guide and CHANGES; the new sentence is below | `test_the_two_engines_are_said_alike` |
| words-credit: the test was blind | both themes, both widths, either engine, the drums alone, New's files missing; opacity, colour against its background, place in the window | `test_the_credit_is_seen_in_the_page` |
| words-drums: "the drums are the same" | the guide says that their places can shift a little and that their levels below Expert can differ; the panel says that changing engines can shift drums and sections | `test_the_two_engines_are_said_alike`; pictures `differently-*` |
| the orchestrator's note: "New charts" | in quotes, in the panel and the guide | `test_the_engine_chosen_in_the_panel_goes_all_the_way` |

**The sentence now:** "New finds more of the notes a person would chart, above all in fast guitar parts. Its guitar moves along
the neck more like a person's chart, and its bass has fewer extra notes. It can leave a gap in a song, though." Behind it:

| words | figure, the one from 0.5 to New | from |
|---|---|---|
| more of the notes | recall: guitar 0.81 to 0.90, bass 0.79 to 0.88 | docs/reports/new-engine-fair-test.md; bass: `order5/bass_pr.py` on `fair/check-recompute/rows.json` |
| fast guitar parts | F1 in the 10 densest seconds 0.77 to 0.86 | the fair test's report |
| moves along the neck | hand movement +0.134, at equal note counts +0.087 | the same |
| fewer extra notes | bass precision 0.71 to 0.90 and 0.93 (seeds 1, 2) | `order5/bass_pr.py` |

The old words came from this order's brief, which still has them ("its timing is closer"): it is the orchestrator's to correct.

**state-2 goes further than the finding.** The same fault would have hit the new engine: a version asked for with "Chart it
differently" was replaced by the next song from the form. A chart does not say which way it was asked for, so versions.json
now has a second kind of entry, `"<song> <engine>": <seed>`. 0.5.1 reads the file as before (it looks up the song alone).
If that file cannot be written, a song sent again gets one more version; nothing is replaced.

**Found in the new pictures:** where New made a chart and its files are gone, the panel asked "Which one this time?" over one
button, and the line above it said that the bass stays, which is not so. Both are put right.

**Planted faults:** 31 for these fixes (`order5/faults_rev.py`, `faults_rev.log`, `faults_rev2.log`): all caught.

**Pictures:** the changed screens again, 1280 and 420, light and dark (`order5/shots2`, by `shots2.py`): 80 files, 20 states.
No state scrolls sideways. I looked at every state in both widths and at least one theme each, most of them at reduced size and
the long ones only where they changed. One run of about seven stopped in the
script's step for "two charts of one song" with "no such element" at a click; as I read the code (not reproduced), a stand-in chart
that ends before the page has listed it is drawn twice, and the second drawing closes the panel. The tests and the script now
end a song only after it is listed as charting. The page itself was not changed for it.

**Tests,** each file by itself, none skipped: ui_engine 41 (28 before), ui_estimate 70, ui_server 94, ui_browser 33,
ui_queue 22, ui_jobs 65, ui_remembered 31, ui_library 14, ui_feedback 79, docs 5, and `-k who_reads` of pipeline_fretformer3 1
(49 not selected). With `FIRST_ENGINE = NEW` on a copy: ui_engine 41, ui_remembered 31, docs 5, ui_browser 33, all passed.

**Not run:** as above, no real chart by the new engine through the page, no golden run (the charting path is untouched), the
full suite only on GitHub.

**GitHub:** the pushed head 01c0070, run https://github.com/neb882/song-charting/actions/runs/51692990594: **green** (windows,
linux hooks, linux suite: 2378 passed, 7 skipped, and 128 passed in the job's first step). 13 more than before, the new page
tests; the seven skipped are the same as above.

## At the landing (the orchestrator, 2026-12-24)

- Read in full: the diff at eea22a8 and the fixes after it; the screens of the first set (options, missing files, drums alone, the panel, a
  failure, progress, two engines in the list) and the changed ones of the second. Nothing further to change.
- The brief's words "its timing is closer" were wrong for the guitar, as the review says; the sentence above is the one that stands.
- The install hook's list (`uv-cache.key.part`, under GitHub) is put right with the next change that touches code.
- No real chart by the new engine has been made through the page yet: that is part of the owner's PC checks before the release.
