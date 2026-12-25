# songcharter design document

*Version 2, 2026-11-02, revised the same day after two checkers' reviews (fidelity and feasibility). Version 1 was the design lead's synthesis of nine research reports. This version applies three later inputs: a critic's review of v1; a comparison of three existing auto-charters (autochart, chartgen, STRUM) on six human-charted songs and on the test song; and a whole-song ADTOF vs STRUM drum test. It also reads the code being written tonight and the checks its builders ran on it. Where the critique and v1 disagree, the critique wins unless newer evidence says otherwise. A choice that no source decides is tagged [decision]. Nobody has listened to any output or played any chart. Nothing has run on Windows or on an RTX 4070.*

*Updated later the same day to match the code that landed on `main` at commit e0e4b7e, after a review of the first
build (six reviewers, two verifiers per finding, fixers per file). The changes are listed at the end of §11. Nobody
has played the first chart yet.*

*Updated again on 2026-11-02 after the Goal 2 engines (drums, bass, sections; each built on a branch, reviewed and
fixed) were merged into `main` and the pipeline (`songcharter chart`, M3) was written and run end to end on the test
song and on Take Me Out. The engines' own measurements are tagged [here, drums engine run], [here, bass engine run]
and [here, sections engine run]; the end-to-end runs [here, pipeline run]. The changes are listed at the end of §11.*

*Updated on 2026-11-03 after a review of the integrated pipeline (errors and exit codes, devices, caches, memory
records, test coverage); the fixes are listed at the end of §11.*

*Updated again on 2026-11-03 for the pipeline's defaults (branch `pipeline-defaults`): Expert only, solos on the
sections named Solo (or by name), guitar takes by device, the preview, the work folder in the per-user cache (§9 Q30)
and the clip at the end of the audio; with three research results: the takes experiment and the strumming detector
(§2.7) and the solo evaluation (§2.10). Listed at the end of §11, with the fixes after that branch's review.*

*Updated on 2026-11-03 for the golden charts (branch `golden`, `eval/golden.py`, §3.6): the reference set built
before and after a change, every part's track hash compared.*

*Updated on 2026-12-25 for 0.6.0: Fretformer 3 charts guitar and bass when nobody chooses. §1, the stage overview and
§4.5 say so; the detail is in §2.7, "The new engine".*

**Evidence tags:**
- **[here]**: measured by this project in the Linux dev container (4 CPUs, no GPU).
- **[here, 5070]**: measured on the owner's RTX 5070 under WSL2 (`eval/gpu.sh`).
- **[doc]**: taken from documentation, a paper, a model card or a leaderboard.
- **[est.]**: an estimate.
- **[untested]**: nobody has tried it.
- **[inference]**: reasoned from measurements, not measured itself.
- **[decision]**: a choice made in this document on judgement; no source decides it.
- **[code]**: read from this repository on 2026-11-02: at about 03:30 from branch `first-chart` at commit 6094e49 plus
  uncommitted work; statements updated after the first-chart review read `main` at commit e0e4b7e (§2.0); those
  about the engines and the pipeline read `main` after the engine merge and the pipeline commit.

**Evidence documents.** Each measurement is attributed to the document that made it. Apart from the comparison (`eval/REPORT.md`), these documents were written outside the repository on 2026-11-02 and are not committed. A script named without a repo path belongs to them.

| name | what it is |
|---|---|
| v1 | design v1 and its nine research reports (format, existing tools, auto-tools, timing, separation, transcription, conventions, evaluation, packaging) |
| critique | a review of v1: 12 errors (E1–E12) and 16 gaps (G1–G16), several of them re-measured (`ff_step_bench.py`, `reduce_sim.py`, `lagcheck.py`, `pyin_time.py`) |
| comparison | `eval/REPORT.md` in this repo: autochart, chartgen and STRUM, run on the 5070 and scored with `eval/scorer/score.py` against six human charts. Four audits come with it: test-song guitar, test-song drums and bass, reference-set claims, practicality. |
| ADTOF test | ADTOF and STRUM drums on whole reference songs, scored with `eval/scorer/score.py` (`run_adtof_refs.py`, `fuse.py`) |
| build checks | checks run tonight by the job writing the modules, on work-in-progress code, not reviewed: **beatgrid run** (`beatgrid` on the test song's drum stem and on four Harmonix references' original drum stems: `final_run.txt`, `refs_check_*.json`); **importer check** (`importers` against scan-chart on the three test-song folders: `importers_check/report.json`); **quantizer check** (`quantize` on the test-song outputs over a rigid 142.0009 BPM grid and over a grid made from the guitar audit's local drum beats moved 16 ms early: `quantize_check/run1.txt`, `result.json`). They are not among the brief's inputs. |
| review | the first-chart review of the test-song build: six reviewers, two verifiers per finding, fixers per file |
| takes | four autochart Expert takes of the test song (GPU take; CPU seeds 101, 202, 303), spliced for the v1 chart |
| engine runs | the Goal 2 engines' builders' measurements on the five references and the test song, with the shared seeded htdemucs_6s stems, scored with `eval/scorer/score.py`, and the reviews of each engine (**drums engine run**, **bass engine run**, **sections engine run**) |
| pipeline run | `songcharter chart` end to end in the dev container (CPU, 2 torch threads): the test song's MP3 and Take Me Out's `input.wav`, timed per stage with the peak RSS sampled; scored against the v1 chart and the human chart |
| takes experiment | four autochart Expert takes (seed 20260609 and 101, 202, 303, made on the 5070) of each of the six references, built through assemble one by one and spliced, scored with `score.py` against the human charts; a verifier re-checked it and corrected two points (§2.7) |
| strumming research | a detector of under-charted strumming from the guitar stem's pick noise, scored on the six references with leave-one-song-out tuning; a verifier reproduced it and corrected it (§2.7) |
| solo evaluation | every solo rule (off, labels, stems, the stem test on every section, their union and intersection) through `starpower.place_solos` on pipeline-shaped builds of the six references and the test song, on fold-0, ensemble and librosa sections, against the human solos and the two the friend confirmed (§2.10) |
| defaults review | the review of branch `pipeline-defaults` (options, cache, tests, docs), each finding reproduced by a verifier: among them a real autochart take traced with strace, a prune that fails partway with NTFS's name order imitated, and two real runs racing a prune |
| pipeline-defaults runs | `songcharter chart` with branch `pipeline-defaults`'s defaults in the dev container: Take Me Out and the test song on copies of their warm work folders, two 35-s cuts of Take Me Out (one with the work folder in the cache), and the clip's before-and-after on the excerpt that failed (§5, M3) |
| golden runs | `python -m eval.golden` in the dev container (CPU, 2 threads): the baseline of `main` at 77b2afd on the seven songs, two warm runs of it, a deliberate one-line change to the bass Hard reduction on a scratch branch, and `main` and that change built at the same time (§3.6) |

---

## 1. Bottom line

songcharter is a free, local tool. A song file goes in (MP3 or anything ffmpeg reads). A Clone Hero song folder comes out (`notes.chart`, `song.ini`, `song.ogg`), checked by scan-chart 8.0.3. The folder has lead guitar, bass and pro drums, plus star power, drum activation lanes, sections and solos: on Expert alone by default, as the friend asked after v1 (he plays Guitar on Expert), and on all four difficulties when asked (`--levels all`). There are two goals:

| | Goal 1: the test song, for the friend, soon | Goal 2: the any-song tool |
|---|---|---|
| What | A good chart of Car Seat Headrest, "Beast Monster Thing (Love Isn't Love Enough)", the streaming master (the MP3 container reports 412.395 s; the gapless decode is 412.363 s) | `songcharter`: any song file in, a song folder out, on the friend's Windows PC with an RTX 4070, used by a non-technical person |
| Gate first | Ask which instrument(s) the friend plays and whether they will play from the same MP3 (§9 Q1, Q5). The v1 chart was built for all three instruments before the answer, so the answer now decides which of M1a's rows are judged first (§5). Answered after v1: Guitar, on Expert; v1.1 is Expert only, with solos on the two he confirmed (§9 Q1). | — |
| Route | **Merge build** for the friend's instrument(s): import autochart's guitar and STRUM's drums and bass (both already ran on the 5070), re-time them onto our own beat grid, add our own tiers, star power, sustains and sections, pass the gate (§2.13), then a playtest. | **Option B, provisionally:** the best component per stage plus our own scaffolding. The guitar engine route and the licence shape wait on the owner (§9). |
| Why this order | The comparison put the autochart app plus a Moonscraper pass (A′) first for guitar, and STRUM's chart with one global shift first for drums and bass; it allowed the merge only as a time-boxed step if that quick route failed the playtest (comparison §1, §7.1, §7.4). This version reverses that order [decision]. Reasons: A′ needs our star power, sustain trimming, a fix for the two half-tempo stretches and lower tiers anyway, and the importers (exact against scan-chart [here, importer check]) and the quantizer now exist (§2.0). | — |
| New model runs | For guitar: done for the v1 chart, three CPU seeds beside the GPU take, spliced per section (§2.7). None for drums or bass. | All stages |
| Fallback | The comparison's quick routes: the autochart app plus a Moonscraper pass (guitar); STRUM's chart with one global shift (drums, bass) | — |

**One architecture for both goals.** Every note source returns a `TimedSong` (`songcharter/timed.py`) in seconds of the single gapless decode. Only the quantizer turns times into ticks of our `TempoMap`, so no note is ever timed by another tool's tempo map. Imported charts plug in this way today (`songcharter/importers.py` [code]); our Fretformer driver, rules, ADTOF and STRUM onsets are designed to [untested]. Confidence: high.

**The Goal 2 pipeline:**
1. Decode the file once with ffmpeg (gapless). On Windows, always use the bundled ffmpeg.
2. Separate stems with Demucs `htdemucs_6s`, in one pass that every stage shares, with its random shift seeded (§2). BS-RoFormer SW is not in this version.
3. Build the beat grid. Beat This! `final0`, plus a level fold and v1's DP decoder, proposes beats. `songcharter.beatgrid` refines them on drum-stem onsets (bass or guitar onsets when there are no drums) and picks free or click mode; on this path both need code changes (§2.3). The downbeat/meter Viterbi sets the bar lines (§2.4). Then `plan_lead_in` → `TempoMap.from_beats`.
4. Chart the instruments:
   - **drums:** ADTOF onsets and kicks with a new lane mapper (provisional [decision]); STRUM is the lane benchmark and is never shipped (§2.9);
   - **bass:** since 0.6.0 Fretformer 3 (§2.7, The new engine); before it, and with the engine from 0.5, our rule engine; STRUM onsets re-laned by pYIN are scored as a benchmark only (§2.8);
   - **lead guitar:** since 0.6.0 Fretformer 3, by route B1; before it Fretformer 2 Expert through our own onnxruntime driver (B2), through autochart's engine behind a process boundary (B1), or by building on autochart (D): **B1, decided** by the owner (§9 Q3).
5. Quantize every source onto our grid. Derive the lower tiers with our nested reducer. Add activation lanes, star power, solos, sections and difficulty ratings. Gate the result with the sync check, scan-chart, a self-check and Encore's rules.

**As built** (`songcharter chart <file> --out <dir>`: `pipeline.py` [code]): steps 1, 2, 4 and 5, and one of two engines
for guitar and bass together.
- **Fretformer 3** (`--engine fretformer3`, the page's "New"), autochart's newer engine, charts them when nobody chooses,
  since 0.6.0: one take, on the processor. The beats it finds are the grid of every part, so step 3 and our bass rules
  do not run (§2.7, The new engine; §2.3, step 8).
- **The engine from 0.5** (`--engine fretformer2`, the page's "The one from 0.5") stays beside it for one more release:
  autochart's Fretformer 2 for the guitar (1 take by default on every device, 4 spliced takes for the page's "Best
  chart", §2.7) and our rules for the bass (§2.8). With it, and when the drums are charted alone, step 3 is as Goal 1
  builds it (`beatgrid` on the drum stem with the guitar stem second, no Beat This start; assemble).

The drums are ADTOF's with drummap2's lanes, the sections allin1's or librosa's, with either. Each engine's output is
cached in the song's work folder in the per-user cache (`%LOCALAPPDATA%\songcharter\work`, pruned to 5 GB; §2); then assemble builds and gates the folder (Expert only
by default, solos on the sections named Solo), and a preview of it (an overview and a page a minute, PNG) goes into
the work folder (§2.0). With the engine from 0.5 it ran end to end on the test song's MP3 in 12.7 min on the dev
container's CPU and passed the gate (§5, M3) [here, pipeline run].

**Expected quality.** The guitar and bass rows are the engine from 0.5's and our rules'. On 24 songs newer than its
weights the new engine's charts scored Expert F1@50 .8565 on guitar against .8026, and .8937 on bass (9 songs) against
.7210 (docs/reports/f3-proof.md, the second reading).

| part | best measured so far | caveat |
|---|---|---|
| tempo | On the guitar audit's yardstick (the test song's 800 local drum beats, rising-edge picker), p95 \|dev\|: rigid 142.0009 BPM line 47.9 ms, STRUM's line 34.7 ms, `beatgrid` free 50.7 ms with a median of −16.6 ms, inside the human −14 to −18 ms [here, guitar audit; here, beatgrid run]. On four Harmonix references `beatgrid` (no Beat This start) puts 1.00 / 0.986 / 1.00 / 0.26 of its beats within 70 ms of a human beat (All the Small Things, Take Me Out, Creep, Lucretia) [here, beatgrid run; Take Me Out after the local tempo periods of §2.3: here, review]. | Not yet scored with `score.py`'s beat F1. Its kick-on-1 bar phase was wrong on 2 of the 4 references (both flagged uncertain). v1's prototype figure (median 5.9 / p95 8.3 ms) is a residual of matched onsets in v1's convention and is not comparable (§2.3). autochart's beat F1 on the six references averages 0.87, Lucretia 0.29 [here, 5070]. |
| lead guitar | autochart Expert F1@50 0.86; it wins 6 of 6 songs [here, 5070] | On the two Car Seat Headrest community charts it scores 0.81 and 0.78, against 0.86 and 0.77 for an 8th-note grid laid on the human tempo map. Its edge there is lane direction (0.72 vs a trivial 0.62; 0.58 vs 0.39), and its κ is only 0.37–0.39. Our own driver (Engine A) has never been scored. Through our pipeline (B1, 1 CPU take, our grid and quantizer) Take Me Out scores 0.909, against autochart's own GPU chart at 0.880 [here, pipeline run; one song]. |
| drums | ADTOF on whole songs: F1@50 0.967 (pad-blind), kick F1 0.986 (5-song mean) [here, ADTOF test]; the built engine after our quantizer 0.962, kick 0.980 [here, drums engine run] | After offset removal the onset gap to STRUM is about 0.005, not the 0.04 its lateness costs: STRUM's CPU charts of 3 songs go from 0.938 to 0.956 through our quantizer, against ADTOF's 0.961 there, and STRUM's kicks are ahead (0.988 against 0.977) [here, drums engine run]. Exact lane agreement 0.586, against STRUM's 0.687. No lane mapper on ADTOF reaches STRUM yet. |
| bass | our rule engine after our quantizer: F1@50 0.80, lane direction 0.78 vs a trivial 0.54, lane-direction κ 0.61 (5-song means) [here, bass engine run] | Like for like (STRUM through the same quantizer, the 3 songs with a STRUM folder here): ours 0.80 vs STRUM 0.75, κ 0.69 vs 0.29. STRUM leads on All the Small Things (0.90 vs 0.74), where we over-chart: precision 0.60, 1.59× the human density (Creep 1.72×). STRUM's folders as scored, late and on its own grid: 0.59. Quantizer merges write chords (Expert share up to 0.074). Kimochi Warui is in v1's development excerpts; the four Harmonix songs are not. |
| lower tiers | nested by construction (`reduce.py` [code]) | How human they feel is unmeasured. v1's Hard rule kept 97–100 % of Expert [here, critique]; this version thins Hard (§2.11). |

So expect a playable, in-sync, complete chart that still needs a polish pass in Moonscraper: guitar frets and chords first, then drum hand lanes and bass lanes.

**Run time, 7-minute song, one guitar take by the engine from 0.5** (estimates are sums of the per-stage figures in §2;
the new engine's time: §4.5, Two engines for guitar and bass):

| PC | guitar route | estimate | basis |
|---|---|---|---|
| RTX 4070 | B2 (our driver on the CPU execution provider) | about 3–7 min [est.]; target ≤ 8 min | decoding 107–204 s per take on 3 threads [here, critique]; 6s on GPU 10–20 s [est., untested]; ADTOF 13–30 s, pYIN 20–50 s [here]; sections about 1–2 min (all-in-one-infer fold 0, CPU, 2 threads) [here, sections engine run] or seconds on a GPU (the ensemble's figure [doc]; CUDA runs fold 0 since M6-10) |
| RTX 4070 | B1 (autochart's engine) | about 5–7 min [est.] | its Expert job took 228.8 s on the 5070, its own htdemucs_6s pass included, so separation runs twice [here, 5070]; plus our other stages as above |
| CPU-only desktop | B2 only | about 5–10 min [est.] | the same stages on the CPU: 6s 143 s for the test song on 3 threads [here, ADTOF test]; Beat This 34–45 s on 2 threads [here, v1] |
| CPU-only desktop | B1 | over 10 min [est.] | autochart's Expert job alone took 426 s on the dev CPU [here] |
| dev container (4 shared vCPUs, 2 torch threads), measured | B1, 1 take | **12.7 min** for the 6:52 test song; 6.8 min for the 4:01 Take Me Out | `songcharter chart` end to end: decode 4 s, separation 169 s, drums 20 s, bass 21 s, sections 119 s, guitar 404 s (autochart's own separation included), build and gate 23 s; a re-run with every cache warm 41 s [here, pipeline run]. Peak RSS: §5, M3. |

- Each extra take adds about 1.5–3 min (B2) [est., critique] or one more autochart transcription (B1): the three
  extra takes of CUDA's default 4 added 5.75 min a song on the 5070 (3.41× the guitar stage) [here, takes
  experiment], and one more on the dev CPU took 217 s for the test song [here, pipeline run] (§2.7).
- Beat This on the 4070 and packaging (ogg encode, decode-back, scan-chart) are [untested].
- A GPU barely speeds up Fretformer decoding (§2.7). STRUM takes tens of minutes on a CPU [here], one reason it is never shipped (§2.9).

**Licence (not legal advice).** The Fretformer 2 weights are CC BY-NC-SA 4.0; Fretformer 3's own licence and its beat model's are non-commercial too (§4.2). The ADTOF weights are CC BY-NC-SA 4.0 by inheritance from the upstream ADTOF repository; the host of the `.pth` states no licence. The htdemucs_6s weights are treated as non-commercial. So the shipped tool is free and non-commercial in practice. No fully open route exists today: even a rules-only route needs stems, and no separator with a permissive weight licence was found (§4.2).

---

## 2. Pipeline, stage by stage

```
input file ──ffmpeg (bundled), gapless──► mix: 44.1 kHz stereo float32
 ├─ separation: htdemucs_6s, one shared pass, random shift seeded ─► stems, cached as float32
 │        (cache key: mix sha256, model sha256, shifts, overlap, seed, code version); median-lag gate (≤ 2 samples)
 ├─ Beat This final0 ─► fold to [85,185) BPM + v1's DP ─► beatgrid: refine on drum onsets (else bass/guitar)
 │        ─► free / click (+ free islands) ─► downbeat Viterbi ✕ kick-phase flag
 │        ─► plan_lead_in ─► TempoMap.from_beats(tolerance=0.003)
 ├─ sections: allin1 fed our stems (fold 0 on any device) or librosa ─► bar-snapped, numbered names; its beats
 │            and downbeats feed the grid's octave and bar phase (M6)
 ├─ note sources, each returning a TimedSong in seconds of the unpadded decode:
 │     drums:  ADTOF (BD/SD/TT from stem, HH/CY from mix) ─► lane mapper ─► collision resolution
 │     bass:   HFC onsets + pYIN rank frets              (STRUM onsets + pYIN re-lane: benchmark only)
 │     guitar: Fretformer 2 Expert, 1 seeded take, tokens cached               (engine route open)
 │     Goal 1: imported autochart (guitar) and STRUM (drums, bass) charts
 ├─ quantizer: remove each source's offset ─► 1/16 + 1/12 slots ─► HOPO intent ─► minimum spacing
 ├─ clip every level to song.ogg's end ─► drum activation lanes ─► star power and solos (Expert) ─► reducer (H/M/E, nested; star power and solos kept non-empty; only when asked) ─► diff_* ratings
 ├─ notes.chart + song.ini + song.ogg ─► verify_sync ─► scan-chart ─► self-check ─► Encore rules ─► folder / zip / install
 └─ preview of the built folder (overview and pages, PNG) ─► the work folder's preview/
```

**Cross-cutting rules:**
- **One timeline.** Every analysis reads the single gapless decode. Never pass the MP3 path to a separator or a tool.
- **Two clocks, named.** `TimedSong` seconds are on the unpadded decode. `TempoMap` ticks are on the padded timeline (`LeadIn.pad_seconds` of silence in front; `plan_lead_in`). Input seconds + `lead.pad_seconds` = map seconds. Convert to ticks only through the quantizer or one shared helper; this covers sections, solos, star power, activation lanes and `preview_start_time` as well as notes (`quantize.py` already follows it [code]).
- **One boundary.** Sources hand over seconds (`TimedSong`), and only the quantizer writes ticks. A source that is already on our grid (Engine A, §2.7) still goes through it, with its exact ticks kept.
- **Stem cache.** Stems are cached as float32 (WAV or NPY) under `%LOCALAPPDATA%\songcharter\cache\<key>`, not as FLAC: the decode exceeds full scale (critique E12; §2.1). The key is (mix sha256, model sha256, shifts, overlap, seed, code version); a key of the mix alone would reuse stale stems after a model or parameter change. As built, the stems sit in the song's work folder (below), in `stems\<separation key>`.
- **Work folder** (§9 Q30, decided; `cache.py` [code]). Every cache of a song (the decode, the stems, each engine's
  folder, the assemble config, `pipeline.json` and the preview) sits in one work folder in the per-user cache:
  - **Where:** `<cache>\work\<name>-<key>`, `<cache>` being `%LOCALAPPDATA%\songcharter` on Windows and
    `$XDG_CACHE_HOME/songcharter` or `~/.cache/songcharter` elsewhere; `$SONGCHARTER_CACHE` moves the work folders
    (not the weights, which stay in `<cache>\models`, §4.2). Never beside the output: with `--out` in Clone Hero's
    Songs folder, Clone Hero would list autochart's takes, whole song folders, as songs [inference].
  - **Keying:** `<key>` is the first 16 hex characters of the song file's SHA-256, so the same file reuses its caches
    whatever the output; `<name>` is the file's stem made safe for Windows (ASCII-folded where it can be, no reserved
    characters or device names, at most 40 UTF-16 units), for a person to tell the folders apart.
  - **Found by the key** (M5-12) [code: `cache.work_folder`, `by_key`]: when no folder has today's name, the
    existing `work\<other name>-<key>` whose marker holds that key is the song's (the most recently used of
    several; a folder without our marker, with another key in it, or a link is not). v0.1 cut a stem over 40 units
    inside a word where M5-06 goes back to a space (§2.13, Names), so without this a v0.1 song's first chart after
    the update made its caches again under the new name (the separation, the sections and the guitar takes, about 15
    minutes of CUDA takes for a 7-minute song on the friend's GPU [the release review's estimate]) and left the old
    folder until pruning. A renamed copy of the same file finds the same folder too (before M5-12 it got its own).
    The page's upload names do not matter: the lookup is by key. CI's `75-update.sh` charts its clip under a
    made-up long name with v0.1.0, then with the new version, and checks that v0.1.0's folder answers from its
    caches.
  - **autochart's scratch folder** (its engine cache and jobs) is `<cache>\ac\<first 8 hex of the key>`, apart:
    the files its own layout leaves reach 188 characters below it on Windows, so inside the work folder its deepest
    file would be 319 characters with `C:\Users\<20 characters>\AppData\Local` and a 40-character name, past
    Windows' 259; here it is 256, with 3 to spare, and the work folder's deepest (a take's report) 182 [code:
    `tests/test_cache.py`]. The new engine keeps its own cache there under `f3\<8 hex>-cpu3`, whose deepest file is at
    258. autochart writes each of those files through a staging file beside it,
    `.<name>.tmp-<pid>-<uuid>` (`fileSafety.cjs` `writeVerifiedAtomic`), 47 characters longer plus the pid's digits:
    235 below the scratch folder in a real take (the mel tables', pid 6477) [here, defaults review: a traced take],
    241 with a 10-digit pid, so 309 with that profile and 290 even with `C:\Users\X`, past 259 on every profile.
    Only Node writes them, and Node's `fs` takes Windows paths in their `\\?\` form [doc; untested on Windows]; a
    run killed while one is written leaves it behind, so pruning deletes with that form too (`cache.long_path`)
    [untested on Windows].
  - **Pruning,** after each run that finishes: the least recently used work folders go, each with its scratch folder,
    until the rest total at most 5 GB (10⁹ bytes; `$SONGCHARTER_CACHE_GB`). Only folders with our marker
    (`songcharter-work.json`, written when a run starts) count; never the run's own, one used in the last 24 hours,
    or one a `--work` run has used (then it is the person's, and stays so). A folder that goes is first moved whole
    into `<cache>\trash` in one rename (its scratch folder before it) and only then deleted there, so no run meets a
    folder half deleted: a run trusts the caches it finds, and a work folder deleted in name order up to a stem in
    use left a stems `info.json` beside missing stems, which failed every later chart of that song as a bug [here,
    defaults review]. Its marker is read again just before the move (a run may have started on that song since the
    scan) and once more after it, and a run that marked it in between gets it back. A folder that cannot be moved
    (on Windows a file in it in use, or a console in it [inference]) stays whole, with a warning, and the next run
    tries again; what cannot be deleted in the trash stays there, with a warning, and the next prune deletes it
    first. The trash is ours only with its `songcharter-trash.json` in it. Separation is safe on its own too: a
    stems folder whose `info.json` lists a stem that is missing or does not read is separated again (§2.2). Sizes:
    the test song (6:52) 1.19 GB, Take Me Out (4:01) 696 MB, a 35-s excerpt 101 MB [here, pipeline-defaults runs],
    so 5 GB holds four to seven songs [inference].
  - `--work DIR` puts the work folder anywhere, with autochart's scratch inside it, as before.
- **Determinism.** Reproducible: the same input with the same recorded configuration (seeds, device, engine versions, fallbacks; recorded in report.json's `pipeline` field) gives a byte-identical notes.chart on that machine. A seed the user asks for is configuration (`--seed N`, the page's "Chart it differently": §2.7, "The seed as configuration"). Nothing depends on the wall clock; the default seed (0) gives the seeds every version before M8-14 gave, so two CPU runs with the engine from 0.5 give a byte-identical `notes.chart`. The new engine, the default for guitar and bass, is an exception: its output repeats byte for byte in one boot of a machine and need not after a restart (§3.6), so a song charted again after one can get other notes, unless its kept output is still in the cache.
  - Demucs's default `shifts=1` draws a random time shift from Python's global `random` (demucs 4.1.0: `apply.py` line 245, `api.py` line 59); the ADTOF test called `apply_model(..., shifts=1)` [here]. So two fresh separations differ unless `random` (and torch) is seeded right before each separation, or `shifts=0` is used. Record the choice in `doctor.json`. M1 is safe only because it reuses cached stems.
  - The chosen guitar take's tokens and seed are cached with the stems and in the polish workspace, and re-runs reuse them unless the user asks to regenerate. Determinism is promised only on the same machine and device: one flipped token changes the whole rest of a take (critique G6).
  - Not yet shown on CUDA: the golden charts run 1 CPU take, and the GPU smoke test's rerun reused its cached takes, so two cold charts of 4 CUDA takes have never been compared. M4-08's A18 charts the test song twice from cold on the 5070 and compares the two `notes.chart` files; this line then says what it found (the advisor on the release candidate, finding 5).
- **GPU memory.** Free GPU memory between stages. Log peak VRAM per stage in `doctor.json` and in the UI. Tell the user about any CPU fallback (critique G15).
- **Silence.** A part loses its onsets before its stem first plays and after it last plays (`assemble.active_span`,
  §2.8) [code]. Onsets in a silence inside the song are only reported: the critique's "no notes inside silences longer
  than about 4 s" (G9) is untested and open (§9, Q23). The new engine's parts lose nothing to a silent stem (§2.8).
- **Absent parts.** A part whose stem never shows activity is omitted, together with its `diff_*` key (critique G3; `ini.py` already writes keys only for charted instruments [code]). Thresholds come from the stress set (§5, M5) [untested]. As built, the pipeline leaves out a part whose engine finds no note, with a warning; a part with a few notes in a silent stem is still charted [code].

### 2.0 Code status [code]

| module | state on `main` (2026-11-02): at commit e0e4b7e after the first-chart review; `separate.py`, the engines and `pipeline.py` as merged since |
|---|---|
| `audio.py` | `decode`, `encode_ogg`, `measure_offset`, `verify_sync`. `ffmpeg_exe()` tries `$FFMPEG`, then PATH, then the imageio-ffmpeg wheel (lines 27–36). An ffmpeg failure is an `InputError` (decode) or a `ToolError` (encode) that quotes ffmpeg's last line. |
| `errors.py` | `SongcharterError`, an error the user can act on, in two kinds: `InputError` (also a `ValueError`: a bad input, config or option, a chart that does not parse, an output folder with foreign files, a song with nothing to chart or no drum evidence for the grid) and `ToolError` (also a `RuntimeError`: a missing or failing component, a weight file off its pinned SHA-256, autochart failing or timing out, song.ogg out of sync). The command line exits 2 for these and for an `OSError`; any other exception, numpy's and torch's own `ValueError` and `RuntimeError` included, is a bug (exit 3). |
| `tempo.py` | `TempoMap.from_beats` (default tolerance 0.002; writes only x/4 time signatures), `plan_lead_in` (`LeadIn.first_beat` is the index of the first downbeat after the extrapolated lead-in). |
| `chart.py`, `ini.py`, `package.py` | The `.chart` and `song.ini` writers; `build_song_folder` (refuses a package whose sync is off by 1 sample or more); `zip_folder`. `ini.py` writes `diff_guitar`, `diff_guitar_coop`, `diff_bass`, `diff_rhythm`, `diff_drums`, `diff_keys` and `diff_drums_real`; it has no band key. |
| `timed.py` | The `TimedSong` contract; `TimedNote.hopo` carries the source's HOPO intent and `TimedNote.hopo_forced` whether the source forced it. `TimedSong.beats` is read by `quantize.odd_32nds`; the "for diagnostics only" note is gone. |
| `beatgrid.py` | The grid of §2.3: an internal Ellis-style DP tracker (`track_beats`, `TRACKER_MARGIN`) on local 20-s tempo periods (`local_periods`), a check for missed tempo changes (`stats["tempo_check"]`), an opt-in second stem for beats without drum evidence (`secondary=`, `onset_phase`) and a flag for uncertain downbeats (margin < 0.15). |
| `importers.py` | `read_chart`, `read_mid`, `read_song`, `read_ini_modifiers`, following scan-chart's rules (HOPO thresholds and forcing, sustain cut-off, cymbal and tom markers, phrase overlaps); `hopo_forced` marks the notes the source forced. The parser-equivalence check passed, as a scratchpad script rather than a repo test: autochart 4, chartgen 4 and STRUM 12 tracks; worst onset difference 2.9·10⁻¹¹ ms; 0 flag, lane or sustain mismatches; sections and solos equal; STRUM's beats start at 0.0697 s with `time_offset=0.0697` [here, importer check]. |
| `quantize.py` | Offset estimate per instrument; 1/16 plus 1/12 slots only, with a 1/32-grid source's odd 1/32s sent to the coarser slot (`odd_32nds`, §2.6); merge, separation and minimum spacing; per-difficulty chord limits; sustain rules (Easy floor 2 beats); HOPO policies (`source_hopo`, `forced_only`; §2.6 step 4); drums: one hit per pad per tick, a tom that collides with a cymbal moves to a free tom pad or is dropped; spans snapped and kept non-empty; taps kept. `QuantizeReport` counts the notes moved more than 25 ms (`moved_25ms`), information only. |
| `reduce.py` | Nested Hard/Medium/Easy for 5-fret and drums; minimum gaps from time floors (no Standard/Dense preset); a thinning ladder; a below-Expert HOPO rule; Easy sustain floor 1.25 beats (2 for bass); star-power and solo coverage; `check_reductions` (5-fret Hard ≥ 0.90 of Expert onsets is a warning, §2.13, style notes). |
| `starpower.py` | Star power, drum activation lanes (at section changes, in star-power gaps, then every 4 measures) and solos (on the "Solo" sections, or those of them a caller's test confirms, e.g. `stem_confirm`, or exactly the sections a person names; none unless asked), placed on Expert and fitted to every level (`fit_chart`); `check_phrases` (scan-chart's phrase checks, our rules, a `fillNoCrash` warning) (§2.10). |
| `sections.py` | allin1 segments, or an imported chart's sections, on measure starts: merged, split and named (§2.5). |
| `separate.py` | `separate`: one Demucs pass on the decoded array (htdemucs_6s by default, htdemucs_ft for M2), weights at a pinned Hugging Face revision with every file's SHA-256 checked, `random` and torch seeded right before the call; device auto takes CUDA only when a CUDA kernel runs (`cuda_works`: `is_available()` is also true on a GPU the torch build has no kernels for), else the CPU (reported); CUDA out of memory retried on the CPU (reported); a float32 WAV stem cache keyed by the samples and settings, a hit only when every stem its `info.json` lists is there and reads (§2.2). Optional dependency `songcharter[separate]`. |
| `engines/autochart.py` | Lead guitar with `--engine fretformer2`, the engine from 0.5, by route B1 (§2.7, decided in §9 Q3): our job driver `eval/tools/autochart/ac_headless.cjs` runs autochart's engine once per seed, Expert only, behind a process boundary (no AGPL code is imported). `generate(install, audio, out, seeds)` writes one song folder per take (`seed_<seed>/`), reused when its `take.json`, written after the run, matches: the input's SHA-256, the seed, the sampling settings, the difficulty and the install (`engine/manifest.json`'s engineVersion and a SHA-256 over the engine's manifest and catalog, the models' manifest, onnxruntime-node's `package.json` and the driver), so an updated engine, model set or driver runs every take again; the takes share one engine work folder, so takes after the first pay only for the transcription. `find_install` names whatever is missing (node, the engine, the models, onnxruntime-node). |
| `engines/fretformer3.py` | What charts guitar and bass when nobody chooses, since 0.6.0: Fretformer 3, autochart's newer engine (it can make drums too, which the pipeline does not ask for), behind the same process boundary (§2.7, The new engine): `generate(install, audio, out, parts, scratch=...)` gives a chart a part and one beat list; `ready(parts)` says whether the install has it whole. |
| `engines/adtof.py`, `engines/drumlanes.py` | The drums engine of §2.9 (Goal 2). `adtof.generate(mix, drums, out, settings)` runs ADTOF's Frame_RNN, our own PyTorch module and a separate component treated as BY-NC-SA, on the drum stem and on the mix. The weights come from xavriley/ADTOF-pytorch at commit 85c192e7, are checked against their SHA-256, are downloaded on first use to `models_dir()/adtof/` and are loaded with `weights_only=True`. drumlanes.py holds the fusion, the G3 hat gate, drummap2's lanes, the two-hands and shared-pad rules and the 2x kicks. The output is notes.chart (Expert only, 120 BPM at resolution 480), song.ini (pro_drums = True) and engine.json, cached by a key of the samples, the weights, the settings and the beat period used (beatgrid's tempo estimate of the mix unless `beat_s` is given, so a hit still estimates it: a few seconds). The activations are cached apart (`activations.npz`), so a change to the lane settings alone does not rerun the model. Optional dependency `songcharter[drums]`. |
| `engines/bass.py` | The bass rule engine of §2.8, which charts the bass with `--engine fretformer2` only: HFC onsets on the bass stem (delta 0.07), the leakage gate of §2.2 (stem within 30 dB of the mix from 50 ms before to 200 ms after the onset), `librosa.pyin` at 22.05 kHz (fmin 30, fmax 400, frame 2048, hop 220) in 30-s chunks, v1's `map_v2` lanes (identical to the prototype), sustains where the pitch track holds the note. `generate(mix, bass, out)` writes `notes.chart` (Expert bass on a constant 120 BPM map at resolution 480) and `engine.json`; the folder is reused when its key (samples, settings, rules and library versions) and chart match. Optional dependency `songcharter[bass]` (librosa). |
| `engines/sections.py`, `engines/allin1_runner.py` | `find_sections(mix, stems, out, settings)`: `out/segments.json` (allin1 format: what `sections.read_allin1` and assemble's `"sections"` read) and `out/engine.json` (backend, why, versions, timings, key), cached by a key of the samples the backend read and every setting; a hit rewrites engine.json's why and settings for the call that hit. `backend="auto"`: allin1 when a Python with it is configured (`$SONGCHARTER_ALLIN1_PYTHON`, or this one) and its probe and run succeed, else the librosa fallback, with the reason recorded. allin1 runs as `allin1_runner.py` in that Python under its own import rules (user site and PYTHONPATH count), all-in-one-infer first, else allin1 1.x, fed our stems folded to its four, as int16 on stdin: no second separation, no stem files. Fold 0 on every device (`AUTO_MODEL`; a model asked for wins, the 8-fold `harmonix-all` among them; M6-10: before it CUDA ran the ensemble). The probe runs a CUDA kernel; with device auto, a failed CUDA run is redone on the CPU with the same model. Checkpoints from `taejunkim/allinone` @379e5fd0, SHA-256 checked. The fallback's `beats=` drops times outside the audio. allin1 failing with librosa absent is a `ToolError` that names both. The runner reports its own peak RSS (VmHWM on Linux, PeakWorkingSetSize on Windows), kept in engine.json. Optional dependency `songcharter[sections]` (librosa). |
| `lyrics.py`, `engines/lyrics.py` | Lyrics (§2.15, M4-10), only with `--lyrics FILE` / `Options.lyrics`. `lyrics.py`: the text as Clone Hero reads it (lines as phrases, blank lines and [headings] as section gaps, hyphens as syllables written with `=`, the markup the game acts on left out and counted), `place` (syllables snapped as the notes are, phrases split at lines and at rests over 3.0 s), `events`, `read_events`, `shown_lines`. `engines/lyrics.py`: `align(text, vocals, out)`, CTC forced alignment with torchaudio's English 960 h large bundle on the vocal stem, a star before every line and at every section gap, weights pinned and hash-checked in `models_dir()/lyrics/`, `out/lyrics.json` the cache (the key and the times by syllable index, never the text); `Unavailable` when torch or torchaudio is missing or the weights cannot be had. assemble writes the events and the gate reads them back (`lyricsReadBack`) and has scan-chart find them (`noLyrics`). Optional dependency `songcharter[lyrics]` (torchaudio 2.11.1, in `app` and in every lane). |
| `art.py` | Album art and a background image (§2.16, M4-11): `prepare(song, album_art, background)` makes album.jpg (the given image, else the song file's embedded cover picture; centre-cropped to 512x512) and background.jpg (the given image, scaled down to fit 1920x1080), re-encoded with no metadata; a bad given image is an `InputError` before any audio work, an embedded picture that fails a warning. The pipeline writes them into the work folder's `art/`; assemble's config keys `album_art` and `background` copy them into the song folder. |
| `listen.py` | A chart you can hear (§2.17, M6-09): `render(folder, part, difficulty, tones_only)` makes one part and level of a built song folder into sound over the song (12 dB down) or alone, at the times `importers.read_song` gives; `write` makes an OGG Vorbis (bitexact) or a WAV beside a temporary file; `cached` is the Done screen's, one render per part and level in the work folder's `listen/`, by a hash of the folder's files. `songcharter listen` (cli.py) writes where `--out` says, never inside the song folder. Nothing that charts reads it. |
| `cache.py` | The per-user cache (§2, work folder; §9 Q30): `%LOCALAPPDATA%\songcharter` on Windows, `$XDG_CACHE_HOME/songcharter` or `~/.cache/songcharter` elsewhere (`user_cache`, shared with ADTOF's `models_dir()`, whose paths and `$SONGCHARTER_MODELS` are unchanged); `$SONGCHARTER_CACHE` moves the work folders only. A song's work folder is `<cache>/work/<name>-<key>`: the key is the first 16 hex characters of the song file's SHA-256, the name its stem made safe for Windows (ASCII-folded where it can be, no reserved characters or device names, no trailing dots or spaces, at most 40 UTF-16 units, cut at a word within 12 of them: §2.13, Names); with no folder of that name, the work folder whose marker holds the key is the song's (`by_key`, M5-12: a v0.1 folder of a long stem, a renamed copy). autochart's scratch folder is `<cache>/ac/<8 hex>`: the files its own layout leaves reach 188 characters below it on Windows, so inside the work folder its deepest file would be 319 characters with `C:\Users\<20 characters>\AppData\Local` and a 40-character name, and here it is 256 (the work folder's deepest, a take's report, 182); the new engine's cache folder there goes 2 deeper, 258; autochart's staging files beside them go past 259 on every profile (`DEEPEST["staging"]`: 309 with that profile), which only Node writes, and pruning deletes in Windows' `\\?\` form (`long_path`). After each run that finishes, the least recently used work folders (with our marker, `songcharter-work.json`, written when a run starts) go, with their scratch folders, until the rest fit 5 GB (`$SONGCHARTER_CACHE_GB`); never the run's own, one used in the last 24 hours or one a `--work` run used (pinned in its marker, which later default runs keep, with its scratch folder). Each goes whole into `<cache>/trash` in one rename, scratch folder first, its marker read again before and after the move (a run that marked it in between gets it back), and is deleted there; a folder that cannot be moved stays whole, and what cannot be deleted in the trash waits for the next prune, each with a warning; a `trash` folder without our `songcharter-trash.json` is left alone. |
| `pipeline.py` | M3's pipeline (§1, `songcharter chart`): one decode, written as a float32 WAV into the work folder (the song's folder in the per-user cache, pruned after each run, §2; or `--work`) (autochart's input and assemble's audio, rewritten only when the samples change); one seeded separation cached there; the drums, bass, sections and guitar engines, each in a folder of the work folder that is its cache (with the new engine, the default, one stage makes guitar and bass in place of two: §2.7); then an assemble config (`work/assemble.json`) and assemble's build and gate, writing Expert only unless `levels` asks for more (the friend's v1 feedback: only Expert is needed unless he asks), with solos by assemble's rule (`solos`: "labels" by default, every section named Solo, chosen on the solo evaluation of §2.10; "stems", "off" or a list of section names; only when the guitar is charted, and "stems" or names without the guitar are refused, as more than one take is). Guitar with the engine from 0.5: autochart's default seed, and for `takes` N ≥ 3 seeds 101, 202, … spliced by takes.py (a take that repeats another's notes is left out); `takes` None (the default) is 1 on every device since 2026-11-09 (4 on CUDA before; `guitar_takes`, §2.7), and 4 for the page's "Best chart" (`--takes 4`); several takes on CUDA run the first take alone first so that a transcriber autochart moved off CUDA by itself leaves that take alone (warned); `pipeline.json`'s `takes` says how many, whether by default, and why. A part whose engine finds no note is left out (§2, absent parts). After assemble, the preview (`preview.py`) of the folder it wrote, the song folder or its `.failed`, goes into `work/preview/` (overview.png, page_NN.png), judged against the work folder's six stems, when matplotlib and librosa import; their absence or a preview that fails is one warning and never changes the exit code (`--no-preview` turns it off), and so is a Ctrl+C during the preview or the pruning after it (the build is in place by then); `pipeline.json`'s `preview` holds its flags, and the CLI summary prints the overview's path, the work folder's size and autochart's scratch folder when the run made one. Metadata: the file's tags (ffmpeg's ffmetadata output, the container's, then the first audio stream's), the caller's values on top, with no artist tag "Artist - Title" from the file's name, and placeholders: "<name> - (Single)" for the album, "Unknown" for the rest (scan-chart counts its own "Unknown Artist" defaults as missing; §2.13, Names). A song under 10 s or silent is refused after the decode (§2.13). A missing component (ffmpeg, torch and demucs, librosa for bass, librosa for sections, allin1 or not, since it is allin1's fallback, autochart's install, CUDA asked for but absent or running no kernel in songcharter's torch) is named with its fix before any audio work, and so is an output folder (or its `.failed`) holding foreign files. Device auto is CUDA only when a CUDA kernel runs (`separate.cuda_works`), else the CPU for every model, with a warning. The sections engine is asked for auto when CUDA is asked for: allin1 runs in a Python of its own whose CUDA nothing checks up front, so it takes CUDA when that Python has it and the CPU (warned) when not. `work/pipeline.json` records each stage's wall time, cache use, device, fallback and the process's own peak RSS (not its children's: a child's `ru_maxrss` starts from its parent's peak when it was spawned), allin1's runner's own peak, and for a run that raised, the error and its traceback. The heavy stages are the methods of `Engines`, so tests stand in for them. |
| `takes.py` | `splice`: a part's Expert from several runs of its source, chosen per section by the takes' agreement (§2.7, Several takes); assemble's part key `takes`. |
| `assemble.py` | One JSON config to a gated song folder: decode, stem-lag check, grid with a second stem (§2.3), parts imported, offset-corrected and quantized, edges trimmed (§2.8), every taken level clipped 1 ms inside song.ogg's end (`clip_to_audio`, §2.13), sections, phrases, reductions, ratings (§2.12), `build_song_folder` into a staging folder, then the gate with scan-chart 8.0.3 itself (§2.13) and `report.json`. A build the gate fails goes to `<output>.failed`. `check_output` (the output folder and its `.failed` hold only what a build writes) also runs in the pipeline before any audio work. |
| `cli.py` | `songcharter chart <song file> --out DIR [--work DIR] [--instruments guitar,bass,drums] [--engine fretformer3\|fretformer2] [--levels expert\|all\|LIST] [--solos labels\|stems\|off\|"NAME,NAME"] [--takes N] [--device auto\|cpu\|cuda] [--threads N] [--no-preview] [--lyrics FILE] [--album-art FILE] [--background FILE] [--keep-earlier DIR] [--unheard LIST] [--title\|--artist\|--album\|--year\|--genre TEXT]` (pipeline.py; the work folder defaults to the song's folder in the per-user cache, `cache.py`, and `--work DIR` puts it anywhere, with autochart's scratch inside it as before) and `songcharter assemble <config.json> [--out DIR]`. Both: exit 0: the gate passed; 1: it failed (the build is in `<output>.failed`); 2: a bad config, input, option or tool (a missing component named with its fix), a failing component, or song.ogg out of sync (nothing written): an `errors.SongcharterError` or an `OSError`, one line; 3: any other exception, a bug (traceback printed, and kept in `pipeline.json` for `chart`); 130: interrupted before the build was in place (for `chart`, a Ctrl+C during the preview or the pruning after the build stops only that stage, with a warning, and the exit status is the gate's). `chart` prints a line on stderr when each stage starts and ends, with its wall time, and the build summary and stage times on stdout. |
| `ui/` (`server.py`, `jobs.py`, `static/`) | `songcharter ui` (M4-04, §4.5): a standard-library server on 127.0.0.1 with its guards (the Hosts 127.0.0.1 and localhost, `X-Songcharter: 1` and a same-origin `Origin` on every POST, uploads by name, size and type), a vanilla-JS page, and one job at a time: `songcharter chart --events` in a process group of its own, its events replayed over SSE, cancel killing the group. Under WSL it checks the page from Windows (`curl.exe`) and falls back only to WSL's NAT address (the default route's source, inside 172.16.0.0/12, never under mirrored or other networking modes); else it stops with exit 2. Stopping the server (SIGTERM, SIGHUP, the window closing) kills a running job. After the build (M4-06) the results, the zip and the install take a job as soon as its `result` event is out, while its process is still exiting (the release gate: the page asks for them the moment it reads that event). The header shows doctor.json with its memory, free disk and `.wslconfig` measured again (`device.refresh`), since the install writes it before WSL restarts with the memory it set; the free disk is measured again on every status (`device.refresh_disk`), and doctor's problems are listed above Details (the advisor on the release candidate, finding 6). An upload that meets a full disk answers 507 with what to do. |
| `proc.py` | `Tree`: a child in a session and process group of its own, killed whole (SIGTERM, then SIGKILL after 5 s, `KILL_TIMEOUT_S`, for any member left, waiting until the group is empty). |
| tests | 479 tests on branch `pipeline-defaults` (476 pass and 3 skip in its worktree: the allin1 test without `$SONGCHARTER_ALLIN1_PYTHON`, and test_package's two scan-chart tests, which look for `tools/scan-chart/node_modules` in the checkout itself and pass with it [here]); `tests/conftest.py` points `$SONGCHARTER_CACHE` at a temporary folder for the whole session, so no test writes to the real per-user cache. Before this branch (`main` at 7172d80), 428 tests: tempo 8, chart 5, package 6, beatgrid 26, importers 21, quantize 45, reduce 113, starpower 25, sections 16, separate 7, takes 11, assemble and the CLI 42, preview 22, the four engines (autochart 6, ADTOF 15, bass 14, sections 29) and the pipeline (17, with stand-ins for the heavy stages, which check the exact arrays they get, and the CLI end to end on a synthetic song); 427 pass and 1 skips without `$SONGCHARTER_ALLIN1_PYTHON` (it passes with it set). The branch adds 51: cache 38, pipeline 9, assemble 3, separate 1; the scan-chart tests skip when `tools/scan-chart`'s node_modules are absent [here]. A passing test's temporary folders are deleted at once (`tmp_path_retention_policy = "failed"`): `tests/test_pipeline.py` peaks at about 320 MB of them and leaves none, where it used to leave about 470 MB per run, three runs kept [here]. |

**Design and code, decided once.** Each difference is decided here; code changes are §5.6 tasks.

| topic | this design | code today | action |
|---|---|---|---|
| snap grid | 1/16 + 1/12 (§2.6) | same | none |
| tempo-level HOPO exception | kept (§2.6 step 4): on the rigid grid, 11 of the 28 flips the quantizer writes on autochart's Expert fall inside its two half-tempo stretches, which hold 106 of its notes [here, quantizer check] | not as designed: assemble's default `hopo: "forced"` keeps only the states the source forced (§2.6 step 4); `timed.py`'s docstring is fixed | open: add the beat-period rule, or keep `forced` in its place; M2's HOPO κ decides |
| chord limits | `quantize.py` applies the limits of whichever difficulty it receives; in the pipeline only Expert comes from a source, and the reducer builds the rest | same | none |
| drum collisions | the cymbal stays; the tom moves to a free tom pad (yellow first), else it is dropped and counted (§2.9) | same | report the dropped count (M1) |
| Hard threshold | a warning at 5-fret Hard ≥ 0.90 of Expert onsets (critique E3; an error until 2026-12: §2.13, style notes) | same | none |
| Easy sustain floor | 1.25 beats, 2 beats on bass (`reduce.py`) | `quantize.py` 2.0; `reduce.py` 1.25 / 2.0 | align `quantize.py` |
| HOPOs below Expert | `reduce.py`'s rule (§2.11 step 9) | same | none |
| lower-tier density | `reduce.py`'s time floors (§2.11 step 2) | same | none |
| +8 inside star power | dropped; the coverage step keeps phrases non-empty [decision] | absent | none |
| taps | only inside fast runs: 8+ onsets at 0.125 s or less (§2.6 step 4, M7-02) | same (`QuantizeRules.tap_run`; any other tap takes its natural state, no flip); `reduce.py` drops them below Expert | none |
| Engine A ticks | through the quantizer with an "already on our grid" flag (§2.7) | absent | add with Engine A (M2) |
| `diff_band` | written (§2.12) | not writable | add a band rating to `write_ini` and `build_song_folder` |
| `beat_grid(start=...)` | click/free tests on that path; low evidence returns the start beats flagged (§2.3) | free on the start beats; with `line_test` (the halving pass's, M7-09) the straight line through them unless they find `TRACKER_MARGIN` more evidence, then click or free by `FREE_SHARE` as on the first pass (`ntl`: click, §2.3 step 7); the doubling's start (M6-05) takes no line test and stays free; raises `InputError` (a `ValueError`) on low evidence | §2.3 step 6 |
| downbeats | the Viterbi decides (§2.4) | allin1's downbeats vote (`beatgrid.with_downbeats`, M6-03), else the kick phase | the Viterbi, with Goal 2 (§2.4) |

### Stage overview

| # | stage | Goal 1 | Goal 2 | confidence (G1 / G2) | would change it |
|---|---|---|---|---|---|
| 1 | Decode (§2.1) | one gapless decode is the only timeline; chart the friend's exact file | same; pin the bundled ffmpeg on Windows | high | a decoder disagreement on the friend's file |
| 2 | Separation (§2.2) | reuse the existing ft and 6s stems (lag 0) | htdemucs_6s, one shared pass, shift seeded; weights treated as non-commercial | high (default), medium (licence) | the owner opts into SW; the M2 stem comparison; a permissively licensed separator |
| 3 | Beat grid (§2.3) | `beatgrid` on the drum stem; it chose free mode | the new engine's own beats when it charts guitar or bass (§2.3, step 8); else Beat This proposes, `beatgrid` refines (code changes needed) | medium-low / low | beat F1 with `score.py` on the references (§5.6, task 2); the detector offset on the test song (M1a) |
| 4 | Meter (§2.4) | 4/4, beat 1 from allin1's downbeats (the test song: margin 1.000), else the kick (0.616) | Viterbi x/4 decides; the kick phase and `beatgrid`'s uncertainty flag drive review; 6/8 later | high / low | a listening check; downbeat F on songs with time-signature changes |
| 5 | Sections (§2.5) | allin1's segments (v1's fold-0 result), merged and split per run: 26 sections | allin1 by default, fold 0 on every device (the CUDA ensemble measured no gain, and M6's grid rules read allin1's beats and downbeats, measured on fold 0: M6-10), librosa as the fallback [here, M2 row 7] | low / medium-low | section scores on more references; the friend's feedback |
| 6 | Quantizer (§2.6) | remove offsets, snap to 1/16 + 1/12 (a 1/32-grid source's odd 1/32s to the coarser slot), keep the HOPO states the source forced | same | medium | snapping moves > 2 % of onsets by > 25 ms; HOPO κ in M2 |
| 7 | Lead guitar (§2.7) | four autochart Expert takes, imported and spliced per section by agreement between takes | since 0.6.0 Fretformer 3, autochart's newer engine, as a separate program (B1, decided §9 Q3; built: `engines/fretformer3.py`), one take; beside it the one from 0.5 (`engines/autochart.py`): by default 1 take on every device (since 2026-11-09), 4 spliced for "Best chart" (`--takes 4`), `--takes N` (1, or N ≥ 3) on any device | medium / low | B1's seed spread over ≥ 3 seeds on the references; the friend's playtest |
| 8 | Bass (§2.8) | STRUM onsets, offset removed by the quantizer, re-laned by pYIN | since 0.6.0 Fretformer 3 too (§2.7); with the engine from 0.5 our rules (built: `engines/bass.py`), scored on 5 references; STRUM a benchmark only | low / medium-low | more references; the friend asking for bass (§9 Q1 answered: he plays Guitar) |
| 9 | Drums (§2.9) | STRUM lanes, re-timed; ADTOF kicks only after a de-duplicated fusion re-test | ADTOF onsets and kicks with drummap2's lanes (built: `engines/adtof.py`), a better lane mapper still to come (provisional [decision]); STRUM is the lane benchmark, never shipped | medium / medium-low | a mapper that misses the drum-lane rule of §3.2; the owner choosing a shipped-STRUM route (§9 Q14) |
| 10 | Star power, solos, activation lanes (§2.10) | v1's rules with the critique's fixes; lanes first; v1.1: solos by name on the two sections the friend confirmed ("Solo 1", "Solo 2") | same; solos on every section allin1 labels Solo (the solo evaluation) | low-medium | M2 counts; the playtest; the owner's choice on fills; more human solos to score against |
| 11 | Reductions (§2.11) | our nested reducer (`reduce.py`): time-floor gaps, a thinning ladder; v1.1: Expert only | same, when asked: Expert only by default | medium | ours losing to autochart's tiers beyond run-to-run spread |
| 12 | Difficulty rating (§2.12) | v1's linear models, checked by hand | same, shown as editable values | low-medium | bias against Encore references |
| 13 | Output and validation (§2.13) | existing writers; sync → scan-chart → self-check → Encore rules | same, per track and difficulty | high | a playtest showing the gate is wrong |
| 14 | Packaging and UI (§4) | a folder plus a zip, copied into Clone Hero | installer and local UI after the Windows spike; native or WSL is the owner's call | medium / low | the owner picks D or accepts WSL; the spike's findings |
| 15 | Evaluation (§3) | reference-free proxies against the source tools, with tolerances | harness, non-regression gates, a larger and newer reference set | high (method) | Encore access |
| 16 | Lyrics (§2.15, only when given) | none | the pasted text aligned to the vocal stem (CTC forced alignment, torchaudio's English large bundle), each syllable on our grid, phrases at lines and long rests | — / medium | Clone Hero showing them (M4-08); songs not in English; more human-timed lyrics |

### 2.1 Decode
- **Method:** `songcharter.audio.decode` produces gapless 44.1 kHz stereo float32 that honours the LAME header. Stems are separated from that decoded array, never from the file. `build_song_folder` encodes `song.ogg` (libvorbis q7) from the same samples after the lead-in pad, decodes it back and requires `verify_sync` < 1 sample. All of this exists [code].
- **Changes:**
  - On Windows, use the bundled ffmpeg and ignore PATH. Today `ffmpeg_exe()` tries `$FFMPEG`, then PATH, then the wheel, so a stray ffmpeg on the friend's PATH would win (critique E12) [code].
  - Generate on, or verify sync against, the exact file the friend will play (comparison).
- **Why one decode:**
  - The test MP3 has a 1105-sample (25.06 ms) encoder delay; ffprobe reports `start_time=0.025057` [here].
  - The shared `htdemucs_6s` stems, separated from the MP3, are exactly 1105 samples late, while the `ft` stems have lag 0 [here; found by two researchers and re-checked by the critique].
  - In the ADTOF test, all six 6s drum stems separated from the decoded array had a median lag of 0.00 samples, and sync was OK on all six song folders [here].
- **Headroom:** the decoded mix peaks at 1.123, with 470 samples above 1.0. `encode_ogg` clips to ±1, and an integer FLAC stem cache would clip too (critique E12) [here]. Hence the float32 stem cache. `eval/build_refs.sh` (line 31) also writes the test song's `input.wav` as `pcm_s16le` with ffmpeg from PATH, which clips those samples; the local copy is float32 [code; here]. Fix it in the harness (§3.4).
- **Fallback:** none needed; an unreadable file gets a plain error.
- **Cost:** CPU only, a few seconds.
- **Confidence:** high. **Would change it:** the friend's copy differing from ours (for example the 2014 Bandcamp version at 6:49), or a decode path that ignores the LAME header.

### 2.2 Separation
- **Goal 2 default:** demucs 4.1.0 `htdemucs_6s` through `demucs.api`, on the decoded array, in one pass shared by every stage, with `random` and torch seeded right before the call or `shifts=0` (§2, determinism).
  - Weights: HF `adefossez/HTDemucs-6s` @`3c5ee475…`, 54.9 MB, SHA-256 pinned. Stems: drums, bass, guitar, piano, vocals, other.
  - Downloaded at first run from the pinned revision with a hash check, never bundled (§4.2).
- **Stem-lag gate** (replaces v1's "refuse any lag ≠ 0", which would reject good stems; critique E6):
  - median lag |lag| ≤ 2 samples;
  - correlation floor about 0.15;
  - skip stems quieter than about −30 dB;
  - on failure, warn and re-separate.
  - Basis [here, critique `lagcheck.py`]: 6s drums and guitar lag exactly 1105 samples; ft and bass stems lag −0.6 to +1.4 samples; 6s piano (−31 dB) has outlier windows; median correlations run 0.03–0.77 for all stems.
- **Built** (`songcharter/separate.py` [code]): the default above, with the pinned revision `3c5ee475` and both
  files' SHA-256 checked on every load. On the test song, on the dev container's CPU: 138.5 s; every stem's median lag
  against the mix within 0.1 sample (drums 0.001, bass −0.099, guitar 0.001, other 0.061, vocals −0.005; piano at
  −31.9 dB not checked); two runs on a 30-s excerpt bit-identical [here, separation run]. Its cache folder's
  `info.json` is written last and is the hit, only when every stem it lists is there and reads: a folder half
  deleted or half written is separated again, never an error (a run used to fail as a bug, exit 3, on a stem a
  partial prune had deleted [here, defaults review]) [code; tested with the unit-test model].
  - **The device is in the key** (v0.5.0, a second advisor's finding 8) [code; tested with the unit-test model]:
    - **The defect:** until then the key had no device, so stems made on the CPU answered a later CUDA request.
      After one CPU fallback (CUDA out of memory), every later GPU chart of that song used CPU stems, cached and
      with no fallback recorded. The takes and allin1 already keyed by device.
    - **The CPU's key is exactly the old device-less key**, so CPU stems cached before (the golden runs' kept
      folders, 24 of 24 made on the CPU) still answer. Stems made on CUDA get a key of their own.
    - **A hit also needs info.json to name the device asked for.** CUDA stems cached by an earlier version sit
      under the CPU's key and answer neither device: a CPU request separates again in place.
    - **CUDA running out of memory gives CPU stems, under the CPU's key**, taken from there when a CPU folder
      answers. A later CUDA request separates on CUDA again.
    - **A hit reports this call's fallback**, not that of the run that made it.
    - **The friend's cache after the update:** each song he charted on CUDA before is separated once more on CUDA,
      the first time he charts it again (about 10–20 s on a 4070 [est., untested]). Until the cache's prune
      removes the old folder, the song holds both (about 0.13 GB a minute of audio each, as float32).
- **The stems as files** (M8-12, the friend's ask: "a useful tool in and of itself for sampling") [code]: with
  `--stems` (the page's "Also save the separated instruments", off by default) the six stems go, after assemble and
  before the cache's prune, from the cache's float32 WAVs into "<song folder> (stems)" beside the song folder, never
  inside it (Clone Hero would read a guitar.* there as the song's audio): drums, bass, guitar, piano, vocals and
  other `.flac`, at 44.1 kHz on the input's own timeline (no lead-in), so a stem lines up with the user's file in an
  audio editor.
  - **FLAC, 24-bit** (`audio.write_flac`, libsndfile through soundfile, made in memory and written as one file, so a
    full disk is an `OSError` there): lossless for what an editor does with it, every editor reads it, and half the
    size of 24-bit WAV. On creep (4:00) the five stems but the vocals came to 0.35 (other) to 0.68 (drums) of their
    24-bit PCM, 0.48 on average [here, M8-12]; `STEMS_FLAC_SHARE` 0.5 is the estimate, about 190 MB for a 4-minute
    song against 381 MB as 24-bit WAV (508 MB as the cache's float32). No sample of those stems was over full scale,
    so the clip to ±1 before the 24-bit cast changed nothing there (the encode of song.ogg clips the same way).
  - **Deterministic:** byte-identical for the same input (the seeded separation; libFLAC's header holds only its
    vendor string and the samples' MD5) [code; tested, two runs].
  - A run whose separation is cached separates nothing for it; a stems folder holding anything else (a person's own
    .flac, a folder) is refused before any audio work; too little free space for the estimate is an `InputError`
    naming the folder and the space right after the decode, before the long work. In WSL C: is measured too, where
    WSL's own disk grows (the measure of doctor's `windows_c_free_mb` and the queue's disk pause): WSL's disk reports
    its virtual disk's free space, so a nearly full C: passed the check (the v0.5.0 review's install-02). A disk that
    fills while they are written is a warning (M8-12's review), and so is any other error writing them, as in WSL a
    full C: is an I/O error rather than ENOSPC [inference: not run on Windows]: the staging folder is removed, the
    chart stands with its Install, and the Done screen says in plain words why there are no stems: the disk ran out
    of room, or, for any other error, "The stems could not be saved (input/output error). The chart is not affected. ..."
    in the error's own words (`STEMS_NOT_SAVED`), never a full disk it was not.
  - Piano and "other" are htdemucs_6s's least clean stems (piano at −31 dB on the test song, above), which the page
    says.
- **Goal 1:** no new separation. Reuse the `ft` stems (lag 0) and the ADTOF test's 6s drum stems (lag 0).
- **Leakage gate** (kept from v1, untested): a note candidate from a stem needs the stem within 30 dB of the mix in that window. It is motivated by the 6s stems' −34 dB leakage in the test song's intro.
- **BS-RoFormer SW is not in this version.** It has the best stems, but its weights have no licence, their origin is disputed, and it costs 8–14 min on a 6–8-core CPU [est.] (20–25 min in the dev container [here]). The owner may override (§9).

  | measure [here unless noted] | SW | htdemucs_6s | htdemucs_ft |
  |---|---|---|---|
  | guitar SDR, 2 Harmonix ground-truth songs | 8.39 | 7.21 | 7.53 ("other") |
  | bass SDR / drums SDR | 11.47 / 9.00 | 10.96 / 7.83 | 11.07 / 8.12 |
  | bass onset F1 against the chart | 0.887–0.904 | 0.808 | 0.845 |
  | drum bleed in the guitar stem, test song | 0.04–0.09 | 0.21–0.29 | 0.24–0.28 |
  | test-song intro leakage, drums / bass | −73 / −98 dB | −34 / −34 dB | −38 / −38 dB |

- **Candidates for the M2 stem comparison:** `htdemucs_ft` (lag 0) and the pruned Mega 53-stem model (M2/M5). **Not in this version:** MDX23C DrumSep (CPU RTF 2.8, unclear licence [here, v1]); a local lead/rhythm guitar split (none exists; MVSEP's is online only [v1]).
- **allin1 takes our stems** (§2.5): the sections engine folds the 6s stems to allin1's four (guitar + piano + other → "other") and hands them over in memory, so there is no second pass [code; here, sections engine run].
- **Evidence for the default:**
  - autochart and STRUM both run htdemucs_6s (comparison).
  - 6s took 60–101 s per reference song and 143 s for the 6:52 test song on 3 CPU threads [here, ADTOF test], i.e. RTF 0.33–0.36 (v1 measured 0.38 on 4 vCPUs).
  - On an RTX 4070: about 10–20 s per song [est., untested].
- **Fallback:** CUDA out of memory → retry on the CPU, and tell the user (critique G15).
- **Confidence:** high for the default, medium for the licence reading. **Would change it:**
  - the owner opting into SW;
  - the M2 stem comparison showing ft or SW moving drum-lane or bass F1 by ≥ 0.03, with a CI that excludes 0;
  - a separator with a permissive weight licence appearing (none was found).

### 2.3 Beat grid and tempo map
**Goal 1:** `songcharter.beatgrid.beat_grid` on the test song's drum stem, as written [code]:
1. **Start line.** Use the hints (142.0009 BPM, first beat near 0.047–0.050 s) or the onset envelope's
   autocorrelation, folded into [85, 185) BPM, with a comb-fitted phase (the period refined from parabolas through
   the autocorrelation's peaks at one to four periods; a refined tempo that is not a positive finite number takes the
   unrefined one: M6-08, after a quiet window's three points that were no peak put a vertex hundreds of frames away,
   the period came out negative, its octave fold never ended and a build on the owner's PC stopped for an hour. The
   vertex is not bounded, so every other estimate stays as it was; bounding it to half a frame would change 357 of
   2,865 estimates on the kept songs: M5-99). `beat_grid` also runs an internal Ellis-style DP tracker on the same
   envelope (`track_beats`). Its beats become the start grid when they find at least 10 percentage points more
   confident evidence than the line (`TRACKER_MARGIN`). On the test song the line won, with or without hints (0.66 vs
   0.67 confident) [here, beatgrid run].
   - **Local periods.** The tracker uses the line's period, except in 20-s windows (every 5 s) whose own
     autocorrelation tempo clearly differs: by more than 10 %, with a score at least 0.5 above the line's period there
     (`local_periods`, `LOCAL_TEMPO_MARGIN`). A neighbouring window within 5 % of a kept one joins on any positive
     margin. A song with no such window decodes exactly as before [code]. The 0.5 margin was chosen on Take Me Out
     against Lucretia: 0.35 admitted Lucretia's wrong 127 BPM windows. This is a per-window autocorrelation, not v1's
     local-period DP, which a verifier showed is circular on this path [here, review].
   - **Tempo check.** `stats["tempo_check"]` lists the windows whose tempo the final grid still misses
     (`missed_tempo_changes`), and assemble warns about each [code]. It flagged 8 windows in 0–55 s on Take Me Out's
     old grid and none on any new grid [here, review].
   - Take Me Out's share of beats within 70 ms of a human beat is now 0.984 / 0.986 (6s / original stems), up from
     0.846 / 0.836; its 0–45 s intro goes from 0.31–0.35 to 1.00 per 15-s window. All the Small Things, Creep,
     Lucretia, Kimochi Warui and the test song (with assemble's hints) are bit-identical [here, review].
2. **Local beats.** For each grid beat, take the strongest envelope peak within ±60 ms, refined by a parabola, with a confidence.
3. **Mode.**
   - **Free** when ≥ 60 % of beats have confident evidence (`FREE_SHARE`): LOESS over ±4 beats, beat-to-beat period
     change ≤ 2 %. Beats without drum evidence (the drumless intro, 0–42.7 s) follow a second stem (guitar, else
     other) where its onsets hold a clear 8th/16th phase, calibrated on the same song; elsewhere they stay on the line.
   - **Click** otherwise.
   - The test song came out free: 648 of 976 beats (0.66) confident [here, beatgrid run].
   - **Second stem** [code]. `beat_grid(secondary=...)` is opt-in; assemble passes `grid_secondary` (the guitar stem,
     else other; none when the grid comes from the mix; `"mix"` on request). It is kept conservative:
     - it times only beats with drum support < 0.5; drum-supported beats keep the drums' curve;
     - only where its onsets within ±4 beats show a clear 8th-level phase (at least 8 onsets, score ≥ 0.4, 8th-level
       score ≥ 0.3);
     - only from a stem that follows the drums where both play: its lag is calibrated on the same song over at least
       32 drum-supported beats, with a mean score ≥ 0.2 there (onsets at random times score 0.03–0.05, real stems
       0.39–0.76), so `ONSET_TO_BEAT_MS` is not recalibrated per stem;
     - the shift is capped at ±3/16 beat (±79 ms at 142 BPM). The cap and the 8th-level score were added after a
       16th-aliased −104 ms shift at 160.6–161.9 s [here, review];
     - otherwise the beat stays on the line. assemble warns about every stretch of 16 or more beats that neither the
       drums nor the second stem time (`GRID_LINE_BEATS`).
   - On the test song (the ft "other" stem), guitar P@50 goes from 0.689 to 0.835 in the intro, from 0.522 to 0.616 in
     the drumless stretches (the source scores 0.691 there) and from 0.557 to 0.578 over the song; 2 of 700
     drum-supported beats moved, by at most 0.3 ms. The mix scored better in the intro (P@50 0.913), but part of that
     gain looks like a convention shift that happens to match autochart's later placement there, and it was worse at
     272–304 s; it stays available as `grid_secondary="mix"`. Bass timed nothing in the intro [here, review].
   - The fix matters most for guitar, which has 233 notes in those stretches, against 39 for bass and 18 for drums.
     Not measured: `score.py`'s beat F1, any Beat This start, Drunk Drivers; nobody has listened to it [here, review].
4. **Bar phase: allin1's downbeats, else the kick** (M6-03) [code; here, M6-03's measurement and runs].
   - **The kick's phase** (`bar_phase`): the phase that puts the most kick (40–160 Hz against the snare's 150–400 Hz)
     on beat 1; a margin below 0.15 is flagged (`DOWNBEAT_MIN_MARGIN`). On the test song: phase 0, margin 0.58, no
     16-bar window disagreeing [here, beatgrid run]. It has no margin when the kick plays every beat (the fast
     stress songs) or 1 and 3 alike (most rock beats): 9 of the 11 songs below are under 0.15, and on three of them
     the bars were one or two beats off (downbeat F1 0.000).
   - **The rule** (`beatgrid.with_downbeats`, `downbeat_vote`). When the sections file holds allin1's downbeats
     (`sections.read_allin1_downbeats`; allin1 writes them beside its beats), each votes for its nearest beat of the
     grid within a quarter of the local beat period (`DOWNBEAT_SNAP`), and the phase most votes fall on starts the
     bars, 4/4 as before. The margin is the top phase's votes minus the next one's, over the votes; under 0.15 the
     downbeats are flagged ("allin1's downbeats fall on more than one beat of the bar"). A vote against a sure kick
     phase (margin 0.15 or more) is warned about ("downbeats follow allin1's ..."); none of the eleven songs has
     one. A split vote (margin under 0.15) whose two top phases hold a sure kick phase keeps the kick's (allin1's
     downbeats on every other beat of a bar say no more than the kick; the review's case, on none of the eleven
     songs). Without allin1's downbeats (the librosa fallback, an imported chart's sections, no sections), or when none
     falls near a beat, the kick's phase stays. assemble applies it after the octave pass (step 7), to whichever
     grid that pass returns. report.json's `grid.downbeat_source` says which phase was used, `stats.downbeats.kick`
     keeps the kick's phase, margin and flag, and `stats.downbeats.vote` the votes.
   - **The measurement.** Four candidates, each scored as downbeat F1 (±70 ms, score.py's) against every human
     chart's measure lines:
     - the kick's phase (today's);
     - the first grid's downbeats carried onto the doubled grid (each to its nearest beat, the phase most of them
       fall on);
     - allin1's phase (the rule);
     - a vote of the three (two that agree, else the kick's).

     The grids were rebuilt from the kept stems with M6-05's code and checked against each run's report.json (M6-05's
     runs; the references again on main after M6-05, identical). Ranges are over a song's human charts; "bar by bar"
     is allin1's downbeats each taken as a bar line, not a candidate (below).

     | song (charts) | grid BPM (octave) | kick: phase, margin | allin1's votes per phase, margin | kick (today) | carried | allin1 | vote | bar by bar |
     |---|---|---|---|---|---|---|---|---|
     | All the Small Things (1) | 147.6 (1) | 3, 0.001 | 0/0/0/99, 1.000 | 0.980 | = | 0.980 | 0.980 | 0.985 |
     | Creep (1) | 92.3 (1) | 0, 0.194 | 89/0/0/0, 1.000 | 0.972 | = | 0.972 | 0.972 | 0.989 |
     | Drunk Drivers (1) | 117.0 (1) | 0, 0.000 | 103/0/0/0, 1.000 | 1.000 | = | 1.000 | 1.000 | 0.986 |
     | Kimochi Warui (1) | 107.0 (1) | 2, 0.014 | 125/0/0/0, 1.000 | **0.000** | = | **1.000** | 0.000 | 0.996 |
     | Lucretia (1) | 98.2 (1) | 3, 0.110 | 2/0/22/63, 0.471 | 0.660 | = | 0.660 | 0.660 | 0.927 |
     | Take Me Out (1) | 105.3 (1) | 3, 0.010 | 30/0/0/77, 0.439 | 0.706 | = | 0.706 | 0.706 | 0.973 |
     | test song (none) | 142.0 (1) | 0, 0.616 | 231/0/0/0, 1.000 | — | = | — | — | — |
     | `troop` (3) | 200.0 (2) | 2, 0.013 | 121/0/0/0, 1.000 | **0.000** | 0.000 (margin 0.095) | **0.998–1.000** | 0.000 | 0.984–0.986 |
     | `sooth` (2) | 154.0 (1) | 1, 0.040 | 77/73/0/20, 0.024 | 0.278–0.281 | = | 0.297 | 0.278–0.281 | 0.657–0.664 |
     | `break` (2) | 115.5 (1) | 1, 0.009 | 0/85/0/0, 1.000 | 0.988–1.000 | = | 0.988–1.000 | 0.988–1.000 | 0.975–0.988 |
     | `pm2` (5) | 199.9 (2) | 3, 0.013 | 177/0/0/0, 1.000 | **0.000** | 0.000 (margin 0.898) | **0.978–0.985** | 0.000 | 0.980–0.986 |

     ("=": the first grid is the grid, so the carried phase is the kick's.)
   - **Why allin1's.** Its phase is each song's best single phase against every chart (19 of 19), and it is the only
     candidate that fixes the fast songs: `troop` and `pm2` from 0.000 to 0.98–1.00, and Kimochi Warui from 0.000
     to 1.000 (the kick on 1 and 3 alike, two beats off). Every other reference and `break` keep their phase, so
     their F1 is unchanged. The test song keeps phase 0, the downbeat §6 records. `sooth` goes from 0.278–0.281
     to 0.297: its grid is at twice the humans' tempo, so a 4-beat bar is half of theirs (M6-06 halves it, which
     changes this row).

     The other candidates fail. The carried phase is as wrong as the kick's on both doubled songs (one and two
     beats off). The vote is the kick's wherever the first grid is the grid (there the carried phase is the kick's),
     and on the doubled songs it takes the kick's or the carried phase.

     Nothing was tuned. A window of 0.1, 0.25 or 0.5 of a beat gives the same phase on every song. No threshold is
     set on the vote: allin1's phase is right on all eleven, with a margin of 1.000 on eight, 0.44–0.47 on Lucretia
     and Take Me Out (whose bar phase changes inside the song), and 0.024 on `sooth` (flagged).
   - **Not adopted: allin1's bars one by one** (each of its downbeats a bar line, so bars may change length). It
     scores 0.927 on Lucretia, 0.973 on Take Me Out and 0.66 on `sooth`. But allin1 skips downbeats (bars of 5–30
     beats on six songs, the test song among them), and the chart would leave 4/4: the meter is §2.4's (M5-99).
   - **The golden charts** (main after M6-05, a89d6a0, against the branch; `--rerun bass,sections` on both,
     `--expect none`). Only Kimochi Warui changed: its 12 tracks moved with its measures, two beats later (the
     lead-in, the measures, star power, sections and the lower levels follow them). Its downbeat F1 went
     0.000 → 1.000, its Expert onsets and F1@50 stayed the same, and its lower levels moved by 0–8 onsets. The other
     six songs are byte-identical, the test song's phase 0 now coming from allin1's vote, and the pooled F1 is the
     same on every part and level. The diff also flags the drums' kept output, because `beatgrid.py` is in the drums
     engine's file list. That flag is the file-level check's: the engine reads only `estimate_tempo` and
     `onset_features` from it, which this change leaves alone, and its cache key (which holds that tempo) answered.
   - **The stress set** (main after M6-05 against the branch, the same reruns, `stress.py compare`: no regression).
     Every Expert F1@50, star power phrases a minute and solo share is the same against every human chart. The
     downbeat F1 against the primary:

     | song | downbeat F1 | lower levels (F1@50 against the primary) |
     |---|---|---|
     | `troop` | 0.000 → **1.000** | guitar Medium 0.717 → 0.699, bass Medium 0.565 → 0.549, drums Medium and Easy 0.920 → 0.907 and 0.870 → 0.857; the others within ±0.006 |
     | `pm2` | 0.000 → **0.979** | Easy guitar 0.113 → **0.767**, Easy bass 0.089 → **0.897**; drums Easy 0.378 → 0.392 and Medium 0.459 → 0.456; the rest within ±0.003 |
     | `sooth` | 0.278 → 0.297 | within ±0.007 (its bars moved one beat, on a vote of margin 0.024) |
     | `break` | 0.988 → 0.988 | identical (the same phase) |

     `pm2`'s Easy guitar and bass come back past where they were before M6-05 (0.515, 0.559), so their fall under
     M6-05 was the bar phase. Its drums Medium and Easy do not come back (0.579 and 0.553 before M6-05): their fall
     was not the bar phase (on the right grid our Medium keeps on-beat hits under the hi-hat rule, where the humans'
     sit on beat 1 and the off-beat 8ths: M6-03's review; M5-99). On `troop` the measures moved two beats and its
     Medium levels fell by 0.013–0.018: our Medium thins the bar's last beat, now the humans' beat 4, which they play
     a little more than their beat 2 (the review; the ladder's calibration, M5-99); the stress check reads Expert.
5. **Phase convention.** Beats move −22 ms from the envelope peaks (`ONSET_TO_BEAT_MS`), calibrated on the drum stems of All the Small Things and Take Me Out (§2.14, C8).
6. **Hand-off:** `plan_lead_in(min_lead=2.5)` → `TempoMap.from_beats(tolerance=0.003)`; the code default is 0.002.
   - Markers at 0.003: 81 in free mode and 1 in click mode on the test song; 67–104 on four references whose human
     maps have 92–129 [here, beatgrid run]. The v1 chart, with the second stem: 122 [here, review].
   - v1 at 0.005: click songs get 1 marker with a maximum rounding error of 1.07 ms over 970 beats; IaSg14's 851-marker chart got 112 markers against 202 at 0.002 [here, v1].
   - Marker count is cosmetic: a few ms of jitter does not move notes [here, comparison claims audit].
- **Cost:** onset features 4.4 s for the test song's drum stem; `beat_grid` itself 0.6–1.1 s [here, beatgrid run].

7. **The octave pass** (M5-01 doubling, M6-06 halving) [code]. The first pass still folds into [85, 185) BPM
   (`BPM_RANGE`). After it, `assemble.grid_octave` asks whether the grid is an octave too slow for the notes, and
   if so the grid is built again at twice the first grid's click tempo. That pass doubles the fold range
   (`beat_grid(bpm_range=(170, 370))`, which reaches every fold), drops the first-beat hint, keeps its hinted line
   (`keep_line=True`) and runs the half-beat test (`half_beat=True`). The tempo map, lead-in, downbeats, sections, star power and the HOPO threshold follow
   the chosen grid. A grid the density test keeps at 1 can be an octave too fast instead: the fold forces a pulse
   under 85 BPM to double, as on the shred instrumental (154 BPM against the humans' 77–80). The halving pass
   (below, M6-06) builds such a grid again from allin1's beats.
   - **Why the fold is wrong** (the charting-conventions report, section 11 item 1): charters chart the musical
     tempo, anywhere in Magma's 40–300 BPM, and then force the HOPO states. Every rule songcharter counts in beats
     or ticks only comes out right at that pulse: the HOPO threshold, the 1/16 slots, the sustain floors, star
     power, fills, sections, solos and the lyric snap.
   - **The test: note density** (M5-01, 2026-11-05; the backbeat's veto dropped by M5-11, 2026-11-06, on this
     table of eleven songs):
     - Density: the share of intervals between distinct Expert onsets shorter than 0.75 of a 1/16 of their beat,
       pooled over the parts by onset count.
     - Octave 2 needs a share ≥ `OCTAVE_SHARE` = 0.35, the doubled tempo ≤ 300 BPM and ≥ 200 onsets.
     - **The backbeat ratio is recorded, not a test** (the report's `octave_stats.backbeat_ratio`, and a doubling's
       reason): the drum stem's snare band at the beats' midpoints over that at the beat lines, on confident beats.
       M5-01 made it a veto, `BACKBEAT_MIN` = 0.34, the geometric midpoint of the right grids' 0.172 and `troop`'s
       0.682. The second power-metal song, `pm2`, has its snare on its first grid's lines: 0.190, inside the right
       grids' range (×1.1 their largest), so the veto kept it at 100 BPM. The ratio does not separate the songs at
       half tempo from the right grids; the density does, by more than ×2.6 (0.527 against 0.199).
     - **`OCTAVE_SHARE` stays 0.35**, not the geometric midpoint of 0.199 and 0.527 (0.32). Its margins are ×1.76
       over the right grids, and ×1.51 and ×1.78 under the two songs at half tempo. A false doubling would put an
       ordinary song's HOPO threshold, slots, star power and solos at twice its pulse, and the guard does not stop
       one (the right grids' doublings keep 0.63–0.94 of the evidence); a missed doubling leaves v0.1's grid. So
       the threshold stays nearer the songs at half tempo. It rests on two songs that need doubling: the 20-song
       set measures it again (M5-99).

     | song (engine charts, drum stem) | first grid BPM | guitar / bass / drums share | pooled | backbeat |
     |---|---|---|---|---|
     | power-metal stress song (`troop`, half tempo) | 100.01 | 0.758 / 0.449 / 0.632 | **0.623** | 0.682 |
     | second power-metal stress song (`pm2`, half tempo) | 99.99 | 0.587 / 0.321 / 0.621 | **0.527** | 0.190 |
     | test song | 142.00 | 0.003 / 0.087 / 0.003 | 0.025 | 0.002 |
     | All the Small Things | 147.62 | 0.000 / 0.189 / 0.007 | 0.085 | 0.172 |
     | Creep | 92.34 | 0.000 / 0.403 / 0.023 | 0.154 | 0.007 |
     | Drunk Drivers | 117.00 | 0.038 / 0.118 / 0.000 | 0.049 | 0.004 |
     | Kimochi Warui | 107.00 | 0.000 / 0.011 / 0.000 | 0.001 | 0.038 |
     | Lucretia | 98.23 | 0.233 / 0.311 / 0.009 | **0.199** | 0.003 |
     | Take Me Out | 105.34 | 0.013 / 0.014 / 0.001 | 0.009 | 0.001 |
     | shred stress song (`sooth`, at double) | 153.97 | 0.059 / 0.121 / 0.000 | 0.062 | 0.003 |
     | ordinary rock stress song (`break`) | 115.50 | 0.000 / 0.307 / 0.009 | 0.151 | 0.012 |

     The right grids' shares come mostly from the bass engine's close double onsets. `pm2`'s row is the merge
     base's stress run (cfc7d5d), the others M5-01's; `troop`, `sooth` and `break` measure the same today. The
     backbeat's history: the plan's fixed 0.8 vetoed `troop`, whose first grid sits on the off-beats (the snare on
     neither its lines nor its midpoints; on the doubled grid 0.021, the snare on the lines); M5-01's 0.34 vetoed
     `pm2`.
   - **The guard** keeps the doubled grid when its confident share is at least `OCTAVE_EVIDENCE_MIN` = 0.7 times
     the first grid's.
     - A ratio, not a difference: both shares scale with how much of the song the drums play.
     - **Provisional until the 20-song set** (M5-99). The real doublings keep 0.828 (`troop`) and 0.943 (`pm2`);
       the doublings of right grids keep 0.63–0.94, because their hats play the 8ths. A doubled grid with evidence
       only on the first grid's beats keeps 0.5. A guard set too high only falls back to v0.1's grid, with a
       warning.

     | song | first → second confident share | ratio |
     |---|---|---|
     | `troop` (the hinted line, as built; the tracker gave 0.817, 0.997) | 0.819 → 0.678 | 0.828 |
     | `pm2` (M5-11) | 0.744 → 0.702 | 0.943 |
     | the nine others (doublings never chosen) | 0.659–0.910 → 0.512–0.752 | 0.631–0.936 |

   - **The second pass's phase: its hinted line, then the half-beat test** (decided 2026-11-05). On the power-metal
     song's drum stem, the comb and the tracker lock onto the snare's 8ths: a kick on every beat under a snare on
     every "and". The test (`beatgrid.half_beat_phase`) moves the second grid's lines half a beat later when the
     midpoints carry more than 1.25 times the lines' kick (`HALF_BEAT_SHIFT`), as `bar_phase` puts beat 1 on the
     kick with a margin; from 0.8 to 1.25 (a double kick on every 8th) nothing moves and the build warns "beat phase
     unsure". The tracker had to be kept
     out first (`keep_line`): it found more evidence than the hinted line (0.821 against 0.676 confident) by
     flipping between the beats and their "and"s over parts of the song. The line is straight and the test moves
     all of it. On that song, against its three human charts [here, M5-01 probes, 1 CPU take]:

     | second pass | plain beat F1 | octave-tolerant | median beat error |
     |---|---|---|---|
     | tracker (as first specified) | 0.446 | 0.666 | 134 ms |
     | tracker, then the half-beat test (it fired: 2.24 × the kick on the midpoints) | 0.549–0.557 | 0.660 | — |
     | hinted line, no test (residuals 3 ms; half a beat off all song) | 0.000 | 0.666 | — |
     | hinted line, then the half-beat test (built; the stress run) | 1.000 | 1.000 | — |

     The downbeats stayed wrong there (downbeat F1 0.000): with a kick on every beat, `bar_phase` has no margin
     (0.013). Since M6-03 the bar phase is allin1's (step 4): 0.998–1.000. The stress run's other results on that
     song are in M5-01's report: guitar F1@50 0.784–0.808 against 0.614–0.632 before, its matched notes 3–4 ms off
     against 62–69, chord share 0.09 against 0.33 (the humans 0.03–0.05). The shred and the rock stress songs, and
     all seven references, keep octave 1 and their grids bit for bit.
   - **M5-11 on the second power-metal song** (`pm2`, 7:20, five human charts) [here, M5-11's stress runs: the
     merge base cfc7d5d against the branch, 1 CPU take, `stress.py score`]. The grid doubles, 99.99 → 199.99 BPM
     (the guard's ratio 0.943; the half-beat test leaves the lines on the kick, 0.148). Four of the order's seven
     lines pass (the timing line read on the 50-ms matches; on score.py's 100-ms measure it fails against three of
     the five charts), and three fail:

     | line | merge base → branch | the humans (against the primary) |
     |---|---|---|
     | grid 190–206 BPM, octave 2 | 99.99, 1 → 199.99, 2 | — |
     | guitar F1@50 ≥ the base's + 0.10, each chart | 0.648–0.683 → 0.792–0.816 (+0.128 to +0.145) | 0.923–0.973 |
     | guitar median timing error under 15 ms | primary 70.6 → 12.5, the others 10.9–39.4 (score.py, 100-ms matches); primary 3.8 → 3.6, the others −1.0 to 27.5 (50-ms matches) | −3.8 to +3.5; alt4 −27.9 |
     | chord share under 0.10 | 0.119 → 0.112 (**fails**) | 0.02–0.04 |
     | bass F1@50 not below the base's | primary 0.800 → 0.777 (**fails**), alt2 0.598 → 0.595 | alt2 0.710 |
     | drums F1@50 not below the base's | primary 0.784 → 0.973, alt4 0.827 → 0.901 | alt4 0.935 |
     | plain beat F1 ≥ 0.80 | 0.397 → 0.598 (**fails**; octave-tolerant 0.576 → 0.658) | 1.000 |

     - Reported beside them: downbeat F1 0.007 → 0.014; star power 2.47 → 4.94 phrases a minute (the humans
       1.65–5.49; the phrase rule counts beats, M5-99); our solos at 205–226, 267–365 and 406–432 s move to
       118–137, 303–370 (capped at 56 measures, now 67 s) and 406–432 s, a solo share of 0.33 → 0.26 (the humans
       0.12–0.35).
     - **Adopted despite the failing lines** (the orchestrator, 2026-11-06). The guitar, the friend's part, gains
       0.13–0.15 against all five charts, and the drums 0.07–0.19. The beat F1 and the chord share fail on the merge
       base too, so they are limits of the grid at a tempo change and of the engine's chords, not of the octave;
       only the bass falls. Each is an M5-99 item.
     - **The timing line.** score.py's median over the 100-ms matches pairs a note with its neighbour a 1/16 away
       in a dense run: its greedy matching maximizes the count, not the closeness. The 50-ms matches, the ones F1@50
       counts, put the guitar 3.6 ms off the primary, and against each other chart that plus the chart's own offset:
       alt3 7.4 ms (3.6 + 3.8), alt4 27.5 ms (alt4 is 27.9 ms off the primary all song). alt3's 39.4 on the 100-ms
       measure is spread over several windows, not one region. The merge base's "70 ms" is the same measure: its
       50-ms matches were 3.8 ms off, and its loss was the 856 onsets the first grid's slots dropped (36 now).
     - **The bass's 0.023** is spread over the song: 13 of 15 windows lower, and 46 of the 47 lost 50-ms matches
       fall outside the tempo change at 215–305 s. Its matched notes sit 4.4 ms off, as before. On the doubled grid
       its 16th-note phase concentration is 0.099, just under the quantizer's 0.1, so its measured 26 ms offset is
       not applied (31 ms was, at 0.26), and 166 notes take triplet slots (2 before): candidates, not tuned.
     - **The beat F1.** The grid has the beat count (1,457 against the primary's 1,435) and a median error of
       13.6 ms, but about 40 % of its beats are more than 70 ms off, and the build warns of a 170 BPM stretch at
       235–300 s that the 200 BPM grid does not follow. The drums' matched notes sit within 14 ms of the primary's
       in every 30-s window. M6-05 (below) starts the doubled grid from allin1's beats there: 0.987.
     - The guitar's chords are the engine's: the quantizer merged none on either grid.
   - **A tempo change under the doubled grid: the second pass from allin1's beats** (M6-05) [code; here, M6-05's
     stress runs: cb48d81 against the branch, 1 CPU take, `--rerun bass`, `stress.py score`; the measurement behind
     the order in its report]. `pm2`'s human charts hold one 170 BPM stretch (about 246–291 s, 128 beats) in a 200
     BPM song. Both passes laid a straight line through it: F1 0.39–0.46 in the stretch, then a constant half-beat
     slip after it (F1 0.00 in every 10-s window from 290 s, our lines on the "and"s). The tempo check saw it and
     nothing acted on it; `keep_line` is not the cause (off, the start stays the line on `pm2`), and the tracker's
     own beats flip phase on this drum stem (F1 0.20 at the first range, 0.32 at the doubled one). allin1's beats
     (the sections engine's `segments.json`; at half the humans' rate on this song) doubled by midpoints follow the
     stretch and keep the phase after it.
     - **The rule** (`assemble._octave_pass`, `assemble.allin1_start`). When the doubled grid's tempo check
       (`missed_tempo_changes`) is not empty and the sections file holds allin1's beats, the second pass runs again
       with `start=` those beats: a midpoint added between each two, moved to onset times (minus `ONSET_TO_BEAT_MS`),
       at the doubled range, with the half-beat test as before. `beat_grid` refines them onto the drums (free mode),
       and that grid is the doubled grid; the guard's ratio is then its share (`pm2`: 0.726 against the line's
       0.702 and the first grid's 0.744). They are used only when at least 8 fall inside the audio and their doubled
       median tempo is within half an octave of the line's (a level check of this order's own: beats already at the
       doubled level are not used at all, and the line stays; it fires on no song here). The guard reads the grid the
       second pass returns, so a start from allin1 can keep a doubling the line would have dropped: on a song really
       at the first level with a tempo change and dense notes, the line fails the guard and allin1's grid could pass
       it (the review, 2026-11-06; no measured song shows it; M5-99). report.json's
       `octave_stats.second_start` says which start the grid used and why (the line's tempo-check windows, allin1's
       count and tempo, the line it replaced), and the build warns "the doubled grid follows allin1's beats: ...
       check sync there". With no allin1 beats (the librosa fallback, no sections, an imported chart's) or an empty
       tempo check, nothing changes. (`drift_ms` means nothing on such a grid: it is measured against a line through
       the start's indices.)
     - **The sections stage runs before assemble on every path**: `pipeline._engine_stages` runs it after the drums
       and bass and before the lyrics, the guitar and assemble, with no switch to skip it; the page runs `songcharter
       chart`; a cached run reads the same `segments.json` (allin1's has held its beats since the first commit); and
       a sections stage that fails without the fallback stops the chart (ToolError) before assemble.
     - **Measured** (before → after):

       | song | beat F1 | 10-s windows under 0.9 | median window error | Expert F1@50 guitar / bass / drums (primary) |
       |---|---|---|---|---|
       | `pm2` (tempo check: 10 windows, 235–300 s, 170 against 200 BPM) | 0.598 → **0.987** | 22 → 4 of 45 | 11.5 → 7.9 ms | 0.803 → 0.807 / 0.777 → 0.785 / 0.973 → 0.973 |
       | `troop` (doubled, tempo check empty) | 1.000 → 1.000 | 2 → 2 | 1.8 → 1.8 ms | every track hash identical |
       | `sooth`, `break` (octave 1: no second pass) | 0.644, 0.994 | — | — | every track hash identical |
       | the seven references (octave 1: no second pass, empty tempo checks) | identical | — | — | identical (the golden diff, `--expect none`, `--rerun bass,sections`, against main 8a93698: every hash, count and score) |

       On `pm2` the stretch and everything after it go from 0.00–0.46 to 0.97–1.02 per window, 2–12 ms off. The
       entry into the stretch stays weaker: 230–240 s 1.01 → 0.85, 240–250 s 0.74 → 0.55 (44 ms; the tempo map dips
       to 141 BPM there, the humans' maps hold 170). The windows under 0.9 left are that entry, the first window (our
       lead-in beats, an edge artefact) and the song's last.
     - **`pm2`'s lower levels fall** (the stress check reads Expert only): Easy guitar 0.515 → 0.113, Easy bass
       0.559 → 0.093, drums Medium 0.579 → 0.458 and Easy 0.553 → 0.378, while Hard and Medium guitar (0.589 → 0.667,
       0.524 → 0.783) and bass (0.585 → 0.694, 0.568 → 0.874) rise. The cause is the bar phase, not the beats: our
       measure lines sat 2 beats off the primary's before 235 s (so Easy's half-measure lines fell on its measure
       lines) and now sit 1 beat off over the whole song (on its beats 2 and 4). With a kick on every beat
       `bar_phase` has no margin (0.125 → 0.014, both flagged), and the downbeat F1 was 0.014 and is 0.000. Since
       M6-03 the bar phase is allin1's (step 4): downbeat F1 0.979, Easy guitar 0.767 and Easy bass 0.897; the drums'
       Medium and Easy stay where M6-05 left them.
   - **A grid at twice the pulse: the halving pass** (M6-06) [code; here, M6-06's measurement on the kept runs of
     main after M6-05, `report.json` against `sections/segments.json`, and its stress runs below]. The shred
     instrumental (`sooth`) is charted at 154 BPM, its two human charts at 77–80 (a median 760 ms beat). Its first
     grid has no dense notes (pooled share 0.062), so the density test cannot see it, and neither can the backbeat
     ratio, the onsets on lines or midpoints, the snare's or kick's alternation, the HOPO share or the guitar's gaps
     (the measurer's report; each sits inside the other songs' range or flags a doubled song as well).
     - **The statistic: the first grid's median beat rate over allin1's** (its beats in the sections file, read at
       the first grid, before the doubling pass):

       | song | octave (density test) | first grid BPM | allin1 BPM | ratio |
       |---|---|---|---|---|
       | `sooth` | 1 | 153.97 | 76.92 | **2.002** |
       | `troop`, `pm2` (doubled after) | 2 | 100.01, 99.99 | 100.00, 100.00 | 1.000, 1.000 |
       | `break` | 1 | 115.50 | 115.38 | 1.001 |
       | the seven references | 1 | 92.3–147.6 | 92.3–146.3 | 0.994–1.009 |

       At the doubled songs' charted grids the ratio is 2.00 too (allin1 sits at half the humans' tempo on both), so
       it is read at the first grid, and only when the density test said 1.
     - **The rule** (`assemble.halving_test`, `assemble._halving_pass`). Under `grid_octave` "auto", a first grid the
       density test keeps at 1 is built again from allin1's beats when the ratio is 2 within 10 % (`HALVE_TOLERANCE`;
       the gap is 1.009 to 2.002 on these songs, one positive in eleven), over at least 16 of allin1's beats inside
       the audio (`HALVE_MIN_BEATS`), and the halved tempo is under the fold's 85 BPM floor: a pulse the first pass
       could not hold. A song at 170 where allin1 says 85 is not halved, since allin1 halves fast songs (both 200 BPM
       stress songs) and the first pass could have chosen 85. The pass runs `beat_grid` with `start=` allin1's beats
       (moved to onset times, minus `ONSET_TO_BEAT_MS`), at the fold range halved (42.5, 92.5) and without the
       half-beat test (allin1's beats give the phase). `beat_grid` refines them onto the drums (free mode; since M7-09
       the straight line through them when it wins the line test, click or free by `FREE_SHARE`, below) and finds the
       downbeats as for any grid. The halved grid is kept when its confident share is at least 0.7 times the first's
       (the doubling's guard; `sooth` 0.798 against 0.682), else the first stays with a warning. report.json's
       `octave_stats.halving` holds the numbers and why. `grid.octave` is 0.5, and the build warns "tempo halved to
       ...: check sync". `grid_octave` 1 forces the first grid (no halving). Since M7-09 the pass tests a straight
       line through allin1's beats against them first, and warns where the halved grid runs at the first grid's tempo
       (the halved grid's tempo shape, below).
     - **Not every other line of the first grid** (the order's wording; decided 2026-11-06 by the orchestrator on
       these numbers). On `sooth` the first grid's lines on allin1's beats switch parity at about 300 s (even lines
       0.81–1.00 of each 30-s window before, odd 0.78–1.00 after). The cause is our grid: a tempo dip at 297–315 s
       (its beat 380 → 570 → 380 ms) that neither the humans (a steady 760 ms) nor allin1 have, which leaves it one
       line off. Beat F1 against the two human charts (the scorer's matcher, 70 ms; today's grid 0.652/0.649 there):

       | halved grid | beat F1 | median \|human − ours\| |
       |---|---|---|
       | every other line, one phase (the more allin1 beats) | 0.536 / 0.527 | — |
       | every other line, the phase from allin1 per ±16 lines (2 odd steps) | 0.972 / 0.962 | 13.1 ms |
       | allin1's beats refined onto the drums (built) | 0.972 / 0.969 | 14.8 ms |
       | allin1's beats as they are | 0.984 / 0.982 | — |

       The local phase was the closer reading of "every other beat line" and keeps our lines' timing, but it needs a
       switch rule and a window. allin1's refined beats are one mechanism with M6-05's, need no new parameter, and
       get their own downbeats, evidence and tempo check from `beat_grid`; 84 % of them lie within 5 ms of a first
       grid's line (92.5 % within 15 ms).
     - **The slots and the offset follow the octave.** On a halved grid every part gets twice the first grid's slots
       per beat, 8 straight and 6 triplet (`assemble._halved_slots`, report.json's `parts.*.slots`): its 16ths and
       8th-note triplets are the halved grid's 1/32s and 16th-note triplets. On `sooth`'s first grid 16.7 % of the
       guitar's Expert notes (27.9 % of the bass's) sit on odd 16ths and 5.3 % (1.9 %) on 8th-note triplets. The
       lyrics get the same (no song with words halves yet). A part's offset is measured on the halved grid's beats
       with their midpoints (`assemble.offset_map`), whose 16ths are the slots the notes keep: on the halved map
       itself half the notes sit between its 16ths and the phases cancel. The natural-HOPO threshold (Clone Hero's
       65/192 beat) reads the halved grid as it reads the humans' charts at 77 BPM. The rules our code counts in
       beats read fewer there: the sustain floor (`quantize.SUSTAIN_MIN_BEATS`, 0.75 beat on Expert: 584 ms at 77
       BPM, 292 ms on the first grid) and the star power rate (about one phrase per 40 beats). Both fall under the
       humans' on `sooth` (below).
     - **The quantizer's triplet rule, one condition** (`quantize.SnapGrid.from_ticks`; outside the order's file
       list, approved by the orchestrator 2026-11-06). An off-beat onset leaned triplet only when strictly nearer its
       triplet slot than its straight slot. With 8/6 slots the midpoint of a beat is both (4/8 = 3/6), and a run of
       16th-note triplets plays it (the first grid's beat line), so no beat could go triplet. It now leans when the
       two slots are one line. On 4/3, 2/3 and 2/0 no off-beat line is shared, so nothing moves there (a test, and
       the golden diff below).
     - **Measured** [here, M6-06's stress runs: main a89d6a0 (after M6-05) against the branch 4b58f06, `--rerun
       bass,sections` both, 1 CPU take, `stress.py score` and `compare`: exit 0, no regressions]. `sooth`'s grid goes
       from 153.97 BPM (octave 1) to 77.03 BPM (octave 0.5; 689 beats from allin1's 689, confident share 0.682 →
       0.798, the guard's ratio 1.17):

       | `sooth` (primary / alt1) | before → after | the humans |
       |---|---|---|
       | beat F1 | 0.644 / 0.654 → **0.985 / 0.986** | 1.000 |
       | downbeat F1 | 0.278 / 0.281 → 0.000 / 0.000 (the kick's bar phase, margin 0.029); with M6-03's (merged): 0.297 / 0.297 → **0.989 / 0.989** | 1.000 |
       | guitar F1@50, Expert | 0.658 / 0.770 → 0.704 / 0.777 | 0.712 (alt1 against the primary) |
       | guitar F1@50, Hard / Medium / Easy (primary) | 0.655 / 0.594 / 0.439 → 0.721 / 0.674 / 0.542 | — |
       | bass F1@50, Expert / Hard / Medium / Easy (primary) | 0.692 / 0.825 / 0.842 / 0.634 → 0.710 / 0.855 / 0.883 / 0.693 | — |
       | guitar star power a minute | 3.89 → **1.89** (under the humans') | 2.33 / 3.23 |
       | guitar solo time overlapping alt1's (the primary has none) | 0.794 → 0.887 (IoU 0.602 → 0.728) | — |
       | guitar HOPO share; play-state agreement | 0.35 → 0.65; 0.56 / 0.67 → 0.60 / 0.45 | 0.55 / 0.39 |
       | guitar median timing error (ms) | 39.6 / 8.0 → 37.1 / 6.5 | — |
       | sustain share, guitar / bass (Expert sustains dropped: 27 → 217 / 45 → 218) | 0.14 → **0.05** / 0.15 → **0.07** | 0.07 / 0.14; 0.15 |

       `troop`, `pm2` and `break` keep every track's hash (`halving.why`: the density test doubles the first two;
       `break` reads 1.001). The seven references read 0.994–1.009 and are identical (the golden diff against main
       a89d6a0, `--expect none`, `--rerun bass,sections`: exit 0, every hash, count and score), so the quantizer's
       shared-line rule moves nothing on a 4/3 grid either. On the merged head against M6-03's golden run every
       song's results are identical again; that diff's only UNEXPECTED entries are its run-level drums flag on both
       runs (`beatgrid.py`, one of the drums engine's files, differs from the kept folders' commit: a false positive,
       the orchestrator's decision on M6-03). The guitar's offset, measured at the first grid's
       level, is 2.5 ms (0.3 before), the bass's 57.9 ms (56.0); 92 guitar notes take triplet slots (116 before).
       Two lines fall short (and the downbeats did until M6-03 merged):
       - **Star power** counts beats (§2.10, M6-01: about one phrase per 40 beats, the span counted at most at 160
         BPM), so at 77 BPM it halves, to under the humans' 2.33–3.23 a minute. The humans place more phrases per
         beat at this tempo. That is the phrase rule's, not the grid's.
       - **Sustains.** The floor counts beats too: 0.75 beat is 584 ms at 77 BPM, so both parts drop about eight
         times the sustains they did, and their sustain shares fall under the humans', which matched before. The
         humans at the same 77 BPM keep more, so it is our beat-counted rule, not the tempo. Both rules are one
         M5-99 item ("beat-counted rules at a slow tempo"), to measure on the 20-song set's slow songs, not on
         `sooth` alone (the orchestrator, 2026-11-07: no code change in this order).
       - **The downbeats.** With a kick on most 8ths, `bar_phase` on the halved grid has no margin (0.029), and
         alone it put every measure line off the humans' (downbeat F1 0.000; on the first grid half of them had
         coincided by chance). M6-03's vote of allin1's downbeats (step 4) runs on the grid this pass returns: on the
         merged head (b279d13, against M6-03's stress run, `--rerun bass,sections`) all 172 voting downbeats pick one
         phase (margin 1.000) over the kick's, and the downbeat F1 is 0.989 against both charts (0.297 at 154 BPM
         with the vote). Beat F1, every F1@50, star power and the sustain shares are as in the table; the solo time
         overlapping alt1's is 0.903 (0.824 on M6-03's run). `troop`, `break` and `pm2` keep every track's hash
         there too, and the references against M6-03's golden run (below).
   - **The halved grid's tempo shape** (M7-09) [code; here, M7-09's measurement (`docs/reports/M7-09-measure.md`,
     scripts in `eval/m7/m709/`) and its build's checks]. Started from allin1's beats, the halved grid followed them
     wherever the drums gave no evidence: with `start=`, `beat_grid` took the start beats unconditionally (no line
     was tested), its base was their LOESS, and where drum support ran out the free curve faded to that base, i.e.
     to allin1's own wander (`docs/reports/m7-video-review-check.md` section 3).
     - **What it did.** A 150 BPM rock ballad of the owner's (`ntl`, first grid a click at 150, halved to 75):
       its drumless intro warped 75 -> 86.9 -> 74.3 BPM (35 tempo markers; about 1.5 beats too many at 19-33 s),
       and 8 of the 42 guitar notes there sat off the 8th grid after the quantizer, against 5 of 447 elsewhere.
       The owner's own audio file of the shred song (`sooth`) charted its last 28 s at 160 BPM where both human
       charts stay at 77: that file's allin1 beats double there (the stress set's audio of the song does not).
       Neither warned: `tempo_check` runs in the halved fold, where 160 folds to 80, and `drift_ms` is recorded,
       not tested.
     - **The rule: the line test** (`beat_grid(line_test=True)`, which `assemble._halving_pass` passes). A robust
       straight line through the start beats, by their index and extended over the song from its first beat at or
       after 0 s, is the start grid unless the start beats find `TRACKER_MARGIN` (0.10) more confident share: the
       first pass's test of its line against its tracker, with allin1's beats as the tracker and `keep_line` not
       applying. When the start beats win, the grid is today's, beat for beat. When the line wins, the grid is built
       around it as the first pass's line is: click below `FREE_SHARE`, free above it, the drumless beats on the
       line. The halved grid's `stats["start"]` (report.json's `grid.stats.start`) holds the line's tempo, first
       beat and confident share, the start beats' share and the grid used, and the "tempo halved" warning says
       which ("the grid follows them" or "follows the straight line through them"). The doubling's start from
       allin1 (M6-05, above) does not take the test: its line already missed a tempo change there.
     - **The measurement** (main 6a8b1e8, in process from the kept folders, CPU, no engine; beat F1 against the
       humans with the scorer's 70-ms match):

       | halved grid | `sooth` / s02 / s04 beat F1 (primary) | `ntl` intro notes off the 8th grid | `ntl` tempo map |
       |---|---|---|---|
       | today (allin1's beats) | 0.980 / 0.748 / 0.956 | 8 of 42 | 74.3-86.9 BPM, 35 markers |
       | a: every other beat of the first grid | -0.453 / -0.218 / -0.099 | 0 of 41 | 74.5-75.2, 17 |
       | **b: the line test (built)** | **0.980 / 0.748 / 0.956 (identical, every chart and stretch)** | **0 of 41** | **75.0, 1 marker** |
       | c: allin1's curve faded to the line where the drums are silent | -0.091 / -0.445 / -0.078 | 8 of 41 | 72.1-78.0, 29 |

       On `sooth`, s02 and s04 allin1's beats win the test (the line's share is more than 0.10 under theirs), so
       b is today's grid; on `ntl` the line wins (0.549 against allin1's 0.578) and its guitar's 8th-level phase
       concentration over 0-35 s rises from 0.176 to 0.269. On the owner's `sooth` file (simulated: the stress
       audio with that file's chart beats standing in for allin1's) b is today too: allin1's beats win there, and
       the tail stays at 160 BPM. a loses because the first grid slips a line on `sooth` (the parity flips, above).
     - **The warning: the halved grid back at the first grid's tempo** (`assemble.first_tempo_windows`). Per 20-s
       window every 5 s (`HALVED_TEMPO_WINDOW_S`, `HALVED_TEMPO_HOP_S`), the halved grid's median beat period over
       the first grid's, from each one's beats in the window (4 or more each): 2 where the halved grid holds its
       tempo. Within 10 % of 1 (`HALVED_TEMPO_BACK`) the window is flagged; overlapping windows merge into spans,
       and a kept halved grid warns once per span "the halved grid runs at the first grid's tempo at X-Y s: check
       sync". report.json's `octave_stats.halving.first_tempo` holds the windows (start, end, ratio), the spans and
       the parameters, whenever a halved grid was built. It flags the owner file's outro (510-545 s, on the
       measurement's simulation) and s02's 225-300 s (ratios 0.997-1.054; the build's check), where s02's own human
       charts disagree by an octave (the primary at 69.6 BPM, alt1 at 140.2), and nothing on `sooth`'s stress
       audio, s04 or `ntl`. It warns and changes nothing:
       halving such a window is M8's, with more songs whose audio ends that way (M5-99).
     - **Not built** (the orchestrator, 2026-11-08, on the measurement): `tempo_check` at the first grid's fold
       (it caught neither fault: the 160 BPM tail doubled is 320 against a 160 window, under the margin), and a
       warning on `drift_ms` p95 over two beats (it fires on 10 of 24 golden and stress runs, s06 and s07 above the
       owner file: on a tracker grid it measures the song's distance from a straight line, not an error).
     - **Checked** (the build against main c32f750, in process on the kept folders as the measurement ran:
       the first grid, `_octave_pass`, allin1's downbeats). `sooth`, s02 and s04: beats and downbeats identical
       (689, 476 and 350), allin1's beats winning the test (the line's share 0.330, 0.152 and 0.204 against their
       0.807, 0.574 and 0.871), every grid stat the same. `ntl`: the line, click mode, one tempo marker at 75.0
       BPM (main 35, 74.3-86.9), 0 of 41 guitar notes off the 8th grid in the intro (main 8 of 41; 4 of 448
       elsewhere, main 5), and the halved fold's tempo-check window gone.
     - **A limit of the line.** It is fit by index, so start beats that gain beats over a large share of the song
       pull it off the body's tempo (a made-up click with 2 beats gained over its first 30 s: at 120 s the line
       holds 75.0 BPM; at 90 s it reads 76.0 and the start beats win the test). The test then keeps the start
       beats, today's grid: never worse than before, but not fixed.

8. **Beats an engine gives** (the new engine's order 1) [code; `--engine fretformer3` sets the keys]. A part written by an
   engine that finds its own beats (Fretformer 3) already sits on exact fractions of those beats, and a grid of ours
   under it only moves its notes. So the config may name a `beats` file, `{"source", "beats", "downbeats"}` in seconds
   of the input, and mark that engine's parts `"place": "given"`. Without the two keys nothing here runs, and
   assemble.json and report.json have no field for it.
   - **The grid is the file's beats** (`assemble.given_grid`): steps 1 to 3 and the octave pass do not run, nor does
     anything test the notes' density. The list usually ends some seconds before the audio (0.6 to 14 s on 24 songs);
     it goes on at its last period, without a warning. An unreadable file, under two beats, beats out of order or a
     first beat not at 0 is an InputError, and so is `beats` beside a setting of the beat finder.
   - **The bar phase** is the one most of the file's downbeats vote for, then allin1's by step 4's rule, the file's
     phase in the kick's place. The meter stays 4/4.
   - **The lead-in keeps the beats before the first bar line** (`_given_lead_in`): step 6's `plan_lead_in` spaces them
     evenly, but this part can have notes there. A bar is filled up in front of them instead.
   - **A part with `"place": "given"`** keeps each note's position in the beat, to the tick, and its sustains' ends
     (`_place_given`): no slots, no offset, no tap rule and no fast-chord rule (§2.6). The chord limits, the shortest
     sustain, the spacing, the trim where the stem is silent (§2.8; off for the new engine's parts), the clip at the
     audio's end and the final check stay. Its source must be on the same beats, within 1 ms, or it is an InputError.
   - **Every other part** (ADTOF's drums) snaps to 8 straight and 6 triplet slots a beat, always, with its own offset
     measured on these beats: nothing tested whether the beats are slow for its notes.
   - **Lyrics** take the coarse slots (§2.15) when the beats run at twice allin1's rate (`given_lyric_octave`:
     step 7's halving statistic, 2 within 10 % over at least 16 of allin1's beats); without those beats, when the
     median tempo is over 185 BPM.

**Whole-song runs tonight** [here, beatgrid run].

Test song, against the guitar audit's 800 local drum beats (rising-edge picker, found within ±60 ms of the rigid grid):

| grid | markers at 0.003 | median signed (ms) | p95 \|dev\| (ms) | p95 \|dev − median\| (ms) |
|---|---|---|---|---|
| `beatgrid` free (chosen) | 81 | −16.6 | 50.7 | 44.6 |
| `beatgrid` click (forced) | 1 | −16.6 | 57.6 | 43.7 |
| STRUM's line [here, guitar audit] | 1 | +14.5 | 34.7 | not computed |
| rigid 142.0009 BPM line [here, guitar audit] | — | −6.7 | 47.9 | not computed |
| human maps, two references (calibration) [here, guitar audit] | — | −14 to −18 | 31.9–33.4 | not computed |

- `beatgrid` meets the human median, but its p95 |dev| is above both straight lines. p95 |dev| mixes offset and spread, so M1 scores spread about the median.
- How much of the spread comes from the two detectors disagreeing (the audit's rising-edge picker against `beatgrid`'s envelope peaks) is unmeasured.
- The v1-style drift test would have called this song click (drift p95 22.2 ms against its 30 ms threshold) [here, beatgrid run].

Four Harmonix references: summed original drum stems, no hints, no Beat This start. On all four the internal tracker won the start ("no straight line fits"), so the mode is free.

| song | our beats within 70 ms of a human beat | median ours − human (ms) | p95 \|dev\| (ms) | our downbeats within 70 ms of a human bar line | bar-phase margin | markers (human) |
|---|---|---|---|---|---|---|
| All the Small Things | 1.00 | +3.0 | 12.4 | 0.00 | 0.013 | 67 (94) |
| Take Me Out | 0.836 | −3.0 | 145.4 | 0.03 | 0.0026 | 83 (108) |
| Creep | 0.997 | −0.4 | 19.8 | 0.99 | 0.263 | 87 (129) |
| Lucretia | 0.263 | +2.5 | 306.7 | 0.66 | 0.076 | 104 (92) |

- The share within 70 ms is not `score.py`'s beat F1, and a grid at half tempo would still score 1.0 on it.
- The −22 ms offset was calibrated on All the Small Things and Take Me Out, so their medians are in-sample; Creep's is not.
- Kick-on-1 bar phase failed on 2 of 4 (All the Small Things, Take Me Out). Both margins are far below 0.15, so both were flagged uncertain, as was Lucretia's [code]. The flag, not the kick phase, must drive review (§2.4).
- Take Me Out's 0.836 came from its 142 BPM intro, gridded at 104 BPM by one global period. With the local periods
  (step 1) it is 0.986, within 0.02 of autochart's beat F1 there (0.99); the share is still not `score.py`'s beat F1
  [here, review].
- The other three rows are bit-identical after the review [here, review].

**Goal 2:** Beat This! proposes and `beatgrid` refines.
1. **Activations.** Beat This! 1.1.0 `final0` (MIT, 81 MB) on the whole mix, giving 50 fps beat and downbeat logits. Use CUDA with float16 if available; on CPU, process 40 s windows.
2. **Peaks.** A logit > 0 that is the maximum within ±3 frames, refined to sub-frame time with a parabola.
3. **One metrical level, the musical pulse.** Fold inter-beat intervals to the octave of the median. Then choose the octave whose beat is the pulse, as Goal 1's step 7 does: a fold into a fixed range has no basis in charting practice (the charting-conventions report, section 11 item 1). Charters chart the musical tempo (Magma's 40–300 BPM) and force the HOPO states; every rule counted in beats or ticks only comes out right at that pulse. The UI offers ×2 and ÷2.
4. **Octave control** (comparison): one global metrical level, and rejection of runs at half or double the global period, measured against the global period. A 9-beat local median of raw intervals, which is what autochart compares against, fails inside long runs. The downbeat is not set here: the Viterbi owns it (§2.4).
5. **DP decoder:** v1's, the one behind the F 0.989 below.
   - Score = activation − 100·log2(gap / local period)²; predecessors searched 0.6–1.6 periods back; edges with activation < 0.2 trimmed.
   - Local period: a 9-interval median filter over intervals already folded to the global octave (step 3), interpolated to every frame. Folding first keeps a half-tempo run's intervals at the global period, which avoids the failure in step 4.
   - `beatgrid.track_beats` is a different decoder: −100·ln(gap / period)², predecessors 0.5–2 periods back, one
     global period or one per frame from `local_periods` (Goal 1, step 1) [code]. Since log2² ≈ 2.08·ln², its penalty
     is about half of v1's. It runs today only on the onset envelope; on Beat This activations it is [untested], and M2
     can compare the two.
6. **Refine** with `beat_grid(start=...)` [code], after three changes [untested]:
   - With `start=` alone, `beat_grid` fits no straight line and always returns free mode (`use_tracker` is true), so step 7 cannot run. After refining, fit `robust_line` to the refined beats and run step 7's tests on both paths. (Since M7-09, `line_test=True` fits a straight line through the start beats and tests it against them as the first pass tests its line against its tracker; Goal 1's halving pass uses it, Goal 1 step 7.)
   - With too little evidence (a drumless song, a weak bass or guitar stem) it raises `InputError` (a `ValueError`). Return the start beats unrefined with a "low-evidence" flag instead.
   - Refining on bass or guitar onsets when there are no drums (critique G3) is the caller's choice of stem today (the module docstring says "or the mix"), and `ONSET_TO_BEAT_MS` (−22 ms) was calibrated on drum-stem envelope peaks only. Calibrate it for bass and guitar onsets, or disable it there.
     Inside a song that has drums, drumless beats already follow a second stem calibrated on the same song (Goal 1,
     step 3), so this concerns only songs with no drums at all.
7. **Click or free** (needs step 6's first change).
   - Free when ≥ 60 % of beats have confident drum evidence.
   - Otherwise click, but only after also checking the maximum residual and the longest run of residuals, and allowing free islands inside click mode, which are flagged in the UI (critique G4).
   - The user can override.
   - Free islands are not in `beatgrid` yet [untested].
8. **Fallbacks:** the `small0` checkpoint only behind a "fast" switch (it went to half tempo on every test-song excerpt [here]); manual BPM and ×2/÷2; low-activation regions flagged for review.
- **Cost:** Beat This on CPU 34–45 s per song on 2 threads [here, v1]; on GPU a few seconds [doc]; post-processing about 1.3 s [here, v1]. On the 4070 [untested].

**Not chosen:**
- v1's p95-drift test (click if p95 ≤ 30 ms). The test song passes it at 22–23 ms, yet a straight line misses its drummer (evidence below). `beatgrid` still reports it as `stats["drift_ms"]` [code].
- One tempo marker (STRUM).
- autochart's fine-tuned Beat This.
- librosa `beat_track` (chartgen's choice; F 0.35–1.0, frequent off-beat locks [here]).
- madmom or BeatNet (no Windows wheel; numba pin). allin1 pulls madmom-infer instead, a py3-none-any wheel (§4.3).

**Evidence:**
- **v1's prototype** [here, v1]: test song median 5.9 ms, p95 8.3 ms, 1 marker at 142.0009 BPM. These are residuals of drum-stem onsets matched inside shrinking 45 / 30 / 20 ms windows, in v1's convention (grid on the drum attacks, no offset) [inference from `tempomap_proto.py`], so they are not comparable with the audit yardstick above or with M1. Also: Kimochi Warui at the chart's exact 106.999 BPM; IaSg14's 851-marker chart in free mode at F 0.999, median 11.0 ms; level fold + DP F 0.989 vs 0.725 for Beat This + madmom DBN on the test song.
- **The tools on the six references** [here, 5070]:

  | tool | markers (human mean 112) | beat F1 mean | per song: Kimochi, Drunk Drivers, Take Me Out, All the Small Things, Lucretia, Creep |
  |---|---|---|---|
  | autochart | 337 | 0.87 | 0.99, 1.00, 0.99, 0.97, 0.29, 0.97 |
  | chartgen | 55 | 0.77 | 0.91, 0.77, 0.83, 0.97, 0.27, 0.86 |
  | STRUM | 1 | 0.46 | 1.00, 1.00, 0.12, 0.27, 0.26, 0.09 |

  Lucretia's human chart has 18 time-signature events, i.e. 17 changes, including eight 15/16 bars that x/4 meters cannot represent [here]. It is an outlier for every tool and is reported separately.
- **The tools on the test song,** against the 800 local drum beats found within ±60 ms of the rigid grid [here, guitar audit]:

  | grid | median signed (ms) | p95 \|dev\| (ms) | beats > ¼ beat off | bar line |
  |---|---|---|---|---|
  | autochart (668 markers) | −15.6 | 128.0 | 43 (half tempo at 67.2–89.6 s and 218.5–230.3 s) | on the snare from 90 s |
  | chartgen (81) | +33.1 | 163.5 | 60 (off-beat at 319.1–339.8 s) | one beat before the kick |
  | STRUM (1) | +14.5 | 34.7 | 0 | on the kick |
  | rigid 142.0009 BPM grid | −6.7 | 47.9 | 0 | on the kick |
  | human maps on two references (calibration) | −14 to −18 | 31.9–33.4 | — | kick on beat 1 |

- **Phase conventions agree once the detector is named.**
  - Human maps sit 18.2 and 13.5 ms before rising-edge drum onsets [here, guitar audit].
  - They sit 24.1 and 20.4 ms before `beatgrid`'s envelope peaks (same two songs; `beatgrid.py` docstring; not re-checked) [here].
  - ADTOF hits sit −1.5 to −6.8 ms from Harmonix human notes on 4 songs [here, ADTOF test].
  - `beatgrid`'s median offset to the human beats is −3.0 to +3.0 ms on three references (two of them in-sample) [here, beatgrid run].
- **What matters for notes:** the metrical level, not marker count or a few ms of jitter [here, claims audit].

**Confidence:** Goal 1 medium-low: the method fits a constant-tempo 4/4 song and meets the human median, but its p95
spread on the audit yardstick is above both straight lines, and no `score.py` score exists. Goal 2 low: no Beat This
start has been tried, the bar phase failed on 2 of 4 references, and Lucretia has long stretches off the human beats
(Take Me Out's were fixed by the local periods).

**Would change it:**
- `beatgrid` beat F1@70 more than 0.02 below autochart's on any reference (Lucretia reported separately); Take Me
  Out's share within 70 ms is now 0.986 (step 1), so it no longer suggests this;
- median(beat − nearest ADTOF kick or snare) outside +1.5 to +6.8 ms ± 5 ms (§5.6, task 2);
- the detector-offset measurement (M1a) showing that the spread belongs to the yardstick, not to the grid;
- free maps causing trouble in the Moonscraper polish or the playtest.

### 2.4 Meter
- **Goal 1:** 4/4 throughout, with the bar phase from allin1's downbeats where the sections file holds them (`beatgrid.with_downbeats`, §2.3 step 4, M6-03), else from kick vs snare energy (`beatgrid.bar_phase`): phase 0 on the test song either way, the kick's at margin 0.616 and allin1's vote at 231/0/0/0, margin 1.000, the margin report.json's `grid.downbeat_margin` and the summary give since M6-03 (§2.3 step 4) [here, M6-03's measurement].
- **Goal 2:** v1's downbeat/meter Viterbi on Beat This downbeat logits **decides** the bar lines; the kick phase only cross-checks [decision].
  - States: (meter 2–7, position in bar). Per-bar −log prior {4: 0, 3: 1.5, 2: 4, 6: 4, 5: 5, 7: 5}; meter-change cost 12.
  - x/4 only in this version. Time signatures are placed at beat indices, so `misalignedTimeSignature` cannot happen [here, critique verdict].
  - Flag "check time signature" when the Viterbi and the kick phase disagree, when `beatgrid` flags its bar phase uncertain (margin < 0.15), when the downbeat contrast is low, or when the 28-beat comb test finds sustained non-4/4 meter.
  - Why the kick phase cannot decide alone: tonight it put the bar lines off the human ones on All the Small Things (0.00 match) and Take Me Out (0.03), both with margins far below 0.15 (§2.3) [here, beatgrid run].
  - Code: `beat_grid` hard-codes 4/4 downbeats from the kick phase and takes no external downbeats [code]. Add a downbeats/meter input, or replace `grid.downbeats` after the Viterbi.
  - The ternary-level test and 6/8 and 12/8 signatures come in M5 (§8). They also need `tempo.py` changes: `TempoMap.from_beats` writes only x/4 signatures [code].
- **Evidence:**
  - test song: 242 bars of 4/4, downbeat on beat 0 [here, v1];
  - from 60 s on, 87–98 % of kick-band energy falls on grid phase 0 and 63–78 % of snare-band energy on phase 2 [here, guitar audit];
  - STRUM's bar lines sit on the kick, autochart's on the snare from 90 s;
  - downbeat F is 0.99–1.00 on 4/4 songs and 0.45–0.67 on Money (7/4); the comb test got 33 of 59 7/4 windows right [here, v1];
  - kick-on-1 on four Harmonix references: downbeat match 0.00, 0.03, 0.99, 0.66 (All the Small Things, Take Me Out, Creep, Lucretia) [here, beatgrid run].
- **Fallback:** 4/4 throughout; the user edits time signatures in the UI.
- **Confidence:** high for Goal 1, low for odd and compound meters. **Would change it:** a non-4/4 bar heard in the test song; downbeat F on the M2 references with time-signature changes (Lucretia has 17) falling well below the 4/4 songs'.

### 2.5 Sections
- **Goal 1, as built:**
  - The test song's sections come from allin1's segments (v1's fold-0 result) through
    `sections.sections_from_segments` and the naming rules below: 26 sections, inside v1's target of 20–30 after
    splitting [code; here, v1; here, review].
  - An imported chart's sections (`sections: "from:<part>"`, e.g. autochart's 10 names: Intro 1, Verse 1–4, Chorus 1,
    Bridge 1, Section 1–2, Instrumental 1) are snapped and merged under 4 measures the same way, but not split:
    `sections_from_chart` takes no `split_over` or `split_into` yet [code].
  - The earlier plan, the boundaries where autochart and STRUM agree (about 43–44, 90–91, 110–112, 167 and 207–208 s)
    [here, guitar audit], is not implemented.
  - autochart's names include no Solo. Its solos are `E solo` spans, which assemble drops; ours replace them (§2.10).
- **Goal 2:** allin1 through all-in-one-infer 3.1.0 (or the original allin1 1.x), with librosa as the fallback.
  - **Built** (`engines/sections.py` [code]). allin1 runs in its own Python (`$SONGCHARTER_ALLIN1_PYTHON`, or
    songcharter's own Python when it has the package; user-site and PYTHONPATH installs count), through
    all-in-one-infer 3.1.0 or the original allin1 1.x, behind a process boundary. Fold 0 on every device (the
    decision below; before M6-10 the `harmonix-all` ensemble on CUDA), a model asked for in its place. Otherwise the
    librosa fallback, with the reason recorded in `engine.json`.
    - CUDA: the probe runs a CUDA kernel (`is_available()` is also true on a GPU the torch build has no kernels for).
      A failed CUDA run is redone on the CPU with the same model, in a fresh process, so the CPU's memory check
      (Memory, below) applies to it: with device auto after any failure, a kill included; with device cuda only
      after CUDA ran out of memory. engine.json records the fallback ("CUDA ran out of memory (...); analysed on the
      CPU", or "the CUDA run failed (...); ..."). A run that times out is not redone [code; untested on a GPU]. Until
      v0.5.0's gate review the runner redid an out-of-memory on the CPU in its own process, which nothing checked
      against MemTotal and which kept the CUDA run's host memory. The pipeline asks for auto also when the user asks
      for CUDA, since allin1's own Python may have none, and warns when allin1 then ran on the CPU [code].
    - **The beat decoder** (after v0.5.1). allin1 decodes its beats with madmom's Viterbi, over two models of 11,157
      and 14,876 states. madmom-infer 0.2.0's keeps the density and the back pointer of every state at every frame:
      12 bytes each, 17 MiB a second of audio. The runner puts its own in its place (`allin1_runner.viterbi`), which
      looks the densities up a frame at a time and keeps a back pointer only for the states with several predecessors
      (180 and 240). It gives the same path and the same log probability to the last bit [here, both models on the
      activations of four reference songs and of a joined 9:15 one, the voice silent, and on ties, NaN and impossible
      inputs], and the same segments, beats and downbeats. It replaces exactly madmom-infer 0.2.0's, the version
      packaging/allin1/uv.lock pins; any other version, and the original allin1's madmom, decode with their own. The
      probe and engine.json name it (`allin1.decoder`). At 9:15, 3 threads: the runner's peak 10,336 -> 4,184 MiB, its
      time 170 -> 60 s [here].
    - **Memory** (M8-05, from M8-03 part A's numbers [here, 24 kept songs on the CPU], and the runner's own decoder
      above). allin1's own peak is 356 MiB + 6.9 MiB a second of audio (about 0.4 GiB a minute; residuals −18 / +20
      MiB) [here, six runs of 2:55 to 22:00, the longer ones joined songs]. With its library's decoder it is 354 +
      17.4 MiB a second (about 1 GiB a minute; residuals −233 / +202 MiB), and the process tree while it ran was
      853 + 20.4 MiB a second, as the pipeline held the mix and six stems. Since M8-05 the pipeline
      hands them to the engine alone (`SongArrays`), which lets them and the int16 payload go once the runner's input
      bytes and the key are made, and reads them again from decode.wav and the stem WAVs after (the separation cache's
      own read: the same float32 samples; 1.1–1.3 s with a warm page cache, only after a run that was not cached): 0.16
      GiB a minute less, a tree of 853 + 17.7 MiB a second [code; M8-03 A-b], or 855 + 7.1 with the runner's own
      decoder. The skip takes the line of the decoder the probe names. Before a run on the CPU that tree plus
      a margin (the child line's largest residual and 1 GiB) is compared with MemTotal (fixed per PC; never
      MemAvailable, which changes from run to run). Swap is not counted: allin1 deep in swap was never measured and could run for hours, worse than the librosa fallback. When it does not fit, allin1 is left out at once, instead
      of being killed minutes later. A runner ended by SIGKILL is reported as stopped, most likely for memory, with
      the song's need. For these and every other failure the pipeline records a `fallback` from allin1 to librosa,
      which the page shows as a banner in plain words: the memory sentences, "allin1 did not finish in time", "allin1
      is left out on this PC to save memory" (WSL under 11 GB) or "allin1 is not installed", else "allin1 failed (the
      diagnostics zip has the details)", then what the simpler analysis costs (the bar lines and the tempo's halving
      test; plainer section names). Paths, commands and exception text stay in the warning, pipeline.json and
      engine.json [code]. **On CUDA nothing is checked before the run**, whatever the song's length: allin1's host
      memory there was measured once (the whole tree at 11.09 GiB on the 6:52 test song, before M8-05 let the arrays
      go; M8-00 section 6), not as a line, and the owner's GPU check at v0.5.0's gate reads it. So a long song's CUDA
      run may be killed, or swap and run slowly, for up to the run's hour (then librosa: "allin1 did not finish in
      time"). A CUDA run that runs out of memory, fails or is killed goes to the CPU (CUDA, above), and that run is
      checked like any other: a song past the line then charts with the librosa sections and the memory sentence on
      the page, at once [code; the real runner on a stand-in package whose model runs out of CUDA memory (v0.5.0's
      gate review); untested on a GPU].
      - The longest song that fits, with the arrays let go and the margin, by MemTotal: 19:34 for 10.2 GiB (WSL's
        11 GB); about 22 minutes for a 16 GB PC's WSL 12 GB (21:58 for 11.2 GiB, 23:10 for the 11.7 GiB such a WSL
        reports). With the library's decoder: 7:52, 8:50 and 9:19. No run was longer than 22:00. doctor names its
        PC's own figure, on the CPU lane only: on CUDA the figure bounds only the CPU run after a failed CUDA run,
        and a longer song still gets allin1 when the CUDA run succeeds, so there it would read as a limit the PC does
        not have. A quick report (no probe) names none either, since the figure depends on the decoder.
      - Chunking the network (windows of 120, 180 or 240 s, 30 s overlap, a linear crossfade of the frame logits)
        was measured and not built: no window met the chunk bar, and the child's peak did not fall, since madmom's
        DBN beat decoder still ran on the whole song (M8-03 A-c), before the runner had its own. What is left of the
        peak now is the network's.
  - It is fed our cached stems, folded from 6s, as the int16 arrays allin1 reads from Demucs-written WAVs.
    `allin1.analyze()` is not called, so `keep_byproducts` no longer matters.
  - all-in-one-infer 3.1.0 and allin1 1.1.0 (with v1's pure-PyTorch NATTEN shim) gave byte-identical fold-0
    segments, beats and downbeats on the test song and Take Me Out [here, sections engine run].
  - 6s-folded vs ft stems on the test song, fold 0, against v1's ft-stem result: boundary F 0.865 at ±1 s and ±3 s,
    labels agree on 0.770 of the time [here, sections engine run]. The same ft stems through the engine: F 0.895,
    labels 0.925. The rest is the ft "other" stem (peak 1.115) being rescaled about 1 dB, as Demucs's own WAVs would
    be: allin1 is that sensitive to stem level [here, sections engine run].
  - **M2 row 7, measured** [here, sections engine run]. Five references with human sections (Kimochi Warui's chart
    has none). Boundaries snapped by assemble's rules to the reference tempo map; boundary F at ±1 s / ±3 s:
    - fold 0: 0.626 / 0.718
    - ensemble: 0.592 / 0.714
    - librosa: 0.455 / 0.524
    - Before the rules, F at ±3 s: fold 0 0.707, ensemble 0.757, librosa 0.510.
    - Sections after the rules: fold 0 52, ensemble 56, librosa 62; the human charts have 61.
    - fold 0 − librosa: +0.20 at ±3 s (95 % bootstrap over the 5 songs [+0.03, +0.37]).
    - ensemble − fold 0: −0.004 [−0.07, +0.05]. The ensemble buys nothing measurable here.
    - Lucretia is in the Harmonix Set, so it is in fold 0's training data. Without it: fold 0 0.600 / 0.716,
      librosa 0.372 / 0.459.
  - **Decision:** allin1 by default, fold 0 on the CPU and on CUDA, librosa only as the fallback. M2 chose the
    ensemble for CUDA, as planned, and left fold 0 there open (§9 Q29). After the rules, the ensemble measured no
    gain over fold 0 (−0.004 at ±3 s, CI [−0.07, +0.05]; −0.034 at ±1 s, CI [−0.14, +0.06]). Its raw boundaries are
    slightly better (+0.05 at ±3 s, CI [+0.006, +0.096]). The CUDA path is untested.
    - **Fold 0 on CUDA too** (M6-10, from v0.3.0's gate review). Since M6, allin1's beats and downbeats set the grid,
      not only the sections: the bar phase (`with_downbeats`, §2.3 step 4), the doubled grid's start
      (`allin1_start`) and the halving test (`halving_test`, §2.3 step 7). Every measurement of those rules read fold
      0 on the CPU (the golden and stress runs' 11 cached results). On a 150-s clip of a 200 BPM stress song the
      ensemble's beats run at twice fold 0's rate (361 beats at a median 193.6 BPM, against 249 at 100.0), which would
      turn `allin1_start` from used to refused and the halving test's ratio from 1.00 to 0.52; on the other three
      stress songs every M6 decision came out the same, and no chart was shown to change [here, the gate review's
      comparison, allin1's CPU]. So CUDA runs what the gate measured; `Settings.model` still takes the ensemble. The
      install still fetches its 8 folds (11.2 MB, §4.2).
  - **In the pipeline** [here, pipeline run]: all-in-one-infer fold 0 gave the same segments as the sections engine
    run on both songs, so 27 sections on the test song and 12 on Take Me Out after the rules. Its runner peaked at
    7.8 GB RSS on the test song and 4.8 GB on Take Me Out, the largest process of the pipeline (§7).
- **Naming rules** (v1's, as `sections.py` implements them) [code]:
  - drop allin1's "start" and "end"; snap each segment start to the nearest measure start (ties to the earlier one);
  - merge a segment under 4 measures into the one before it (the first into the one after it), shortest first
    (`SECTION_MIN_MEASURES`);
  - merge, then split, per run: consecutive segments with one label form one run, and a run over 16 measures splits at
    even measure positions into round(length / 8) parts (`SECTION_SPLIT_OVER`, `SECTION_SPLIT_INTO`; a verse of 18 + 10
    measures becomes four parts of 7). Human median section length is 12–17 s;
  - name in Title Case ("inst" as "Instrumental"): a label that occurs more than once is numbered ("Verse 2"), one that
    occurs once is not ("Bridge"), and the parts of one run are lettered ("Intro A", "Solo 3B"); write as
    `E "section …"`.
- **librosa fallback** (built, numpy/scipy/librosa only): Laplacian segmentation on beat-synchronous CQT and MFCC.
  The cluster count is the one whose segments, after those under 16 beats merge, come closest to one per 25 s of
  music; 15 and 20 s scored worse (in-sample). `beats=` takes a beat list (times outside the audio are dropped); the
  pipeline passes none, so librosa's own tracker runs [code].
  - Names: no vocals (vocal stem below −20 dB against the mix) at the ends gives Intro and Outro. Elsewhere no vocals
    gives Solo when the guitar stem is ≥ 2 dB above its median, Break when the mix is ≥ 6 dB under its median, else
    Instrumental.
  - Of the clusters with vocals, the loudest one that repeats is the Chorus, a single one between choruses the Bridge,
    the rest verses.
  - Label agreement with the human names: 0.475 (fold 0: 0.615). The naming is untested.
  - Assemble's merge-then-split erases its boundaries between consecutive segments with one label (Take Me Out: F at
    ±3 s 0.571 raw, 0.385 after the rules) [here, sections engine run].
- **Evidence:**
  - The published All-In-One figures (0.740 / 0.596 / 0.730: accuracy, boundary F@0.5 s, F@3 s) are for the 8-fold ensemble, in-domain on Harmonix [doc] (critique E7). A single fold should do worse.
  - SongFormer publishes 0.807 / 0.696 / 0.780 [doc].
  - v1, one song: librosa scored F@3 s 0.80 (k = 8) and 0.70 (automatic k) against IaSg14's 24 sections [here, v1].
    On the five M2 references the built fallback scores 0.524 after the rules (above).
  - v1: allin1 and librosa agree only at F 0.65 on the test song [here, v1].
- **Cost** [here, sections engine run; 2 threads, dev container]:
  - all-in-one-infer fold 0: 54–79 s per reference song, 107 s for the test song (inside the pipeline run: 118.7 s
    for the test song, 70.2 s for Take Me Out [here, pipeline run]).
  - allin1 1.1.0 + shim: 22 s (Take Me Out) and 37 s (test song). all-in-one-infer's attention and madmom-infer are
    about 3x slower.
  - Ensemble on the CPU (allin1 1.1.0): 63–148 s.
  - librosa: 2–8 s.
  - On GPU, the ensemble processed 10 songs (33 min of audio) in 73 s on an RTX 4090 [doc].
- **Confidence:** medium-low (5 references, n = 5 bootstrap, Lucretia in allin1's training data). **Would change
  it:** section scores on the M2 row-8 set; the friend's feedback in practice mode; fold 0 on a GPU disagreeing
  with the CPU's; the 6s-vs-ft comparison on more songs than the test song (F 0.865 there).

### 2.6 Grid snapping (the quantizer)
The quantizer is the only place where seconds become ticks (Resolution 192). It exists as `quantize.py` [code]; this section is its design, and §2.0 lists where the code still differs.

1. **Remove each source's offset first.**
   - STRUM: add back its audio trim, read per song from STRUM's log or meta (`phase_offset_ms`: 69.7 ms on the test song, 300.1 ms on Take Me Out) and passed to the importer as `time_offset` [here, 5070 logs]. That the trim causes STRUM's lateness is an inference (comparison).
   - Then the quantizer removes each instrument's offset measured against our grid (`estimate_offset`, from the circular mean of note phases, applied when the phases make it certain) [code]. On the test song [here, quantizer check]:

     | source | offset vs a grid from the audit's local drum beats (−16 ms) | offset vs the rigid line |
     |---|---|---|
     | STRUM drums | +32.3 ms | +21.0 ms |
     | STRUM bass | +35.0 ms | +20.5 ms |
     | ADTOF drums | +3.3 ms | −8.2 ms |
     | autochart guitar | +0.8 ms | −9.2 ms |

   - The audits' +33.9 ms (drums) and +22.6 ms (bass) against their proxies are diagnostics only; the applied value is the quantizer's estimate against our own grid.
   - **A shuffle's offset is read at the 1/12-note level** [here, the shuffle-swing order: made-up parts and rendered
     audio; no real shuffle charted yet]. Swung 8ths sit at 2/3 of the beat, which the 16th-note phases read as a part
     18 to 29 ms early (92 to 128 BPM, no real lag); moved by that, they left their triplet slots for the 3/4. Within
     a 1/12 (a third of a beat) 0, 1/3 and 2/3 agree, so that level gives the offset when it passes two tests:
     - Its concentration c12 is more than 0.05 (`QuantizeRules.offset_triplet_margin`) above c16^(9/16), c16 the 16th
       level's. The power is what notes on beat lines alone show: jitter lowers a level's concentration by
       exp(-k²·const), k lines a beat, so against c16 itself plain quarters at 200 BPM with 10 to 15 ms of jitter passed
       the margin (c12 up to 0.19 above), and a lag past half a 1/12 (50 ms there) then came out with the wrong sign.
     - Moved by it, the part snaps with at most 3/4 (`offset_triplet_fit`) of the mean squared error it has under the
       16th level's offset, or with no larger one that is within 20 ms RMS (`sigma_s`). Without this test a **light
       swing** (upbeats at about 0.585 to 0.61 of the beat, which have no slot) went from the 1/2s it had to a mix of
       1/2 and 3/4: at 80 BPM and 0.59, 97 ms from where they were played against 68.
     - A lag past half a 1/12 can still come out on the wrong side of zero. The offset a 1/12 across zero is taken when
       it puts more than 1.5 times as many onsets on beat lines (`offset_beat_ratio`) and is itself within
       `max_offset_s`, possible above 167 BPM only. That settles quarters with triplet or swung beats, not a pure
       shuffle or 12/8, which look the same either way (wrong from about 50 ms late or early at 200 BPM); a shuffle with
       half its downbeats left out can be moved wrongly from 45 ms.
     - The part's own rules do not reach a chart here: `assemble._offset` measures with the default rules, so the
       bass on a doubled grid, which has no triplet slots (below), can have its offset read at the 1/12 level too. On
       made-up parts that changed a shuffle's offset only (nearer the true one; half its notes are off either way). Where
       the part's own rules are passed (`quantize_part` and `quantize_song` measuring for themselves), a part with no
       triplet slots stays at the 16th level.
     - Pure shuffles, 90 to 140 BPM, −5 to +20 ms of lag, 5 ms of jitter, 360 runs: notes more than 20 ms off 28.7 %
       before, none after; at 10 ms of jitter 28.2 % and 1.7 % (worst run 3.3 %; on other seeds up to 5.2 %). The bass
       engine on two rendered shuffles: 0 of 218 swung notes on the 2/3 before, all after.
     - Swings of 0.55 to 0.62 at 70 to 140 BPM: the upbeats end no further from where they were played than at the 16th
       level (at most 0.2 ms in any cell of tempo, swing and jitter), and nearer from about 0.615 at 70 BPM, 0.61 at
       80 and 0.60 at 100 and up. They still have no slot of their own, and nor do swung 16ths: at 0.60 to 0.62 under
       100 BPM they are a mix of slots before and after.
     - Straight 8ths, 16ths, gallops, 3-3-2, dotted and 8ths with triplet beats keep the same offset to the bit. On the
       six references' guitar and drum stem onsets, engine onsets (bass and drums, five songs) and human Expert charts,
       every offset is unchanged and the nearest lies 0.36 under c16^(9/16), so 0.41 from flipping.
   - Hits then snap to the beat slot they belong to, and the final timing follows our grid's convention.
2. **Grid per beat** (the code's):
   - every beat is straight (1/16 slots) or triplet (1/12 slots: 8th-note triplets); a beat goes triplet only inside a run of notes that fits triplets clearly better;
   - a note snaps to the nearer slot, with a cost weighted by log-priors from the Harmonix Expert grid mix (1/4 41 %, 1/8 33 %, 1/16 17 %, 1/12 5.3 %) [here, v1], so the coarser line wins near the midpoint;
   - straight and triplet mix within a beat in only 1.4 % of Harmonix beats [here, v1];
   - v1's 1/32 and 1/24 burst grids are not used: drums snap to 1/16 plus triplets, the sources barely write them, and
     a 1/32 level would keep the rounding of a source on a 1/32 grid. Spacing is not the reason: with the 20 ms floor
     (step 3) a 1/32 falls under it only above 375 BPM [code]. Whether they come back for imported sources is open
     (§9, Q16); burst slots for fast songs are M5-99's, with the `dropped_distinct` figures of step 3;
   - a note on an odd 1/32 of a source on a 1/32 grid takes the coarser of its two slots when within 1/4 slot of their
     midpoint and the source has no onset on that coarser line (`odd_32nds`). A source counts as on a 1/32 grid when at
     least 95 % of its onsets lie within 0.05 of a 1/32 of its own 1/32 lines (STRUM 0.97–1.00; autochart 0.92–1.00;
     ADTOF 0.11–0.12, chance). On the test song STRUM drums go from 32 to 15 notes a 16th off the stem's hit [code].
3. **Clean up.** Merge onsets on the same tick (the union of their frets), then apply the difficulty's chord limits. Onsets at least ¾ of a slot apart are not merged: one moves to its free neighbouring slot (`_separate`). An onset closer to the previous one than the minimum spacing (20 ms before a strum, a HOPO or a tap alike) is dropped, so `brokenNote` (≤ 15 ms) cannot occur [code, M5-01].
   - **No chord of notes distinct in time** (M5-01) [conventions report 2c: a chord is notes that sound together, a
     run of single notes is never written as a chord, and dropping a note is better than making such a chord].
     Onsets left on one tick that lie more than 20 ms apart in the source (`MERGE_MAX_S`) are not merged: the onset
     nearest the tick stays, with every other onset within 20 ms of all those kept, and the rest are dropped, counted
     in `QuantizeReport.dropped_distinct` (report.json's `parts.*.quantize`). A strummed chord's notes come at one time
     from every source songcharter reads, and a flam is under 20 ms. Nearest, not earliest: on the shred song's bass a
     "the later one moves" rule pushed on-tick notes a full slot. Nothing moves in this band, and `_separate` keeps
     its own rule (its moves, 47–168 ms on the references, are recorded for M5-99). The plan's first draft moved the
     later onset to the next slot when that slot was free; against it, on the references' engine charts: of the 118
     notes it would move, 117 are ghost notes or split chords and 1 a real second note, and moving lowered F1@50 by
     0.001–0.028 on every part it touched [here, M5 plan review]. Drums are not changed: hits on one tick are several
     pads, not a chord. The human charts themselves, each through `quantize_part` on its own map as a perfect engine,
     lose 5.4–6.4 % of their guitar notes to this rule on the power-metal stress song (its 37.5 ms 32nds and 50 ms
     sextuplets, which no 1/16 grid holds), 22–24 % on the shred instrumental (charted at half our tempo, so its runs
     are 32nds and sextuplets of their map), 0.9–1.8 % on the ordinary rock song and 0.05 % on the power-metal bass
     [here, M5-01]: burst slots (1/32, 1/24) are M5-99's next step, with these numbers.
   - **On the references** (M5-01's golden run): every onset count and F1 is unchanged, and only chord notes go. Five
     level-parts' chord shares move away from the human's: Lucretia guitar Expert 0.184 → 0.080 (human 0.142), Hard
     0.191 → 0.097 (0.188), Medium 0.185 → 0.094 (0.203); All the Small Things bass Expert and Hard 0.007 → 0
     (0.41). The dropped onsets lie 50.5 / 75.8 / 101 ms (p10 / p50 / p90) from the kept one, none 20–40 ms
     (Lucretia guitar 149 of 1,433, Lucretia bass 172 of 1,333, Creep bass 154 of 813, Drunk Drivers guitar 12 of
     611) [here, M5-01 review]. They are distinct fast notes the old quantizer merged into chords the engine never
     heard, not split strums. The order's line ("the chord shares toward the humans' or stay") is read by its intent,
     a chord is notes that sound together, and the owner decides at the gate.
   - **No chord inside a fast run** (M6-04, the guitar) [the feel note, docs/reports/feel.md part 2: a chord appears
     only where a chord rings]. A guitar chord whose previous and next onsets both lie under 120 ms away
     (`RUN_CHORD_S`, measured on our grid) becomes one note, its top fret (`quantize.run_chords`, after the chord
     limits; its HOPO state then comes as any single note's, by the guitar's "forced" rule the natural one: a HOPO
     after another fret). A chord at a run's start or
     end, a chord in a slower passage and a strum section of chords 120 ms or more apart stay, and so do the part's
     first and last onsets. Only the guitar part passes it (`assemble._quantize`); the bass and the drums do not. Our
     lower levels follow Expert (reduce.py takes each chord's shape from the level above); a tool's own lower levels
     (`take_difficulties: "all"`) are each read against their own neighbouring onsets, so a Hard chord stays where
     Hard's own notes are slower than Expert's. report.json's `parts.guitar.quantize.<level>` has `run_chord_s` (the
     rule; 0 = off) and `run_chords` (the chords it changed).
     - **The humans** [here, M6-04: the 18 Expert guitar charts of the six references and the four stress songs,
       read through score.py's scan_notes.cjs; ours the release candidate's runs, gate-rc and gate-rc-stress]. Each
       onset by the larger of its two gaps to the neighbouring onsets:

       | both neighbours within | human onsets | chords | share | our onsets | chords | share |
       |---|---|---|---|---|---|---|
       | under 80 ms | 18,896 | 14 | 0.07 % | 2,568 | 151 | 5.9 % |
       | 80–100 ms | 2,392 | 1 | 0.04 % | 658 | 8 | 1.2 % |
       | 100–120 ms | 865 | 1 | 0.1 % | 166 | 13 | 7.8 % |
       | 120–140 ms | 384 | 184 | 48 % | 347 | 122 | 35 % |
       | 140–160 ms | 4,971 | 482 | 9.7 % | 3,107 | 294 | 9.5 % |
       | 160–200 ms | 1,864 | 81 | 4.3 % | 1,253 | 189 | 15 % |
       | 200–300 ms | 3,590 | 1,391 | 39 % | 2,588 | 1,434 | 55 % |
       | 300 ms or more | 4,354 | 1,239 | 28 % | 2,238 | 693 | 31 % |

       In beats the humans chord 3 of their 5,469 onsets whose neighbours both lie under a 16th, 2,190 of 27,277
       between a 16th and an 8th and 1,200 of 4,570 slower; our grid writes nothing under a 16th, so beats cannot
       tell our fast runs (a 16th at 200 BPM, 75 ms) from our strums (a 16th at 110 BPM, 136 ms), and the rule is in
       ms. Ours and theirs part under 120 ms: 172 of our chords there (pm2 139, troop 17, sooth 14, All the Small
       Things 2), where the humans have 16 in all. From 120 ms the humans strum chords (the rock stress song and Take
       Me Out: 181 of the 236 onsets at 120–140 ms), and our extra chords at 160–300 ms are the references' strum
       parts (Creep, Take Me Out), which the order keeps. pm2's fast chords are two runs of 90 chords in a row, so a
       rule that kept every chord with a chord beside it (a "strum section" by shape) would keep all of them: the
       strum section is told by its speed.
     - **Which note** [here, M6-04]: at the 172 chords the rule changes the humans have 747 onsets within 50 ms, 740
       of them single notes. That note is the chord's top 231 times (0.31), its bottom 124 (0.17) and the fret
       nearest the mean of the neighbours' lanes 136 (0.18); pm2's 695 decide it (216 / 111 / 122), troop's 41 agree
       (15 / 13 / 14). Simulated on the release candidate's charts, every choice lowers pm2's contour a little,
       the top note least (0.003 on each chart against 0.006 for the other two), and all three narrow its jump-size
       distance about alike.
     - **Golden** [here, M6-04: main before the order against the branch, `--rerun bass`, `--expect guitar`]: no
       UNEXPECTED change, every pooled F1@50 unchanged. Only All the Small Things' Expert guitar (2 chords; chord
       share 0.788 → 0.785, the human 0.766) and the test song's guitar (20 chords, all four levels) move; the
       other five references keep their charts.
     - **The stress set** [here, M6-04: the same two commits, both runs scored together]: every F1@50 and F1@100
       unchanged; the
       rock song (`break`) unchanged. Our Expert guitar against each human chart:

       | song | chords made one note | chord share | the humans | contour | jump-size distance | big fast jumps / min (the humans) |
       |---|---|---|---|---|---|---|
       | troop | 17 | 0.086 → 0.079 | 0.034–0.046 | 0.521–0.524, unchanged | 0.323–0.402 → 0.321–0.400 | 10.5 → 10.7 (27–42) |
       | sooth | 14 | 0.053 → 0.047 | 0.044–0.063 | 0.674–0.679 → 0.675–0.681 | 0.090–0.128, unchanged | 2.1, unchanged (2.4) |
       | break | 0 | 0.805, unchanged | 0.640–0.670 | unchanged | unchanged | 0 (0–0.4) |
       | pm2 | 139 | 0.112 → 0.065 | 0.021–0.038 | 0.520–0.561 → 0.516–0.558 | 0.189–0.252 → 0.177–0.227 | 8.9 → 9.2 (42–55) |

       Both fast songs move toward the humans, pm2 by 0.047 and troop by 0.008, neither into their range. pm2's
       contour falls 0.003 on each of its five charts (7 of 2,062 pairs against the primary: score.py reads a chord
       by its mean lane, and a single note in its place turns some "same" steps into steps up or down), the one
       measure that moves away; its per-note HOPO agreement falls 0.003–0.006 (the new single notes follow the
       natural rule). troop's remaining extra chords are not in fast runs: of its 171 chords left, 85 sit where both
       neighbours are 300 ms or more away (ours 0.51 of those onsets, the humans 0.22) and 81 at 140–160 ms (ours
       0.16, the humans 0.13), where a speed rule cannot tell them from the humans' chords (M5-99).
   - **The floors, 20 ms** (M5-01; until then 80 ms before a strum and 55 ms before a HOPO or a tap, which deleted
     strummed 16ths above 187.5 BPM) [conventions report 2g]. `brokenNote` at 15 ms is the only spacing the games or
     the lints require, and the floors' only job is that it cannot fire; 20 ms is that plus a margin. Human charts
     reach 17 notes a second (about 59 ms), so a floor of 80 ms before a strum deletes real notes, and on a grid at or
     under 300 BPM any floor above about 50 ms (two 1/16 slots apart) can only delete real notes. On today's slots the
     floor is dormant: two distinct 1/16 ticks are at least 50 ms apart at 300 BPM and 40.5 ms at the second grid
     pass's 370 BPM cap (§2.3), so it is insurance for exact-tick sources (step 5) and for burst slots. The evidence,
     not a setting (nothing reads the human charts to set it) [here, M5 plan review]:
     - the gaps between consecutive Expert note groups in 11 human charts (the six references, three power-metal and
       two shred charts), by the second note's played state as scan-chart resolves it:

       | charts | state | gaps | min (ms) | 1st percentile (ms) | gaps under 80 ms |
       |---|---|---|---|---|---|
       | 6 references | strum | 6,167 | 74.7 | 104.3 | 2 |
       | 6 references | HOPO | 1,977 | 37.0 | 70.2 | 154 |
       | power-metal, three guitar charts | strum | 1,283–1,486 | 37.5–50 | 75.0 each | 759–1,051 |
       | power-metal bass | strum | 1,636 | 75.0 | 75.0 | 392 |
       | shred, two guitar charts | strum | 1,005–1,284 | 60.9–62.5 | 62.5–65.0 | 17–120 |
       | pooled, 11 charts | strum | 15,656 | 37.5 | 75.0 | 20.6 % |
       | pooled | HOPO / tap | 7,184 / 1,191 | 37.0 / 37.5 | 37.5 / 37.5 | — |

       The pooled 1st percentile was the plan's first rule; it lands on the power-metal song's mass point of 3,092
       strummed 16ths at exactly 75.0 ms (200 BPM; 19.7 % of the pooled strum gaps, the power-metal charts 37 % of them);
     - notes dropped from the power-metal song's first guitar chart (2,495 notes) through `quantize_part` as a perfect
       engine, by floor (strum/HOPO, ms):

       | grid | 80/55 (until M5-01) | 75/37 (the percentile rule) | 74/37 | 20/20 |
       |---|---|---|---|---|
       | the human map (200.000 BPM) | 485 (19.4 %) | 339 (13.6 %): float rounding at exactly 75.0 | 0 | 0 |
       | the human map at tempo ×1.0001 / ×0.9999 | 485 / 485 | 485 / 0 | 0 / 0 | 0 / 0 |
       | the human map with beat-position noise, sd 4 ms (periods ±2.3 %) | 483–485 | 216–279 | 68–73 (2.7–2.9 %) | 0 |
       | a real second grid pass on the mix, click mode (199.9991 BPM) | 485 | 0 (by 0.4 µs) | 0 | 0 |
       | the same pass, free mode (16ths at 74.47–75.02 ms) | 485 | 85 (3.4 %) | 0 | 0 |
       | the six references, guitar and bass | 0 | 0 | 0 | 0 |

       So the percentile rule is a coin toss on tempo errors of 0.0005 %, 74 ms survives clean grids but breaks at
       drum-like jitter, and 20 ms drops nothing anywhere. The other power-metal charts lost 23.5–26.0 % of their
       guitar notes (and 11.4 % of the bass) to the old floors on their own maps.
   - **Every part on a halved grid** (M6-06, §2.3 step 7): twice the first grid's slots, 8 straight and 6 triplet
     a beat, so each note keeps the slot the first grid gave it; a part's offset is measured at the first grid's
     level (`assemble.offset_map`). The triplet rule's one shared line (the halved beat's midpoint, 4/8 = 3/6)
     leans triplet, so a run of 16th-note triplets there can go triplet. A halved beat is straight or triplet as a
     whole: a triplet half beside a straight half (a first-grid beat of triplets next to one of 16ths) gets the
     beat's one choice, which can move the triplets up to 1/24 of the halved beat, 1/12 of the first grid's (about
     32 ms at 154).
     `SLOT_PRIOR` is keyed by the slot's level on the chart's own grid, so on a halved grid the first grid's odd
     16ths take the 1/32 prior (0.020 for 0.17): the humans' mix at their level.
   - **On beats an engine gives** (§2.3 step 8): the part written on them keeps its places (`assemble.PLACED`: every
     tick is a slot, and the tap and fast-chord rules are off), and every other part, the bass too, has the halved
     grid's 8 and 6 slots. The prior still applies: beside a beat line a 1/32 snaps to the line above about 152 BPM
     (closer than 49 ms), and the spacing rule then usually moves one of the two on by a slot.
   - **The bass on a doubled grid** (M5-01; decided 2026-11-05, an amendment to the order's "no change to the slot
     levels"; its triplet slots removed by M6-02): on a grid the octave pass doubled (§2.3 step 7), the bass part
     snaps one slot level coarser, to the grid's 8ths only (`assemble.DOUBLED_BASS_SLOTS` (2, 0), report.json's
     `parts.*.slots`): the first grid's 16ths, and no triplet slots. Every other part and every undoubled song is
     unchanged. The bass engine's onsets spread about a 16th either side of the human notes on the power-metal song
     (signed error against the human chart, p10/p90 −75/+65 ms; 819 of 1,821 within 50 ms). The doubled grid's 16ths
     kept that error: bass F1@50 fell from 0.702 to 0.606, 566 matched notes past half a 16th against 249 on the first
     grid, whose 150 ms slots had pulled them onto the real 8ths where the human bass sits. It was not the offset: the
     matched notes' median error is −2.6 ms on the first grid and −0.6 ms on the doubled one. With the coarser slots the
     stress run's bass F1@50 is 0.716 [here, M5-01].
   - **No triplet slots for it** (M6-02) [here, M6-02: the stress set at main f3b9ebb, 1 CPU take, `--rerun bass`;
     the bass Expert matched at 50 ms with score.py's own matcher, numbers only]. M5-01 gave the doubled bass the
     grid's triplets too (2, 3), the first grid's 16th-note triplets. With 8th slots, an onset counts as off-beat from
     a quarter to three quarters of the beat, and it leans triplet whenever it lies within 25 ms of a third: 100 of the
     150 ms of that zone at 200 BPM. So the engine's 8ths 40–50 ms off read as triplet runs: 124 notes on troop and 174
     on pm2 (2 on pm2's first grid, M5-11), most about 50 ms from any human note: the whole rise in pm2's unmatched bass notes (+67)
     when M5-11 doubled its grid, and about half its F1@50 loss against the primary (removing them recovers 0.011 of
     the 0.023; M5-99 has the rest). The humans' bass charts, at the same 200 BPM, have triplets on 0.0 % of
     their notes (troop's primary), 0.4 % (pm2's primary) and 3.3 % (pm2's alt2); our triplet notes matched 0, 4 and 2
     of them. Measured on the two doubled stress songs against every human chart with a bass part:

     | bass F1@50 | (2, 3), M5-01 | (2, 0), chosen | (2, 3), triplet test against the 16ths |
     |---|---|---|---|
     | troop vs its primary | 0.7161 | **0.7346** | 0.7236 |
     | pm2 vs its primary | 0.7766 | **0.7875** | 0.7812 |
     | pm2 vs alt2 | **0.5949** | 0.5879 | 0.5916 |
     | our notes on triplet slots (troop / pm2) | 124 / 174 | 0 / 0 | 67 / 97 |
     | matched notes' median absolute error, ms (troop / pm2 / alt2) | 1.27 / 5.97 / 7.16 | 1.15 / 5.57 / 6.07 | 1.20 / 5.79 / 6.80 |

     The third rule keeps the triplet slots but runs the triplet test against the doubled grid's 16ths, as the bass's
     was before M5-01 coarsened its slots. It lies between the other two on every number and needs a quantizer field
     of its own, so it was not kept. Only the bass tracks of troop and pm2 changed; sooth and break are first grids.
     Every rule loses on alt2: 72 of the 90 alt2 notes that (2, 0) no longer matches are 16ths, which a triplet slot,
     25 ms from a 16th at 200 BPM, matched by accident. alt2 has 2.5 times the primary's 16ths (1,021 of 3,154 against
     405 of 2,571), 326 notes off any 1/32 or triplet line, and agrees with the primary at 0.710. The gains, on all
     three charts, are 8ths and beat lines. **The reading** (the orchestrator, 2026-11-06): the order's "without
     lowering either song below today's" is read against each song's primary, the stress check's yardstick (troop
     +0.019, pm2 +0.011); alt2's −0.007 is inside the check's 0.01 tolerance. The 16ths themselves, which the doubled
     bass grid has no slot for, are M5-99's (with the burst slots).
   - A merge takes the union of frets, so a single-note source gains chords: on the bass engine 69–172 onsets per
     song merged on All the Small Things, Lucretia and Creep (Expert chord share after quantizing up to 0.074). The
     human bass charts: 0 on Take Me Out, Lucretia, Creep and Kimochi Warui; 0.41 on All the Small Things Expert and
     0.42 on Hard (two-lane shapes G+Y, B+O, Y+O, mostly in the second half), 0 on its Medium and Easy [here, bass
     engine run]. Open (§9 Q27).
4. **HOPOs.**
   - Keep the source's HOPO/strum intent (`TimedNote.hopo`). Where it disagrees with the natural rule on our grid, write an `N 5` flip (critique G1).
   - **Exception:** wherever the source's local beat period differs from ours by ≥ 1.5×, treat the intent as unknown (`hopo=None`) and let the natural rule decide. autochart's 71 BPM stretches are the case: there its 8ths were natural HOPOs on a wrong grid [inference from the claims audit]. On the rigid grid, 11 of the 28 flips the quantizer writes on autochart's Expert fall inside its two half-tempo stretches, which hold 106 of its notes [here, quantizer check].
   - **In the code, a different rule** [code]. The beat-period comparison is not implemented. Instead assemble's
     default `hopo: "forced"` (`QuantizeRules.forced_only`) reproduces only the states the source forced
     (`TimedNote.hopo_forced`: a `.chart` `N 5`, a `.mid` forced HOPO or strum); every other note follows the natural
     rule on our grid, so a natural HOPO that only the source's wrong tempo map made (8ths on a half-tempo map) does not
     become a forced one. `"source"` reproduces every state, `"natural"` none. M7-01's A-a measured the modes on the
     23 songs with human charts (Expert guitar, per-note state agreement at 100 ms): none beats `"forced"` by its bar
     (`"natural"` +0.014 [−0.011, +0.044] with four songs down more than 0.03; the octave rule +0.005), since the
     engine's forced flags are near coin flips against the humans (its forced strums are strummed by them 52 % of
     the time, its forced HOPOs HOPO'd 34 %) [here, docs/reports/M7-01-measure.md]; so `"forced"` stays.
   - Rule-based engines give `hopo=None`, and natural rules apply. Neither forced HOPOs nor attack strength is predictable from audio (AUC 0.48–0.53 [here, v1]), so a rule engine cannot supply intent; a forced-strum rule for rule engines is M5 (§8).
   - An imported rule-engine chart reads back with the natural HOPO states of its own 120 BPM map; use `hopo:
     "forced"` (the pipeline does) or `"natural"` for it, never `"source"` [here, bass engine run].
   - **Taps only in fast runs** (M7-02) [here, M7-01 part A's A-b; M7-02's review, its skeptic and the branch's
     check below]. A source tap is kept only inside a run of 8 or more onsets, each at most 0.125 s after the one
     before on our grid (8 a second or more: `QuantizeRules.tap_run` 8, `tap_run_gap_s` 0.125; `quantize.fast_runs`),
     on every 5-fret part and every level the quantizer takes; any other tap takes its natural state on our grid
     with no flip, under every HOPO rule: a HOPO where the natural rule makes one (a single fret change at most 65
     ticks after the note before), else a strum (a burst's first note after a rest, a same-fret repeat, a chord). No
     note moves or goes. `tap_run` 0 is the old rule (every tap kept). `report.json`'s `parts.*.quantize.<level>`
     counts `taps_kept`, and of the taps outside a run `taps_to_hopo` (natural HOPOs) and `taps_to_strum`. The lower
     levels are reduced from Expert as before: `reduce.py` writes no tap below Expert, and its Hard rule reads each
     former tap by the state Expert now gives it (§2.11).
     - **Why** [M7-01's A-b]: the engine taps where the humans do not: on the 8 songs with our Expert taps, 6 % of
       them (precision 0.061) fall on a human tap at 100 ms, and they find 16 % of the human taps (recall 0.157, 13
       songs with human taps); our tap share 0.041 against the humans' 0.031. A-b's arms: every tap outside a run
       made a HOPO (T2) +0.007 [+0.002, +0.013] in per-note state agreement pooled over the 23 songs, +0.000 to
       +0.044 on each of the 8; no taps at all (T1) the same; a tap on a same-fret repeat made a strum (T3) +0.008
       [+0.000, +0.023], almost all Kimochi Warui's.
     - **Why the natural state, not a HOPO** [M7-02's review and skeptic, recounted here]. T2 as first built forced
       every such tap to a HOPO, a flip wherever our grid's natural state is a strum (Kimochi Warui's Expert flips
       2 -> 395). At the 1,566 former taps the human charts match at 100 ms (the 8 songs, every chart) the humans
       strum 598 of the 835 whose natural state is a strum (72 %: 385 of 497 that are not repeats, 213 of 338 same-fret
       repeats, the repeats HOPO'd 60 times, 27 of them on s09) and HOPO 498 of the 731 at natural-HOPO positions
       (68 %); a HOPO everywhere matches them at 667 of 1,566 (43 %). Against T2, the natural state is +0.0135
       [−0.0003, +0.0377] pooled over the 23 songs (bootstrap over songs as A-b's), Kimochi Warui +0.242, sooth
       +0.071, s09 −0.007 the only loss; against keeping every tap (T0), +0.020 [+0.002, +0.049], no song below it.
     - **The branch's check**: the quantizer re-run in process on each song's kept engine take with the kept chart's
       map, pad, offset and octave; the old rule reproduces the kept chart (its report's quantize counts and every
       onset's state), the rule changes no tick, fret or sustain and adds no flip, and its states equal a
       recombination of the kept chart's own (each former tap given its natural state there) at every matched note.
       Per-note state agreement at 100 ms against every human chart, the song's mean:

       | song (grid octave) | our taps | kept | to HOPO | to strum | the humans' tap share | T0: taps kept | T2: HOPOs | this rule |
       |---|---|---|---|---|---|---|---|---|
       | Kimochi Warui (1) | 618 | 0 | 225 | 393 | 0.103 | 0.474 | 0.514 | **0.755** |
       | Lucretia (1) | 8 | 0 | 8 | 0 | 0 | 0.571 | 0.572 | 0.572 |
       | Drunk Drivers (1) | 3 | 0 | 2 | 1 | 0 | 0.966 | 0.966 | 0.966 |
       | sooth (0.5) | 312 | 31 | 141 | 140 | 0.033 | 0.525 | 0.569 | **0.640** |
       | troop (2) | 99 | 78 | 12 | 9 | 0.124 | 0.668 | 0.669 | 0.671 |
       | s06 (1) | 30 | 0 | 0 | 30 | 0.063 | 0.659 | 0.663 | 0.666 |
       | s07 (1) | 126 | 35 | 70 | 21 | 0.001 | 0.700 | 0.727 | 0.728 |
       | s09 (1) | 75 | 0 | 46 | 29 | 0 | 0.618 | 0.656 | 0.649 |

       T0 and T2 are M7-01's to the third decimal. The counts are the quantizer's (before the stem stage trims the
       part's edges); the other 15 songs' charts have no Expert guitar tap, so the rule changes nothing there. The
       precision of the taps the rule keeps (troop 78, s07 35, sooth 31) is not measured.
5. **Sources already on our grid** (Engine A, §2.7): a per-source flag keeps exact ticks and still runs spacing, chord, sustain and HOPO rules [untested; not in `quantize.py`].
6. **Drums:** one hit per pad per tick; cymbal/tom collisions as in §2.9; at most two hand pads per tick; 2x kick on Expert only.
7. **Taps** only inside fast runs (step 4, M7-02); none below Expert (§2.11).

- **Not chosen:**
  - v1's "natural HOPOs only, drop every `N 5`": autochart's HOPO κ against humans is 0.77 (Drunk Drivers) and 0.74 (Take Me Out), and natural-only rules cannot force a strum (critique G1).
  - Keeping a source's ticks and tempo map: autochart's map has 668 markers and two half-tempo stretches [here].
- **Evidence:**
  - about 95 % of human guitar and bass notes sit on 8th positions [here, v1];
  - the natural-HOPO threshold in `.chart` is ≤ 65 ticks at Resolution 192 [here; scan-chart];
  - STRUM's 26 off-grid drum notes in 13 pairs produced a `brokenNote` [here, drums/bass audit];
  - on the rigid grid, autochart's Expert keeps 95 of the source's 96 HOPO states, with 28 flips [here, quantizer check].
- **Confidence:** medium. The architecture is solid; the parameters are unmeasured. **Would change it:** re-quantization moving more than 2 % of source onsets by more than 25 ms (an M1 check); M2 HOPO κ lower for "source intent" than for "natural only".

### 2.7 Lead guitar (5-fret)
Since 0.6.0 Fretformer 3 charts the guitar, and the bass, unless the person chooses otherwise: "The new engine", below.
What this section says of several takes, the retry on the CPU, takes in pieces and "as built" is the engine from 0.5's
(`--engine fretformer2`).

#### Goal 1: autochart takes, imported (if the friend plays guitar)
- **Source:** the autochart (Fretformer 2) Expert output from the 5070 run, read with `importers.read_chart`. No autochart code is imported.
- **Takes:** the v1 chart uses four: the GPU take plus CPU seeds 101, 202 and 303, made with `AC_SEED`
  (`eval/tools/autochart/ac_headless.cjs`) and spliced per section (Several takes, below).
  - Cost per seed: about 3.2 min of decoding (3.8 min per job) on the 5070 [here, 5070], or about 7 min per Expert job on the dev container's CPU [here].
  - The earlier CPU take used the same seed (20260609) as the GPU take: 14 of 18 scored song × difficulty pairs came out identical, so it is not an independent take [here].
- **Choose per section:** gross-failure checks first (coverage of active 1-bar windows; density against other-stem onsets), then by ear.
  For the v1 chart the choice was made by agreement between takes (below), not yet by ear.
- **Replace 341–399 s.** In the 57.5 s from 341.5 s, the GPU take has 98 notes against 230 other-stem onsets. Before 340 s it has 1,029 notes against 1,176 onsets [here]. Use a new seed's take there if it passes the checks; otherwise regenerate the window with the autochart app's inpaint (the hand fallback).
  In the v1 chart the seeds' takes replace it (below).
- **Chords:** keep autochart's Expert chords, except invalid ones and chords of 4 or more notes.
- **Ours, not autochart's:** quantizer and HOPO handling (§2.6), sustain rules (below), tiers (§2.11), star power and solos (§2.10). Its lower tiers are not nested (only 74 % of Hard's onsets occur in Expert) and would triple its run time (652.8 s vs 228.8 s on the test song) [here, 5070].

#### Several takes (the v1 chart of the test song)
What was done for the test song's v1 chart, first as a script and then as code: `songcharter/takes.py`, used by a
part's `takes` key in the assemble config [here, takes].
- **Takes.** autochart ran four times on the test song: the GPU take plus CPU seeds 101, 202 and 303, Expert only.
  All four takes share one tempo map (identical `[SyncTrack]`), so they splice at tick level.
- **Choice per section** (the 26 sections of the built chart):
  - each take is scored by its mean F1 at 50 ms against the other three takes, where a match must also agree on
    single note against chord;
  - the original (GPU) take stays unless another beats it by 0.05; then the best-scoring take is used;
  - sustains are clipped where the take changes;
  - notes after the guitar's fade-out are dropped: the last 0.1 s frame of the "other" stem within 25 dB of its P95
    (assemble's `SILENT_DB`; the ft stems have no guitar stem).
- **Results:**
  - Over the whole song the original take was the least central: mean F1 to the others 0.77, against 0.80–0.83 for
    the seeds.
  - In 5:41–6:39 (340–400 s) the three seeds agreed with each other at F1 0.73–0.84, while the original agreed with
    them at 0.55–0.60 and had half their onsets (104 against 176–226). So the original was dropping notes there.
  - 17 of 26 sections took a seed. The spliced Expert has 1201 onsets (original 1137) and a chord share of 0.64
    (original 0.44; the seeds 0.53–0.72).
- **The audio barely separates the takes.** The "other"-stem onset proxy moves only from 0.243 to 0.256 within
  50 ms, because the stem's onsets are smeared in the loud sections. The choice rests on agreement between takes, not
  on the audio.
- **In the code** (`takes.splice`): the same rule on the sections assemble builds (now built before the parts), on
  any part with `take_difficulties: "expert"` and two or more takes (one hit against several on drums). The fade-out
  cut is not part of it: the end is left to assemble's edge trimming (§2.8, 30 dB), which on the test song keeps 3
  more onsets in the fade than the script did (1204 against 1201; reported as onsets in silence). On the test song
  it reproduces all 26 of the script's picks. report.json lists every window's scores and pick under
  `parts.<name>.takes`.
- **Rules added by a review of the code** (each with a test):
  - takes that all leave a window empty agree fully, so two silent runs outvote one that writes notes there;
  - a sustain is cut 60 ms before the next window whose notes come from another take; a window that take leaves
    empty (a break no take plays in) does not count, so a chord can ring over it;
  - the offset is measured on the source's Expert before splicing, and the windows are cut on the takes' clock
    (section start plus that offset);
  - a run listed twice, a take with the same Expert notes as another run, and an output folder that is one of the
    takes are refused.
- **Plan:** for Goal 2, run autochart several times when time allows (about 3.2 min per seed on the 5070). Measured
  since on the references, below.

#### Several takes for Goal 2: the takes experiment
The base take (seed 20260609) and seeds 101, 202 and 303, GPU takes from the 5070, each song's Expert guitar built
through assemble alone (6s drum and guitar stems, `hopo` "forced") and spliced by `takes.splice` on allin1's fold-0
sections, scored with `score.py` against the six human charts [here, takes experiment].
- **4 takes beat 1, by a little.** Spliced (SPL-A) minus the base alone: **+0.013 Expert F1@50** on the five songs
  without Lucretia, per song +0.000 to +0.027 with no loss. Lucretia is reported apart, as §3.2 asks: our grid's
  beat F1 there is 0.261 (4/4 throughout against the human chart's 17 time-signature changes), and splicing lost
  −0.016 there, all in two verse windows where two takes sharing an omission outvoted the base. All six: +0.009.
  - Percentile bootstrap 95 % CI [+0.003, +0.024], anti-conservative over five values; the t-interval includes 0
    ([−0.002, +0.029], recomputed here from the experiment's per-song differences); Wilcoxon p 0.125, the smallest four non-zero
    differences can give (Creep's is exactly 0).
  - **The gain is mostly precision:** precision@50 +0.028, recall@50 −0.003. In the windows that took another take,
    our onsets fell from 935 to 792 for almost the same matches (740 → 732): the replaced windows are ones where the
    base wrote too many notes.
  - With each seed as the base in turn the splice beats its own base by +0.033 [+0.005, +0.069] (14 of 20 song × base
    pairs better, the worst −0.019), and the spread across bases falls from 0.080 to 0.025: the value is protection
    against a bad draw (Kimochi Warui's 0.600 take becomes 0.804 spliced).
  - The windows hardly matter: human sections beat allin1's by +0.004, plain 8-measure windows by +0.0055.
- **How many takes** (corrected by the experiment's verifier): **3 takes give about +0.006 to +0.0105 over one, not
  worse than one** (REPORT.md had −0.017): +0.006 [−0.014, +0.025] with the default base (median +0.003), +0.0105
  [−0.0005, +0.023] over all 12 base × pair combinations (32 better, 20 worse, 8 equal of 60; worst −0.099). **4 takes
  beat 3** with the same base by +0.022 [+0.001, +0.055] (median +0.008, carried by Kimochi Warui), so 3 is the
  riskier choice. 2 takes do nothing: assemble refuses them and `splice` returns the base.
- **Cost on the owner's GPU** (RTX 5070): 4 takes are **3.41×** the guitar stage (1001 s for one take over seven
  songs, 3414 s for four; 2.3–4.4× per song), **+5.75 min a song** on average (1.6–11.4). CPU times were not
  measured in the experiment; on the dev container one more take is one more transcription, 217 s for the test song
  (§5, M3), so three more would add about 11 min there [inference]. The GPU smoke test (2026-11-04, the real install
  on the 5070) measured **3.9×** for the 6:52 test song: 854 s for 4 takes against about 219 s for one, +10.6 min
  [here, GPU smoke test]. The default stayed 4 at the release gate; M4-08 judges the takes rule on the friend's 4070.
- **Decision** (`pipeline.guitar_takes`) [decision, on this evidence]: **4 takes when the guitar stage runs on CUDA,
  1 on the CPU, never 2 or 3 by default; `--takes N` (1, or 3 or more) overrides on any device.** The first CUDA take
  runs alone first: when its summary shows the transcriber off CUDA (autochart fell back by itself), the run warns
  and uses that take alone, rather than three more CPU transcriptions. `pipeline.json`'s `takes` records how many,
  whether by default, and why.
- **Superseded: 1 take by default on every device** (the owner's decision, 2026-11-09) [decision, on this evidence].
  M8-02 measured the CUDA default again on the owner's GPU over the reference and 20-song sets: 4 spliced takes gave
  **+0.005 [−0.005, +0.014] F1@50** over one (+0.000 at F1@100), for about 4× the guitar stage's time. A
  repeat-consistency measurement (2026-11-09) then found the splice makes a song's repeated sections less alike:
  over 22 songs the primary measure was −0.014 [−0.033, +0.001], and split by where each section's windows came
  from, pairs whose two instances came from **different takes lost −0.045 [−0.087, −0.011]** F1 (17 songs) while
  pairs from one take did not (+0.008 [+0.000, +0.018]). So `guitar_takes` gives 1 take by default on CUDA as on the
  CPU (`CUDA_TAKES` 1); `--takes 4` still splices 4, and the page offers it as "Best chart (4 guitar takes): slower,
  and only sometimes better" beside the default "Quick chart (1 guitar take)" (§4.5). Several takes on CUDA, asked
  for, still run their first take alone first, as the default did (the protection above is Best's now). The golden
  charts are one CPU take and do not move.
- Three of the experiment's Creep builds failed the gate on `noteAfterAudio` (seed 303's last chord rings past the
  audio's end); assemble now clips it (§2.13).

#### A take that fails on CUDA: run again on the CPU, once (M5-05)
v0.1 ended a chart when a guitar take failed on CUDA, with advice (`pipeline.gpu_failed`: close programs that use
the GPU, chart again, Guitar takes 1, Device CPU); the skeptic's option (b) on the advisor's finding 1 on the release
candidate (`docs/reports/rc-advisor.md`) left the better fix to the next version. The friend's 4070 has about 9.5 GB
free at idle and the takes peak near 9 GB on the owner's card, so a browser or Clone Hero left open can tip a take
over; a retry costs about one CPU transcription (217 s for the 6:52 test song on the dev container; the friend's CPU
is unmeasured) instead of a dead end.
- **As built** (`pipeline.py`'s guitar stage) [code]: every take is a call of its own (`engines.guitar(..., [seed],
  ...)`), its `take` event numbered among the stage's takes as before. A take on CUDA whose engine failed inside
  runs again with device "cpu" into the same folder, with a `take` event of the same index and `"device": "cpu"` (the page's take line
  says "(on the CPU)"), a fallback record `take seed_N: the CUDA run failed (<the engine's first error line, at most
  120 characters>); run again on the CPU` and a warning; the takes after it go back to CUDA. `pipeline.json`'s
  `takes` gives each take's transcriber device (`devices`) and the seeds retried (`cpu_retries`). The CPU's take is
  not reused by a later chart on CUDA (autochart's cache takes a take only when its transcriber ran on the device
  asked for), so that chart runs it on CUDA again. When the CUDA default's first take is the one retried, the probe
  rule above keeps it alone, with a warning that says why (more takes on a GPU that just failed one could fail too,
  with the retry spent).
- **What the song folder keeps** (v0.5.0's advisor, finding 2) [code]: such a chart is one CPU take where four were
  meant, and pipeline.json, which says so, goes when the work folder is pruned. So report.json's `pipeline`
  (`pipeline.folder_record`) keeps the device asked for and chosen, the takes asked for, planned and made, each
  take's device, the seeds run again on the CPU, and each fallback's stage, from and to: numbers and short words, no
  reason (an engine's line can hold a path). "Your charts" and a diagnostics zip can tell such a chart from a good
  one by it. The page's warning says it in plain words: "The GPU failed on the guitar's first take (most likely out
  of memory: a game, Clone Hero or a video can take it), so this chart has 1 take, made on the CPU, instead of 4.
  Chart the song again later, with those closed, for the best result." Running that first take on CUDA once more
  before settling for one CPU take (the advisor's 2c) waits for a measurement at the gate's GPU check.
- **What a failure is** (`pipeline.failure`, M5-05's review F1, confirmed by a skeptic with the real driver, engine
  and models): `ac_headless.cjs` exits 1 whatever failed, its engine killed by a signal, its wall-clock timeout and
  its stall kill included, so the exit code cannot tell them apart; v0.1 called all of them GPU failures. The
  driver's `FAILED:` line, the last of the stderr lines autochart's error quotes, decides first: `engine failed
  (exit <int>) ...` is the engine failing inside, the one GPU failure (retried); `engine failed (exit null SIG...)`
  is the engine killed (`stopped`, with that signal: SIGKILL most likely WSL out of memory); anything else (the
  driver's wall-clock timeout, "no decoder progress", the token cap, models missing, takes without one beat map,
  ffmpeg) is the driver's own failure, with its line as the error's reason and no GPU advice. With no `FAILED:` line
  quoted (the 8 lines cut it off, or the driver itself was killed), the exit code decides as in v0.1. The driver
  and `engines/autochart.py` are unchanged, so a change in the driver's wording moves this rule: the tests hold
  its real lines.
- **The cap and what is not retried:** one take a chart (`CPU_RETRIES` = 1). Not retried, raised as in v0.1: an
  engine killed by a signal (`stopped`: memory, most likely WSL's limit, where the CPU would not help), the driver's
  own failures (above), autochart.generate's own timeout, an exit 0 with no take, a second CUDA failure in the same
  chart (`gpu_failed`'s advice, saying one take was already run again on the CPU), and anything with `cpu_retry`
  off (`songcharter chart --no-cpu-retry`; the page has no control). A retry that fails raises through
  `take_failed` with the CPU named: "failed ... on the GPU and again on the CPU" (the GPU's advice without Device
  CPU) for an engine failure, "The guitar's CPU run was stopped" for a signal, "The guitar's CPU run failed
  (<the driver's line>)" for the driver's own.
- **Decision** [decided by the owner, 2026-11-05]: `cpu_retry` on by default: the friend's PC has the memory
  headroom the install set, and a dead end costs him more than a slow take.
- **The risk, and the gate's check** [unmeasured]: the retry puts autochart's CPU engine beside this process's CUDA
  context inside WSL's 12 GB (`memory=12GB` on a 16 GB PC, §4.7), and autochart's node engine was once seen at 12.8 GB
  on the CPU. At the release gate on the owner's PC (M5-00's gate) M4-08's A23 provokes a failure under `memory=12GB`:
  while take 2 runs, a program fills the GPU's memory; the chart must finish with take 2 on the CPU and the banner
  showing the fallback, and the guitar stage's `min_available_ram_mb` and `max_swap_used_mb` in `pipeline.json`
  are recorded. A retry killed for memory fails the chart with `stopped`'s advice, no worse than v0.1; if swap passes
  4 GB during the retry, the default goes to `cpu_retry` off for WSL [decision at the gate, the owner's].

#### A take cut short by the engine's budget: continued and stitched (M5-02)
autochart's decoder has a budget a job: 8,192 tokens and 1,280 beats (the models' manifest's `maxTokens` and
`maxBeats`; the engine stops at either). v0.1 neither split a long song nor said that the guitar ended early: the
owner's 9-minute shred instrumental (4 CUDA takes) stopped at 498.6 s of 544.8 s on the beat cap (beat 1,280 of its
grid falls at 498.65 s; M5-02's skeptic), and the dev
machine's 1 CPU take of it at about 532 s of 549 s on the beat cap (6,543 tokens, 1,280 beats) [here, M5-09's
baseline], while the human charts run to about 9:06. The conventions (charting-conventions.md 2a) make that a lost
ending any player sees.
- **When** (`autochart.cut_short`) [code]: the driver's summary of the whole-song run says `runs[0].nTokens` reached
  its `maxTokens` (or the models' manifest's, when lower) or `nBeats` reached the beat cap. Every take under both
  takes v0.1's path and is byte-identical (the golden check below).
- **Where it cuts** (`autochart.continue_take`): with T the last note of the run's chart, a piece of the decode from
  B − 8 s (B = floor(T) − 1 s; the 8 s give the engine's beat tracker and decoder some context) to the end, written
  as `seed_<seed>/piece_<k>/input.wav` with the same samples, is one more engine job with the same seed and settings,
  through the same driver call, timeout and errors as a take (its own job in the shared work folder; the engine
  separates and times the piece itself). A piece cut short again is continued the same way, up to 6 pieces; one
  whose last note advances the take's by under 20 s ends the loop and is still stitched. A take with no note (T = 0)
  stays as it is.
- **The driver's watchdog** [code; M5-02's review F1, confirmed by a skeptic with the real driver and engine]: a job
  that uses the engine's whole token budget ends at budget + 1 tokens (Fretformer 2's 9-token prefix, sampled only
  after it), and `ac_headless.cjs` kills a job whose count passes `AC_MAX_TOKENS`, by default 8,192, the budget
  itself. So in v0.1 every take that reached the token budget failed (the driver's "token cap 8192 exceeded (8193)"),
  and none was ever cut short by tokens: the owner's and the dev machine's cut takes were beat-capped.
  `autochart.generate` sets `AC_MAX_TOKENS` to the budget + 16; the engine bounds its own loop, and the env is in
  neither the take's key nor the install key, so no take is made again for it.
- **How it stitches** (`engines/stitch.py`, pure functions): the whole-song run's chart is the base, its tempo map
  the take's (the engine's timing ran on the whole song; only its decoder stopped). Its notes before B stay as the
  engine wrote them, a sustain over B ending 60 ms before it; each piece's notes from its B to the next piece's are
  read in seconds (importers.read_song), moved by the piece's start and put on the base's ticks (rounded), sustains
  too, taps kept, and a flip written wherever the piece's HOPO or strum differs from the natural state on the
  base's map (as the quantizer keeps a source's intent). A note at B is the piece's alone. The pieces' star power
  and solos are dropped (assemble drops every engine's). The engine's own output moves to `seed_<seed>/cut_short/`,
  and `autochart_run/summary.json` is the whole-song run's plus a `stitch` record (the reason, each piece's start,
  B, last note, tokens, beats, seconds and devices, the take's last note, how the loop ended). The take's key is
  unchanged, so the stitched take is reused like any other; a take v0.1 cut short, which has no `stitch` record, is
  run again whole once and continued. A piece whose transcriber ran on another device counts as that device for the
  take, and a piece that fails is a failed take (M5-05's retry included: a GPU failure in a piece takes the chart's
  one CPU retry).
- **What the user sees:** a warning on the Done screen, "guitar take seed N: the engine's budget ran out at m:ss of
  M:SS (R); the rest was transcribed in K more piece(s), to m:ss", a log line per piece, and `pipeline.json`'s
  `takes` with each take's `cut_short`, `pieces` and `last_note_s`. When the loop stopped on the 20-s rule or the
  sixth piece and the take's last note is 10 s or more before the guitar stem stops playing (its last 0.1-s frame
  within 15 dB of its P95, preview's measure), a second warning says where the guitar ends.
- **Cost and result on the shred instrumental** (1 CPU take, the dev machine, M5-09's stress set) [here]: the
  whole-song run stopped on the beat cap at its last note, 532.3 s; one piece of 26.3 s of audio (from 523 s, kept
  from 531 s) decoded 246 tokens over 70 beats in 19–25 s, was not cut short, and took the guitar to 548.9 s (the
  built chart's last guitar onset 546.0 s, where the primary human chart's span ends). Against M5-09's baseline:
  guitar Expert F1@50 / F1@100 0.651 / 0.789 → 0.658 / 0.795 against the primary chart and 0.765 / 0.790 → 0.770 /
  0.795 against the other; the last 30-s window 0.652 → 0.786 and 0.656 → 0.783, every other window unchanged; the
  human onsets after the old cut found at ±100 ms, 0 of 31 → 28 of 31 and 0 of 22 → 17 of 22. At the seam, 10
  onsets in B ± 1 s in the stitched take, 10 in the whole-song run and 10 in the piece, none doubled or lost. The
  power-metal song (5,805 tokens, 1,029 beats), the rock song and the seven reference songs (at most 3,906 tokens,
  Lucretia, and 933 beats, the test song) are under both caps: one run each, charts identical. For comparison, the
  owner's 4 CUDA takes before this change: 0.636 / 0.743 and 0.725 / 0.748 [the owner's PC, 2026-11-05].
- **The token path on the same song** [here, an install whose models' manifest halves the budget to 4,096 tokens,
  for this test only; the driver's default watchdog, 8,192, was then above the budget, which is why this run did not
  meet the watchdog above]: the whole-song run stopped at 4,097 tokens at 349.5 s, its notes before B identical to the
  8,192-token run's; one piece of 209 s (from 340 s) decoded 2,831 tokens over 505 beats in 274 s and took the guitar
  to 548.9 s. F1@50 / F1@100 0.668 / 0.804 and 0.786 / 0.806, recall@100 after its cut 0.841 and 0.801 (the
  uncut baseline's there: 0.783 and 0.738). The seam's 30-s window lost 0.024 and 0.020 of F1@100 against the
  baseline: the piece's own decode of 340–366 s has 8 more onsets and 1 fewer match there, and in B ± 1 s it has 1
  onset where the continuous decode had 3 (none doubled, none that both runs have lost). A piece is a fresh decode
  of its stretch, as another seed's would be.
- **Not built:** windows split at section boundaries before the decode (route B2's plan in "Engine A (B2) method"
  below); B1 cannot set the engine's budget, so a piece is the whole tail. A piece re-transcribes its 8-s context
  and drops it, and the seam may still split a phrase the two runs heard differently.

#### The seed as configuration (M8-14)
- **The rule** (CLAUDE.md, the owner's decision of 2026-11-09): reproducible: the same input with the same recorded
  configuration (seeds, device, engine versions, fallbacks; recorded in report.json's `pipeline` field) gives a
  byte-identical notes.chart on that machine. A seed the person asks for is configuration, which makes room for the
  page's "Chart it differently" (§4.5): a guitar he does not like, charted again another way. Its scope (v0.5.0
  gate's advisor, finding 6): the same record gives the same chart from the same cached stages; a take that reused
  the engine's features cached by a chart on another device says so in its `cached_stages` (the engine's own
  feature cache is keyed by the audio's hash alone, ac_headless.cjs, so a CUDA take can reuse a CPU chart's).
- **The seed** (`pipeline.Options.seed`, `songcharter chart --seed N`, 0 to 999999 [judgement: the engine's seed
  stays far inside a 32-bit integer]): each take's seed moved on by N (`take_seeds`): take 1 20260609 + N, takes 2,
  3, ... 101·k + N. So Quick's one take moves on, and Best moves each of its 4. N = 0, the default, gives the seeds
  of every version before, so the default chart is byte-identical to before and the golden charts do not move
  [code; tests/test_seed.py: the guitar asked for exactly 20260609 with seed 0, and the same notes.chart and
  report.json twice]. Within a chart the seeds are always distinct (20260609 is no multiple of 101); from N = 101 on a
  later take can meet another N's (101 + 101 = 202 + 0), so Best's 4 takes are all new for the first 100 re-charts
  of a song [judgement: a song is charted again a few times].
- **The cache:** a take's key (autochart's take.json: the input, the seed, the sampling settings, the install) and its
  folder (guitar/seed_<seed>/) hold its seed [code, unchanged since M3], so another seed never reuses a take and the
  same seed always does. The separation, drums, bass and sections do not depend on the guitar's seed: a chart with
  another seed takes them from the work folder's caches, and only the guitar and assemble run [tests/test_seed.py].
- **The record** (report.json's `pipeline`, `pipeline.folder_record`): `song`, the first 16 hex of the song file's
  SHA-256 (None with `--work`); `asked`, the instruments and the solos asked for (the config has only the parts that an
  engine found notes in, and no solos without a guitar), with the parts that this engine heard nothing in when it
  charted the song before (`--unheard`, which only the page passes: recorded, not charted); `seed`; `threads` (as
  asked; None for the default); the device asked for and chosen; the takes asked for, planned and made, with `seeds` (each take's), each
  take's transcriber device, the seeds run again on the CPU, and each take's `stage_devices` (the driver's devices,
  every engine stage's: demucs, timing, transcriber) and `cached_stages` (the driver's cachedStages: the stages its
  engine took from its own cache), short names only (`pipeline._names`: a path or a message dropped); each
  fallback's stage, from and to; and `engines`, what each engine's cache keys on, as version strings and
  12-hex hashes (`engine_identities`): the separation's model, revision and seed; ADTOF's version and its weights'
  SHA-256; the bass rules' version and a hash of their libraries' versions; allin1's version, model and a hash of
  its weights, or librosa's version, with the sections engine's version; autochart's engineVersion and its install's
  hash (`install_key`, read from the take's take.json). No path, no URL, no reason text. With the options report.json
  already holds (its config: the parts, levels, solos, one audio file or split, the song.ini's values; `pipeline`:
  the device and takes asked for), `songcharter chart <song> --seed N` makes that chart again here, which is what a
  bad spot sent back in the diagnostics zip needs (§4.5).
- **Is report.json itself byte-identical run to run?** On the same machine, with the same folders and the stages
  cached, yes: it holds no clock and no random value [tests/test_seed.py compares two report.json files byte for
  byte, with the stand-in engines]. Across machines, no: it names the devices that ran. notes.chart is the file the
  rule is about.
- **report.json names no folder of the person who made it** (`assemble.shareable_report`), as the song folder goes
  into Clone Hero, a zip and other people's hands: each path in the config is written from the work folder (the
  decode's own folder: `decode.wav`, `stems/<key>/drums.wav`), one outside it (the output, a given picture) as its
  bare name, also inside a text, and `diagnostics.scrub` runs over the rest. The work folder's pipeline.json and
  assemble.json keep the whole paths, and so does the report in memory. A chart made before this has them in its
  report.json: the zip and the install write that file through the same (`clonehero.shareable`) and leave the library's
  copy alone. `songcharter.preview` run by hand on a song folder takes the stems from `--stems DIR`, or from an older
  report's whole paths; the pipeline and eval/ hand it the stems themselves
  [tests/test_assemble.py, test_stems_out.py, test_preview.py].
- **Not shown yet:** two cold charts with the same seed on CUDA (the Determinism note in §2: M4-08's A18 compares
  them).

#### Under-charted strumming: a detector, no fill
The friend found a sparse stretch in the test song around 2:32–2:35 of the original song (his clarification; an
earlier message gave 2:27–2:29 and was withdrawn). The research tried
to detect, from the guitar's pick noise, where our chart is too sparse, and to fill it with 8th or 16th notes
[here, strumming research].
- **Detector:** the 6s guitar stem's 2–7 kHz band energy (a "dominance" control keeps only the cells where the
  guitar stem is louder than the drum stem, against hi-hat bleed), its beat-locked modulation over 2-measure windows
  of our grid: the 8th-rate ratio r2 and the 16th-rate r4 against the window's median, a threshold T = 20 fixed in
  advance; a window is flagged when it is active, pulses at the 8th or 16th rate, and our chart has under half the
  onsets that rate implies. Scored against the six human charts (with our SPL-A chart as "ours").
- **It failed:**
  - **held-out precision 0.22 (6/27)**, leave one song out (the human has at least 4 more onsets per 8 beats than
    ours); a priori 0.27 (6/22);
  - **an audio-free baseline does as well:** flagging every window where our chart has under 1 onset per beat gives
    0.26 (10/39), with higher recall (10 of 41 under-charted windows found, against 6);
  - **16th-note detection 0/22**; in flagged windows the human charts the detected rate in 1 of 27 held out;
  - our chart's own onsets per beat predict the human 8ths better (AUC 0.62–0.99) than the audio feature (0.69–0.81,
    0.40 on Kimochi Warui); only 6 of 269 windows on five songs are clearly under-charted.
  - The friend's times read on the chart's clock (input + 3.342 s) are input 148.8–152.2 s (2:32.1–2:35.5 there):
    r2 17, not flagged at T = 20; at T = 10 it is. Read on the recording's own clock, input 152.2–155.5 s, the
    window has r1 59, r2 1.7 and r4 2.0, below both T tried (10 and 20) [here, strumming research's stored
    features]. Which clock he used is not known; the verdict below holds either way.
- **No fill was built**, and nothing in songcharter changed: the research stopped, as planned, once the detector
  proved unable to drive a chart change.
- **The verifier's corrections** (the numbers reproduce exactly on all seven songs; the verdict holds):
  - in the friend's window the guitar band **pulses mainly at the beat rate** (r1 59 against r2 17; in the drumless
    152.2–165.7 s after it r1 53–68, r2 1.7–10), while our chart has **2–5 onsets per 8 beats** across 148.8–165.7 s,
    below quarter-note density: **an 8th-note fill is not the remedy**, nor a lower T;
  - **under-charting at the beat rate was not tested**, and the references cannot test it (11 active 2-measure
    windows with fewer than 0.5 onsets per beat);
  - **the hi-hat control is not neutral:** it cuts notches at hi-hat hits (4–11 dB), it alone makes the test-song
    flag at 2:05.1–2:08.4 (r2 14.8 → 55.7), and 12 of the 22 a priori reference flags have the guitar and drum pulses
    in opposite phase;
  - **the false-alarm rate at T = 20 is about 0.26–0.29** (in active windows where the human charts almost nothing),
    not the 1 % its odd-bin null suggested;
  - also: 3 of the 6 hits are 16th-rate flags in Take Me Out's body; the 1-measure held-out result is 59 flags,
    precision 0.22, recall 0.14; a Hann taper drops 3 of the test song's 10 flags at T = 20.
- **Would reopen it:** someone marking by ear which test-song stretches are under-charted, and whether by missing
  beats or late notes; ground truth of what the guitar plays (multitracks or verified tabs); 20–25 more strummed
  songs with human Expert guitar; a beat-rate rule with its threshold fixed in advance.

#### Goal 2: the engine route (B1, decided in §9 Q3)

| route | what | for | against |
|---|---|---|---|
| **B1** | autochart's engine as a separate program (`autochart-engine.cjs generate --job`) | measured (the numbers below are its numbers) | We would ship AGPL code, with its source obligations (plus FFmpeg's LGPL). It always runs its own htdemucs_6s, so separation runs twice. An internal job contract, not a released CLI. Our tempo map only through `source_chart_sync`, quality unmeasured. Needs Node 24 + onnxruntime-node [here, practicality audit], beside scan-chart's Node 22 (§4.3). Our job.json driver `ac_headless.cjs` was modelled on reading the app's code ("This file is our own code") and needs a provenance record like G13's if B1 ships. |
| **B2** | our own onnxruntime driver for the Fretformer 2 weights (v1's Engine A) | no AGPL code; our stems and beats; tokens can be cached | unmeasured on any whole song |
| **D** | build on autochart (fork or upstream) | it already has a UI, takes, editing, inpaint and export | songcharter becomes AGPL; drums and bass would need a second runtime or a port (unverified) |

- **Provisional plan:** build B2 behind the `TimedSong` interface and benchmark it against B1 in M2, over ≥ 3 seeds per song. Adopt B2 under the guitar rule of §3.2:
  - its mean F1@50 ≥ autochart's mean − 0.035;
  - its mean lane direction ≥ autochart's − 0.05;
  - on every song, F1@50 ≥ autochart's on that song − max(0.035, the measured seed spread).

  Otherwise use B1 or D. B1 vs B2 vs D is the owner's call (§9 Q3).
- **Takes:** seeded, with its tokens cached for re-runs (critique G6); several when time allows. As built, 1 by default on every
  device since 2026-11-09 (4 on CUDA before; above), 4 for "Best chart".
- **As built** (B1, decided in §9 Q3; `engines/autochart.py` [code]): `songcharter chart` runs the engine's default
  seed (20260609), and for `--takes N` (N ≥ 3: a splice needs three runs; 4 on CUDA was the default until
  2026-11-09) on any device, seeds 101, 202, …, spliced per section by takes.py; a take that repeats another's notes is left out. The engine's tokens are not cached,
  but each finished take is (its folder, keyed by the input's SHA-256, the seed and the sampling settings). On the
  dev container's CPU the test song's take took 403.5 s, its own htdemucs_6s pass included, inside a 12.7-min run
  [here, pipeline run]; it is not the GPU take of the same seed (Expert F1@50 0.799 between them, exact lanes
  0.304; that run read the 16-bit `input.wav` that `build_refs.sh` writes [inference], this one our float32
  decode).
- **Engine B (rules)** is not built for Goal 1. It is the M5 fallback only if non-commercial weights are rejected. Even then it is not free of NC weights while it reads htdemucs_6s stems (§4.2).

#### The new engine: Fretformer 3 (`--engine fretformer3`; the default since 0.6.0)
`engines/fretformer3.py` [code] makes guitar and bass (drums run the same way) with the newer autochart app at commit
ced7d2a. The fair test of 2026-12-24 chose it for guitar and bass. autochart.py, its driver and its folders are unchanged.
- **In a chart** (`pipeline.Options.engine`, one word for guitar and bass together) [code]: one stage where the guitar's is,
  after the audio arrays are let go, reads `work/decode.wav` and makes the parts asked for; `assemble.json` gets its
  `beats.json` as the grid, and `"place": "given"` (§2.3, step 8) and `"trim_silence": false` (§2.8) for its parts. The bass rules do not run, and the drums stay
  ADTOF's, on those beats. The stage has its first part's name, which the page has words for. The drums alone never need it.
  With `fretformer2` every config, record and cache key is what it was.
- **Who charts when nobody chooses** (0.6.0) [code; decision, the owner's bar on the 24 songs, met]: `remembered.FIRST_ENGINE`,
  one line, for the page's form and for `songcharter chart` alike. Below those two, no engine named still means
  `fretformer2`: `pipeline.Options()`, a queue entry, a report, a request from a page of before there were two. So
  what 0.5.1 left is charted as it was asked, and the page's command line names the engine for every song, whichever it
  is (`jobs.chart_command`): one left out would be the other one's. Where the new engine's files are not whole, the page
  ticks and names the one from 0.5, and the command stops before anything runs and names both ways on; neither changes
  the engine without a word. The one from 0.5 stays for one more release.
- **Asked for before any audio work:** its files by name, and what the install says (`runtime.json`'s `engine3`, and that this
  version wrote it), as an update that gave way can leave an old program under the right names. The error has both ways on:
  the install line again, or the other engine, named as the page or the command line names it (`for_terminal`).
- **One take:** `--takes` above 1 is refused when typed; the page's options drop the number, which an old chart or an old queue
  can hold. `--seed N` is the engine's seed 1 + N.
- **Beside it in `report.json`:** `pipeline.fretformer3` (the app's commit, the install's hash, the seed, the device, the
  threads, the beats' hash, each part's onsets), and `takes` is null. No path. `pipeline.engines` names it for both parts.
- **`progress` events** (`--events`) as it works: the part, what it is doing, and the share of the stage's work, which never
  goes back. The page shows them and times what is left by them (§4.5, Two engines).
- **How it runs:** Python writes the job file the engine's app would write and runs the engine's own command, once a part,
  against one cache a song, so the second part and every other seed reuse the separation and the beats. The one line of
  JavaScript of ours (`fretformer3_threads.cjs`, loaded before the engine) sets 3 threads a model: the engine has no
  setting for it. Processor only so far; the device and the environment variables the engine reads are pinned.
- **Where:** in the engine folder, the app in `src3/`, the models in `models3/`, the `node_modules` shared with today's
  engine. `needed(parts)` is the one list of files, the 62 of the program that a run loads among them, so a lost one is
  said before anything runs, with the install line as the way out [here: the real engine made all three parts from a folder
  with only these of its 715]. The beat finder does not start on the processor without its two
  graphics-card files, although it then loads their processor versions [here, the real engine].
- **Settings:** `fretformer3_settings.json`, the fair test's. The engine puts its own default in for a value it does not
  take, and another beat finder when one is not there, so its answer is compared with what was asked and a run that did
  otherwise is refused. The app's seed 0 is the engine's 1.
- **Beats:** the chart's own tempo map (its SyncTrack), one beat every Resolution ticks from tick 0, so the notes stand on
  them exactly; timing.json's beat times, up to 2 ms from them on the six public songs [here], give only the downbeats, and
  a downbeat is up to 20 ms from its beat there. They go into `beats.json`
  (`beats`, `downbeats`, `source`). Parts with different SyncTracks never go into one chart: a kept one is made again on the
  new beats, else the run stops.
- **When it gives nothing:** a part without notes is left out with today's warning; when no part has any, the drums go on
  alone if they were asked for, else the chart stops with a sentence of its own (`NoNotesFound`; the song's own fault,
  as no beat is: the page's list goes on past it). A song without a beat stops with "Choose
  "The one from 0.5" and chart it again" (told by the number of beats: on silence this engine says only that its
  transcription failed [here]). Files missing or cut short (an empty file, a list that does not read), stopped from outside,
  too long, a full disk and any other failure each stop with one thing to do. Nothing falls back to today's engine by itself.
- **Kept:** each part's chart, timing.json and take.json, reused when the input, the part, the seed, the device, the threads,
  the install and the part's model are the same and the files are undamaged. "The install" is a SHA-256 over the program's
  code as it is on disk, its lists, the shared models' manifests, onnxruntime's version, our settings and our preload. The
  engine's own version name can stay the same from one commit to the next, and an update can bring our new settings while the
  old program stays. The engine's cache carries the install, the
  device and the threads in its folder's name.
- **Checked:** on the six public songs, guitar and bass, its charts are byte-identical to the fair test's own runner's (12 of
  12; the engine's seed 1, processor, one boot), although that one read the original files with another ffmpeg and Node
  [docs/reports/f3-engine.md].

#### Engine A (B2) method, v1's design corrected
1. **Model:** the HF `Dvaro/autochart-models` pack at `8a88855d…` (Fretformer 2, about 0.5 GB, SHA-256s matched). It is run by our Python driver, which follows only the pack's `manifest.json`. Keep a written record of that, because the prototype's author had cloned the AGPL repo (critique G13).
2. **Inputs:**
   - the 6s stems in the manifest's channel layout (piano folded into "other"), all from the same decode, with shared-dB normalisation;
   - 32 mel frames per beat from our tempo map's beats, starting at the extrapolated lead-in beats so that pickups before the first downbeat can be charted (critique G5) [untested].
   - v1's excerpt runs fed `mix.wav` together with 1105-sample-late stems and must be re-run aligned (critique E5).
3. **Decoding:** token by token with a KV cache.
   - **Sampling settings:** default to autochart's T 0.95 / top-p 0.98, the settings behind every measured autochart number and the app's "Standard" preset (`ac_headless.cjs`) [decision]. v1's T 0.9 / top-p 0.95 is benchmarked against it in M2.
   - **End-of-stream guard:** a request for another beat after the last one counts as end-of-stream (2 of 14 runs ran away without it [here]).
   - **Windows:** split at section boundaries into windows of at most min(1280 beats, about 7000 expected tokens), with tokens estimated from onset density; warn near the 8192-token cap (critique E2) [untested].
4. **Ticks through the quantizer.** Model slot j (48 per beat) of beat i belongs at tick `(first + i)·192 + 4·j`, where `first` is the index in `lead.beats` of the first beat fed to the model (the extrapolated lead-in beats included). Engine A emits a `TimedSong` with time = `tm.tick_to_sec((first + i)·192 + 4·j) − pad_seconds`, and the quantizer takes it with the "already on our grid" flag (§2.6 step 5): exact ticks are kept, so the model's 1/24 and 1/32 positions survive the 1/16 + 1/12 grid, and spacing, chord, sustain and HOPO rules still run [untested].
5. **Checks** (design proposals, tuned in M2):
   - scan-chart playable;
   - chord share in [0.15, 0.75];
   - same-fret-repeat share ≤ 0.6;
   - notes/s within 0.6–1.4× the active 8th slots;
   - coverage of active 1-bar windows.
   - With several takes, choose per section by these checks. v1's repeat-consistency selector is dropped, because it rewards loops (critique G5). A section that fails is flagged for review (§8).
6. **Post-process:** keep the model's HOPO/strum intent (§2.6); drop taps; apply the chord limits below and our sustain rules; keep open notes on Expert only.
7. **Scope:** only Expert comes from the model; the lower tiers come from our reducer (§2.11).
8. **Execution provider:** the CPU by default (v1: it avoids mixing CUDA DLLs). autochart's decoder is barely faster on CUDA, so a CUDA or DirectML provider with IO binding (keeping the KV cache on the GPU; critique E1; v1 listed DirectML as an M5 option) is an M2 benchmark item, not a plan [untested].

- **CPU-only, guitar-only mode:** Fretformer 2 Lite reads the mix and needs no separation (P 0.89–0.91, R 0.70–0.73 against guitar-stem onsets on an excerpt [here]).
- **Engine B** (v1, for reference): an active-8th-slot rule plus an optional logistic-regression slot classifier, CQT/pYIN pitch, and a rank-based fret map (`map_v2`, a re-implementation of midi-ch's idea; the GPL code is not copied). Its evidence was measured on the oracle grid on excerpts: 8ths-while-active F 0.816, LR 0.893, lane κ 0.20 [here].

#### Chords, HOPOs, opens and sustains
- **Chords:** audio gives no chord signal (chord AUC 0.01–0.45 with sign flips [here]), so chords are style rules or the model's.
  - Goal 2 Expert limits (v1): shapes adjacent, skip-one or span-3; no G+O; 3-note chords ≤ 5 % and never with both G and O; no 4- or 5-note chords; muted chugs become single notes.
  - Same-EP human charts use 68–69 % chords, so the UI has a chord-density slider.
- **HOPOs:** §2.6. **Taps:** none. **Opens:** Expert only, and only if the model emits them.
- **Sustains:**
  - Sustain if the gap to the next note is ≥ 0.75 beat. End a gap before the next note: max(85 ms, 1/16 note) on Expert and Hard, 1/8 on Medium, 1/4 on Easy.
  - Drop sustains shorter than **max(200 ms, 0.75 beat)** on Expert and Hard (critique E9: CAT/RBN set 3/16 at 71–160 BPM, and Harmonix's shortest Expert sustains are 0.625–0.75 beat).
  - Imported and model sustains are clamped to these limits. autochart's sustains end less than 40 ms before the next note in 27–31 % of cases on the test-song takes, and `badSustainGap` fires 29–336 times per reference song [here].
  - M2 compares the source's sustains with the 0.75-beat rule (v1: that rule reproduces Harmonix sustains with F 0.95–0.99 [here]).

#### Evidence

| engine | Expert F1@50 | note |
|---|---|---|
| autochart | 0.86 (6 songs) | wins 6 of 6; paired +0.283 [0.199, 0.350] over chartgen and +0.266 [0.193, 0.373] over STRUM [here, 5070]. Car Seat Headrest community charts: 0.81 / 0.78, against an 8th-note grid on the human map at 0.86 / 0.77. Mean lane-direction κ 0.465, but 0.37 / 0.39 on those two songs; exact-lane agreement 0.07–0.41. |
| chartgen | 0.57 | ceiling 0.711 at ±100 ms; about 0.64 after removing its lag [est.] |
| STRUM guitar | 0.59 | 0.30 on Kimochi Warui; lanes no better than the trivial baseline |
| Engine B rules | 0.816–0.893 slot F | oracle grid, excerpts |
| Engine A (B2) | — | never scored (critique E5) |

- **Run time (critique E1, confirmed on the 5070):**
  - The test song's Expert job decoded 3531 tokens in 189.3 s on CUDA; the whole job took 228.8 s [here, 5070].
  - Decoding ran at 12.3–40.7 tokens/s on CUDA against 10.1–35.2 on the dev container's CPU [here, 5070; here].
  - The critique's decoder benchmark gives about 8.6 + 0.0079·L ms per step (L = context length) on 3 threads, i.e. 107–204 s per take for the test song [here].
  - Three takes of autochart's engine cost about 9.5–11.4 min [here, 5070].
- **Caps:** 1,280 beats and 8,192 tokens [doc, manifest]. Dense songs hit the token cap first: Lucretia used 9.0 tokens/beat, so about 910 beats. The test song used 3,531 tokens over 933 beats [here, 5070]. A take that reaches either is continued in pieces ("A take cut short by the engine's budget", above; M5-02).
- **Faults to scaffold** [here, 5070]: no star-power token; `badSustainGap`; lower tiers not nested.
- **Seed variance:** chord share 15–90 % across seeds [here, v1]; 239 vs 166 Expert onsets in 120–180 s between two takes [here].

- **Confidence:** Goal 1 medium; Goal 2 low.
- **Would change it:**
  - the owner rejecting non-commercial weights (then rules or a Basic Pitch route, both unmeasured, and neither free of NC weights while they use htdemucs_6s stems);
  - the owner choosing D or B1;
  - the B2 vs B1 benchmark above;
  - the level-mismatch test (critique G5) showing that our ×1 level hurts the model.

### 2.8 Bass (5-fret)
Since 0.6.0 Fretformer 3 charts the bass (§2.7, The new engine); the rule engine here runs with `--engine fretformer2`.
- **Goal 1** (if the friend plays bass, or in M1b):
  - Take STRUM's bass onsets, read with the per-song trim (§2.6), as the timing baseline. The quantizer removes the offset it measures against our grid (+35.0 ms on the grid from the audit's local drum beats [here, quantizer check]); the audit's +22.6 ms against its proxy, about 16 ms later than a human, is a diagnostic only.
  - Re-lane them from pYIN pitch on the bass stem with v1's rank/contour mapping.
  - Drop notes after 402.4 s, where the stem is silent. As built, assemble removes from every taken level each onset
    that lies wholly before the stem's first frame within 30 dB of its P95, or wholly after its last (`active_span`,
    `TRIM_DB`; a stricter floor than the 25 dB silence warning, so a quiet intro or fade-out keeps its notes). Nothing
    is trimmed if Expert would lose every note, and a part's `trim_silence` turns it off [code]. On the test song this
    removes the 2 trailing bass notes (402.503 and 405.038 s); 25 and 30 dB give the same trim. Onsets in a silence
    inside the song are only warned about (§9, Q23) [here, review].
  - **The new engine's guitar and bass are not trimmed** (`"trim_silence": false`, which the pipeline writes for them)
    [code]. On 24 songs the trim took 39 to 105 of its guitar notes off five of them; four of those songs scored lower
    for it (docs/reports/f3-proof.md). 74.5 % of its guitar notes over a silent stem had a human partner, against 85.6 %
    of the others: the separation can put a guitar into another stem. Of what the trim takes from the old engine 15.9 %
    had one, so there it stays.
    - The same key ends the warning and the preview's "notes in silence" flag, as neither means a fault there;
      report.json's `silent_onsets` still has the count, and the gap flag stays.
    - **What it costs:** on a song where the guitar rests while others play, the engine's stray notes stay. Of the five
      songs one, f01, scored better with the trim (6 % of its notes over silence had a partner). Nothing in the app
      tells such a song from the others. Read again without the trim, guitar is +0.0003 F1@50 (-0.0001 to +0.0009) from the
      engine's own files, where it was -0.0048; f01 fell from .777 to .756, as only 4 of the 137 notes it got back had a partner.
    - A rule for where the whole song is silent (nothing at -60 dBFS around the note, before the first sound or after
      the last) took none of 201,861 onsets in 228 kept charts, so it is not built. In two songs padded with 45 s of
      digital silence before, in the middle and after, the engine wrote no note there. Hiss and crowd noise: not tried.
  - Fill held notes the stem plays but STRUM missed (16 gaps of ≥ 2 s) with v1's HFC onset rule [untested].
- **Goal 2:**
  - Our rule engine is the product engine. Score it on the 5 bass references (F1@50 after offset removal, lane-direction κ), with STRUM onsets plus pYIN re-lane scored beside it as a benchmark only.
  - **STRUM is never shipped in Goal 2.** It has no LICENSE file and no installer; basic-pitch's TensorFlow pin has no wheel for Python 3.12, while the bootstrap installs CPython 3.13; it has 18 unsafe `torch.load` calls [here, practicality audit]; it used 174–1,189 CPU-s per audio minute [here]. If STRUM's bass wins M2, the next step is to match its gain with our own onset stage. Any shipped-STRUM route (a separate environment or WSL, after a LICENSE) is an owner decision (§9 Q14).
  - **The rule engine (v1):**
    - HFC onset envelope on the bass stem, `librosa.util.peak_pick` (delta 0.05–0.07), snapped per §2.6;
    - `librosa.pyin` (fmin 30, fmax 400), median 20–150 ms after the onset;
    - `map_v2` per phrase window, register per section, no chords, no open notes.
  - **As built** (`songcharter/engines/bass.py` [code]): the three rules above with delta 0.07, onsets at least 60 ms
    apart and not snapped (the quantizer snaps them); pYIN on the stem resampled to 22.05 kHz (frame 2048 holds two
    periods of 30 Hz there), hop 220, in 30-s chunks with 1 s overlap; the note's pitch is the median of the voiced
    frames 20–150 ms after its onset; the leakage gate of §2.2 over −50 to +200 ms; `map_v2` as the prototype code
    (12-note windows in phrases split at 1.5-s gaps), not v1's prose version; register per section not built (the
    engine has no sections). Sustains where the pitch track holds the note's pitch (±1 semitone, octave errors
    allowed, the stem within 30 dB of the mix, dropouts to 35 ms bridged), at least 200 ms, ending 85 ms before the
    next note at the latest [decision; §9 Q28]. No HOPO flags. Output: `notes.chart` on a constant 120 BPM map plus
    `engine.json`, read with `read_song` at offset 0.
  - **Cost:** 9.5–24 s per song on the dev CPU, pYIN 80–85 % of it [here, bass engine run]; 21.1 s for the test
    song in the pipeline run [here, pipeline run].
  - **pYIN cost:** budget 20–50 s per song, or run it only around onsets (critique E10). It measured 1.5 s per 30 s at the default hop, about 21 s for the test song [here]. At 44.1 kHz, fmin 30 needs frame_length ≥ 2941.
  - **Fallback:** torchcrepe-tiny (contour 0.989 on Kimochi Warui, slower [here]).
- **Evidence:**
  - **STRUM:**
    - on the references, F1@50 0.59 and lane direction 0.57 against a trivial 0.53 (κ 0.21) [here, 5070; κ here, bass engine run];
    - on the test song [here, drums/bass audit]: combined proxy F1 0.476 / 0.635; its lane follows pitch on only 0.331 of pitch changes (the human chart on Take Me Out: 0.815); 54 of 309 active seconds have no note; its Easy has 0.024 of Expert's onsets.
  - **One global offset** lifts STRUM bass from 0.611 to 0.732 (+20 ms, 3 CPU-run songs) [here].
  - **Our rules on whole songs** [here, bass engine run; 6s stems; Expert]: raw on the constant map F1@50 0.722,
    F1@100 0.779, lane direction 0.752 (trivial 0.541), exact lane 0.357; after our quantizer F1@50 0.800 (Take Me
    Out 0.912, All the Small Things 0.735, Lucretia 0.912, Creep 0.689, Kimochi Warui 0.752), F1@100 0.811, lane
    direction 0.781 (trivial 0.542), exact lane 0.356, density 1.30×, sustain share 0.18 (human 0.20, per song far
    apart). The quantizer's merges write chords (Creep 0.074, Lucretia 0.045). The leakage gate removed 2 onsets in
    five songs. delta 0.05 is worse (quantized 0.776). v1's 0.863 was oracle-grid on its own development excerpts
    (Kimochi Warui and Foo Fighters' "Breakout"). pYIN contour agreement is 0.97–1.00 on 3 of 4 excerpts [here, v1];
    basic-pitch's is 0.65–0.74.
    - Lane-direction κ (unweighted Cohen's κ over {−1, 0, +1} from score.py's confusion matrix, ±100 ms matching on
      consecutive reference onsets: the recipe behind autochart's 0.465; the always-same baseline has κ 0), after
      our quantizer: 0.733 / 0.532 / 0.571 / 0.427 / 0.798 (Take Me Out / All the Small Things / Lucretia / Creep /
      Kimochi Warui), mean 0.612; raw, mean 0.561; STRUM as scored 0.409 / 0.221 / 0.098 / 0.160 / 0.180, mean
      0.214. κ is well above chance on all 5 (All the Small Things 0.53, 95 % CI 0.46–0.60), although agreement there
      (0.827) is under the always-same 0.845, because 84.5 % of that reference's pairs repeat the lane.
  - **Against STRUM, like for like** [here, bass engine run]: STRUM's `notes.mid` through exactly the engine's
    assemble config (bass only, offset auto, hopo forced, 6s bass and drums stems, its phase offset as time shift),
    on the 3 songs with a STRUM folder here:

    | | Take Me Out | All the Small Things | Kimochi Warui | mean |
    |---|---|---|---|---|
    | ours, after our quantizer, F1@50 | 0.912 | 0.735 | 0.752 | 0.800 |
    | STRUM through the same quantizer | 0.848 | 0.897 | 0.519 | 0.755 |
    | STRUM, its own median removed | 0.782 | 0.886 | 0.361 | 0.676 |
    | STRUM's folders as scored | 0.665 | 0.805 | 0.361 | 0.611 |
    | κ, ours | 0.733 | 0.532 | 0.798 | 0.688 |
    | κ, STRUM through the same quantizer | 0.451 | 0.162 | 0.266 | 0.293 |

    - The quantizer applied +33.4 / +25.1 / 0 ms to STRUM (0: Kimochi Warui's estimate was untrusted) and +19.7 /
      +23.6 / +14.3 ms to ours.
    - Lucretia and Creep only have GPU score files here. STRUM's F1@100 there (0.883 / 0.571) is under our quantized
      F1@50 (0.912 / 0.689), and on the 3 measured songs STRUM's quantized F1@50 never exceeded its F1@100, so we
      probably lead on both [inference].
    - All the Small Things is STRUM's: we over-chart it (precision 0.598, 1068 onsets against the human 670).
  - **Test song:** 820 onsets, last at 401.7 s; its lane follows pitch on 0.679 of pitch changes (STRUM 0.331, the v1
    chart 0.330) and leaves 32 of 309 active seconds empty (STRUM 54) [here, the drums/bass audit's checks re-run in
    the bass engine run]. The v1 chart's bass has STRUM's lanes unchanged (exact lane agreement 1.0): the Goal 1 pYIN
    re-lane was not applied.
- **Confidence:** medium-low (measured on 5 songs, 4 held out). **Would change it:** more references; the friend playing bass (which raises the priority); pYIN octave errors lowering lane direction.

### 2.9 Drums (4-lane pro)
**Goal 1** (if the friend plays drums, or in M1b):
- Use STRUM's drums for the lanes (pads and cymbal flags).
- Re-time them: add back the per-song trim (69.7 ms on the test song), let the quantizer remove the offset it measures against our grid (+32.3 ms on the grid from the audit's local drum beats [here, quantizer check]; the audit's ≈ +34 ms against its proxy is a diagnostic), quantize. This also clears the 26 off-grid notes.
- Add our own tiers (Easy keeps cymbals), star power and fills.
- **ADTOF's existing test-song chart** is an available input: 1,595 notes from 1,185 hits on the 6s drum stem, stem lag 0, sync OK [here, ADTOF test]; the quantizer measures its offset at +3.3 ms [here, quantizer check]. Check it against the audit's 71 missed kick-like onsets.
- Merge in ADTOF kicks only if the fusion test, re-run with de-duplication per grid slot, gives kick F1 ≥ STRUM's on the 3 references (§2.14, C4).

**Goal 2:** ADTOF is the provisional product engine for onsets and kicks, on condition of a lane mapper better than v1's `drummap2` [decision: the ADTOF test calls ADTOF "worth keeping as a candidate" and names the lane mapper as the experiment to run before choosing]. STRUM stays the lane benchmark and the Goal 1 source; it is never shipped in Goal 2 (reasons in §2.8).
- **Model:** ADTOF Frame_RNN through our pure-PyTorch re-implementation (73 lines; no madmom, TensorFlow or torchaudio), written from reading `xavriley/ADTOF-pytorch`. Weights: the 3.6 MB `.pth` hosted there, loaded with `weights_only=True`. Pinned: commit 85c192e78f716ea0b111cc8a5ee4a8f6a3a4f8a9, 3,617,805 bytes, SHA-256 1bc986e5…17320. Built (`engines/adtof.py`): on the ADTOF test's own stems and librosa tempo, with the hat gate (G3) and 2x kicks off, its notes.chart equals that test's on all six songs apart from the [Song] header's name, artist and charter; scores identical to its table [here, drums engine run]. With the default 2x kicks, Lucretia's four fastest kicks become 2x kicks (N 32). Its host states no licence; the CC BY-NC-SA 4.0 label is inherited from upstream ADTOF, whose whole repository, code included, is BY-NC-SA [doc]. The port's code licence is uncertain (§4.2).
- **Fusion:**
  - kick (BD), snare (SD) and toms (TT) from the drum stem; hi-hat (HH) and cymbals (CY) from the mix. Reason: Demucs drum stems can delete the ride (CY F 0.16 on the stem vs 0.96 on the mix), while the mix adds false kicks (54 vs 26 on a test-song excerpt) [here, v1];
  - peak thresholds BD, SD, TT, HH, CY = [0.22, 0.24, 0.32, 0.22, 0.30];
  - peaks: a variant of madmom's NotePeakPickingProcessor at ADTOF's settings (the same threshold test; the maximum
    of the activation minus its moving average, and the strongest of a chain), so about 5.6 % of peaks come one frame
    (10 ms) earlier than madmom's, with no measurable change in score [here, drums engine run];
  - merge: peaks less than 30 ms (two frames) after a hit's first peak join it; no constant offset (the quantizer
    measured +0.5, +1.5, 0.0, 0.0 and −6.4 ms on the five references [here, drums engine run]);
  - G3, as built: a mix HH or CY peak is kept where the drum stem plays around it: the stem's power over ±0.5 s,
    every band, within 40 dB of the mix's. On the five references this removed 2 false hats (Take Me Out's intro,
    stem at −81 dB) and 4 real rides (Creep 192–201 s, where the stem lost the ride). Effect: F1@50 +0.001 and
    −0.003, mean −0.0004. It removed none on the test song. Reading the plan's "that window" as the hit's own window
    (the stem's highs from 2 kHz, −10 to +30 ms, 30 dB) removed 289 of the test song's 1144 mix hats, all in drummed
    passages (200–260 s and 300–400 s, where the drums/bass audit found STRUM's dropped hi-hat 8ths). In drumless
    stretches (stem 25 dB under its P95 for 2 s or more) the wide reading passes 6–9 % of frames (Lucretia 42 %).
    ADTOF fired 0–3 mix hats per song inside them. A drumless song has not been tested (§9 Q24) [here, drums engine
    run].
- **Lane mapping (`drummap2`, the baseline to beat):**

  | ADTOF class | gem |
  |---|---|
  | BD | kick `N 0` |
  | SD | red `N 1` |
  | HH | yellow cymbal `N 2` + `N 66` |
  | CY in a regular run (≥ 4 hits within ±2 beats) | blue cymbal `N 3` + `N 67` |
  | CY otherwise | green cymbal `N 4` + `N 68` |
  | TT | toms by pitch cluster (dominant 60–400 Hz peak, 1–3 clusters): lowest → green, highest → yellow, middle → blue |

  - At most 2 hand pads per hit.
  - `N 32` (2x kick) only on Expert, when kicks exceed about 6/s.
  - No accents or ghosts. All lengths 0. `pro_drums = True`.
  - Ride or crash counts beats of the mix's tempo from `beatgrid.estimate_tempo` (85–185 BPM), not librosa's. Mean
    lane −0.0009, green −0.013, blue +0.007; All the Small Things green −0.060 (148.4 against 152.0 BPM); Lucretia
    lane +0.006 (98.2 against 129.2 BPM) [here, drums engine run]. The rule is that sensitive to the beat period
    (§9 Q26).
  - 2x kick, as built: a run of more than 6 kicks, each less than 1/6 s after the one before, makes every kick less
    than 1/6 s after the run's last single-pedal kick a 2x kick. On the human Lucretia chart's kicks (one fast run of
    8 sextuplet kicks, 4 marked 2x) the rule also marks 4, but 0 of 4 match: by construction it keeps the run's first
    fast kick single, so here it marks the human's single kicks, including the on-beat kick at beat 366. The
    engine's 4 2x kicks are in that same rule phase. Choosing the phase is open (M2). No other reference has 2x
    kicks, and the rule marks none of Creep's 69 short fast gaps [here, drums engine run].
- **Lane mapper work (M2):** a better rule-based mapper on ADTOF's activations. A learned classifier comes in M5 and needs the owner's consent for training data. The known failure: on Take Me Out ADTOF's lanes agree with the human chart only 0.283 of the time, because it puts many snare hits on yellow (840 yellow candidates against 348 in the human chart) [here, ADTOF test].
- **Collisions** (critique G7): `.chart` cannot hold a cymbal and a tom on the same pad and tick. The cymbal stays; the tom moves to a free tom pad (yellow first, as Rock Band does), or is dropped when none is free (`quantize.py`, `reduce.py`) [code]. RBN's other option, moving the crash to green, is not implemented. M1 reports the dropped count. The Kimochi Warui ADTOF run dropped 89 same-pad collisions [here, ADTOF test]. The ADTOF engine resolves them itself as the ADTOF test did: the tom is dropped (Kimochi Warui: 82), so `quantize.py`'s move to a free tom pad never applies to it (§9 Q25) [here, drums engine run].
- **Cost:** ADTOF itself takes 13–30 s per song on 3 threads (the ADTOF test's totals minus separation) [here]. The engine on 2 threads: 12.7–17.0 s per reference with the model run, 26.5 s for the test song, 7.6 s with its activations cached [here, drums engine run]; 20.3 s for the test song inside the pipeline run [here, pipeline run].

**Evidence, whole songs, 5 references, `score.py`** [here, ADTOF test; STRUM from the 5070 run]:

| | F1@50 (pad-blind) | F1@100 (pad-blind) | kick | red | yellow | blue | green | exact lane agreement |
|---|---|---|---|---|---|---|---|---|
| ADTOF | **0.967** | **0.967** | **0.986** | 0.854 | 0.705 | 0.522 | 0.405 | 0.585 |
| STRUM (GPU) | 0.897 | 0.941 | 0.938 | 0.873 | 0.729 | 0.552 | 0.400 | **0.687** |
| ADTOF engine (seeded 6s stems) [here, drums engine run] | 0.967 | 0.967 | 0.986 | 0.855 | 0.707 | 0.529 | 0.397 | 0.585 |
| ADTOF engine after our quantizer [here, drums engine run] | 0.962 | 0.967 | 0.980 | 0.846 | 0.705 | 0.529 | 0.388 | 0.586 |

- **Not like for like.** ADTOF's charts were written unquantized (a constant 120 BPM map at resolution 480, 1 tick ≈ 1.04 ms); STRUM's are snapped to its own grid and run late, losing about 0.04 to lateness (0.897 at ±50 ms, 0.941 at ±100 ms). After our quantizer [here, drums engine run]: ADTOF F1@50 0.967 → 0.962. Lucretia 0.988 → 0.968 on a grid with beat F1 0.26; F1@100 0.986. Lane agreement unchanged. STRUM's CPU charts (Take Me Out, Kimochi Warui, All the Small Things) go from 0.938 to 0.956, with kicks 0.979 → 0.988 and lane 0.628 → 0.636. On those three songs ADTOF gets 0.961, kicks 0.977, lane 0.385. So after offset removal the onset gap is about 0.005, not ≤ 0.026, and STRUM's kicks are ahead. STRUM's GPU charts of the references are not in the dev container, so they were not re-scored.
- **Metrics:** onset F1 in `score.py` is pad-blind (all pads at one tick form one onset). Exact lane agreement requires the whole pad set of a matched onset to be identical, ignoring cymbal flags [code]. Per-pad columns are per-pad F1@50.
- **Per song F1@50,** ADTOF / STRUM: Take Me Out 0.947 / 0.846; Kimochi Warui 0.978 / 0.985; All the Small Things 0.961 / 0.886; Lucretia 0.988 / 0.880; Creep 0.961 / 0.889. ADTOF's kick F1 on Take Me Out is 0.981.
- **ADTOF timing** against the human charts: −1.5 to −6.8 ms on the four Harmonix songs, −28.0 ms on Kimochi Warui (a chart about 22–25 ms late [here, v1]).
- **Fusion attempts** (3 songs with STRUM CPU output) [here, ADTOF test]:
  - ADTOF times with STRUM's hand lanes lowered lane agreement to 0.489 / 0.550 / 0.496 (STRUM CPU alone: 0.673 / 0.697 / 0.514).
  - STRUM plus ADTOF's extra kicks lowered Take Me Out F1 from 0.933 to 0.887 and kick F1 from 0.982 to 0.892.
- **STRUM run to run:** CPU and GPU runs differ on the same song (Take Me Out: CPU 0.933 at +3.8 ms, GPU 0.846 at −19.9 ms; cause unknown).
- **STRUM on the test song** [here, drums/bass audit]:
  - all-hit proxy P / R / F1 0.951 / 0.843 / 0.893;
  - +33.9 ms against the proxy (by region +38.0, +18.9, +23.1 ms; the human on Take Me Out sits at +8.75);
  - 71 kick-like onsets with no kick or snare charted;
  - hi-hat 8ths dropped in 240–260 s and 310–340 s;
  - ladder X / H / M / E 1238 / 1220 / 860 / 398 with 0 cymbals on Easy (human: 0.853 / 0.648 / 0.534 of Expert, with 34–59 % cymbals on Easy).
- **Practicality** [here, practicality audit]: STRUM used 174–1,189 CPU-s per audio minute in the dev container. Two runs died in a WSL VM reported at about 15.5 GB [reported in the practicality brief; not logged]; STRUM's peak RSS is unmeasured. It has no installer, 18 unsafe `torch.load` calls, loads only 5 of its 7 ensemble models, and has no LICENSE file.
- **v1's excerpt figure** (pro-lane F 0.844) is partly a tuning-set number. On same-song held-out excerpts it is 0.813 (critique E4). Pro-lane F is v1's metric; `score.py` does not compute it.
- **Training overlap is possible for both tools:** ADTOF trained on Rhythm Gaming World custom charts [doc]; STRUM's drums probably trained on 3 of the Harmonix references [here, claims audit].

- **Confidence:** Goal 1 medium; Goal 2 medium-low.
- **Would change it:**
  - A lane mapper on ADTOF's activations that misses the drum-lane rule of §3.2 (mean exact lane agreement ≥ STRUM's mean − 0.02, and on every song ≥ STRUM's on that song − 0.05) without losing more than 0.01 F1@50. Then we train our own, or the owner decides on a shipped-STRUM route (§9 Q14).
  - The de-duplicated fusion still lowering kick F1. Then Goal 1 keeps STRUM's kicks only.

### 2.10 Star power, solos and drum activation lanes
**Guitar and bass star power** (v1's rules):
1. **How many:** K = round(total beats / 40), about 24 for the test song. Humans chart 11 (Harmonix) to 14 (customs) phrases per song [here, v1]; on 175–288 s references that rate is consistent with beats/40 [est.]. The beats are those of the first to the last Expert onset, counted at most at 160 BPM (`StarPowerRules.max_bpm`; the span's average tempo), so at most one phrase per 15 s (M6-01, below).
2. **Shape:** one measure, starting on its first note (92–98 % of human phrases start on a note). `S 2` covers [T, T + len).
3. **Exclusions:** none in the first 4 measures after the first note or in the last 8 measures.
4. **Score per measure:** +2 contains a sustain; +2 first measure of a section; +1 lead-like (guitar loud, vocal stem quiet). A candidate needs at least 2 Expert notes.
5. **Placement:** split the song into K equal windows and take the best measure in each, at least 24 beats apart.
6. **All difficulties:** copy the phrases to every difficulty. The reducer guarantees ≥ 1 note per phrase on every track and difficulty, so `emptyStarPower` = 0.

**Star power on fast songs (M6-01)** [here, M6-01]. On a grid the octave pass doubled (§2.3 step 7) the beats double,
and so did K: the power-metal song got 5.04 phrases a minute where its three human charts have 3.03–4.44. Measured on
every human chart of the reference set and the stress set (`eval/scorer`'s chart reader, numbers only; each chart's
own tempo map, first to last Expert onset), phrases per song (per 40 of the chart's own beats):

| song | tempo (BPM) | guitar | bass | drums |
|---|---|---|---|---|
| kimochi_warui | 107 | 8 (0.64) | 6 (0.56) | 7 (0.57) |
| drunk_drivers | 117 | 10 (0.95) | – | – |
| take_me_out | 105.5 | 11 (1.03) | 11 (1.03) | 10 (0.93) |
| all_the_small_things | 147.5 | 10 (1.03) | 9 (0.92) | 10 (1.03) |
| lucretia | 97 | 9 (0.97) | 9 (0.97) | 9 (0.97) |
| creep | 92 | 13 (1.48) | 13 (1.47) | 12 (1.36) |
| sooth, 2 charts | 77 | 21, 29 (1.21, 1.67) | 21 (1.25) | – |
| break, 2 charts | 115.5 | 7, 6 (0.88, 0.75) | – | – |
| troop, 3 charts | 200 | 17, 15, 22 (0.69, 0.61, 0.89) | 16 (0.65) | 16 (0.65) |
| pm2, 5 charts | 200 | 30, 40, 36, 35, 12 (0.84, 1.12, 1.01, 0.98, 0.34) | 29 (0.81) | 26, 36 (0.73, 1.01) |

  - **Per beat, not per second.** Under 150 BPM the 21 human parts write a median 0.97 phrases per 40 beats
    (0.56–1.67) and 2.65 a minute; at 200 BPM the 13 parts write 0.81 per 40 beats (0.33–1.12) and 3.99 a minute. So
    the rate follows the beats, a little under them on the fast songs (0.84 times), and a count in seconds does not
    fit: the fast songs' humans write half again as many a minute.
  - **The fit.** Each rule's K on each human chart's own span, against the chart's count, as the mean |log(K / n)|
    over the 25 song-parts (each song-part the mean over its charts): beats/40 0.226 (guitar alone 0.216); a count in
    seconds 0.239 at one per 20 s, 0.251 at one per 22.5 s (the best near the slower songs' median, 22 s); the
    doubled grid's beats halved (counting on the first grid) 0.253; beats/40 counted at most at 150, 160 or 170 BPM
    0.194, 0.195, 0.201 (guitar 0.207, 0.204, 0.203). The ceiling's gain holds with either fast song left out
    (without troop: 0.200 → 0.193 at 160; without pm2: 0.226 → 0.199), and the fit is flat from 130 to 165 BPM, so
    160 is not a tuned point: it is the plateau's middle and the value the set gives without troop. Every reference
    and the shred song's grid (154 BPM, the span's average) are under it, so their counts do not change.
  - **The rule:** K = round(min(beats, minutes × 160) / 40). pm2's guitar alone fits the old count better (its five
    charts' median is 35), troop's three parts and pm2's bass and drums the new one; the evidence is two fast songs,
    both power metal at 200 BPM.
  - **Evaluation** (1 CPU take on the kept folders, `--rerun bass` on both sides, main f3b9ebb against the branch):
    the golden diff (`--expect none`) has no change at all, every song's hashes, counts and scores identical. The
    stress set: troop's guitar 25 → 20 phrases (5.04 → 4.04 a minute; its humans 3.03–4.44), bass 24 → 19 (the
    human 3.24 a minute), drums 25 → 20 (3.24); pm2's guitar 36 → 29 (4.94 → 3.98; the humans 1.65–5.49), bass 36 →
    29 (the human 29, 3.99), drums 35 → 28 (3.83; the humans 3.57 and 4.95). The shred song and the rock song are
    unchanged, and so are every solo (troop's covers the human main solo 0.97–0.98, pm2's 0.96–1.00) and every other
    stress score: 14 of 882 numeric fields differ, all our star power a minute. A few drum onsets on the lower levels of the
    two fast songs moved with the fills (the reducer keeps a note in each phrase and fill: troop Hard 1782 → 1776,
    Medium 901 → 900, Easy 745 → 748; pm2 Hard 2339 → 2340, Easy 952 → 950); `stress.py compare`: no regression.
  - **The shred song:** this rule left it above its two charts (35 phrases, 3.89 a minute, against 2.33–3.23), its
    grid at twice their tempo (154 against 77 BPM). M6-06's halving (§2.3 step 7) builds it at 77 BPM, and the rule,
    which counts beats, then places 1.89 a minute, under the humans': the open problem there is a beat-counted rule
    at a slow tempo (M5-99), not the grid's octave. report.json's `phrases.<part>.star_power_count` has the rules,
    the span in beats and seconds, the beats counted, the target K and the phrases placed [code].

**Drums: activation lanes first, then star power** (critique G16, E11):
1. **Activation lanes (`S 64`):**
   - one measure long, ending on its activation note on a measure line; placed at section changes first, then in every
     star-power gap, then wherever 4 measures pass without one (`period_measures`); at least 4 measures apart; none in
     the last bars [code];
   - **crash ending:** a preference, never a requirement. A crash line wins only among the lines a fill may take, and
     `check_phrases` warns (`fillNoCrash`, Expert only) when fewer than half of the Expert fills end on a crash (the
     four Harmonix test references: 0.63–1.00). A hard rule would cost the ADTOF build nearly all its fills, and then
     its drum star power, since ADTOF writes the test song's crashes as hi-hats [code; here, review];
   - **target count:** about one every 4 measures of drumming (Harmonix test references: median gap 4, 5.0–8.7 fills a
     minute; 19–24 on 3–4 minute songs) [decision, in the review: the target is per minute of drumming, which keeps
     the chart closest to the human charters; YARG's generator also steps 4 measures]. The phrases fix's rebuilds of
     the test song got 32 / 29 fills (STRUM / ADTOF drums) on 6:52, 5.4 / 4.9 a minute, at the low end of the Harmonix
     rate [here, review];
   - written on **every drum difficulty**, each ending on a note that exists on that difficulty. scan-chart checks `noDrumActivationLanes` per track, and only when that track has star power, more than 50 notes and more than 60 s [here, critique].
2. **Star power in the gaps:** never overlapping, touching or immediately following a lane. Drums may get fewer phrases than guitar (Encore does not require drum star power; scan-chart skips `noStarPower` on drums).
3. **Unit-test the scheduler** on the test song's 242 bars.

- **Evidence:** human charts have 89 activation lanes across 5 songs (3, 24, 23, 20, 19), mostly 4 beats long; 2 overlap a star-power phrase (1 lies fully inside) [here, comparison]. v1 cites a Harmonix median of 26 per song. STRUM's 8 lanes all sit inside its star power, which reflects how they were placed, not the music.

**Solos** (guitar only; the friend asked for solo trackers, Clone Hero's hit percentage on a solo section):
- **Candidates:** an allin1 "solo" section, or at least 8 bars where the vocal stem is below −30 dB (relative to its P95) while the guitar stem is at or above its P75 [thresholds never tuned; here, solo evaluation]. Only the first is built. assemble's `solos: "stems"` tests the stems on the "Solo" sections alone (`solo_sections` skips every other section before the test runs), so it is the label and the stem test together; the 8-bar stem rule was never built [code; here, solo evaluation].
- **Goal 1:** start from autochart's Expert solo spans (67.9 s for 8.2 s; 218.1 s for 40.6 s) [here, guitar audit]. They begin near where its half-tempo stretches begin (67.2–89.6 s and 218.5–230.3 s), so keep them only after a listening check.
  As built, assemble drops the tools' solos. "stems" placed none on the test song: the vocals stem is active in 56 %
  and 95 % of allin1's first two "solo" sections on v1's ft stems, and in two of the three parts of the third. v1.1
  puts them by name on the two the friend confirmed (`solos: ["Solo 1", "Solo 2"]`, names allin1's own label gave
  them): [167.347, 194.217] and [234.967, 258.42] s [code; here, solo evaluation].
- **Goal 2, the solo evaluation** [here, solo evaluation]. Each rule through `place_solos` on pipeline-shaped builds
  (the five stems the pipeline hands assemble, lead-in 2.5 s, the GPU take seed 20260609, Expert only), against the
  human solos of the six references: Kimochi Warui [249.083, 267.028] and Lucretia [140.725, 217.742] s; the other
  four have none. "Found" is at least 50 % of the human span covered; a false solo overlaps no human solo; note
  recall and precision count the human chart's Expert onsets (576 inside human solos). Pooled, placed spans:

  | sections | rule | human solos found | false / predicted | note recall | note precision | predicted s |
  |---|---|---|---|---|---|---|
  | fold 0 | off | 0/2 | 0/0 | 0.000 | – | 0 |
  | fold 0 | **labels** | 1/2 | 2/3 | 0.889 (512/576) | 0.646 (512/792) | 124.6 |
  | fold 0 | stems (= label and stem test) | 1/2 | 1/2 | 0.889 | 0.906 (512/565) | 90.3 |
  | fold 0 | stem test on every section | 1/2 | 3/4 | 0.889 | 0.735 (512/697) | 122.1 |
  | fold 0 | union (label or stem test) | 1/2 | 4/5 | 0.889 | 0.554 (512/924) | 156.3 |
  | ensemble | labels | 1/2 | 4/5 | 0.889 | 0.533 (512/960) | 168.4 |
  | ensemble | stems | 1/2 | 1/2 | 0.889 | 0.906 (512/565) | 90.3 |
  | ensemble | stem test on every section | 1/2 | 4/5 | 0.889 | 0.714 (512/717) | 126.8 |
  | ensemble | union | 1/2 | 7/8 | 0.889 | 0.460 (512/1112) | 204.9 |
  | librosa | labels = stems | 1/2 | 1/2 | 0.889 | 0.939 (512/545) | 83.2 |
  | librosa | stem test on every section = union | 1/2 | 6/7 | 0.889 | 0.630 (512/813) | 147.9 |

  - Every rule but "off" finds Lucretia's solo and none finds Kimochi Warui's (every allin1 run calls it a chorus),
    so only the false solos separate them. On fold 0, "labels" adds Creep 171.1–186.3 s (inside the human bridge) to
    the one false solo "stems" also makes (Take Me Out 191.5–205.0 s, the human chart's main_riff_4), and runs 19 s
    past Lucretia's solo (to 236.7 s; precision there 0.859 against 0.998).
  - **The test song reverses them.** On the pipeline's own sections (fold 0 on the 6s stems) "labels" places
    [167.346, 180.709], [234.966, 258.419] and [317.782, 368.275] s: all of Solo 2 and the first 13.4 of Solo 1's
    26.9 s (0.497, just under the 50 % rule; allin1 calls 180.94–194.41 a chorus there), plus a third span, Solo 3,
    that nobody has confirmed either way. On v1.1's sections it reproduces both delivered solos exactly, plus Solo 3
    (317.8–381.8 s). "stems" and the stem test place none on any sections source, as the end-to-end run's report.json
    did: Solo 1's vocals share is 0.561 (lead 0.286) and Solo 2's 0.863 (lead 0.611), where the test passes at most
    0.25 and at least 0.5 (Kimochi Warui's human solo: 0.905 and 0.19; Lucretia's 0.012 and 0.779).
  - Through the pipeline itself (the defaults, the CPU take, the same fold-0 sections) the test song got these three:
    [167.346, 180.709], [234.966, 258.419] and [317.782, 361.726] s, the third ending on the CPU take's last onset in
    Solo 3D [here, pipeline-defaults runs; §5 M3].
  - The ensemble (what CUDA ran before M6-10) misses Solo 1 entirely (it calls it Chorus 2B) and places
    [234.966, 258.419] and [304.256, 385.176]; librosa misses both. "union" equals "labels" on the test song and
    gains no solo anywhere; "intersection" equals "stems" on all seven songs and three sections sources.
- **Decision** (`pipeline.Options.solos`, `--solos`) [decision, on this evidence]: **"labels" by default**: every
  section allin1 labels Solo, within the placement rules below. The friend asked for trackers, and a missed solo costs
  him one where a false one is a tracker he can ignore. The cost depends on the sections allin1 gives. On fold 0
  (what every device runs since M6-10, his CUDA PC too): 2 false solos against the stems' 1 in six songs, one extra
  false tracker every six songs, for trackers on all of Solo 2 and half of Solo 1 on the one song he plays. On the
  ensemble, which CUDA ran before M6-10: 4 against 1, one extra about every two songs, and Solo 2 alone on the test
  song, Solo 1 missed (§9 Q29; the ensemble measured as allin1 1.1.0 on the CPU). Even so "labels" gives that song a
  tracker where "stems" gives none. A list of names (`--solos "Solo 1,Solo 2"`) overrides it; "stems"
  and "off" remain, and both "stems" and names need the guitar charted (refused without it, like `--takes`).
  assemble's own default stays "off". No new mode was needed: the union would only add false solos.
- **The evidence is weak:** 2 human solos in 6 songs; Lucretia is in allin1's Harmonix training data, so the label's
  one success on the references is in-sample, and out of sample no rule finds the remaining solo. The case for
  "labels" rests on one song whose two solos the friend confirmed but nobody charted, and Solo 1's 0.497 is
  borderline. The ensemble runs were allin1 1.1.0 on the CPU, not all-in-one-infer on CUDA; the stem thresholds were
  never tuned; nobody listened to whether the busy vocals stem is singing or guitar bleed; the 6s stems give Solo 2
  0.863 where v1's ft stems gave 95 %.
- **Placement:** `E solo` on the first note, `E soloend` on the last (inclusive). Consecutive solo sections are one
  run; expect 1–4 per song (`max_solos` 4 since M7-06).
- **Length and share (M5-03)** [conventions: solo markers go on a featured lead break, not on every instrumental
  passage; a counter running for most of a song makes the bonus meaningless; here, M5-03]. On the owner's 9-minute
  shred instrumental allin1 labelled most of the song Solo (Solo 1A–1C at 64–103 s, Solo 2A–2Z at 116–535 s), so two
  markers covered about 7 minutes; on the power-metal song the Solo A–E run was one 100-s solo (134–235 s of 302).
  Three rules (`starpower.SoloRules`), set from the human charts' own solo markers (`importers.read_song`, numbers
  only):

  | chart | solos | each: measures of the chart's map (s) | share of the first..last Expert onset |
  |---|---|---|---|
  | the six references | 2 (four have none) | Kimochi Warui 8.0 (17.9), Lucretia 32.0 (77.0) | 0.064, 0.333 |
  | troop, primary | 1 | 53.0 (63.6) | 0.214 |
  | troop, alt 1 | 3 | 4.3 (5.1), 4.3 (5.1), 52.8 (63.3) | 0.248 |
  | troop, alt 2 | 4 | 4.1 (5.0), 4.3 (5.1), 15.9 (19.1), 52.9 (63.5) | 0.311 |
  | sooth, primary | 0 | – | 0 |
  | sooth, alt | 2 | 31.8 (95.9), 32.0 (96.9) | 0.357 |
  | break, primary and its lead alt | 1 each | 13.0 (27.0); 12.0 (24.9) | 0.163, 0.150 |

  14 solos on 13 charts (12 on the order's 11 without break: the same values): median 1 a chart; the 95th
  percentile of length 52.9 measures and 96.4 s; the largest share 0.357.
  1. `max_measures` **56**: the 95th percentile of length rounded up to a multiple of 8 (within 16–64). A run of
     Solo sections longer than this, or than `max_seconds`, gives its **densest window**: from a measure line to a
     measure line (or the run's own ends), within both caps, with the most Expert onsets, ties to the earlier start.
     The rest of the run on either side is split the same way while it is over a cap, and every piece is a
     candidate; the section starts inside a run play no part. A run within both caps is one candidate, as before.
     [decision, the orchestrator, 2026-11-05, after the first stress run: grouping the lettered parts from the run's
     start left the power-metal song a dense 23-measure tail that won on density, and the gap rule then dropped the
     larger part beside it, so the solo overlapped the human one by only 0.43.]
  2. `max_seconds` **100**: the same in seconds rounded up to the next 10 s (within 30–120), since the measures are
     counted on our map, which need not be the humans': on the shred song the owner's v0.1 map runs at about twice
     their tempo (154 against 80 BPM, before M6-06 halved it: §2.3 step 7), so 56 of our measures there are about
     87 s where 56 of theirs are 168 s, and on the power-metal song at about half (100 against 198 BPM), where the
     seconds cap binds.
  3. `max_share` **0.40**: the largest human share rounded up to the next 0.05 (at least 0.15), set by the shred
     song's alt chart itself: about 3.6 minutes of markers on the shred song against one human chart's 3.2. The
     owner may want a tighter share for songs with vocals (M5-00 section 8).
  **The choice** [conventions: on an instrumental, the spans where the lead stands out]: the candidates with 4
  measures and 16 Expert onsets are ranked by onset density (Expert onsets per measure, ties to the earlier start)
  and taken in that order, at most `max_solos` (**4**; 3 until M7-06, below), skipping any that starts within
  `min_gap_measures` (**4**) after a kept solo's
  end or ends within 4 before a kept solo's start. One that would take the solos' seconds (first to last onset) past
  `max_share` of the first..last Expert onset's is cut to its densest window within the budget left (measure-aligned,
  as the length rule's), or skipped when that window lacks the minimums, so a song never loses its only solo to the
  share [decision, the orchestrator, 2026-11-05, after the golden run below]; the result is sorted by start. The gap rule [decision, the
  orchestrator, 2026-11-05] keeps a split run from giving back-to-back markers while a long run can still give
  separated solos (the shred song's alt chart has two, 4:30–6:06 and 6:56–8:33). A person's names (`--solos "Solo
  1,Solo 2"`) are neither split, gapped nor share-capped: the person's choice stands, within the minimums and the
  solo cap. `report.json`'s `phrases.guitar` holds `solo_rules` (the values used, and `capped`: false with names),
  `solo_details` (per solo: start, end, measures, onsets, onsets per measure), `solos_skipped_by_gap`,
  `solos_trimmed_by_share` (the candidates as they were before the cut) and `solos_skipped_by_share`; the preview's overview draws each solo as a green band under the star power's cyan one
  [code].
  **On the owner's v0.1 charts** (4 CUDA takes; the rules rerun on their own notes and sections, numbers only;
  input seconds, as report.json and the human charts) [here, M5-03]: the power-metal song's one solo 2:14.4–3:55.1
  (101 s, share 0.34) becomes 2:14.4–3:52.7 (98 s, 41 measures on that 100-BPM map, share 0.33: the seconds cap's
  window), covering 0.87 of the human solo (2:57.6–4:01.2). The shred song's 1:04.8–1:41.2 and 1:56.0–8:18.1 (share
  0.84) become 4:17.1–5:49.2 and 6:52.4–8:16.6 (56 measures each, share 0.35; two pieces skipped by the gap, two by
  the share), covering 0.82 and 0.83 of the alt chart's two human solos (4:30.3–6:06.2, 6:56.1–8:33.0). The rock
  song is unchanged (1:46.6–2:15.3). Grouping from the run's start instead, with the gap rule, gave the power-metal
  song 2:14.4–3:35.9 (0.60 of the human solo) and the shred song three solos covering 0.84 and 0.50; without the gap
  rule, back-to-back markers on both.
  **Evaluation** (1 CPU take, warm, on kept folders rebuilt at main 8ba3cbd, against d88a6c9) [here, M5-03]. The
  golden diff (`--expect guitar`) has no UNEXPECTED change and every song's onsets and F1 are identical (pooled
  guitar F1@50: Expert 0.8527, Hard 0.8010, Medium 0.7474, Easy 0.6150). Only Lucretia's guitar changed. Its one
  solo, 140.7–236.7 s (96 s, within both length caps), would pass the share (0.40 of its 231-s span is 92 s): before
  the cut above it was skipped, leaving the reference whose human solo (140.7–217.7 s) the label found with none; now
  it is 140.7–232.2 s, 38 measures and 508 onsets of the 40-measure, 531-onset candidate. The stress set: the
  power-metal song's 2:28.2–3:59.3 (share 0.31) becomes 2:52.2–3:59.3 (56 measures, 67 s, share 0.23; the 20
  measures before it skipped by the gap), overlapping the three human charts' main solo by 0.97, 0.98 and 1.00; the
  shred song's three solos (share 0.80) become 3:01.3–3:45.3 (the 2:40.8–4:09.3 candidate cut to the budget left),
  4:25.7–5:53.0 and 7:22.7–8:46.0 (share 0.398), covering 0.86 and 0.73 of the alt chart's two human solos; the rock
  song is unchanged (1:46.5–2:15.4; 0.76 and 0.78 of its two charts' solos). The stress scores are identical but for
  the solo share (5 of 481 fields; the shred song 0.80 to 0.40, the power-metal song 0.31 to 0.23); `stress.py
  compare`: no regression.
  **On fast songs (M6-01)** [here, M6-01]: the caps count our grid's measures, doubled or not. The second 200-BPM
  song's five human charts (each on its own map, as the table above) have 18 solos: its long solo on four of them,
  56.0, 56.3, 57.3 and 57.9 measures (67.2–69.5 s, at 200 BPM); 16.5–16.8 measures (19.8–20.1 s) twice on four; 8.0
  measures (11.2–11.3 s, at 170 BPM) on three; one of 32.0 (45.2 s); shares 0.117–0.348. The humans' maps of both
  200-BPM songs are at the doubled grid's tempo, so their long solos, 53–58 of their own measures, are 53–58 of ours,
  and the 56-measure cap reproduces them: v0.2.0's candidate's solos cover the human main solo by 0.97, 0.98 and 0.97
  on the power-metal song and 0.96, 1.00, 0.97 and 0.99 on the second (its 303–370 s against the humans' 303–373 s).
  Counting measures of a bounded length (at most 160 BPM, as the star power: 56 of them are 84 s), or seconds alone
  (100 s), would lengthen that solo past every human chart's 67–70 s. M5-03's rounding over all 32 human solos (the
  95th percentile 56.8 measures and 85.5 s) would give 64 measures and 90 s: 77-s solos on the fast songs and
  Lucretia's 91-s solo cut; not adopted. So `SoloRules` is unchanged.
  **The count, 4 (M7-06)** [here, M7-01 part B's B-c2 on the 23 songs with human charts; the branch's check]. The
  human charts' median is 1 solo a chart and their 90th percentile 2–3 (M5-03), but 4 of the 23 songs have a human
  chart with more than 3: troop 4, pm2 5, s07 11, s08 5. `place_solos` re-run in process on the kept charts (v0.3.1's
  code) at `max_solos` 3, 4 and 5 and `max_share` 0.40 and 0.60: cover = the humans' solo time inside ours (the mean
  over charts with solos, on the 16 songs with human solos), inside = our solo time inside a chart's solos (the mean
  over all charts, 18 songs); "away" = a song's solo share further from its human charts' range than today:

  | rule | songs that change | cover, pooled (against today) | inside, pooled | away |
  |---|---|---|---|---|
  | 3 solos, share 0.40 (until M7-06) | – | 0.603 | 0.442 | – |
  | **4 solos, share 0.40** | pm2, s06 | 0.615 (+0.012 [0.000, +0.035]) | 0.441 (−0.001 [−0.011, +0.008]) | none |
  | 5 solos, share 0.40 | pm2, s06 | the same as 4 | the same | none |
  | 3 solos, share 0.60 | Lucretia, sooth, s07 | 0.605 (+0.002) | 0.433 (−0.010) | all three |
  | 4 solos, share 0.60 | Lucretia, sooth, pm2, s06, s07 | 0.617 (+0.014) | 0.430 (−0.012) | Lucretia, sooth, s07 |

  So the count went to 4 and the share stays 0.40 [decision, the orchestrator, M7-00 section 11]. The two songs
  that gain a solo: pm2 (its humans 5, 4, 3, 5 and 1 solos, shares 0.117–0.348) from 3 solos, share 0.272, cover
  0.467, inside 0.424 to 4, 0.320, 0.631, 0.473, its fourth at 204.0–225.3 s; s06 (its humans 3, 0, 1 and 1, shares
  0–0.551) from 3, 0.324, 0.579, 0.683 to 4, 0.380, 0.612, 0.618, its fourth at 165.1–197.2 s. The branch's check
  (`place_solos` on all 23 kept charts at 3 and at 4): at 3 it gives every kept chart's own solos, and at 4 only those
  two songs change, nothing else moving. A person's names are held to the count too.
- **Difficulties:** solos are written on every guitar difficulty. The reducer copies them down and keeps at least one note in each solo on every level (`reduce.py`) [code], so scan-chart's `emptySoloSection`, which it checks on every track, cannot fire.

- **Not chosen:** imported star power (autochart has none; STRUM's 8 phrases placed on the densest Expert windows come out empty on Easy); chartgen's 19 phrases.
- **Confidence:** low-medium: the rules now run on the test song (`starpower.py`), but nobody has played the result.
- **Would change it:** M2 counts and coverage against Encore references; the playtest; the owner choosing to omit fills (then `noDrumActivationLanes` needs a gate exemption). For solos: references with more human solos, outside allin1's training data; the friend saying whether the test song's third "solo" (317.8 s on) is one. For the star-power ceiling (M6-01): fast songs of other styles in the 20-song set (the two that set it are 200-BPM power metal), and slow songs: the halved shred song (M6-06) falls under the humans' (1.89 a minute against 2.33–3.23), since the rule counts beats (M5-99).

### 2.11 Difficulty reductions
Each level is built from the one above, so the tiers are nested by construction. `reduce.py` implements this [code]; it re-implements the ideas of Onyx and the RBN authoring guide (GPL; no code copied). autochart's own tiers are not used: they are not nested, and they triple its run time [here, 5070].

**Expert only by default** (`songcharter chart`; `pipeline.Options.levels` = `("expert",)`) [decision, on the friend's
feedback on v1: he plays Guitar on Expert, and the charts need only Expert unless he asks]. `--levels all`, or a list
that includes expert (`--levels expert,hard`), writes the others, each reduced from the level above as below; a list
without expert is refused (exit 2). assemble's `levels` defaults to all four. Star power, solos and fills are still
placed on Expert; song.ini keeps every `diff_*` rating, and the CLI summary labels its counts by the levels written
(`guitar: onsets E 868`). The clip at the audio's end (§2.13) runs before the reductions, so a lower level never ends
later than Expert.

**Guitar and bass,** in this order:
1. **Priority per onset:** +4 sustained, +2 on a measure line, +1 on the level grid (0.5 / 1 / 2 beats for Hard / Medium / Easy); then metric strength, then earlier [code]. v1's +8 inside star power is dropped: step 4 keeps star power non-empty instead [decision].
2. **Greedy keep with a time floor:** the minimum gap is the finest of the level's steps that lasts at least a floor at the song's tempo: Hard 1/16, 1/12, 1/8 or 1/4 note with 160 ms; Medium 1/8, 1/4 or 1/2 with 300 ms; Easy 1/4, 1/2 or 1/1 with 500 ms [code]. At 142 BPM this equals v1's "Standard" (0.5 / 1 / 2 beats); at 90 BPM Hard can keep 16ths, which step 9 force-strums. There is no "Dense" preset (§9 Q8).
3. **Hard thinning by subdivision** (critique E3). With 0.5-beat padding, v1's rule kept 97–100 % of Expert on Hard for 8th-note parts [here, critique `reduce_sim.py`]. So a ladder drops whole position classes, finest first (finer than 16ths; 16ths and 8th triplets; the measure's last 8th; the first half's last 8th; the other 8ths; then beats), and only "sandwiched" onsets, toward target shares of Expert onsets: Hard 0.78, Medium 0.50, Easy 0.30 (ceilings 0.80 / 0.58 / 0.36; floors 0.55 / 0.33 / 0.20) [code]. Bass has its own targets (Q19, decided): Hard 0.86, Medium 0.60, Easy 0.45 (ceilings 0.88 / 0.66 / 0.50; floors 0.62 / 0.40 / 0.25; Hard's limit 0.90 keeps it under the `hardNotThinned` error). On the four Harmonix references bass F1 goes Hard 0.872 → 0.891, Medium 0.840 → 0.898, Easy 0.779 → 0.821, guitar is unchanged; the test song's bass does not change, because each level's time floor binds before the ladder there (at 142 BPM Medium keeps at most quarters) [here, Q18/Q19 run]. Basis: Harmonix keeps about 94 % of on-beat notes, 79 % of off-beat 8ths and 31 % of 16ths on Hard [here, critique]; RBN drops every 4th 8th at ≥ 160 BPM [doc].
4. **Star-power and solo coverage:** if a phrase or solo has no note on this level, its strongest upper-level onset comes back and whatever crowds it goes.
5. **Re-limit lanes** (Medium GRYB, Easy GRY) by one contour-preserving Viterbi pass: each note stays near its Expert lane scaled onto the level's lanes, the direction of movement is kept, and fast jumps (Hard: more than 3 lanes within a beat; Medium and Easy: more than 2 within two beats) cost 2 per extra lane [code].
6. **Then simplify chords** against that lane set (critique G8: doing it the other way round can re-create a forbidden G+B):
   - Hard: 3-note → {lowest, highest}; G+O → G+B.
   - Medium: only GR, RY, YB, GY or RB.
   - Easy: lowest note only.
7. **Sustains:** keep the upper level's length, trimmed to end a gap before the next kept onset (Hard max(1/16 note, 85 ms), Medium 1/8, Easy 1/4 note). Drop sustains shorter than max(200 ms, 0.75 beat) on Hard, 1 beat on Medium, 1.25 beats on Easy and 2 beats on Easy bass (`reduce.py`: "the Harmonix p5 shortest sustains" [code; not re-checked]). `quantize.py`'s Easy floor (2 beats) is aligned to this (§2.0).
8. **Flags:** no taps below Expert; open notes become green below Expert.
9. **HOPOs below Expert** (`reduce.py` rule 5 [code]):
   - Medium and Easy strum everything: natural HOPOs are force-strummed with `N 5`.
   - On Hard a note stays a HOPO only when it is a natural HOPO on the Hard notes, Expert plays it as a HOPO or tap, and the Hard note before it is the Expert note before it (the same legato pair). Every other natural HOPO is force-strummed.
   - No HOPO is ever forced on (Harmonix Hard: 1.7 % HOPOs).
10. **Validate and repair:**
    - scan-chart's forbidden notes: Hard no G+O; Medium no orange and no G+B; Easy no blue or orange;
    - every lower onset is an onset one level up (±5 ms);
    - each level differs from the one above.

    scan-chart's `difficultyNotReduced` only compares whole-track hashes, so it misses a Hard that is nearly Expert [here, critique]. Ratio checks therefore apply (§2.14, C11; `reduce.check_reductions` [code]):
    - **a warning** (`hardNotThinned`; an error until 2026-12, §2.13, style notes): a 5-fret Hard (guitar or bass) at
      ≥ 0.90 of Expert's onsets (critique E3);
    - **warnings:** Hard outside 0.63–0.90, Medium outside 0.36–0.65, Easy outside 0.23–0.49.

    Harmonix averages 0.75 / 0.47 / 0.28. Human guitar ladders run Easy 0.23–0.49, Medium 0.36–0.52, Hard 0.63–1.0; a human Hard can equal Expert (All the Small Things, 680 / 680), and whether that part is 8th-dominated is unverified [here, guitar audit]. Human bass ladders average 0.889 / 0.609 / 0.453 [here, drums/bass audit], so the human bass Hard sits just under the 0.90 of `hardNotThinned`. An earlier draft's carve-out (fail only on 8th-dominated parts at ≥ 0.95) is dropped: no source supports it, and it was not checked against All the Small Things. Tuned in M2.

**Drums:**
1. **Collisions first** (§2.9).
2. **Snares:** padding 0.5 beat on Hard and Medium, 1 beat on Easy [code]. The human Medium of All the Small Things
   plays snare 8ths (24 pairs outside lanes) [here, review].
3. **Hand pads:** padding 0.5 beat on Hard; on Medium, a hit with the hi-hat or ride keeps 1 beat at ≥ 140 BPM;
   outside activation lanes so does a hit with a tom or crash (the right hand on a tom: All the Small Things'
   choruses). On Easy at ≤ 120 BPM, a hit of only hi-hat or ride may sit 0.5 beat from another hand hit; snares stay 1
   beat apart (Harmonix Easy keeps the off-beat ride at those tempos). RBN forbids right-hand 8ths on Medium at
   ≥ 140 BPM, and the test song is at 142 (critique G7).
   - The 120 BPM boundary (half a beat is then at least 250 ms) is judged on the local tempo of both hits [code]. The
     human Easy tiers of Lucretia and Creep have 77–79 % of their hand gaps under 1 beat. The finding's own fix
     scored higher (F1 0.818) but halved Easy snare spacing, against step 2 [here, review].
   - Crashes count as right-hand hits along with toms: a toms-only version scored All the Small Things' Medium 0.911,
     against 0.932. The hi-hat and ride rule holds inside lanes too [here, review].
4. **Kit:**
   - collapse double cymbals to one; crashes go on green on Hard and below;
   - collapse two toms to one on Medium and below;
   - no kicks inside fills below Expert.
5. **Kicks:** padding 1/2 beat on Hard (8th-note kicks, as all four Harmonix test Hards have; Q18, decided), 2 beats otherwise. On the four Harmonix references drums Hard F1 goes 0.918 → 0.944. On the test song Hard gains 6 kicks, and the ladder then also takes the measure's last 8th (96 hi-hats and 11 rides): drums Hard 0.893 → 0.81 of Expert, the Harmonix range [here, Q18/Q19 run]. On Medium a kick stays only with zero or one hand gem.
6. **Hard:** no 3-limb hits, no 2x kick.
7. **Easy:**
   - never a kick paired with a pad;
   - each section is kick/snare (quiet sections) or hands-only (loud sections, judged by the song's median RMS);
   - Easy must contain cymbals.
8. **Star power coverage and `S 64` lanes per difficulty** (§2.10).
9. **Targets:** `reduce.py`'s ladder aims at Hard 0.85, Medium 0.61, Easy 0.50 of Expert hits (ceilings 0.87 / 0.70 / 0.55) and warns outside Hard 0.62–0.98, Medium 0.39–0.85, Easy 0.30–0.71 (Harmonix p10–p90) [code]. Harmonix: Expert kicks kept 58 / 33 / 12 %; note groups 0.81 / 0.61 / 0.50 of Expert [here]. Human drum ladders: Hard 0.853, Medium 0.648, Easy 0.534 [here, drums/bass audit].

- **Evidence:**
  - autochart's separate tier generations score F1 0.86 / 0.81 / 0.79 on the 4 Harmonix songs, which may be in its training data [here, 5070];
  - STRUM's two stacked reduction passes leave Easy at 0.003–0.077 of Expert [here].
- **Confidence:** medium. Nesting and validity are certain; how human the result feels is unmeasured.
- **Would change it:** our tiers' F1 more than 0.05 below autochart's on the 4 Harmonix songs over several takes (then try model-generated tiers filtered for nesting); the owner asking for a denser option (§9 Q8).

### 2.12 Difficulty rating (`diff_*`, 0–6)
- **Guitar** (10-fold CV MAE 0.77, 86 % within ±1 on Harmonix [here]):
  `−2.49 + 0.278·avgNPS + 0.105·maxNPS1s + 0.268·maxNPS10s + 2.04·move + 2.01·hopo + 0.73·chord`
- **Bass:** `−0.79 + 0.343·avgNPS + 0.306·maxNPS1s`
- **Drums:** `−0.63 + 0.325·avgNPS + 0.178·maxNPS1s` (81–83 % within ±1 [here]). The value goes to both `diff_drums` and `diff_drums_real`.
- **Rules:**
  - Round and clip to 0–6. Write values only for charted parts (`ini.py` does this [code]).
  - `diff_band` is the rounded mean of the charted parts (our own heuristic). `ini.py` has no band key today [code]: add a band rating to `write_ini` and pass it through `build_song_folder` (§5.6). Until then `diff_band` is not written.
  - Goal 1: check by hand; expect about 3 for guitar. Goal 2: show the values as editable suggestions.
- **Confidence:** low-medium (r = 0.45 on customs). **Would change it:** systematic bias against Encore references.

### 2.13 Output and validation
- **Writers:** the existing `chart.write_chart`, `ini.write_ini` and `package.build_song_folder` [code].
  - Resolution 192; ` = ` with single spaces; sections in the order [Song], [SyncTrack], [Events], then the tracks; ticks ascending.
  - `Offset = 0`, `MusicStream = "song.ogg"`, quoted global events, no `end` event.
- **Audio** (M8-12, on by default; the owner: "make the muting default, but optional"): Clone Hero's multitrack, as
  official songs ship it, so the game mutes a part's own sound on a missed note. `guitar.ogg`, `bass.ogg` and
  `drums.ogg` from the stems of the parts charted (a part not charted gets no file and stays in `song.ogg`), and
  `song.ogg` the decode less those stems: the separation's residual, the vocals, piano and "other" stay there, so the
  files played together sum to the one-file `song.ogg` within the encoder's noise and a player who misses nothing
  hears what he heard before. Each file has the same lead-in pad, length, rate and Vorbis quality
  (`package.build_song_folder`'s `split`; assemble's `split_audio`). `--one-audio` (the page's "One audio file: the
  music does not drop out on a miss") writes the one `song.ogg` instead. A muted part's bleed stays audible in
  `song.ogg` (htdemucs_6s leaves some guitar in "other"); whether that is acceptable is the release gate's play test.
  - Every `.ogg` is written with ffmpeg's bitexact flags: the Ogg stream serial was random, so `song.ogg` differed
    run to run in its serial only (the GPU smoke test's finding); now byte-identical [code; tested].
  - Everything that reads the song's audio reads the folder's files summed (`audio.song_audio_files`, the names
    Clone Hero reads, preview and crowd aside): Listen and its cache key, the preview's end of audio, eval/scorer
    (which already summed them), and scan-chart (which reads each name as a stem).
  - **On creep** (4:00, the golden set's kept folder, CPU) [here, M8-12]: the four files are Vorbis at 44.1 kHz, each
    10,695,286 samples (the input's 10,584,012 and the pad's 111,274), 4.1 to 6.2 MB each (20.6 MB against the one
    file's 6.1 MB). Summed, they are 21.9 dB below the mix against the padded decode, where the one file is 21.0 dB
    below it: the same encoder noise (Vorbis keeps what is heard, not the waveform); the four against the one file,
    two lossy encodes apart, 19.3 dB. song.ogg alone, the rest, is 5.7 dB under the one file. The sum's sync: 0.00
    samples, lowest correlation 0.997; scan-chart reads the folder playable, with no audio issue. Two runs are
    byte-identical (every .ogg, the chart, the six stems). assemble takes 35 s instead of 17 s (three more encodes
    and the four decodes back); the stems stage 4.3 s, 188 MB of FLAC, each of the input's length; the six stems
    summed are 22.1 dB below the decode (htdemucs_6s's residual, which stays in song.ogg).
- **Gate,** in this order, on the final folder including `song.ogg` (scan-chart reports `playable=false` when there is no audio [here]):
  1. `verify_sync` < 1 sample: of `song.ogg`, or of the split files' decodes summed against the padded decode, the same
     rule (the only check on a split folder's song.ogg), and each split file against its own samples: its length;
     every loud window (within 30 dB of the loudest measured) correlating 0.9 or better at no lag, which a shift past
     the ±100 ms lag search fails (M8-12's review: 120 to 500 ms late passed before); and no lag of a sample or more
     correlating 0.9 or better and 0.05 better than no lag (a steady tone correlates as well a period away, which is
     no shift: a stand-in's sine once read as 4410 samples off). On the seven golden songs' stems every split file's
     windows correlate 0.992 or better at no lag [here, M8-12's review]. The audio files follow scan-chart's rule
     (`audio_file_issues`): each a name Clone Hero reads, none twice, one of them the song's music; one file only was
     the rule before M8-12. guitar.ogg, bass.ogg and drums.ogg are a build's own (replaced, not refused) only where
     its report.json's `audio_files` lists them, as a background is (M5-12): someone else's multitrack folder given
     as the output is refused.
  2. scan-chart 8.0.3 (`node tools/scan-chart/scan.cjs <folder> --notes`): playable, and 0 issues except `noAlbumArt`
     and the style notes (below).
  3. Self-check: scan-chart's parsed notes match what we wrote (count, ms ±1, HOPO/tap/cymbal flags).
  4. Encore rules: sustains ≥ 200 ms; sustain gaps ≥ 60 ms (target 85 ms); first note ≥ 2 s (`min_lead = 2.5 s` covers this and scan-chart's leading-silence check).
- **Checked per track and difficulty:** `emptyStarPower`, `emptySoloSection`, and `noDrumActivationLanes` on every drum difficulty.
- **As built** (`assemble.verify_folder`) [code]:
  - scan-chart 8.0.3 runs whenever node and `tools/scan-chart`'s `node_modules` are found. Every chart issue it
    reports is an error but the style notes. Where it reports the same (track, kind) as our own checks, ours is
    dropped; our stricter Encore issues stay. The self-check runs on scan-chart's parse and on our read-back.
  - **Style notes only warn** (`reduce.STYLE_NOTES`, one table for `check_reductions`, `check_phrases`, `scan_rules` and
    `scan_chart_issues`): `isDefaultBPM`, `noStarPower`, `noDrumActivationLanes`, `difficultyNotReduced`, `ladder` and
    `hardNotThinned`. They break nothing in the game, and as errors they cost the person the whole song: one at a steady
    120 BPM, one whose guitar holds a chord a measure, one with a sparse part and a lower level ticked [here, the audit
    of v0.5.0, made-up songs through scan-chart]. A kind the table does not name stays an error, so one a new
    scan-chart adds refuses the chart until it is looked at. A level whose notes cannot be thinned further is written
    as it is, equal to the one above. One whose rules leave no note at all (three off-beat kicks on Medium and Easy) is
    not in notes.chart: the song passes, and a line in report.json's `warnings` names the part and the level. The
    summary repeats it, on the command line and on the page's Done screen under "What the build reported". Star power
    falls back to measures with one onset on a guitar or bass part that would get no phrase and is long enough for
    `noStarPower` (`place_star_power`); every other part's phrases are as before.
    `golden diff` and `stress.py compare` flag a kind of issue the old run's gate did not find, warnings included, so a
    developer still sees them.
  - Without node or `node_modules`, the gate warns `scanChartNotRun` and the Python re-implementation of scan-chart's
    rules (`scan_rules`) decides. `verify_folder(scan_chart=True)` makes that an error, but the CLI has no flag for
    it. §4.3 ships a pinned Node 22, so the friend's install runs the real scan-chart.
  - The build is written into a staging folder and gated there. A passing build replaces the output folder. A failing
    one goes to `<output>.failed`, and `<output>` keeps the last good build; Clone Hero can still list a `.failed`
    folder inside its Songs folder. A build that raises writes nothing.
  - An output folder that holds anything the tool does not write is refused (exit 2) rather than cleaned, so an
    `--out` that points at Clone Hero's Songs folder is safe. Dotfiles, `Thumbs.db` and `desktop.ini` are tolerated.
  - **The chart that was there is kept** (`--keep-earlier DIR`, which only the page's charts pass, with
    `<home>/replaced`) [code: `assemble.as_built`, `_swap`; tests/test_keep_earlier.py]: nothing a person put or
    changed in a chart's folder is destroyed by charting the song again, by a cancel, or by a later good chart.
    report.json's `files` has the SHA-256 of every other file of the folder as built, and `as_built` compares: True
    (every file there and unchanged, nothing else but `Thumbs.db` and `desktop.ini`; a dotfile counts, as it can be a
    hidden note or an editor's swap file), False (one changed, added or removed) or None (no record: an older version's
    chart). The new build replaces the earlier folder in place only when that is True and every file of it is the same
    as the new build's (the audio is byte-identical too, `audio.py`); else, as with a cover given for the earlier chart
    alone, the whole folder moves to `DIR/<yyyyMMdd-HHmmss>/<its name>` when the new build takes its place, never
    before. So a new cover, an edited song.ini and another song.ogg are kept as edited notes are, and an older version's
    chart is moved, not overwritten. It is two renames; when DIR is on another file system, the old folder is copied
    there first and deleted last, once the copy is the same: what was saved after its file was copied is copied again. A
    swap that fails leaves the old chart where it was, and the chart stops with an error (exit 2). The next good build
    deletes a `.failed` one only when `as_built` is True; None moves it to DIR too, so the list does not show an older
    version's failed chart for ever, and False leaves it where it is. An edit of report.json itself is not seen. Nothing
    prunes `replaced/`. Without the option, a folder with files of the person's own is refused as above.
  - song.ini needs album, genre and year (charter defaults to "songcharter"); the config's numbers must be JSON
    numbers.
  - **The end of the audio.** `noteAfterAudio` is our own rule, not scan-chart's. scan-chart 8.0.3 measures no audio:
    its `scanAudio` (`node_modules/scan-chart/src/audio/audio-scanner.ts:8-29`) returns `audioLength: null` (lines
    14 and 28) with the fingerprint code commented out (17–26), and `noteAfterAudio` appears nowhere in its `src` or
    `dist` [code, read in `tools/scan-chart`]. The rule is `scan_rules`'s (`songcharter/assemble.py:736-739`): it fails
    a track whose last onset or sustain end, read back from notes.chart, lies after song.ogg's length, the decode's
    samples plus the lead-in pad over 44.1 kHz (song.ogg's intended length; its decode-back length differed by 0
    samples in every report checked). It runs whether or not scan-chart does.
  - **The clip** (`clip_to_audio`, `songcharter/assemble.py:609`, called on every part at line 1347 after quantizing
    and trimming): with a margin of 1 ms (`CLIP_MARGIN_S` = `SELF_CHECK_S`: the self-check already fails a read-back
    time more than 1 ms from ours, so a note ending 1 ms early by our map cannot trip the rule), a note starting in
    the last 1 ms or later is dropped, a sustain running later ends on the last tick before that point, and one left
    under its level's shortest sustain (the quantizer's `sustain_kept`) becomes a plain note. Every taken level is
    clipped; the lower levels are reduced from the clipped Expert, and phrases are placed after the clip (star-power,
    solo and fill spans are not clipped: neither scan-chart nor our rule checks them). The counts per part and level
    are in report.json (`parts.<name>.clipped`) and the CLI summary's part line.
  - **Before and after** [here, pipeline-defaults runs]: the 35-s excerpt that failed M3's smoke run, rebuilt by
    `songcharter assemble` from its config with real scan-chart, exited 1 with four `noteAfterAudio` errors (guitar on
    every level: "a note at 42.146 s, after song.ogg ends (37.775 s)", autochart's sustain 4.4 s past the end) while
    scan-chart found it playable with 0 chart issues; after the clip it exits 0, 1 Expert guitar sustain clipped,
    every guitar level ending 1.34 ms before song.ogg. A new 35-s cut of Take Me Out (197–232 s) inside a long
    sustain: 1 Expert sustain clipped, the guitar ending 1.78 ms before song.ogg, gate OK. Three takes-experiment
    builds of Creep had failed the same way (seed 303's last chord) [here, takes experiment].
- **Names** (M5-06) [code]:
  - **Title and artist:** the caller's values (`--title`, `--artist`, the page's fields), else the file's tags
    (`title`; `artist`, `album_artist`, `albumartist`), else, when no tag gives the artist, the file's name when it
    reads `[<track number><sep>]<artist><sep><title>` (`pipeline.from_file_name`). `<sep>` is a hyphen, en dash or
    em dash with a space on each side; the track number is one to three digits followed by a dot, a space or a
    separator. The artist is the part before the first separator and the title the part after the last, so
    "01 - Artist - Album - Title" gives "Artist" and "Title"; a number before the only separator is the artist
    ("311 - Amber"), and a part blank after trimming does not count: "- Title" (a separator first) gives the title
    alone. Their origin is "file name" in pipeline.json's
    `metadata_from` and in `/api/upload`'s `origin`, so the page prefills them, editable before the chart. A stem
    with no separator, or a file with an artist tag, keeps the old rule: the stem is the title. [Seen by the owner in
    M4-08 part A: an MP3 with no artist tag charted as "Unknown", although its name read "Artist - Title".]
  - **Misreadings left to the page's fields:** a band whose name starts with a number and a space ("3 Doors Down -
    Kryptonite") loses the number as a track number, and "01 - Title" gives the artist "01".
  - **Placeholders:** the album is "<the song's name> - (Single)" when no tag or caller gives one, the name as
    resolved above [conventions: Encore's song.ini rule for a single, `docs/reports/charting-conventions.md`
    section 8; the owner's decision, 2026-11-05]. Genre and year stay "Unknown", which no convention improves on.
    The page shows each placeholder in its empty field.
  - **Folder names** (`cache.safe_name`): safe for Windows and at most a limit in UTF-16 units. A cut inside a word
    goes back to the last space before it when that leaves at least the limit less 12 units (`WORD_BACK`), else it
    cuts the word; trailing spaces and dots go. There are two limits:
    - the work folder's 40 (`cache.NAME_MAX`), for autochart's deep cache paths under Windows' 259 characters
      (cache.py's docstring); a work folder v0.1 named with its cut inside a word is found by its key (§2, Work
      folder);
    - the library folder's 80 (`ui/jobs.LIBRARY_NAME_MAX`), "<artist> - <title>": the name in Clone Hero's Songs
      folder and on the Done screen, and the preview's title. Installed, its deepest Windows path is clonehero.py's
      copy, `C:\Users\<profile>\Documents\Clone Hero\Songs\.<name>.songcharter-<8 hex>.tmp\background.jpg`: 178
      characters with a 20-character profile.
- **Songs refused** (M5-06) [code]: after the decode and before the separation, a song under 10 s (`MIN_SONG_S`)
  or whose peak is under -60 dBFS (`MIN_PEAK_DBFS`) is an InputError naming its length or the silence (exit 2).
  A 1-s, 4-s or silent song had exited 3 when the librosa sections fallback raised (librosa's `ParameterError`)
  [here: the fallback charts a 10-s tone, a 10-s tone or noise at -59 dBFS, and 12-s songs that are mostly silence].
  Left open: a file silent but for a click above -60 dBFS passes the peak test and still makes the fallback raise.
- **Sustain floor:** max(200 ms, 0.75 beat) on Expert and Hard (§2.7).
- **song.ini for Goal 1:** name "Beast Monster Thing (Love Isn't Love Enough)", artist "Car Seat Headrest" (§6). `README.md` still names the artist as "Beast Monster Thing" and must be fixed [code].
- **Evidence:** 27–31 % of autochart's test-song sustains end less than 40 ms before the next note [here]. How Clone Hero itself treats `badSustainGap` is unverified.
  The v1 chart of the test song passes the gate, and scan-chart 8.0.1 finds it playable with 0 chart issues (§5, M1a).
- **Confidence:** high. **Would change it:** a playtest in Clone Hero or YARG showing that the gate rejects something harmless or misses a real problem.

### 2.14 Contradictions and conflicts resolved

**Kept from v1:**

| topic | resolution |
|---|---|
| test-song first beat | ≈ 0.047–0.050 s (onset fit 0.0468 s at 142.0009 BPM). The 0.075 s figure came from the 1105-sample-late 6s stems. Nothing is hard-coded. |
| test-song tempo | 142.00 BPM. Songsterr's 72 is half-time notation; librosa's 143.6 is a coarse estimate. |
| Encore reachability | reachable |
| leading silence | `min_lead = 2.5 s` satisfies scan-chart (1000 ms in code, 2000 ms in its message) and Encore (2000 ms) |
| orange on Medium, blue on Easy | follow scan-chart, i.e. Clone Hero |
| Beat This phase bias | −35 to −40 ms came from crude decoding; the timing pipeline gives −10 to +3 ms |
| reference timing | calibrate each reference's offset before scoring (Kimochi Warui is about 22–25 ms late) |
| song version | our file is the streaming master (container 412.395 s; Spotify 412,394 ms; gapless decode 412.363 s), not the 2014 Bandcamp version |

**Resolved in this version** (the basis of each resolution is tagged):

| # | topic | positions | resolution |
|---|---|---|---|
| C1 | guitar engine route | v1: own driver, 3 takes, gates. Comparison: autochart's engine behind a process boundary (B), or build on autochart (D); for Goal 1, the autochart app plus Moonscraper (A′). | Goal 1 imports autochart's output (no code) and re-times it [decision; §1 gives the reasons for reversing A′]. Goal 2 builds the driver behind `TimedSong` and benchmarks it against autochart's engine over ≥ 3 seeds (comparison §7.2b). B1 vs B2 vs D is the owner's call (comparison §7.1; §9 Q3). |
| C2 | Fretformer run time | v1: "a few minutes on a 4070", 1–3 min of decoding. Critique: 2–3.5 min per take on CPU; 3 takes 5–10 min. | The critique is confirmed by the 5070 log (3531 tokens in 189.3 s; 228.8 s for the job; GPU barely helps) [here, 5070]. Default to 1 take; restated targets per route (§1, M4). |
| C3 | drum engine | v1: ADTOF fusion (lane F 0.844 on excerpts). Comparison: STRUM. ADTOF test: ADTOF better on pad-blind onsets (0.967 vs 0.897) and kicks (0.986 vs 0.938, 5-song means), STRUM better on lanes (0.687 vs 0.585). | Goal 1: STRUM lanes, re-timed (ADTOF test conclusion). Goal 2: ADTOF plus a new lane mapper that must meet the drum-lane rule of §3.2 [decision: the ADTOF test calls ADTOF a candidate]. The onset and kick advantage compares unquantized ADTOF with late, snapped STRUM; re-score both after the quantizer [inference]. STRUM is never shipped in Goal 2 (practicality audit). |
| C4 | "adding ADTOF kicks hurt" | STRUM plus ADTOF kicks lowered Take Me Out kick F1 from 0.982 to 0.892, yet ADTOF's own kick F1 is 0.986 (5-song mean; 0.981 on Take Me Out). | The fused Take Me Out chart has 65 kick pairs 30–40 ms apart; All the Small Things has 26 pairs within 40 ms; Kimochi Warui, a constant-tempo song, has 0 [here, counted from the ADTOF test's fused charts]. The fusion matched kicks with a 30 ms tolerance (`fuse.py`) against STRUM's grid-snapped times on drifting songs, so the drop is plausibly duplicates, not wrong ADTOF kicks [inference]. Re-test with de-duplication per grid slot before deciding. |
| C5 | bass | v1: rules (onset F 0.863). Comparison: STRUM as a baseline only. Critique: 0.863 is oracle-grid, same songs. | Goal 1: STRUM onsets + pYIN re-lane (comparison §7.4). Goal 2: our rules; STRUM is scored as a benchmark only and never shipped (practicality audit). |
| C6 | tempo source | v1: Beat This + post-processing. `beatgrid`: drum-onset refinement with Beat This as an optional `start=`. | Both: Beat This proposes, drum onsets refine (Goal 2) (comparison §7.2). Goal 1 needs only `beatgrid`. |
| C7 | click vs free | v1: click if p95 drift ≤ 30 ms. `beatgrid`: free at ≥ 60 % evidence. Critique: p95 hides rubato. | Free at ≥ 60 % evidence; otherwise click after the max and longest-run checks (critique G4; `beatgrid`). On Goal 2's `start=` path these tests need code (§2.3). The rigid line's p95 against the drum beats (47.9 ms) is above the human maps' (31.9–33.4 ms) [here, guitar audit]. |
| C8 | phase offset | v1: no constant offset. Comparison: 14–18 ms. `beatgrid`: −22 ms. ADTOF: −1.5 to −6.8 ms against humans. | The offset belongs to the detector, and the numbers agree (guitar audit; `beatgrid` docstring). Keep −22 ms with `beatgrid`'s envelope, for drum stems only. Cross-check: median(beat − nearest ADTOF kick or snare) within +1.5 to +6.8 ms ± 5 ms (§5.6, task 2). Tonight `beatgrid` sat −3.0 to +3.0 ms from the human beats on three references, two of them in-sample [here, beatgrid run]. |
| C9 | Demucs weight licence | Demucs README: "not clear", "likely" CC BY-NC. autochart's notices: MIT. | The most restrictive reading: non-commercial (comparison §7.3). |
| C10 | HOPO and forced flags | v1: natural HOPOs only. Critique: keep the model's flags. `timed.py` carries the source's intent. | Keep the intent (critique G1), except where the source's tempo level was wrong (§2.6) [inference; 11 of autochart's 28 Expert flips fall in its half-tempo stretches, here, quantizer check]. Not in `quantize.py` yet. |
| C11 | Hard reduction | Critique: Hard ≥ 0.9 of Expert is an M1 failure. Guitar audit: a human Hard can equal Expert. An earlier draft: fail only on 8th-dominated parts at ≥ 0.95 (no traceable source). | Thin by subdivision (critique E3; `reduce.py`'s ladder). Error at Hard ≥ 0.90 of Expert onsets on every 5-fret part (critique E3; `reduce.py`; a warning since 2026-12, §2.13); warn outside 0.63–0.90; tune in M2. The check is on our reducer's output; the human 680 / 680 Hard shows that a human-like chart could still trip it. |
| C12 | sustain floor | v1: 0.5 beat. Critique: 0.75 beat. | max(200 ms, 0.75 beat) on Expert and Hard (critique E9). |
| C13 | quality claims | v1: drums "good" at 0.844; Engine A κ 0.465. Critique: 0.813 held-out; Engine A unmeasured. | The critique's view. Keep the metrics apart: v1's pro-lane F (0.844 on excerpts, 0.813 held-out) is not `score.py`'s exact lane agreement (the whole pad set must match; cymbal flags ignored), on which ADTOF with `drummap2` gets 0.585 and STRUM 0.687 on whole songs [here, ADTOF test]. Engine A stays unmeasured until M2. |
| C14 | stem-lag gate, pYIN time, determinism, FLAC cache, ffmpeg PATH | v1 vs critique | The critique's position on all five (E6, E10, G6, E12). The ADTOF test's lag-0 stems pass the new gate. Determinism also needs Demucs's random shift seeded (§2). |
| C15 | lower tiers | Comparison: autochart's tiers are the most human-like measured. v1: our reducer. | Ours (nested by construction; `reduce.py`); compare in M2 (comparison §7.2). |
| C16 | milestone order | v1: CLI → harness → UI → Windows → quality. Comparison: Windows spike → evidence → pipeline → … | §5: Goal 1 for the friend's instrument(s) plus the Windows spike first, then evidence, then the pipeline (comparison §7.4–7.5). |
| C17 | artist and title | README vs v1 | Car Seat Headrest, "Beast Monster Thing (Love Isn't Love Enough)"; fix the README (comparison §8). |

### 2.15 Lyrics (optional; M4-10)

The friend wants Clone Hero's on-screen lyrics. He pastes the lyrics into a text file; songcharter times them
(`songcharter chart SONG --lyrics FILE`, `Options.lyrics`). It aligns the text it is given and never transcribes,
and nothing ever looks lyrics up. The text goes into notes.chart and nowhere else: pipeline.json, report.json and
the aligner's cache count the words and never hold one, and a failure records its type, never its message [code].

**What Clone Hero reads.** Global events in the .chart's [Events]: `phrase_start`, `lyric <syllable>`,
`phrase_end`, with Rock Band's markup (a trailing `-` joins the next syllable, `=` joins it and shows a hyphen, `+ #
^ * % $ / § < >` are slides, talkies, range shifts, hidden syllables or rich text) (GuitarGame_ChartFormats, .chart
"Lyrics"). scan-chart 8.0.3 parses no lyric event: it only reports `hasLyrics`, true when [Events] holds a `"lyric `
event, which `tools/scan-chart/scan.cjs` now prints and the gate requires [code].

**The aligner, chosen by measurement** [here, M4-10 Phase A]. The six references all have human-timed lyrics: 273,
338, 280, 241, 199 and 241 lyric events in 41, 32, 42, 31, 18 and 37 phrases (Kimochi Warui, Drunk Drivers, Take Me
Out, All the Small Things, Lucretia, Creep), 1,277 words. The reference folders have them stripped; a script re-read
them from the Chorus Encore packages in memory (each stripped package chart matched its reference byte for byte),
timings only. Each aligner got each song's words and the seeded htdemucs_6s vocal stem (the pipeline's), and each
word's aligned start was compared with its first syllable's lyric event after the chart's delay. All are CTC
forced alignment over the whole song at once, 30 s windows with 2 s of context; the star is a wildcard class of
log-probability 0.

| aligner (weights) | within 50 / 100 / 250 ms | median error | phrase starts > 500 ms off (of 201) | full mix: within 250 ms | CPU time / audio | weights | licence (code / weights) | install |
|---|---|---|---|---|---|---|---|---|
| torchaudio, English 960 h large, star before every line | 0.453 / 0.704 / **0.915** | 58 ms | 8 | 0.429 | 0.53 | 1.26 GB | BSD-2 / MIT (fairseq) | torchaudio 2.11.1 (1.8 MB wheel), no compiler |
| the same, no star (the WhisperX method, one segment) | 0.446 / 0.696 / 0.904 | 58 ms | 9 | 0.334 | 0.53 | 1.26 GB | BSD-2 / MIT | same |
| torchaudio, English 960 h base, star before every word | 0.484 / 0.673 / 0.869 | 53 ms | 14 | 0.249 | 0.15 | 378 MB | BSD-2 / MIT | same |
| torchaudio, English 960 h base, no star (WhisperX's own English model) | 0.476 / 0.674 / 0.868 | 55 ms | 13 | 0.223 | 0.15 | 378 MB | BSD-2 / MIT | same |
| torchaudio, multilingual forced-alignment bundle, star before every line | 0.413 / 0.690 / 0.854 | 62 ms | 22 | **0.753** | 0.39 | 1.26 GB | BSD-2 / CC BY-NC 4.0 | same |
| the same, star before every word / none | 0.393 / 0.666 / 0.824; 0.404 / 0.668 / 0.825 | 64; 63 ms | 34; 29 | 0.673; 0.649 | 0.39 | 1.26 GB | BSD-2 / CC BY-NC 4.0 | same |
| ctc-forced-aligner 1.0.2 (its ONNX conversion of the multilingual weights, its own pipeline) | 0.377 / 0.639 / 0.812 | 66 ms | 35 | 0.670 | 0.41 | 1.26 GB | DOSL-1.0 (attribution clause) / CC BY-NC 4.0; unidecode GPL | sdist only: builds a C++ extension (a compiler), onnxruntime, librosa, unidecode |

CPU time is the network's, on 2 threads of this 4-core container while two other builds ran (load 5–8), so it
overstates a quiet PC; the alignment itself takes under a second a song. WhisperX itself pins torch 2.8 and cannot
join our lanes; its method is the rows marked so. The English large bundle with a star before every line is the
most accurate: +0.061 within 250 ms over the multilingual bundle (95 % word bootstrap 0.042 to 0.081), +0.046 over
the base one (0.031 to 0.063), though per song the gain is uneven (+0.21 and +0.13 on two songs, −0.03 to +0.03 on
the rest). The separation buys most for the English bundles: on the full mix they collapse (median errors of 0.5 to
12 s: whole stretches aligned to the wrong place), while the multilingual one degrades to 0.753.

**Robustness** [here, M4-10 Phase A probes on the stems; within 250 ms, words more than 1 s off, the worst error]:

| probe | English large, line stars | English base, word stars | multilingual, line stars |
|---|---|---|---|
| as charted | **0.915**, 19, 5.2 s | 0.869, 64, 27.5 s | 0.854, 112, 26.6 s |
| 60 s of silence inserted between two phrases mid-song | **0.898**, 54, 67.3 s | 0.861, 62, 90.1 s | 0.850, 116, 26.6 s |
| a sung repeat missing from the text (4 songs have one: 65 words left out) | **0.916**, 27, 6.5 s | 0.877, 54, 27.5 s | 0.866, 88, 26.6 s |
| the song's first two phrases again in the text where they are not sung | **0.872**, 65, 25.0 s | 0.842, 91, 27.5 s | 0.802, 174, 26.6 s |
| every 7th word in a script no aligner spells (scored on the rest) | 0.837, 70, 18.1 s | **0.847**, 73, 27.5 s | 0.824, 121, 26.6 s |

None crashed or collapsed on any probe; the large English bundle stays ahead on all but the last, where the three are within 0.023. Its worst probe error, 67 s, is a handful of Creep's words pulled across the inserted silence (12 of its 167 words over 1 s, against 5).

**Choice:** torchaudio's English 960 h large bundle with a star before every line (`engines/lyrics.py`, method
"english"): the best pooled accuracy, the most robust on four of the five probes, and MIT weights. Its install is the other torchaudio candidates'
(torchaudio alone, a 1.8 MB wheel that allin1's Python already carries); its weights are 1.26 GB, where the base
bundle's are 378 MB for 0.046 less within 250 ms. Its limits: it spells English letters only (accents are dropped, numerals spelled
out, other scripts not romanized: such a word is spread between its neighbours, and a text with no letter it spells
at all, a song pasted in its own script, gets no lyrics and a warning saying so, as no syllable has a time to spread
the others from), and a vocal stem as poor as a full
mix makes it collapse. The confidence shows that: each word's mean character probability on the path. A word under
0.05 (a weak word) is off by more than 250 ms in 0.19 of cases, the others in 0.08, and a song with more than 0.108
of its words weak is warned about (the warning, calibrated, below: M4-10's rule, a median under 0.25, fired on a
fast song that timed well).

**On the chart** (`lyrics.place`): each syllable start is snapped onto our grid as the notes are (SnapGrid over the
syllables' own ticks; on a doubled grid one slot level coarser, its 8ths and their triplets: below; the bass there
gets its 8ths only, §2.6);
phrases are the lines, also split where the next syllable starts more than 3.0 s after the
last (the six references' 1,076 gaps between word starts inside a phrase: p99 2.0 s, the longest 3.02 s, 1 over
3.0 s; a third of the gaps between their phrases are longer); phrase_start goes 0.151 s before the first syllable and
phrase_end 0.701 s after the last one starts (their medians), snapped, never overlapping. With no lyrics, [Events]
is written exactly as before.

**End to end** [here, M4-10]: the engine on each reference's stem, then `lyrics.place` on the golden build's own
tempo map. The engine's own word starts: 0.457 / 0.703 / **0.917** within 50 / 100 / 250 ms, median 58 ms, 8
phrase starts over 500 ms off (Phase A's 0.915, so the engine, with torchaudio's resampler, reproduces it). On the
chart, snapped to the grid: 0.505 / 0.612 / **0.901**, median 48 ms (the human Harmonix lyrics sit on the grid, so
snapping helps within 50 ms, and costs on Kimochi Warui, whose words the aligner already puts 74 ms after the
human ones). One phrase was split at a rest (Drunk Drivers). The network took 105 to 134 s a song on 2 threads of
the busy CPU (load 5–6), the alignment 0.1 s, the weights' load and hash check 9 s.

**On the power-metal stress song** [here, M5-09: `eval/stress.py lyrics troop --run` on the stress baseline's kept
folder, the package's audio; the words from its human chart's lyric events, read in memory]: 320 of 320 words
paired by index; median error 7.0 ms (signed +0.1); 0.681 / 0.756 / **0.953** within 50 / 100 / 250 ms; 8 of 51
phrase starts over 500 ms off; the gate OK; the median confidence 0.18, so the pipeline warned that the alignment
is unsure, which the timings do not bear out (M5-04 replaced that rule: below). Its counterpart, the owner's 2026-11-05 run on his own file with a
pasted text (PROGRESS, M5-04): 0.68 / 0.77 / 0.96, median 9 ms, no phrase start over 500 ms, the same warning
(median 0.214). 207 s on 2 threads, the weights' first download (1.26 GB) included.

**The warning, calibrated** [here, M5-04: each song's words from its package's lyric events, read in memory, aligned
by the engine to its seeded vocal stem and to its full mix, 14 runs; numbers only]. A run timed well when at least
0.85 of its words start within 250 ms of the human chart's, badly under 0.60; the timing decides, not the audio.
Every stem timed well and every full mix but one collapsed (Drunk Drivers' mix, 0.752, is between and left out of the
choice). The candidates are what `align` has: the median word score (M4-10's rule, under 0.25), its 10th percentile
and the share of weak words (under 0.05); the share of words longer than 2 s; the share of word starts where the
audio `align` is given stays more than 30 dB under its P95 over [-0.05, +0.20] s (assemble's silent-onset test); the
share of lines spanning more than 3x the song's median line.

| run | timing | within 250 / 50 ms | median error | median score | 10th percentile | weak words | words over 2 s | starts in quiet | long lines |
|---|---|---|---|---|---|---|---|---|---|
| Kimochi Warui, stem | good | 0.908 / 0.249 | 98 ms | 0.882 | 0.105 | 0.066 | 0.004 | 0 | 0 |
| Kimochi Warui, full mix | bad | 0.198 / 0.044 | 2.4 s | 0.118 | 0.042 | 0.139 | 0 | 0 | 0.024 |
| Drunk Drivers, stem | good | 0.929 / 0.539 | 43 ms | 0.844 | 0.133 | 0.025 | 0 | 0 | 0 |
| Drunk Drivers, full mix | between | 0.752 / 0.433 | 62 ms | 0.180 | 0.048 | 0.113 | 0 | 0 | 0 |
| Take Me Out, stem | good | 0.875 / 0.571 | 39 ms | 0.827 | 0.144 | 0.039 | 0 | 0 | 0 |
| Take Me Out, full mix | bad | 0.355 / 0.156 | 718 ms | 0.099 | 0.042 | 0.160 | 0 | 0 | 0 |
| All the Small Things, stem | good | 0.912 / 0.473 | 55 ms | 0.634 | 0.252 | 0.024 | 0.005 | 0 | 0 |
| All the Small Things, full mix | bad | 0.561 / 0.229 | 200 ms | 0.123 | 0.038 | 0.161 | 0.005 | 0 | 0 |
| Lucretia, stem | good | 0.983 / 0.420 | 57 ms | 0.307 | 0.107 | 0.025 | 0 | 0 | 0 |
| Lucretia, full mix | bad | 0 / 0 | 37.8 s | 0.094 | 0.045 | 0.151 | 0 | 0 | 0 |
| Creep, stem | good | 0.928 / 0.503 | 49 ms | 0.638 | 0.092 | 0.054 | 0.012 | 0 | 0 |
| Creep, full mix | bad | 0.563 / 0.317 | 175 ms | 0.125 | 0.030 | 0.246 | 0 | 0 | 0 |
| the power-metal stress song, stem | good | 0.950 / 0.550 | 40 ms | 0.183 | 0.060 | 0.084 | 0 | 0.006 | 0 |
| the power-metal stress song, full mix | bad | 0.331 / 0.172 | 1.9 s | 0.069 | 0.027 | 0.312 | 0 | 0 | 0 |

A statistic's margin is the ratio of the worst good run to the best bad one, a log scale: the share of weak words
**1.65x** (0.084, the power-metal stem, against 0.139, Kimochi Warui's mix), the median 1.46x (0.183 against 0.125),
the 10th percentile 1.33x; the other three do not separate the runs (a collapsed alignment puts the words in the
wrong place without stretching them, and a full mix is never quiet). The best OR of two, weak words or long lines, is
1.72x, not twice the best single one. So the warning reads the share of weak words, over **0.108**, the two runs'
midpoint on a log scale (`engines/lyrics.py` UNSURE_SHARE, `unsure`): it fires on every bad run and on no good one,
and on the between run (0.113). The margin rests on two runs: without any one song the threshold moves within 0.096
to 0.113 and no good or bad run changes side. Its `why` names the statistic, "share of weak words (score under 0.05)
0.139, over 0.108", and the pipeline's warning prints it. The cache key is unchanged: a cached confidence is judged
again on every hit.

Through the pipeline [`eval/stress.py lyrics`, and the same check with the owner's text or the full mix given in
place of the stem; each chart's SyncTrack is the golden run's of this commit, M5-01's grid]: the power-metal song
0.953 within 250 ms and no warning (weak words 0.084); Take Me Out 0.870 and Kimochi Warui 0.850, no warning, nor on
the other four references; the full mix in place of the stem warns on the power-metal song (0.312), Take Me Out
(0.160) and Kimochi Warui (0.139). The owner's pasted text of the power-metal song, the friend's real use (307 words,
read in memory, paired with the human chart's by their text): 302 of its 320 words paired (0.944), median error 65
ms, 0.467 / 0.858 / 0.967 within 50 / 100 / 250 ms, 2 of 43 paired phrase starts over 500 ms off, no warning (weak
words 0.088); the human chart's own text gives 0.463 / 0.856 / 0.953, median 67 ms.

**The 50 ms share after M5-01** [here, M5-04]. The engine's own word starts: on the references pooled 0.457 / 0.703 /
0.917 within 50 / 100 / 250 ms, M4-10's exactly; on the power-metal stem 0.550 / 0.841 / 0.950 (median 40 ms). On the
chart, snapped to the grid: the references 0.505 / 0.612 / 0.901, M4-10's (M5-01 left their grids as they were); the
power-metal song 0.463 / 0.856 / 0.953, median 67 ms, where M5-09 measured 0.681 within 50 ms (median 7 ms) on the
half-tempo map; the humans agree 94 % with each other at 50 ms. M5-01's 200 BPM map halves the 1/16 snap to 75 ms. On
the old map's 150 ms slots a word the aligner put up to 75 ms early still snapped onto the human's slot; now one put
38 to 75 ms early (0.29 of this song's words: the aligner runs early here, median -20 ms) snaps to the slot before,
and a quarter of the words land 72 to 75 ms early. This order changes the warning only: snapping lyrics to 8th lines
on a fast map, or correcting the aligner's lead, would be a later order's, measured against the humans (M5-10 took
the first: next).

**On a doubled grid, the lyrics' 8ths** [here, M5-10: `eval/stress.py lyrics` on the stress baseline's kept folder,
main's code and this order's, the words read in memory; the owner's pasted text through `pipeline.chart` the same way,
paired with the human chart's words by their text; numbers only]. The bass's case in M5-01 (§2.6), and its remedy: an
engine's spread that the doubled grid's 16ths cannot resolve. On a doubled grid (octave 2) the lyrics snap to its 8ths
and their triplets, which are the first grid's 16ths and its 16th-note triplets (`assemble.lyric_rules`,
DOUBLED_LYRIC_SLOTS: 2 and 3 slots a beat), so the words keep the straight slots the first grid gave them, and the
triplet slots are a finer superset of its 8th-note triplets; report.json's `lyrics.slots` records them. On a first grid
(octave 1) nothing changes: the references' grids are all first grids, and Take Me Out's and Kimochi Warui's checks are
unchanged (0.567 / 0.684 / 0.870 and 0.289 / 0.289 / 0.850 within 50 / 100 / 250 ms, no warning, before and after); the
golden charts, built without lyrics, do not move. On a halved grid (octave 0.5, §2.3 step 7, M6-06) the lyrics take the
first grid's slots again, 8 and 6 a beat, as every part does; no song with words halves yet, so it is unmeasured.

| the power-metal song, on the chart | median error | within 50 / 100 / 250 ms | signed error p10 / 25 / 50 / 75 / 90 | phrase starts > 500 ms | warning |
|---|---|---|---|---|---|
| the human chart's text, the doubled grid's 16ths (main) | 67.3 ms | 0.463 / 0.856 / 0.953 | -75 / -72 / +0.5 / +8 / +99 ms | 8 of 51 | no |
| the same, its 8ths (this order) | **3.4 ms** | **0.688** / 0.750 / 0.950 | -96 / -0.6 / +1.6 / +5.9 / +152 ms | 8 of 51 | no |
| the owner's pasted text, the 16ths (302 of its words paired) | 65.4 ms | 0.467 / 0.858 / 0.967 | -75 / -72 / +0.5 / +10 / +104 ms | 2 of 43 | no |
| the same, its 8ths | **3.2 ms** | **0.689** / 0.752 / 0.964 | -89 / -0.6 / +1.5 / +5.7 / +151 ms | 2 of 43 | no |

That is M5-09's figures on the old 100 BPM map back (7 ms; 0.681 / 0.756 / 0.953), on the notes' 200 BPM map: the
SyncTrack is the same in both runs, so only the lyrics moved. The middle half of the words now sits within 6 ms of
the human's; the price is in the tails, where a word the aligner misplaced lands a whole 8th (150 ms) off instead of a
16th, so the 100 ms share falls by 0.106 and the 250 ms share by 0.003 (one word). The weak-word share, and so the
warning, does not depend on the grid (0.084; the owner's text 0.088). The aligner's lead (median -20 ms on this
song's stem) is left as it is: the 8ths absorb it here, and correcting it would need more fast songs with human
lyrics to measure against.

**Not measured:** Clone Hero itself showing them (M4-08 looks); the aligner on CUDA (it runs there when the chart's
device is CUDA); songs not in English; duets and harmonies (one line of text, timed to whoever sings it loudest).

### 2.16 Album art and a background image (M4-11)

The owner asked on 2026-11-05 for charts to carry art as human charts do: a cover in Clone Hero's song list and a
picture behind the highway (`art.py` [code]). Nothing else in the chart changes: notes.chart and song.ini are byte for
byte the same with or without the pictures [here, tests/test_art.py], and the golden charts compare notes, so they
cannot move (no file in `eval/golden.py`'s `ENGINE_FILES` changed).
- **Album art, `album.jpg`:** the image the person gives (`--album-art FILE`, the page's "Album art" picker), else the
  song file's embedded cover picture (MP3's APIC, FLAC's PICTURE, M4A's covr: the attached picture ffmpeg lists, the
  one marked "Cover (front)" when there are several, copied out as stored), else none, as before. Centre-cropped to a
  square and resized to 512x512 (Lanczos, up or down). scan-chart 8.0.3 takes `album.jpg`, `album.jpeg` or
  `album.png` (`hasAlbumName`) and wants 500x500 or 512x512 (`albumArtSize` otherwise) [code, read in
  `tools/scan-chart`'s `dist/index.js`]; with the art in place it no longer reports `noAlbumArt` [here, CI's
  60-results].
- **Background, `background.jpg`:** only the image the person gives (`--background FILE`, the "Background image"
  picker), scaled down to fit 1920x1080, never up, its shape kept. Clone Hero reads a song's own background from an
  image named `background` (`.png`, `.jpg` or `.jpeg`) in the song's folder, and shows it only when **Settings >
  Gameplay > "Use Song Backgrounds"** is on [doc: the Clone Hero wiki, Guides and Tutorials, "Custom Content", section
  "Adding Song-specific Content", wiki.clonehero.net/books/guides-and-tutorials/page/custom-content, read
  2026-11-05]. The same wiki recommends 1920x1080 or 4K for backgrounds and says they can be any size [doc, ibid.
  and "Other Custom Content" in the manual]. Video backgrounds (`video.*`) and highway images are not in this order.
- **Checks:** a given image must be a JPEG, PNG or WebP by its content (Pillow is asked to open only those three), at
  most 20 MB and 64 megapixels (a 48 MP phone photo fits), and must decode whole; else an `InputError` (exit 2) naming
  the limit and the file by its name only, raised before any audio work. The embedded picture failing the same checks
  is a warning and no album art: a picture never fails a chart.
- **Memory:** at 64 MP, making both pictures from one image (`art.prepare`; the page's upload check decodes it the same
  way) peaks at about 0.3 GB for RGB (Pillow holds it at 4 bytes a pixel, 256 MB), 0.5 GB for a 16-bit grey, 0.6 GB for
  RGBA, 0.9 GB for grey with alpha (LA, whose RGBA copy is kept: pasting it straight onto black changes its bytes) and
  1.1 GB for a WebP, of which Pillow's WebP decoding alone takes 1.0 GB [here, ru_maxrss in a fresh process, M4-11's
  review fixes]. Before those fixes a 16-bit grey peaked at 2.1 GB (float64 arrays): its greys are now scaled by
  Pillow's integer table, an RGBA image and an upright one are no longer copied, and the album art's image is gone
  before the background's is decoded. The output is byte for byte the same [here].
- **No metadata, the same bytes:** every image is decoded and encoded again from its pixels alone (a new image, as
  Pillow's resize keeps the source's comment otherwise [here]), as a baseline JPEG at quality 90 with 4:2:0, so no
  EXIF (a phone photo's can hold its GPS position), XMP, ICC profile or comment survives. EXIF's orientation is
  applied first; transparency goes onto black; 16-bit greys are scaled to 8 bits. The same song and images give
  byte-identical files with the same Pillow build [here]. Colours are not converted from an ICC profile (a Display P3
  photo's colours shift a little).
- **Where it runs:** the pipeline makes both in memory before the decode (`art.prepare`), writes them into the work
  folder's `art/`, and assemble's config names them (`album_art`, `background`); `package.build_song_folder` copies
  them in. pipeline.json and report.json have `art`: for each, whether it was added, its file, where it came from
  (`embedded`, `given`, or null), its source's format and size; the options say only whether each was given, and no
  record holds a path of the person's. A later build without a picture removes the earlier one (they are among
  assemble's `OUTPUT_FILES`). The diagnostics bundle refuses JPEG and WebP as it refuses PNG, by name and first bytes.
- **A background of the person's** (M5-12) [code: `assemble._ours`]: a `background.*` in an output folder is the
  build's own only when the earlier build's report.json says, in `art`, that it added that file, and the file there
  still has the size it recorded (a picture the person put in its place under the same name is theirs). v0.1 wrote none,
  so one in a folder it made is the person's (a Clone Hero player can drop one into a song folder): the output
  check refuses that folder ("holds what a build does not write"), as v0.1.0 did, and nothing deletes the file. A
  background a build recorded is replaced by the next one's, or removed by a build without one. Album art goes by the
  same rule where the report has an `art` record that says whether the build added it; without one `album.*` keeps
  v0.1's rule, a build's own. Where the report has `files` (§2.13), the picture's SHA-256 counts with its size. The
  page's install into Clone Hero is apart: it moves an older folder of ours to `replaced/` whole (§4.5), and so does
  a chart made again on the page (§2.13).
- **The page:** two optional pickers in the options, uploaded as the song is (`POST /api/upload/image`: the same
  guards and `uploads/` pruning, 20 MB, checked as the chart checks them); the job's options carry their upload ids,
  which the server turns into paths. The Done screen shows the album art beside the song's name, and a line when there
  is a background.
- **Pillow** comes with matplotlib (the `preview` extra, and so `app`): no new dependency. Without it a given image is
  a `ToolError` with the fix, and an embedded picture a warning.

### 2.17 A chart you can hear (M6-09)

The owner asked on 2026-11-07 for a way to check a chart without playing it: he does not play Clone Hero, and
watching the chart scroll by, or Clone Hero's bot, which hits every note, cannot show a wrong, late, missing or extra
note. Hearing it over the song can (`listen.py` [code]; `songcharter listen <song folder> [--part guitar|bass|drums]
[--difficulty expert|hard|medium|easy] [--out FILE] [--tones-only]`, and "Listen" on the Done screen). Nothing that
charts changes. What each sound means:
- **Guitar and bass:** a tone per note at its lane's pitch, green lowest to orange highest: C5 E5 G5 B5 D6 (stacked
  thirds, a major ninth chord, so a chord of any lanes sounds pleasant, and no lane is an octave of another: an octave
  chord would fuse into one note to the ear, and one lane's harmonic would be another lane's pitch, as C5 and C6 did in
  the first try [here, a test's FFT]). An open note is lower still, G4; the bass sounds an octave down. A chord is its
  pitches together. The lanes are panned a little, green left to orange right, as on the highway.
  - **A strum** is a plucked tone (a 1 ms attack with bright harmonics, gone in about half a second); **a HOPO or a
    tap** is shorter and softer (a 6 ms rise, half the level, nearly no harmonics, gone in about a quarter of a
    second), so a run's HOPOs can be heard against its strums.
  - **A sustain** adds its pitch, held quieter, to the sustain's end, then a 40 ms release: a sustain that ends early
    or runs past the sound is heard.
- **Drums:** the kick a low thump (a sine falling from about 150 to 52 Hz, with a soft click so a laptop's speakers
  give it too), the snare a noise burst over a 185 Hz body, the toms short pitched tones (yellow 294 Hz, blue 220 Hz,
  green 165 Hz), the cymbals high noise: the hi-hat (yellow) short, the ride (blue) longer with a ping, the crash
  (green) long. Accents louder, ghost notes softer; an Expert+ kick is a kick. A missing kick, or a hi-hat pattern
  that is not the song's, is heard.
- **Timing:** the tones at the chart's own times as songcharter reads a chart (`importers.read_song`, with the
  folder's song.ini: the tempo map, the chart's offset, song.ini's delay), in song seconds, so the chart's 0 is
  song.ogg's 0 and the lead-in pad is in both; each tone starts on the sample nearest its note (44.1 kHz; tested
  within 2 ms through a tempo change and a delay). The render is song.ogg's length.
- **The mix:** the song 12 dB down under the tones, or the tones alone. The levels leave room for a song at full scale
  under 16th-note chords [here, a test with a square wave]; a render that passes -1 dBFS anyway is turned down whole,
  once (said in the command's line), never limited note by note. On a golden run's song folder (a 4:53 song) the
  three parts peak at 0.53 (guitar), 0.44 (bass) and 0.78 (drums) of full scale, not turned down; every render is
  song.ogg's length to the sample, each of the first 8 notes' tones starts on its note's sample (within 0.03 ms of the
  chart's time), and a render took 8 to 9 s on the dev machine, most of it ffmpeg's Vorbis encoder [here].
- **Deterministic:** fixed seeds for the noises, one sound per kind of note, and ffmpeg's bitexact flags: without them
  its Ogg muxer writes a random stream serial, so two renders of the same folder differed [here].
- **Where it goes:** the command writes where `--out` says (default `<folder name>-<part>-<level>.ogg` in the current
  folder) and refuses any path inside the song folder: Clone Hero reads the audio files there by name, and no extra
  file may risk that. The check follows links and `..` (resolve()) and also compares each existing parent of the
  output with the song folder by identity (device and inode), which sees what resolve() cannot: the folder spelled in
  another case on a case-insensitive drive such as WSL's /mnt/c, or reached through a bind mount [the review's R1]. The page renders into the job's work folder, `listen/<part>-<level>-<hash>.ogg`, the hash of the
  song folder's notes.chart (or notes.mid), song.ini and every audio file Clone Hero reads there
  (`audio.song_audio_files`: song.ogg, and guitar.ogg, bass.ogg and drums.ogg in a split folder, M8-12; the render
  plays them summed), so a new chart of the same song (the same work folder) renders again and the older render
  goes. The server records each render under the job it was made for (`App.listened`, by job id) and serves it by
  that job and its name only (no path from the request reaches the file system), with byte ranges so the player can
  seek: the current job's, a finished song's while the next charts (M8-10's routes by job id), one the queue's list
  has dropped since (by its chart in the library; the v0.5.0 review's correct-1), and a library chart's (Your charts,
  M8-13, by its id), while its work folder is still in the cache. A chart that failed its gate can be listened to
  as well: it is for a look.
- **Not done:** a level for the song other than -12 dB (a parameter of `render`, no option), a tones-only switch on the
  page, a sound for star power or solos, and a check by ear on the friend's or the owner's PC (the builder could only
  measure: onsets, pitches, lengths, levels).

---

## 3. Evaluation plan

### 3.1 Metrics
The scorecard puts gates first, then a profile per instrument. There is no composite score.
- **Gates:** alignment valid; scan-chart playable with 0 note-level issues; |grid phase| ≤ 10 ms; difficulty rules respected.
- **Tempo:**
  - headline: reference notes on the candidate grid within 10 ms (1/4 and 1/3 subdivisions, chance level per song);
  - also beat F1@70, downbeat F, CMLt/AMLt, and runs at half or double tempo.
  - Beat F1 alone is too lenient: a constant tempo replacing a drifting map keeps onset F 1.0 and gets beat F 0.444, while notes-on-grid falls to 0.424 [here].
  - On the test song (no human map): beat lines against local drum beats, as median signed and p95 about the median, so spread and offset are reported apart.
- **Onsets:**
  - F1@50 and F1@100, F@25, global offset, F after offset removal, alias ratio, always shown next to the floors (onsets on the mix; an 8th-note grid on the human map).
  - Built (audit order 11) [code]: `score.py` prints a metronome's F1 beside every F1 (every 8th or 16th of the
    human map, the better), and the constant offset; exact lanes, note states and cymbals pair the nearest onsets within
    50 ms with that offset taken off, not a greedy ±100 ms match, which paired a note with its neighbour.
  - Fast runs (8 or more human notes at most 125 ms apart), in two numbers: the notes ratio with the 1-s peak
    (thinness), and F1@25 beside that of as many evenly spread notes (placement).
  - F1 is blind to lanes and to offsets under 50 ms: shifting every note +30 ms keeps F1@50 at 1.000, random lanes keep F1 at 1.000, and a metronome on every 8th scores 0.718 [here].
- **Drums:** onset F1 is pad-blind; per-pad F1 with disco flips resolved; exact lane agreement (`score.py`: the full pad set of a paired onset must be identical; cymbal flags ignored); macro F.
- **Frets:**
  - lane-direction κ and local Spearman over 8-onset windows;
  - repeat-vs-change F, chord κ, chord-size MAE, lane-histogram EMD;
  - HOPO κ, sustain F, sustain-end error.
- **Density:** ratio; 4 s window correlation; p95 notes-per-second ratio.
- **Difficulty sanity:** monotone counts; nesting (±5 ms); lane and chord rules; the ratio checks of §2.11.
- **Separation** (development only, on songs with real stems): SDR, drum bleed, quiet-passage leakage. Not onset F against chart notes, which rewards drum bleed (the true guitar stem scores 0.55 and the raw mix 0.74 [here]).
- **Test song (no human chart):** reference-free proxies only:
  - timing offsets, precision and slot-AUC against stem onsets, coverage of active windows, beat lines against local drum beats, bar phase, ladders, chart issues;
  - not onset F1 against the audio: a blind 8th-note grid scores at least as high as the human chart on the mix in 5 of 6 references [here, guitar audit];
  - two detector conventions are in use (the guitar audit's rising-edge picker; the drums/bass audit's band-flux proxy), and their offset to each other on the test song is unmeasured (M1a);
  - the M1 check script re-runs these (§5.6, task 3).
- **Cost:** CPU and GPU seconds per audio minute; peak RAM and VRAM.

### 3.2 How results gate decisions
- **One set of per-song rules,** used by §2.7, §2.9, C3 and M3. Tolerances are at least the observed run-to-run spread [here, 5070 vs CPU]: autochart Expert 0.035; one autochart Medium moved 0.151; STRUM drums 0.087.

  | what | rule |
  |---|---|
  | guitar (sampled engines) | over ≥ 3 seeds per song: on every song F1@50 ≥ the best tool on that song − max(0.035, the measured seed spread); mean F1@50 ≥ the best tool's mean − 0.035; mean lane direction ≥ its mean − 0.05 |
  | drum onsets | on every song F1@50 ≥ ADTOF's on that song − 0.02 (a deterministic baseline) |
  | drum lanes | mean exact lane agreement ≥ STRUM's mean − 0.02, and on every song ≥ STRUM's on that song − 0.05 (STRUM's per-song CPU values run 0.514–0.697, its GPU mean is 0.687 [here, ADTOF test]) |
  | beat grid | beat F1 ≥ autochart's per song − 0.02, Lucretia separate, and no half- or double-tempo runs |
  | any other change (M5) | a paired per-song difference with a 10k bootstrap CI (songs resampled) and a Wilcoxon test; adopt only with a CI excluding 0 and no per-song regression larger than max(0.05, the run-to-run spread) |

- **Absolute F1 targets are information only** until the set is large enough. A 0.05 difference between tool pairs needs 36, 51 or 151 songs (paired SDs 0.106, 0.127, 0.219) [here, comparison]. v1's paired SDs between detector variants (0.043–0.082) need 37–132 songs to resolve 0.02 [here].
- **Sampled engines** are judged over ≥ 3 seeds per song.
- **Lucretia** is reported separately from every mean.

v1's absolute targets, kept as information only:

| metric | v1 target |
|---|---|
| note-level scan-chart issues | 0 on every reference (this one stays a gate) |
| reference notes on the candidate grid at 10 ms | ≥ 0.9 on click songs |
| guitar F1@50 | above the 8th-grid floor on every song; mean ≥ 0.85 (Harmonix-inflated; autochart's Car Seat Headrest mean is 0.795) |
| guitar direction κ | ≥ 0.4 |
| bass F1@50 | ≥ 0.85 |
| drums pro-lane F ≥ 0.80 | dropped: v1's metric, which `score.py` does not compute; the drum-lane rule above uses exact lane agreement |

### 3.3 Reference set (Chorus Encore)
- **Today:** six references in `eval/refs.json`:
  - Kimochi Warui (InsaneOwO; guitar, bass, drums; Expert only);
  - Drunk Drivers / Killer Whales (IaSg14; guitar only, 248 markers);
  - Take Me Out, All the Small Things, Lucretia and Creep (Harmonix; all four difficulties).

  Guitar is scored on 6 songs, bass and drums on 5, lower difficulties on the 4 Harmonix songs. The research job also downloaded Shadowplay, Ya (No) Se Que Hacer and Fondue los Muertos; they are not in the harness yet.
- **The stress set** [code, M5-09], beside the reference set and apart from the golden set: the songs that show
  what the reference set misses, each with every human chart Chorus Encore has of it (`eval/stress.json`, by generic
  id; the packages' md5s, titles and charters are the owner's list outside the repository, never committed):
  - `troop`, a 198 BPM power-metal song: 3 charts; the primary has guitar, bass, drums and vocals with lyric events
    (its four stem files are 135-byte stubs: the build skips them and uses the full mix);
  - `sooth`, a 9-minute shred instrumental: 2 charts; the primary has guitar and bass;
  - `break`, an ordinary rock song, the guard against making normal songs worse: 4 charts, of which two have only a
    6-fret and a rhythm part (listed, not scored); the owner's own file of it aligns with the packages' audio
    (`stress.py align`: +81.5 ms, 9 of 9 windows at 0.3 or more, the lags' MAD 0.00 ms), so his chart and play test
    of it are comparable with the set's numbers;
  - `pm2` (M5-11), a second 200 BPM power-metal song, 7:20, with long solos: 5 charts; the primary has guitar,
    bass, drums, keys and vocals (lyric events: timing scripts only). It is the second song that needs a doubled
    grid (§2.3 step 7).

  The primary of each is the chart with the most parts (ties: more Expert guitar notes), counted by a script that
  prints counts only. Our chart is scored against every human chart, and the others against the primary: the
  humans' agreement is the ceiling of every measure (§3.6, the stress set). A song is one entry in
  `eval/stress.json`, its md5s in the local list, and `eval/build_refs.sh --set stress`.
- **Target:** ≥ 20 songs in M2, with a plan to reach about 50.
  - Split: development, a frozen test set (fixed by SHA-256, used only at milestones, every use logged), and a stress set (§5, M5).
  - The test song has no ground truth. It is judged by gates, proxies, a playtest and optionally the Songsterr tab (§9).
- **Contamination** (critique G12):
  - Grow the set with community charts from after Fretformer 2's release (September 2026) and outside ADTOF's custom-chart training data. Encore exposes `modifiedTime`, not a first-upload date, so the cutoff is: `modifiedTime` ≥ 2026-10-01 and no earlier chart in the same `versionGroupId` (an approximation of "first uploaded after 2026-10"), with a cap on songs per charter.
  - Count so far: the cached pool (3,651 rows from a `modifiedAfter=2026-07-01`, `hasIssues=false` query) has 873 charts with `modifiedTime` ≥ 2026-10. Of these, 68 have guitar, bass and drums on all four difficulties, are 150–330 s long and have no chart, metadata or folder issues; they come from 9 charters, and 7 are `drumsReviewed` [here, counted for the review of this document; the pool may be incomplete]. So ≥ 20 songs is reachable, but charter diversity is thin. Report the eligible count before fixing the M2 target.
  - Harmonix charts are development-only: STRUM's guitar training split contains the exact Harmonix charts of 4 references (note counts 896, 680, 1377, 881), and Lucretia is in the Harmonix Set that Beat This trains on. It is also in allin1's training data (0165_lucretia: fold 7 by allin1's fold rule, so in fold 0's training split and in 6 of the ensemble's 8) [here, sections engine run]. Report Lucretia's section scores separately. Kimochi Warui's reference chart has no sections.
  - Keep any slot-classifier training data disjoint from the development and test sets.
  - Set targets separately for the community split.
- **Selection** (v1): full-band charts with all 4 difficulties and no chart, metadata or folder issues; 150–330 s long; ≥ 25 % indie or lo-fi rock; about one third each free tempo, click and mixed; prefer `drumsReviewed:true`; one chart per song.
- **Screens:**
  - Calibrate each reference's offset; correct or exclude any more than about 10 ms from the panel median.
  - **Copies:** onset agreement cannot reveal copying, because accurate independent charts agree on onsets. Screen by lane, chord and HOPO κ (for example, all ≥ 0.9 means a copy) (critique E8).
  - The Neversoft/Beenox Guitar Hero charts serve as a tentative independent human ceiling: guitar onset F 0.95–0.997, direction κ 0.77–0.86 (medium confidence; the Encore uploads could be conversions) [here].
- **Etiquette:**
  - At most 1 request per second, with a cache and a User-Agent; probe .sng headers with Range requests.
  - Commit only a manifest (ids and hashes); keep data in git-ignored `eval/data/` or outside the repo.
  - Never commit audio, charts or derived note data, and strip vocals and lyrics when references are built (`eval/refs/strip_lyrics.py`).
  - Credit charters by name. Ask the Encore team before scaling up (§9).

### 3.4 Harness
- **Exists** [code]:
  - `eval/scorer/score.py` (scan-chart parse through `eval/scorer/scan_notes.cjs`; onset P/R/F1 at ±50 and ±100 ms with a metronome's beside each, density, chord/HOPO/tap/sustain shares, lane direction, exact lane agreement, drum per-pad F1, constant offset, fast runs, beat F1, scan-chart issues);
  - `eval/scorer/plant_faults.py`: one fault after another planted in a copy of the measuring tools, whose tests must fail;
  - `eval/scorer/feel.py`: hand and pad agreement, cymbals kept, repeats and raw lag, and the verdict between two engines (`eval/README.md`);
  - `eval/scorecard.py`; `eval/drive.sh`; `eval/gpu.sh` (check, start, status, results); `eval/build_refs.sh`; per-tool `setup.sh` and `run.sh` under `eval/tools/`;
  - `eval/golden.py`, the golden charts: songcharter's own charts of the reference set before and after a change (§3.6);
  - `eval/refs/` (`build_ref.py`, `offset_check.py`, `sng_unpack.py`, `strip_lyrics.py`).
- **Fixes the harness still needs** (found with data in v1 or in this review):
  - (done, audit order 11) un-flip Harmonix disco sections in both charts (19 % of Take Me Out's drums are disco-flagged; without the fix a correct chart scores class F 0.604): `scan_notes.cjs` does, once, for `score.py` and `feel.py` alike;
  - drift-aware alignment (offset plus clock ratio), with weak alignments marked invalid;
  - F@25 of the whole song and grid phase (the global offset, and F@25 in fast runs, are there since audit order 11);
  - scan-chart issues split into gate, note-level and feature gaps;
  - a missing part counts as 0;
  - hashes of the scorer, references and inputs in every result;
  - `build_refs.sh` writes the test song as `pcm_s16le` with ffmpeg from PATH, which clips its 470 samples above full scale: write float32 with a pinned ffmpeg (§2.1).
- **Planned commands** (v1):
  ```
  songcharter-eval fetch    --manifest eval/refs.json          # download, verify sha256, build refs, offset check
  songcharter-eval run      --set dev --name <git-sha> [--device cuda|cpu] [--seeds 3]
  songcharter-eval score    --name <git-sha>                   # fixed score.py + extra metrics; all hashes recorded
  songcharter-eval card     --name <git-sha> --baseline <prev> # gates → profile → paired diffs + bootstrap CI
  songcharter-eval selftest                                    # corruption suite; fails if a metric stops responding
  songcharter-eval test     --name <git-sha> --frozen          # frozen test set; appends to TESTLOG.md
  ```
- **Prototypes to port** (v1's evaluation scripts, not in the repo): `run_suite.py`, `metrics_plus.py`, `baselines.py`, `scorecard.py`, `hh_align.py`, `encore.py`. Also the ADTOF test's `run_adtof_refs.py` and `fuse.py`, the importer check's `validate.py` (as a repo test), and the audits' reference-free checks (§5.6, task 3).
- **Degraded inputs** (critique G10): add 128 kbps AAC, 16 kHz low-pass and −14 LUFS limiter versions of the development references, and report each metric's drop (M5).
- **Where it runs:** Linux or WSL2. Scoring is CPU-only, about 10 CPU-s per song [here].

### 3.5 Baseline numbers found

| what | number | source |
|---|---|---|
| floor: librosa onsets on the mix, F1@50 | guitar 0.567 (9 songs); bass 0.499; drums 0.650 | [here, v1] |
| floor: a note on every 8th of the human map | guitar 0.718, bass 0.688, drums 0.813; on the two Car Seat Headrest refs 0.86 / 0.77 | [here, v1; comparison] |
| autochart guitar, Expert | F1@50 0.86 (6/6 wins); lane direction 0.70 vs trivial 0.45; mean direction κ 0.465 (0.37 / 0.39 on Car Seat Headrest) | [here, 5070] |
| chartgen guitar | 0.57 (ceiling 0.711; about 0.64 after offset removal [est.]) | [here, 5070] |
| STRUM guitar / bass / drums | 0.59 / 0.59 / 0.90 (drums pad-blind, snapped and late) | [here, 5070] |
| ADTOF drums, whole songs | F1@50 0.967 (pad-blind, unquantized); kick 0.986 (5-song mean); exact lane agreement 0.585 (STRUM 0.687); after our quantizer 0.962 (STRUM CPU, 3 songs: 0.956) | [here, ADTOF test; here, drums engine run] |
| ADTOF fusion, v1 excerpts | pro-lane F 0.844; 0.813 on held-out excerpts of the same songs (v1's metric, not `score.py`'s) | [here, v1; critique E4] |
| beat F1, tools | autochart 0.87, chartgen 0.77, STRUM 0.46 (Lucretia 0.26–0.29 for all) | [here, 5070] |
| `beatgrid`, whole songs | test song: median −16.6 ms, p95 \|dev\| 50.7 ms, p95 about the median 44.6 ms (free); four references: 1.00 / 0.84 / 1.00 / 0.26 of beats within 70 ms of a human beat (Take Me Out 0.986 with the local periods of §2.3); downbeat match 0.00 / 0.03 / 0.99 / 0.66 | [here, beatgrid run; here, review] |
| v1 tempo prototype | test song 5.9 / 8.3 ms median / p95, a residual of matched onsets in v1's convention (not comparable with the row above); IaSg14 F 0.999 at 11.0 ms; Kimochi Warui's exact BPM | [here, v1] |
| bass rules | onset F 0.863 (oracle grid, same songs); pYIN contour 0.97–1.00 on 3 of 4 excerpts | [here, v1] |
| bass rule engine, whole songs | after our quantizer F1@50 0.800, lane direction 0.781 vs trivial 0.542, κ 0.612 (5 songs); raw 0.722, κ 0.561; STRUM through the same quantizer 0.755 vs ours 0.800, κ 0.29 vs 0.69 (3 songs) | [here, bass engine run] |
| guitar slot rules | 8ths-while-active 0.816; LR 0.893 (oracle grid, excerpts) | [here, v1] |
| human ceiling | community copies 0.943–0.997 (not independent); Neversoft charts, tentative: onset F 0.95–0.997, direction κ 0.77–0.86 | [here, v1; critique E8] |
| sections | 5 references, boundary F at ±1 s / ±3 s after assemble's rules: allin1 fold 0 0.626 / 0.718, ensemble 0.592 / 0.714, librosa fallback 0.455 / 0.524 (labels 0.615 / 0.589 / 0.475); v1, one song: librosa F@3 s 0.80 / 0.70 against IaSg14; All-In-One ensemble 0.730 on Harmonix (in-domain) | [here, M2 row 7] / [here, v1] / [doc] |
| literature | STRUM paper: drums F1 0.838, guitar 0.651, bass 0.694 at ±100 ms | [doc, arXiv 2605.12135] |
| `songcharter chart`, Take Me Out (1 song, 1 CPU guitar take) | Expert F1@50 guitar 0.909, bass 0.912, drums 0.944 (kick 0.976, exact lanes 0.285); beat F1 0.962; scan-chart 0 issues | [here, pipeline run] |

### 3.6 Golden charts (`eval/golden.py`)
- **Why.** A change can move charts it was not meant to touch, and neither the unit tests nor a reviewer reading the
  diff sees that. The Overclock project caught such regressions with golden frames: fixed outputs rendered before and
  after a change, any change outside the expected ranges flagged. Here the outputs are the reference set's charts. A
  build is byte-identical for one input and the engines cache their outputs, so after a song's first build each one
  costs mostly assemble [code].
- **What is compared** [code]:
  - the seven songs of §3.3 (the six references and the test song), each built by `songcharter chart` with every
    level, one guitar take, no preview, on the CPU;
  - per song, part and difficulty: the onsets (a chord is one), the notes, and scan-chart's `calculateTrackHash`,
    Chorus Encore's hash of a track (resolution, tempo map, time signatures, star power, solos, flex lanes, drum fills,
    every note's tick, length, type and flags), taken on the parse `scan_notes.cjs` makes with song.ini's modifiers,
    so as Clone Hero reads the folder. The chart's delay (song.ini `delay`, the `.chart` Offset), which the hash
    leaves out, is compared beside it;
  - for the six human-charted songs, `score.py`'s F1@50 and F1@100 per part and difficulty, the metronome's beside
    each, and the beat F1.
- **Each engine's charts are a run of their own**, over the same songs, stems, drums and sections: the new engine's by
  default, since it is songcharter's, the one from 0.5's with `run --engine fretformer2`. The new one's output repeats byte
  for byte in one boot of a machine and need not after a restart (order 2's report), so it is made once
  (`--make-engine-files`), kept apart (`--engine-files`) and fed to every later run through the module that reads it; a
  song without kept files stops the run, which never starts the engine by itself. Two runs that read different files, or
  that were made with different engines, are flagged by `diff`.
- **`diff OLD NEW --expect PARTS`.** A part and difficulty whose hash changed (or that appeared or vanished) is
  "changed" when `--expect` names it and UNEXPECTED when not; a song missing from either summary, scored in one run
  only, whose build failed or whose gate changed is UNEXPECTED whatever is expected. F1 is pooled per part and difficulty as
  2 × matched ÷ (reference + candidate onsets) over the songs. A pooled F1@50, or the pooled beat F1, that fell by more
  than 0.002 is WORSE whether `--expect` names the part or not: before audit order 11, a guitar with half its notes gone
  passed `--expect guitar`. A fall that is meant takes `--accept-drop guitar:expert=0.01`. A part that is
  gone is named beside the verdict: where no human charted it, no F1 falls. Exit 0, or 1 when anything is
  UNEXPECTED or WORSE. `golden rescore RUN` scores a run's charts again with this checkout's scorer, so an older base
  can be compared after the scorer changed.
- **Kept folders and the build's own folder** [decision]. The heavy stages run once per song into a kept
  `songcharter chart --work` folder outside the repository, its stems hard-linked from a separation cache where the
  key fits, autochart's scratch folder deleted once the take is built. Every build then runs in a folder of its own:
  the decode and the stems hard-linked (only read), every engine's folder copied, because an engine whose cache
  misses writes its files in place (`engine.json` by `write_text`, the stems by soundfile), which through a hard link
  would reach the kept file. Every kept file's size, time and inode are checked after each build, a lock per song
  orders the runs while a kept folder is made or read, and the build's per-user cache is an empty folder, so its
  pruning touches nothing.
- **Not keyed by code.** The engines' caches are keyed by their inputs and settings, not their code, so an engine's
  code change shows only with `--rerun` (drums, bass, sections, guitar) on both runs, which runs it again in each
  build's own folder and leaves the kept one. Rerun in one run only, it compares the kept commit's output with that
  run's own, and `diff` fails, naming the engine and the kept commit. For every engine not rerun, `run` asks git
  whether its files (`ENGINE_FILES`) differ between the kept folders' commit and its code, warns, and `diff` fails. An
  engine that runs without being asked (its kept output did not answer: new settings or version, another autochart
  install, the librosa fallback when `SONGCHARTER_ALLIN1_PYTHON` is unset) stops the run with exit 2 and says which
  variable or option. The separation is never run again: a change to its code does not show.
- **No stale summary.** `run` locks its output folder and clears what an earlier run or diff left there before any
  check, so a run that is refused, fails or is killed leaves no summary for a diff to pass on; the gate's commands are
  chained with `&&` from a `rm -rf` of both output folders. Bad input exits 2, a bug 3 (never 1, which is a failed
  build or an UNEXPECTED diff).
- **Runs** [here, golden runs]:
  - **The baseline**, `main` at 77b2afd on the seven songs: every gate OK; Expert F1@50 pooled over the songs guitar
    0.853 (6 songs), bass 0.825 (5), drums 0.962 (5), beat F1 0.876 (6); Take Me Out's guitar 0.909, bass 0.912,
    drums 0.944, as in §3.5.
  - **Cold** (a kept folder made, the stems hard-linked from the seeded separation cache, so no separation ran): 474 s
    (Drunk Drivers, 3:45) to 1081 s (the test song, 6:52) a song, 80 min for the set; autochart's take is 253–650 s of
    it, allin1 105–188 s. **Warm:** 44–76 s a song: assemble with its gate 19–42 s, the cache checks 13–30 s (the
    sections engine's allin1 probe 6–10 s of it), score.py 6–8 s; 6.5 min for the set.
  - **Determinism:** two warm runs of `main` gave identical summaries but for their `run` sections, and so did the cold
    baseline; `diff --expect none` exits 0 on each pair.
  - **A deliberate change** on a scratch branch, one line in `_reduce_frets`'s HOPO step: every bass Hard note a HOPO
    (Take Me Out's bass Hard went from 0 to 540 HOPOs of 540). `--expect bass:hard` exits 0 with bass Hard changed on
    all seven songs and the other 77 part-levels unchanged; `--expect guitar` exits 1 with those seven UNEXPECTED. The
    pooled F1 did not move: onset F1 does not see HOPOs.
  - **Two checkouts at once:** `main` (built through `--code`) and the change (built by its own checkout's
    `golden.py`) ran at the same time, 399 s each, and each matched its own run made alone; the kept folders' 217
    files had the same size, time, inode, link count and SHA-256 before and after, and no run folder was left.
  - **`--rerun` with the real engines:** drums, bass and sections run again on the seven songs reproduced the
    baseline exactly (24 min for the set); so did the guitar on All the Small Things (its take 211 s, autochart's own
    separation included). The kept folders were unchanged both times.
  - **Disk:** 0.71 GB in all, nearly all of it the kept decodes (59–139 MB a song); the stems are links to the
    separation cache.
- **The stress set** [code, M5-09]: the same run on the stress set (§3.3) with `--refs $EVAL_DATA/stress`, its kept
  folders in `$SONGCHARTER_GOLDEN/stress-work` (the default for a `--refs` folder named `stress`), apart from the
  golden set's. `eval/stress.py score RUN` scores our charts against every human chart of each song and the other
  human charts against the primary (the ceiling), with the feel report (`docs/reports/feel.md`'s measures: timing
  error, chord share, 1-s density peak, contour, jump sizes and big fast jumps, HOPO/tap/sustain shares and per-note
  state agreement, notes in silence and gaps, star power per minute, solo share, beat, octave-tolerant and downbeat
  F1, the lowest 30-s window); `compare OLD NEW` is the stress check: exit 1 when a part's F1@50 against the primary
  falls by more than 0.01, or is gone. Repeat consistency (the feel note's 4) is not measured yet (M5-99).
  - **The baseline** [here, M5-09]: `main` at fbd9751 (wave 1's, after M4-11), one CPU take, 2 threads, cold:
    4000 s for the three songs (kept folders made in 1371, 2046 and 410 s: the guitar take 943, 1277 and 160 s, the
    separation 226, 419 and 118 s, allin1 126, 205 and 88 s; then 28 to 80 s a build), 2.5 GB of kept folders (the
    stems separated into them) and 0.57 GB for the built set; then `eval/baseline/stress/` (since M5-11 that folder holds main at cfc7d5d's
    four-song run, M5-11's report; this M5-09 run stays on the dev machine as `$SONGCHARTER_GOLDEN/stress-base`,
    the run v0.2.0's release gate compares with). Every gate OK. Expert F1@50
    against the primary (the other human charts against it beside): the power-metal song's guitar 0.614 (0.917,
    0.925), bass 0.702, drums 0.851; the shred instrumental's guitar 0.651 (0.712), bass 0.692; the rock song's
    guitar 0.832 (0.951). Beat F1 0.302, 0.644 and 0.994 (octave-tolerant 0.399, 0.963, 0.994; downbeat 0.070,
    0.278, 0.988). The power-metal guitar's matched notes sit 69 ms after the primary's (bass −2.6, drums +0.1 ms),
    its chord share 0.33 against the humans' 0.03–0.05, its 1-s density peak 7 against their 27. On this CPU take
    the shred instrumental's guitar runs to 532 s of its 546 (its last two 30-s windows F1@100 0.78 and 0.65), and
    its chart marks 0.80 of its span as solos (the humans 0 and 0.36).
- **Limits:** Linux or WSL only (`fcntl` locks, hard links). One CPU take: "Best chart"'s 4 spliced takes are not
  covered. The kept engine outputs are the code of whichever commit made them; a change to an engine's code without
  `--rerun` compares that old output on both sides, which `report.md` shows as "kept folders made by".
- **Confidence:** high for what it compares. **Would change it:** a change the hashes miss that a playtest finds
  (song.ini values, the audio, section names are not compared).

---

## 4. Packaging and UI

### 4.1 Goal 1 delivery
- A song folder (`notes.chart`, `song.ini`, `song.ogg`) and a zip of it (`package.zip_folder`), copied into Clone Hero's Songs folder, then "Settings > General > Scan Songs". No installer.
- `song.ogg` is made from a copyrighted recording, so sending it is distribution. Prefer that the friend uses their own copy, and generate on, or verify sync against, the exact file they will play (comparison).

### 4.2 Weights and licences (not legal advice)

| component | code | weights / data | decision |
|---|---|---|---|
| songcharter | MIT (intended) | — | MIT, with a BY-NC-SA carve-out for the ADTOF port if it counts as adapted material (below); becomes AGPL only if the owner chooses option D |
| htdemucs_6s | MIT | "not clear", "likely" CC BY-NC (the Demucs README, lines 321–325) vs MIT (autochart's third-party notices) [doc] | Treat as non-commercial. Download at first run, pinned and hash-checked; never bundle. |
| Beat This! final0 | MIT | MIT | may be bundled or mirrored; in v0.1, only as autochart's ONNX export, in its model pack |
| Fretformer 2 (+ Lite) | autochart's engine is AGPL. B2 uses no AGPL code; B1 ships the AGPL engine with its source obligations (plus FFmpeg's LGPL); D makes songcharter AGPL. | CC BY-NC-SA 4.0 | Download separately. Keep the written record that our driver follows only `manifest.json` (critique G13). Any mirror stays BY-NC-SA with attribution. If B1 ships, extend the provenance record to `eval/tools/autochart/ac_headless.cjs`. |
| Fretformer 3 (guitar, bass, Melsplit, the listening model) | autochart's engine, AGPL, as above (its source stays on the PC, unchanged) | Fretformer 3 Model License 1.0: non-commercial, share-alike, "Built with Autochart" shown with its link [doc]; Melsplit learned from BS-RoFormer SW, whose licence is unknown, and holds none of its weights [doc] | Download separately, licence texts beside the weights; no mirror. |
| md_beat_this (Fretformer 3's beat model) | — | CC BY-NC 4.0, which its authors say covers its predictions too [doc] | Download separately; NOTICE.txt says that a chart timed by it is for non-commercial use. |
| ADTOF Frame_RNN | our 73-line PyTorch port, written from reading `xavriley/ADTOF-pytorch`, which states no licence anywhere (README, pyproject) [doc]; upstream ADTOF's whole repository, code included, is CC BY-NC-SA 4.0 (its LICENSE and README lines 7–8) [doc]. So the port's code licence is uncertain: it derives from reading an unlicensed port of BY-NC-SA code. | the `.pth`: BY-NC-SA by inheritance from ADTOF [doc]; its host states none. Trained on custom charts. | Download the weights separately. Keep the port as a separate module treated as BY-NC-SA, or write a provenance record as for G13. Ask xavriley to add a licence (§9 Q15). |
| STRUM | "MIT" only in its README, pyproject and HF tag; no LICENSE file in its git history | "MIT" tag; 91 % of its guitar training songs come from commercial games | Goal 1 uses only the chart STRUM already produced. Goal 2 uses STRUM only as a benchmark; nothing of STRUM is vendored or shipped (§2.8; §9 Q14). |
| BS-RoFormer SW | MIT (bs_roformer code) | no licence; disputed origin | not in this version |
| allin1 | MIT (code) | tagged MIT on the hub (`taejunkim/allinone`) [doc]; trained on the Harmonix Set | download at first run, pinned (@379e5fd0) and hash-checked; never bundled |
| chartgen's separator | — | "license: unknown" | never |
| lyrics aligner (§2.15) | torchaudio 2.11.1, BSD-2-Clause | wav2vec 2.0 large (Libri-Light 60k h, LibriSpeech 960 h), "published by the authors of wav2vec 2.0 under MIT License and redistributed with the same license" (torchaudio's bundle documentation) [doc] | download on first `--lyrics` use, pinned and hash-checked; never bundled |
| Node, scan-chart, node_modules | various | — | write a NOTICE / attribution file (critique G13) |

**As built (M4-07):** `packaging/NOTICE.txt` lists every component with its licence as its package states it, and how
it arrives; it sits at the release tarball's root, and install.sh's Continue prompt names it: v0.1's one-time
model-licences notice, in text. On a first install the prompt names the build's copy at its commit (`@NOTICE_URL@`: a
candidate that is handed over has no tag, and a dead link where a person agrees to terms is no notice), since the app that holds `<app>/NOTICE.txt` is unpacked only after the answer; a rerun names
`<app>/NOTICE.txt` (the release gate). Checked on 2026-11-04: the Linux ffmpeg in imageio-ffmpeg 0.8.1 is configured
`--enable-gpl --enable-version3` (GPL-3.0-or-later); torch's wheels carry Apache-2.0, BSL-1.0, ISC, MIT and Zlib code
beside its own BSD-3-Clause; lameenc (LGPL-3.0-or-later), soxr (LGPL-2.1-or-later), certifi and tqdm (MPL-2.0) and
soundfile's bundled libsndfile (LGPL) are the only non-permissive Python packages.

**Consequences:**
- No fully open route exists. Even a rules-only route (Engine B, or a Basic Pitch route) needs stems, and no separator with an unambiguous permissive weight licence was found.
- If the owner rejects non-commercial weights, Goal 2 has no measured-good engine today for guitar or drums.
- AGPL §13 applies if autochart's engine is ever served to others over a network (practicality audit).

**Weight downloads:**
- Cache: `%LOCALAPPDATA%\songcharter\models\<model>\<file>`. As built, the ADTOF weights live in `models_dir()/adtof/`: `$SONGCHARTER_MODELS`, else `%LOCALAPPDATA%\songcharter\models`, else `~/.cache/songcharter/models` [code]. The htdemucs_6s and allin1 files go through the Hugging Face hub's own cache, pinned to a revision and hash-checked [code].
- `models.json` pins each URL to a commit, with size and SHA-256.
- The downloader uses a `.part` file, HTTP Range resume, retries, a SHA-256 check and an atomic rename, and honours `SONGCHARTER_OFFLINE=1` (resume and offline loading were tested [here, v1]). Built for ADTOF: the `.part` download, retries, the SHA-256 check, the atomic rename and `SONGCHARTER_OFFLINE=1`; Range resume is not built [code]. Since the review of the release gate's fixes, every download of songcharter's own (the install's `runtime.fetch`, ADTOF's and the lyrics' weights) goes through one downloader, `runtime.download_part`: Range resume, retries on any network end (a body cut short of its length or mid-chunk is a cut connection, never a bad file), a line every 50 MB (on stderr for the engines), and a cut `.part` resumed by the next run [code].
  - **The installed app** (`launch.environment`, the release gate): once the install's models are in, the launcher sets `HF_HUB_OFFLINE=1`, so the hub's models (htdemucs_6s, allin1's) are read from its cache with no request, and leaves `SONGCHARTER_OFFLINE` unset. It once set that too, which kept the lyrics aligner's weights, which the install does not fetch, from ever downloading. So songcharter's own files download only when missing, once, pinned and hash-checked: the lyrics weights on the first song with lyrics, and the ADTOF weights again if deleted (with the flag set, a missing one failed the drums). A file already there is only checked, never fetched again. A person's own `SONGCHARTER_OFFLINE=1` still forbids both. Fetching the lyrics weights at install instead, the owner's call, is one more call in `runtime.step_pipeline_models` (`lyrics.weights_path`, like ADTOF's) and these docs.
- A one-time "Model licences" screen lists every licence and attribution (v0.1: NOTICE.txt, named at install.sh's Continue prompt: the release's copy on a first install, the app's after).
- The default first-song download is about 0.7 GB plus allin1 [est., v1].

| model | use | host (pin) | size |
|---|---|---|---|
| htdemucs_6s | stems | HF `adefossez/HTDemucs-6s` @3c5ee475 | 54.9 MB |
| Beat This final0 | beats | cloud.cp.jku.at via beat-this 1.1.0; mirror allowed | 81 MB |
| allin1 | sections | HF `taejunkim/allinone` @379e5fd0 | 1.4 MB per fold (fold 0); 11.2 MB for the 8-fold ensemble |
| ADTOF Frame_RNN | drums | `xavriley/ADTOF-pytorch` @85c192e7 (raw.githubusercontent.com), SHA-256 1bc986e5…17320 | 3.6 MB |
| Fretformer 2 (+ Lite) | guitar (`--engine fretformer2`) | HF `Dvaro/autochart-models` @8a88855d | ~0.5 GB |
| Fretformer 3, guitar and bass, with its stem, listening and beat models | guitar and bass (the default) | HF `Dvaro/fretformer-3` @3776d0f0, `Dvaro/autochart-audio` @281029d5 | 998 MB |
| wav2vec 2.0 large, 960 h (torchaudio's bundle) | lyrics (`--lyrics` only) | download.pytorch.org/torchaudio/models, SHA-256 7a889657…43ac7, in `models_dir()/lyrics/` | 1.26 GB |

### 4.3 Windows install (Goal 2, built only after M1's Windows spike)
**Superseded for v0.1:** the owner chose WSL2 (§9 Q4, 2026-11-03), so v0.1's install is
`docs/work-orders/M4-03-install.md`; this native plan is kept for M4-99, as written before that decision.

**What the WSL install prints** (M5-08; `packaging/linux/install.sh`, `songcharter/runtime.py`) [code]:
- **Downloads.** songcharter's own (Node, autochart and its models, ADTOF's weights; at a chart's first song with
  lyrics, the aligner's weights) go through `runtime.download_part`: `fetch <name>: <N> MB`, a line every 50 MB, and
  `fetch <name>: done, <N> MB`. The hub's (htdemucs_6s, allin1's eight folds) get the same first and last lines, with
  a name a person reads ("htdemucs_6s, file 2 of 2", "allin1 fold 3 of 8") and the size from the hub's dry run, in
  place of the hub's bars (`HF_HUB_DISABLE_PROGRESS_BARS=1`; they were as wide as the terminal on the owner's PC). A
  file already there says nothing, so a reinstall prints no `fetch` line (CI checks it).
- **No warning that asks nothing of the person.** The hub's server sends "You are sending unauthenticated requests to
  the HF Hub" in an `X-HF-Warning` header, which huggingface_hub 2.4.0 logs at warning level
  (`utils/_http.py`): the hub's logger is at ERROR around the install's downloads, and the launcher's environment
  sets `HF_HUB_VERBOSITY=error` (and the bars off) where the person has not. npm runs with
  `npm_config_loglevel=error`, `--no-audit` and `--no-fund`: no "npm warn deprecated". Both locks take every
  package from npm's registry: scan-chart 8.0.1 took one from a git repository that was deleted in November 2026, and
  every new install failed until 0.5.1 (.github/workflows/install-canary.yml watches for the next one). Errors still show
  and still fail the step; npm's debug log in its cache still has every line. CI's `30-install.sh` fails on an install
  log with "npm warn", "WARN", "Warning:", "unauthenticated", a carriage return or a bar character [CI].
- **Not covered:** curl's meter for uv's tarball (step 6, `download`) and uv's own bars on a terminal (step 7).

**A line that drops, and a file that is gone** (order 9, part A; `runtime.fetch`, install.sh's `download`) [code]:
- **Several addresses, one hash.** Each file of songcharter's own has a list of addresses (`runtime.py`'s `_URLS`,
  `UV_URLS` in install.sh), tried in order; adding one is one line. Only the publishers' own are there, each seen to
  serve the pinned bytes on 2026-12-24: two for the CUDA provider's package (api.nuget.org, www.nuget.org) and for uv
  (github.com, releases.astral.sh). The engine's archive, Fretformer 2, htdemucs_6s, allin1's folds, ADTOF's and the
  lyrics aligner's weights still have one source each; a copy of our own is the owner's decision.
- **A line that drops** no longer uses up the tries: `download_part` gives up after 4 tries in a row that each bring
  under 100 KB, so any size comes over a line cut every 3 MB. install.sh tries 8 times at each address, keeps the
  `.part` between them, and ends a connection under 1,000 bytes/s for a minute.
  - The hub's files (htdemucs_6s, 55 MB; allin1's folds) come through its own client, which `runtime.hub_settings` sets
    for it: without hf_xet, which keeps nothing of a file it was cut in, and writing 64 KiB at a time, not 10 MiB, so
    that each try goes on nearly from the cut. With the client's own settings htdemucs_6s never came over such a line;
    now it and the folds do in one go, 37 s and 22 cuts [the real hub through a proxy that cuts, 2026-12-24]. When the
    client gives up (6 tries in a row that bring nothing), the next run begins that file at zero.
  - The exception is the engine's archive (6.8 MB): GitHub's archives ignore Range, so each try begins at zero.
- **Gone.** HTTP 401, 403, 404, 410 or 451 at every address, or another file than the pinned one after a second, clean
  download, ends at once with "this version of songcharter can no longer be installed ... Look for a newer version at"
  the releases page. A timeout, a cut, 408, 429 or 5xx keeps "Run the same command again to continue". The hub's
  downloads follow the same rule (`runtime.said_downloads`). npm's and uv's own downloads do not: a package gone from
  npm's or PyPI's registry still says to run the command again.
- **allin1's folds** are a part an install can do without (the new engine, below, is the other): gone, they are a warning that names what is lost (the
  section names become librosa's rough guesses, 2.5's fallback), in the closing summary; the install ends well.
- **The CUDA provider** (212 MB, GPU lanes) came through onnxruntime-node's installer, which neither resumes nor
  retries and exits 0 when the line drops. It is now a pinned download as the others. Its two libraries are kept in
  `runtime/cuda-provider/` and hard-linked into node_modules, so `npm ci` can empty that without a second download.
- **Checked** by `packaging/ci/linux.d/35-downloads.sh` on every push (the real NuGet package; ubuntu:26.04's curl over
  a dropping line) and each week by install-canary.yml, on the cpu and the cu132 lane; a red weekly run opens an issue.
- **The closing summary** prints doctor.json as step 8 wrote it, before step 9 set WSL's memory, which applies once
  WSL restarts. When step 9 wrote `.wslconfig` (its restart flag), the restart follows, so the summary leaves out
  what doctor said of WSL's memory (the problem under 8 GB, the note under 11 GB, ".wslconfig asks for": the findings
  `device.findings` gives only with the memory known, and "no .wslconfig" in the WSL line), ends with "WSL's memory is
  measured again after the restart", and the exit status is the other problems' (1 with any). With no flag
  (`.wslconfig` kept, a No, a rerun after an interrupted restart, plain Linux, CI) it is as it is, the memory problem
  included: then no restart follows, and the problem is the next step. [The advisor's finding 7 on the release
  candidate and its skeptic: `docs/reports/rc-advisor.md`.] doctor lists torchaudio among the components.

**The new engine beside the old** (`runtime.step_engine3`; it charts unless the old one is chosen, §2.7) [code]:
- **Where.** In the same folder, `runtime/autochart/`: autochart's program at ced7d2a in `src3/` and the models of
  Fretformer 3 in `models3/`, with Node and onnxruntime-node shared. The older engine's own files, and so the key its
  takes are kept by (`autochart.install_key`), do not change.
- **What.** `packaging/autochart/engine3-files.sha256` (715 files, 16.4 MB) and `models3-files.sha256` (33 files, 998.5
  MB), both by `make_engine_list.py` from the engine's own commit and catalogue, and equal to the copies the fair test
  ran [here, 2026-12-24]. Guitar and bass only. The beat model's two files for a graphics card (82.1 MB)
  come too, though it runs on the processor only: the engine takes the beat finder for missing when they are not on the
  disk (`autochart-engine.cjs`, line 1227). The licence texts stand in
  `models3/licenses/`, and NOTICE.txt names every model with its terms.
- **It may fail.** It is the last step, and whatever keeps it from being whole (a file that is gone, a line that is
  lost, less than 1 GB to spare on WSL's disk or on C:, a file this PC cannot save or read) is a warning that names the
  missing parts and the cause, in runtime.json (`warnings`, and `engine3`: {"ready", "missing"}), doctor's notes and the
  closing summary. The install ends well with the older engine, and the next run fetches only what is missing. A bug in
  the step is not such a cause: exit 3, with its traceback. A file that is deleted or damaged later is a problem doctor
  names, put back by the install line.
- **Space.** 1.01 GB on every lane: a lane needs 9 GB (cpu) or 16 GB, checked in step 3, before an update replaces
  anything, and the rest beside the Python packages is about 2 GB of downloads.
- **CI.** `30-install.sh` checks that it is whole after a real install and charts the clip with it, with no engine named,
  and with the one from 0.5; `75-update.sh` lets an update fetch it and nothing else, and charts with both after it. The
  weekly canary charts with both from the first published release that has them.

**An install that repairs itself** (order 9, part B; install.sh, `songcharter/runtime.py`, `launch.py`) [code]:
- **uv's half-linked packages.** uv takes a package for installed once its dist-info folder is there, and links the
  files in any order, so a window closed in that second (or WSL stopped) left an environment that no later `uv sync`
  mended. After each sync `runtime.damaged_packages` holds every package's RECORD (paths and sizes; not hashes: 26,000
  files in about a second) against the disk; what is not whole is installed again by name, `--offline` first, since uv's
  cache has it, then with the cache's copy dropped and everything again. It uses the standard library alone, run from
  the app's folder, because the damaged package may be any. A RECORD cut short by a stop while uv wrote it makes every
  later `uv sync` that replaces the package fail, so after a failed sync the look runs too (it deletes such a
  dist-info) and uv is asked once more.
- **uv's cache** (`runtime/uv-cache`) is emptied once when the lane or the locks' packages change, before the sync:
  the packages in use are hard links and stay, the older version's would stay on C: for good. `runtime/uv-cache.key`
  has the lane and a SHA-256 of both locks without songcharter's own version, which each release changes; it is
  written right after the emptying, so an update stopped later goes on with what it has. The disk check credits the
  environments and the cache only while they are for this lane and these packages, and never the songs' work folders.
- **npm** works in a folder beside the one in use; the finished node_modules is swapped in.
- **An update that did not finish** leaves runtime.json with the older version: songcharter still starts, the hub stays
  online (the older version's models may not be all), and the page and doctor say to paste the install line again.
- **The log.** On a terminal the install runs inside `script` (bsdutils; a pipe to tee would take uv's bars away),
  into `logs/install-<time>.log`, the newest five kept. A failure names the file to send. The diagnostics zip has it as
  the terminal showed it at the end (`diagnostics.screen`), scrubbed as every file. `script` blocks the signal of a
  closed window, so it runs under `setpriv --pdeathsig KILL`: closing the window ends the install.
- **One install at a time.** From step 6 on it holds a lock (`runtime/state/install.lock`), as does every program it
  starts; a second one waits 5 seconds, then stops and says that another is still running.
- **Uninstall** asks the page's ports first (with the standard library alone, 3 s for each, as the installer) and
  changes nothing under a running songcharter; its own command goes last. The line it prints on No, which deletes what
  is left, leaves out `library/` and `replaced/`, the charts and their earlier versions; `state/`, a few small files with
  what he told the page (ratings, marked spots, notes, the list); and `uploads/` while a song waits, as its file is
  there. It says where each of them is, by what is on the disk.
- **Checked** by tests/test_install_repair.py (the real uv, small made-up packages, offline), tests/test_install.py (an
  update killed at each step, with stand-ins) and `packaging/ci/linux.d/30-install.sh` (a real install killed while uv
  links, then pasted again, then again over the healthy one).

If native:
- **Shape:** one per-user Inno Setup `setup.exe` (no admin rights) wrapping a uv bootstrap, also shipped as a portable zip.
  - Contents: app source, a pinned `uv.exe`, `bootstrap.ps1` (PowerShell 5.1, ASCII only), `songcharter.cmd`, and `tools/scan-chart` with its `node_modules`.
- **First launch** (`bootstrap.ps1`):
  1. Install a uv-managed CPython 3.13.
  2. Run `nvidia-smi --query-gpu=name,driver_version,memory.total,compute_cap`.
  3. Pick a lane:

     | lane | when | torch | download [here, v1; predates the final dependency set] |
     |---|---|---|---|
     | `cu132` | NVIDIA sm_75+ and driver ≥ 580 (RTX 4070 = sm_89) | 2.15.0+cu132 | ~2.1 GB (3.1 GB unpacked) |
     | `cu126` | driver 528–579, or GTX 9xx/10xx | 2.14.1+cu126 | ~2.6 GB |
     | `cpu` | no NVIDIA GPU, or driver < 528 | 2.15.0+cpu | 127 MB (whole lane ≈ 717 MB on disk) |

  4. `uv sync --frozen --extra <lane>` against the committed `uv.lock`.
  5. Fetch a pinned Node 22 for scan-chart (Node must ship; v1 found the gap). Route B1 also needs Node 24 for autochart's engine [here, practicality audit].
  6. Write `doctor.json`, including the Demucs seed/shift choice and peak VRAM per stage once the tool has run.
- **Re-lock and re-measure** with the real dependency set (critique G14). The measured 80-package lock and 717 MB CPU lane predate beat-this, all-in-one-infer (which pulls hydra-core, omegaconf, matplotlib, demucs-infer and madmom-infer), torchaudio, onnxruntime and librosa. Windows resolution, disk size and Defender scan time are therefore unknown.
  - all-in-one-infer 3.1.0, madmom-infer 0.2.0 and demucs-infer 4.4.0 are pure-Python wheels (py3-none-any, no
    compiled files) [here, read from the installed wheels in the sections engine run]. all-in-one-infer 3.1.0 imports
    torchaudio at the top level (`allin1_infer.stems`) but declares it only in its `natten` extra. So the allin1
    environment must list torchaudio itself (`pip install all-in-one-infer torchaudio`; torchaudio has Windows wheels
    on PyPI [doc]); without it the probe fails and `auto` falls back to librosa [here, sections engine run]. When M4
    locks that environment, torchaudio goes in explicitly. The other dependencies (torch, numpy, scipy, librosa,
    soundfile, hydra-core, omegaconf, matplotlib, huggingface_hub, einops, julius, pyyaml, tqdm) all ship for Windows
    [inference]. NATTEN is only an optional extra (Linux, CUDA, torch < 2.8). Not yet installed on Windows
    [untested]. A non-venv Python with `pip install --user` packages (the Microsoft Store Python, or an all-users
    python.org install) also works, because the runner keeps that Python's user site and PYTHONPATH [code].
  - The original allin1 1.1.0 is not a native-Windows route:
    - it imports NATTEN's natten*d{qk,qkrpb,av} ops, which exist only in NATTEN 0.17.4 and older (0.17.5 dropped
      them; there is no 0.18 or 0.19; 0.20 removed that API and CPU support) [here, NATTEN v0.17.4 and v0.17.5
      sources], and NATTEN has to be built from source on Windows (allin1's README);
    - it needs madmom, built from git (a Cython build, so MSVC build tools);
    - v1's pure-PyTorch shim replaces NATTEN, but it is an unreviewed local file.
  - The engines and the pipeline avoid fork-only multiprocessing, temporary stem files and shell commands [code].
- **The cache and the install share a root** [code]. The per-user cache (§2, work folder) is
  `%LOCALAPPDATA%\songcharter` with `work\`, `ac\`, `trash\` and `models\` in it, the root §4.4 installs to. So
  [decision] the install keeps to folders of its own beside them, the uninstaller asks before deleting `work\`,
  `ac\` and `trash\` as it does for the models, and the disk check counts the work folders' 5 GB budget
  (`$SONGCHARTER_CACHE_GB`) on top of the lane and the weights. A profile folder name over 23 characters in
  `C:\Users\<name>\AppData\Local` (Windows can add a suffix such as `.DESKTOP-ABC1234`, 16 characters, to a name),
  or a deeper `$SONGCHARTER_CACHE`, takes the deepest file autochart leaves in its scratch folder (256 characters
  with a 20-character name) past 259 [inference]; nothing checks that yet [code]. autochart's staging files there
  are past 259 on every profile (§2, work folder); only Node writes them, and pruning deletes in the `\\?\` form,
  neither tried on Windows.
- **Device check** (`device.py`):
  - CUDA arch check against `torch.cuda.get_arch_list()` and a matmul smoke test;
  - a CPU fallback that is always shown to the user with its reason;
  - free GPU memory between stages;
  - `torch.set_num_threads(cores − 1)` on CPU.
- **Rejected:** PyInstaller/Nuitka (4 GB onefile limit, Defender false positives), an embedded-Python zip, conda-pack (win-64 torch stuck at 2.9.1), Docker, and Pinokio (a possible second channel later).

### 4.4 First-run flow
1. Download `songcharter-setup.exe`. If it is unsigned, SmartScreen asks once ("More info > Run anyway").
2. Install to `%LOCALAPPDATA%\songcharter` with Start Menu and desktop shortcuts.
3. The bootstrap reports the GPU and lane, checks free disk, and detects Smart App Control. SAC blocks an unsigned `python.exe` with no per-app exception [doc, untested], so the tool shows step-by-step instructions, written after the spike.
4. `uv sync` runs with progress bars; an interrupted download resumes.
5. The browser opens `http://127.0.0.1:8765/`; the header shows "GPU: RTX 4070 (12 GB)" or "CPU mode: <reason>".
6. On the first song, a one-time model download runs with a progress bar. Each song gets a work folder in
   `%LOCALAPPDATA%\songcharter\work\<name>-<key>`, keyed by the file's SHA-256, so charting the same file again
   reuses its stems and engine outputs (a warm re-run of the test song took 41 s on the dev CPU, §5 M3); the least
   recently used go once the work folders pass 5 GB (§2, work folder). Nothing is written beside the output but the
   song folder (or its `.failed`).
7. Later launches work offline. Updates re-run the installer. Uninstall asks before deleting models and the work folders, and never touches Clone Hero songs.

### 4.5 UI flow
A stdlib `ThreadingHTTPServer` on 127.0.0.1 serves a vanilla-JS page (no CDN; CSP `default-src 'self'`).
- **Guards:** only the Hosts 127.0.0.1 and localhost; POSTs need `X-Songcharter: 1` and a same-origin `Origin`; uploads go as a raw body; progress comes over SSE. The guards were tested with curl [here, v1].
- **Built in M4-04** [code]: the server, the guards and screens 1 to 3 (drop, options, progress with cancel), with `chart --events` as the job's protocol (§2.0, `ui/`). The preview, export and diagnostics are M4-06.
- **Screens:**
  1. **Drop a file.** Metadata comes from the tags and is editable.
  2. **Options:**
     - instruments;
     - who charts the guitar and bass: "New" (Fretformer 3, the default since 0.6.0) or "The one from 0.5" (below, Two
       engines for guitar and bass);
     - difficulties (Expert by default, §2.11);
     - solos (the sections named Solo by default, or the sections the player picks; §2.10);
     - guitar takes, with "The one from 0.5" only (by default 1 on every device; 4 for "Best chart");
     - tempo (auto / constant / follow the band);
     - chord-density slider.
  3. **Progress:** one bar per stage with time estimates and a cancel button. Any CPU fallback is shown here. As
     built, one estimate for the whole chart (M7-10, below), not one per stage.
  4. **Preview** (highway):
     - notes from scan-chart's parse, so the preview shows what Clone Hero reads;
     - `song.ogg` as the clock;
     - beat and measure lines; section jumps; 0.5× and 0.75× speed; a WebAudio metronome;
     - flags for review (odd meter, uncertain bar phase, low-confidence beats, free islands, guitar sections that failed their checks).
     - As built, `songcharter chart` writes a static preview after every build (`preview.py`: an overview of every
       part against its stem, tempo, sections and star power, and a page a minute, PNG) into the work folder's
       `preview/`, with its flags in `pipeline.json` and the overview's path in the summary [code].
  5. **Quick fixes** (critique G11): shift the downbeat by ±1 beat, nudge the global offset in ms, set the first beat.
     - These re-map the existing Expert notes by ticks without regenerating them.
     - Star power, activation lanes, sections, solos and the lower tiers depend on bar lines, so they are recomputed (seconds, not minutes [est.]).
     - An offset nudge also re-pads `song.ogg` and re-runs `verify_sync`.
     - ×2/÷2 and time-signature edits still re-run the note stages (minutes for guitar).
  6. **Export:**
     - `.zip`, with a note that it contains audio made from the recording and that sharing it is distribution;
     - **Install into Clone Hero:** find the songs folder, copy to a temp folder, rename, then tell the user to "Scan Songs". Offer the zip if Defender's Controlled Folder Access blocks the write. As built in v0.1 (M4-06, `clonehero.py`): the folder saved in `ui.json`, else `<Documents>\Clone Hero\Songs` with Documents asked of Windows' registry (OneDrive-moved too), else the friend types one; `settings.ini` and a portable `PlayerData` are not read. A copy into a hidden `.tmp` folder, then renames retried on EACCES, EBUSY and EPERM; an existing song gives 409, and only a folder of ours may be replaced: the older one is renamed aside, the new one into place, the older one moved to `replaced/`, and it is put back if Windows blocks the rename. Our own leftovers of a blocked replace are cleared by the song's next install, also when that finds the chart there already. A chart that failed its gate is never installed or exported.
       - **The folder Clone Hero reads** [code]: a folder given that is not named Songs and holds a Songs folder means that inner one (`clonehero.inner_songs`), which is saved and shown ("the Songs folder inside the one you gave"). A saved folder that is not there today (its drive is not connected) is asked about by its name, on the Done screen and in the rows, with "Try again"; Documents never stands in for it, or the song would go where the game does not look.
       - **What is there already** [code]: each install is recorded in `<home>/state/installed.json` (the chart's id, its song file, notes.chart's SHA-256, every file's). The same chart again, every file but report.json byte for byte, answers "It is in Clone Hero already": nothing asked, nothing written. The 409 has `relation`: `same`, an earlier chart of the same song file (its first 16 hex, from report.json's `pipeline.song`, or an older report's work folder), which can be replaced; `file`, a chart of another file of the same song (name and artist), replaced or kept beside; `other`, another song under the same folder name, or a folder songcharter did not make, which stays: "Keep both" puts ours beside it as "<name> (2)". `edited` says the chart there was changed since it was installed, and a replace that does not say it knows (`edited` in the request) is refused again. Replace is for the chart the question names; another one of that song file (a copy under his own name) goes with it only when nobody changed it for certain, else it stays and the answer says so. The lists' "In Clone Hero" comes from the record with one look at each recorded folder, never a walk through Songs (slow from WSL): gone once the folder or a file of the chart is, "changed by hand" once its notes.chart differs.
       - **A full drive** is a 507 that says so, for the install and the zip: no zip offered, and no word of security software.
       - **The same song under another name** (M5-13) [code]: our older chart of the song counts as the existing one too, as each folder at the top of Songs with our marks (charter `songcharter` and a `report.json`) whose song.ini has the same name and artist (compared without case, runs of spaces as one; `clonehero.older_charts`). M5-06 raised the library folder's name from 40 to 80 characters, so a song charted under v0.1.0 whose "Artist - Title" runs longer sits in Songs under v0.1.0's cut, and its re-chart would have been a second folder beside it, the song listed twice in Clone Hero [here, the release gate's advisor, reproduced on a made-up name]; a folder of ours the friend renamed is one too. The 409 names it (the page asks to replace the older chart; "Keep both" leaves it there), and the replace moves it to `replaced/` once the new chart is in place; one Windows will not let go stays, with a note that Clone Hero lists the song twice until it is deleted. A folder without our marks, a link, a hidden folder and another song of ours (a v0.1.0 cut two songs share) are never touched. The cost is a look at each folder in Songs, unmeasured on a large library under drvfs.
     - **Preview in Clone Hero:** `"Clone Hero.exe" --song <folder> --player Guitar,Expert` (documented CLI [doc, untested]). Not in v0.1.
     - **Open polish workspace:** the stems under non-reserved names (not `guitar.ogg`, `bass.ogg`, `drums.ogg` or any other name Clone Hero loads), kept out of the install and the zip (critique G11), plus a one-page Moonscraper guide and a "Re-check & re-install" button. Not in v0.1.
     - **Diagnostics bundle:** logs and `doctor.json`, with no audio (critique G11). One sentence says what is in it,
       the names of the songs charted lately among them, the same in the page's footer, the guide, the README and the
       command's last line (`diagnostics.HOLDS`). Without the user's name (v0.5.0's
       gate: the owner's check found it in the zip's paths, and the friend sends this zip to be read elsewhere): every
       file written into it, MANIFEST.txt too, has the Linux home (`Path.home()`) as `~` and a Windows profile's name
       as `<user>` in each spelling (`C:\Users\<user>`, its backslashes doubled as JSON writes them, forward slashes,
       `/mnt/c/Users/<user>`, `\\wsl.localhost\<distro>\home\<user>` and `\\wsl$\...`), the name found by a pattern
       on the paths, which runs over a shell's escapes too (an install's log begins with its command, shell-quoted:
       `O\'Up`, `Made\ Up`, `$'...\303\251'`, `wsl\$`) and stops at the next folder; a bare name
       elsewhere is not chased, and song and folder names stay. The guard and the manifest's
       sizes judge what is written (`diagnostics.scrub`, its docstring).
- **The update notice** (M5-07) [code; decided by the owner on 2026-11-05 over a one-click updater, M5-00 section 8]:
  after the first page is served (never on the startup path), a daemon thread runs `updates.check` once per server
  process. It asks GitHub's list of releases at most once a day (`<home>/state/update.json` keeps the answer; after a
  failure, an hour before the next try; `SONGCHARTER_OFFLINE=1` asks nothing), with only `songcharter/<version>` as
  its User-Agent. A release counts when it is not a draft and its tag is `v` and dotted integers: a pre-release
  counts (the friend is on one), a CI tag such as `-ci-<sha>` does not. When the newest is newer, the line is the
  guide's own, with install.sh's SHA-256 from that release's SHA256SUMS (without one, only the release page's link):
  `/api/status` carries `update` {"version", "line", "url", "news"}, and the page shows a box under the header with
  what is new (`news`: the lines under "What's new" in the release's notes, at most six, which `build.sh` puts there
  from `docs/CHANGES.md`; written as text, never as HTML), the line in a read-only box, a Copy button
  (`navigator.clipboard`, which localhost allows; on the fallback address it selects the line instead) and the release page; "Later" hides it for that page load. Nothing is downloaded or
  installed by the page, and charting never waits for it. CI's `75-update.sh` runs the update path: v0.1.0 built
  from its tag and installed with its guide's line, a chart, then the new version's line over it (only install.sh
  and the app's tarball fetched; the work cache reused), the notice against a releases JSON of its own, and a
  reinstall after an uninstall.
- **The version and the old server, after an update** (M5-12) [code]. The notice compares the release with the
  app's `__version__`, so the two must agree: `packaging/release/build.sh <version>` stops (exit 2, before writing
  anything) unless the version's dotted-integer part is HEAD's `__version__` and pyproject.toml's version (a suffix,
  CI's `-ci-<sha>`, may follow), and unless the newest entry of `docs/CHANGES.md` is that version's ("Next", work
  that is not out yet, will do for a suffixed build). A v0.2.0 built from a tree that said 0.1.0 would have told the friend "0.2.0 is
  out (you have 0.1.0)" on every start, and its line would have reinstalled the same build [here, the release
  review]. The notice's words are the guide's, "close the songcharter window" (the page's "this window" read as the
  browser). And `songcharter ui` reuses a running server only of its own version: after an update with the old
  server's window left open, the launch would otherwise open the old version's page, still saying the update is out;
  instead it opens nothing and stops with exit 2, saying which version runs and to close the songcharter window. No
  request stops a server (and it may be running a chart), so it is not stopped from here.
- **No update under a running songcharter** (M5-13) [code]. install.sh's step 6 deletes the older `app/<version>`
  and step 7 re-syncs `runtime/env`, the environment the old page server runs from, perhaps while it charts: a chart
  started from the old page then would import the new code into the old server [here, the release gate's advisor,
  from the code]. So before step 6, the first step that changes anything, a songcharter server answering
  `/api/hello` on 127.0.0.1 at `songcharter ui`'s ports (8765-8784, v0.1.0's too; any version, a reinstall of the
  same one included) stops the install with exit 2 and "songcharter <version> is still running (port <n>): close
  the songcharter window first, then paste the line again. Nothing was changed." The probe is bash's `/dev/tcp`
  (no curl needed), 3 s a port; a closed port refuses at once. `75-update.sh` pastes the new line once while
  v0.1.0's page runs (refused, only install.sh fetched, `app/` as it was), then with that page stopped.
- **The progress and Done screens' quick wins** (M7-10, items 1-4, 11 and 12 of the second model's review of the
  page, docs/reports/m7-ui-review.md) [code]:
  - **How long it usually takes:** a line under the progress screen's title, "Usually about 4 to 14 minutes for a song
    of this length (4:01), with 4 guitar takes on the GPU. That is an estimate: a dense song takes longer, as the
    guitar's time grows with the notes it writes." The upload reads the song's length from ffmpeg's header
    (`ui/estimate.py`, `duration`: the container's own line, indented two spaces, never a tag's text, which ffmpeg
    prints before it and which a downloaded song's description can fill with "Duration: 1:00:00" [here, the v0.4.0
    gate]), and the job gets its range as it starts (`estimate.for_job`: the options' device, else the doctor
    summary's; the takes as `pipeline.guitar_takes` sets them, one on the CPU where the doctor found autochart's CUDA
    provider missing). The model: every stage but the guitar a fixed part and a rate per second; the guitar its first
    take's own separation (a rate per second), then for each take its own start (0 to 10 s [est.]: the 5070's later
    takes show no fixed part on songs of 3 minutes or more, but no shorter song was measured) and k·d², d the length
    in seconds, as a take's time grows with the notes it has written (the test song against Creep, at about the same
    notes a second: 4.8x the time a later take and 4.5x for all four, for 1.7x the length, whose square is 2.9 [here,
    the takes experiment's table; corrected at the v0.4.0 gate: this said 2.8x, Creep's own ratio of 4 takes to 1].
    That pair grows faster than the square, which k's range takes up; the experiment's five ordinary songs fit d to
    the 1.9th, and d to the 2.4th with the owner's three). The rates' low and high values are where the measured
    ordinary songs fell: on the owner's 5070, the takes experiment's seven songs and four of his own job logs (the
    eight ordinary ones inside; Kimochi Warui, Lucretia and a dense 7:19 song above it); on the dev CPU, the golden
    runs' cold builds (11 of 14 inside; Lucretia's two and one slow build above). **The GPU's high rates are the
    5070's times 1.35** for the friend's 4070, until M4-08 part B times his PC: it has about 25 % less memory
    bandwidth (504 against 672 GB/s), which bounds a transcriber that writes one token at a time [inference, M7-10's
    review]; Kimochi Warui then falls inside too. The v0.4.0 gate widened two parts' ranges to the runs they had
    missed: the first take's own separation and timing to 0.07-0.19 s a second (All the Small Things' 0.074, Drunk
    Drivers' 0.187) and the preview to 5 s + 0.01-0.05 s a second (the test song's 11 s). The page's minutes for a 4-
    and a 9-minute song stayed as they were, but for the 9-minute song's 1 take on the GPU (6 to 20, now 5 to 21). **A
    song much longer than 9 minutes** may pass the high end on the 4070: the owner's 9:05 song's 4 takes are 95 % of
    the 5070's own high end, and along d to the 2.4th a 4070 1.35x as slow passes the page's high end from about 10
    minutes (on the 5070 it holds to 20) [inference, the v0.4.0 gate]; M4-08 part B or the friend's first long song
    will tell. For a 4-minute song the page says 2 to 7 minutes with the GPU's default of 1 take, 4 to 14 with "Best
    chart"'s 4, 6 to 11 on the CPU, and the guide the same. Not counted: the caches (a song charted before goes
    faster) and the lyrics' first download. Its evidence is in the module's docstring, and tests/test_ui_estimate.py
    checks the rates against those runs and the 4070's margin. The estimate is for a look: a bug in it is logged, and
    the chart starts without one.
  - **The end above the fold:** the stage rows fold into one line ("Charted in 12 min 43 s", a `<details>`, left
    open after an error to show where it stopped), and the Done screen scrolls to the top of the window, again once
    its results are in. Under "Ready" comes "Play it" (Install into Clone Hero, Another folder, the zip), then the
    album art, the lyrics' line, the preview with its flags, and Listen; the build's report (the engines' lines) is
    folded in a `<details>`, open when the check failed. In Chromium at 1280x860 [here, a stand-in server on a golden
    folder], "Ready" is at the window's top (y=17) and the install button at y=180 (the review: the Done screen began
    at y=1025).
  - **The tab's title** says the stage ("Separate the instruments - songcharter"), the take ("Guitar: take 3 of 4 -
    songcharter") and the end ("Ready - songcharter"), for a tab in the background. The favicon is a note gem, an
    SVG `data:` image (the CSP's img-src allows data:, and the package ships only the page's .html, .js and .css).
  - **A screen wake lock** while a chart runs (`navigator.wakeLock.request("screen")`), asked for again when the tab
    is back in view (the browser lets it go while the tab is hidden) and let go at the end. Where the API is missing
    or refuses, nothing happens; at the fallback address it is always missing, as that address is not a secure
    context, so the guide's "sleep: Never" stays. A sentence on the progress screen: keep the songcharter
    window open (closing it stops the chart); the tab may close, and songcharter started again from the Start menu
    opens the running server's page, which reattaches. **A chart whose songcharter is gone** (its window
    closed mid-chart: its events answer 404 from a songcharter started since, or nothing answers 10 times in a row,
    2 s apart; a working reconnect starts the count again) ends on the page as a cancel does: "songcharter stopped"
    (since M8-04, "songcharter is not answering" and the tab "Not answering" when nothing answers), what to do, the
    lock let go, the tab's title "Stopped", the update notice back (M7-10's review: the page had held
    the screen awake for good). When nothing answers, the window may still be open: the page can lose the server
    for 20 s while the chart runs on (localhost after the PC sleeps or wakes), and a song dropped again would get
    "a chart is running already". So that text says to reload first, which reattaches: "songcharter is not
    answering. If the songcharter window is still open, reload this page (press F5) to follow the chart. If the window was
    closed, which stops the chart, start songcharter again from the Start menu, then ..." (the v0.4.0 gate's
    advisor). Since M8-10 a closed window puts the charting song back to waiting at the top of the list, paused for
    Carry on, and a song dropped again was queued behind it, so following the old "chart the song again" charted it
    twice (the v0.5.0 review's install-01). Now both texts say "reload this page (press F5) and press Carry on: the
    song waits at the top of the list, and what it had worked out is kept, so it goes faster"; "songcharter stopped"
    says it only when the list the songcharter started since answers has that song waiting (by its name), and
    "Chart the song again" otherwise. The queue also refuses a song whose upload is already waiting or charting:
    "This song is already in the list: it is charting now." (or "it is charted in its turn.", or, paused, "press
    Carry on to chart it."); a finished song may be charted again. The form's errors sit under it, a screen below
    the top "Chart it" at 700 px, so they are scrolled into view (centred) when shown.
  - **The drop zone** opened the file chooser on Enter or Space (it had a tab stop and no key handler; since then its
    button is the keyboard's stop: "The page keeps what he is looking at", below), and **the update notice** is hidden
    while a chart runs (its line says to close the songcharter window, which would stop the chart) and shown again at
    its end.
  - Left for a UI pass after v0.4 (M5-99): the review's items 5-10 (the quick or best choice among them), and a
    finer estimate from the last charts' stage times. Items 5-8 and 10 and the gate's two notes are M8-04 (below);
    item 9, the queue, is M8-10 after its design note (docs/work-orders/M8-10-queue.md, "Design").
- **The UI pass after v0.4** (M8-04: the second model's review's items 5-8 and 10, and the v0.4.0 gate's two notes)
  [code]:
  - **The built folder:** the Done screen's sentence names the song by its folder's name (since then by its own
    title and artist, below), not the Linux path he cannot open; a build that failed its check is named
    without its ".failed". Under it, **Open folder** (`POST /api/open {"what": "built"}`: the server opens its own
    current result's folder, a failed one too, which is for a look; no path is read from the request), before an
    install too, with the folder's Windows form (`\\wsl.localhost\...`) only as the button's hover text. A folder
    that has gone is refused by the song's name ("<name>'s folder is not there any more: it was moved or deleted"),
    and the refusal is cleared when a later open is asked.
  - **The chart it replaced** [tests/test_keep_earlier.py]: when a song charted again took the place of a chart with
    other notes, or one somebody changed a file of, that chart is in `replaced/` (§2.13), and the Done screen says
    "Your earlier chart of this song was kept." with **Open** (`POST /api/open {"what": "earlier"}`); a chart that
    failed its check replaces only an earlier failed one, and the line says that. The options say beforehand when files
    in the folder it would replace were changed (the upload's answer, `edited`; nothing for an older version's chart,
    where that is not known). A cancel or a crash after the swap (the preview runs after it) puts the earlier chart back
    (`jobs.put_back`). The new one is deleted after a cancel, but goes into `replaced/` when somebody changed it
    meanwhile, or when it had passed its check and the chart then crashed (killed for memory in the preview, say), which
    the error's text says. If songcharter itself is killed at that moment, its next start does the same as a cancel
    (`stop_orphan`, by chart.pid's `earlier`). The song's work folder then holds the preview of the chart that went, so
    that preview is deleted and Look is not offered until the song is charted again.
  - **Flags to pictures and sound:** the results carry each flag's part, start and page (`flag_at`: the start read
    from the flag's own text, `preview.Flag`'s "m:ss.s"; the page `floor(start / 60) + 1`, 60 s being
    `preview.render_pages`' default page, which the pipeline uses, kept among the pages there are, so a flag on a
    page's edge is on the next page and one past the last on the last; a page the preview lacks gets no link). In
    "Worth a look" each flag's start is a link to its page, and the overview and the pages open in a lightbox, titled
    "Overview" or "Page N of M" (M the pages alone): one `<dialog>` opened modal (Escape closes it,
    the browser's own; the arrow keys go to the page before or after; a click beside the picture or Close puts it
    away; a ctrl- or middle-click still opens the picture in a new tab), with nothing added to the CSP. **Listen
    here** on a flag whose part the chart has sets the Listen box to that part on Expert and plays the render from a
    second before the flag's start (`audio.currentTime`, set again once the file's length is known).
  - **The Songs folder:** `/api/clonehero` gives `guess` (`<Documents>\Clone Hero\Songs` in Windows' form) whether
    or not a folder is found (`clonehero.describe` gives it only when none is), and when none is found the field
    holds it with a sentence saying it is a guess and that no folder is there; when the folder he gave is not there
    today, the screen names that one instead (`missing`), with "Try again" and "Another folder". Nothing is read from Clone Hero's own
    settings (M8-00 section 7: their keys are unverified).
  - **Best or Quick** (since 0.6.0 with "The one from 0.5" only, as New makes one take): "Chart it" at the top of the
    options as well as at the end. On a PC that charts the guitar on the GPU (the doctor summary's device CUDA, the guitar not found on the CPU), a two-way choice: "Best chart (4
    guitar takes, about N to M minutes)" and "Quick chart (1 take, about N to M minutes)", each `estimate.for_job`'s
    range for this song with the other options at their defaults (the upload's `choices`); elsewhere a line, "This
    PC charts the guitar on the CPU, so it makes 1 guitar take: about N to M minutes for this song." The choice only
    fills the Guitar takes box (Best: empty, the default; Quick: 1), so the options sent are what they were for each
    (Best the defaults, Quick `--takes=1`), and a number typed in the box checks the matching choice, or neither.
    Since the owner's decision of 2026-11-09 (1 take by default on every device, §2.7) Quick comes first and is the
    default: "Quick chart (1 guitar take, about N to M minutes)" checked, its box empty (the defaults), and "Best
    chart (4 guitar takes, about N to M minutes): slower, and only sometimes better", which fills the box with 4
    (`--takes=4`); the upload's `quick` is the defaults' range and `best` 4 takes' (null off the GPU), and the CPU's
    line gives `quick`'s minutes.
    The takes box, the device and "Make a preview" are under a folded "More options"; Lyrics and Pictures are folded
    each in a `<details>` of their own.
  - **The time left after the first take** (the gate's note; `estimate.remaining`, no change to `pipeline.py`): the
    `take` event comes as each take starts with no seconds, and jobs.py stamps every event with `at`, so the first
    take's time is `at` of the second take's event less the first's (the v0.4.0 advisor's finding 5). From the second
    take's start: the takes left (that one and the rest) at the first take's time less its own separation and
    timing at the low end (`GUITAR_ONCE`'s high rate times the song's length) and at the first take's time itself at
    the high end, as the events do not say whether autochart's cache held take 1's separation (a song charted again
    after a cancel; taking it off put the 9:05 song's range at 1182-1543 s against about 1636 s left, the review's
    F3); nothing off when the cache answered take 1 itself; plus the stages after the guitar at their rates: the
    build, the stems when saved, and the preview. The build was 0.5-5 s and 0.025-0.08 s a second (`ASSEMBLE_ONE`
    now), from the test song's 16 and 17.2 s, Take Me Out's 19.3 s and CI's clip, all one-file builds; M8-12's split
    audio, the default, about doubled it (three more encodes, and the four files decoded back for the gate), so
    creep's 35.1 s was over the high end's 24.2 s and the time left ran out before the build ended (the v0.5.0
    review). `ASSEMBLE` is now the split build's, 0.5-5 s and 0.05-0.16 s a second: the golden runs at v0.5.0's
    candidate built the seven songs split in 25.8 s (2:55) to 59.8 s (6:52) on this CPU, 0.135-0.150 s a second,
    every level [here, each run's pipeline.json], and creep in 35.1 s (M8-12, Expert only); the one-file rate stays
    for "One audio file" (the estimate's `audio`), which the golden set's kept one-file builds (10.5-29.6 s, 0.060-0.072
    s a second) and M8-12's creep (17.1 s) fall inside. "Save the stems" adds 0.5-2 s and 0.01-0.04 s a second when the
    plan has it (creep's 4.3 s) [est.]. The whole chart's estimate is unchanged: its other stages' range already held
    the split build (0.52-0.57 s a second for the decode, drums, bass, sections and build on this CPU). A 1-take
    chart has only the guitar's `stage_end`, after which the stages after it alone. None after a take was run again
    on the CPU. The job's snapshot carries it (`remaining`); the page asks for it at a take and at the guitar's end,
    and counts it down on the server's clock: "About 8 to 13 more minutes, from how long the first guitar take
    took.", the first estimate struck through above it, "Nearly done, or taking longer than estimated." past its high
    end; a later take or the guitar's end asks again, so after the guitar the stages after it alone. On the test
    song's takes on the 5070 (264, 224, 164, 187 s) it gives 505-889 s at take 2's start (495-856 s with the
    one-file rates) against the 602 s they and a one-file build and the preview took, about 618 s with a split
    build [est.] [here, tests/test_ui_estimate.py]; on the owner's 9:05 song (2173 s for its 4 takes, split with the
    ordinary songs' mean first-take part) 1408-1914 s against 1577 s of later takes and a build. After the guitar on
    creep (4:00, this CPU) it gives 19.9-60.4 s against M8-12's 35.1 s build and about 12 s of preview (13.9-41.2 s
    before).
  - **The not-answering heading** (the gate's note): when nothing answers, the heading is "songcharter is not
    answering" and the tab "Not answering"; a 404 from a songcharter started since keeps "songcharter stopped".
  - In Chromium at 1280x860 and 700 px, light and dark [here, a stand-in server on a golden folder, M7-10's route]:
    the options page is 1536 px tall with its folds closed (the review: about 2,000), Best and Quick read "about 4 to
    14" and "about 2 to 7 minutes" for a 4:01 song on a GPU summary; "Ready" at y=17, Open folder at y=107 and "Play
    it" from y=154; a flag's page in the lightbox fills the window; Listen here plays from 0:59 for a flag at 0:59.9.
    No console errors.
- **The queue** (M8-10, from M8-04's design note and the orchestrator's decision in `docs/work-orders/M8-10-queue.md`)
  [code]: the owner's ask, about ten songs loaded before an evening out and charted by the time he is back.
  - **The server runs it** (`jobs.Queue`), not the page: `POST /api/jobs` adds a song, whose options are checked at
    once, and `Jobs.on_end` starts the next waiting song when a chart ends or is cancelled, so a closed, hidden or
    disconnected tab never stops the evening. Still one child process group at a time (a chart's tree peaked at
    10.1 GB on the test song, M8-00 section 6); a test with a stand-in child that records its start and end shows
    the runs never overlap.
  - **queue.json** (`<home>/state/`, written whole through a temporary file) keeps each song's upload id, its options
    with the pictures as upload ids, its estimate, its state (waiting, charting, ready, check_failed, not_finished,
    cancelled) and a finished song's closing event, never lyrics; at most 20 waiting songs and the last 50 finished
    ones. The uploads it names are kept past the 7 days' pruning until their song is charted or removed.
  - **A restart waits for a click:** closing the window kills the chart's tree as before, and its song goes back to
    waiting at the top (its stages and takes stay in the work cache); started again, songcharter pauses the list
    ("3 songs were waiting when songcharter closed") with Carry on and Clear the list, so opening it later to
    install one song never starts a 10 GB chart under a game. A server killed outright (SIGKILL, a crash) cannot
    clean up, and its chart, in a session of its own, ran on under init, so Carry on started a second chart on the
    same work folder (a second advisor's finding 7). `<home>/state/chart.pid` names the running chart (its pid,
    which is its process group's, and its start time from /proc), its server (pid and start time) and, once the build
    has replaced a chart, where that one went, from its start to its end, and the next start, once its port is bound,
    stops that group only while its leader is the process named (a pid used again is never touched) and its server is
    gone: a start that missed a live songcharter (slow to answer its hello, or on another --port) and cannot bind never
    touches that one's chart (the re-review's R1). A chart
    killed before its engine leaves a group without its leader, which that start check missed: it is stopped too, when
    a member is in the session the chart led and has the chart's job id in its environment (`SONGCHARTER_JOB`), so a
    number given out again is never signalled. A tab left open can ask for Carry on as soon as the port answers, while
    that chart takes up to 5 s to die: every request that touches the list waits until it is gone (`Queue.held`), or a
    second chart of the song would start beside it. A parent-death signal (PR_SET_PDEATHSIG) was not used: it follows the
    thread that started the child, and charts start from request and queue threads that end at once.
  - **Cancel** ends the charting song only, and the next starts; **Pause after this song** lets it finish and starts
    none; a waiting song has **Remove**; no reordering. **Two songs in a row that do not finish** (exit 2 or 3,
    killed, or one whose file is gone) pause the list, as exit 2 is often the machine; a failed check is a finished
    chart, and a song file that cannot be read (below), or a song the new engine finds no beat or no notes in, says
    nothing about the machine (the error's kind "song"): none of these counts.
    **The disk** is measured before each song the queue starts itself (`device.refresh_disk`), and under
    doctor's 6 GB the list pauses with "C: is nearly full ...": the cache keeps every work folder used in the last
    24 hours whatever its 5 GB budget, so an evening of 10 songs keeps about 7-12 GB (the rule for a queue's own
    finished songs is `cache.py`'s, a follow-up).
  - **Nothing left behind** [code, tests]: a chart that the system killed (the memory killer takes one process, not the
    group) left its engine running with its gigabytes, and the next song started beside it. Now what is left of the
    group is stopped as the chart exits, before its end state is set, and before the chart itself is reaped, while its
    number, the group's, cannot be another program's (`proc.Tree.end`). A chart whose result or error is out and that
    never exits held the list for good: it gets 30 s, then its tree is killed, and the song keeps its result.
  - **One server a home** [code, tests]: two starts at one moment (a double click on the shortcut), or one with another
    --port, made two servers on one `queue.json`, two charts at once, and each lost the other's list. A server holds an
    flock on `<home>/state/server.lock` until its process ends. A start that does not get it asks the address in the
    file, for up to 10 s, and opens that page; one that is stopping is waited for; one that never answers is said:
    "songcharter is running but does not answer: close its window, then start it again. No such window? Restart the
    PC". The lock is the kernel's, so
    a killed server leaves none, and nothing else looks at it, so uninstall and an update go on. The price: a server
    that hangs now stops a second start until its window is closed. /api/hello no longer goes through a proxy that the
    PC has set, which hid the running server.
  - **A paused window** [code, a terminal of the test's own]: Ctrl+S, or text selected in the window, stopped the
    server's next line, and with it the log's lock, every page request and the list. The lines go to the terminal by a
    handle of its own that does not wait, and one the window does not take is left out (the log file has it); stdout
    itself is shared with the launcher and stays as it was. Ctrl+S is also switched off while songcharter runs. Not
    tried in Windows Terminal itself.
  - **Try again** [code, tests]: a song that did not finish has it on its row and on its Done screen ("Chart it again"
    after a Cancel). Before it, the only way was to drop the file again, with the title and every option typed again,
    at the end of the list. `POST /api/queue/retry` takes the entry's id alone and reads its options and its uploads
    from the queue's own record, so it works after a restart too, and the entry keeps its id and place: a second press
    (a double click) finds it waiting or charting and is refused, so one retry is made. With nothing charting it
    starts at once, whatever the pause, as he asked for this song. It lifts a pause that failures or a full disk made
    (the disk measured again first), and the rest of the list follows; a pause of his own or a restart's stays. While
    another song charts, it waits in its place. A pasted song text is deleted once its chart has read it, so a song
    that had one asks for it again, or goes on without. "Try again on the CPU" is offered only when the closing event
    says the graphics card failed (`kind: "gpu"`), never after a kill for memory, which the CPU would meet too. With
    the song file gone (7 days, or deleted), the page asks for it and charts it with the old options; while the
    form for another song is open, or its upload runs, that stays, and the row says to chart it first. A chart that
    failed its check has no Try again: the same song and options make the same chart.
  - **A song file that cannot be read** [here, ffmpeg 6.1.1, made-up files; code, tests] is refused at the drop, in
    plain words ("... it may be damaged or copy-protected. Try another copy of it."): the server decodes the first 10 s
    and measures the sound that comes out. An exit code does not tell: ffmpeg ends 0 on a FLAC whose sound is noise,
    with nothing decoded, and ffmpeg 9 (the one a PC without its own gets) ends 69 on an M4A whose first 8 s are gone and
    whose rest plays. MP3, FLAC, OGG and M4A files with a few damaged spots still gave 5 s or more of the 10, and
    pass. A file damaged further in fails in the decode stage, whose errors carry `kind: "song"`; that song does not
    count towards the pause, so two bad files no longer stop the three good ones behind them for the night. What
    ffmpeg says of the PC itself (a disk error, no memory left, no permission, too many open files: `audio.pc_failed`)
    is not the song's: the drop takes the file, and in the decode stage it keeps its own kind, and counts. Some files
    with a damaged header read so too (of about 1,200 made for it, in two runs: 3 to 8 "no memory left", and with
    ffmpeg 6.1.1 up to 14 "a disk error", all FLAC or AIFF): they are taken at the drop and fail in the chart. One
    under 4 KB is never the PC's.
  - **A disk that fails, and a bug** [code, tests]: a song that cannot start because the disk is full (507) or cannot be
    written (500) says so in plain words, with what to do, instead of "internal error". A bug while the next song starts
    pauses the list with "songcharter had a problem starting the next song", so Carry on is there to press; before, the
    list stood still with nothing said. A title with half a character in it is refused when the song is added.
  - **Lyrics only for a song that starts at once** (refused beside the box, and by the server, for a song that would
    wait): they stay a memory file for the seconds before the child reads them, never hours. The lyrics rule
    (`docs/work-orders/M4-10-lyrics.md`) would let the app keep a waiting song's pasted text in `<home>/state/` until
    that song is charted, then delete it, never in the diagnostics, a log or a report; the queue does not use that yet.
  - **Routes by job id:** results, preview, art, Listen, install and the zip take `/api/jobs/<id>/...` beside
    `current`, from the current job or the queue's record of a finished one (after a restart too), so a finished
    song's Install and Look work while the next charts. A finished song that leaves the list (Clear the list,
    Remove, the trim past the last 50) is found by its job id through its chart in the library (the server keeps
    its result folder's library id for its life, `Queue.dropped_chart`; never a path from the page), so a Look still
    open on it keeps its preview, Install, Open folder and Listen (the v0.5.0 review's correct-1: they answered 404
    and "no finished chart yet").
  - **The events by job id** (the v0.5.0 review's correct-2): the page follows `/api/jobs/<id>/events` for the job
    it attached to, not `current`. The stream's ids are bare indexes, and the server now starts the next song by
    itself: a page whose connection dropped while one song ended and the next started resumed the next song's
    events from the old song's index, as the old song's (its plan and early stages skipped, its result shown as the
    old song's, and Cancel naming the old song, 409). By id, a reconnect resumes within that job only, and once it
    has ended and is no longer current its closing event alone comes, so the page ends it as usual and follows the
    next song from its first event. Chosen over an id that names the job in each event, which needs a format both
    sides parse and the page to compare: the per-job stream changes one URL on the page and gives it the end it
    missed.
  - **The page:** a drop (or a choice) of several songs uploads them in turn into one shared form (Best or Quick and
    More options; a song's own fields, lyrics and pictures only for a drop of one). The list sits under the progress
    screen: each song's state, Install and Look (its own Done screen) when finished, Remove while it waits, the
    pause's banner with Carry on, and "All 6 songs: about 1 h 10 min to 3 h 20 min more" (the waiting songs' ranges
    with the charting song's time left). The tab's title reads "2 of 6: Guitar: take 3 of 4" and, at the end, "6
    ready" or "5 ready, 1 did not finish"; the wake lock is held across songs, and the page says to leave the tab in
    front or set sleep to Never; the update notice waits for the list to empty. The wake lock holds only while the
    tab is in front, so nothing kept the PC awake for an evening (the v0.5.0 advisor's finding 7): with 2 or more
    songs this evening and one still to chart, a plain line under the list says "Keep your PC awake while these
    chart: in Windows Settings, set Sleep to Never for now.", and the guide says the same. Windows' own keep-awake
    call stays a later option (below). "Chart another song" became "Add a
    song", and the progress screen has an "Add songs" strip.
  - In Chromium at 1280x860 and 700 px, light and dark [here, the real App, Jobs and Queue with a stand-in chart
    program and made-up songs]: two songs dropped at once share one form ("2 songs, charted one after the other",
    "Best charts (4 guitar takes)", "Chart them"); the first charts as "1 of 2: Guitar: take 1 of 4", the list under
    it with the second waiting (Remove) and "All 2 songs: about 6 min to 24 min more"; when it ends the page follows
    the second ("2 of 2"), the first Ready with Install and Look, and Look shows its Done screen with "Back to the
    chart"; at the end "2 ready". A window closed mid-song and songcharter started again: "1 song was waiting when
    songcharter closed" with Carry on and Clear the list, and Carry on charts it. On this machine (under 6 GB free)
    the real disk check paused the list at once, "WSL's disk is nearly full", until the stand-in was given a made-up
    disk. No console errors but the one connection the server's restart reset.
  - **Left for later:** "Your charts" (the library's list, its own order: M8-13, below), lyrics held in memory for a
    waiting song, "Chart next", and Windows' own keep-awake call (a check under Smart App Control first).
- **The stems and the audio** (M8-12) [code]: the options' **Audio** box, unfolded under Guitar: "One audio file: the
  music does not drop out on a miss" (off: the split audio of §2.13, with a line on why a part's sound stops) and
  "Also save the separated instruments (stems)" (off), whose line says what they are, how much disk they take for
  the song's length (or the songs' together, in the shared form; §2.2's estimate, about 0.8 MB a second) and that
  piano and "other" come out the least clean. Both are per song, like the other options: the shared form carries
  them and queue.json keeps them for a waiting song. The Done screen of a run with the stems has "The instruments"
  (outside "Play it", so a chart that failed its check has it too): their count, size and folder, and "Download the
  stems", a zip of "<song> (stems)" stored without compression (`POST /api/jobs/<ref>/export/stems`), deleted from
  exports/ once it is sent (a ~190 MB copy otherwise stayed in WSL each time; M8-12's review). The stems
  stage shows as "Save the stems" in the progress. Listen and the preview read a split folder's files summed.
- **Your charts** (M8-13, from M8-10's design note, part D, `docs/work-orders/M8-13-your-charts.md`) [code]: the queue
  lists one evening's songs; every chart the page has made stays in `<home>/library/<16 hex>/<name>/`, so a chart
  from last week comes back onto the page as a read of it, for an Install into a new Clone Hero folder (or after a
  song was deleted there), an Open, or its stems.
  - **The read** (`jobs.library`, `GET /api/library`): the folders that hold a report.json, newest first by
    report.json's time (it records none of its own: the file's modification time, which assemble writes last), each
    with the song.ini's name and artist (the folder's name without them), the gate's verdict, the audio (report.json's
    `audio_files`: one file or split; an earlier build's by the files there), whether its " (stems)" folder is beside
    it with .flac files, and **Look**: the song's work folder is still in the cache (`cache.by_key` by the upload's
    16 hex, which is the song file's key) and its pipeline.json names this folder as its last chart. A chart of the
    same song made later with other options takes that work folder, and its preview, lyrics counts and pictures with
    it, so the earlier chart is then listed without Look rather than shown another chart's record [decision]. The
    queue's Look on an earlier song of the list keeps its button, since its Done screen (the result, Install, the
    zip, Listen, which renders the chart's own folder) is still its own, but the same comparison
    (`jobs.last_chart_is`, `server.later_chart`) reads it as having no record: "No preview: it went with a later
    chart of this song (Look at that one in Your charts)", its preview's pictures answer 404, and none of the later
    chart's lyrics counts, art source or stems' why (v0.5.0's gate) [code]. A
    folder whose report.json cannot be read is listed by its name as "Can't be read", never hidden; a folder without
    one (the stems folder, assemble's staging, anything else) is not a chart.
  - **Ids, not paths:** a chart's id is `<16 hex>:<its folder's name>` (a safe name has no ":"), percent-encoded in a
    URL, and the server finds it among the folders the read lists (`jobs.find_chart`), never joining it into a path.
    The id is a job id to the routes by id (`jobs.Charted`: a `result` made from the folder), so Install with its 409
    asking to replace, Open (`/api/open {"what": "built", "job"}`), Download the stems, the zip, the results, the
    preview and Listen are M8-10's and M8-12's routes behind the same guards (Host; Origin and `X-Songcharter` on
    every POST). `/api/open`'s `job`, when given, must be such an id: a path or anything else is refused (400), no
    longer read as the current chart.
  - **The page:** "Your charts (n)" under the drop zone and the queue, with the start, progress and Done screens (not
    over the options being filled); open with up to 6 charts, folded beyond, on every read (so an empty library at
    load does not leave his first chart folded) until he opens or folds it himself, which is then kept (never folded
    over a field of it that he is typing in: the first read after he has left the field folds it), and a "Your
    charts" button on the Done screen and under the queue's list that opens it and scrolls to it. Each chart: its
    name and artist, "Passed its check", "Did not pass its check: kept for a look,
    not for Clone Hero" or "Can't be read", the date, "one audio file" or "a sound file per instrument", "stems
    saved"; Install (a chart that passed), Open, Download the stems (when saved) and Look (its own Done screen, while
    its work folder is kept), with a line that without Look nothing is lost and one that nothing is deleted from
    the page (Open shows the folder, where he can delete a chart in Windows). The list is read at the start and when
    the queue's list changes (a song that ended is a new chart), and when the tab is back in front. A chart
    deleted in Windows after the list was read answers Install, Open and the zips in M8-04's words ("<name>'s folder
    is not there any more: it was moved or deleted"), said above the list, which is read again (M8-13's review).
  - In Chromium at 1280x860 and 700 px, light and dark [here, the real App on a made-up library of 3, then 8, charts
    with a made-up preview]: 3 charts open, 8 folded as "Your charts (8)"; a second Install asked "First Song is in
    Clone Hero already, from an earlier chart. Replace the older chart?" and replaced it; Look showed the chart's
    Done screen with its preview, flags, Listen and stems; no horizontal scroll at 700 px. The one console line was
    Chromium's own for the 409 the replace question rests on; no script error.
- **Two engines for guitar and bass** (the new engine's order 5) [code]: "New" (`fretformer3`) and "The one from 0.5"
  (`fretformer2`), one choice for both parts, at the top of the options.
  - **Which comes first** is `remembered.FIRST_ENGINE`, one line; the new one since 0.6.0 (§2.7). The
    page as written ticks neither: the upload's answer says which. A request that names no engine (a page from before there
    were two, an old queue's song) is the old one's whatever that line says. `remembered.TAKES_ENGINES` holds those that have
    Quick and Best and the "Guitar takes" box.
  - **Without its files** "New" is there and cannot be ticked, and a line says why and the one thing to do
    (`App.new_engine`, which asks `fretformer3.ready`): the end of what the install wrote in runtime.json's `warnings`,
    which doctor shows as a note, so the two never ask for different things (a full disk, or a file its publisher took down,
    where there is nothing to do); else the install line. One chosen before falls back to the old one, and is kept.
  - **With the drums alone** the choice is grey and stays in its place, as it stands above the ticks; no engine is sent.
  - **Another chart, not the same one** (`App.placed`): a song sent again replaces the chart that the form made with its
    engine before, and never a version that "Chart it differently" added (`jobs.form_seed`): version 1, also where that was
    deleted in Windows, as before there were two engines. Where the other engine has version 1, it gets the song's next
    number, in `v<N>/`, under the first chart's folder name, so both install into one Clone Hero folder; versions.json
    keeps which number that was. Waiting songs count as the charts they will be. So the queue's rule (the same upload and
    seed are "already in the list") holds as it is.
  - **Chart it differently** goes by the chart's own engine; where the other one is possible too, or the chart's own is
    not, a panel asks which first (`jobs.again_engines`). The old one again moves only the guitar, so a chart of its own
    without one is offered New alone. The other engine is asked for every part the song was asked for, also those the
    first one heard nothing in (`jobs.silent_parts`, from the report's `pipeline.asked`; for an older chart from the
    engines that ran, and for a later version by 0.5.1, which forgot such a part, from its engine's earlier versions of the
    song: `jobs.heard`; a chart from 0.4 does not say), and the panel says it tries them; the same one only for
    the parts it found, with the others recorded in the new version (`--unheard`), so that the other engine is asked for
    them from there too, and from a version that failed. So a chart left with the drums alone, because its engine heard
    no guitar and no bass, can go to the other one; drums that were asked for alone cannot. An engine that heard nothing in a
    part in any version of the song, and has it in none, has tried it (`heard_none`): the panel no longer says that it
    tries that part, and a drums-only chart whose missing parts both have tried has no button, but the sentence "Neither
    engine heard a guitar or a bass in this song" (`jobs.offered_engines`: only what is offered; the server refuses no more
    than before).
  - **When the new engine cannot,** its error names the old one where that is the way on, and the song's row and Done
    screen then have "Chart it with the one from 0.5" before Try again (`jobs.other_engine`).
  - **Try again,** with that button or without an engine named, keeps the song's version unless a chart by the engine
    that is not charting now is there, or waits to be: then it is another chart, as above, and that one stays. (A first
    try that failed or was cancelled leaves no chart, so the other engine's song took its version.)
  - **Which engine made a chart** is said of every chart: in Your charts, on the Done screen and in the list, there also
    of a song that waits. (It was said only where a song had a chart by each; with a new default, a person who sees
    nothing cannot tell whose chart he plays.) A chart of the drums alone names none.
  - **What the graphics card does,** the header's second line: with New, the instruments and the drums; the guitar only with
    the one from 0.5. "guitar on the GPU", which it said until 0.5.1, is true of that one alone. In CPU mode there is no
    second line: the first says it.
  - **Which build this is:** the page's foot and doctor say the version and the first ten digits of the commit it was built
    from (`songcharter.BUILD`, which `git archive` fills in: `.gitattributes`). The update notice compares versions only,
    so nothing else tells a candidate from the release of its version. A checkout has none.
  - **Its time** (`estimate.NEW_FIRST`, `NEW_LATER`): linear in the song's length, from one machine's runs, so wide, and
    called a first estimate. From a fifth of its `progress` share on, the time left comes from its own pace on this PC,
    asked for again at every tenth.
  - **The credit,** "Built with Autochart" with its link, is a condition of the weights' licence: beside the choice, at
    the page's foot and in README.md, and a test holds it there.
- **The page remembers your choices** (audit order 10) [code]: every song's form began again from the defaults, so who
  charts only drums, say, ticked the same boxes for each song.
  - **What** (`ui/remembered.py`): `CHOICES`, one line each: the instruments, the levels, one audio file, the stems,
    the engine, Quick or Best. One more habit is one more line there and a field of that name in the form (a test compares the
    two). Only habits: never the device (a CPU tried once after a failure would make every later song slow, with no
    sign why), nor what is one song's: its title, lyrics, pictures, the names of its solo sections.
  - **Where:** `<home>/state/choices.json`, on the server: the page's port can change from one start to the next, and a
    browser keeps its storage by the address. It holds the last spot's instrument too. Written once the queue has
    taken a song; read with each upload, whose answer carries `last` (the values, the defaults and the line's words).
  - **On the page:** by the top "Chart it", "As last time: Guitar and Drums, Best chart. Back to the defaults", only
    when last time's choices are not the defaults; once one is changed it reads "Last time: ...". "Back to the
    defaults" puts every option back and leaves the song's title, lyrics and pictures. Songs dropped together share
    one form, as before.
  - **What is no longer offered** falls back to the default, never an error: a value this version does not know, a
    damaged file, Best on a PC whose guitar charts on the CPU (which leaves the Best kept, for when the card is back).
    Best with instruments that leave the guitar out starts as Quick too: it is more guitar takes, and is refused there.
    With "New" ticked Best stays ticked out of sight, neither sent nor named, and is there when the old one is ticked.
  - **A song file charted before** gets the title and artist of its last chart in the library back in the form, when
    they are not what songcharter makes of the file by itself (`server.corrected`): a title you corrected once.
    Renaming the file corrects it too: upload.json keeps every name the file was dropped under (`names`), and a title
    that came from one of them is not a correction. An upload no song has used for 7 days is pruned, its names with it.
- **How it played, and Chart it differently** (M8-14, the owner's approval of 2026-11-09 after two advisors found the
  project's success measure, whether the friend enjoys playing the charts, resting on one sentence of his) [code]:
  - **How did it play?** On the Done screen of a chart that passed and under each such chart in Your charts, one
    folded line ("How did it play?", with the rating and the spots once there are some) that opens to 1 to 5 (the one
    pressed, pressed again, takes it back) and "Mark a spot": a time as Clone Hero shows it (m:ss, the song with its
    lead-in), the instrument, one or more reasons (too many chords, missing notes, extra notes, off the beat, hard to
    read, great part: praise is data too) and a short note (at most 300 characters), as many spots as he likes (50 a chart).
    Each change is saved at once.
  - **A spot says which instrument** (audit order 10) [code]: the form asked for none, so a drummer's spot was a time
    with no instrument, sent with the guitar's notes around it. Now each spot has a `part`, one of the instruments that have notes in the chart (`feedback.chart_parts`, from report.json): the only
    one is taken without asking; of several he must choose (the last one chosen is ticked, `remembered.spot_part`). A
    part missing where the chart has several, or one it has not, is a 400, never dropped. Drums have two reasons of
    their own ("Wrong drum or cymbal", "The pattern changes from bar to bar") and no "Too many chords"
    (`feedback.ONLY`); the page shows those of the instrument chosen, and the server refuses the others. A spot saved
    before this reads part null, "Instrument not said" on the page of a chart with several and "not said" in the zip:
    it is never taken for the guitar's.
  - **Where it is kept** (`ui/feedback.py`): `<home>/state/feedback/<24 hex>.json`, the hex the SHA-256 of the
    chart's library id (no song's name in a file's name), with the id inside; never in the song folder, which Install
    copies into Clone Hero. Written whole through a temporary file; a restart reads it; a new version is a new chart
    with its own; nothing deletes one (a chart deleted in Windows keeps its record). Each record notes its chart's
    notes.chart identity (the first 16 hex of its SHA-256) at the last change, so a chart made again into the same
    folder can be told from the one rated.
  - **A rating stays with the chart it was given to** (v0.5.0 gate's advisor, finding 1): a plain chart of a song
    already charted, with other options (Best after Quick), goes into the same folder (seed 0's folder is the same
    whatever the options), and a record found by the chart's id alone then showed the old chart's rating and spots
    as the new one's. Now everything that reads a record (the box, Your charts' counts, the results, the zip) reads
    it for the notes.chart in the folder now (`feedback.as_now`): one of another chart reads as none yet, and the
    box's line says "You rated an earlier chart of this song 5 of 5. How does this one play?", with nothing pressed
    and no spot listed. The first change saves it so: the earlier rating and spots go to the record's `earlier`
    (newest first, at most 5 [judgement: a few re-charts of one song], each with its notes_sha and time), which the
    zip carries; a chart charted back to one rated before (its options again: the same notes.chart) gets that one's
    own again. A change made while the folder's notes.chart cannot be read keeps the sha the record had (the gate
    review's F1: None made the record no chart's, and the next chart took its rating as its own).
  - **The routes** (behind `/api/jobs`' guards: Host; Origin and `X-Songcharter` on the POST): `GET` and
    `POST /api/jobs/<id>/feedback`, the id a job's, "current" or a chart's (the chart its result names, found in the
    library: never a path). One change a POST: `{"rating": 1-5 or null}`, `{"add": {"at", "part", "reasons", "note"}}`
    or `{"remove": <spot id>}`; each checked (the rating 1 to 5; a time m:ss and not after the song's end, from
    report.json's audio and lead-in; the part one of the chart's; reasons from the list and said of that part, at least one; the note text of at most 300 characters,
    kept as written), else 400 with why in plain words. `GET /api/library` carries each chart's `rating` and `spots`.
    A change that cannot be saved is said plainly, with no path, and logged (v0.5.0 gate's advisor, finding 7: a full
    disk showed "internal error: OSError ..." with the state folder's path): 507 "This was not saved: C: (or WSL's
    disk) is full. Free some space on C:, then try again." (500 with the error's own words alone for another
    OSError); what he typed stays in the box (F2).
  - **Into the diagnostics zip** (`diagnostics.py`): feedback.json, every chart with a rating or a spot (or an
    earlier chart's), each with its chart as it is now (still there or not, its notes.chart identity, its gate, its
    length, and its report.json's `pipeline`: the seeds, takes, devices, fallbacks and engines of §2.7);
    the chart named by its id, no path. The note is the friend's own text and travels as he wrote it (the guide says
    so). The zip's guard, `refused` (by name, size and first bytes), now also checks the files it makes, such as this
    one; CI's check_no_audio.py reads the whole zip as before.
  - **The notes around a spot** (v0.5.0 gate's advisor, finding 3): the zip refuses notes.chart (it holds the
    lyrics), and the owner's GPU need not chart the friend's chart again (M8-02: 8 of 23 takes identical across
    devices), so a spot alone was a time with nothing to look at. Each spot of the chart rated (its notes_sha the one
    there now) carries `around`: its instrument's Expert notes from 10 s before it to 10 s after, as numbers
    (guitar and bass `{"s", "tick", "frets", "open", "kind": "strum" | "hopo" | "tap", "sustain"}` in ticks; a drum hit
    `{"s", "tick", "pad": "kick" | "red" | "yellow" | "blue" | "green", "cymbal", "double_kick"}`), with whose they are
    (`part`: for a spot that did not say, the guitar's as before, or the chart's only instrument's), read from the folder's
    notes.chart with the project's importer as Clone Hero plays it (`importers.read_chart` with the song.ini's
    settings; ticks from its tempo map), with the chart's resolution and the tempo markers there (the one in force at
    the window's start first). The seconds are the chart's from tick 0, which are song.ogg's with the lead-in in it
    (Offset 0; assemble puts every input second t at t + pad_seconds on the map): the clock of the spot's `at`. No
    word of the chart (not its [Events]: lyrics, sections; not its names). At most 400 notes a spot (the nearest) and
    10,000 in the file [judgement: 20 notes a second for 20 s; about 200 bytes a note as written, so about 2 MB of
    the zip's 5 MB a file], `left_out` and `why` saying what was left out; a chart that does not read, one with no
    Expert notes of that instrument, or spots of another notes.chart than the one there: `why` alone. A feedback.json still over the
    zip's 5 MB (many charts with long notes and earlier charts' spots) goes in without the notes, each `around`
    saying why, and the manifest says so; still over, it stays out, and the manifest says the ratings are kept in
    songcharter's state/feedback folder (the gate review's F2: the whole file, every rating, was left out, and the
    manifest said it was there).
  - **Chart it differently** (on the Done screen and on each chart in Your charts that can come out another way, a failed
    check too): `POST /api/jobs/<id>/again` charts the song again with the next seed for its song (`App.next_seed`: one more
    than any its versions in the library, its songs in the queue and `<home>/state/versions.json` have used, so a
    version he deleted in Windows is never made again by it; versions.json is written only once the queue has taken
    the song, so a refused press uses no number: the review's F3) and the options its report.json records
    (`jobs.rechart`: the parts it charted, and for the other engine every one asked for, the levels,
    the solos, one audio file or split, the song.ini's values, the
    device and takes asked for; a picture he gave, which is in the chart's folder, as an image upload again; not the
    stems, which do not change with the seed: the first chart's are the same). It joins the queue as any song does,
    with an estimate of the guitar's takes and the build when the song's work folder is still in the cache (its other
    stages come from there: `estimate.CACHED` [est.]), else a whole chart's.
    A chart that the engine chosen would make the same again (the old one without a guitar part, or either one where it
    heard nothing) is refused, in words. One press, one version: while its
    request is out, the chart's buttons (the row's or the Done screen's, and the lyrics panel's two) wait, and a
    second press sends nothing (the second review's R1: a double click queued two versions). And one version of a
    song at a time: the route answers in milliseconds, so two presses 150 to 300 ms apart still queued two (v0.5.0
    gate's advisor, finding 2); now, while a version of the song (seed above 0) waits or charts, `/again` on any of
    its charts is refused (409, using no seed): "Version 3 of this song is already in the list: when it is charted,
    you can chart it differently again." in the row's or the Done screen's message line, the lyrics panel kept. A
    plain chart of the song in the list is no version and does not stop it; a version whose chart is out, its
    process still exiting, counts as charted.
  - **Versions:** a chart with seed N is version N + 1, in `<home>/library/<16 hex>/v<N + 1>/<the same name>/`, beside
    the first, never over it; its id is `<16 hex>:<name>:v<N + 1>` (`jobs.LIBRARY_ID`). The same name is the charted
    folder's own (without .failed), given as the `name` option (one path component, `jobs.folder_name`; kept in the
    queue entry, so through a restart and the song file dropped again), not one made again from report.json's
    metadata: a several-song drop names version 1 from upload.json (the dropped name, up to 80 characters) while its
    song.ini comes from the uploaded file's 40-character stem, so a rebuilt name could differ and the version install
    as a second song (the review's F1). The song.ini's name and artist are the same in every version: "Chart it
    differently" gives version 1's resolved values as the song's fields [tests/test_ui_feedback.py: a several-song
    drop's long untagged name, the page's fields, a tagged file]. Your charts lists a song's
    versions together (each song by its newest chart, each version newest first), each saying "version N", its date
    and its rating; the queue's list says "(version N)". The versions install into the same Clone Hero folder, so one
    is in the game at a time: the replace question (409, now with `version` and `installed_version`, the second read
    from the installed folder's report.json) says which: "Version 1 of First Song is in Clone Hero now. Replace it
    with version 2?".
  - **The song file:** uploads are kept 7 days (`prune_uploads`). When it is gone, `/again` answers 400 with `drop`,
    and the page asks him to drop the song file again on the drop screen ("To chart <song> differently, drop its
    song file again"), with this chart's options kept: the dropped file goes to `/again` with its upload id (the same
    file has the same id), not to the options form; another file is refused in words.
  - **Lyrics:** never kept, so a chart made with pasted lyrics asks for them again before it is charted differently
    ("paste them again ... or chart it without them"); as for any song, only one that starts at once can have them.
    A refusal keeps the pasted text in its box and says why; the box empties once the list has taken the song.
  - **Nothing typed is lost** (the review's F2): a saved rating or removal, or a refusal, leaves a half-typed spot
    (its time, ticks and note) as it is, and only a spot saved clears the form; Your charts makes again only the rows
    whose chart changed, keeping the others as they are (an open box, what is typed in it, a lyrics panel, a row's
    message), and a changed row keeps its open box, panel and message. Only the rows that went are taken out and
    only those that moved are moved, and the field he is typing in keeps the focus and its caret, so his next keys
    land there (the second review's R3); a kept box he had opened says the chart's rating now, its spots read again
    when their number changed (R4). A saved spot that does not read (a damaged file) is left out where it is read,
    and a time given as a number outside 0 to 999:59's seconds (NaN, an infinity, or a whole number too long for a
    float: R2) is the plain 400 of any bad time (F5).
  - **The queue's duplicate rule** (the v0.5.0 review's install-01) keys on the upload and the seed: another version
    of a song in the list is not refused as the same song.
  - In Chromium at 1280x860 and 700 px, light and dark [here, the real App and Queue with a stand-in chart, on a
    made-up library: a song in two versions, version 2 rated 4 with two spots]: Your charts shows "version 2" and
    "version 1" together, each line "How did it play? 4 of 5, 2 spots marked" folded; opened, the five buttons, the
    spots with Remove and the "Mark a spot" form; a time past the song's end was refused in words ("4:10 is after the
    song's end (3:34)"), what was typed kept; the Done screen of a new chart, rated and with a spot, then "Chart it
    differently" charted version 2, whose Done screen says "Version 2: this song charted differently.", and whose
    Install asked "Version 1 of this song is in Clone Hero now (...). Replace it with version 2?"; with the song file
    gone, the drop screen asked for it again. No horizontal scroll at 700 px; the console lines were Chromium's own
    for the 400 and 409 answers; no script error.
- **The page keeps what he is looking at** (audit order 3, from an audit of the page in a real browser)
  [tests/test_ui_browser.py]. While the list charts on, a song's end and the next one's start replaced the Done screen
  he had open: the sound played on with nothing to stop it, and a half-typed spot was gone.
  - **Two kinds of change.** His own press (Chart it, Add a song, Look, Back, Carry on, Chart it differently, a drop
    that gives the options) goes to a screen: `goTo` puts its heading at the top of the window with the focus. A
    change from the server never takes the focus, and while he is at something (`staying`: the form, a finished
    song's screen, an upload; or typing in Your charts) it changes the card and the lists only, and one line at the
    foot of the window says "<song> is ready: Look". Carry on never takes the options form away, which stays with its
    songs and what he typed, and neither does an answer that comes after a song he has just dropped (Chart it's, a
    Look's). The card's heading says "Finished", "Stopped" or "Paused" once nothing more starts. Only the end of a
    chart he is following on the progress screen still brings its Done screen to the top (M7-10). Over the options
    form the line has no Look, which would drop the form: the song is in the list under it. The lines are at the foot,
    stuck to the window, so that they are seen wherever he has scrolled to and nothing above them moves.
    **The field he is typing in stays where it is in the window** through such a change, and above those lines
    (`steady`: the page measures the field before and after and scrolls by the difference). The browser's own scroll
    anchoring was not enough: it keeps another thing in the window in its place, so the new chart's row, which comes in
    between, pushed the field about 105 px down, out of a 1280x860 window for good, and the line at the foot lay
    over it [measured in Chrome].
  - **The sound** stops on every way out of the Done screen (`leaveDone`, called by `show`), and a Listen, a result, a
    Look, an install or a zip's message answered after he went to another song is dropped (the zip itself is saved).
    **A half-typed spot** is kept by its chart's id for as long as the page is loaded, and is there again when he
    comes back to that chart.
  - **One drop for the whole page.** Files can be dropped anywhere on any screen; an overlay says so while they are
    over the page. A link or a piece of text gets the pointer that says no and a line that says why (from a browser,
    dragging a song's link is the usual mistake); text dropped into a field is left to the browser. A folder is read
    one level deep, before anything is uploaded: its song files in their names' order ("2" before "10"), up to the
    room the list has (20 songs); what was left out is named. Folders inside it are not read, so an artist's whole
    collection is never uploaded by accident. A drop during an upload joins it, and one onto the open form joins that:
    what he has typed stays. The kinds of song file are listed in app.js as in `server.AUDIO` (a test compares them),
    so a text file is refused at once.
  - **Add a song** is at the top of the Done screen too, and the finished songs of earlier evenings are folded in
    "Your songs" as "Earlier songs (n)".
  - **One banner** when two reads of the list in a row get no answer (every 5 s, each given up after 20 s), at the top
    of the window on every screen, gone at the first answer. When the songcharter that answers has another version
    (`/api/queue` carries it), the page loads itself again, as its own code is the old one's; so does a page that
    had given up on its chart. Never over something it would lose (`unsaved`: the form, an upload, a field in use, text
    typed and not sent, the sound he listens to): another version's page waits for the end of that, and a chart given
    up on is followed again where he is, as it may have run on while the PC slept.
  - **The song's own name:** a folder's name cannot hold every character of a title, so the build's `result` event
    carries `title` and `artist`, as the song.ini has them, and every screen shows them; the folder's name is the
    hover text. A finished song of an older version has them from its song.ini on its Done screen.
  - **What is not in the chart** is said under "Ready": the build's lines for a level or a part with too few notes
    (`server.left_out`, from the report's warnings) as "There is no Easy level for the drums part: it has too few
    notes to make it." The technical warnings stay in the fold.
  - **Colours and the keyboard:** the words on a filled button have a colour of their own (`--on-accent`), as white on
    the dark scheme's light blue was 2.5 to 1; every text colour is now at least 4.5 to 1 on what is under it. The
    file inputs are out of sight but not `hidden`, so Tab reaches them. One polite live region says what happened,
    never a clock.
  - **The browser checks** run in CI's suite with the runner's own Chrome, driven over its debugging pipe by
    tests/chrome.py (no package added): the real server and its Listen, with a stand-in for the chart program.
- **Status** [code]: screens 1 to 3 built in M4-04; in M4-06 the Done screen (the preview's overview and pages, "Worth a look" from its flags, the zip, Install into Clone Hero, Another folder, Open folder), the "Paste lyrics" box (the text handed to the chart through a memory file, never written to disk or logged; the lyrics rule allows the app's state folder until the song is charted, never the diagnostics, a log or a report), and the diagnostics bundle (`diagnostics.py`, `songcharter diagnostics --out PATH`, `/api/diagnostics`: logs, `doctor.json`, settings and a MANIFEST.txt, every file checked by name, size and first bytes; no audio, chart, image or pasted text). In M4-11 the "Album art" and "Background image" pickers and the album art on the Done screen (§2.16). In M6-09 the Done screen's "Listen" (§2.17). In M7-10 the estimate, the folded stages, the install first, the tab's title, the wake lock, the drop zone's keys and the update notice put away while a chart runs (above). Quick fixes, Preview in Clone Hero and the polish workspace are not built.

### 4.6 CI (with the Windows build)
**As built for v0.1 (WSL2) [code]:** `.github/workflows/ci.yml` (M4-05a) runs the suite and each order's hooks in
`packaging/ci/linux.d` and `windows.d`. The suite and the Linux hooks are two jobs side by side (order 14; one after
the other, a push waited for the sum of the two). A push that changes only docs leaves both out and ends green: the
first step (`packaging/ci/scope.py`) takes the diff from the newest commit before it that CI passed, so docs on top of
code that was never tested still run everything, and so does any doubt. Every push, docs too, has the whole commit
checked for audio (`check_no_audio.py`): the release's own check sees only what a release holds.
M4-05's `50-e2e.sh` does what the friend will do, in `ubuntu:26.04` from
nothing, as a plain user: the install from the release assets, killed twice and resumed (at uv's first download, and
mid-file in a model download, which resumes from its `.part`); `doctor`, also with a stand-in `nvidia-smi`; a chart of
a clip made by code; the page (`ui_guards.py`: the guards, an upload, a cancel at the first guitar take with Node
running, and no process left); an offline chart and an offline reinstall with the network cut from outside; and both
uninstalls (after No, the downloads unchanged; after Yes, nothing new left in `~`). 24.04 must install, 22.04 is
reported. The cpu lane installs 2.8 GB, and the new engine 1 GB more. M4-07's `70-release.sh` builds the release (`build.sh`, from HEAD: the tarball
with NOTICE.txt and LICENSE at its root, install.sh, SHA256SUMS, GUIDE.md; the tarball holds only what is on
`build.sh`'s `app_files` list, and `tests/test_install.py` reads from the code every file that the install and the app
need and looks for each in it), checks the guide's one fetching line
against install.sh's SHA-256, then runs that line as written, as a plain user in `ubuntu:26.04`, against a local
server at the release's path: a changed install.sh is stopped by `sha256sum -c`, No fetches nothing, Enter installs;
then `songcharter`, `songcharter diagnostics --out` and `songcharter uninstall` as the guide has them. What follows
is the plan for the native route, kept for M4-99.
- **Linux:** pytest; `uv lock --check`; an end-to-end CPU chart of a self-made 20 s clip (never copyrighted audio) followed by scan-chart; the evaluation selftest on synthetic charts.
- **`windows-latest`:** a dry run of every lane; ISCC build and portable zip; silent per-user install; first run on the CPU lane under PowerShell 5.1; `Test-Bootstrap.ps1` with a fake `nvidia-smi`; the clip chart and scan-chart check; the Host/Origin guard check; a clean silent uninstall.
- **Weekly:** install the real cu132 lane on the GPU-less runner and prove it imports and falls back to the CPU (v1).
- **Signing:** SignPath Foundation (free for OSI projects) or Azure Artifact Signing (individuals in the US or Canada); otherwise unsigned with a one-time SmartScreen click (§9).

### 4.7 The owner's PC (RTX 5070, WSL2)
- The comparison ran here: `eval/gpu.sh check|start|status|results` (see `eval/README.md`).
- v0.1's install sets WSL's memory in `%UserProfile%\.wslconfig` (`wslsetup`, M4-03): Windows' RAM rounded up to a whole GB, less 4, with swap=8GB, so memory=12GB on a 16 GB PC, one that reports 15.4 GiB included (rounded up, not to the nearest: the owner, 2026-11-04, as reported RAM is always a little under what is installed). Under 11 GB of WSL memory (a PC of 14 GiB or less) allin1 is left out; 11 GiB of RAM or less is refused.
- Give WSL enough memory in `%UserProfile%\.wslconfig`. WSL defaults to half of Windows' RAM. Two STRUM runs died in a VM reported at about 15.5 GB, and one finished at a reported 24 GB [reported in the practicality brief; not logged]. STRUM's peak RSS is unmeasured.
- A long song on a 16 GB PC (M8-05, 2.5's Memory). On the CPU lane the install's memory=12GB leaves allin1 room for
  songs up to about 22 minutes by the skip's rule (21:58–23:10 by its MemTotal, doctor names its own; about 9 until
  the runner had its own beat decoder, 2.5; its swap=8GB is not counted); a longer song charts with the librosa
  sections (the bar lines and the tempo's halving test from a simpler analysis), and the page says so. On the CUDA lane, the friend's, nothing is checked before allin1's run,
  whatever the length, and doctor names no figure: allin1's host memory on CUDA was measured once, not as a line
  (2.5), so a long song's CUDA run may swap or be killed. A CUDA run that runs out of memory, fails or is killed is
  run again on the CPU, and that run is checked: past the line, the librosa sections and the page's words [code;
  untested on a GPU]. The owner's GPU check at v0.5.0's gate reads allin1's host memory on CUDA.
- CUDA in WSL2 needs only the Windows driver [doc].
- Test the native installer on the Windows side before giving it to the friend.

---

## 5. Milestones

Tolerances come from the measured spreads: autochart run to run up to 0.035 on Expert (0.151 on one Medium), STRUM drums 0.087 [here]. Proxy deltas allow 0.02, because the merge build re-times the same notes on the same audio. In the tables, **(W)** marks a warning: reported, not failing.

### M1a: Goal 1 for the friend's instrument(s), plus a Windows spike on the friend's PC
**Scope:**
- **Gate first:** Q1 (which instrument(s)) and Q5 (the same MP3?) are answered before the playtest. The v1 chart was
  built for all three instruments without waiting for Q1 (status below).
- The merge build, for the friend's instrument(s) only, from existing outputs: the 5070 run's autochart and STRUM test-song folders (`eval/gpu.sh results`), the `htdemucs_ft` stems, and ADTOF's test-song chart (for the kick check). `beatgrid` builds the map from the drum stem; the guitar audit's 800 local drum beats are used only as a yardstick, never to build the grid.
- Guitar only: done for the v1 chart with three CPU seeds beside the GPU take, spliced per section (§2.7, Several
  takes).
- **Before fixing the tempo-median and drum-timing rows:** measure, on the test song, the offset between the guitar audit's rising-edge picker (tempo rows) and the drums/bass audit's band-flux proxy (drum timing rows). Drum notes snap onto the grid, so both rows can hold only if that offset matches the calibrations'. On Take Me Out the two calibrations differ by about 22 ms (humans 13.5 ms before rising-edge onsets; +8.75 ms after the proxy) [inference]; on the test song it is unmeasured.
- A playtest on the friend's PC. While there: `nvidia-smi`, RAM, an autochart app install, and SmartScreen and Smart App Control behaviour.

**Status: delivered and played.** v1 was played by the friend; v1.1 followed his feedback.
- The v1 chart of the test song was delivered with all three instruments: guitar from the spliced autochart takes
  (§2.7), bass and drums from STRUM, all re-timed onto our grid. A second folder, the same but with ADTOF's drums,
  was built beside it.
- It passes the gate, and scan-chart 8.0.1 finds it playable with 0 chart issues (§2.13).
- The friend played v1 (Guitar, on Expert; §9 Q1): "Everything played pretty well". He asked for Expert only unless
  asked otherwise, and for solo trackers on the two solos. v1.1 (Expert only, guitar solos on Solo 1 and Solo 2,
  Expert notes identical to v1) was delivered after that. He also named a sparse stretch around 2:32–2:35 of the
  recording, then said to disregard it; the strumming research on it is in §2.7.
- Still open in M1a: the Windows spike on the friend's PC (above).

**Acceptance (test song).** "Source" means the autochart GPU take for guitar and STRUM's GPU output for drums and bass, measured with the audits' methods. Rows apply to the friend's instrument(s); "all" rows always apply.

| area | applies to | check | pass |
|---|---|---|---|
| gates | all | scan-chart on the final folder | playable; 0 chart issues except `noAlbumArt`; 0 `emptyStarPower` and 0 `emptySoloSection` on any track or difficulty |
| | all | sync | `verify_sync` < 1 sample |
| | all | determinism | two CPU runs on the cached stems give a byte-identical `notes.chart` |
| | all | nesting | every lower onset is an onset one level up (±5 ms) |
| | all | tests | the existing tests pass, and new unit tests cover tick mapping, snapping and the reducer rules (v1) |
| tempo | all | beats more than ¼ beat from the local drum beats, 42.7–401 s | 0 (autochart 43, STRUM 0) |
| | all | beat lines vs the local drum beats, median signed | within the human −14 to −18 ms (the guitar audit's rising-edge picker) ± 5 ms; `beatgrid` tonight −16.6 ms. Provisional until the detector offset is measured. |
| | all | beat lines vs the local drum beats, spread | p95 \|dev − median\| ≤ 45 ms, i.e. no worse than tonight's grid (free 44.6, click 43.7) [decision]; p95 \|dev\| reported beside it (tonight 50.7; STRUM's line 34.7; the rigid line 47.9) |
| | all | bar lines | kick phase (0) throughout 60–400 s |
| guitar, Expert | guitar | onsets kept by re-quantization | ≥ 98 % of the chosen take's onsets; none moved > 25 ms outside the two half-tempo stretches |
| | guitar | HOPO flips inside 67.2–89.6 s and 218.5–230.3 s | none written from autochart's intent there (the tempo-level rule, §2.6; today 11 of 28 flips sit there) |
| | guitar | other-stem P@50 / slot-AUC | ≥ 0.591 − 0.02 / ≥ 0.705 − 0.02 |
| | guitar | note offset vs other-stem onsets | within the human −7.8 to −20.3 ms, ± 5 ms (source −28.7 ms) |
| | guitar | missed active audio (1-bar windows) | ≤ 28.7 s (no regression); target ≤ 10.1 s (STRUM's), with 341–399 s fixed |
| | guitar | ladder | Hard < 0.90 of Expert (error); Medium 0.36–0.65 and Easy 0.23–0.49 (W) |
| drums, Expert | drums | all-hit proxy F1@50 / precision | ≥ 0.893 − 0.02 / ≥ 0.951 − 0.02 |
| | drums | timing vs proxy | from +33.9 ms to the human +8.75 ± 10 ms (a one-song calibration). Provisional until the detector offset is measured. |
| | drums | missed kick-like onsets | ≤ 71 (no regression); ADTOF's test-song chart checked against them |
| | drums | off-grid notes / `brokenNote` | 0 / 0 |
| | drums | tom/cymbal collisions | dropped toms counted (W) |
| | drums | ladder | Hard ≤ 0.90 of Expert (source 0.985; human 0.853); Medium 0.39–0.85 and Easy 0.30–0.71 (W), reported against the human 0.648 / 0.534; Easy has cymbals |
| | drums | Medium hand pads | no right-hand 8ths (hi-hat or ride hits ≥ 1 beat apart) at ≥ 140 BPM; the test song is at 142 (critique G7) |
| bass, Expert | bass | combined proxy F1@50 | ≥ 0.476 − 0.02 |
| | bass | lane follows pitch, on pitch changes | ≥ 0.331 (no regression); target ≥ 0.6 (human 0.815) |
| | bass | coverage | 0 notes after 402.4 s; no more than 16 gaps of ≥ 2 s while the stem is active |
| | bass | ladder | Hard < 0.90 of Expert (error; the human bass Hard is 0.889); Hard / Medium / Easy reported against the human bass 0.889 / 0.609 / 0.453 (W); source Easy 0.024 |
| song | all | metadata | correct name and artist; 20–30 sections at bar lines; solos on every guitar difficulty, only where confirmed by ear |
| play | all | the friend's playtest on their difficulty | no "out of sync" or "unplayable" passage; a written list of the worst 3 passages |
| spike | — | the friend's PC | GPU, driver, compute capability and RAM recorded; autochart app wall time and peak memory for one Expert take; Smart App Control state |

### M1b: the test song's other instruments
**Scope:** the instruments M1a left out, on the same build. **Acceptance:** the rows of the M1a table for those instruments.

### M2: Evidence before gates (Linux or WSL)
**Scope,** in this order. Each row is conditional on the owner's answers; efforts are rough estimates.

| order | item | needs | effort [est.] |
|---|---|---|---|
| 1 | the scorer fixes (§3.4), including `build_refs.sh` | — | small |
| 2 | `beatgrid` validation with `score.py` on the six references, with and without a Beat This start, and v1's tempo prototype beside it (§5.6, task 2) | — | small |
| 3 | the engine for the friend's instrument: **guitar** Engine A (B2) vs autochart's engine (B1) over 3 seeds, with the ×1 vs ×2 level test, 1 knob-conditioned take vs seeded takes (critique G5), and v1's T 0.9 / top-p 0.95 vs the default; **drums** ADTOF plus a new lane mapper vs STRUM (a benchmark), both re-scored after the quantizer; **bass** the rules on whole songs vs STRUM plus re-lane (a benchmark) | Q1; Q2 = yes for guitar and drums | guitar medium to large (a new onnxruntime driver); drums medium; bass small to medium |
| 4 | the same for the other instruments | Q2 | as above |
| 5 | our reducer vs autochart's tiers | — | small (`reduce.py` exists) |
| 6 | 6s vs ft stems | Q2 (moot if NC weights are rejected: both are Demucs weights) | small |
| 7 | allin1 (fold 0 and ensemble, on our 6s-folded stems vs the ft-stem result) vs librosa, against Encore section labels: done on 5 references (§2.5); repeat on the row-8 set | — | small to medium |
| 8 | the reference set: ≥ 20 eligible songs under §3.3's cutoff | Q13 to scale up | medium |

If Q2 rejects non-commercial weights, the B2, B1 and ADTOF work in rows 3–4 and row 6 is moot; Goal 2 then needs a rules route and a separator with a permissive licence, which none of the sources found.

**Acceptance:**
- the self-test corruption suite moves each metric as expected (+30 ms shift, ±20 ms jitter, random lanes, half the notes, constant tempo, self);
- every reference has a calibrated offset;
- per-song seed spreads are known;
- every row of the §2 overview is updated with paired per-song differences and a bootstrap CI;
- Lucretia is reported separately;
- the reference manifest lists ≥ 20 songs meeting §3.3's cutoff (`modifiedTime` ≥ 2026-10-01, no earlier chart in the same `versionGroupId`, capped per charter), with the eligible count reported, and a plan to reach about 50.

### M3: Pipeline v0.1, any song, command line (Linux or WSL)
**Scope:** `songcharter chart <file> --out <dir>` (built: `pipeline.py` and `cli.py`, §2.0). It
covers the shared separation, the beat grid, the engines chosen in M2, the scaffolding and the gate.

**Acceptance (per reference song, per instrument), under the rules of §3.2:**
- guitar: per song F1@50 ≥ the best tool on that song − max(0.035, the measured seed spread) over ≥ 3 seeds, plus the mean rules;
- drum onsets: per song F1@50 ≥ ADTOF's − 0.02;
- drum lanes, if the new mapper is adopted: mean exact lane agreement ≥ STRUM's mean − 0.02, and per song ≥ STRUM's on that song − 0.05;
- beat F1 ≥ autochart's per song − 0.02, Lucretia separate, and no half- or double-tempo runs;
- 0 note-level scan-chart issues; nested tiers; 0 `emptyStarPower`; 0 `emptySoloSection`;
- two CPU runs byte-identical from a fresh separation (Demucs seeded or `shifts=0`, §2);
- the test song still passes M1a's gate, tempo, bar-line, drum timing, off-grid, ladder, coverage and metadata rows (not the rows measured against an imported source, such as "≥ 98 % of the chosen take's onsets");
- the existing tests pass, and new tests cover the CLI end to end;
- wall time and peak RAM logged.

**Status: built and run end to end** [here, pipeline run]. In the dev container (CPU, 2 torch threads, 1 guitar take,
allin1 through all-in-one-infer 3.1.0 in its own Python) on the test song's MP3 and on Take Me Out's `input.wav`, the
one reference run so far. The acceptance list, checked once on one song where it asks for every reference:
- guitar, Take Me Out, 1 seed: Expert F1@50 0.909, above the best tool's 0.880 (autochart's own GPU chart; chartgen
  0.591, STRUM 0.678), so the per-song rule holds on this song; lane direction 0.667 (trivial 0.408), exact lanes
  0.150. The seed spread (≥ 3 seeds) is not measured. Its lower
  tiers, from our reducer, trail autochart's own: Hard / Medium / Easy 0.818 / 0.722 / 0.523 against 0.876 / 0.881 /
  0.725;
- drum onsets: 0.944 against ADTOF's 0.947 (−0.003; the rule allows −0.02), kick 0.976 (ADTOF 0.981);
- drum lanes: exact lane agreement 0.285 against STRUM's 0.667; no new mapper is adopted yet, so the rule waits;
- beat F1 0.962 against autochart's 0.990, so 0.008 short of the rule's −0.02 (median error 7.8 against 15.0 ms;
  442 beats against the human 442, no half- or double-tempo run). The bar phase was flagged uncertain (margin 0.01):
  0.69 of our bar lines are within 70 ms of a human bar line, all the misses in 0–54 s and after 234 s (0.96 sit on a
  human beat);
- scan-chart 8.0.1: playable, 0 chart issues on both songs, no metadata issue; the reducer's checks pass (nested
  tiers); 0 `emptyStarPower`, 0 `emptySoloSection`;
- two CPU runs from a fresh separation (Take Me Out, two work folders, 2 threads each): the decode, all six stems and
  every engine's output are sample- or byte-identical, and so are the final `notes.chart` and `song.ini` (the WAV files
  differ only in the timestamp libsndfile writes into their PEAK chunk). The stems are not bit-identical to the shared
  stems of the same cache key made by another job (thread count not recorded): up to 1.5·10⁻⁶ apart, about 125 dB
  under the signal; every engine's chart from them came out byte-identical to the engine builders' runs on both songs;
- the test song still passes the gate (scan-chart playable, 0 chart issues, sync worst 0.00 samples, 27 sections,
  24 / 20 / 21 star-power phrases on guitar / bass / drums and 25 fills); M1a's other rows were not re-run;
- the existing tests pass; `tests/test_pipeline.py` covers the pipeline with stand-ins for the heavy stages and the
  CLI end to end on a synthetic song;
- wall time is logged per stage in `work/pipeline.json`, with songcharter's own peak RSS and, since the review of the
  integrated pipeline, allin1's runner's own peak; the peaks below come from a sampler of the process tree's RSS:

  | song | decode | separate | drums | bass | sections | guitar | build and gate | total | peak RSS |
  |---|---|---|---|---|---|---|---|---|---|
  | test song (6:52, MP3) | 3.7 s | 169.1 s | 20.3 s | 21.1 s | 118.7 s | 403.5 s | 23.1 s | 759 s (12.7 min) | songcharter 3.6 GB (separation); allin1's runner 7.8 GB; the process tree 10.1 GB, during sections; autochart's engine not sampled |
  | Take Me Out (4:01, WAV) | 1.6 s | 99.6 s | 10.9 s | 12.4 s | 70.2 s | 196.1 s | 15.4 s | 406 s (6.8 min) | songcharter 2.5 GB; allin1's runner 4.8 GB; autochart's engine 4.6 GB; the tree 6.6 GB, during sections |

  A re-run of the test song with every cache warm took 41 s: the decode and its hash, reading the stems, the ADTOF
  engine's tempo estimate (4 s), the allin1 probe (6 s) and the build (23 s).
- after the review of the integrated pipeline (§11) the test song was charted again into a copy of its work folder
  with the shared seeded stems in place (no separation ran). The drums, bass and sections engines ran again (those
  stems differ from the run's own by up to 1.5·10⁻⁶) and the guitar take ran once more (it had no `take.json` yet;
  autochart's separation and beat map were cached, so 217 s of transcription). Every engine's chart, the segments,
  the take and the final `notes.chart` came out byte-identical to the run above, and the gate passed again: 6.9 min
  in all. `pipeline.json` recorded allin1's runner at 7929 MB, which the tree sampler confirms (7924 MB), and no
  children figure; on the warm re-run (42 s, every stage cached) the old record had shown a 2.2 GB "child" for the
  sections and the guitar, where the only child was allin1's probe at 0.6 GB [here, pipeline run].

**With the pipeline's defaults** (branch `pipeline-defaults`: Expert only, solos by the label, takes by device, the
preview, the work folder in the cache, the clip) [here, pipeline-defaults runs; dev container, CPU, 2 torch
threads, so 1 guitar take by default; allin1 fold 0 through all-in-one-infer 3.1.0]:

| run | exit, gate | wall | what it shows |
|---|---|---|---|
| Take Me Out, defaults (solos still "stems"), `--work` its warm M3 folder | 0; OK, scan-chart 0 chart issues | 300 s | Expert only (`onsets E 868`); 1 take, `pipeline.json` recording why; the guitar take ran again (234 s; every other engine cached); preview 5 pages, nothing flagged; 1 solo, 191.5–205.0 s |
| Take Me Out, the final defaults ("labels"), a copy of that folder | 0; OK, 0 chart issues | 60.9 s | every engine cached: assemble 19.3 s, preview 18.2 s; the same 1 solo on allin1's "Solo" (191.5–205.0 s; the human chart's main_riff_4, a false tracker); nothing clipped; work folder 696 MB; peak RSS of the process tree 1.8 GB |
| a 35-s excerpt (95–130 s), `--work` in /dev/shm | 0; OK, 0 chart issues | 162 s | nothing ran past the end (clip counts 0); preview 1 page, 1 gap flagged |
| a 35-s cut (197–232 s) inside a long guitar sustain | 0; OK | 129 s | 1 Expert sustain clipped, the guitar ending 1.78 ms before song.ogg (checked on the folder) |
| the 95–130 s excerpt, work folder by default | 0; OK | 128 s | `work/tmo_excerpt-d1004c46f2e46f3c` in the cache (the key matches the file's SHA-256), 101 MB with `ac/d1004c46`; deepest paths 63 characters below the work folder and 226 below the scratch folder (on Linux autochart's stem folder name is 70 characters, against 32 on Windows) |
| the M3 smoke excerpt's config through `songcharter assemble`, before and after the clip | 1, then 0 | – | §2.13: four `noteAfterAudio` errors before, 1 sustain clipped after |
| the test song's MP3, the final defaults, a copy of its M3 work folder whose stems had been deleted | 0; OK, scan-chart 0 chart issues, 4 warnings (`fillNoCrash` 1, `noFillBeforeStarPower` 3) | 951 s (15.9 min) | separation 322.8 s, drums 28.2, bass 30.8, sections 168.5 and guitar 330.4 s all ran again (their caches were keyed by other stems), on a machine shared with other jobs (M3's run: 169 and 404 s). Every engine's output and the Expert notes of all three parts came out identical to M3's (guitar 1113, bass 789, drums 1590 notes; 24 / 20 / 21 star-power phrases, 25 fills), and the 27 sections too; Expert only. **3 solos:** [167.346, 180.709], [234.966, 258.419] and [317.782, 361.726] s (Solo 1's first half, all of Solo 2, and Solo 3A–3D, unconfirmed), as the solo evaluation predicted on these sections (its third ended at 368.275 s on the GPU take). Preview 7 pages, 6 flags (5 guitar gaps in 4:47–6:17 song time, where the CPU take is sparse, and 1 bass sustain); nothing clipped; work folder 1.19 GB; peak RSS of the tree 10.1 GB (allin1's runner 7.8 GB), as in M3 |

Take Me Out, Expert, scored with `score.py` against the human chart [here, pipeline run; tools: here, 5070; ADTOF: here,
ADTOF test]:

| | guitar F1@50 | bass F1@50 | drums F1@50 | drums kick | drums exact lanes | beat F1 | scan-chart issues |
|---|---|---|---|---|---|---|---|
| `songcharter chart` (CPU) | **0.909** | **0.912** | 0.944 | 0.976 | 0.285 | 0.962 | 0 |
| autochart (GPU) | 0.880 | — | — | — | — | **0.990** | 34 |
| chartgen (GPU) | 0.591 | — | — | — | — | 0.830 | 0 |
| STRUM (GPU) | 0.678 | 0.663 | 0.846 | 0.873 | **0.667** | 0.120 | 28 |
| ADTOF test (unquantized) | — | — | **0.947** | **0.981** | 0.283 | 0.272 | 3 |

- Lane direction (trivial in brackets): guitar 0.667 (0.408) against autochart's 0.622 (0.432); bass 0.871 (0.700)
  against STRUM's 0.748 (0.719). Timing (ours − human, median): guitar −4.8, bass −4.7, drums −3.8 ms.
- Lower tiers, F1@50 Hard / Medium / Easy: bass 0.861 / 0.825 / 0.764 (STRUM 0.500 / 0.285 / 0.000); drums 0.968 /
  0.858 / 0.680 (STRUM 0.770 / 0.681 / 0.619).
- The bass and drums numbers equal the engines' own after-quantizer runs (bass 0.912, drums 0.944 [here, bass and
  drums engine runs]): the pipeline's engine charts are byte-identical to theirs.
- Against the test song's delivered v1 chart (guitar spliced from four autochart takes, STRUM bass and drums), Expert
  F1@50 after removing the median offset: guitar 0.844 (exact lanes 0.182), bass 0.710 (0.282), drums 0.924 (0.794).
  Onsets Expert / Hard / Medium / Easy, ours against v1: guitar 1113 / 874 / 512 / 346 against 1201 / 950 / 584 / 391;
  bass 789 / 613 / 437 / 228 against 658 / 551 / 374 / 234; drums 1176 / 961 / 715 / 601 against 1217 / 1087 / 710 /
  617. Nobody has listened to or played either.

### M4: A release the friend can use (Windows, or WSL if the owner accepts it)
**Superseded:** the route is WSL2 (§9 Q4); M4's plan, scope and acceptance are `docs/work-orders/M4-00-plan.md`.
What follows is the plan for the native route, kept for M4-99.

**Scope:** the local UI (§4.5) and the installer (§4.3).

**Acceptance on the friend's 4070 PC:**
- it installs and runs without help;
- a 7-min song with 1 guitar take finishes in ≤ 8 min. Estimates behind that target [est.]:
  - B2: 6s on GPU 10–20 s [est.]; decoding 107–204 s per take on 3 threads [here, critique]; ADTOF 13–30 s [here]; pYIN 20–50 s [here]; sections and packaging; about 3–7 min;
  - B1: autochart's Expert job 228.8 s, its own separation included [here, 5070], plus the rest; about 5–7 min;
  - Beat This on the 4070 and packaging are [untested];
- peak RAM within the PC's RAM minus 4 GB [est. margin]; VRAM within the card's memory;
- the work folders (§2, work folder) on the friend's profile: the deepest file a run leaves under 260 characters
  (256 with a 20-character user name and a 40-character song name, 3 to spare [code]), and autochart's staging
  files, which are longer on every profile (309 with that name), written by Node without an error; a re-run of the
  same file reusing its folder; pruning to 5 GB with a file in use giving one warning, not a failure, and leaving
  that folder whole (a folder with a file in use in it is expected not to move [inference]; tested only with
  stand-ins that raise `PermissionError` [code]), and deleting a scratch folder that holds a staging file; with the default 4 takes on CUDA, the time target above counts 1 take, so the
  4-take run is timed too (+5.75 min a song on the 5070, §2.7);
- any CPU fallback is shown to the user;
- the test-song output passes M3's non-regression checks against the Linux build (not bytewise: GPU stems and flipped tokens differ);
- the song plays in Clone Hero after a rescan;
- **UI** (v1's M3 acceptance, carried over):
  - the full drop → options → progress → preview → zip / install / workspace flow works on the test song and the clip;
  - preview notes line up with scan-chart's ms times to within one frame;
  - the metronome and beat lines line up audibly and visibly;
  - ×2/÷2 and time-signature edits re-run correctly; the quick fixes recompute star power, lanes, sections, solos and tiers;
  - cancel works;
  - Host/Origin guards return 403; unsupported upload types get 415; a duplicate install gets 409; an unknown folder is refused;
  - fully offline once models are cached.

### M5: Quality iteration
**Scope:**
- a learned or improved drum lane classifier (training data needs the owner's consent);
- bass;
- 6/8 and odd meters, including `tempo.py` time-signature denominators other than 4;
- quick tempo fixes in the UI;
- the stress set: songs above 185 BPM, 6/8 and shuffles, drumless, long (12–15 min) or with long silences, degraded rips (critique G1–G3, G9, G10);
- polish-time logging;
- the per-section regeneration of failed guitar windows (§8).

**Acceptance:**
- each adopted change has a paired development-set gain with a CI excluding 0, and no per-song regression larger than max(0.05, the run-to-run spread);
- it is confirmed once on the frozen test set;
- stress songs pass the gates or are flagged for review, with no crash.

### 5.6 The first three engineering tasks
**Status after the first-chart review** (`main` at e0e4b7e; §2.0): done are the commits, the reducer's tests, the
star-power, solo and section modules, assembly with the scan-chart gate, and the CLI's `assemble` command. Still
open below: the importer check as a repo test, the `start=` changes, the tempo-level HOPO rule, the Easy sustain floor
in `quantize.py`, taps, the band rating and `eval/m1_check.py`.

1. **Importers and the code already written.**
   - Done: `importers.read_chart`, `read_mid` and `read_song` exist (uncommitted), and the parser-equivalence check passed: on the three test-song folders, note times equal scan-chart's `msTime` (worst difference 2.9·10⁻¹¹ ms; 0 flag, lane or sustain mismatches) [here, importer check]. It is a scratchpad script, not yet a repo test.
   - To do: make that check a repo test (fixtures outside the repo, skipped when absent). Commit `importers.py`, `quantize.py`, `reduce.py`, `tests/test_importers.py`, `tests/test_quantize.py`, `tests/test_beatgrid.py` and the `beatgrid.py` changes.
   - Read STRUM's folder with `time_offset` taken from its log's `phase_offset_ms` (0.0697 s on the test song, 0.3001 s on Take Me Out), not a constant.
2. **Validate `beatgrid` on whole songs.** Tonight's runs did part of it (§2.3). Remaining:
   - beat F1@70 and median error against the human maps with `score.py`'s tempo metrics, on all six references, with and without a Beat This start;
   - the median of (beat − nearest ADTOF kick or snare): ADTOF minus human is −1.5 to −6.8 ms on the four Harmonix songs, so the target is +1.5 to +6.8 ms ± 5 ms, Kimochi Warui excluded;
   - on the test song, the offset between the two audits' detectors (M1a);
   - the `start=` changes of §2.3 step 6.
   - Done when §2.3's click/free and phase decisions are confirmed or revised.
3. **Quantizer, reducer, assembly and an M1 check script.**
   - `quantize.py` exists. Add the tempo-level HOPO rule (compare `TimedSong.beats` with ours), change `timed.py`'s "for diagnostics only", align the Easy sustain floor with `reduce.py`, and settle taps (§2.0).
   - `reduce.py` exists; add its tests.
   - Write the star-power, solo and section modules; add a band rating to `ini.write_ini` and `build_song_folder`; then `build_song_folder` and scan-chart.
   - `eval/m1_check.py`: re-runs the audits' reference-free checks on our folder (guitar: beat lines, onsets and slot-AUC, coverage, playability, HOPO flips in the half-tempo stretches; drums and bass: timing, lane direction, ladders, pitch changes, dropped toms) and prints source vs ours against the M1 tolerances.
   - Done when the M1 table fills itself.

**Next after these:** re-run the ADTOF/STRUM kick fusion with de-duplication per grid slot (decides C4), and, for guitar, generate the seeds with `AC_SEED`.

---

## 6. Notes for the first song

### song.ini values

| key | value |
|---|---|
| `name` | Beast Monster Thing (Love Isn't Love Enough) |
| `artist` | Car Seat Headrest |
| `album` | How to Leave Town |
| `album_track` | 2 |
| `year` | 2014 |
| `genre` | Indie Rock (matches the existing Car Seat Headrest charts) |
| `charter` | the owner's choice (§9) |
| `diff_guitar`, `diff_bass`, `diff_drums`, `diff_drums_real` | from §2.12, charted parts only; expect about 3 for guitar (the same-EP human chart averages 3.2 notes/s, max 10) |
| `diff_band` | from §2.12, once `ini.py` can write it |
| `pro_drums` | True |
| `preview_start_time` | the first chorus start in ms on the padded timeline (input seconds + `pad_seconds`, §2) |
| `loading_phrase` | optional, e.g. "Auto-generated by songcharter" |

Omit `delay`, `song_length`, `hopo_frequency`, `eighthnote_hopo` and `sustain_cutoff_threshold` (`ini.py` already does). Never write "Unknown Album".

### Facts
- **File:**
  - The streaming master: the MP3 container reports 412.395 s; the gapless decode is 412.363 s [here].
  - MP3 encoder delay 1105 samples (25.06 ms).
  - Audible from t = 0.
  - The mix decays over 401–405.5 s, falls below −41 dB from 406 s and is digital silence from 410 s [here].
- **Tempo:**
  - About 142.00 BPM (rigid fit 142.0009); first beat ≈ 0.047–0.050 s; about 975 beats, about 242 bars of 4/4, downbeat on beat 0 [here].
  - The drummer wanders about ±20–30 ms around the rigid grid. 800 of 976 grid beats have a drum onset within ±60 ms, and the rigid grid's p95 deviation from them is 47.9 ms, against 31.9–33.4 ms for human maps on two references [here].
  - `beatgrid` chose free mode (0.66 of beats confident; 81 markers at tolerance 0.003) [here, beatgrid run].
- **Entries and ends** [here]:
  - no drums or bass in the intro; the drums enter at 42.70 s and the bass at about 43.78 s;
  - the bass stem is silent from about 402.4 s and the drum stem from about 403 s;
  - the other stem is active until 405.7 s.
- **Bar phase:** from 60 s on, the kick sits on grid phase 0 and the snare on phase 2 [here].
- **Guitar:** mostly 8th-note strumming (83 % of guitar-stem onsets within 25 ms of an 8th) [here].
- **Existing tool outputs** [here, 5070, unless noted]:
  - **autochart Expert:** 1,139 onsets, first note 3.42 s, last 400.85 s; half tempo at 67.2–89.6 s and 218.5–230.3 s; Expert solos at 67.9 s and 218.1 s; 10 named sections; no star power; thin 341–399 s.
  - **STRUM:** one marker at 142.000071 BPM; audio trimmed by 69.7 ms (`phase_offset_ms` in its log; 300.1 ms on Take Me Out, so read it per song).
    - Drums: 1,238 Expert hits from 42.746 s to 401.21 s, +33.9 ms against the proxy, 26 off-grid notes, 71 missed kick-like onsets.
    - Bass: 661 onsets, +22.6 ms, 16 gaps of ≥ 2 s, last note 405.02 s in silence.
  - **ADTOF:** 1,595 notes from 1,185 hits on the 6s drum stem, stem lag 0, sync OK [here, ADTOF test].
- **Sections:** autochart and STRUM agree near 43–44, 90–91, 110–112, 167 and 207–208 s.
  - autochart's names: Intro 1, Verse 1–4, Chorus 1, Bridge 1, Section 1–2, Instrumental 1.
  - v1's allin1 prototype found 16 sections, including four "Solo" labels (Solo 1, Solo 2, Solo 3a, Solo 3b). None is verified by ear.
- **Key and tuning:** key D (Ultimate Guitar), E standard (Songsterr).
- **Style references:**
  - IaSg14's same-EP "I Want You to Know…" (guitar only, 851 markers, 24 sections).
  - InsaneOwO's "Kimochi Warui", which sits about 22–25 ms late; ADTOF's −28.0 ms against it is consistent with that.
  - Human Expert charts of two other Car Seat Headrest songs run 2.73–3.18 notes/s with 68–69 % chords, so our default chord density will read lighter than they do.

### Quirks
- `work/stems/htdemucs_6s/song/*` were separated from the MP3 and are 1105 samples late. Use the ft stems or the ADTOF test's 6s drum stem (both lag 0), or shift the old 6s stems by −1105 samples.
- allin1 deletes stems unless `keep_byproducts=True`.
- Trackers flip between 142 and 71 BPM in this song; autochart did exactly that in two stretches.
- ADTOF on the mix finds false kicks here (54 vs 26 on the stem in a v1 excerpt), hence the fusion.
- The song fits Fretformer's caps (autochart: 933 beats, 3,531 of 8,192 tokens).
- scan-chart reports `playable=false` on a folder without audio; always gate the final folder.
- Lyrics and vocals are out of scope.

---

## 7. Risks and honest quality expectations

- **Guitar frets are the weakest part.**
  - No audio method predicts human lane choices well. autochart's mean direction κ is 0.465, but 0.37–0.39 on the Car Seat Headrest references, and its exact-lane agreement is 0.07–0.41. Rules reach κ 0.20.
  - On those two songs autochart is no better than an 8th-note grid on onsets.
  - Expect correct rhythm with plausible, consistent frets that a charter will change.
- **Our own guitar engine is unmeasured.** Every guitar number belongs to the autochart app (critique E5). If B2 loses to B1 in M2, Goal 2 depends on an AGPL engine run as a separate program, or on option D.
- **Drum lanes.** No ADTOF lane mapper reaches STRUM's 0.687 yet, and STRUM cannot ship. Green (0.40) and blue (0.52–0.55) are weak for both tools; ride vs crash is unreliable when the crash is ridden. The onset advantage of ADTOF over STRUM may shrink once STRUM's lateness is removed [inference].
- **Bass lanes** barely follow pitch in STRUM (0.331 on pitch changes), and our re-laning is untested.
- **Polish is expected.** No measured polish time exists; M5 logs it.
- **Tempo.** `beatgrid` has whole-song runs but no `score.py` beat F1. On the test song its p95 spread on the audit
  yardstick is above STRUM's straight line. On four references its kick-on-1 bar phase failed on 2, and Lucretia has
  long stretches off the human beats (0.26 within 70 ms; Take Me Out rose from 0.84 to 0.986 with the local periods).
  Its Beat This path is untested and needs code changes. Odd meters are weak (downbeat F 0.45–0.67 on 7/4). Rubato,
  fermatas, silent breaks and free islands are untested.
- **Licences:** Fretformer weights are CC BY-NC-SA 4.0; ADTOF's are BY-NC-SA by inheritance, and our port's code licence is uncertain; the Demucs weights are treated as non-commercial; STRUM's licence rests on a badge; SW has no licence. The tool stays free and non-commercial with attribution (§4.2). Not legal advice.
- **Training overlap inflates reference scores:** certain for STRUM guitar on 4 songs, probable for STRUM drums on 3, possible for ADTOF (custom charts) and autochart (undocumented).
- **Single points of failure:**
  - autochart has one maintainer, changes fast (148 commits in 30 days) and has only an internal job contract;
  - STRUM has been idle for 175 days;
  - the Beat This weights sit on a university server;
  - SW's original host is gone.
  - Mitigation: pin every file by hash, and mirror where the licence allows.
- **Nothing ran on Windows or on an RTX 4070.** Unverified: GPU speeds and VRAM, host RAM for any tool, PowerShell 5.1 behaviour, Inno Setup, WSL localhost forwarding (if WSL becomes the friend's route), Smart App Control, and autochart's GPU selection on Windows (a Windows Server CI runner timed out on the display adapter and used the CPU [doc]). The M1 spike, CI and M4 exist to catch these.
- **Host RAM.** STRUM's peak RSS is unmeasured; two runs died in a WSL VM reported at about 15.5 GB [reported in the practicality brief; not logged]. A 15-min song's six float32 stems alone take about 1.9 GB [here, critique]. Our pipeline peaked at 10.1 GB for its process tree on the 6:52 test song: allin1's runner 7.8 GB (all-in-one-infer, fold 0, CPU) while songcharter held 2.4 GB of audio, after 3.6 GB in the separation; 6.6 GB on the 4:01 Take Me Out, where autochart's engine reached 4.6 GB [here, pipeline run]. allin1 is the stage to shrink before M4 (a friend's PC with 16 GB has little margin on a long song) [inference].
- **Extra separation passes.** B1 always runs its own htdemucs_6s; it is not in the CPU estimates. allin1 takes our stems (§2.5).
- **Determinism across devices:** a GPU and a CPU, or two thread counts, can give a completely different guitar take; only cached tokens make re-runs reproducible. Fresh Demucs separations differ unless seeded (§2).
- **Evaluation validity:**
  - chart ground truth is good to about 15 ms;
  - F1 is fooled by the grid prior and by offsets;
  - six songs resolve only large gaps (0.05 needs 36, 51 or 151 songs, by tool pair);
  - the independent human ceiling is tentative;
  - the test-song proxies use two detectors whose offset to each other is unmeasured.
- **Clone Hero behaviour is unverified:** its hit window (often quoted as about ±70 ms), its treatment of `badSustainGap`, and fills inside star power.

---

## 8. Known limitations

### 8.1 Gaps not fully handled, and the plan for each

| gap | what happens today | plan |
|---|---|---|
| Songs above 185 BPM; picked 16ths (critique G1) | M5-01: a grid too slow for its notes is doubled (§2.3 step 7: note density since M5-11; the backbeat recorded), no chord is made of notes distinct in time and the spacing floors are 20 ms (§2.6 step 3). A first grid at twice allin1's beat rate whose halved tempo is under 85 BPM is built again at the pulse (M6-06, §2.3 step 7); a pulse at 85–92.5 BPM stays doubled, and the rules that count beats (star power, the sustain floor) fall under the humans' on the halved song. Open: the second grid's beat phase on a drum stem whose loudest 8ths are the off-beats (§2.3 step 7, open). | The second grid's beat phase (M5-01, open); the beat-counted rules at a slow tempo, a pulse at 85–92.5 BPM, burst slots, the HOPO-state mode and the guard on the 20-song set (M5-99); a forced-strum rule for rule engines. |
| Compound meters and shuffles (G2) | Only octave moves, x/4 only (`TempoMap.from_beats` writes denominator 4); a 6/8 ballad's 16ths land 64 ticks apart. | M5: ternary-level test (inter-beat-interval ratios near 1.5), `TS 6 3` / `TS 12 3` and denominators in `tempo.py`; 6/8 and shuffle songs in the stress set. Until then, flag "check time signature". |
| Drumless songs (G3) | Designed (refine on bass/guitar onsets; a low-evidence flag instead of `beat_grid`'s `ValueError`; gate ADTOF mix hits by stem energy; omit absent parts). Built: the ADTOF engine's hat gate (G3, §2.9; untested on a drumless song), and the pipeline leaves out a part whose engine finds no note [code]. The rest is unimplemented and without thresholds. Inside a drummed song, drumless beats now follow a second stem calibrated on the same song (§2.3); a song with no drums at all still cannot calibrate the second stem. The −22 ms phase offset is calibrated on drums only. | Implement in M3; calibrate the offset for bass and guitar onsets; set thresholds on drumless stress songs in M5. |
| Fretformer driving (G5) | Level mismatch with autochart's grid untested; descriptor knobs (chords, HOPOs, speed) and the Fill-in model unused; a section that fails its checks is only flagged. | M2: ×1 vs ×2 level test, and 1 knob-conditioned take vs seeded takes. M5: regenerate failed windows. |
| Long songs, hidden tracks, long silences (G9) | A guitar take the engine's budget (8,192 tokens, 1,280 beats) cut short is continued in pieces and stitched, and the user is told (§2.7, M5-02); route B2's windows at section boundaries are not built; the DP decoder carries beats through silence; `decode()` buffers the whole song through stdout. | Onsets outside a stem's activity are removed (§2.8); mid-song silences are open (§9, Q23); split long songs at silences or sections; a 12–15 min stress song with measured peak RAM (M5; M3 measured 10.1 GB for the process tree on the 6:52 test song, 7.8 GB of it allin1's runner). |
| Degraded rips and live recordings (G10) | Never measured. | Degraded versions of the references in the harness; live songs in the stress set (M5). |
| Packaging figures (G14) | The lock and sizes predate the final model set. madmom-infer and all-in-one-infer: wheel tags read (py3-none-any), Windows install untested; all-in-one-infer needs torchaudio listed explicitly (§4.3). | Re-lock and re-measure in M4. |
| ADTOF port provenance | Written from reading an unlicensed port of BY-NC-SA code; no provenance record. | A separate module treated as BY-NC-SA, or a G13-style record; ask xavriley for a licence (§4.2). |

The other critique gaps are designed in this version: G4 (§2.3, code change pending), G6 (§2), G7 (§2.9, §2.11), G8 (§2.11), G11 (§4.5), G12 (§3.3), G13 (§4.2), G15 (§2, §4.3), G16 (§2.10).

### 8.2 Unmeasured
- **Engine A (B2):** quality and speed on any whole song.
- **The pipeline:** on the other references (one so far, Take Me Out), with ≥ 3 guitar seeds, on a GPU and on
  Windows; a drumless, a long and a degraded song (M5's stress set).
- **Tempo:**
  - `beatgrid` beat F1 with `score.py` on the references (tonight's runs measured only the share of beats within 70 ms, on four songs; through the pipeline, Take Me Out alone: 0.962 [here, pipeline run]);
  - `beatgrid` with a Beat This start, and `track_beats` on Beat This activations;
  - v1's tempo prototype on the six references with `score.py`;
  - the offset between the guitar audit's and the drums/bass audit's detectors on the test song.
- **Drums and bass:**
  - pYIN re-laning of STRUM's bass;
  - any ADTOF lane mapper better than `drummap2`;
  - STRUM's GPU drum and bass charts of the references after our quantizer (its CPU charts of 3 songs were
    re-scored, §2.8, §2.9);
  - the de-duplicated drum fusion.
- **Scaffolding:** the star-power, fill and reducer rules on a real song checked by a person (the first-chart review
  checked them on the test song, but nobody has played the result); any CUDA run of allin1 (fold 0 since M6-10,
  the ensemble before it); section quality beyond 5 references (4 of them unseen by allin1); 6s-folded vs ft stems
  beyond the test song.
- **Windows and hardware:**
  - any Windows run; RTX 4070 speed and VRAM; host RAM on the friend's PC (the pipeline's peak on the dev CPU:
    §5, M3), STRUM's peak RSS; the friend's RAM;
  - Smart App Control behaviour;
  - autochart's GPU memory; the 4-take CUDA default, its first-take-alone check and its time through the pipeline
    (only stand-ins ran it);
  - the work folders on Windows: path lengths on a real profile, and pruning that meets a file in use (a stand-in
    `PermissionError` only);
  - Beat This and packaging time on the 4070.
- **Clone Hero behaviour:** its hit window, `badSustainGap`, and fills inside star power.
- **Variance and references:** seed variance on the references (only same-seed GPU and CPU pairs exist); the independent human ceiling.
- **Inputs:** degraded rips and live recordings.
- **Listening and play:** nobody has listened to any output or played any chart.
- **Solos and strumming:** solo rules against more than 2 human solos; whether the test song's third "solo" is one;
  under-charting at the beat rate in the friend's sparse stretch (§2.7, §2.10).
- **Tests:** the repo's 472 tests ran for the pipeline's defaults: 469 pass, 3 skip (§2.0) [here].

---

## 9. Open decisions for the owner

| # | question | what it decides |
|---|---|---|
| 1 | **Which instrument(s) does the friend play?** **Answered: Guitar, on Expert** (his feedback on v1, which also asked for Expert only unless he asks for more, and for solo trackers; v1.1 and the pipeline's defaults follow it: §2.10, §2.11). | Which of M1a's rows are judged first (the v1 chart holds all three instruments, so whichever he plays can be playtested now; §5), the M2 order, and the priority of bass (§2.8). Blocks the most. |
| 2 | **Are non-commercial weights acceptable** (Fretformer 2, ADTOF; htdemucs_6s read as NC)? **Decided: yes** (the owner, 2026-11-02): the tool stays free and is never sold. | Whether Goal 2 has a measured-good route at all, and whether M2's engine work is needed. If not, guitar and drums have no measured engine today, and a rules route still needs a permissively licensed separator, which none of the sources found. Blocks the most. |
| 3 | **Decided: B1** (the owner, 2026-11-02). Which guitar route? **B2** (our own driver; songcharter stays MIT and uses no AGPL code), **B1** (autochart's engine as a separate program; we ship AGPL code with its source obligations, plus FFmpeg's LGPL), or **D** (build on autochart; songcharter becomes AGPL)? | §2.7, §4.2 |
| 4 | Must the friend's tool be native Windows, or is WSL2 acceptable? **Decided: WSL2** (the owner, 2026-11-03), after native Windows on 2026-11-02: the friend's PC has Smart App Control on, which blocks unsigned DLLs and Python modules. | §4.3, M4 |
| 5 | Will the friend play from the same MP3 file we chart? | M1a's gate; §2.1; otherwise verify sync against their copy |
| 6 | Should drum fills be charted (they need a fill detector) or omitted (then `noDrumActivationLanes` needs a gate exemption)? | §2.10, §2.13 |
| 7 | Should the provenance-unknown BS-RoFormer SW ever be offered as an opt-in download? | §2.2 |
| 8 | Lower-difficulty density: is the time-floor default (Harmonix-like at 142 BPM) enough, or should a denser, customs-like option be built? | §2.11 |
| 9 | Buy one month of Songsterr Plus ($9.99) for the hand-made tab of the test song, as a near-ground truth? | §3.3 |
| 10 | Will the repo be public and OSI-licensed (free SignPath signing), or private? Is the owner in the US or Canada (Azure Artifact Signing)? | §4.6 |
| 11 | Keep the `cu126` lane, or replace it with CPU plus an "update your driver" message? | §4.3 |
| 12 | What goes in `charter`? | §6 |
| 13 | May we email the Encore team and grow the reference set to about 50 songs? May community charts ever be used to train our models (M5)? | §3.3, M5 |
| 14 | Should we ask STRUM's author to add a LICENSE file? By default STRUM is a benchmark only; any shipped-STRUM route (a separate environment or WSL, after a LICENSE) is the owner's decision. | §2.8, §2.9, §4.2 |
| 15 | May we ask xavriley to add a licence to ADTOF-pytorch, and keep our ADTOF port as a separate module treated as BY-NC-SA? | §2.9, §4.2 |

**Open after the first-chart review** [here, review]. Each question comes from a review finding that survived
verification. "Contested" marks one that a verifier argued against; the fixer then re-checked which side held.

*Grid and quantizer*
- **Q16. Should the 1/24 and 1/32 grids come back for imported sources?** Contested; the refutation held, though
  the finding was right that minimum spacing is no reason to leave them out (§2.6). Keep them out (today): the tool
  sources barely write them (autochart on the test song: three 1/32s and no 1/24; STRUM cannot write 1/24), the test
  song would change by 1 note, and an ungated 1/32 level would keep STRUM's odd-1/32 rounding
  (§2.6). Bring them back: the human references use them (Creep 163 onsets on 1/24 positions, Lucretia 33 on 1/24 and
  109 on 1/32, Drunk Drivers 13), and without them Creep guitar loses 162 of 881 onsets; but those losses were measured
  with human charts as inputs, which are never quantizer inputs. **Recommendation:** keep them out; reopen when a
  source that writes them becomes an input (Engine A keeps its exact ticks anyway, §2.7).
- **Q17. M1's "more than 2 % of onsets moved by more than 25 ms": a gate error, a warning, or an M1 check only? And
  should spans where the source's beat period differs from ours by 1.5× or more be left out of the count?**
  Contested; the refutation held: §2.13's gate lists sync, scan-chart, the self-check and Encore's rules; the figure is
  §2.6's "would change it" trigger and an M1 check for `eval/m1_check.py`; and a warning would fire on every STRUM
  build, where moving STRUM's notes off its 1/32 rounding is what §2.6 asks for. Today each part's count goes to
  `report.json` (`moved_25ms`), information only. On the test song the second stem cut guitar onsets moved > 25 ms
  from 123 to 85 (80 outside the half-tempo stretches; 2 % is about 23), and autochart sits about 10 ms later against
  the audio in drumless stretches than elsewhere (−21.1 against −31.7 ms), so a count against autochart cannot reach
  zero. **Recommendation:** keep it out of the gate; `eval/m1_check.py` reports it per part, without the half-tempo
  spans.

*Reductions*
- **Q18. Drums Hard: kicks 1 beat apart (§2.11 drums step 5), or 8th-note kicks, as all four Harmonix Hards have (All
  the Small Things at 147.5 BPM included)?** Today Hard keeps half of Expert's kicks (human 0.745) and never reaches
  its 0.85 target. With 8th-note kicks: Hard F1 0.918 → 0.944 on the 4 Harmonix songs (both verifiers), and +6 kicks
  (STRUM) and +9 (ADTOF) on the test song, with no errors. Against: Take Me Out's human Hard has almost no sub-beat
  kicks, and Kimochi Warui's Hard would keep 0.984 of Expert's kicks. **Recommendation:** allow them. **Decided:
  allowed** (the owner, 2026-11-02; §2.11 drums step 5).
- **Q19. Should bass get ladder targets of its own?** Bass uses the guitar targets (0.78 / 0.50 / 0.30); human bass
  ladders average 0.889 / 0.609 / 0.453 (§2.11). The verifiers' what-if with denser bass targets: bass F1 Hard 0.872 →
  0.891, Medium 0.840 → 0.898, Easy 0.779 → 0.821; the test song's bass does not change (0.836 / 0.565 / 0.355 either
  way). A bass Hard must stay under the 0.90 of `hardNotThinned` (a warning since 2026-12, §2.13), which 2 of the 4 human bass Hards reach. Also
  open: should bass Medium drop chords, and should the 2-beat Easy bass sustain floor come down? **Recommendation:**
  bass targets of their own, with Hard kept under 0.90; tune in M2. **Decided: bass targets of their own** (the owner,
  2026-11-02; §2.11 step 3). Bass Medium chords and the Easy bass sustain floor stay open for M2.
- **Q20. Easy drums: what decides a section's mode?** Contested; the refutation held. Today a section at or above the
  song's median drum-stem loudness is a two-hand beat and a quieter one a kick/snare beat (§2.11 drums step 7). The
  finding: that matches the human choice in 20 of 36 sections, and removed every kick from 10 of the test song's 19
  sections at the time. Against an Expert-groove rule: it is fitted in-sample, gets 4 of 10 Take Me Out sections right
  (loudness 6), and on the test song (1009 of 1194 non-snare hand gems are yellow) it would make nearly every section
  kick/snare, against "Easy must contain cymbals". A label-based rule needs section names in `reduce` and is also
  in-sample. **Recommendation:** keep loudness; test a loudness margin on held-out references in M2.
- **Q21. 5-fret time floors (Hard 160, Medium 300, Easy 500 ms; §2.11 step 2; see Q8): follow the human p5 gaps? And
  may the ladder apply a class partially or per section?** Contested; the refutation held against the proposed fix.
  The finding: the floors sit above the shortest Harmonix gaps, and whole-class thinning cannot land on the target.
  Against: 160 ms is about the mean human p5 Hard gap (162.75 ms guitar, 163.5 ms bass); a 140 ms Hard floor picks
  the 1/12-note step at 142 BPM and cuts the test song's bass Hard from 0.836 to 0.724; a 390 ms Easy floor drops Take
  Me Out's guitar Easy F1 from 0.736 to 0.582; a 150 ms floor gains on one song only (Lucretia); the partial-class
  ladder was never measured. **Recommendation:** keep 160 / 300 / 500 ms; measure a partial or per-section ladder in M2.

*Fills*
- **Q22. Should a crash be a hard rule for fills?** Today it is a preference, and `fillNoCrash` warns below half
  (§2.10). As a hard rule the ADTOF build loses nearly all its fills, and then its drum star power
  (`noDrumActivationLanes`): ADTOF writes the test song's crashes as hi-hats (3 green cymbals in its Expert), so 0.03
  of its fills end on a labelled crash, against 0.34 for STRUM (the Harmonix test references: 0.63–1.00).
  **Recommendation:** keep it a preference, and fix crash labels in the drum lane mapper (M2).

*Silence*
- **Q23. Onsets in a silence inside the song: remove them, and from what length?** The edges are decided: onsets
  before a stem first plays or after it last plays are removed (§2.8). Inside the song they are only warned about.
  Options: remove those inside a stem silence of at least N s (the critique's "about 4 s", untested), or none, with a
  per-part cut-off key. Measured so far: only the edge rule on the test song (2 trailing bass notes; 25 and 30 dB give
  the same trim). **Recommendation:** keep warnings until the stress set (M5) sets N.

**Open after the engine builds** [here, drums, bass and sections engine runs]. Each comes from a builder's report or
a review of its engine.

*Drums*
- **Q24. G3's reading: is the wide "the stem plays around it" gate (±0.5 s, 40 dB) right, or should a hit need the
  stem's own hat?** The per-hit reading costs the test song a quarter of its hats (289 of 1144, all in drummed
  passages; §2.9). **Recommendation:** the wide gate, plus the absent-part rule for wholly drumless songs; test both
  on a drumless song in the stress set (M5).
- **Q25. Should the ADTOF engine move a colliding tom to a free tom pad, as `quantize.py` does, instead of dropping
  it** (Kimochi Warui: 82)? It belongs to the M2 lane-mapper experiment.
- **Q26. Should the build's own grid period reach the ADTOF engine as `beat_s`?** Ride or crash moves green F1 by up
  to 0.06 with a 2.4 % tempo change (§2.9). Not wired: the pipeline runs the engine before assemble builds the grid,
  so this needs the grid built before the engines. Open; measure in M2.

*Bass*
- **Q27. A merge in a single-note part:** keep the union of frets (today: chords on bass, against §2.8's "no chords"),
  or keep one note (the earlier onset's lane) for parts whose source writes no chords? Needs a part flag in assemble
  and a quantize rule. **Recommendation:** keep one note; re-score the five references. The engine writes single
  notes by design, so a single-note flag would only remove quantizer merges. It does not make "bass has no chords"
  true: one of the five human references charts about 41 % of its Expert and Hard bass onsets as chords, so no chords
  is a style choice, not what the references show. Matching those chords would need real chord detection, outside
  this engine.
- **Q28. Bass sustains:** the pitch-hold rule gives a sustain share 0.18 after quantizing against the human 0.20, but
  per song 0.27 vs 0.10 (Take Me Out) and 0.11 vs 0.43 (Creep). Keep it, or apply v1's gap rule (sustain when the gap
  to the next note is ≥ 0.75 beat) in the quantizer for rule sources? M2.

*Sections*
- **Q29. allin1 on CUDA: the 8-fold ensemble (the code's default until M6-10) or fold 0?** **Fold 0, in the code
  since M6-10** (v0.3.0's gate review: M6's grid rules read allin1's beats, measured on fold 0 only, §2.5). **Settled
  2026-11-07:** on the owner's GPU, fold 0 gave the same beats, downbeats, halving record and sections as the CPU on
  two songs (docs/reports/v0.3.0-gate.md, the owner's GPU check). The evidence before it: after the rules the ensemble measured no gain over
  fold 0 (−0.004 at ±3 s, CI [−0.07, +0.05]); its raw boundaries are slightly better (+0.05, CI
  [+0.006, +0.096]); the CUDA path is untested (§2.5). The solo evaluation adds one song's evidence for fold 0: with
  the solos default ("labels") the ensemble misses the test song's Solo 1 entirely (it calls it Chorus 2B) and makes
  4 false solos on the references against fold 0's 2 (§2.10) [here, solo evaluation; the ensemble as allin1 1.1.0 on
  the CPU]. The ensemble has never run on a GPU in a checked chart; fold 0 has (above).

*Pipeline* [here, pipeline run]
- **Q30. Where does the pipeline's work folder belong?** **Answered** (the owner: "do what you think is best"): in
  the per-user cache, one folder per song file, `%LOCALAPPDATA%\songcharter\work\<name>-<key>` keyed by the first 16
  hex characters of the file's SHA-256 (not by the decode: a key the pipeline has before it decodes), autochart's
  scratch apart in `%LOCALAPPDATA%\songcharter\ac\<8 hex>` for Windows' path limit, the least recently used pruned
  after each run to 5 GB, and `--work` kept for the command line (`cache.py`; §2, work folder). The question as it
  stood: it defaulted to `<out>.work` beside the output, as M3 asked. It holds the decode, the stems (0.8 GB for the
  test song) and every engine's folder, and autochart's takes are complete song folders (`notes.chart`, `song.ini`,
  `song.ogg`); the ADTOF folder holds a chart and an ini. With the output inside Clone Hero's Songs folder, Clone Hero
  would list them as songs [inference; untested in Clone Hero].

Decided by the code since the review, and recorded in their sections: the second-stem grid and the local tempo
periods (§2.3), the odd-1/32 rule (§2.6), the Medium tom/crash and slow-Easy hi-hat rules (§2.11), fills every 4
measures (§2.10), the edge trimming (§2.8), and scan-chart in the gate with the `<output>.failed` folder (§2.13).

**Information to collect at the M1 spike:** `nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv` on the friend's PC; its RAM; the Smart App Control state.

---

## 10. Sources

**Format and validation**
- Clone Hero wiki: https://wiki.clonehero.net/books/clone-hero-manual/page/adding-custom-songs, https://wiki.clonehero.net/books/guides-and-tutorials/page/songini-guide, https://wiki.clonehero.net/books/clone-hero-manual/page/chart-previews-via-the-command-line
- GuitarGame_ChartFormats (.chart): https://github.com/TheNathannator/GuitarGame_ChartFormats
- scan-chart: https://github.com/Geomitron/scan-chart (npm 8.0.3; vendored in `tools/scan-chart`)
- YARG.Core: https://github.com/YARC-Official/YARG.Core
- Moonscraper: https://github.com/FireFox2000000/Moonscraper-Chart-Editor
- SNG format: https://github.com/mdsitton/SngFileFormat

**Charting conventions**
- Encore guidelines: https://docs.google.com/document/d/1XrLKnpL0xawaC90M4lLnhqhExwXM_3JpJnzNqlB_agM
- CSC: https://customsongscentral.com/monthly-pack-submission-guidelines/, https://customsongscentral.com/diff-guitar/
- RBN/C3 rules (Customs Book): https://rhythmgamingworld.com/?p=605284
- Onyx: https://github.com/mtolly/onyx
- midi-ch: https://github.com/EFHIII/midi-ch

**Test song and references**
- https://en.wikipedia.org/wiki/How_to_Leave_Town
- https://open.spotify.com/track/6n3Axk0f9yRo3v6PNolCbk
- https://musicbrainz.org/recording/fbead628-396a-4ad5-9fb6-131b01eef2de
- Songsterr tab: https://www.songsterr.com/a/wsa/car-seat-headrest-beast-monster-thing-love-isnt-love-enough-tab-s597991
- Encore: https://api.enchor.us/search/advanced, https://files.enchor.us/
- Encore request body reference: https://github.com/elicwhite/spotify-clonehero

**Timing and sections**
- Beat This!: https://github.com/CPJKU/beat_this, https://arxiv.org/abs/2407.21658
- all-in-one: https://github.com/mir-aidj/all-in-one; all-in-one-infer: https://pypi.org/project/all-in-one-infer/
- madmom-infer: https://pypi.org/project/madmom-infer/
- SongFormer: https://github.com/aslp-lab/songformer
- librosa: https://librosa.org; mir_eval: https://github.com/craffel/mir_eval

**Separation**
- Demucs (README lines 321–325 on the weight licence): https://github.com/adefossez/demucs
- MVSEP leaderboards: https://mvsep.com/quality_checker/leaderboard/guitar/?sort=guitar
- SW provenance discussion: https://github.com/ZFTurbo/Music-Source-Separation-Training/issues/248
- Mega 53-stem release: https://github.com/ZFTurbo/Music-Source-Separation-Training/releases/tag/v1.0.21
- python-audio-separator: https://github.com/nomadkaraoke/python-audio-separator

**Transcription and auto-charting**
- autochart / Fretformer 2 and 3: https://github.com/dvar0/autochart (pinned `b5a41e8` in `eval/tools/autochart/setup.sh` and `ced7d2a` in `songcharter/runtime.py`), https://huggingface.co/Dvaro/autochart-models
- STRUM: https://github.com/opria123/strum (pinned `9f420cb`), https://arxiv.org/abs/2605.12135
- chartgen: https://github.com/Mechazawa/chartgen (pinned `383d50c`)
- ADTOF: https://github.com/MZehren/ADTOF (CC BY-NC-SA 4.0, code included), https://github.com/xavriley/ADTOF-pytorch (no licence stated)
- ADT_STR: https://huggingface.co/Pierfrancesco/adt-str
- basic-pitch: https://github.com/spotify/basic-pitch

**Evaluation**
- ChartGenEval: https://arxiv.org/abs/2607.12857
- Harmonix Set: https://github.com/urinieto/harmonixset

**Packaging**
- PyTorch release notes and wheels: https://raw.githubusercontent.com/pytorch/pytorch/main/RELEASE.md, https://download.pytorch.org/whl/torch/
- CUDA release notes: https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html; CUDA on WSL: https://docs.nvidia.com/cuda/wsl-user-guide
- uv: https://github.com/astral-sh/uv, https://docs.astral.sh/uv/guides/integration/pytorch/
- Inno Setup: https://jrsoftware.org/isinfo.php
- Code signing: https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options, https://signpath.org/terms

**In this repository**
- `songcharter/`: `audio.py`, `tempo.py`, `chart.py`, `ini.py`, `package.py`, `timed.py`, `beatgrid.py`, `importers.py`,
  `quantize.py`, `reduce.py`, `starpower.py`, `sections.py`, `separate.py`, `takes.py`, `assemble.py`, `pipeline.py`,
  `cli.py`; `engines/`: `autochart.py`, `adtof.py`, `drumlanes.py`, `bass.py`, `sections.py`, `allin1_runner.py`
- `tests/`: `test_tempo.py`, `test_chart.py`, `test_package.py`, `test_beatgrid.py`, `test_importers.py`,
  `test_quantize.py`, `test_reduce.py`, `test_starpower.py`, `test_sections.py`, `test_separate.py`, `test_takes.py`,
  `test_assemble.py`, `test_engines_autochart.py`, `test_engines_adtof.py`, `test_engines_bass.py`,
  `test_engines_sections.py`, `test_pipeline.py`
- `eval/`: `scorer/score.py`, `scorer/scan_notes.cjs`, `scorecard.py`, `drive.sh`, `gpu.sh`, `build_refs.sh`, `refs.json`, `refs/`, `tools/{autochart,chartgen,strum}/` (including `tools/autochart/ac_headless.cjs`)
- `tools/scan-chart/scan.cjs`

**Research documents** (outside the repository; see the table at the top): v1 and its nine research reports with their prototypes (`tempomap_proto.py`, `adtof.py`, `drummap2.py`, `fretmap2.py`, `fretformer_driver.py`, `separation.py`, `sections_proto.py`); the critique and its scripts; the comparison report and its four audits; the ADTOF test; the build checks (beatgrid run, importer check, quantizer check).

---

## 11. Changes from v1

| area | v1 | v2 | why |
|---|---|---|---|
| scope | one tool | two goals; Goal 1 is a merge build of existing tool outputs, gated on which instrument the friend plays | [decision], reversing the comparison's quick route A′ (§1 gives the reasons); comparison §7.1 and §7.4 for the two goals and the gate |
| architecture | stages write ticks | every source returns a `TimedSong` in seconds; only the quantizer writes ticks; two named clocks (unpadded seconds, padded ticks) | `timed.py`; `quantize.py`; no note timed by another tool's map |
| ffmpeg | wheel on Windows | bundled ffmpeg pinned, PATH ignored | critique E12; `audio.py` 27–36 |
| stem cache | FLAC, keyed by the mix | float32 WAV/NPY, keyed by mix, model, parameters, seed and code version | the decode peaks at 1.123 (E12); stale stems after a model change |
| determinism | fixed seeds | plus Demucs's random shift seeded or `shifts=0` | demucs 4.1.0 `apply.py` line 245 [here] |
| stem-lag gate | refuse any lag ≠ 0 | median \|lag\| ≤ 2 samples, correlation floor, skip quiet stems, warn and re-separate | E6 |
| SW | opt-in | not in this version | no licence, disputed origin, CPU cost |
| Demucs weights | "not clear" | treated as non-commercial; downloaded at first run, never bundled | Demucs README vs autochart's notices (C9) |
| tempo | Beat This + level fold + DP + p95 mode test + LOESS | Beat This proposes, `beatgrid` refines on drum (or bass/guitar) onsets; free at ≥ 60 % evidence; max and longest-run checks; free islands; octave control; `tolerance=0.003`; `start=` path needs code changes | C6, C7, G3, G4; the test song's drummer misses a straight line; `beatgrid.py` |
| grid phase | no constant offset | the offset belongs to the detector: −22 ms from `beatgrid`'s envelope peaks, drum stems only | C8 |
| meter | Viterbi x/4 | the Viterbi decides; the kick phase and `beatgrid`'s uncertainty flag drive review; 6/8 in M5 with `tempo.py` denominators | G2; kick-on-1 wrong on 2 of 4 references [here, beatgrid run] |
| sections | fold 0, cited at 0.740 / 0.596 / 0.730 | that figure is the 8-fold ensemble, in-domain; ensemble on GPU, fold 0 on CPU, chosen in M2; Goal 1 from the tools' agreement; 20–30 sections kept | E7 |
| snap grid | straight {1/8, 1/16, 1/32} and triplet {1/12, 1/24} families | 1/16 + 1/12 only, a 1/32-grid source's odd 1/32s to the coarser slot; Engine A keeps its exact ticks through a flag | `quantize.py` (drums snap to 1/16 plus triplets, the sources barely write 1/32s or 1/24s, and a 1/32 level would keep a 1/32-grid source's rounding; spacing is not the reason: a 1/32 is under the 55 ms HOPO spacing only above 136 BPM) |
| HOPOs | natural only, drop every `N 5` | keep the source's intent and write `N 5` flips; unknown where the source's tempo level was wrong (to add to `quantize.py`); below Expert, `reduce.py`'s strum rule | G1, C10; quantizer check |
| guitar engine | Engine A default, justified by autochart's numbers; 3 takes; repeat-consistency selector | Engine A unmeasured; B1 / B2 / D open, benchmarked over ≥ 3 seeds; 1 take by default with cached tokens; token-cap windows; pickups fed; autochart's sampling settings by default | E1, E2, E5, G5, G6, C1 |
| guitar run time | "a few minutes on a 4070"; ≤ 5 min target | about 3.2 min of decoding per take on the 5070, GPU barely helps; target ≤ 8 min, estimated per route (B2 about 3–7, B1 about 5–7) | E1, C2 |
| bass | rules by default (0.863) | Goal 1 STRUM + pYIN; Goal 2 our rules, STRUM a benchmark only; pYIN budget 20–50 s | E4, E10, C5; practicality audit |
| drums | ADTOF fusion "good" (0.844) | whole songs: ADTOF better pad-blind onsets and kicks (not like for like), STRUM better lanes; Goal 1 STRUM; Goal 2 ADTOF plus a new lane mapper, STRUM never shipped; collisions resolved by moving or dropping the tom; 0.813 held-out | E4, ADTOF test, C3, C4, C13, G7 |
| star power and fills | activation lanes per song | `S 64` on every drum difficulty with a target count; lanes first, then star power; drums may get fewer phrases; solos on every guitar difficulty | E11, G16 |
| reductions | greedy padding with Standard/Dense presets and +8 inside star power (Hard kept 97–100 %) | time-floor gaps; a thinning ladder; lanes re-limited before chords; drum hand-pad padding; drum SP coverage; error at Hard ≥ 0.90 of Expert, warning bands | E3, G7, G8, C11; `reduce.py` |
| sustain floor | max(200 ms, 0.5 beat) | max(200 ms, 0.75 beat) on Expert and Hard; Easy 1.25 beats (2 on bass) | E9, C12; `reduce.py` |
| evaluation | absolute M2 targets | one set of per-song non-regression rules with run-to-run tolerances; absolute targets as information until 36, 51 or 151 songs (by tool pair); ≥ 3 seeds; Lucretia separate; post-2026-10 charts by `modifiedTime` and `versionGroupId`; copies screened by κ; Neversoft as a tentative ceiling | comparison; G12; E8 |
| milestones | CLI → harness → UI → Windows → quality | Goal 1 for the friend's instrument(s) + Windows spike (M1a), other instruments (M1b) → evidence (ordered and conditional on the owner) → pipeline → release (with v1's UI checks) → quality | C16; comparison §7.5 |
| packaging | installer in M4 regardless | after the spike; native vs WSL is the owner's call; re-lock with a Windows-wheel check; GPU memory freed and fallbacks shown; non-reserved workspace names; quick fixes that recompute bar-line features; Smart App Control steps; diagnostics; NOTICE; Node per route | G11, G13, G14, G15; practicality audit |
| STRUM licence | "MIT, untested" | "MIT" has no LICENSE file behind it; nothing of STRUM is vendored or shipped | practicality audit |
| ADTOF licence | weights CC BY-NC-SA 4.0 | weights BY-NC-SA by inheritance (host states none); the port's code licence uncertain | ADTOF and ADTOF-pytorch repositories [doc] |
| test-song facts | from excerpts | drum and bass entries and ends, tool outputs and their faults, section agreement, `beatgrid`'s whole-song result, decode length 412.363 s | comparison audits; build checks |
| new sections | — | code status and design-vs-code decisions (§2.0), how results gate decisions (§3.2), first engineering tasks (§5.6), known limitations (§8) | the brief; the checkers' reviews |
| paths | scratchpad paths | repo files or named research documents only | repo-ready |

**Kept out of v2 on purpose:** v1's +8 star-power priority (replaced by the coverage step), the Standard/Dense
presets (replaced by time floors), the 1/32 and 1/24 grids (the sources barely write them, and a 1/32 level would keep
a 1/32-grid source's rounding; open for imported sources, §9 Q16), kick-locked downbeats for Goal 2 (the Viterbi
decides), and the p95-drift click test (critique G4).

**Changes after the first-chart review** (`main` at e0e4b7e):
- **Beat grid:** the internal tracker follows local 20-s tempo periods, and `stats["tempo_check"]` flags missed
  changes (Take Me Out within 70 ms: 0.836 → 0.986). Drumless beats of a drummed song follow a second stem calibrated
  on the same song (§2.3).
- **Quantizer:** the 1/32 and 1/24 rationale is corrected (spacing is not the reason); a 1/32-grid source's odd 1/32s
  go to the coarser slot; assemble keeps only a source's forced HOPO states by default; notes moved more than 25 ms
  are counted, information only (§2.6).
- **Reductions:** on Medium at ≥ 140 BPM a tom or crash outside activation lanes keeps 1 beat, like the hi-hat; on
  Easy at ≤ 120 BPM a hit of only hi-hat or ride may sit half a beat from another hand hit (§2.11).
- **Fills:** one every 4 measures of drumming; a crash is a preference, with a `fillNoCrash` warning (§2.10).
- **Sections:** merge, then split, per run of one label; 26 on the test song (§2.5).
- **Assembly and gate:** onsets outside a stem's activity are trimmed (§2.8); real scan-chart 8.0.3 gates every build
  where node is present; a failed build goes to `<output>.failed`; an output folder with foreign files is refused;
  stricter config checks; CLI exit codes 0–3 (§2.0, §2.13).
- **Guitar:** the v1 chart's guitar is spliced from four autochart takes by per-section agreement (§2.7).
- **Owner questions:** eight new ones from the review (§9, Q16–Q23).

**Changes after the engine merge and the pipeline** (`main` after the merges of `engine-drums`, `engine-bass` and
`engine-sections`, and the pipeline commit):
- **Engines:** `engines/adtof.py` and `engines/drumlanes.py` (drums: ADTOF's Frame_RNN as our own PyTorch module, the
  fusion with the G3 hat gate read as the wide gate, drummap2's lanes, 2x kicks; it reproduces the ADTOF test's
  charts and scores; after our quantizer 0.962), `engines/bass.py` (the bass rules on whole songs: after our
  quantizer F1@50 0.800, κ 0.612), `engines/sections.py` and `engines/allin1_runner.py` (allin1 in its own Python,
  fed our stems, or librosa; fold 0 0.718 against librosa 0.524 at ±3 s on five references) (§2.0, §2.5, §2.8, §2.9).
- **Pipeline:** `songcharter chart <file> --out <dir>` (`pipeline.py`), M3's scope, run end to end on the test song
  (12.7 min on the dev CPU, gate OK) and on Take Me Out (Expert F1@50 guitar 0.909, bass 0.912, drums 0.944; beat F1
  0.962) (§1, §5 M3).
- **Decided by the builds:** allin1 takes our stems, so there is no extra separation for sections (§2.2, §7); allin1's
  weights are tagged MIT and pinned (§4.2); all-in-one-infer installs from pure-Python wheels but needs torchaudio
  listed (§4.3).
- **Owner questions:** seven new ones (§9, Q24–Q30).

**Changes after the review of the integrated pipeline** (`main` after 54b063e):
- **Errors and exit codes:** the errors a user can act on are `errors.InputError` and `errors.ToolError` (also a
  `ValueError` and a `RuntimeError`). Exit 2 is these and `OSError`, so numpy's or torch's own `ValueError` or
  `RuntimeError` inside an engine is a bug (exit 3, traceback printed) instead of "bad input" with one line;
  `pipeline.json` keeps every error's traceback. A timed-out autochart run is a `ToolError`. The beat grid's tempo
  estimate no longer fails on audio under a second (numpy's `mode="same"` returns the kernel's length) (§2.0).
- **Devices:** device auto takes CUDA only when a CUDA kernel runs, for separation, ADTOF and autochart alike, so a
  GPU the torch build has no kernels for gives a CPU run with a warning instead of a failure at separation;
  `--device cuda` is checked the same way before any audio work. For `--device cuda` allin1 is asked for auto, so an
  allin1 Python without CUDA runs allin1 on the CPU (warned) rather than the librosa fallback (§2.0, §2.5).
- **Sections need librosa** whether allin1 is set up or not: it is allin1's fallback. allin1 failing without librosa
  is an error naming both, not librosa's ImportError from inside the fallback (§2.0).
- **Guitar takes** are keyed by the install too (`take.json`), so an updated engine, model set or driver runs them
  again; a take from before this change runs once more (§2.0).
- **Memory record:** `pipeline.json` no longer reports `RUSAGE_CHILDREN`, which is never below songcharter's own peak
  at the spawn (the test song's warm re-run recorded a 2.2 GB "child" where the only child, allin1's probe, peaked at
  0.6 GB); allin1's runner reports its own peak (§2.0).
- **Tests:** the pipeline's stand-ins check the exact arrays each engine gets and key their stems by the mix; new
  tests chart a second song into the same folders, leave out a repeated take with `--takes 4`, pass `--device cuda`,
  meet CUDA that does not run and a busy `<out>.failed`, and raise numpy's and torch's errors and a failing
  component. Each of 25 mutations that undo a fix or slip a wire (the review's seven survivors among them) fails a
  test [here]. A passing test's temporary folders are deleted at once (§2.0).
- **End to end:** the test song charted again gives byte-identical engine charts, take and `notes.chart`, and passes
  the gate (§5, M3).

**Changes for the pipeline's defaults** (branch `pipeline-defaults`, on `main` at 7172d80):
- **The end of the audio:** `noteAfterAudio` is our own gate rule (scan-chart 8.0.3 measures no audio). assemble now
  clips every taken level 1 ms inside song.ogg's end (`clip_to_audio`), with the counts in report.json; the 35-s
  excerpt that failed it passes, and so does a new 35-s cut of Take Me Out inside a long guitar sustain (1 Expert
  sustain clipped, guitar ending 1.8 ms before song.ogg) [here] (§2.13).
- **Levels:** Expert only by default, on the friend's feedback (§9 Q1 answered); `--levels expert|all|LIST` (§2.11).
- **Solos:** `--solos labels|stems|off` or section names, `--solos "Solo 1,Solo 2"`. The default is **"labels"**,
  every section allin1 labels Solo, from the solo evaluation: "stems" (the label and the stem test together) placed
  no solo on the test song, rejecting both solos the friend confirmed (vocals shares 0.561 and 0.863), where "labels"
  covers Solo 2 and half of Solo 1 with fold-0 sections and Solo 2 alone with the ensemble (CUDA's until M6-10); on the
  six references both find 1 of 2 human solos, "labels" with 2 false solos to 1 on fold 0 and 4 to 1 on the
  ensemble. No new mode: the union of the two only adds false solos (§2.10).
- **Guitar takes:** 4 by default when the guitar stage runs on CUDA, 1 on the CPU (1 on every device since
  2026-11-09, §2.7); the first CUDA take alone first, that take alone when autochart moved its transcriber off CUDA;
  `--takes N` as asked on any device. The takes
  experiment behind it is in §2.7, with its verifier's two corrections (3 takes give +0.006 to +0.0105 over one, not
  less; 4 beat 3); `guitar_takes`'s docstring no longer says 3 takes score below 1.
- **Strumming:** the under-charted-strumming detector failed (held-out precision 0.22, no better than an audio-free
  rule, 16ths 0/22) and no fill was built; in the friend's sparse stretch the guitar pulses at the beat rate (§2.7).
- **Preview:** written into `work/preview/` after every build, when matplotlib and librosa import; it never changes
  the exit code; `--no-preview` (§2.0).
- **Work folder (§9 Q30, answered):** `<cache>/work/<name>-<key>` in the per-user cache, autochart's scratch in
  `<cache>/ac/<8 hex>` to keep the files it leaves under Windows' 260 characters (not its staging files, which only
  Node writes), the least recently used pruned to 5 GB; `--work` as before
  (`cache.py`; §2, work folder). A fix on review: a default run on a folder a `--work` run had pinned unpinned it,
  and the `--work` run dropped its scratch folder from the marker; both now keep what the marker held (tested).
- **Summary:** the CLI's guitar line says where the solos went (`, 3 solos (167.3-180.7, ...) s` or `, no solo`).
- **Runs** [here, pipeline-defaults runs; §5 M3]: Take Me Out with the defaults on its warm work folder (exit 0,
  Expert only, 1 take with its reason recorded, gate OK, preview 5 pages, nothing flagged; 300 s, the guitar take
  ran again), then with the final defaults on a copy (61 s, every engine cached, 1 solo at 191.5–205.0 s, a false
  one); a 35-s excerpt (gate OK, nothing to clip), a 35-s cut inside a sustain (1 clipped, 1.78 ms before the end)
  and the excerpt with the work folder in the cache (`work/tmo_excerpt-d1004c46f2e46f3c`, 101 MB with its
  scratch); the test song with the final defaults (exit 0, gate OK, Expert notes identical to M3's, 3 solos:
  167.3–180.7, 235.0–258.4 and 317.8–361.7 s; 15.9 min with separation and every engine run again).
- **Tests:** 39 mutations of the new code (the clip, levels, solos, takes, the preview, the cache, the pruning), each
  failing a test [here]; then tests for the solos default through the CLI (a sung "solo" section gets a solo, and
  none with "stems"), the summary's solo line, and a pinned folder staying pinned with its scratch folder; the CLI
  default back to "stems", the pin dropped and the scratch dropped each fail a test [here].


**Fixes after the review of `pipeline-defaults`** [here, defaults review; each finding reproduced by a verifier]:
- **Ctrl+C after the build:** a Ctrl+C during the preview or the pruning, after assemble had put the build in place,
  exited 130 ("interrupted", the output "as it was"), lost the summary (and with it the `.failed` path) and skipped
  the pruning. Now it stops only that stage, with a warning ("no preview: interrupted", "the cache ... was not
  pruned (interrupted)"), and the run ends 0 or 1 as the gate says, with its summary; 130 now means interrupted
  before the build was in place (§2.0, cli).
- **Solos without the guitar:** `--solos stems` or section names with `--instruments drums,bass` were dropped
  without a word; they are refused (exit 2) as `--takes 3` is. The default "labels" and "off" stay silent.
- **The summary's scratch folder:** named only when the run made it (a run without the guitar makes none); the
  marker and `pipeline.json` keep its path, so a later guitar run's folder is still found by the pruning.
- **A prune that stops partway** (a file in use, a Ctrl+C) deleted a work folder file by file and could leave a
  stems `info.json` beside missing stems, which every later chart of that song then failed as a bug (exit 3). Each
  folder now goes whole into `<cache>/trash` in one rename before it is deleted, what is left there goes with the
  next prune, and the separation cache counts a folder with a missing or unreadable stem as a miss (§2, work
  folder; §2.2). Verified with the stand-in engines and the real separation cache code, NTFS's name order imitated
  and the file in use emulated both ways (its unlink failing; its folder's rename failing, as on Windows): every
  re-chart exits 0 [here]. The rmdir-only failure (the marker already gone, the folder never retried) is gone with
  it: the empty folder waits in the trash.
- **A run that starts while a prune deletes:** the marker is read again before each move and after it, so a run
  that marked its folder after the scan keeps it; two real processes, B marking while A deletes an older folder
  and just before A moves B's, both gave B exit 0 with its folder whole [here]. Left open: a run whose folder is
  moved between its `mkdir` and its first marker write (microseconds) still fails, exit 2.
- **Path lengths:** `cache.DEEPEST` and its test now include autochart's staging files, past 259 on every profile
  (309 with a 20-character profile name), which only Node writes; pruning deletes in Windows' `\\?\` form
  (`cache.long_path`). Neither is tried on Windows.
- **The solos decision's cost** is given per sections source: one extra false tracker every six songs on fold 0,
  about every two on the ensemble (CUDA's until M6-10: fold 0 on every device since), which also misses Solo 1 (§2.10,
  §9 Q29); the pipeline's docstring and the summary above say which sections they mean.
- **Docs:** M1a's status and the stage overview's bass row no longer call Q1 open; the strumming section quotes the
  friend's 2:32–2:35 and gives the window on both clocks; `stem_confirm`'s thresholds are "never tuned", not
  "untested"; the `--work` help and the pipeline's docstring name `$XDG_CACHE_HOME`; the tests row counts main's
  428 tests.
- **Tests,** each failing without its fix (19 mutations, every one failing a test [here]): Ctrl+C in the preview
  and in the pruning (exit 0 and 1); a prune that raises `PermissionError` (exit 0, one warning); solos without the
  guitar refused; the summary without a scratch folder; the stand-in guitar keeping 3 MB in its scratch folder, so
  the work folder's size must count it, and devices shaped like autochart's real summary (`demucs` and `timing`
  None) with three probe cases (demucs on the CPU, no devices, empty devices: 4 takes each); a matplotlib that
  raises a non-`ImportError` on import (one warning, exit 0); the clip clause of the summary's part line; refused
  runs on a song new to the cache making no folder there (the `<out>.work` checks, which could not fail, removed);
  the prune's move, re-reads, trash and sweep; a separation cache with a stem missing or cut short; the home
  folder test setting `USERPROFILE`, which Windows' `Path.home()` reads instead of `HOME` (it failed under
  Windows' lookup, emulated, and passes with it) [here].

**Golden charts** (branch `golden`, on `main` at 77b2afd) [here, golden runs]:
- `eval/golden.py` (`run`, `diff`) and `tests/test_golden.py`; `eval/scorer/scan_notes.cjs` prints each track's
  `calculateTrackHash` and finds scan-chart beside `$SONGCHARTER_SCAN_CHART` (§3.6).
- The release gate (`CLAUDE.md`) and the inspector (`.claude/agents/sc-inspector.md`) name the commands;
  `eval/README.md` says how to run them.
- Tests: the hash (the same notes give the same hash; one changed fret, tick, sustain or star-power phrase changes
  that track's hash only), `--expect`, the diff's statuses, tables and exit codes, and `run`'s kept and private
  folders with stand-ins for the build, scan and scorer (two runs at once, a build writing into a linked stem
  caught). 35 mutations of `golden.py` and one of `scan_notes.cjs` (a constant hash), each failing a test.

**Fixes after the review of `golden`** (four findings; a skeptic reproduced both majors):
- **G1:** the gate reran engines in the new run only, so the old side's came from the kept folders' commit while the
  summary named the old commit: a reverted bass change passed as "identical". Now `--rerun` goes to both runs (the
  gate, the inspector and eval/README say so, with the cost), `diff` fails when the two runs reran different engines
  or when an engine not rerun no longer matches the kept folders' code (`run` checks it with git), and names the
  engine and the kept commit above the verdict (§3.6).
- **G2:** a refused, failed or killed run left the earlier `summary.json` in `--out`, which a diff could pass. `run`
  now clears the folder first, and the gate's commands are chained with `&&` after a `rm -rf`.
- **G3:** without `SONGCHARTER_ALLIN1_PYTHON` the sections fell back to librosa unasked and every part's hash moved
  against the baseline. An engine that runs without being asked now stops the run (exit 2), naming the variable, and
  `diff` fails on sections from different backends.
- **G4:** bad input that is not one of golden's own refusals (an `--out` that is a file) exits 2, and a bug 3.
- Tests: each fix has one that fails without it (16 mutations of the fixes, each failing a test) [here].
