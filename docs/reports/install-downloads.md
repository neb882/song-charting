# Order 9, part A: downloads that outlast a bad line and a lost host

Branch `install-downloads`, base f1b5934. Last commit 47245f5, pushed; CI green on it: https://github.com/neb882/song-charting/actions/runs/51526438378

## What changed

| point of the order | change | test |
|---|---|---|
| 1 several addresses, one hash | `runtime.fetch(urls, ...)`: tried in order, the same size, hash and `check` for each; the lists are `NODE_URLS`, `AUTOCHART_URLS`, `MODELS_URLS`, `PROVIDER_URLS`, `UV_URLS` (install.sh), `adtof.Weights.others`. A new address is one more line. Two addresses today: the CUDA provider (api.nuget.org, www.nuget.org), uv (github.com, releases.astral.sh) | `test_runtime.py`: a first address that is gone and a second that works; a wrong file ... never installed. `test_install.py`: the next address is asked when the first is gone, down or wrong. `test_engines_adtof.py`: any of their addresses |
| dropping line | `download_part` gives up after 4 tries in a row that each bring under 100 KB, not after 4 tries in all; it writes what arrives at once, so a cut loses nothing | a line that drops every few MB ... in one go; a line that brings nothing new ends after four tries |
| 2 words | `Gone` (401, 403, 404, 410, 451 at every address, or a wrong file after a second, clean download): "this version of songcharter can no longer be installed, because a file it needs was removed or changed by its publisher. Look for a newer version at <releases page>", with no "Run the same command again". Timeouts, cuts, 408, 429 and 5xx keep the old words | gone from every address ends at once; a failure that may pass keeps the words; the last line says whether to run it again; a model the hub no longer has; a wrong file from the hub; in test_install.py the same for curl and wget, and that both scripts have the same words |
| 3 CUDA provider | the 212 MB NuGet package through `fetch`, pinned (size, SHA-256), the two libraries out of it with zipfile through .part files, each checked, the package deleted; kept in `runtime/cuda-provider`, hard-linked into node_modules; an install that has them only in node_modules (0.5.1 and older) keeps them without a download | the CUDA provider comes through fetch and outlives npm ci; an install that has the provider in node_modules keeps it; two tests against the lock and the installed onnxruntime-node's own install metadata |
| 4 install.sh | up to 8 tries at each address on `curl -C -`, the .part kept, a connection under 1,000 bytes/s for 60 s ended, a stop at once on a 4xx; the same with wget where curl is missing | 16.7 MB over a line cut every 3 MB (curl, wget); a stalled connection ends; gone stops at once; a server that is down keeps the old words |
| 5 allin1's folds | gone (or not on the PC while offline or checking): a warning in the closing summary, runtime.json and doctor.json, not a failure; a dropped line still fails the step, since pasting again helps | folds that are gone are a warning and the install goes on; a fold that is not here falls back in plain words |
| 6 canary | lanes cpu and cu132; room made on the disk; cu132 checks install.done, the provider's two files and that torch is a CUDA build; HEAD request for the lyrics weights; an issue from a red scheduled run | `tests/test_canary.py`: the workflow's own shell steps with stand-ins for docker, curl and gh |

New CI hook `packaging/ci/linux.d/35-downloads.sh`: onnxruntime-node from npm against our pins; the real NuGet package
through `step_provider` on the cu132 lane, npm ci again, and the libraries linked back with downloads forbidden;
install.sh's `download` with ubuntu:26.04's own curl over a line cut every 3 MB, and a file that is gone.
Docs: DESIGN.md 4.3, the guide, a pointer in M4-03-install.md.

## Where the order did not fit the evidence

- **The engine's archive (6.8 MB) still cannot be finished over a line that drops every 3 MB.** GitHub's archive host
  ignores Range, so each try starts from zero. A copy of our own that resumes would fix it. (This said "every other file
  resumes": false for the hub's files until the review fixes below.)
- **Second addresses run by the publisher exist only for uv and the CUDA provider.** The engine, Fretformer 2,
  htdemucs_6s, allin1's folds, ADTOF's and the lyrics weights have one source each. If one goes, the install ends with
  the new words. A copy is the owner's decision.
- 451 (a legal takedown, GitHub's for one) was added to the order's four codes; no file was seen answering it.

## Decisions to look at

- Another 4xx (say 400) stops at once but keeps the old words.
- 403 can also come from a company network or a VPN; the person then reads that the version cannot be installed. The
  order lists 403, so it stays.
- The canary is also red when the install ended well but an address was gone or allin1 was left out. Without that, point
  5 would have turned today's red into a silent green.
- The issue is matched by its title and by its author, the Actions bot, so nobody else's issue is added to.
- The fold warning appears only when fold 0 is lost, the one charts use. Without it the grid checks also lose allin1's
  beats.

## Planted faults: 40, all caught

Each was put into a copy of the branch and the one test file named was run.
- `fetch` (test_runtime.py): every try counted; no second clean download; 404 as any 4xx; 503 as gone; first address
  only; the second address's file unchecked; Gone although one address failed in passing; the old last line after Gone;
  a corrupt engine zip not downloaded again.
- Provider (test_runtime.py): not kept before npm ci; kept in node_modules alone; package not deleted; libraries
  unchecked; linking refused offline; another version than the lock's; another path than the installed package's.
- Folds and hub (test_runtime.py): gone fails the install; no warning kept; a passing failure taken for gone; the
  error's cause not looked at; a wrong file not downloaded again.
- Engines (test_engines_sections.py, test_engines_adtof.py): the engine's own words for a missing fold; the other
  addresses unused.
- install.sh (test_install.py): no resume; no end to a stalled connection; 404 tried again; 503 as gone; a wrong file
  taken; one address only; other words than runtime.py's; wget's exit 6 (a 401) not looked at.
- Canary (test_canary.py): cu132 left out; a run by hand reports; always a new issue; anybody's issue taken; any exit
  status passes; cpu's exit 1 passes; install.done not looked at; a gone address not seen; contents: write.

Two real faults were found on the way and fixed: linking the libraries back was refused under SONGCHARTER_OFFLINE=1 (by
the hook's script, run here), and the canary's first check of the install's exit status let 2 and 3 pass (by its test).

## Not run, not measured, open

- **The canary itself has not run.** Starting it by hand is more than a push to this branch. Its shell was tested with
  stand-ins; its cu132 leg (disk, 90 minutes, docker's `~friend`), GitHub's scheduler and a real issue were not.
- A whole install on a GPU lane, or on a PC with a card, was not run; the hook runs the provider's step alone.
- Real 404s of real publishers, and a real bad line, were only imitated by a local server.
- npm's and uv's own downloads still say to run the command again when a package is gone (outside the allowed files or
  part B's).
- `packaging/NOTICE.txt` said the provider comes by onnxruntime-node's own installer. It is not in the order's files; put
  right when the branch was merged.
- A model file damaged on the PC's own disk is part B's.
- GitHub turns scheduled workflows off after 60 days without activity in a public repository; nothing here prevents it.
- test_lyrics.py was run here for its download test only (a golden run was using the machine); the suite on CI has it all.
- The branch's base holds two merges (shuffle-swing, allin1-memory) that origin/main did not have when it was pushed.

## Checks

- CI on 47245f5: the suite 1684 passed, 6 skipped; all 9 Linux hooks passed, among them 30-install (170 s: a real cpu
  install, killed and run again, the clip charted, a reinstall with no download), 35-downloads (32 s: 212 MB from NuGet
  once, the libraries back after npm ci with downloads forbidden; 10 MB in 4 tries over a line cut every 3 MB) and
  50-e2e (483 s); the Windows job passed.
- Here (`python -m pytest FILE`): test_runtime.py and test_canary.py 66 passed; test_install.py and test_updates.py 82
  passed; test_launch.py, test_device.py, test_diagnostics.py and test_ci.py 105 passed, 21 skipped (test_ci.py's
  need PowerShell).
- test_engines_sections.py and test_engines_adtof.py passed here before the first commit (2 skipped: no allin1 Python
  set).
- `git merge-tree` with origin/main (212103b): no conflicts; the merged tree was not tested.
- scan_added.py against origin/main: 2112 added lines, 0 found. A first scan, before the push, found 8 (six were
  the home path of the canary's stand-in user); all were reworded.

## Review fixes

Two commits on top of 47245f5: 17225e1 (runtime.py, its tests, DESIGN 4.3) and c743d5c (tests of install.sh and the
canary). All six findings were right; none needed a decision.

| finding | change | test |
|---|---|---|
| dl-1 htdemucs_6s never came over a line cut every 3 MB | `runtime.hub_settings`: for the install's hub downloads the client works without hf_xet and writes 64 KiB at a time, not 10 MiB, and gets its own settings back afterwards. DESIGN 4.3 and this report no longer say that every other file resumes | `test_the_hubs_files_come_over_a_line_that_drops_every_few_mb` (the real client, 12 MB, answered as a file in the hub's Xet store, cut every 3 MB and every 0.3 MB) |
| dl-2 a cut or a refusing proxy ended as a bug, with a traceback | `httpx2.HTTPError` is a failed step: exit 2, "Run the same command again" | `test_a_hub_download_that_fails_says_to_run_it_again` (a cut GET through the real client and `main`; the proxy's error is raised by a stand-in) |
| dl-3 a longer file over a bad line was asked for ever | `download_part` stops reading just past the pinned size and leaves the file to `fetch`'s check: wrong twice, next address, Gone | `test_a_longer_file_over_a_line_that_drops_past_the_pinned_size_ends` |
| dl-4 two guards of install.sh untested | tests only | `test_a_wrong_file_already_there_is_replaced_and_the_right_one_kept`, `test_a_refusal_that_says_nothing_of_the_file_stops_at_once_with_the_words_to_try_again` (curl, wget) |
| dl-5 the canary's checks untested | tests only: the two Python steps run as written, over stand-ins | `test_the_graphics_cards_libraries_step`, `test_the_lyrics_model_step`, `test_an_install_sh_that_is_not_the_releases_is_never_run` |
| dl-6 a wrong file from the hub stayed for the next run | it is deleted before the second download, not after | `test_a_wrong_file_from_the_hub_is_downloaded_once_more` |

One more fault, found while fixing dl-3: a file of another size was refused with words that the canary's last step does
not look for, so an address that changed its file's size went unseen when a second address had the right one. The words
now hold "not the pinned", and `test_an_install_that_went_on_without_a_file_is_red` has that case.

**Measured on the real hub** (one run, through a local proxy that ends each connection after 3 MB): the whole
pipeline-models step, htdemucs_6s and allin1's eight folds, in one go: 37 s, 24 connections, 22 of them cut. ADTOF's
weights were left out. The failure before the fix is the reviewer's measurement; it was not repeated here on the real hub.

**Planted faults: 16, all caught.** hf_xet left on; 10 MiB at a time; 1 MiB at a time; the step without the settings; the
settings not put back; httpx2's errors not caught; a longer file not stopped; stopped but asked again; the size words
without "pinned"; any file at the destination taken; a 400 as gone; the libraries unchecked; torch unchecked; the lyrics
size unchecked; install.sh's hash unchecked; the wrong file deleted only after the second download. Two were missed at
first (the settings not put back; a longer file not stopped, when the line ends in an error): the tests were made
stricter, and both are now caught.

**Open**
- When the hub's client gives up (6 tries in a row that bring nothing), the next paste begins that file at zero: the
  client keeps no part between runs.
- The canary still has not run. The reviewer asks to start it once by hand before relying on it: that is more than a push
  to this branch, so it is the orchestrator's.
- A chart's own hub downloads (a separation or section model that the install did not fetch) keep the client's settings.

**Checks.** test_runtime.py 52 passed, 1 skipped (onnxruntime-node's own metadata: CI's 35-downloads runs it).
test_canary.py 26 passed. test_install.py: all passed but one, which found another build's test server on songcharter's port
on this shared machine; run again alone it passed. scan_added.py against origin/main: 1563 added lines, 0 found.

**CI on c743d5c: green** (https://github.com/neb882/song-charting/actions/runs/51540386773): the suite 1700 passed, 6
skipped; all 9 Linux hooks passed, among them 30-install (109 s, a real cpu install) and 35-downloads (18 s); the Windows
job passed.
