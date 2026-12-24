# Order 9, part B: an install that repairs itself

Branch `install-repair`, on part A's 47245f5. Last commit bc8ba72, pushed; CI green on it (Linux and Windows): https://github.com/neb882/song-charting/actions/runs/51554186027

## Two accidents on the shared build machine

- An experiment ran the real `uv sync` on a folder whose bin/python linked to the machine's own Python, with no pyvenv.cfg: uv took
  that Python for the environment and removed 72 of its packages (put back since). So the installer never gives uv such a folder
  (point 1), and every test names its environment.
- Early test runs wrote thirteen made-up packages into the machine's uv cache. Every test has a scratch cache since.

## What changed

| point of the order | change | test |
|---|---|---|
| 1 whole after every sync | `runtime.damaged_packages` holds each package's RECORD (paths, sizes) against the disk; `sync_env` (install.sh) asks it after each `uv sync`, in both environments: reinstall by name with `--offline` first, then online, then the cache's copy dropped and everything again. It runs on the standard library alone, from the app's folder. uv never gets a folder without a sound pyvenv.cfg (one that names a home) or without a Python: it is made anew first | `test_install_repair.py` (the real uv, made-up packages, a scratch cache, the server off after the first install; the pyvenv.cfg cases with a stand-in uv and a stand-in Python), `test_install.py`: an environment that is not whole is installed again by name |
| 2 npm | `_npm_ci` works in `<folder>.npm` (package.json and the lock), then swaps node_modules in | `test_runtime.py`: a failing npm ci leaves the older packages working; a stop before each of the six changes to the disk is repaired by the next run |
| 3 an update that did not finish | launch.py: the hub is offline only when runtime.json is this version's. doctor: a problem. The page: a box above the songs with the release page's link, `unfinished` in /api/status | `test_launch.py`, `test_device.py`, `test_ui_server.py` |
| 4 damaged models | the hub's files and ADTOF's weights: deleted, downloaded once more. doctor (not --quick) checks the models of an installed copy (`runtime.bad_models`); those, torch, demucs and librosa are problems | `test_runtime.py` (the real hub client against a local server), `test_engines_adtof.py`, `test_device.py` |
| 5 uv's cache | emptied once when the lane or the locks' packages change; `runtime/uv-cache.key` is written right after. The disk check credits only what stays and says "lane cu132 needs about 15 GB, of which 2.0 GB is here already: 13.0 GB more are needed, and there are ... free" | `test_install.py`: emptied once; an update closed at each of eight steps (from an install with and without a key); the disk check |
| 6 the log | `record`: the install runs inside `script` on a terminal, `logs/install-<time>.log`, newest five kept; a failure names the file by its Windows path. `diagnostics.screen` puts it in the zip as the terminal last showed it, scrubbed like the other logs | `test_install.py` (on a real pty; without `script`; with one that fails), `test_diagnostics.py` |
| 7 uninstall | asks the ports first; its own command goes last; on No prints the `rm -rf` line and names the charts folder; a file that cannot be deleted ends it in words | `test_launch.py` |

CI's `30-install.sh` now also: runs the install a second time and holds uv (SIGSTOP) every few milliseconds until a
package is half there, kills it there, and checks that the next paste repairs it with no download; pastes the line
over the healthy install on a terminal and compares runtime/ before and after; reads that run's log in the zip.
Docs: DESIGN 4.3, the guide's section 6, runtime.py's docstring.

## Numbers

- CI, the real cpu install: killed between "Prepared" and "Installed" with one package half there (joblib and pooch in
  the two runs whose lines I read), and the next paste named it, installed it again without a download, and ended well.
- CI, the healthy install pasted again: 7 s in all, 0.7 s of it the look at both environments (target: about 2 s
  more). Of about 80,000 files in runtime/ five changed: runtime.json, uv-cache.key, a file of uv's in its cache, and two
  marks `uv python install` writes in its Python each time. No download, nothing installed again.
- The look at both environments here: .venv (26,209 files) 0.56 s, allin1 0.80 s, on the loaded machine.
- False alarms: the RECORDs of all 121 wheels the two locks name for Linux, Python 3.13 and all three lanes (68,311
  files; every nvidia package, torch and torchaudio of cu126 and cu132) read by range request against the wheels' own
  file lists: no difference. A false alarm would have stopped the install for good, so this was checked.

## Where the order did not fit the evidence

- **"When a lock changes"**: every release changes both locks, since they hold songcharter's own version (v0.1.0 to
  today differ in nothing else). Taken as written, each update would have downloaded 0.5 to 3.9 GB again. The key leaves
  that one line out.
- **A repair is without a download only while uv's cache still has the package**, which is so for an install closed
  while linking. If the file in the cache is the damaged one, that package comes again.
- **A damaged separation or lyrics model at chart time** still says "delete it and run again": separate.py and lyrics.py
  are not in the order's files. The install and doctor now find and mend the separation model.
- uv leaves behind the older version's dist-info when it is closed while removing it, and neither of its reinstall
  options takes it away; the check deletes it. Not in the findings.

## Decisions to look at

- install.done has a new last line, `packages=<lane> <sha256>`. An install by 0.5.1 or older gets its key from its own
  locks, just before its app folder goes.
- Environments still not whole after the full reinstall stop the install ("the disk may be failing, or another program
  deletes them") instead of going on.
- uv's cache is emptied after the disk check and before the download. An update whose line then drops keeps the old
  songcharter's files but needs the line again to finish.
- The page's box shows while a song is being charted too; it says to wait until none is.
- The raw log he sends has his home path in it; only the zip's copy is scrubbed.
- logs/ is kept on an uninstall answered No, as the other logs are; the `rm -rf` line has it.

## Planted faults: 38, all caught

Each was put into a copy of the branch and the tests named were run (the count, then what).
- install.sh, 15 (test_install.py, test_install_repair.py): no look after a sync; the reinstall online at once; no
  full reinstall; a folder with no pyvenv.cfg given to uv; the key written only at the end; songcharter's version in the
  key; the cache never emptied; no key for a 0.5.1 install; the disk check credits what goes; it credits the songs'
  caches; a failed install's exit status lost; the log not named; every log kept; recorded without a terminal; a
  `script` that fails used all the same.
- runtime.py, 9 (test_install_repair.py, test_runtime.py): sizes not compared; a missing file passes; a dist-info
  without RECORD stays; one size for a path of two packages; npm ci in the folder in use; its leftover folder stays; the
  stamp outlives the swap; a damaged hub file used; bad_models finds nothing.
- launch.py, 4 (test_launch.py): the hub offline after an unfinished update; the ports not asked; the command first;
  no line on No.
- device.py, 3 (test_device.py), adtof.py, 1 (test_engines_adtof.py): each problem left out; damaged weights stop.
- diagnostics.py, 4 (test_diagnostics.py): the raw log; its size on the disk; no wrapping; a wrapped line as two.
- The page, 2 (test_ui_server.py): the status silent; the box never shown.
- Not planted: the CI hook's own checks (a broken hook costs a CI run each). That uv leaves half a package when killed so
  was seen here first, with the same loop: 4 of 4 tries.

## Not run, not measured, open

- No install on WSL, on a GPU lane or on a PC with a card; no window closed by hand. wslpath was a stand-in.
- An update killed at each step was shown with stand-ins for uv and npm; with the real uv only the kill while it links
  (a small environment here, the real one in CI). A stopped WSL (power lost, files of zeros) was not tried; a file of
  zeros with the right size passes the check, which compares sizes, not hashes.
- The healthy rerun's own time beyond the look at the files was not compared with part A's.
- `uninstall` on Windows with the page open was not tried outside the tests.
- main was not merged in; `git merge-tree` with origin/main (e0a90c0) finds no conflict.
- **Part A's two later commits (17225e1, c743d5c) are not merged in and conflict in two small places**, left to the
  orchestrator as the order says. `runtime.said_downloads`: keep this branch's branch for a file already in the cache
  (the damaged one, `local`), then part A's `for again in ...` loop; the docstring needs both sentences.
  `tests/test_runtime.py`, the stand-in server's do_HEAD: part A answers from `server.heads`, this branch from
  `server.files` with an ETag and X-Repo-Commit; it needs `heads` first, then `files`. CI has not seen the two together.

## Checks

- CI on bc8ba72: the suite 1737 passed, 6 skipped; all 9 Linux hooks passed, among them 30-install (178 s), 50-e2e
  (542 s) and 75-update (178 s: 0.1.0 updated to this, nothing downloaded but install.sh and the app). Windows passed.
- Three earlier pushes were red in the hooks, none in the suite: 30-install twice (`uv python install` writes two files
  on a healthy install, so the hook now allows those two by name; and `diff`'s exit status 1 ended the hook's own step),
  60-results once (its made-up runtime.json had no version, which now means an unfinished update; it has one now).
- Here: test_install, test_updates, test_runtime, test_launch, test_device, test_engines_adtof, test_install_repair:
  223 passed, 1 skipped; test_diagnostics 13 passed; test_ui_server's 21 tests of the page and the status passed. The
  suite is CI's.
- The scan of the branch's added lines and a look at its commit messages: 0 found before each push.

## Review

One reviewer, then a skeptic for the three major findings. repair-1 and repair-2 stood. repair-3 was refuted: the disk check of an
update that changes one small package asks for the lane's full space (about 13 GB on a graphics card's lane), which is what the order
and DESIGN say; asking for less is a deferred item. orch-1 is the orchestrator's own finding.

## Review fixes

Two commits on bc8ba72: 0ed1df7 (uninstall), 51b33f4 (the installer). CI: see the end of this section.

| finding | change | test |
|---|---|---|
| repair-1, the recorded install outlives its window | `script` runs under `setpriv --pdeathsig KILL`: the closed window ends the outer bash, the kernel then kills `script`, its terminal closes, and the inner install and what it runs get SIGHUP as they would unrecorded. No setpriv: not recorded. From step 6 on the install, with every program it starts, holds a lock (`runtime/state/install.lock`); a second one waits 5 s, then stops in words, exit 2, nothing changed. The comment is corrected | `test_install.py`: the line typed into a shell on a pty and the pty closed in mid-sync, recorded and not: no process left, the next paste goes on; a second install beside a running one; no setpriv. CI's 30-install closes a real install's terminal at step 7 (ubuntu:26.04) |
| repair-2, a RECORD cut short passes | cut = no last newline, or a row without exactly three fields. A first `uv sync` that fails is followed by the look, and by one more sync when the look names something | `test_install_repair.py`: uv's own sorted RECORD cut in mid-row, then the same version and an update to 2.0, offline; uv alone is shown to fail there; a sync failing for another reason is not repeated |
| repair-4, uninstall waits 0.5 s | 3 s for each port, held equal to install.sh's by the test | `test_launch.py`: a server that answers after 1 s |
| repair-5, uninstall needs numpy | launch.py asks the ports itself with http.client. ui/server.py is untouched, as other orders wait on it; the test holds the two lists of ports equal | `test_launch.py`: `uninstall --yes` with python -S |
| repair-6, three faults not caught | no change to the code | `test_install.py`: a look that crashes (the first, and after each reinstall); a release that changes allin1's lock alone; a setup that exits 3 on a terminal |
| orch-1, the No line deletes `replaced/` | left out of the line as `library/` is; both named where they are, only if they are there; the question counts them and says "your charts and their earlier versions" | `test_launch.py`: the printed line is run, and both folders stay |

**Planted faults: 19, all caught** (each in a copy, with the tests of that file): script without setpriv; setpriv not probed; no lock;
a cut RECORD passes; only the newline looked at; only the fields; the first sync's failure ends it; asked again whatever the look
says; 0.5 s; ui.server imported; the review's (a), (b) and (c); the crash of the second look ignored; `replaced/` in the line, not
counted, not named, named though not there. And CI's new step, run here on the stand-ins: passes, and fails without setpriv.

**False alarms of the stricter rule**, which would stop an install: 0 of the 131 RECORDs of this machine's two environments
(read only). uv 0.13.5 writes the last newline even when the wheel's own RECORD has none (tried).

**Open.**
- A RECORD cut exactly between two rows reads as whole. The next update then works (tried with uv 0.13.5); by reading,
  not tried: a file the cut list no longer names stays behind when the new version has none of that name.
- Uninstall does not ask for the installer's lock: an uninstall typed beside a running install is not stopped.
- No window closed by hand on WSL. The branch still has neither part A's two later commits nor main.

**CI on 51b33f4, green** (Linux and Windows): https://github.com/neb882/song-charting/actions/runs/51571270540
- The suite 1750 passed, 6 skipped; all 9 Linux hooks and the Windows hook passed.
- 30-install's new step, a real install with util-linux 2.41.3's `script`: all of it ended 45 ms after its terminal closed, and the
  next paste was healthy (4 s; the look at the files 0.35 s).
- Here: test_launch 15 passed, test_install_repair 14 passed (uv 0.11.32 and the pinned 0.13.5); test_install's 98 passed.
  Nothing left running. The scan before the push: 1921 added lines, 0 found; the two commit messages read.

**On main's tree, one more CI run was red, in 30-install.** The step that holds uv until a package is half there asked with
`damaged_packages`, which deletes a dist-info whose RECORD is gone or cut short, and so mended what the next install was to find and
name. The install itself was whole each time (tried with the real uv, for both states of the RECORD). The step's look now changes
nothing, and a failed run keeps its logs.
