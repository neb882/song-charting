# v0.7: songcharter on Windows without WSL

Read at 5bf8d28 (v0.6.0) and win-native dac8ca5, 2026-12-26. Marks: [M] measured or run by me, [R] read in a report, the code or a live
page, [G] my guess. No worktree was changed. "New" = Fretformer 3.

## Findings

1. **Not the headline, and not in v0.7 as an install.** The friend's WSL install is taken to work (not on record: the plan, section 1). What he would gain is small (below), and the cost is
   an install, a process layer and a support duty for a second system, about the size of putting New in. Its real use is new users.
2. **The plan's route has a new problem: Anaconda's terms.** The Dec 23 study called them "a grey area". The page defines the word: Embed means
   making their content "a built-in component or continually updating dependency of a larger software application", and embedding it in a product
   for others needs a paid licence [R]. An installer that fetches our Python and NumPy from them fits that. So: written permission, or no Anaconda.
3. **There seems to be a way without Anaconda, and most of its parts have now run:** python.org's Python (signed), Node and ONNX Runtime
   (signed), and our NumPy code as WebAssembly inside Node, which Smart App Control does not judge as a program file. Nobody has run it whole.
4. **PyTorch can leave further than we thought.** On one golden song: Demucs through the engine already in the install gives the same
   stems to 71-87 dB, and ADTOF in 48 lines of NumPy gives the same drum chart byte for byte [M]. Left: sections (allin1) and pasted lyrics.
   It pays only when all four are out: then 3.2 of the friend's 5.2 GB go [R, slim/STUDY.md], in WSL too.
5. **The owner's check is built, and takes about 10 minutes, not 30.** It is one pasted line. It is worth doing only in the same sitting as
   0.6.0's own check, after it. Nothing in v0.7 should wait for it.
6. **An existing user can move over safely.** In a real songcharter folder only the waiting queue and the logs hold a path of the PC [M]; the
   record of what is in Clone Hero, once there is one, holds paths that can be rewritten [R].

**What the friend gains by moving** [G]: perhaps no more closing Clone Hero for memory (WSL holds its share), some GB of disk, no Ubuntu to
keep healthy, an ordinary uninstall. **What he does not gain:** a better chart or a faster one: New runs on the processor either way, and
the drums and separation would lose CUDA. **What he risks:** a second install that can fail in new ways, on a PC nobody here can see.

## 1. The owner's check

**It must prove four things, none of which GitHub's machine can show:**
1. *Smart App Control is On there.* If it says Off or Evaluation, the check proves nothing: it prints NOT SHOWN. Ask this first, by message
   (Windows Security, App & browser control, Smart App Control settings).
2. *The real one, with its cloud part, lets every signed file we need load:* Node, ONNX Runtime with its graphics-card files, a signed Python.
3. *It really refuses an unsigned file in the same run.* The check plants a spoilt copy of a file and must see it refused.
4. *It all happens as an ordinary user:* no administrator, no prompt.

**Shortest form: one pasted line, one line back.** In Command Prompt:
```
mkdir C:\sc-test & curl.exe -fsSL -o C:\sc-test\w.yml https://raw.githubusercontent.com/neb882/song-charting/dac8ca5e308d269fb618e1044c320dc5eee52020/.github/workflows/win-native.yml & powershell -NoProfile -Command "iex ((gc -Raw C:\sc-test\w.yml) -split '#####check')[1]"
```
He sends back the last line: `VERDICT: PASS`, `FAIL` or `NOT SHOWN`. Clean up: `rd /s /q C:\sc-test`. It needs 6 GB free and downloads about
1.7 GB; the charting took 2 minutes on GitHub's machine, so his time is mostly the download.

**What it does not prove, and who can:**
| question | who can answer |
|---|---|
| a whole song in under 10 minutes on the processor (the plan's kill bar) | GitHub's machine: 4 cores, surely slower than either PC [G] |
| our own app: page, queue, cancel, Install into Clone Hero | GitHub's machine, once ported |
| the friend's PC | only the friend's PC. A valid signature is a rule, not a vote, so the owner's result should carry over [R, Microsoft's FAQ] |
| starting without internet; the first run after a Windows update | nobody yet |

**Should it be rewritten first for the route without Anaconda?** Not before the owner has decided that the port is wanted. The owner using
Anaconda himself, not for business, is allowed. The rule tested (signed files load, unsigned ones do not) is the same for python.org's files.

**If it says FAIL:** the native route is dead until our files carry our own signature. Drop this theme from every plan until then.

## 2. The port, piece by piece

Lines are new or changed app lines, tests on top [G, from the counts in section 6]. "GitHub" = can be built and tested on its Windows machine
before any real PC. That machine is Windows Server with Smart App Control off, so it can enforce rules like it, not the thing itself.

| # | piece | from | lines | GitHub? |
|---|---|---|---|---|
| 1 | **The app's tests on Windows.** 1,644 tests, never run there; 1,186 are in the 42 files that name something only Linux has. NumPy may come from PyPI here | tests/, ci.yml | 200 + fixes | yes, first |
| 2 | **Starting, stopping and cleaning up programs:** Job Objects in place of process groups; the start time without /proc; exit codes in place of signals; pasted lyrics through a pipe, not a memory file | proc.py 168, ui/jobs.py 1,832 | 400 | yes |
| 3 | **Files:** a lock without fcntl; retries when Windows holds a file open; paths over 260 letters; forbidden names | server.py, cache.py, package.py, assemble.py | 200 | yes |
| 4 | **Memory, graphics card, processor** without /proc; the card by its Windows driver | device.py 799, pipeline.py, sections.py | 150 | yes, but the card |
| 5 | **Clone Hero's folder** by Windows' own names. Simpler than now: no /mnt/c, no second file system | clonehero.py 750, wsl.py 344 | 250 | yes |
| 6 | **The page and its server:** opening folders and the browser, closing the window, and the words: 95 lines of the app name Ubuntu, WSL or Linux [M, comments included] | server.py 2,322, app.js, index.html | 250 | yes |
| 7 | **The installer:** a PowerShell line, files by hash, no `.exe` of our own making; repair, update, uninstall, Start-menu entry | install.sh 668, runtime.py 1,255, launch.py 316, updates.py 265 | 1,000 | yes |
| 8 | **The NumPy half as WebAssembly in Node** (only without Anaconda). WebAssembly cannot start programs, so the pipeline splits into steps that Node drives | pipeline.py 1,808, preview.py | 600 | yes, and on Linux |
| 9 | **PyTorch's four users replaced** (section 3) | separate.py, adtof.py, sections.py, lyrics.py | 700 | yes, and on Linux |
| 10 | **The same song charted on both systems**, compared: New's notes can differ in the last digit | eval/golden.py | 100 | yes, about 1 h |
| 11 | **Moving over** (section 4) | new | 250 | half: no real WSL there |
| 12 | **Guide, diagnostics, the doctor** for two systems | docs, diagnostics.py 448 | 300 | yes |

Together about 4,000 lines with Anaconda's or our own signature, 4,600 without [G]. For scale: 0.6.0 against 0.5.1 is 8,881 new lines of app and
packaging and 15,472 of tests [M]. **After that it never ends:** every release is then tested, explained and repaired on two systems.

**Only a real PC can show:** the real Smart App Control, the graphics card, real memory pressure beside a game, the first start after a
restart, Defender's slow first scan, folders that OneDrive has moved.

**The cheap first step, once the check has passed:** piece 1, and a whole song on GitHub's machine. Neither needs a PC or a licence.

## 3. What needs PyTorch, and what goes without it

| user | what for | without PyTorch | what the player would lose |
|---|---|---|---|
| **Demucs** | split audio (on by default), stems, the drums' input, lyrics, solo markers | the engine separates with the same model through ONNX Runtime; the file is in the install already, with the old engine's | nothing I could measure. On the graphics card: speed, not measured |
| **ADTOF** | drums | 48 lines of NumPy, or New's drums if the drummer picks them | nothing: same chart |
| **allin1** | names and edges of sections, part of the bar phase | New's guitar model writes sections; its downbeats; our own rules on top | sections named or cut otherwise. **Not measured.** Solo markers stay ours: they come from the stems' loudness |
| **the lyrics aligner** | timing of pasted lyrics | the same network as an ONNX file, its path search in NumPy; or the engine's own aligner (358 MB) | the first: nothing [G]. The second: not measured. Songs without pasted lyrics: nothing |

**Measured, on one golden song of 175 s, 4 cores [M]:**
- Demucs in the engine: 90 s, 2.3 GB of memory. Against our PyTorch stems: drums 83.7 dB, bass 86.8, guitar 82.5, other 77.1, piano 71.0, largest
  single difference 0.0001. I left the vocals out, by the rules. PyTorch's time on this
  song is not measured side by side: 371 s on record, on a machine doing other work, and 195 s a song as a mean of 24 others [R]. So the engine
  looks no slower on a processor [G].
- The drum chart from those stems: 1,555 note lines against 1,556, 5 lines differ. So charts change by a hair once, like any version step.
- ADTOF in NumPy: 13 s for stem and mix, PyTorch 8 s. Largest difference 0.000001. notes.chart is identical.

**Also not signed, and easy to forget:** librosa's helpers (old bass rules, sections' fallback, preview) and matplotlib (the pictures of "Look").
The first goes with the old engine and allin1; the pictures need another way to be drawn, or matplotlib's WebAssembly build.

**Two warnings.**
- The engine's Demucs file (110 MB) belongs to the *old* engine's folder. If the old engine is removed first, keep that one file or fetch it again.
- On the graphics card it needs either the old engine's CUDA files (274 MB, also due to go) or none, and then a song takes longer than today.
  Worth it only if 3 GB of disk matter more to him than about a minute a song [G]. Ask him.

**A version with no separation at all?** New charts guitar and bass without Demucs. That would lose split audio, stems, lyrics,
solo markers and today's drums. New's own separation makes tables, not sound. It can make a stem to listen to, whose quality nobody has judged. No.

## 4. Moving an existing WSL user

**What there is to move.** A songcharter folder after three real songs: library 29 MB, uploads 18 MB, state 32 KB, logs [M]. Models and the
program are not moved: the new install fetches its own.

| what | how it moves |
|---|---|
| **songs in Clone Hero** | nothing to do: they are on C: already |
| **the library** (charts, versions, look pages) | copied. A chart's id is its folder's name, and no file in it holds a path of the PC [M] |
| **ratings, marked spots, notes** | copied. They are filed by the chart's id, not by a path [R] |
| **what was put where** (installed.json), the chosen Songs folder | copied, /mnt/c/... rewritten to C:\... by the rule clonehero.py has already [R]. The test folder had none |
| **the waiting queue** | full paths of the songs [M]. Rewritten, or simpler: ask him to let the queue finish first |
| **habits, seeds of old charts, exports, replaced charts, uploads** | copied |
| **pasted lyrics, the cache** | not copied. Lyrics are not ours to keep; the cache is made again |

**How, so that nothing can be lost:**
1. The move only *copies*, from the WSL side, where all files are readable: a button or one line that writes to a new folder on C:.
2. Every file is checked by its hash, then the count of charts and ratings is shown on both sides: "31 charts, 12 ratings. All there."
3. The WSL install stays as it is, and says on its page that the Windows one has taken over. Both must not write to one Songs folder's record.
4. Removing WSL is his own act, weeks later, by a sentence in the guide. **No script of ours ever unregisters Ubuntu:** it may hold other things.
5. Way back: open the old one. Charts made since are not in it; the ones in Clone Hero are.

**Bar:** on a copy of a real folder, every chart, rating and spot reads the same on Windows, and "Install" on a moved chart knows its earlier
copy in Songs. GitHub's machine can test all but the reading out of WSL.

## 5. Where it belongs

**Later, as an optional second way to install.** Not v0.7.

| for | against |
|---|---|
| It is the only way for people who will not set up WSL | The people who use it have WSL. No new user is waiting that I know of |
| It was shown to work with signed files | On a server, for a 30-second clip, without our app |
| Memory: a game and a chart could run side by side [G] | He can close the game today |
| | v0.6.0 has been played by nobody. A second system makes each report harder to read |
| | The free page (app.autochart.org) already charts on Windows with nothing to install. The plan's own test, due **25 January**: what do they want from us that it does not give? |
| | Two outside things move our way for free: Python's builds are being signed now, and PyTorch says "in progress" (section 6) |

**What must be true before it is planned as a release (all of them, countable):**
- A. The owner's check says PASS on a PC with Smart App Control On.
- B. The files' source is settled: a written yes from Anaconda, or the way without it charts one whole song on GitHub's machine with 0 unsigned
  files loaded and in at most 10 minutes.
- C. By 25 January a player names something he wants from songcharter that the free page does not give.
- D. The friend has played 0.6.0 and nothing serious is open.

**In v0.7, from this theme:** the owner's check, in the same sitting as 0.6.0's own, if he likes. No agent work. Nothing else. One line of the check
decides whether this theme is alive, and v0.7's hours belong to what the friend and the drummer play.

**After that, in this order:** a whole song and our tests on GitHub's machine (pieces 1, 10); PyTorch out (piece 9), which also pays in WSL and shrinks
everything after it; then the choice between Anaconda's yes, WebAssembly and our own signature; then the install.

**The dearest alternative, for the record:** our own signature on every file (about $10 a month, the owner's legal name shown in each file). It
needs the least new code, as everything stays as it is on Linux. The Dec 23 plan refused it. Without PyTorch there would be far fewer files to sign.

## 6. Evidence

**The branch, by `gh api` [M].** Six runs on 2026-12-23, not four: the first failed, five passed. In the last:
- 133 files loaded, none without a valid signature (64 Anaconda, 55 Windows, 13 Microsoft, 1 Node). In the whole folder 4 of 455 are unsigned
  and never load.
- A made 30-second clip, processor only: drums 16.3 s, bass 3.0, guitar 2.9; on a second machine 32.0, 5.0 and 5.8. 2.4 GB of memory.
- With the rules enforced, as a plain user: charted, the spoilt file refused, nothing else refused. A run with a spoilt library says FAIL and names it.
- Downloads 1.66 GB, 2.5 GB on disk. Works in a folder with a space and an accent.
- Not covered: Windows 11, Smart App Control itself, a graphics card, a whole song, our app, PyTorch. Only the engine and three Python packages ran.

**Smart App Control, live pages, Dec 26 [R].** Unchanged in what matters: "If the app has a valid signature, Smart App Control will let it run",
"no way to bypass ... for individual apps". New: it can be turned back on without a new Windows. No announced change found for December.
An unsigned file that works proves nothing: python.org's own Tcl files were blocked until Dec 11, then not, without a change to them (cpython#163511).

**Who signs what [M unless marked]:**
| | signed? |
|---|---|
| python.org's 3.13.17 zip | 30 of 30 |
| ONNX Runtime 1.32.0, Python and Node | all |
| Anaconda's packages | 730 of 745 [R, native-windows.md] |
| uv 0.14.0 | 3 of 3, but the Pythons it installs: 7 of 56. Signing is being added now (uv#22869, Dec 25) [R] |
| PyTorch 2.16.0 (Dec 17) and tonight's 2.17 | 2 of 11. "In progress" since Dec 9 (pytorch#199711) [R] |
| NumPy 2.5.5, soundfile, ffmpeg's package | no. I found no plan |

**Anaconda's terms, dated July 15, 2025 [R].** Free for one person's non-commercial use. Without a paid licence nobody may "Embed the Platform or
any Offering in any product or service provided to third parties". CI jobs count as users too. My reading, not a lawyer's.

**autochart's own ways [R].** Its Windows app is still unsigned (0.3.2, Dec 22), so Smart App Control can refuse it. Its browser version does guitar, bass, drums
and vocals. No change since the plan.

**The way without Anaconda, part by part:**
| part | state |
|---|---|
| server, queue, installer, Clone Hero, launcher with Python's own library only | 15 of 17 modules import without NumPy. The server and package.py do not, and five places load it later: a cut to make [M] |
| the engine in signed Node | ran on GitHub's Windows [M, the branch] |
| our NumPy code in Pyodide (Python as WebAssembly) in Node | 268 of our tests passed; the grid gave the same 479 beats, 10.7 s against 8.6 s [R, m9/research/browser.md 5] |
| reading MP3, writing Ogg Vorbis there | works: 60 s of audio written in 1.0 s, read in 0.1 s [M]. M4A files need something else |
| Demucs, ADTOF | section 3 |
| the whole, on Windows, under enforced rules | **nobody has run it** |

**GitHub's machines, live list [R]:** Windows Server 2025 and 2022 for ordinary PCs' processors; Windows 11 only for ARM. So the real Smart App Control cannot be tested there.

**Linux-only things in the app [M, by search]:** wslsetup 65 places, device 64, wsl 50, server 47, clonehero 39, jobs 32, pipeline 28, cache 17,
runtime 16, launch 15, proc 14, others 13 or fewer. CI's Windows job runs only the packaging helpers and the shortcut.

**Not measured, though I meant to:** PyTorch's separation on the same song and the same free machine (the queue for heavy jobs was long); the lyrics
aligner as an ONNX file; New's sections against allin1's; the engine's Demucs on a graphics card.

**My scripts:** pt/ in this folder: prep.py, sep.mjs, compare.py, adtof_np.py, sfw.mjs, imp.py, wintests.py; sigtar.py for signatures. Logs: pt/go.log.
