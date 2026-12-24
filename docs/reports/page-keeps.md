# page-keeps: the page keeps what you are looking at, takes any drop, and shows the right screen

Branch `page-keeps`, from main 212103b, main e0a90c0 merged in. Last commit 03cc8e6 (the review fixes, at the end of this report). CI on
6441fed, the first build's last: linux and windows green,
https://github.com/neb882/song-charting/actions/runs/51534619923 (suite: 1659 passed, 5 skipped, 1182 s).

## Commits

- 89d8510 The result says the song's title and artist, and what is not in the chart (cli.py, ui/jobs.py, ui/server.py)
- 3854bea The page keeps what he is looking at, takes any drop and shows the right screen (app.js, index.html, app.css)
- f41c5d8 Tests: the page in a real browser (tests/chrome.py, tests/test_ui_browser.py)
- f1e0b55 DESIGN and the guide (DESIGN 4.5, "The page keeps what he is looking at"; the guide's steps)
- ff28b1b The ready line gets its Look once the form is left (found by looking at the screenshots)
- 6c129b5 Tests: two gaps the planted faults showed
- 6441fed the merge of main

## What changed, and the test that covers it

In tests/test_ui_browser.py (real Chrome, real server and Listen, a stand-in for the chart program) unless said.

1. While a finished song, the options form or an upload is open, a song's end and the next one's start change the
   card and the lists only; a line at the foot of the window says "<song> is ready: Look".
   `test_a_look_stays_while_the_next_song_ends`: three songs, Look and Listen on the first, the second and third end;
   the screen and its place stay, one sound plays, the half-typed spot and its focus stay.
2. Every way out of the Done screen stops the sound; a late Listen, result or Look answer is dropped; a half-typed
   spot is kept by chart id while the page is loaded. `test_the_ways_out_of_the_done_screen_stop_the_sound` covers the
   sound and the late Listen only (corrected after the review); the late result and Look:
   `test_an_answer_for_another_song_is_dropped` (Review fixes); the spot: 1's.
3. One drop handler on the window, an overlay for files only, the "no" pointer and a sentence for a link or text; a
   folder read one level deep, song files only, in track order, up to the list's room, before any upload; a drop during
   an upload joins it, one onto the open form joins the form. `test_a_drop_on_every_screen_does_something_or_says_why_not`
   (song, folder, folder of folders, text file, picture, link and text on each of the four screens),
   `test_text_dropped_into_a_field_is_the_browsers_own`, `test_a_drop_during_an_upload_joins_it_and_the_form_keeps_what_he_typed`,
   `test_the_page_and_the_server_agree_on_what_a_song_file_is`.
4. `goTo` from his own presses only; "Add a song" at the top of the Done screen; earlier evenings' songs folded.
   `test_his_own_press_brings_its_screen_to_the_top` (1280x860, three earlier charts).
5. One banner after two missed reads, gone at the first answer; the page loads itself again for another version, but not
   under the form, an upload or a field in use. `test_one_banner_while_songcharter_does_not_answer` covers the banner
   and the form only (corrected after the review); the rest: `test_another_version_does_not_load_the_page_over_what_he_does`.
6. `title` and `artist` in the `result` event, shown on every screen that names a finished song.
   tests/test_pipeline.py `test_chart_events`, tests/test_ui_jobs.py `test_the_queue_gives_a_finished_song_its_own_title_and_artist`,
   tests/test_ui_server.py `test_the_results_name_the_song_and_say_what_is_not_in_the_chart`, and 8's.
7. `--on-accent` (white on the dark scheme's button was 2.49 to 1, now 7.47); file inputs out of sight, not `hidden`;
   one polite live region. `test_every_text_colour_reads_on_what_is_under_it` (both schemes),
   `test_the_keyboard_reaches_the_file_choosers`.
8. Under Ready: "There is no Medium or Easy level for the drums part: it has too few notes to make them.", "The bass
   part is not in this chart: ...". `test_ready_says_what_is_not_in_the_chart_and_the_songs_own_name`; tests/test_assemble.py
   and tests/test_pipeline.py read the words from the build's own lines.

Five page tests in tests/test_ui_server.py were adapted to the new behaviour. The drop zone is no longer a tab stop
with its own Enter and Space: the file chooser itself is.

## Where the order and the evidence differ, and decisions

- The `result` event is made in songcharter/cli.py, not pipeline.py; cli.py was changed (one line).
- "Never from the server's changes": one case kept from M7-10. When a chart he is following on the progress screen ends
  and nothing else is open, its Done screen still comes to the top, without taking the focus.
- Over the open form the ready line has no Look, as pressing it would drop the form; it gets it once the form is left.
- The folder limit is the list's own (20 waiting songs), counting what waits, is on the form and is being uploaded.
- The browser tests use a stand-in for the whole chart program (the real events and folder shapes), not stand-in engines.
- No CI hook was needed: the suite step runs the tests with the runner's own Chrome, and fails, not skips, without one.
- The installer order's box for an unfinished update is not built; index.html has room beside `#update`.

## Planted faults

37 planted, 36 caught. The one not caught changes nothing he sees: the refusal of a dropped link at the drop itself
says again what the drag over the page has already said (with both removed the test fails).

- Server (5): title out of the event; out of the queue's rows; a level line and a part line not recognised; the version
  not sent.
- Page (27): left-out lines not shown; the folder's name for the title; looking() false; attach() taking the screen; sound
  not stopped; late Listen playing; Listen left disabled; spot not kept; no Look after the form; no scroll or focus; focus
  taken by the server's change; earlier songs not folded; drops only on the start screen; folder order; folder not read;
  overlay for links; link refused silently at the drop (not caught, above), and altogether; last drop's words staying;
  text over a field refused; a drop in an upload not joining; the form cleared by a joining song; the limit uncounted;
  banner after one miss; banner staying; no reload; reload under the form.
- Markup and colours (5): a file input hidden; a second live region; white on the dark button; a colour outside the
  scheme; the two lists of song kinds differing.

"Overlay for links" and "last drop's words staying" went through at first; the tests were extended (6c129b5) and catch
them now. "A part line not recognised" was first run with a filter that left its test out; caught when run with it.

## Checks

- After the merge: tests/test_ui_browser.py, test_ui_server.py, test_ui_library.py, test_ui_jobs.py: 180 passed in 115 s.
- Before it, with test_ui_feedback.py too: 246 passed in 158 s. The browser file's tests take about 40 s here.
- Screenshots (not kept in the repository): 14 states in light and dark at 1280x860 and 420 px (56 pictures), looked at as contact
  sheets and some at full size. No sideways scroll in any (measured), no script error.

## Not done, not measured

- The browser file's own time on the CI runner: the suite's log gives no time per file. It ran there: none of the 5 skips is
  its own, and it fails when CI has no Chrome. Under two minutes is measured here only (about 40 s).
- Edge or Chrome on Windows with WSL's server: a drag from Windows' File Explorer was not tried, only Chrome's own
  drag events on Linux.
- Real engines and a real chart; the full suite and the golden charts here (CI runs the suite).
- The spot drafts are lost when he loads the page again himself (it no longer does so over one).
- No screen reader was used.

## Review fixes

Commits a0f55c4 (app.js, DESIGN 4.5) and 03cc8e6 (tests/test_ui_browser.py). CI: linux and windows green on 03cc8e6,
https://github.com/neb882/song-charting/actions/runs/51556259113 (suite: 1674 passed, 5 skipped, 990 s).

| Finding | What changed | Test |
|---|---|---|
| evening-1 | Carry on never replaces the open form (`attach`); the "press Carry on there" line goes once the list goes on or is cleared (`setQueue`) | `test_carry_on_keeps_the_form_he_is_filling`, `test_songcharter_closed_and_started_again_under_the_form` |
| evening-3, breaks-2 | the reload waits for `unsaved()`: the form, an upload, "drop its song file again", a field in use on any screen, a half-typed spot, pasted lyrics, a typed Songs folder, the sound | `test_another_version_does_not_load_the_page_over_what_he_does` |
| evening-4 | the card's heading at the end: "Finished", "Stopped", "Paused" or "Not answering" | `test_a_paused_queue_does_not_say_the_next_song_starts`, and two others |
| breaks-1 | a chart the page gave up on is followed again at the first answer when he is at something (from its first event, so its end is said if it came meanwhile; "started again" is said when its songcharter had stopped); with nothing of his open the page loads itself again as before. The update box is hidden while the list has a song charting | `test_a_chart_the_page_lost_is_followed_again_under_a_look` (charting on, ended, closed), `test_a_chart_the_page_lost_brings_it_back_by_a_reload` |
| breaks-3 | a form opened by a late upload is kept by Chart it's end (chart or paused list), and by a late Look | `test_a_song_dropped_while_chart_it_is_sent_is_not_lost`, `test_a_song_dropped_while_songs_join_a_paused_list_is_not_lost`, `test_an_answer_for_another_song_is_dropped` |
| breaks-4 | the `.end` file is put in place whole; Chart it is waited for by the progress heading's focus, in every test. 8 runs of the 11 tests concerned, beside other jobs (load about 7): none failed | the tests themselves |
| breaks-5, evening-5 | tests for all of evening-5's six guards, and for the breaks-5 ones that lose work or that this report claims, with the two cheap ones (the song file asked for, a folder that cannot be read) | the above, `test_a_spot_typed_in_your_charts_stays_when_the_last_song_ends`, `test_a_song_that_ends_during_an_upload_brings_no_screen`, `test_a_drop_elsewhere_is_not_the_song_file_asked_for` |
| breaks-6 | an install's, a zip's, the stems' zip's or a refused Songs folder's answer is not written on another song's screen; the zip is still saved, and an accepted folder still shown, as it is every song's | `test_an_answer_for_another_song_is_dropped` |

Found on the way, fixed: a spot marked on the Done screen left the same chart's "How did it play?" in Your charts empty
when opened (older than this order); the version test opens that box. The tests' `Page.stop` stopped the chart but not
the queue, so the next waiting stand-in chart was started and never ended; it stops the queue now.

**Planted faults:** 38 plants of 35 faults, all caught in the end. Two needed work first: "the update box while the list charts"
survived until its test looked during the outage; "back to the start screen over a form that opened late" survived until
the paused-list test was written. "Draft left after Mark it" was first caught by a too strict check of the scroll place;
the check was loosened and the fault caught by the right line. The faults: `typing()` out of `closedNow`; the draft kept
after Mark it; the box from the other never drawn; the heading never set; no "Paused"; `attach(true)` over the form
(Carry on, and Chart it); the joined songs lost; the start screen over a late form; the restart line never said (form and
Look), staying, and gone too soon; `gone` ignoring what he is at; the lost chart not followed; no reload after a loss; a
reload under a Look; the update box during the chart, and not back after it; Look order; late results; a Look over a new
form; late install, zip, stems and folder answers; the reload not held by each of an upload, the file asked for, a field,
a draft, lyrics, the sound, the folder, the form; an upload not counted as being at something; the file asked for kept on
another screen; the unreadable folder's silence.

**Without the fixes:** the new test file against the app.js of 6441fed: 13 failed, 14 passed; every test of a fixed finding is
among the 13. The two of an upload and of a drop elsewhere pass there: they close test gaps, and their plants show it.

**Checks:** test_ui_browser, test_ui_server, test_ui_library, test_ui_feedback, test_ui_estimate, test_keep_earlier: 281
passed (749 s on the busy machine, most of it test_keep_earlier). After the last change to the tests the browser file
again: 27 passed in 95 s, no stand-in left running. Screenshots renewed, with six new states (14 to 19: the paused queue,
Carry on under the form, the restart line there and after Carry on, a Look while nothing answers and once it does): 80
pictures, no sideways scroll, no script error; the new and changed ones looked at as contact sheets.

**Left open:** two guards of breaks-5 have no test (no page test sees the lists read again when songcharter answers, nor
two polls at once); this report does not claim them. The song's row in "Your songs" still has a Look over the open form,
and pressing it leaves the form, as decided before this order (P-F2). An install answered on another song's screen is not
said anywhere. The outage is a cut stream and closed sockets, not a PC that really slept.
