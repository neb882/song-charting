# v0.7 study: drums

2026-12-26. Planning only. Numbers: **[M]** measured for this study (scripts in `work/`), **[R]** read (source named),
**[G]** a guess. F3 = Fretformer 3's drum model; s1 and s2 are its two seeds. "Fresh" = the 13 songs of the fair test
with pro-drum charts; "references" = the five with drums, r1-r5 in the order of `fair/check-ride/lib.py`. Hat = yellow
cymbal, ride = blue, crash = green. Nothing was tuned; the fresh songs were only counted.

## Findings
1. **The switch to F3 is worth more than any naming work.** Pads F1 on the fresh songs is .745 with ADTOF and .836 with
   F3 (+.091). Perfect cymbal names on ADTOF's hits would give .817 (+.072). So: the switch first, naming after. [M]
2. **F3's cymbal errors are half wrong names, half cymbals not written.** Of the human's cymbals F3 gets 72-73 % right,
   gives 14 % the wrong name, misses the moment for 2-3 %, and for 10-11 % writes the hit but leaves the cymbal out (almost always
   a kick or snare whose cymbal is dropped). ADTOF: 62 % right, 19 % wrong name, 19 % not written. [M]
3. **Ride against crash is not the main mix-up on the fresh songs.** About 70 % of F3's wrong names have the hi-hat on
   one side; ride/crash is about 30 %. [M]
4. **The wrong names sit in few songs.** One fresh song (f23) holds 30-32 % of F3's, three hold half. On the references
   two songs hold 78 %, and there whole passages are swapped, not single hits. [M]
5. **Part of this may not be an error at all.** When F3 differs from the human's name, ADTOF gives F3's name in 43-45 %
   of cases (fresh) and 74-75 % (references). Either both mishear, or the charter used a convention (a second crash on
   blue is an accepted one). Without a second human chart we cannot tell which. [M]
6. **Two human charters' agreement on cymbals cannot be known on this machine**: no song here has two human charts.
   It is the most useful number we lack, and small to get: nine songs of the older 20-song set had a second human
   drum chart [R set20-v03.md]; neither the set nor the second charts are here.
7. **Naming by sound: real, but no cheap win yet.** The sound separates the three cymbals within a song (90 % of each
   class kept, but 74 % already from the 60 ms *before* the hit, so much of it is context). Trained on four songs and
   used on the fifth it falls to 56 %, far below F3. It needs a model trained on many kits. [M]
8. **A person could mend about half of it in two moves.** Swapping cymbal lanes over a stretch of bars, twice at most, chosen
   perfectly, gives F3 +.025 to +.028 pads on the fresh songs and +.065 on the references: more than the bar a namer would
   have to pass, with no model and no licence. It is large in f23, f08, r1 and r2, small elsewhere. [M]
9. **An open way to run the blind test exists.** 1,238 rock-type tracks with drums, 2:30-5:30 long, carry Creative
   Commons licences that allow a chart to be added and shared. The owner need send nothing. [M from the list, licences read]
10. **ADTOF's removal saves code and one licence, not space.** About 1,090 lines, 3.6 MB and 13-30 s a song. PyTorch
   and Demucs stay. The install grows by about 360 MB. [M lines; R times]

## What v0.7 should do
| # | Item | Recommend |
|---|---|---|
| 1 | Blind drum test on openly licensed songs, 8 pairs | v0.7, first |
| 2 | F3 drums as the engine (order 7), built ready, default only on the drummer's yes | v0.7 if its gate opens |
| 3 | How far two humans agree on cymbals | v0.7, internal, small |
| 4 | F3 drums as an off-by-default choice with no verdict | only if no verdict comes by the build's freeze |
| 5 | "Swap these cymbals" over bars the user picks | v0.7 if the drummer's complaint is cymbals |
| 6 | Cymbal namer by sound, stage 1 then 2 | later: after 1, 2 and 3 |
| 7 | Remove ADTOF | later: the release after F3 drums ship |
| 8 | Seed votes, ADTOF's names on F3's hits, sound groups, density rules | drop |

## (1) Where cymbal errors come from
Source: `fair/check-ride/data.pkl` (the scorer's readers, aligned, disco flips undone), `work/decomp.py`, `agree.py`,
`more.py`, `last.py`. A hit pairs within 50 ms. Fresh songs, 8,191 human cymbals: [M]

| | right | wrong name | no hit there | hit, cymbal left out |
|---|---|---|---|---|
| ADTOF, all | .617 | .195 | .083 | .105 |
| - hat (5,467) | .708 | .117 | .078 | .097 |
| - ride (1,731) | .501 | .273 | .101 | .125 |
| - crash (993) | .321 | .484 | .081 | .114 |
| F3 s1, all | .719 | .144 | .029 | .107 |
| - hat | .815 | .081 | .024 | .080 |
| - ride | .467 | .292 | .050 | .192 |
| - crash | .633 | .239 | .022 | .106 |
| F3 s2, all | .732 | .142 | .023 | .103 |
| - hat / ride / crash right | .811 / .537 / .639 | .085 / .274 / .230 | .025 / .015 / .021 | .079 / .174 / .110 |

References, 2,777 human cymbals:

| | right | wrong name | no hit | left out | hat / ride / crash right |
|---|---|---|---|---|---|
| ADTOF | .738 | .178 | .070 | .014 | .876 / .645 / .389 |
| F3 s1 | .777 | .204 | .009 | .010 | .971 / .638 / .306 |
| F3 s2 | .779 | .204 | .011 | .006 | .975 / .638 / .303 |

- F3's largest single cymbal gain, crash, is a fresh-song result: on the references its crash is worse than ADTOF's.
  One reference (r2) explains most of it: both engines call its crash passages ride.
- Left out: 720 of F3 s1's 805 are a kick or snare the human also has, with a cymbal on top. 324 of the 805 have F3's
  own hi-hats within a beat on both sides, so for most a "fill in the steady hat" rule has no hat around to copy.
  Putting every one back would give +.020 pads (median song +.010): not worth a rule. ADTOF: +.027.
- Extra cymbals: F3 s1 adds 301 hats with no human hit and 453 on a human hit without a cymbal, of 5,652 it writes.

Mix-ups, share of wrong names: ADTOF ride/crash 39 %, hat with either 61 %; F3 28-30 % and 70-72 %. On the references
ride/crash is 43 % and 46 %. PROGRESS.json's ride/crash emphasis comes from ADTOF's older sets (47 % on 19 songs).

Concentration, fresh songs. Wrong names: ADTOF f23 20 %, f10 16 %, f18 11 % (top 3 = 47 %); F3 s1 f23 30 %, f08 12 %, f18 9 % (52 %);
F3 s2 f23 32 %, f08 11 %, f14 9 % (52 %). Not written: ADTOF f03 27 %, then f10, f01, f18 (top 4 = 62 %); F3 f10 31 / 24 %,
then f01, f18, f03 (68 / 66 %).
In f23, 77-79 % of F3's cymbals have the wrong name. On the references r1 (rides on the beat, called hat by both
engines) and r2 (crashes on the beat, called ride by both) hold 78 %.

What fixing names could give, pads F1, mean over songs:

| Hits from | now | perfect names | median song | ride and crash counted as one |
|---|---|---|---|---|
| ADTOF, fresh | .745 | .817 (+.072) | +.065 | .776 |
| F3, fresh | .836 | .892-.894 (+.057/.058) | +.033/.038 | .853 |
| ADTOF, references | .793 | .866 (+.073) | +.050 | .826 |
| F3, references | .828 | .914 (+.086) | +.054 | .869 |

Without its biggest song F3's fresh ceiling is +.044. Leaving alone the hits where both engines agree against the
human, it is +.036. That is the realistic ceiling for a namer; a real one gets a part of it.
**Moving whole passages** (`work/passages.py`; the best stretch of bars and the best swap of lanes, picked knowing the human's
chart, so an upper bound). [M]

| Moves a song | F3 s1 / s2, fresh | F3, references | ADTOF, fresh |
|---|---|---|---|
| 1 | +.018 / +.019 | +.049 | +.028 |
| 2 | +.025 / +.028 (median +.015) | +.065 | +.034 |
| 4 | +.034 / +.034 | +.070 | +.040 |

Two moves on F3 s1: f23 +.114, f08 +.082, f02 +.036, f13 +.030, r1 +.169, r2 +.129; the other songs under +.02.
Two thirds of the lost ride hits outside such passages are single accents, which no move mends [R new-engine-fair-test.md].
F3 is sure of its wrong names: of the hits at least one seed misnames, both seeds give the same wrong name for 74 %
(fresh) and 99 % (references). So more takes, or F3 scoring its own names again, cannot mend much.

## (2) Two human charters
Checked: the public references, the fresh songs with their spares, and the packages in `eval/sng` by name only. One human
chart per song. **Cannot be known here.** [M]
What is known: on hit *times* two humans agree at drum F1 .86-1.00 on nine songs [R set20-v03.md]. Names were not compared.
The per-song pattern hints at charter choice: on f23 half of the hits all three name have both engines against the
human; on r1 and r2 37 %; on ten of the thirteen fresh songs 7 % or less. [M]
The order: fetch again the songs with two human pro-drum charts, run both charts through the scorer's readers as if one
were the engine, and report names-right by class, ride and crash merged, and wrong names per song. Bar, fixed now:
**if two humans' pads gain from perfect names (mean over at least 6 songs) is .04 or more, stop naming work** (F3 at
+.057 is then near human disagreement). Under .02, naming is a true weakness. Between, only stage 1 below.
Risk: some second charts may be five-lane, which cannot be compared [G]. Fetching the packages may need the owner's go-ahead.

## (3) Naming cymbals by sound
What I tried on the references only (`work/probe.py`, then `probe2.py`; spectra of the mix and the drum stem at the human's
cymbals, a plain linear classifier, its one setting fixed beforehand). [M]

| Test | Mean share kept |
|---|---|
| Within a song, five time blocks: mix / stem / both | .868 / .898 / .905 |
| Same, only the 60 ms before the hit | .738 |
| Trained on four songs, used on the fifth: mix / stem / both | .476 / .537 / .561 |

Pads F1 on the same songs: F3 as it is .828; F3's hits grouped by sound with the best possible name given to each group,
3 groups .811, 6 groups .847; a classifier taught by F3's own names .818. Groups help r1 and r2 and hurt r3 and r4. So a
method with no outside teacher is a dead end, and one with a teacher needs many kits. Licences read live on Dec 26:

| Source | Licence | Use |
|---|---|---|
| dettato-drums (kit model, 0.19 M weights; names closed/open hat, ride, bell, crash) | Apache-2.0, code and weights | can ship; author's own numbers only, none for ride v crash; slow on a CPU; its page warns that some training sets carry non-commercial terms |
| STAR Drums (18 classes, 124.5 h, 181 GB; real songs, drums played again by samples) | BSD-3 for the set, each song's own CC licence in its LICENSE folder | best training set for a small namer of our own; parts can be fetched (range requests work) |
| E-GMD (444 h, 43 kits, electronic, no band) | CC BY 4.0 | extra kits; no band around the drums |
| MDX23C DrumSep (ride and crash stems) | none stated for the weights | **cannot ship**; at most a research bound |

Most promising: **our own small namer, trained on STAR Drums, that names F3's cymbal hits by passage** (one name for a run of
hits, as both the errors and the players go). Try the ready Apache model first: it costs a day and may end it.

The experiment:
- **Names only.** Hits, times, kicks, snares and toms stay fixed. The same code runs over F3's hits and ADTOF's hits.
- **Stage 1, about a day.** The ready kit model at the given hits, on the drum stem. References only: about 20 minutes of
  audio, some 2 hours of machine time [G from its page: a 15 s clip took 87 s on a laptop CPU, loading included].
- **Stage 2, 3-5 days, only if stage 1 misses its bar but its sound scores beat F3 on r1 or r2.** Train on about 10 h of
  STAR's training split (about 15 GB of the 181), choose everything on STAR's validation split, then one run on the references.
- **Data split.** Training and choices: STAR only. Development check: the references, plus the songs of item 3 if rebuilt.
  Final test, once: at least 12 *new* pro-drum songs charted after the engine's training date and not among the 24
  (43 clean ones were left in the pool; 13 of the 24 drawn had pro drums, so about 20 may be there [G]). The 13 fresh songs: no
  choice is made on them.
- **Primary bar.** Pads F1 with the namer minus the same engine's own names, mean over the test songs: **+.02 or more,
  with the 95 % interval above 0.** Guards: hat kept no more than .02 lower; no song down more than .03.
- **Kill at the development check** if the references' mean is under +.02 or any song falls more than .02.
- With 12-13 songs the test can see about +.02 to +.035 [G: the gain from perfect names spreads .059 over songs, a real
  namer's less]. A +.01 namer is invisible, and the player would not notice it either.

Why later: at most +.036 to +.058 on F3; the answer to (2) may close it; two moves by hand already give its bar; and training on
synthetic drums alone has hurt on real songs (cymbals -.130 in one project [R m9/research/drums-ai.md]).

**The button instead** (item 5): on a song's page, pick bars and swap two cymbals (two swaps make any order); it edits the kept take
at all levels and marks it as edited by hand. Small to medium, 150-250 lines [G]; no engine run. Check: only cymbal lanes in the
picked bars change, on every level; the final check passes; charting again keeps the edit. The drummer must hear that a passage is
wrong; whether he bothers is unknown. It works for ADTOF's charts too.

## (4) F3's drums as a choice without the drummer
**Can it be built?** Yes. `engines/fretformer3.py` already lists "drums" with its model, and the pipeline sends only
drums to ADTOF. Order 7's work is the engine table, the models list and sizes, one word on the page, the guide and tests:
about 8 files, 150-250 lines [G]. The scorer's rule allows it: "cannot tell" bars a new default, not a choice.

**Is it wise?** Not on the page before the blind test, for four reasons:
- The friend plays guitar. It gives him one more question and, if fetched for everyone, about 370 MB more.
- It un-blinds the only drummer: he would know which engine he is judging.
- Nobody has played v0.6.0. A release for a choice nobody asked for breaks the project's own rule.
- A choice few people find tells us nothing, and both engines must then be kept and tested.

**What to do instead.** Build order 7 now so the switch is one line, and hold it. When the test answers:
F3 wins, it is the default and ADTOF stays selectable for one release; ADTOF wins, F3's drum entry is dropped. If the
drummer gives no answer by the v0.7 freeze, or splits, ship it off by default under "advanced", its model fetched only
when first chosen. That is the one case where the choice is worth its upkeep: the measured gain is large
(pads +.091, 95 % +.054 to +.127) and the only guard broken was ride, by one song (f08) [R fair test].

Costs if it ships as the default: 362 MB on disk (1.0 to 1.4 GB of F3 models [R PLAN.md]); drums take a median 52 s and at
most 115 s of model time a song on 3 threads, against ADTOF's 13-30 s [R kept run logs, f3-pipeline.md]; and like
guitar and bass, output may differ after a restart, so the kept take is the only copy.

## (5) What ADTOF's removal saves
**Saved:** `adtof.py` 445, `drumlanes.py` 269 and its tests 372 lines [M], with small parts of about ten other modules; 3.6 MB of
weights; 13-30 s a song; the one CC BY-NC-SA part inside the app's MIT code, and the unlicensed port noted in NOTICE; the
ride/crash density rule and the drum-only snapping path.
**Not saved:** PyTorch (Demucs, allin1 and the lyrics aligner need it); Demucs (split audio, stems, lyrics and allin1 input); disk
(about +360 MB net); the non-commercial limit (F3's own licence has one too).
Also lost: the only drum engine whose chart can be made again byte for byte, and the fallback if F3's files vanish. Check first
that `drumlanes.py`'s double-kick rule is not needed on F3's kicks. If PyTorch goes later (another theme), ADTOF is
one of four users, so its removal is necessary for that but far from enough.

## (6) The blind test
**Content: 8 pairs plus 1 hidden repeat**, about 2 minutes each, so 35-40 minutes of play. Each pair is the same song, beat
grid and audio; only the drums differ. Songs are picked by what the drums do, before either chart is made, never by result:
two songs with a hi-hat verse and a ride chorus (unlike kits); one with the crash ridden on the beat (r2's failure); one with fast
double kick; one with tom fills; one with the drums low in the mix (his complaint); one half-time or shuffle; one sparse with ghost
notes (F3 writes ghosts and accents, ours never did). The repeat is one of these with the sides swapped, to see if he answers the same.

**Questions per pair:** which would you keep (A or B, no ties)? Then: whose cymbals fit the song better, whose hits, and
one line on what annoyed you most.
**Rule, fixed now.** Primary: pairs where he keeps F3. 6 or more of 8: F3 becomes the default. 2 or fewer: ADTOF stays and F3's
drums are dropped. 3-5: off-by-default choice. By luck alone 6 of 8 comes 14 % of the time (7 of 8: 4 %); acceptable
here because the measurement already leans to F3. If the repeat contradicts itself, ask for four more pairs.
Second reading: if cymbals are his complaint on F3 in 4 or more pairs, the "swap these cymbals" button opens.

**Songs without the owner.** From the lists of the MTG-Jamendo dataset: 8,666 rock-type tracks of 2:30-5:30, 1,820
of them tagged with drums, and **1,238 of those without a no-derivatives term**: BY-NC-SA 574, BY-SA 385, BY 175, BY-NC 104. [M]
- Prefer **CC BY** and **BY-SA** (560 tracks). BY-NC and BY-NC-SA also work: the pack is free and goes to one person.
  Avoid ND: cutting an excerpt or shipping it with a chart may count as an adaptation. For SA the pack carries the same licence.
- The dataset is for non-commercial research and its metadata is CC BY-NC-SA 4.0. Use it only to *find* tracks; take the file and
  the licence from the track's own page and save that page's licence line on the day.
- Second source: the Free Music Archive; its guide allows adaptation for non-ND licences and CC0. Not usable: MUSDB18-HQ ("educational
  purposes only").
- Each folder's `song.ini` credits the track; a CREDITS file lists source, title, artist, licence, link and "drum chart added".
  The pack stays out of the repository.
- Not checked: Jamendo's own terms of use (the page gave no text here). Read them before the first download.

**How to run it.** `tools/pair.py` makes the pairs and keeps the key apart; one real pair was made with it. About 1.5-2 hours of
machine time for 8 songs [G from 8 minutes a song]. Before sending: open one pair in Clone Hero (never done; needs a PC), and
give both sides the same delay, since a tempo map or folder detail could give the engine away. Sending is the owner's step.
Other routes: his own songs on his own PC (he knows them better, but it needs F3's drums and the pair tool in the app); or the fresh
songs, charted by both engines already, whose audio is copyrighted: the owner's decision, and not needed.

## Dead ends, so nobody repeats them
- Voting over F3's seeds: 74-99 % of the wrong names are the same in both seeds. [M]
- ADTOF's names on F3's hits: lowers the mean gain from .091 to .071. An oracle picking the right engine at each hit: only
  +.017. Votes over a passage: +.003 at most. [R fair/check-ride]
- A density rule: fed the human's own hits it keeps 24 % of crashes. [R m9/judge-drummer.md]
- One lane swap for a *whole* song (an oracle): helps f23 (+.08 to +.10), r2 (+.124), r1 (+.020), no other song by .005. [M]

## Not known
Whether the drummer prefers F3, and minds wrong names more than missing hits. How far two humans agree on cymbal names. Whether r1, r2 and
f23 are the charter's choice or the engines' error. Whether the ready kit model tells ride from crash in a dense mix. How many new pro-drum
songs are left for a fair final test. F3's drums' time and memory on a real Windows PC (measured on this Linux machine only).
