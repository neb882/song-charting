# Order 6: the night's queue

Branch `queue`, from main b8a1bbb, pushed. Six commits, last 9c8983b. CI: run 51574756210 on 9c8983b, green
(https://github.com/neb882/song-charting/actions/runs/51574756210): suite 1,797 passed, 6 skipped (14.5 min), hooks
18.3 min, windows 0.9 min. No browser test was skipped; the browser file was not timed alone there, but the
two progress lines that should hold it (144 tests) took 128 s together.

## What changed

| Order | What a person sees | Where | Test |
|---|---|---|---|
| 1 Try again | "Try again" on a failed song's row and Done screen ("Chart it again" after Cancel): same row, title, options, pictures, also after a restart. "Try again on the CPU (slower)" only after a GPU failure. Lyrics asked for only when the song had some; the file asked for when it is gone | `Queue.retry`, `Handler._retry` (POST /api/queue/retry), app.js `retryParts`, `offerRetry`, `retry` | test_ui_queue.py (9 tests), test_ui_browser.py `test_try_again_on_the_done_screen`, `test_try_again_in_the_list` |
| 2 Unreadable files | "songcharter cannot read X: it may be damaged or copy-protected. Try another copy of it." at the drop. A song whose decode fails later does not count towards the pause; a disk error does | `audio.head_seconds`, `audio.SongError`, `cli._error_kind`, `Queue._record` | test_ui_queue.py (first 3), test_pipeline.py `..kind_of_their_own`, `..head_of_a_song..` |
| 3 One server a home | The second start opens the running page, waits for one that is stopping, or says "songcharter is running but does not answer: close its window, then start it again" | `HomeLock`, `running_here`, `hello` | test_ui_start.py (first 4), test_ui_server.py `..cannot_bind..` |
| 4 Nothing left behind | No old engine beside the next song; a chart that hangs after its result is ended after 30 s and stays Ready | `proc.Tree.end`, `Jobs._read`, `_hung`, `stop_orphan`, `job_members` | test_proc.py `test_end_..`, test_ui_queue.py `..killed_under_its_engine..`, `..never_exits..`, `..orphan..` |
| 5 Ctrl+S | The page answers while the window is paused | `Terminal` | test_ui_start.py (last 2) |
| 6 Disk and bugs | 507 and 500 in plain words; "songcharter had a problem starting the next song, so the queue is paused. Press Carry on." | `_add`, `Queue._on_end`, `remove`, `_save`, `add`, `parse_options` | test_ui_queue.py (last 4), test_ui_server.py page test |

Docs: DESIGN 4.5, the guide (sections 4 and 5), CHANGES "Next". CHANGES stays at six lines: the page's line and this
order's are joined.

## Done when

- Two bad files, then three good: all three charted, whether the bad ones are refused at the drop or fail in the chart.
- A chart killed under its engine: no process left when the next starts, with the engine on pipes of its own or on the
  chart's. The skeptic's own reproduction of the leftover engine finds none now.
- Two starts at one moment, 20 rounds: one server each time (30 s). The kept test does 4 rounds
  (SONGCHARTER_TEST_STARTS sets it).
- Ctrl+S, and a terminal nobody reads through 1,200 lines: every request answered, SIGTERM still stops it.
- Try again keeps title, options and place, after a restart too; a double click makes one retry.
- Screenshots: 5 screens, light and dark, 1280 and 420 wide, all looked at; no sideways scroll at either width.

## Where I left the order or the skeptic's fix

- **pipeline.py is touched**, though the order does not list it: the decode stage and the GPU's error are there. Only
  the error classes change (`SongError`, `GpuError`), no message and no chart.
- **The head check measures the sound decoded** instead of `-f null -`: ffmpeg 6.1.1 exits 0 on a FLAC whose payload is
  noise. Slightly damaged MP3, FLAC, OGG and M4A files gave 5 s or more of the 10 and pass. Refused: nothing decoded, or
  under 1 s when the header says over 10 s (1 s is a judgement). No answer from ffmpeg in 30 s: the file is taken.
- **A group's number is proved ours** by holding the dead leader unreaped (waitid WNOWAIT) until its group is stopped.
  After a restart there is no leader to hold, and a start time proves nothing about the members, so the chart now has
  its job id in its environment (SONGCHARTER_JOB) and only a group with a member carrying it is stopped. An orphan left
  by an older version, without that mark and without its leader, is not stopped.
- **The group is stopped by a thread as the leader exits**, not in `_finish`: an engine that holds the chart's pipe open
  would keep `_finish` from ever running.
- **The lock's wait:** 10 s of silence at the address in the file, 30 s at most for a start or a stop.

## Decisions

- Try again with a list paused by you or by a restart charts that song only; the pause stays. A pause after failures, a
  full disk (measured again first) or a bug is lifted.
- A chart that failed its check has no Try again: the same input makes the same chart.
- A retried song counts to this evening, so it moves out of "Earlier songs".
- Remove ignores a press within 0.6 s of Try again: a double click would land on it.
- The engine's own lines went from the message into a fold, "What the engine said".
- A chosen picture that is gone is said, not left out silently.

## Planted faults: 30, all caught

Parts 1 and 2 (13): no head check; song errors counted; "input" exempted too; place lost; options lost; second press
accepted; the list stays paused; CPU always offered; lyrics not asked for; a disk error called the song's; no guard on
Remove; no button on the Done screen; row not restored when the start fails.
Parts 3 to 6 (17): blocking window handle; group not killed; no thread for the pipe's holder; leader reaped first; no
exit timer; orphan by leader only; orphan without proof; no lock; hello through the proxy; a stopping server's page
opened; Ctrl+S left on; no OSError answer; bug only logged; Remove without advance; text not checked; ValueError in the
save; a dropped line taken for a closed window.

Two tests missed their fault at first and were changed: the pause test (the first song ended before the second was
added) and the proxy test (urllib had cached its opener). "Second press accepted" needed three checks removed at once;
any one of them alone still refuses it.

## Not run, not measured, left open

- Not tried on Windows: Windows Terminal's own pause, WSL's behaviour on a full C:, and the shortcut's double click.
  The terminal tests use a Linux pty.
- No real chart, no golden run (the orchestrator's). SONGCHARTER_JOB is new in the chart's environment.
- `songcharter uninstall` and an update were not run under a held lock; the test deletes the state folder under it.
- An upload that meets a read-only or failing disk still says "internal error"; only a full one is in plain words. The
  order names `_add` alone.
- jobs-7's Install half, and page and list "In Clone Hero", are the next order's.
- The scan found 0 before the push.

## Review fixes

Four commits on 9c8983b, last 428005c. CI: run 51592366189 on 428005c, green
(https://github.com/neb882/song-charting/actions/runs/51592366189). The run before it, 51588226451 on ee57c7b, failed one
test of this order: test_try_again_on_the_done_screen read the list as soon as the page said Ready, and the chart's
process exits a little after its result. With the stand-in made to exit 1.5 s late, that test and
test_try_again_in_the_list fail before the fix and pass after it; only the tests changed.

| Finding | What changed | Test that holds it |
|---|---|---|
| queue-1, the four gaps | tests only: the shipped code was right in all four | (a) test_ui_start `..ends_up_serving`; (b) test_ui_start `..dead_chart..`; (c) test_ui_queue `..added_again..`; (d) test_ui_queue `..never_exits..`, now also after an error |
| queue-2, the form thrown away | Try again on a song whose file has gone, while a form is open, leaves the form. The row says: "songcharter no longer has the song file of X and will ask you for it. First chart the song you are adding, then press Try again on this one." | test_ui_browser `..leaves_the_form_he_is_filling` |
| queue-3, the exit code | `head_seconds` counts the sound that came out, whatever the exit code | test_pipeline `..head_of_a_song..`, now run with the ffmpeg found and with imageio's 9.0.2, on a file whose first 8 of 20 s are gone |
| queue-4, the PC's own errors | `audio.pc_failed` reads ffmpeg's words for a disk error, no memory left, no permission and too many open files: the drop takes the file, and the chart's error is "input", so it counts towards the pause | test_pipeline `..head_check_tells_nothing..`, `..kind_of_their_own` |
| queue-5, two charts after a kill | From before the port answers until `stop_orphan` is done, every request that touches the list waits (`Queue.held`). chart.pid is deleted only if it still says what was read | test_ui_start `test_carry_on_waits..`; test_ui_jobs `test_stop_orphan..` |

**Decisions**
- queue-5: requests wait (5 s or so, and only when a chart was left) and are not refused, so a press of Carry on still
  works. `stop_orphan` stays after the bind: a start that cannot bind must not touch another songcharter's chart, and a
  file system without flock has no lock to prove anything.
- queue-2: the same guard covers an upload under way. By reading, its song would have been taken for the missing one
  and refused; the test covers this case too.
- queue-4: a file under 4 KB is never the PC's fault: ffmpeg 6.1.1 calls a FLAC or AIFF cut off inside its header an
  "Input/output error".
- queue-4, the price: ffmpeg uses the same words for some full-size files with a damaged header. Of about 1,200 such
  files made for it, in two runs: 3 to 8 "Cannot allocate memory" (M4A, WAV; both ffmpegs), and with 6.1.1 up to 14
  "Input/output error" (FLAC, AIFF). Such a file is now taken at the drop, and when its chart fails with those words it
  counts towards the pause. Telling them apart needs a second read of the file; left open.

**Checked beside the tests:** a good mp3 with read() made to fail by a preloaded shim (errno 5, 12, 13, 24), on ffmpeg
6.1.1 and 9.0.2: the drop check answers None and the chart gives the plain InputError, in all eight. Screenshots
6-form-open-file-gone, light and dark, 1280 and 420 wide: all four looked at, no sideways scroll.

**Planted faults: 14, all caught.** (a) to (d) of queue-1; the form not guarded, only the form guarded, only the upload
guarded; the exit code back; the PC's errors not read at the drop; only the disk error known; no size limit; the song's
name read as an error; the list not held; chart.pid always deleted.

**Run here:** test_ui_start, test_ui_queue and test_ui_jobs 96 passed; test_ui_server and test_keep_earlier 118;
test_ui_browser 30 (114 s); test_pipeline's four on the head and the kinds. Not run: the rest of test_pipeline (CI has it),
a golden run (audio.py changed in its errors only; the orchestrator's is in PROGRESS), Windows. The scan found 0 before the push.
