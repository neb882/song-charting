# Order 3: the install puts the new engine beside the old (f3-install)

Branch `f3-install`, from main 4d3cc65. Nothing charts with the new engine yet and nothing offers it; the engine in use,
its files and the key its kept takes hang on are untouched.

## What an install does now

- Its last step, "the new engine", puts autochart's program at ced7d2a in `runtime/autochart/src3/` (715 files, 16.4
  MB) and the models for guitar and bass in `models3/` (33 files, 998.5 MB), with their licence texts in
  `models3/licenses/`. Node and its native package are shared with today's engine.
- Whatever keeps that step from finishing (a file gone from its address, a lost line, a disk about to fill) is a
  warning, not a failed install. The warning, runtime.json (`engine3`: ready, missing) and doctor's notes name what is
  missing. The next run fetches only that.
- It leaves 1 GB of the disk free: below that it does not start the download.
- A file deleted or damaged later is a problem that doctor names in words ("the new engine's guitar model"), and the
  install line puts back only that file.
- install.sh asks for 1 GB more free disk (9 GB for the processor, 16 GB for a graphics card) and names 1 GB more to
  download. An update checks this before it replaces anything.

## Two things that changed late, both from reading order 2's module

1. **The beat finder's two graphics-card files are installed after all** (82.1 MB). I had left them out, as the catalogue
   marks them for a graphics card and songcharter runs this engine on the processor only. Order 2 saw on the real engine
   that the beat finder does not start without them, and the engine's code says why: `bin/autochart-engine.cjs`, line
   1227, asks for each graph's file without naming a device. With the first list the new engine would have been
   "whole" and unable to chart.
2. **runtime.json's key is `engine3`**, not `fretformer3`. Order 2 has a test that no other module of the app holds the
   word `fretformer3`; the first name would have made it fail at the merge.

## Done when

All in `tests/test_engine3_install.py`, with stand-ins on a local server, unless named otherwise.

| line | shown by |
|---|---|
| a fresh install and an update from 0.5.1 end with both engines ready, the library untouched | `test_a_fresh_install_has_both_engines`, `test_an_update_from_051_adds_the_new_engine_and_changes_nothing_else` |
| files gone, or the line lost half way: ends well, the old engine whole, doctor and runtime.json name what is missing, the next run fetches only that | `test_an_install_without_the_whole_new_engine_ends_well` (each fault, fresh and update), `test_offline_the_install_ends_well_too`. "The old engine charts" is shown by its files, its step and doctor; no chart is made in these tests |
| too little disk stops the update before anything is replaced | `test_an_update_with_too_little_disk_stops_before_it_changes_anything` (the real install.sh; the whole home compared before and after); `test_a_nearly_full_disk_is_left_alone` |
| v2's `install_key` the same before and after | `test_an_update_from_051...`; on CI, `75-update.sh`'s guitar take is still "(cached)" after a real update |
| a deleted or damaged file is named and repaired | `test_a_deleted_or_damaged_file_is_named_and_put_back` (deleted, cut short, one byte changed), `test_doctor_counts_a_deleted_folder_once_...` |
| the space and download figures match the files | `test_the_space_and_download_figures_are_the_files` (from the two lists' own sizes) |
| the licence texts are installed; NOTICE names every new model with its terms | `test_the_licence_texts_are_installed_and_notice_names_every_new_model` |
| CI's real install charts its clip with the new engine | **not done: waits for order 4.** `30-install.sh` and the weekly check are ready: both look for `--engine` in `chart --help`, and until it is there print "NOT RUN: ...". Both call `--engine fretformer3`: order 4 must use that word, or change the two lines |

The weekly check installs the newest published release, so its new step first counts after v0.6.0 is out.

## The lists

`packaging/autochart/make_engine_list.py` writes both from the engine's own commit and catalogue. Compared with the
read-only copies the fair test ran: 715 and 33 files, 0 differences. Over the network: the archive of ced7d2a (9 MB) and
the smallest model (`mel-80-1`, 17.1 MB) downloaded for real, with every hash right, and the five manifests; the other 21
large files only asked for (size and SHA-256 in the answer as pinned). The hub twice answered 429 ("too many requests")
to one of these questions and answered it a little later. The downloader tries a 429 again four times; after that the
step gives way and the next run goes on.

## The seam with order 2

`test_the_module_that_runs_the_engine_needs_nothing_the_install_leaves_out` compares fretformer3.py's `needed()` with
the installer's lists. It is skipped here, as the module is not on this branch. Run once with order 2's module copied in
(not kept): it passes, and with `md_beat_core.onnx` taken from the list it fails, naming that file.

## Planted faults

Each planted alone, the test run, the file put back. All 31 were seen (30 by a script, and the seam's above); the 12 that the late changes
touch were planted again after them.

- The step: fails the install; does not say all that is missing in runtime.json; says nothing; calls a gone file a lost
  line; fetches everything again; is not the last; replaces the older engine's catalogue; writes in the library; its
  check passes a damaged file; installs no licence texts; fills the disk.
- doctor: does not look at the new engine; counts what the install went without as damage; names it on an older install;
  forgets the note.
- The lists: another revision in the address; a wrong size; a graphics-card file of the beat finder left out.
- install.sh: the disk figure without the new engine (processor; graphics card); the download figure without it; no disk
  check before an update.
- NOTICE: the beat model's licence; the stem model's unknown teacher; the bass model's name; "Built with Autochart"; the
  line on charts timed by the beat model.
- The weekly check: does not see the warning in the log; passes a missing new engine; never charts with it.

`75-update.sh`'s rule (an update may fetch the new engine and nothing else) was tried on five small logs: the right one
passes; a download before the step, one after it, one by uv, and any without the update's allowance are red.

## NOTICE: a proposal for the owner to approve at the release

New in the introduction:

> A chart whose beats come from md_beat_this (one made with Fretformer 3) is for non-commercial use only: that model's
> authors say their licence also covers what it predicts.

> Built with Autochart: https://github.com/dvar0/autochart (the guitar, and the new guitar and bass engine). Autochart
> does not endorse songcharter.

New blocks, in `packaging/NOTICE.txt`: autochart's engine for Fretformer 3 (AGPL-3.0-or-later); Fretformer 3's guitar,
bass and listening models (Fretformer 3 Model License 1.0, non-commercial, "Built with Autochart" shown with its link);
Melsplit (the same licence; learned from BS-RoFormer SW, "whose original license is unknown", none of whose weights it
holds); md_beat_this (CC BY-NC 4.0, its predictions too).

## Not run, not measured

- No chart with the new engine from an installed folder, here or on CI (order 4).
- No real install on this machine, and the whole 1 GB was never downloaded here; CI's is below.
- No golden charts: no code a chart goes through changed.
- The full suite: CI only. PowerShell's 21 tests of `packaging/ci/test_ci.py` need pwsh, which this machine has not.
- A graphics card's real disk use: 16 GB is the earlier estimate plus 1 GB.
- The page's and README's "Built with Autochart", and the CHANGES entry: order 5.

## CI

Run 51618587552 on 6e72fe8, the branch's head: all three jobs green
(https://github.com/neb882/song-charting/actions/runs/51618587552). The suite: 2012 passed, 7 skipped.
- `30-install.sh`, a real install: "the new engine is whole, with 6 licence texts"; `src3` 18 MB and `models3` 953 MiB on
  the disk; then "NOT RUN: this songcharter cannot chart with the new engine yet", as meant until order 4.
- `75-update.sh`, a real update from 0.1.0 (the hook's own starting version, not 0.5.1): only the app and the new engine
  downloaded, "the new engine: {'ready': True, 'missing': []}", and the earlier guitar take reused.

The diff and the commit messages were scanned before each push: no lyrics, audio, assistant names or personal details.
The first scan found the home folder of the made-up account in CI's container in the weekly check's new step; it now uses
`~friend`, as its neighbours do.

## Review fixes

The review's four minor findings, each reproduced first: with the first version of the new tests and the old code, 23 tests of
`tests/test_engine3_install.py` failed. All four are fixed; none refused.

- **C1, the soft rule was tested only for downloads.** `test_a_fault_of_this_pcs_own_disk_ends_well_and_is_called_that`:
  five places (a rename into `models3/`, a write during the download, unpacking the program, reading a model, reading
  the program) with four errors each (disk full, permission denied, read-only, input/output). Each ends with exit 0, a
  warning, and a whole engine at the next run. `test_a_bug_in_the_step_is_not_called_a_lost_download`: exit 3 with the
  traceback, runtime.json untouched. **The code was not right in every case, as the finding had it:** a file that could
  not be read raised a second time while the step listed what was missing, and that failed the whole install. A file that
  cannot be read now counts as missing: a model is downloaded again, and doctor names it.
- **C2, drive C:.** The guard takes the smaller of WSL's disk and C: (`runtime.free_disk`), and the warning names the
  one that is short. Outside WSL, or with a C: that is not there or cannot be read, only the own disk counts. The bound
  in the test is now a number (1 GB), not the constant under test: `test_a_nearly_full_disk_is_left_alone`,
  `test_outside_wsl_or_without_drive_c_only_the_own_disk_counts`.
- **C3, the fatal words before the soft warning.** They are no longer printed for the new engine:
  `test_an_install_without_the_whole_new_engine_ends_well`.
- **C4, every other failure called a lost download.** A full disk found while writing says so. Another error of the PC's
  own disk reads: "because this PC could not read or save a file (Permission denied). Restart the PC, then paste the
  install line again: it fetches only these. If this message comes back, send it to the person who helps you with
  songcharter". For this, download_part's last error is kept as the cause of its StepFailed; its message and its retries
  are the same. The network's errors, OpenSSL's too (its numbers overlap the disk's), stay "the download did not
  finish": `test_a_lost_line_is_not_called_the_pcs_disk`.

**Planted faults:** 16, each alone (`faults_review.py`). 15 were seen at once. "Only C: counts" was missed; the disk test
now has a third case (WSL, its own disk short) and sees it.

**Not measured, and one limit.** Nothing here ran on a real WSL machine: C: is a stand-in folder. A program file (`src3/`)
that stays unreadable is named but not replaced by the next run, as get_engine, shared with today's engine, stops at it;
the message's last sentence is for that.

**Tests here:** test_engine3_install, test_runtime, test_lyrics and test_canary.
186 passed, 2 skipped on this machine; the diff was scanned before the push (1832 added lines, 0 found).

**CI for the fixes:** run 51625789067 on 8a5fa71, all three jobs green
(https://github.com/neb882/song-charting/actions/runs/51625789067). The suite: 2037 passed, 7 skipped. The real install
and the real update both end with the new engine whole; charting with it is still "NOT RUN", as before.
