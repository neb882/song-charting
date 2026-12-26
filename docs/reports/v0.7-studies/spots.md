# See it, mark it, fix it: study for v0.7

26 December 2026. [M] measured by me today, [R] read, [G] guess. Songs by label. S = the session scratchpad. My code is in
S/v07/spots/code and proto, my runs in S/v07/spots/runs. Nothing outside S/v07/spots was changed.
To run the scripts again, copy the stem caches back first (gate060/real/cache/ac/<r06> to spots/cache, f3/work/cache/features to spots/cacheref).

## Findings

1. **The redo runs, today, with the files v0.6.0 already installs.** 12.5 s for one try, 47 s for four, 1.1 GB, on 4 CPU
   cores [M]. Every note outside the chosen measures stays, hand edits too, and the app's own gate passes [M].
2. **The redo mostly writes the same thing again, and is not better.** On the 24 worst four-measure windows of r01-r06 the
   score went from .745 to .744 with the engine's own pick of four tries. Picking the best of four with the human chart
   in hand gives .758. 64 of 96 tries are within .02 of what was there; 13 are note for note the same [M].
   So "press a key and songcharter fixes it" is not true of the engine as it is.
   Its style sliders (fewer chords, slower, faster) do not change that either: 128 notes where the human has 6 stayed 128 at the
   lowest speed [M].
3. **The moving highway is cheap and works.** 52 dense lines of our own JavaScript on a canvas draw a 1,443-note chart at
   60 frames a second without a graphics card, 0.3 ms a frame, and follow an `<audio>` element within 5 ms [M]. No
   dependency, no change to the page's security rules. It is worth having alone.
4. **The whole loop already exists, free, in the engine's own app**: playable highway, bar picking, redo with up to four
   versions side by side, style sliders, note editor, song-folder import. It runs on Windows, and in a browser at
   app.autochart.org (answers today [M]) [R: its README]. Building our own editor would be a worse copy.
5. **Nobody has marked a spot, and nobody has played v0.6.0.** The plan of 23 December parks the redo until real players
   have marked 10 spots. Finding 2 is a second reason to keep it parked.
6. **For notes that should not be there, a delete beats a redo.** The engine's known fault is notes where the instrument is silent (54
   guitar notes in a drums-only minute [R: BRIEF]). "Clear these measures" is instant, exact, and needs no engine. The redo did not
   take away one of r04's 128 extra notes in eight tries [M] (whether the guitar is silent there I did not check).

**What v0.7 should do:** the highway with a mark key as one small order, if the owner wants a page feature at all. No redo.
Reopen it on 10 real marks, and then start from the clear, not from a re-roll.

## 1. Does the redo work for us?

**Which code.** The brief points at `inpaint.mjs`. That file is for the older Fretformer 2 and needs a model of its own. Fretformer 3
redoes measures inside `pipeline.mjs` (`inpaintChart`) and `beatDiffusion.mjs` (`inpaintScored`), with the guitar or bass model
we already ship [R]. The call is our usual `generate --job job.json` with one more field:
`inpaint: {chartText, difficulty, regions: [{startTick, endTick}], knobs, tries 1-8, seed}` [R, M]. Both files are in our
install list (engines/fretformer3.py, PROGRAM), so there is nothing to download.

What it does: takes the tempo map from the chart it is given (no beat tracking), widens each region to whole beats, blanks
those beats, writes them again with all other notes as context, and returns every try as note lines. It rates each try with the
model's own confidence ("seam") and picks the highest.

**Time and memory** (r06 guitar, 454 beats, the kept stem tables of the product's run, 3 threads) [M]

| run | time | CPU time | peak memory |
|---|---|---|---|
| 4 measures, 1 try | 12.5-12.7 s (21.3 s the first time) | 29 s | 1.06 GB |
| 4 measures, 4 tries | 42-48 s | 102-112 s | 1.09 GB |
| four spots at once, 4 tries (12 runs, r01-r06) | 43-79 s | 107-189 s | 0.87-1.22 GB |

About 10 s a try, whatever the number of spots. A whole chart of r06 took 468 s and 4.1 GiB [R: gate060/real/new.out].
If the song's kept work was pruned (5 GB budget; r06 keeps 0.57 GB, so about 8 songs [M, G]), it must first be decoded and separated
again: about 65 s and 3.3 GB [R: r06's run.json].

**Outside the measures** [M]
- All other lines of the file are the same set, in all five runs on r06's engine chart. One star power line changed place among lines of the
  same tick, so the file's bytes differ there but no note does.
- Star power and solo lines inside the measures stay; only note lines are replaced.
- On the *finished* chart: I took r06's built notes.chart, moved one note by hand outside the measures, shifted its Expert track back
  by the lead-in, ran the redo, and put the new lines back. Guitar and bass: outside identical, the hand edit
  kept, songcharter's own rules and scan-chart find no error, for all eight tries (code/hybrid.py).
- This works because the finished chart is the engine's chart moved by one constant: on r01-r06, guitar and bass, every onset
  and fret matches after that shift; only some sustains differ.

**Seeds** [M]. The same seed twice: the same file. Seeds 1, 2, 3 and a four-try run: four different files. But "different" is often one
or two notes of 41 (39, 39 and 38 of 41 onsets kept with the same fret), and on bass all four tries were the notes already
there.

**Is it better?** (code/holes.py, read.py) For r01-r06 I took the four worst four-measure windows of the kept guitar chart by
F1 at 50 ms against the human chart, and four random others; four tries each, seed 101 [M]:

| | windows | before | one try | mean of tries | engine's pick | best of 4, chosen with the human chart |
|---|---|---|---|---|---|---|
| worst, F1@50 | 24 | .745 | .739 | .740 | .744 | .758 |
| random, F1@50 | 24 | .981 | .980 | .980 | .980 | .981 |
| worst, right frets too | 24 | .242 | .224 | .226 | .228 | .248 |

- Engine's pick against before, worst windows: 6 better, 4 worse, 14 the same; mean -0.0015, standard error .007, from -.12 to +.08.
- Of 96 tries in bad windows: 4 better by more than .05, 9 worse by more than .05.
- In 11 of 24 bad windows not one onset moved in any try.
- Really different tries came mostly from r05 (busy guitar): some better (.73 to .90), some worse (.83 to .76). r01's "worst" windows were nearly all
  right already, and the redo spoiled one of them (1.00 to .88).
- The model's own score did not find the better one: in r05's first window it picked .81 when .90 was there.
- Limits: six well-known songs, perhaps in the engine's training; "worst" by F1 is not "what a player dislikes". A player's bad spot may be
  a matter of frets or feel, where another version could please him and no score would show it. The windows were picked because
  they scored low, so chance alone should have lifted them a little. It did not.

**Do the sliders help?** The engine takes five (speed, chords, technique, movement, repetition, 0 to 6), so a reason could set one:
"Too many chords" to chords low, "Extra notes" to speed low, "Missing notes" to speed high [M: code/knobs.sh, knobs2.py, two tries each]:
- r06, two ordinary spots. Chords at 0: 4 chords instead of 8 in one, 11 as before in the other. Chords at 5, speed at 0 or 5: the same onsets
  as with no slider in both.
- r04's four worst windows, where we write 128, 32, 31 and 32 notes and the human 6, 8, 14 and 8: at speed 0 we write 128, 30, 31
  and 32; at speed 2: 128, 30, 32 and 32.
- r06's and r03's eight worst at speed 5: one gained .03 in both tries, two gained .10 and .03 in one try of two, one lost .02, four stayed.
- With a slider a try costs about 20 s instead of 13, since each step runs twice.
So one context decides: the notes around the hole and the sound. A slider for a whole song may do more; for a hole it does next to nothing.

## 2. The smallest useful version of each part

**A. The highway (see it).** One canvas on the Done screen and in Your charts, for the part and level chosen in the Listen box.
- Notes come from a new address that returns what `importers.read_song` already reads (0.03 s, about 70 KB a part [M]). The sound is the
  Listen render we have (about 5 s to make [M]) or song.ogg, played by the `<audio>` element, which is also the clock.
- Space plays, arrow keys jump a measure, a half-speed button (the browser keeps the pitch [M]), one drag to seek.
- Drums need kick bars and cymbal shapes; do guitar and bass first, drums second in the same order (the drummer is a reader too).
- Size M: a new static/highway.js of about 200 lines, app.js +60, server.py +40, tests +150. A builder and a reviewer; no golden charts, since charting
  does not change. The bars: section "Bars".
- **Worth it alone? Yes, modestly.** It shows a chart in seconds without Clone Hero, to the owner and the drummer most of all, and gives
  old-against-new a picture for a release note or a blind pair. The preview picture already shows every note, still.

Proof of concept: proto/highway.js: perspective lanes, sustains, hammer-ons, star power, beat and measure lines, a red band over a
marked stretch (proto/shot.png). On r05's guitar in headless Chrome with the graphics card off: 0.3 ms a frame median, 3.7 ms worst,
60 fps. With a real song.ogg playing for 8 s: no frame where the clock stood still, 5 ms spread. Not tested: Bluetooth or TV sound delay
on Windows, which needs one offset slider or nothing.

**Reuse the engine's player? No.** It has a good one (src/highway/, 11,700 lines, drawn on canvas or WebGL, tied to React), under
AGPL-3.0-or-later. songcharter is MIT. Putting it in our page would put its licence on what we ship. We run the engine as
a separate program today; that line is worth keeping. RiffChart and Autochart both have such a player since November and December
[R: players.md], so ours is a convenience, not news.

**B. Mark with a key (mark it).** M while the highway plays: the current part, the time less about half a second (he presses late [G]), widened
to its measure. It appears as a red band and in the spot list we have.
- Today a mark is 5 actions once he is on the page: open the line, type m:ss, choose the instrument, tick a reason, press the button [R: app.js]. With
  the key it is 1, plus a reason later or never.
- ui/feedback.py must accept a spot without a reason ("not said") and, optionally, an end time. Old records stay readable.
- Size S on top of A: app.js +60, feedback.py +25, tests +60. **Worth it alone? No**: without the highway there is nothing to press at.
  With it, it is nearly free, and it is the only cheap way to get the 10 marks that decide about C.

**C. Redo the spot (fix it).** One button on a marked spot: four tries, shown one after the other on the highway ("as it was, 1, 2, 3, 4"),
keep one.
- Size L: fretformer3.py +80 (the job, the result's checks), a new redo.py of about 200 (splice, lower levels, star power, gate, record), a job kind in
  ui/jobs.py +80, server.py +60, app.js +120, tests +350, the diagnostics' and the docs' words. Full review: it writes charts.
- **Worth it alone? No, on finding 2.** A minute's wait to get the same notes back is worse than no button.

**C2. Clear the spot.** The same splice with no engine: this part's notes in the marked measures are removed, star power refitted. Size S-M (about half
of C's redo.py, no wait, no job). The right answer to "Extra notes" where the guitar is silent.

**D. A line that points to Autochart** for people who want to edit. Size S: three sentences in docs/guide and one on the Done screen. Its app opens a song folder with
a notes.chart and keeps its timing [R: its README and clone-hero-compatibility.md]. I did not test our folder in it. For the
friend this is a second app, unsigned on Windows, which Smart App Control may block [R: its README, docs/install.md]; the browser version avoids that.

## 3. How a redo or a clear meets the rest

- **Hand edits.** Kept, if we start from the finished notes.chart and not from the engine's kept chart (tested, above). Edits inside the
  measures are lost, so say so first. If he moved the tempo map by hand, refuse: the audio would no longer line up.
- **Which file.** The chart in songcharter's library, not the copy in Clone Hero. `clonehero.changed_by_hand` tells when the installed copy was edited; then say
  "you changed the copy in Clone Hero; this one does not have that", and let him choose.
- **Keep the old one.** Swap through assemble's `keep_folder`/`_swap`, as charting again does, so undo is "put the earlier one back".
  A new version (`:v2`) for each redo would fill Your charts with near copies.
- **Ratings and spots.** The record belongs to a notes.chart hash. After a redo the page says "you rated an earlier chart" and the list is
  empty. Wrong here: the other spots still stand. A redo must carry the spots over and note the one it answered.
- **Star power.** Lines stay, notes under them change. A phrase left without notes is `emptyStarPower`, which fails the gate. `starpower.fit_chart` already moves or drops such
  phrases; run it on the part.
- **Lower levels.** Hard, Medium and Easy are made from Expert. Reduce the part again, take only those measures, and run
  `check_reductions` at the edges. If a lower level was edited by hand there, leave it and say so.
- **The queue.** One engine at a time (memory: 4.1 GiB for a chart, 1.1 for a redo). A redo behind a charting song waits up to 8
  minutes on this machine. A clear needs no engine, only the lock on that song's folder.
- **Clone Hero's copy.** Must be installed again. The game knows a song by its notes.chart, so his scores on that song start over [R: players.md, its score file is keyed by the MD5 of notes.chart]. The
  page should mark the installed one as older, as it does now after charting again.
- **Reproducible.** The chart is no longer "this input with this seed". Record each change in report.json `pipeline`: part, ticks, seed, tries, the
  chosen try, the hash of the chart it started from. On the CPU the same record gives the same notes [M: one repeat]. After a restart of the machine the engine can differ
  [R: BRIEF], so the kept file stays the only sure copy, as today.
- **Drums.** Not possible in v0.6.0: only the guitar and bass models are installed (packaging/autochart/models3-files.sha256), and
  drums come from ADTOF.

## 4. How would we know a redone spot is better?

- **The player:** old and new of the same measures, looped, with the Listen tones, switched by one key, labelled only 1 and 2. He keeps one. "Keeps the new one" is the only
  measure that means anything here, and it is recorded without asking him for a rating.
- **The model's own score** says how sure it is, not how right. It did not pick the best try on r05.
- **The scorer** needs a human chart, so it can never judge the friend's own song. On songs with one it says whether notes are at the right times;
  about frets it says little: they count as right in .39 even where the times are right in .98 [M, the random windows].
- **The gate** says the file is playable, no more.

## 5. Would the friend use it?

Honestly: the highway once or twice, the key rarely, the redo hardly ever [G].
- He plays in Clone Hero, and our own instructions tell him to close songcharter first [R: journey.md]. The moment he feels a bad spot, our page is not
  there. Later he would have to find it again.
- We have no sign that he has ever charted a song himself, rated one or marked one, though v0.5.0 has had both since November [R: journey.md].
- For an evening of play, the next song beats the repaired measure.
- The likelier users are the owner (is this one good? is new better than old?), the drummer, and someone who edits charts. The last one is better served
  by Autochart or a chart editor.
- What would prove me wrong: he sends one message with a time in it ("at 2:10 it goes mad"). That is a mark. Count those too.

## Bars, fixed now

- **Highway:** on the owner's or friend's PC, one song: a note crosses the line on its tone, judged by eye and ear, and stays there after a jump and at half speed. Automatic: in the browser
  test, drawn time against the audio clock within one frame (17 ms), and the note count drawn equals `read_song`'s.
- **Mark key:** from hearing it to a saved spot in one key press; the saved spot's measure holds the time pressed, in the browser test.
- **Redo, to reopen:** 10 spots marked by real players on v0.6.0 or later. Then, on those spots, blind old against new: he keeps the new one in at least
  7 of 10. Below that, drop it for good. (If all were coin flips, 7 or more of 10 happens 17% of the time; it is a small test and says so.)
- **Clear:** reopen if 3 of the 10 say "Extra notes".

## Unknown

- What real players would mark. All of section 1 rests on windows a scorer dislikes.
- The time on the friend's processor. Mine is 4 cores of a server.
- Redo on songs charted by the old engine, on drums, and across a tempo change made by hand: not tried.
- Whether Autochart opens our folder cleanly, in the app and in the browser.
- Whether the redo does better on a hole where the guitar is silent, or on the 22 s hole one fresh song has: not tried; the fresh songs are not for tuning.
