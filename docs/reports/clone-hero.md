# Order 7: Install puts the song where the game looks, and asks the right question

Branch `clone-hero`, from the head of `queue` (428005c), pushed. Seven commits, last 1775a87. CI: run 51609659343 on
1775a87, green (https://github.com/neb882/song-charting/actions/runs/51609659343): suite 1,826 passed, 6 skipped (22 min), all 9 hooks (12.5 min, 60-results among them), windows 0.6 min. The run before it (51603634826, on
21cac75) failed in one test, test_keep_earlier `..changed_before_the_cancel..`; see "What CI found".

No fault in the findings was already gone at 428005c.

## What changed

| Order | What a person sees | Where | Test |
|---|---|---|---|
| 1 Songs inside the folder given | The song goes into the Songs folder in the one you gave, and the message says so | `clonehero.inner_songs`; `inner` in /api/clonehero and /api/install | test_clonehero `..folder_around_songs..`; test_ui_library `..songs_folder_in_the_one_given..`; test_ui_browser `..install_asks..` |
| 2 A drive that is away | Install says the folder is not there: connect the drive and "Try again", or give another folder. Never Documents instead. Every Installed message names the folder | `clonehero.SAVED_MISSING`; app.js `renderCloneHero`, `lookAgain` | test_clonehero `..saved_folder_that_is_not_there..`; test_ui_library `..drive_that_is_away`; test_ui_server's page test |
| 3 The record | The same chart again: "It is in Clone Hero already", nothing asked, nothing written. Your songs, Earlier songs and the queue say "In Clone Hero", or "In Clone Hero, changed by hand". A changed chart is not replaced before the words say so | `record_install`, `holds`, `in_clone_hero`, `changed_by_hand`; `clone_hero` in /api/library | test_clonehero `..same_chart_again..`, `..changed_by_hand..`, `..what_is_really_there`; test_ui_library `..changed_or_deleted..`, `..two_songs..` |
| 4 Which song is there | Same song file: "Replace it". Another file of the song: "Replace it" or "Keep both". Another song: "Keep both" | `Exists.relation`, `relation`, `_free`; the 409 answer's `relation`, `edited`, `there` | test_clonehero `..kept_beside..` (two); test_ui_library `..two_songs..`, the page-lists test |
| 5 A full drive | "The drive is full"; no zip, no word about security software (HTTP 507) | `Blocked.full` | test_clonehero `..full_drive..`; test_ui_library `..full_drive..` |
| 6 Paths in report.json | Nothing to see; the maker's folders are in no file of the song | `assemble.shareable_report`, `clonehero.shareable`, `package.zip_folder`, `preview.stems_in`, `--stems` | test_stems_out `..makers_folders_nowhere`; test_assemble `..no_path_from_outside..`; test_clonehero `..older_charts_paths..`; test_preview `..by_hand..` |

Docs: DESIGN (the record, installing into Clone Hero), the guide, CHANGES "Next" (one line widened, still six).

## Done when

- Parent folder and missing drive: through the real routes, in test_ui_library and the browser test.
- The same chart twice: asks nothing; the test compares the Songs folder before and after.
- Two songs with one folder name: both installed, both "In Clone Hero"; a hand-edited one needs `edited: true` in the
  request, which the page sends only after its words said so.
- A folder deleted since, by Clone Hero or a person: the mark goes when the list is read, also on the window's return.
- A build under a made-up home: its name is in no file of the song folder, the zip, the installed folder or the stems.
- A chart made before this change previews, installs, exports and gives its stems (a made-up one; no real old chart tried).
- Browser test and CHANGES as asked. Screenshots: 44 (11 states, light and dark, 1280 and 420 wide). I looked at contact
  sheets that show each state in at least one width and theme, **not at all 44 one by one**. The script checks all 44 for
  sideways scroll: none. Windows paths in them come from a stand-in for wslpath.

## report.json and the golden charts

`eval/golden.py` reads notes.chart and report.json's `gate.by_kind`. `eval/stress.py` gives preview its stems itself. The m7
and m8 scripts read values (lead-in, takes, parts, sections), no paths. The test song, with stand-in engines, charted by
428005c and by this branch, with default options and with the golden run's: every file but report.json is byte-identical;
report.json differs only in its paths and the new `song`. **The golden charts themselves were not run**; they are the
orchestrator's.

## Decisions

- "Already" compares every file but report.json, not notes.chart alone: a new cover or sound is a change too.
- Another song's folder, or another maker's, is never replaced: only "Keep both", as "<name> (2)".
- A chart too old to say which song file it came from, with the same name and artist, counts as the same song.
- The lists look only at the folders in the record; they do not walk Songs. So a chart installed by an older version is
  marked only after Install is pressed once more (it answers "already" and records it).
- Paths are relative to the work folder in the song's report.json only. pipeline.json and assemble.json keep whole paths:
  they stay on the PC and the next run reads them.
- Questions stand in the row or on the Done screen; `window.confirm` is gone there.

## Touched outside the order's list

`pipeline.folder_record` (the new `song`), one line in ui/jobs.py (the queue entry's library id), 60-results.sh, CHANGES,
DESIGN's record section, tests/chrome.py (a click waits for a line that covers its button for a moment).

## What CI found

Two charts of one song, edited the same way, used to differ only by the paths in report.json. Now they are the same byte
for byte, and test_keep_earlier `..changed_before_the_cancel..` needs them to differ. The product was right; the test edits
its earlier chart twice now. Planted there: the new chart deleted without a look, and the new chart left in place; both
caught.

## Planted faults: 31, all caught (and the two above)

inner folder not used, not said by the server, not said by the page; missing drive falls back to Documents; missing
drive shows the wrong box; same chart asks; same chart by size only; another song replaced; another file called the same;
Keep both not passed; `edited` ignored; the record believed without the folder; a changed chart still "in"; a full drive called
blocked; the page offers a zip for it; "replaced" opens any path; install and zip copy an old report as it is; whole
paths; only the scrub; no scrub; old stem paths not read; `--stems` ignored; the queue entry without its id; the page:
window.confirm, Replace for another song, `edited` not said, `edited` sent unasked, a question lost on rebuild, marks not
refreshed, the queue row unmarked.

Three needed more than the first run:
- "By size only" was not caught: test added.
- "Record without folder" was not caught, as the line it broke was redundant: line removed, planted again.
- "Not said by the page" first failed for a covered button, not for the fault. Run again after the click fix, it fails on
  the message itself.

## Run here

test_clonehero and test_ui_library 74 passed; test_ui_browser and test_docs 35 (105 s); test_seed, test_preview and
test_diagnostics 43; test_assemble and test_package 96 passed, 1 failed (test_cli_rebuilds: it compared whole paths with
the file's; adapted, passes). test_keep_earlier 25 (539 s). test_ui_server: 7 tests in it, test_ui_library and test_ui_feedback failed on the old words;
adapted, and pass when run by name; the whole file was not run again here. test_pipeline and the rest of test_stems_out were left to CI.

## Open

- **main has moved on and is not merged in**, as LIMITS says not to merge install-repair, which is in it now. A trial
  merge into 4d3cc65 has no conflict. The merged tree has not been tested; app.js, index.html, server.py and
  60-results.sh changed on both sides.
- **My first push did not depend on the scan**, as LIMITS asks: I sent it in a command of its own, after a clean scan of
  the same head. A scan right after it: 3,587 added lines, 0 found. The second push depended on its scan: 0 found.
- Not tried: a real Windows PC, WSL or Clone Hero. Not measured: how long the lists take when Songs is on a slow drive
  (one look per recorded folder).

## Review fixes (2026-12-24)

Two commits on 1775a87: 712f13d (the install) and 78076d0 (the page, its tests). All five findings and the
orchestrator's two page faults are fixed; none was refuted.

| Finding | Now | Test |
|---|---|---|
| 1 Replace takes out charts the question does not name | Replace is for the chart named, and `edited` is about that one alone. Another chart of the same song file, under a name of his own, goes with it only when nobody changed it for certain. Else it stays, and the answer says: "another chart of this song, X, stays in Clone Hero: it was (may have been) changed by hand" | test_clonehero `..question_names_and_no_other_changed_chart` (5 cases); test_ui_library `..changed_or_deleted..`, through the route |
| 2 Words and guard not tested | (a) the question with `edited` null, word for word; (b) a note after an install shown on the page; (c) two charts of one file, only the second changed | (a), (b) test_ui_library `..lists_your_charts`; (c) the test of finding 1 |
| 3 An older chart left hidden in Songs | Installing the same chart again moves it to `replaced/` and says where. Still no room: says that it stays | test_clonehero `..moves_out_an_older_one_left_hidden` |
| 4 "In Clone Hero" stays away | The record is compared whole on each install and written when it differs; written nowhere when it is right | test_clonehero `..record_that_is_behind..` |
| 5 The mark on a half-deleted folder | A recorded file gone from the folder: no mark | test_clonehero `..what_is_really_there` |
| Shot 9, "Try again" named but not there | The button stays while the box for another folder is open | test_ui_server `..ui_pass_page`; test_ui_browser `..install_asks..` |
| Shot 7, a line that starts with "·" | A no-break space before the dot | test_ui_library `..lists_your_charts`; test_ui_browser `..install_asks..` |

**Decisions**
- Finding 1: the reviewer's first, simpler fix, so his third check is not as he words it. With only the second chart
  changed, the 409 says `edited` false, as it is about the first one, and Replace needs no further word, as the second
  stays.
- What this costs: a chart from 0.5.1 or before in Songs under a second name has no file list, so songcharter cannot judge
  it and it stays; Clone Hero then lists the song twice until he deletes one. The answer says so at each replace. The
  M5-13 test that expected all of them to go now uses charts known to be unchanged.
- Finding 5: any recorded file gone takes the mark away, a deleted cover too. The folder is then not the chart
  songcharter put there, and Install asks.
- "Try again" with the box open closes the box, and what was typed in it is lost.

**Planted, 13, all caught:** every chart of the file replaced; `edited` true for the named chart when only the other was
changed; a chart that cannot be judged replaced; the note of what stays left out; the named chart's own guard gone; (2a)
and (2b) as the reviewer planted them; no tidying when `already`; recorded only for another id; the record always
written; files not looked for; Try again hidden with the box; a plain space before the dot.
The reviewer's (c) has no line to break any more. (c2) is the code now, and right, as only the named chart goes.

**Run here:** test_clonehero, test_ui_library and test_ui_server's ui_pass test: 82 passed. test_docs and the two browser
tests about installs: 6 passed. The rest is CI's. Shots 7 and 9 taken again, all 8 looked at: no line starts with the
dot, Try again is there, no sideways scroll. The other 36 are from before these fixes.

**Scan** before the push: 1,713 added lines, 0 found; the push depended on it.

**Not done:** main is still not merged in. No golden chart run: no file a chart goes through was touched. The page's
"(another older chart ... went to ...)" still gives a Linux path, as before this order. No real Windows PC.

**CI:** run 51617601092 on 78076d0, green (https://github.com/neb882/song-charting/actions/runs/51617601092): suite
1,833 passed, 6 skipped (20.3 min), all 9 hooks, 60-results among them (14.2 min), windows 0.7 min.

## At the merge

Main (4d3cc65) was merged into the branch with no conflict (0f991c1). On that tree: test_clonehero, test_ui_library,
test_ui_start, test_ui_queue, test_docs and test_package 120 passed, 2 skipped (scan-chart's own folder has no
node_modules there). The orchestrator read the diff, and looked at each of the 11 screens in one width and theme.
The six reference songs, charted again on the merged branch (drums and sections rerun, three threads) and compared with
main's: all six `notes.chart` byte-identical, no unexpected change in the golden diff. Read 2026-12-24, 11:20 EST.
