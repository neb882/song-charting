# Reports

Each merged order's full report, and the research reports DESIGN.md cites, kept so the evidence can be re-checked
later (`docs/PIPELINE.md`, the merge step). A report is copied here at its order's merge, after a scan for personal
details and lyrics.

Paths in a report that start with `/tmp/claude-0/…/scratchpad` or `/dev/shm` name the building session's own
scratch files: they were never in the repository and no longer exist. Commit hashes refer to the branch as it was
built; a merge commit on main names the result. On 2026-11-04 the history was rewritten to remove details of the
owner's and the friend's PCs, which changed every commit's hash: the hashes in these files were mapped to the new
ones then, but the CI runs they link still name the old ones.

| report | what |
|---|---|
| `golden-charts.md` | `eval/golden.py`: the baseline, determinism, a deliberate change caught, and the fixes after review |
| `M4-00-plan.md` | the M4 planning job: the native-Windows research, then the WSL2 re-plan and its sources |
| `M4-01-lanes.md` | the torch lanes and allin1's locked project, and the torchaudio decision |
| `M4-02-device.md` | `doctor`, the device checks and the memory sampler; the golden run that moved no chart |
| `M4-03-install.md` | the WSL install line, the shortcut and the uninstall, and the review fixes |
| `M4-04-ui-server.md` | `songcharter ui`, `chart --events` and cancel; the review's six fixes and the LAN fallback closed |
| `M4-05-ci.md` | CI end to end in Ubuntu 26.04: the install killed and resumed, doctor, a chart, the page and a cancel, offline, both uninstalls; the review's fixes and the figures |
| `M4-05a-ci-skeleton.md` | the CI workflow and its hook runners |
| `M4-06-ui-results.md` | the Done screen, the install into Clone Hero's Songs folder, diagnostics and the lyrics box; the review's fixes |
| `M4-07-release.md` | the friend's guide, NOTICE.txt with each licence checked at its source, the release build and its CI check; the review's fixes |
| `M4-10-lyrics.md` | lyrics from pasted text: five aligners measured on the references (timings only), the build, and the review's fixes |
| `M4-11-art.md` | album art from the song's cover and a given background image, re-encoded with no metadata; the review and its fixes |
| `rc-advisor.md` | the advisor's review of the v0.1 release candidate as a whole, from the friend's side, and the three skeptics' reproductions |
| `rc-fixes.md` | the release candidate's fixes (the guide's timings, the guitar's GPU-failure message, doctor's problems on the page, M4-08's release-first order and checks) and their review |
| `v0.3.0-gate.md` | the release gate for v0.3.0: the golden charts and stress set against v0.2.0 and on the final candidate, the full review and its fixes (M6-10), the advisor; the owner's GPU check and decisions left |
| `v0.2.0-gate.md` | the release gate for v0.2.0: the full review, the golden charts and the stress check on the candidate, the test song, the advisor; the owner's checks and decisions left |
| `release-gate.md` | the release gate for v0.1: the full review, the golden charts and the test song; the GPU smoke test on the owner's 5070; the gate's fixes and their second review |
| `charting-conventions.md` | how 5-fret charts are supposed to be made (tempo maps, notes, chords, HOPOs, sustains, star power, solos, lyrics, the song folder), with sources, and songcharter's gaps (M5) |
| `M5-01-fast-grid.md` | the grid's tempo octave doubled on dense songs, no chord of notes distinct in time, the 20 ms floors; the four decisions and the review |
| `M5-02-long-songs.md` | a guitar take cut short by the engine's token budget continued and stitched; the watchdog's headroom after the skeptic |
| `M5-03-solos.md` | solo caps in measures, seconds and share from the human charts; the densest window and the trim |
| `M5-04-lyrics-warning.md` | the lyrics' unsure warning on the share of weak words, calibrated on 14 runs (numbers only) |
| `M5-05-gpu-retry.md` | a failed CUDA take retried on the CPU, classified from the driver's FAILED line after the skeptic |
| `M5-06-names.md` | "Artist - Title" from the file name; folder names cut at a word |
| `M5-07-updates.md` | the page's update notice with a Copy button, and the update path in CI |
| `M5-08-install-polish.md` | the install's quiet lines and download names |
| `M5-09-stress-eval.md` | the stress set (generic ids, the owner's list kept outside), `eval/stress.py` and the feel measures, the baseline |
| `M5-10-doubled-lyrics.md` | the lyrics on a doubled grid snap to its 8ths (numbers only) |
| `M5-11-octave-by-density.md` | the octave by note density alone, a fourth stress song, the new four-song baseline |
| `M5-12-gate-fixes.md` | v0.2.0's release gate fixes: the version and build.sh's check, the work folder by key, a person's background, the old server; the docs and privacy fixes and `eval/privacy_check.py`; both reviews |
| `M5-13-advisor-fixes.md` | the gate advisor's two findings: an older chart of ours for the same song is the one an install replaces; no update under a running songcharter |
| `M6-01-fast-star-power-solos.md` | star power counted at most at 160 BPM on fast songs, from 34 human parts; solo caps kept; the review |
| `M6-02-doubled-bass-triplets.md` | the bass on a doubled grid snaps to its 8ths only, no triplet slots (troop's and pm2's bass F1@50 up); the review |
| `M6-03-fast-downbeats.md` | the bar phase from allin1's downbeats (troop, pm2 and Kimochi Warui right, the others unchanged); a split vote keeps a sure kick; the review and its fixes |
| `M6-04-fast-run-chords.md` | a guitar chord inside a fast run (both neighbours under 120 ms) becomes its top note, from 18 human charts; the review and its two test fixes |
| `M6-05-doubled-tempo-changes.md` | a doubled grid whose straight line misses a tempo change starts from allin1's beats doubled (pm2's beat F1 0.598 -> 0.987); its lower levels' bar phase; the review and its fixes |
| `M6-06-halving.md` | a first grid at twice allin1's beats, under the fold's floor, halved and rebuilt from them (the shred song at 77 BPM: beat F1 0.644 -> 0.985, downbeats 0.989, every F1@50 up); the quantizer's shared midpoint; the review and its fixes |
| `M6-07-build-ref.md` | build_ref reads every package: the MIDI strip walked byte by byte (Phase Shift sysex events mido refused), the chart by exact name; the 20-song set's 50 charts built (songs as s01-s13); the review and its fixes |
| `M6-08-tempo-hang.md` | a tempo estimate always ends (a build stuck for an hour on the owner's PC: a negative period's octave fold); v0.2.1 |
| `M6-10-gate-fixes.md` | v0.3.0's gate fixes: the full review's 12 minors (tests, allin1's model auto = fold 0 on every device, docs); the review |
| `M6-09-listen.md` | a chart you can hear: `songcharter listen` and the Done screen's Listen box (tones per lane and pad over the song); the review's five minors and their fixes |
| `set20-v03.md` | the 20-song set's 13 new songs on v0.3's code (songs as s01-s13): F1@50 against the primary and the humans' ceiling, the beat grid, what to do next |
| `feel.md` | how a chart should feel to play: nine parts, each with a measure, revised after the advisor (M5) |
| `m5-plan-review.md` | the advisor's review of the M5 plan and the three skeptics' verdicts |
| `m7-plan-review.md` | the advisor's review of the M7 plan (the video review's findings measured first) and how each finding was applied |
| `m7-video-review-check.md` | a second model's check of the owner's video reviews and the orchestrator's verdicts: corrections, the halved grid's tempo shape |
| `m7-ui-review.md` | a second model's review of the web UI: twelve improvements, the quick wins for v0.4 |
| `M7-01-measure.md` | M7-01: the video reviews' questions measured against the human charts of 23 songs (HOPO modes, taps, sustains, repeats, silent stems, the bass, solos, drumless stretches, drums, the take margin) |
| `M7-09-measure.md` | M7-09's measurement: three ways to build a halved grid and three guards; candidate b and the ratio warning chosen |
| `M7-02-taps-solos.md` | M7-02 and M7-06: taps only in fast runs (the rest keep their natural state), four solos; the review, the skeptic's wider fix |
| `M7-09-halved-line.md` | M7-09: a halved grid keeps a straight line when the evidence prefers it, and a warning where it runs at the first grid's tempo; the review |
| `M7-10-ui.md` | M7-10: the web UI's quick wins (the result above the fold, Install first, a time estimate, the wake lock, the update box), the review |
| `v040-review-fixes.md` | v0.4.0's gate: the full review's minor findings fixed (the halved line's end tested, the upload's length from the container's line, the estimate's evidence, DESIGN's `start=` row) and the advisor's "not answering" text |
| `M8-01-gpu-takes.md` | M8-01: GPU takes of the 23 measured songs on the owner's installed app (`eval/gpu.sh takes refs\|stress\|set20`, `results`), a results zip with no audio or names and its guard; the review and the privacy re-check |
| `v0.4.0-gate.md` | v0.4.0's release gate: the golden, stress and 20-song compares, the full review and its fixes, the advisor's report, the owner's PC check and decisions |
| `M8-03-measure-cpu.md` | M8-03: allin1's memory against the song's length, freeing the parent's arrays (clears) and allin1 in chunks (misses); the bass's pitch gate and slow star power (both miss) |
| `M8-05-allin1-memory.md` | M8-05: allin1 on a long song: the fallback in plain words, a memory kill named, the arrays freed, the skip before the kill; the review |
| `M8-04-ui-pass.md` | The UI pass after v0.4.0 (the song by name, flags to their pages and to Listen, the Songs folder's guess, Best or Quick, the time left after the first take, the not-answering heading) and the queue's design note |
| `M8-10-queue.md` | The queue: several songs charted one after another with one form, the list kept across a restart, paused after two failures or on a full disk, the routes by job id ("Your charts" its own order) |
| `M8-12-stems-out.md` | The stems saved as FLAC beside the song folder (an option) and Clone Hero's multitrack audio (guitar, bass and drums in their own files, on by default; one file as an option); the Ogg serial fixed |
| `M8-13-your-charts.md` | "Your charts": every chart in the library with Install, Open, Download the stems and Look while its work folder is cached; nothing deleted from the page |
| `M8-14-feedback.md` | the friend's feedback (a 1-5 rating and marked bad spots, kept per chart and sent in the diagnostics zip) and "Chart it differently" (the next seed as version 2, 3, ... beside the first); two reviews' fixes |
| `M8-chords.md` | whether the takes' agreement predicts a human chord (it does; the rule failed its bar narrowly; most phantom chords are ones all four takes agree on): not built |
| `M8-11-measure.md` | the thin spike's 16 GPU takes of sooth scored: no engine setting (hotter sampling, density 5 or 6) lifts the fast runs (refuted at +0.10; raw upper bound about +0.06); the pipeline caps the 1-s peak at 11; an advisor's reading |
| `M8-ceiling.md` | the quantizer's ceiling on fast runs (0.837 song mean, so the GPU's 0.659 recall is 0.79 of it), and the scorer's drift on alternative charts (a lag line: M9) |
| `M8-consistency.md` | repeated sections across spliced takes: different-take pairs lose -0.045 [-0.087, -0.011] in consistency; the evidence for the 1-take default |
| `M8-02-measure-gpu.md` | The owner's 96 GPU takes measured against the human charts: the GPU changes none of the CPU's answers; M8-06 and M8-07 closed, the 4-take default kept, M8-11's thinning spike opened (the fast runs' recall 0.659) |
| `M8-11-thin-app.md` | The thin spike on the installed app (`eval/gpu.sh thin-spike --app`): the app's tools, takes kept only as the run would make them, a zip of charts and summaries guarded against paths and user names; the owner's steps |
| `v050-review-fixes.md` | v0.5.0's review fixes: the full review's 15 minors, the owner's 1-take default (Best chart an option), report.json's record of takes and fallbacks, the advisors' fixes |
| `v050-gate-fixes.md` | v0.5.0's gate: an earlier chart's Look shows none of a later chart's record; the advisor's five fixes (a rating stays with its chart, one "Chart it differently" at a time, the notes around a marked spot in the zip, the record's threads and stages, a rating not saved said plainly) and their review's two |
| `v0.5.0-gate.md` | v0.5.0's release gate: the golden, stress and 20-song compares, the full review and its fixes, the screens, the advisor's report and what was done, the checks on the owner's PC |
| `gate-broken-only.md` | After v0.5.1: the final check refuses only a chart that is broken (six kinds of style note warn), an empty level or part is left out and said; the review's four minors |
| `keep-earlier.md` | After v0.5.1: charting a song again never destroys the chart that was there (report.json's `files`, replaced/, the put-back after a cancel, a crash or a killed songcharter); two reviews and their fixes |
| `shuffle-swing.md` | After v0.5.1: a shuffle's offset is read at the 1/12-note level, so its swung 8ths keep their triplet slots; a light swing and straight parts left as they were; the review's fixes |
| `allin1-memory.md` | After v0.5.1: the allin1 runner's own beat decoder (the library's result to the last bit, 40 to 46 % of the memory), the stems scaled in place; the review's fixes |
| `install-downloads.md` | After v0.5.1: the install's own downloads go on after a cut line, try a second host and say when a file is gone for good; the weekly install canary; the review's fixes |
| `install-repair.md` | After v0.5.1: an install closed at any moment is whole after the next paste, runs one at a time and keeps a log; uninstall leaves the charts and their earlier versions; the review's fixes |
| `scorer-checks.md` | After v0.5.1: score.py against hand-worked answers and 56 planted faults: disco flips, nearest partners, the constant offset, a metronome beside every F1, fast runs in two numbers; golden diff's WORSE; CI's clip against its own answer |
| `new-engine-fair-test.md` | After v0.5.1: autochart's Fretformer 3 against v0.5.0 on 24 songs newer than its weights, by rules fixed first; the three checks made on the verdict |
| `page-keeps.md` | After v0.5.1: the page keeps the song, form or text a person is at while others finish, takes any drop, and follows a lost chart again; two reviews in a real browser and their fixes |
| `queue.md` | After v0.5.1: a night's list outlives a bad file, a killed chart, a second start and a paused window; "Try again" on a song that did not finish; the review's fixes |
| `clone-hero.md` | After v0.5.1: Install goes to the Songs folder the game reads, knows what is there already, asks before a chart changed by hand goes, and can keep both; no maker's folders in a shared song; the review's fixes |
| `pair-maker.md` | After v0.5.1: `tools/pair.py` makes two charts of one song into two folders that differ only in the notes of one part, for a blind test, with the key kept apart; what can still tell them apart |
| `f3-seam.md` | After v0.5.1, new engine 1: assemble can take an engine's beats as the grid and keep its notes to the tick; six songs, 8,627 notes in, 62 lost in silence, none added or moved |
| `f3-engine.md` | After v0.5.1, new engine 2: the module that runs Fretformer 3; 12 of 12 charts byte-identical to the fair test's runner; what the real engine taught; the review's fixes |
| `f3-install.md` | After v0.5.1, new engine 3: the install puts the new engine beside the old, and ends well without it; the lists, NOTICE's proposal, the review's fixes |
| `f3-pipeline.md` | After v0.5.1, new engine 4: `songcharter chart --engine fretformer3` makes guitar and bass with it, on its beats; the app against the engine's own files, memory and time, the golden charts of both engines, the review's fixes |
| `f3-page.md` | After v0.5.1, new engine 5: the page asks who charts the guitar and bass, shows the new engine's progress and time left, keeps a song's two charts apart, and shows the credit; the review's fixes |
| `f3-proof.md` | After v0.5.1, new engine 6: is the app's guitar and bass what the fair test measured? 24 songs: every note is the engine's; our trim by the guitar stem costs guitar 0.005, so it goes; notes over a silent stem stay |
| `f3-trim.md` | After v0.5.1, new engine 6b: its guitar and bass keep their notes over a silent stem; a rule for a silent song would take 0 of 201,861 onsets, so it is not built; what it costs on f01 and kimochi_warui |
| `new-engine-sustains.md` | The shortest-sustain rule on the new engine's parts, 24 songs: cannot tell, so the rule stays |
| `new-engine-takes.md` | Four takes of the new engine voted into one chart, 24 songs: +0.009 against a bar of +0.010, cannot tell, so not built |
| `spots.md` | After v0.5.1: a marked spot names its instrument and sends that instrument's notes; the page remembers the last choices; the review's fixes |
| `front-page.md` | After v0.5.1: the README, CHANGES.md and the update box's "What's new", a release archive of 95 files, CI in 14 to 18 minutes and about one for docs alone; the review's fixes |
| `M8-video-review2.md` | The owner's second video review (pm2's v0.4.0 GPU chart): its claims checked; solos' remainder, HOPO chords and the GPU intro's taps measured |
| `M8-video-review3.md` | The owner's third video review (his full v0.4.0 GPU chart of sooth): solos merged, the tail's tempo and the outro trim measured (none clears) |
| `M8-compare-autochart-eu.md` | AutoChart.eu against songcharter on take_me_out (the owner's MP3), and a half-beat grid slip on that master |
| `M8-lanes-drums.md` | Held chord shapes and the drums' pads and regularity on the 23 songs (v0.4.0 CPU charts): shapes as mobile as the humans', the crash charted as ride or hi-hat, no regularity rule |
| `M8-spike-contour.md` | M8's spike: pitch trackers on the guitar stem against the humans' fret direction in fast runs (none clears); the GPU charts differ from the CPU charts M7 measured |
| `M8-spike-takescore.md` | M8's spike: window scores for the take splice from the guitar stem's evidence (none clears; a per-window oracle shows +0.042 of headroom) |
| `pipeline-review.md` | an advisor's review of how work is run (2026-11-04), finding by finding, with what was done |
| `takes-experiment.md`, `takes-experiment-verifier.md` | spliced guitar takes against one take, and the verifier's corrections (which win where they differ) |
| `strumming-research.json` | the pick-noise detector for sparse guitar stretches, and why no fill was built |
| `v0.6.0-gate.md` | the release gate for v0.6.0, the first version that charts guitar and bass with the new engine: the golden charts by both engines, the full review and its fixes, two songs charted through the page, the advisor; what was not run, and what is left for the owner |
