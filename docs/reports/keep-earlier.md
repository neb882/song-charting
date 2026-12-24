# Charting a song again never destroys the chart you had: report

Branch `keep-earlier`, from 0e88225; first head 66a0c90, merged at 212103b after two reviews (their fixes are below).

## What changed

- `songcharter chart --keep-earlier DIR`. The page's server passes `<home>/replaced`; without the option the command
  line is as before.
- `assemble._install` / `_swap`: at the swap, an earlier folder whose notes.chart differs from the new one, or that
  holds files of the person's own, moves whole to `DIR/<yyyyMMdd-HHmmss>/<its name>` (`-2`, `-3` in the same second).
  Two renames; when DIR is on another file system: copy, put the new one in place, delete the old one last. A swap that
  fails leaves the old chart where it was, with an error in plain words. Same notes: nothing kept.
- `check_output` no longer refuses the person's own files when the option is given.
- A `.failed` build that was edited, or has no recorded hash, is not cleared by the next good build.
- report.json has `notes_sha256`; `assemble.edited` compares it. The `result` event has `earlier`; a new event
  `earlier` says where the folder went.
- `Jobs._put_back`: a chart cancelled or killed after the swap (the preview runs after it) puts the earlier chart back.
- Page: one line in the options ("You edited this song's chart by hand. ..."), one row on the Done screen ("Your
  earlier chart of this song was kept." with Open). No path comes from the page.
- docs/DESIGN.md: the module table, 2.13 and 4.5.

Charts do not change: nothing before `_install` was touched but one new key in report.json, written after notes.chart.
No golden run was made (the wave's rule).

## Checks

- The affected test files (test_ui_server, test_ui_jobs, test_ui_library, test_ui_feedback, test_ui_estimate,
  test_diagnostics, test_assemble, test_pipeline): 1 failed, 447 passed. The failure was test_chart_events, which pins
  the result event's keys; its expectation was updated, and it passed in a run of 5 selected tests of test_pipeline.
  The whole set was not run again after that.
- test_stems_out, test_golden, test_install: 99 passed.
- tests/test_keep_earlier.py: all 15 pass.
- 21 faults planted in a copy, each turned a test red, among them today's behaviour (the option not passed), run
  against two tests.
- A swap between two real file systems (tmpfs and the disk): the old chart kept, the new one in place.
- The real page in Chromium, stand-in engines: chart, edit, chart again with stems, Open. 1280 and 700 px, light and
  dark: no sideways scrolling, no page errors. Screenshots looked at and deleted.
- The full suite and CI were not run.

## Open

1. The rule goes by notes.chart alone, as the order says: an edit of song.ini only, or a picture swapped under a name
   songcharter wrote, is still replaced with no copy when the notes come out the same.
2. "<name> (stems)" still refuses a file of the person's own, with advice a page user cannot follow
   (`check_stems_folder`). The order names only `check_output`.
3. Killed in the instant between the swap and its event (microseconds), or the server killed during the preview: the
   earlier chart is safe in `replaced/`, but not put back, and the page does not say so.
4. Nothing prunes `replaced/`. Where the guitar differs from run to run (CUDA), each plain re-chart keeps a folder.
5. A `.failed` build from an older version has no hash, so the next good chart leaves it in the list.
6. A chart that dies after its build is in place (the system stops it during the preview) loses that new build in
   favour of the earlier one, when an earlier one was moved.
7. The guide (docs/guide/windows-wsl.md) does not mention the kept chart.

---

# Nothing a person changed in a chart's folder is lost when the song is charted again: the review's fixes

Branch `keep-earlier`, on top of 66a0c90. No golden run and no full suite here (the order's limits): CI runs the suite.

## The rule, in one function

`assemble.as_built(folder)` compares a folder with its report.json's new `files` ({name: SHA-256} of every file but
report.json itself; it replaces `notes_sha256`):

- True: every listed file is there and unchanged, and nothing else is but the system's clutter (dotfiles, Thumbs.db,
  desktop.ini);
- False: a file was changed, added or removed;
- None: it cannot be told (no record, as in an older version's chart, or a file that cannot be read).

Only True allows deleting. With `--keep-earlier`:

- `_install` replaces in place only when it is True and notes.chart is the same as the new build's; else the whole
  folder moves aside (`_swap`), an older version's chart too.
- A stale `.failed` is cleared by the next good chart only when it is True.
- `Jobs._put_back` (section B) deletes the unfinished new chart only when it is True, else moves it to `replaced/`.
- The page's sentence shows only on False: "You changed files in this song's chart folder: charting it again makes a new
  one, and yours is kept."

The hash is `runtime.file_sha256`, which was there and streams.

Without the option: album.* counts as the person's, as a background does, when the report's `art` says the build added
none or another one, or has another size for it. Where the report has `files`, the SHA-256 counts too. A report with no
`art` record is accepted as before.

## What the app writes into a finished chart's folder

Nothing, by reading every write in the page's server, jobs, feedback, install, zip, listen, preview, stems and pipeline
code. Ratings go to `state/`, zips to `exports/`, listen and the preview into the work folder, stems into
"<name> (stems)" beside the chart, versions into `v<N>/` beside it, and Install copies out of the folder. Thumbs.db,
desktop.ini and dotfiles, which the system may leave there, do not count.

## Tests

| Change | Test (tests/test_keep_earlier.py unless named) |
|---|---|
| A cover added, song.ini changed, song.ogg replaced, a file or notes.chart removed (A, C4a); untouched: in place | test_anything_changed_beside_the_notes_is_kept (real server and child) |
| No record: moved, and not called edited (C4c) | test_a_chart_of_an_older_version_is_moved_and_not_called_edited (the same) |
| `.failed`: edited or with no record stays (C4b), untouched is cleared | test_a_failed_gate_and_the_failed_chart_he_edited (the same) |
| F2; a person's file in `.failed` refuses nothing (C4d) | test_a_failed_gate_cancelled_leaves_both_folders (the same) |
| F3 | test_a_cancel_after_the_result_keeps_the_new_chart (the same) |
| F4 | test_a_chart_that_fails_after_its_build_puts_the_earlier_one_back (the same) |
| B | test_a_new_chart_changed_before_the_cancel_is_kept (the same); test_a_put_back_that_fails_loses_neither_chart |
| album.* without the option | tests/test_assemble.py: test_a_persons_album_art_in_an_earlier_builds_folder_is_kept |
| `files` recorded, also in `.failed` | tests/test_assemble.py: test_a_failed_gate_leaves_the_output_alone |
| The page's sentence | test_the_page_says_so |

test_a_failed_gate_leaves_the_output_alone put an unrecorded album.jpg into a chart and expected it deleted; it now
records the picture as the build's, since an unrecorded one is the person's.

## Planted faults

Each in a copy of the tree, one at a time; without them the tests pass. 22 of 22 turned their test red:

- C1 F2 the event names the output, not the result's folder: 1 failed, 20 deselected in 46.56s
- C2 F3 cancel puts back without asking for a result: 1 failed, 20 deselected in 36.64s
- C3 F4 put back only when not closed: 1 failed, 20 deselected in 40.97s
- C4a the notes read before as_built is asked: 1 failed, 20 deselected in 129.68s (0:02:09)
- C4b a .failed with no record deleted: 1 failed, 20 deselected in 69.55s (0:01:09)
- C4c a chart with no record called edited: 1 failed, 20 deselected in 17.82s
- C4d .failed checked without the option: 1 failed, 20 deselected in 98.43s (0:01:38)
- C4d the same in assemble: 1 failed, 20 deselected in 102.60s (0:01:42)
- A the rule before this order (notes and _foreign): 1 failed, 20 deselected in 80.75s (0:01:20)
- A hashes not compared: 1 failed, 20 deselected in 61.47s (0:01:01)
- A an added file not seen: 1 failed, 20 deselected in 42.74s
- A a removed file not seen: 1 failed, 20 deselected in 89.85s (0:01:29)
- A no record taken for as built: 1 failed, 20 deselected in 42.22s
- A an untouched chart moved too: 1 failed, 20 deselected in 38.48s
- A files not recorded: 1 failed, 20 deselected in 40.89s
- A clutter counted as a change: 1 failed, 20 deselected in 24.58s
- B the changed new chart deleted: 1 failed, 20 deselected in 37.91s
- B only a known change kept: 1 failed, 20 deselected in 35.66s
- B the empty folder left when it fails: 1 failed, 20 deselected in 1.91s
- plain: album.* always the build's: 1 failed, 83 deselected in 1.03s
- plain: album.* refused with no record: 1 failed, 83 deselected in 1.16s
- plain: the picture's hash not compared: 1 failed, 83 deselected in 1.33s

## Checks

- Commits 44001e3 (code and tests) and a06c63c (docs), pushed.
- tests/test_keep_earlier.py: 21 passed in 403.63s
- tests/test_assemble.py: 84 passed in 298.22s (0:04:58)
- tests/test_pipeline.py: 63 passed in 1279.36s (0:21:19)
- tests/test_ui_server.py: 92 passed in 49.88s
- tests/test_ui_jobs.py: 64 passed in 20.53s
- tests/test_ui_library.py: 10 passed in 1.74s
- tests/test_ui_feedback.py: 66 passed in 30.50s
- tests/test_diagnostics.py: 10 passed in 21.43s
- tests/test_stems_out.py: 19 passed in 193.87s (0:03:13)
- tests/test_golden.py: 34 passed in 5.95s
- tests/test_clonehero.py: 46 passed in 0.55s
- The added lines and commit messages since 0e88225: 957 lines scanned, 0 found.
- CI on a06c63c: success (windows and linux), https://github.com/neb882/song-charting/actions/runs/51489607354

## Decided here

- Section B says to move the unfinished chart when the function says False. It moves on None too: a new chart always
  has its record, so a missing one means that somebody removed or broke report.json.
- Without the option, a picture whose bytes differ at the same size is refused when `files` proves it.
- A changed song.ini, song.ogg or notes.chart is still replaced by the plain command line, as every release does. The
  README now says so.

## Open

1. An edit of report.json itself is not seen, as the order has it.
2. "<name> (stems)" is outside the rule: a stem file edited there is replaced when the song is charted again with
   stems, with no copy.
3. When a cancel puts a changed new chart into `replaced/`, only the log says where; the page does not.
4. Nothing prunes `replaced/`, and an older version's chart now adds one folder the first time it is charted again.
5. A process killed between the swap and its event, or the server killed during the preview, leaves the earlier chart
   safe in `replaced/` but not put back (open before this order too).
6. The plain command line's refusal still advises a new or empty folder and does not name `--keep-earlier`.

## Second review

Commits 8f278b1 (code and tests), 2de0b50 (docs) and 212103b (one test expectation), on 76c0c00. Nine findings; the
numbers are used below. All nine changed something.

| | Finding | What changed | Test (tests/test_keep_earlier.py) |
|---|---|---|---|
| 1 | loss-cancel-in-place | In place only when the two reports' `files` are equal, not notes.chart alone. The audio is byte-identical for the same input (audio.py), so an untouched chart is still replaced in place | test_a_cover_given_for_the_first_chart_alone; test_anything_changed_beside_the_notes_is_kept (untouched: in place) |
| 2 | loss-server-killed | chart.pid also holds the `earlier` event, from the swap to the result; `stop_orphan` puts the chart back at the next start (`jobs.put_back`, the code a cancel uses) | test_a_songcharter_killed_in_the_preview; test_a_cancel_after_the_result_keeps_the_new_chart (nothing recorded after the result) |
| 3 | loss-putback-dotfiles | `as_built` counts a dotfile as somebody's; only Thumbs.db and desktop.ini are the system's. The plain command line still takes a dotfile | test_a_new_chart_changed_before_the_cancel_is_kept; test_what_the_system_leaves_and_what_somebody_hides |
| 4 | loss-copy-race | The old folder, once renamed aside, is compared with the copy (names, SHA-256) and copied again when they differ; if that fails, the old folder itself is what is kept. Its name is no longer a .partial, which a cancel deletes | test_replaced_on_another_file_system |
| 5 | loss-test-gaps | Tests only: a hidden folder; a kept folder deleted, then the results and Open asked again | the two of 3; test_a_chart_edited_by_hand_survives_charting_the_song_again |
| 6 | everyday-1 | The next good chart moves a `.failed` with no record to `replaced/`; the job's log says where | test_a_failed_gate_and_the_failed_chart_he_edited |
| 7 | everyday-2 | After a put-back the work folder's preview is deleted and its pipeline.json names no chart, so Look is not offered | test_look_after_a_put_back |
| 8 | everyday-3 | After a crash a new chart that had passed its check goes to `replaced/`, and the error's text says so. After a cancel it is deleted, as before | test_a_cancelled_or_killed_chart_leaves_the_edited_one; test_a_chart_that_fails_after_its_build_puts_the_earlier_one_back |
| 9 | everyday-4 | After a failed check the row reads "An earlier chart that did not pass its check was kept." | test_the_page_says_so |

### Decided here

- 6: the finding asks to move every `.failed` that is not as built. One that is known to be changed stays in the list:
  it is the person's work, and nothing on the page would say where it went. This changes the first order's C4b (a
  `.failed` with no record "is not deleted"): it is still not deleted, but it moves.
- 8: the earlier chart still comes back after a crash, as the order had it; the new one is not left in its place.
- 2: a killed songcharter counts as a cancel, so an untouched new chart is deleted: its song waits for Carry on.
- 4: the finding's order (rename aside, then copy) was not used: a kill during the copy would leave the song without a
  chart in the library for as long as the copy takes.

### Planted faults

Each in a copy of the tree, one at a time. 19 of 19 turned their test red, one only after its test was fixed:

- 1 the notes alone compared: 1 failed, 24 deselected in 42.18s
- 2 the event not recorded: 1 failed, 24 deselected in 39.84s
- 2 stop_orphan leaves it: 1 failed, 24 deselected in 39.09s
- 2 still recorded after the result: 1 failed, 24 deselected in 32.79s
- 3 a dotfile not counted: 1 failed, 24 deselected in 1.98s
- 3 the same, by the page: 1 failed, 24 deselected in 40.05s
- 4 the copy not compared: 1 failed, 24 deselected in 2.07s
- 4 the old folder a .partial: 1 failed, 24 deselected in 1.92s (on the first try 1 passed: the test looked for another name's folders; the test was fixed)
- 4 a second copy that fails: deleted all the same: 1 failed, 24 deselected in 2.09s
- 5 is_file out of _clutter: 1 failed, 24 deselected in 1.62s
- 5 is_file out of _files: 1 failed, 24 deselected in 2.29s
- 5 a kept folder that has gone still offered: 1 failed, 24 deselected in 44.68s
- 6 an older version's .failed left: 1 failed, 24 deselected in 73.46s (0:01:13)
- 6 an edited .failed moved too: 1 failed, 24 deselected in 50.11s
- 7 the work folder left as it is: 1 failed, 24 deselected in 29.69s
- 7 only the pictures deleted: 1 failed, 24 deselected in 32.89s
- 8 a crash deletes the new chart: 1 failed, 24 deselected in 48.83s
- 8 the error does not say so: 1 failed, 24 deselected in 32.15s
- 9 always called his chart: 1 failed, 24 deselected in 3.02s

### Checks

- The reviewer's race for 4 on two real file systems, 20 runs: a save lost in 0 of 20; the same script on 76c0c00: 1 of
  20 (the reviewer had 3).
- tests/test_keep_earlier.py: 25 passed in 477.80s
- tests/test_ui_jobs.py: 1 failed, 63 passed at first: a test pins chart.pid's keys. Its expectation now has `earlier`;
  the file again: 64 passed in 21.74s
- tests/test_ui_server.py: 92 passed; tests/test_ui_library.py: 10 passed; tests/test_ui_feedback.py: 66 passed;
  tests/test_diagnostics.py: 10 passed; tests/test_assemble.py: 92 passed
- The added lines and commit messages since origin/main were scanned before each push: 0 found.
- CI on 212103b: success (windows and linux), https://github.com/neb882/song-charting/actions/runs/51521296488
- Not run here: tests/test_pipeline.py (CI has it), the full suite, a golden run, the page in a browser. No server was
  really killed for 2: the test stops the server's end-of-job code and gives chart.pid a server that is gone.

### Open

1. Of the first list, 5 is now closed but for the instant between the swap and its event. 1, 2, 4 and 6 stand, and 3
   too, except that after a crash the error's text says that the new chart is kept (not the path).
2. `replaced/` grows by one more in three cases: another cover, a crash after the build, an older version's `.failed`.
3. When a version made with "Chart it differently" is cancelled in its preview, the first chart's Look can show that
   version's pictures: nothing was replaced, so there is no put-back to clear them. By reading, not tried; main has it
   too.
4. After a put-back, Look (and Listen with it) stays away until the song is charted again.
5. A save into the new chart in the moment between the put-back's check and its rename is lost with that chart.
