# Order 14: a true front page, "What's new", a smaller release, a shorter CI

Branch `front-page`, base e0a90c0 (still main's head). Last commit e6542cc, pushed, CI green (Review fixes, at the end).
Everything above that section describes 7103709, the commit that was reviewed: CI green, 17.6 min:
https://github.com/neb882/song-charting/actions/runs/51544188046
Scanned before every push (`scan_added.py`: 0 found in 955 added lines; commit messages looked through as well).

## What changed

| point of the order | change | test |
|---|---|---|
| 1 README | what it makes in three lines; a pre-release for Windows (through WSL) and Linux; one install route, the releases page (not `/releases/latest`, which has nothing to show while every release is a pre-release); the developer route with its missing steps; the zip's contents. No versions, no order numbers | `tests/test_docs.py`: the readme leads to the releases ... (links, words, every file and script it names is there) |
| 2 What's new | `docs/CHANGES.md`: 0.4.0, 0.5.0, 0.5.1 and "Next" (what main has since). `build.sh` puts the newest entry in the guide before section 1 and refuses a missing or empty entry, a line that is not one plain "- " line, a line with curl or wget, and "Next" for a real version. The page's update box shows up to six lines, as text | `test_install.py -k build`; `test_updates.py`; `test_ui_server.py -k "update or status"`; `test_docs.py` (entries of 3 to 6 lines); hooks 70 and 75 with real builds |
| 3 template | one line at the top of the guide's source says it is a template; `build.sh` leaves it out | `test_docs.py`, `test_install.py -k build` |
| 4 zip sentence | `diagnostics.HOLDS`, the same sentence in the page's footer, the guide, the README and `songcharter diagnostics`: "This file holds logs and settings, the names of the songs you charted lately or rated, your ratings and notes, and the guitar notes around each spot you marked; no audio, no lyrics and no pictures." | `test_docs.py`: the sentence is the same wherever it is said |
| 5 archive | `app_files` in `build.sh`: songcharter, packaging, tools, eval/tools/autochart, LICENSE, README.md, pyproject.toml, uv.lock. 485 files and 2.64 MB before, 95 files and 0.65 MB now | `test_install.py`: the built archive is opened; every path that install.sh, runtime.py, the package and pyproject.toml read is looked for in it, and nothing outside the list is allowed; no module imports `eval`. CI: hooks 30, 50, 70, 75 install from it |
| 6 licence | the skeptic's expression and files, the SPDX line. Commit 7103709, alone and last | `test_docs.py`: the package states the licence of every module |
| 7 PROGRESS | three usage notes deleted, one cut down to its working rule | none (text) |
| 8 CI | the Linux job is a matrix of `suite` and `hooks`; hooks 20, 40 and 60 no longer run test files the suite ran; `packaging/ci/scope.py` gives docs-only pushes the short path; `test_pipeline.py` keeps the codec's results; the suite's log names its 20 slowest tests | `packaging/ci/test_ci.py`; `test_pipeline.py`: the kept codec gives what the real one gives |

**How the short path decides.** The base is the newest earlier commit in the history that a full or short `ci` run has
passed, not the push's "before": docs pushed on top of a red commit run everything. Short only if every differing
file is an added or changed file under `docs/`, except `docs/guide/` and `docs/CHANGES.md`. Everything runs on a tag, a
re-run, a start by hand, a pull request, an empty diff, a deleted or renamed file, or any error. A test fails when a
test, a hook or `build.sh` starts to read something that counts as docs. The Windows job (35 to 60 s) is never cut.

## Minutes, from real runs

| run | commit | suite step | hooks step | whole run |
|---|---|---|---|---|
| 51527015744, before | main 212103b | 932 s | 1239 s | 37 min |
| 51527501868, before | wave-1b | 1155 s | 1245 s | 41.5 min |
| 51538293492, after | 78d9f86 | 985 s | 677 s | 17.6 min, green |
| 51541032202, docs only | 9eda7f7 | skipped | skipped | 1.0 min, green (the two Linux jobs 7 and 8 s; the rest is Windows) |
| 51541400776, after | 7a66123 | 777 s | 767 s | 14.2 min, green |
| 51544188046, after, the last commit | 7103709 | 824 s | 1016 s | 17.6 min, green |

- **test_pipeline.py,** the whole file on this machine, one run after the other behind the heavy-job lock: 1239 s at
  212103b (63 tests), 504 s at 7103709 (64 tests), all passed. Other jobs shared the machine, so read it as roughly half.
- **In CI** the rows of dots from test_install to test_privacy_check, which hold it, took 536 s in
  51527015744 and 397 s in 51541400776. The two runners were equally fast (the first two rows took 123 and 122 s), so
  139 s less. Rows of dots do not give the file's own time. In 51538293492 the runner was about a third slower.
- Not my saving: 51527015744 spent 257 s in 75-update on Ubuntu's own packages (11 to 19 s in the other runs), and
  50-e2e, which I did not touch, took 437 to 642 s in four runs before and 312, 344 and 477 s in the three after.
- The three dropped repeats took about 90 s in every run before.

## Where the order did not fit the evidence

- **The usage notes are in more places than PROGRESS.** Left as ordered: PROGRESS's milestone notes at lines 92, 102
  and 104 and the last note (its "this replaces the ... usage notes above" now points at nothing), PIPELINE.md,
  `docs/handoff.md`, `docs/reports/pipeline-review.md`, the M7-00 and M8-00 plans, the usage-meter mod's README.
- **The README said "four takes on a graphics card by default".** The default is one on every device; corrected.
- **"The newest release" was ambiguous for a build of main.** "Next" may be the newest entry only for a version with a
  suffix, which is what CI builds. For 0.5.2, "Next" must be renamed "0.5.2" or the build stops.
- **GitHub's sidebar still says MIT,** as the skeptic expected; `LICENSE` is unchanged on purpose.

## Decisions to look at

- A change of the project's rules file at the root runs in full. The scan does not let its name into code or the
  README, and it changes seldom.
- `ci.yml` has no tag trigger and got none. **If the release commit took the short path,** the release gate's "CI green on
  the release's commit" means the last full run plus docs; for a full run start `ci` by hand on it.
- A parallel test runner (pytest-xdist) was not added: not in the order. The 64-s test song was not shortened. The same
  kept codec would suit test_lyrics, test_keep_earlier, test_assemble and test_stems_out, which hold 13 of the 20
  slowest tests now.
- The first line of `engines/adtof.py` changes its hash, so the golden tool makes the drums stage again once.

## For the orchestrator's files

- The rules file at the root, the personal-details rule, one sentence: "Nothing about the owner's accounts, plans or
  spending either: a rule for working when usage is short says what to do, not whose limit it is or how large."
- PIPELINE.md line 83 says CI takes "about 15 minutes"; now it is true (14 to 18), and a docs push takes one.
- DESIGN 4.6 and the hook READMEs describe the new shape; nothing else is needed for later orders.

## Merging with the other branches (tried with `git merge-tree`, nothing merged)

- install-downloads and page-keeps: no conflict.
- install-repair: three places where both sides changed neighbouring lines. In the guide's section 6 keep its two new
  bullets and my diagnostics bullet; in `ui/server.py`'s docstring keep `news` and `unfinished`; in
  `test_ui_server.py` keep my `title`, `news` and `text` lines and its `whole` line.
- scorer-checks: one, in `packaging/ci/test_ci.py`: both add at the end of the file; keep both.
- Each branch then wants a line under "Next" in `docs/CHANGES.md`, at most six in all. Suggested: "An install that is
  cut off goes on where it stopped when you paste the line again."; "The page keeps your place, and takes songs dropped
  anywhere on it."

## Planted faults: 50, all caught (one after a test was added)

- Page, news, README, sentence, CHANGES (16): news put in as HTML; the box never shown; the server drops the news; the
  news read from every list of the notes; no limit on lines; control characters kept; the kept answer's news not
  checked; the sentence changed in the footer, in the README, in the command; README links `/releases/latest`; names a
  version; names a file that is not there; the template line gone; an entry of two lines; an entry with markdown.
- Build and archive (13): without the guitar driver, without packaging/allin1, without README; with everything; with the
  tests; runtime.py reads a file that is not on the list; a module imports `eval`; no check for the entry; "Next" let
  through for a release; no check of the lines; none for commands; the news not in the guide; the template line kept.
- Short path and ci.yml (15): the guide counts as docs; CHANGES counts; every file counts; the base
  is the parent; tags, re-runs, deletions, an empty diff, an error take the short path; failed runs or pull requests count
  as passed; ci.yml's condition turned round; the hooks always skipped; a test reads PROGRESS. **Missed at first:** the
  pushed commit counted as its own base; an assertion was added (f46c312) and it is caught.
- Kept codec (3): the samples shared between tests; the quality, and the channels, left out of the key.
- Licence (3): the metadata back to MIT; the notice not listed; the module's line gone.

## The README's commands, run as written in a clean copy

Run: `uv sync --frozen --extra cpu --extra app --extra dev`; `npm ci` in tools/scan-chart; `setup.sh`;
`uv run songcharter --version`; `uv run songcharter chart "song.wav" --out "Songs/Artist - Title"` on a made-up 30-s clip
(a playable folder); the test command, on two test files. Both links answer 200. The box was looked at in a browser: the lines, and `<b>` and `<img onerror>` as plain text.

## Not run, not measured

- `--extra cu126` and `--extra cu132`: no graphics card here.
- The test command on the whole suite: CI runs it, with the same flags but for `-rs --durations=20`.
- The release's install line and the bare `songcharter`: in CI's hooks (70, 75) and in test_install.py with stand-ins,
  not in the clean copy. `scan.cjs ... --notes` and the option bullets: not run by hand; CI and the suite use them.
- Node was 22 here; CI has 24.
- Golden charts: not run (the orchestrator's). The only change on the charting path is a comment.
- No GitHub release, tag or issue was made, and the repository's description on GitHub is as it was.

## Review fixes

Merged with the licence commit 7103709 reverted: it waits for the owner's word on branch front-page.

Three commits after 7103709: f504af5 and the one before it (code, tests, CHANGES), e6542cc (DESIGN only). Scanned before
both pushes: 0 found (1,011 added lines at the last, commit messages included).

| finding | fix | test |
|---|---|---|
| front-page-1, audio committed outside the release's folders goes unseen | true, and my report should have said it. `ci.yml` has a step "Check the repository holds no audio" in both Linux jobs, with no condition: `check_no_audio.py` on `git archive HEAD`, all 488 members, 0.2 s here. It runs on the short path too | `test_ci.py`: `test_ci_yml_fails_on_audio_committed_anywhere` takes the step's own lines out of `ci.yml` and runs them in a made-up repository with a planted .ogg under docs/ and under tests/, an ID3 file named .bin, a WAV named .json under eval/; `test_ci_yml_leaves_out_only_what_scope_py_allows` holds that the step has no condition |
| front-page-2, the short path's tests do not hold its edge | the workflow, a test, a hook, `scan.cjs` and an eval module are tried as files that are no docs; the search for readers of docs covers `eval/*.py` | `test_a_file_that_is_no_doc_runs_everything`, `test_no_test_hook_or_build_reads_what_counts_as_docs` |
| front-page-3, CHANGES 0.4.0, third line | true: 0.3.1's page already listed the steps and the take (`git show v0.3.1:songcharter/ui/static/app.js`), and the tab's title came in 0.4.0. Now: "The page says how long a chart will take, and the browser tab shows which step it is on." | none: a test cannot know what was new in a version |

**Planted faults: 12, all caught.** The audio step (5): run only on the full path; looking only at released folders; its
failure swallowed (`|| true`); allowed to fail (`continue-on-error`); gone. `docs_only` also taking (5): `.github/`, `tests/`,
`packaging/`, `tools/`, `eval/`. `eval/stress.py` (2): reading a report; reading one by a name put together. The reviewer's case for
finding 1, repeated in a scratch clone with the new step: both files are named, exit 1; without them, exit 0.

**CI**

| run | commit | result |
|---|---|---|
| 51550027025 | f504af5, in full | green, 16 min (suite 790 s, hooks 919 s) |
| 51552808140 | e6542cc, docs only | green, 2.4 min, most of it waiting for a runner (the Linux jobs 7 s each): the short path, with the audio step run in both |

**Decisions**

- `docs_only` still takes any file type under docs/: the audio step now covers what that let through, so the optional
  narrowing to .md and .json was left out.
- The search for readers skips "docs/x.md's ...": `eval/stress.py` prints such a sentence, and it reads nothing.
- The step looks at the commit pushed, as the release build did: audio added in one commit and removed in the next of the
  same push is not seen, then or now.
- The licence commit 7103709 is still alone but no longer last, since a pushed branch is not rewritten. To hold it back,
  `git revert 7103709`: tried in a scratch clone at 7103709, and none of the later commits touches its files.

**Not run:** the full suite and golden charts here (CI ran the suite; nothing on the charting path changed). Run here:
`packaging/ci/test_ci.py` and `tests/test_docs.py`, 91 passed, 21 skipped (the pwsh runner's tests; CI's Windows job runs them).
