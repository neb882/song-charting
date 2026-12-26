# v0.7: the old engine's removal, a smaller install, and how we work

Read at 5bf8d28 (v0.6.0), 2026-12-26. "New" = Fretformer 3, "old" = the one from 0.5. Marks: [M] measured or run by me, [R] read in a
report or the code, [G] my guess. Nothing in any worktree was changed. No chart was made and no test was run.

## Findings

1. **Removing the old engine makes the code simpler, not the install small.** It takes about 0.5 GB off a PC without a graphics card and about
   0.8 GB off the friend's, of 5 to 6 GB. The rest is PyTorch for the graphics card, which the drums, separation, sections and lyrics
   need. In code: about 2,000 lines of the app [G, from the counts below], and up to 226 tests that name the old engine.
2. **The old beat grid does not go with it.** A chart of the drums alone uses it with either engine: that is the drummer's case.
3. **It must wait for the friend.** The gate is written below and can be counted. If it is not open when v0.7 is ready, v0.7 ships with both.
4. **Make our own copy of New's files now** (1.02 GB, private, needs nobody's word). The audit asked for it on Dec 23 and I found no record
   that it was made. A public copy is the owner's decision, and one part's origin makes it risky.
5. **Before the removal, one bug must be fixed:** a damaged file of New makes every song fail with "choose the one from 0.5". With the old
   engine gone, that is a dead end.
6. **Of the 112 deferred items, 41 are moot:** 12 are done or overtaken, 24 concern the old engine only, 5 the old grid only. 26 can be hit by a
   player today, most of them small. The ten worth ranking are below.
7. **Open audit orders:** 5 drop; 12 drop the bass half, keep the drums half only if ADTOF stays; 13 drop, except writing 3/4, later.
8. **Process:** the reviewer who breaks the tests, fixed bars, an advisor on the plan and a stranger's rehearsal earned their cost. The
   builder's own planted faults and the four-lens full review did not, this time. CI is 23 minutes, not 35.

## 1. What goes with the old engine

**Whole files** [M, lines]

| what | lines |
|---|---|
| engines/autochart.py, stitch.py, bass.py, takes.py | 448 + 159 + 401 + 109 = 1,117 |
| their tests, with those of eval/takes and the thin spike: 6 files, 87 tests | 2,182 |
| eval/takes.py, eval/spike/thin_spike.sh, packaging/spike | 340 + 222 + 276 |
| eval/tools/autochart: ac_headless.cjs, fetch_models.sh, run.sh | 286 + 38 + 46 |
| packaging/autochart/engine-files.sha256 | 347 |

**Parts of files**
- `pipeline.py`: takes, stitching, the retry on the processor, the old words for failures. The functions that go whole are about 190 lines,
  and half of `_engine_stages` (224) [M]. `device.py`: `guitar_device`, `autochart_cuda` (56). `runtime.py`: the old models and the CUDA
  provider (90). `assemble.py`: importing and splicing takes (29, and their settings).
- The page: the engine's box, Quick and Best, "Guitar takes", the other engine in "Chart it differently" and in errors, the takes' times.
  142 lines of app.js, server.py, jobs.py, remembered.py, cli.py and index.html name them, and 48 of estimate.py [M].
- 139 more tests in 11 files name the old engine: 3,930 lines, an upper bound, as many are changed and not deleted [M].
- CI: e2e.sh 314-317, 30-install.sh 245-249, 75-update.sh 374, the canary's provider step. Half of eval/golden.py, eval/gpu.sh. README 36-44
  and 108, a dozen lines of the guide, NOTICE 84-102, DESIGN 2.7 and 2.8 [R].

**Options:** `--engine`, `--takes`, `--no-cpu-retry`, `--unheard`. For one release each gives one plain sentence, not "unknown option".

**Downloads and disk** [M, from the lists' and packages' own sizes]

| | download | PC without a card | friend's PC |
|---|---|---|---|
| Fretformer 2's 13 files | 501 MB | yes | yes |
| the old program | about 10 MB | yes | yes |
| the CUDA provider for the guitar | 212 MB, 252 MB on disk | no | yes |
| nvidia-curand (there only for that provider) | 62 MB | no | yes |
| **together** | | **0.51 GB** | **0.79 GB, 0.82 on disk** |

New stays at 1.02 GB, Node with onnxruntime at about 270 MB, the packages at 0.45 / 3.9 / 3.2 GB (cpu / cu126 / cu132).

**What leans on it, and what to do**

| | |
|---|---|
| the bass rules | go: nothing else calls them. With them goes "--rerun bass" at every version number |
| takes | go: takes.py splices the old engine's. A vote of four of New's takes gave guitar +.0092 against a bar of +.010, so "cannot tell" (new-engine-takes.md). If v0.7 wants it, it is new code, but settle that before `--takes` goes |
| the beat grid | **stays**: beatgrid.py (991 lines) and about 300 of assemble.py serve charts of the drums alone |
| golden charts | the old set goes, kept once as an archive. New's six songs stay (738 s a run from kept files [R]). The only golden check of the old grid is then lost: **add one drums-only song before the old set goes** |
| the shared folder | fretformer3.py imports `REPO_INSTALL` and `sha256` from autochart.py; New uses Node and onnxruntime from eval/tools/autochart's package files. Move both first |
| New's own words | six places name the old engine: no beat, no notes, files missing, failed, and the two for the command line |

**What an update from 0.6 must do**
1. **Two meanings of "no engine named" part ways.** The queue leaves the word out for old-engine songs, and `parse_options` reads that as old. A
   *waiting song* without it must be charted by New, and the page says so. A *chart* without it is still shown as "the one from 0.5".
2. Old charts keep their version numbers: the kept seeds are filed under "<upload> fretformer2", and `form_seed`, `placed` and `edited_by_hand`
   loop over both engines. "Chart it differently" on an old chart offers New only, as a new version, never in its place.
3. Remembered choices (`engine: fretformer2`, `how: best`) fall back by themselves [R]: a test, no code.
4. A page left open from 0.6 may still ask for the old engine: a plain refusal, "reload the page".
5. **New's install step becomes hard.** Today the install ends well without New and says that the page charts with the old one. Either the
   install fails and says to paste the line again, or the page offers the drums alone. I would fail: a guitarist's app without guitar is not installed.
6. Delete only after New's files have passed their check: runtime/autochart/src, models, ac_headless.cjs, runtime/cuda-provider and its links
   in node_modules. Kept takes in work/ go by the cache's own rule.
7. Dropping nvidia-curand changes the package list, so this very update asks for the lane's full free space, about 13 GB (bug 4 below).
8. The way back: 0.6.0's install line works while its own hosts do, and fetches 0.7 to 0.8 GB again.

**How sure first: the gate.** All four, each countable:
- **G1, the measure.** Of the first 10 songs the friend charts with New **and plays**, at most 1 where he went back to the old engine's chart, or
  where New gave no chart and a second try gave none either. Fewer than 10 songs: not open. Counted from the diagnostics file (feedback.json:
  each **rated** chart, with `now.pipeline.fretformer3` when New made it) and one question to him: "For which songs did you go back to
  the one from 0.5?" The file lists only rated charts, so the question is needed.
- **G2.** Rows 3, 4 and 6 of the owner's PC check are done: a long and an ordinary song finish on a 16 GB PC, with no word about memory.
- **G3.** Our own copy of New's files exists, and an install was made from it once.
- **G4.** Bug 3 below is fixed.

What this cannot show: 1 of 10 still allows a true rate of up to about 40 % [M, the usual 95 % bound; 26 % for 0 of 10]. It is a check that nothing is badly
wrong, on his songs. The proof that New is better is the fair test: 24 songs, no crash, none left out, guitar .803 to .857.

**A smaller install beyond that** means taking PyTorch out (3.2 of the friend's 5.2 GB). Four things need it: ADTOF, Demucs, allin1, the lyrics
aligner. Not v0.7. It starts, if ever, with the drummer choosing New's drums.

## 2. If New's files vanish

**Today, on the live pages** [M, 2026-12-26 UTC]

| | where | state | licence there |
|---|---|---|---|
| the program | github.com/dvar0/autochart, ced7d2a | our pin is its newest commit; the zip answers 200 | AGPL-3.0 or later |
| guitar and bass models | huggingface.co/Dvaro/fretformer-3 | our pin is its newest; public, no login; 3,312 downloads | fretformer-3-model-license-1.0 |
| beats, stems, features | huggingface.co/Dvaro/autochart-audio | the same; 2,374 downloads | the same text, byte for byte |
| the old models | huggingface.co/Dvaro/autochart-models | our pin | CC BY-NC-SA 4.0 |

One person holds all of them, on two sites, and New's model pages are 24 days old.

**What would happen** [R]. An installed songcharter goes on working, and an update keeps files that pass their check. A new install, a repair
or a new PC gets no guitar and no bass: today it falls back to the old engine (the same person's files), after the removal to nothing. The weekly canary
(Mondays) would tell us, but GitHub switches such a schedule off after 60 days without activity in the repository [M, its live page].

**What a copy needs**
- **Size:** 36 model files, 998 MB, the largest 179 MB; the program, 716 files, 16 MB [M]. New's drums model is not on our list yet.
- **Licence text** (section numbers are the model licence's): copying is allowed for non-commercial use (2, 3). With every copy go the licence, its
  NOTICE and the `licenses/` folder, six files (4c), and "Built with Autochart" with its link is shown (4a; we do). Changed models carry the same
  licence (5). The program's zip is its own source, with its LICENSE.
- **The risk:** section 8 says the stem model (Melsplit) was distilled from a model "whose original license is unknown". That is the likeliest
  reason for a takedown, and a public copy moves it to the owner. If the files vanish for that reason, ours must not go up.
- **Where** [M, live pages]: a GitHub release takes files under 2 GiB, with no limit on total size or bandwidth. Hugging Face gives a free account 100 GB private,
  and public space "best-effort". The project's rule forbids committing weights; a release's file is no commit, but it is public.

**The smallest protection, in this order**
1. **Now:** a private copy of the 36 files, both licence folders and the program's zip, in two places (a private repository on the model site, and
   the owner's disk), checked against the app's own lists. S, 1.02 GB of transfer.
2. **Ready, not switched on:** the addresses are already lists in runtime.py ("one more line here"). Write down the steps: make it public, add the lines,
   release. A private copy cannot serve the friend's installer.
3. **The owner decides** whether a public copy stands beside the originals from the start. I would not: it helps only new installs, there are few,
   and it takes on section 8's risk for good.

Other files with one host: ADTOF's weights, htdemucs, allin1, the lyrics model (1.26 GB). Copy the first three in the same go; they have
been up for years, so less urgent [G].

## 3. Deferred items: the bugs a player can hit

**The count** (my sorting, `sort112.py` beside this file)

| | items |
|---|---|
| done or overtaken | 12 |
| only the old engine | 24 |
| only the old beat grid | 5 |
| a player can hit it today | 26 |
| never tried on real hardware | 15 |
| tools, tests, documents, research | 26 |
| the owner's | 4 |

**Ranked by how often times how bad.** Each was checked in today's code; the numbers are the item's place in the list, from 0.

| | bug | where in the code | fix |
|---|---|---|---|
| 1 | **Notes where the instrument is silent, and nothing says so** (110). 54 guitar notes in a minute of drums; 114 of f01's | pipeline.py:1715 switches the trim off for New, and assemble.py:2343 and the preview then drop the warning; the count stays in report.json | the notes theme's. A rule needs new songs, never the 24 |
| 2 | **Crash and ride mixed up** (75, 89): of the humans' crashes .273 stay crashes. Every drum chart | adtof.py:13: one class for all cymbals, then a rule | the drums theme's |
| 3 | **A damaged file of New: every song fails and the advice is wrong** (106, 108) | `_whole` asks only "not empty"; of onnxruntime only package.json is looked at; `_failure` then says to choose the old engine. The install line would mend it | after a failure compare the sizes with the app's lists, then say to paste the line. About 30 lines |
| 4 | **An update that changes one small package wants about 13 GB free** (99), else it refuses | install.sh `cache_key` and `same_packages`: another key, so nothing in place counts | count what stays, ask for the lane's packages twice at most. About 30 lines |
| 5 | **The disk fills** (34, 92): work of the last 24 hours is never cleared (up to 0.8 GB a song), `replaced/` never at all (about 20 MB each) | cache.py:79 and 292; nothing in cache.py knows `replaced/` | clear by size within the day too, but the last songs. `replaced/`: the owner's word, as he may want them back |
| 6 | **The first song with lyrics seems stuck** (8, 29): 1.26 GB, about 7 minutes at 25 Mbit/s, with only "lyrics" on the page | lyrics.py:169 prints to the log; estimate.py:55: "not counted" | send its lines to the page. About 40 lines |
| 7 | **Wrong artist from the file name** (42): "3 Doors Down - Song" gives "Doors Down", "30 Seconds - Title" gives "Seconds", "01 - Title" gives the artist "01" [M, run]. Files without tags only | pipeline.py:225-226, 743 | a number is a track number only with a leading zero, a dot or a separator. About 10 lines |
| 8 | **"internal error" when the disk is read-only or failing** (100) | server.py: `_receive` and `_keep` handle a full disk only | the sentence that Chart it already has |
| 9 | **Look throws away a form that is being filled** (96) | app.js:1995 `state.uploads = []` | ask first when something was typed |
| 10 | **A corrected title is not used when songs are dropped together** (107) | app.js:805: each song takes its own tags | use the title kept for that file |

- 3 to 10 make one order: about 8 files, 250 lines and tests, no charting code. 3 and 4 come first, as the removal needs both.
- Not on the list, found on the way: when New finds no beat, the drums of that song are not charted either (`NoBeatFound` stops the chart). It
  happened on none of the 30 songs measured. After the removal, let the drums go on.
- Looked at and left: old charts listed twice in the game (101, only with a second name of his own), allin1 left out under 11 GB (94, not on a 16 GB PC),
  notes shortened under the sustain rule (104, measured: cannot tell).

## 4. Audit orders not built

| order | verdict | why |
|---|---|---|
| 5, the old guitar engine: speed, progress, repeats | **drop** | dead with New, whose progress is on the page |
| 12, bass | **drop** | New's bass is .894 against .721; the order's best was .874 on five other songs |
| 12, quiet drums and toms | **v0.7 if ADTOF stays** | hits at -10 dB .740 to .849 on 30-second excerpts [R]. Pointless if the drummer picks New's drums |
| 13, the grid, steps 1, 2, 3 and 5 | **drop** | they mend a grid only drums-only songs use. New's beats are the cheaper cure there: F1@30 .8426 to .9565 on five songs [R] |
| 13, step 4, writing 3/4 | **later** | still true with New: every song is written in 4/4. Needs two or three real 3/4 songs |

Of its questions to the owner, three are open: old commits reachable by their hash, song labels that can be guessed, hosting others' files (part 2).

**The old grid itself** can go once drums-only songs use New's beats, or New's drums. That needs a run of the beat finder alone, which nobody has tried.
About 1,300 lines more. Later, after the drummer's verdict.

## 5. How we work

**What caught what, for v0.6.0** [R; the counts are mine]

| gate | what it caught | keep? |
|---|---|---|
| one reviewer an order | about 75 findings in 17 orders, about half of them faults in the product: Try again replacing a good chart, a closed window leaving an install running, Replace taking out a chart it had not named | **yes, the best gate** |
| the reviewer breaking the code to test the tests | in nearly every order something untested, once after all 31 tests had passed with the rule switched off | **yes** |
| the builder planting faults | 14 to 57 an order, nearly all caught at once. The reviewer's found the holes | **no** |
| bars fixed before the numbers | our trim cost New's guitar .0048: found, then ended | **yes** |
| an advisor on the plan | nine points, eight taken, one in another way: among them the beats' source and the long songs | **yes, at the plan** |
| an advisor at the release | five minors, all in documents | no |
| the full review, four lenses | 0 major, 11 minors (3 of them missing tests); two more readers 5; reviews of the fixes 8 | **one reader instead** |
| a stranger following the sheet word for word | the hang on closing a window (9 of 12 closes), and two more | **yes, always** |
| CI | 12 red runs since Dec 23, none a fault in the app: tests, or CI's own steps. It is what lets orders be joined without fear | yes, but shorter |
| trying the public install | v0.1 to v0.5.0 could not be installed for weeks: a package had vanished from its host. Now the weekly canary | **yes** |
| golden charts | no fault; proof that the old engine's charts had not moved | yes, New's only |
| real players | crash and ride, uneven drums, which no number of ours showed | the point of it all |

**Waiting** [M, GitHub's run times since Dec 23]: 79 full runs, median 23 minutes, longest 46; 17 short ones, about 1 minute. The suite is the longest job (20 to 26 minutes),
the hooks 17 to 20. Main is no longer run twice. **Start of a session** [M]: PROGRESS.json 102 KB (deferred 41, milestones 35), PIPELINE.md 21, the project's rules 5.

**Five changes, for the start of v0.7**

| | change | cost | check |
|---|---|---|---|
| P1 | **PROGRESS holds only what is next.** Milestones go to docs/LOG.md, one line a landing (as sensorium does). Deferred: the 41 moot ones go, the ten above stay, the rest to docs/BACKLOG.md. PIPELINE.md to about 100 lines (sensorium's is 105) | S, documents only | a session's start reads at most 45 KB, from 128 |
| P2 | **Two agents an order: builder and reviewer.** The builder names the test for each change and plants nothing. The reviewer breaks up to ten things that matter, and checks the fixes himself. A skeptic only for a major finding that is disputed. The builder's last message is the report, at most 40 lines; a file only for a measurement | S, words in three role files | two agents an order; the reviewer still breaks tests |
| P3 | **A release gate of four people's work:** CI and golden charts, one reader over the joined changes, one stranger who follows the friend's guide on a clean account (update and way back), one real song through the page. The full review only if songs, charts or settings on disk change shape (the removal does: use it there) | S | at most 4 agents, from about 12 |
| P4 | **CI in four parallel parts:** suite in two, hooks in two. A branch is pushed when its order is done, not at each step | S to M: ci.yml and scope.py; runners are free for a public repository [M, live page] | median at most 15 minutes over the next 20 full runs |
| P5 | **Delete the finished experiments:** eval/m7, m8, spike, packaging/spike: 12,300 lines, 133 files [M], under a tag that keeps them. feel.py only mentions m8 in a comment | S | the suite is green, and eval/README names the tag |

Not taken over from sensorium: work by several builders in one checkout, and the look at every frame. Taken: the log, reports as messages, "three rounds, then the owner".

## Sources
- Live: the model site's API for three repositories, `git ls-remote` and the zips of the program, both licence files, GitHub's pages on releases,
  schedules and Actions' price, the model site's page on storage. The program's own web page and API answered 403 from here (this machine's proxy), so its issues were not read.
- `web/` holds the answers and `runs.tsv` (300 CI runs); `fn.py` the file-name test; `sort112.py` the sorting.
- Reports: v0.6.0-gate, f3-*, new-engine-*, queue, clone-hero, install-*, page-keeps, keep-earlier, spots, front-page; f3-inside/PLAN.md and DECISIONS.md;
  audit/ORDERS.md; m9/research/simplify.md. Its 35 minutes of CI and its second run on main are out of date.
