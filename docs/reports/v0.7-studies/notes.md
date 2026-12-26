# v0.7 study: better guitar and bass, and what 0.6.0 may have got wrong

2026-12-26, read at 0.6.0. Planning only; no app code. **[M]** measured for this study (scripts in `code/`, output in `out/`, rules fixed in
`DEFS.txt` before each number), **[R]** read (source named), **[G]** a guess. "Fresh" = the 24 songs of the fair test (f01-f24; bass on nine),
four kept takes each. "References" = r01-r06, eight kept takes each. F1 = notes at 50 ms against the human chart. Intervals are 95 %, over songs.
Nothing was tuned on the fresh songs. Everything ran on this machine's processor; nothing here has seen the friend's PC.

## Findings

1. **We separate every song twice, and the second time buys nothing I can see.** Demucs makes our stems, then the engine makes its own. Given our Demucs
   stems, the engine writes as well as with its own: guitar −.002 [−.017, +.009] on six references, bass +.005 [−.009, +.021] on five, two takes each
   [M]. The second separation is 80-100 s of the 188 s the engine takes for a 4-minute song, its memory peak (3.3 GB; the notes alone 1.1) and
   171 MB of the download. It must still be shown on the 24 fresh songs.
2. **The engine is held to 3 threads on every PC.** That is this machine's four cores less one. From 2 to 4 threads its time falls from 180 to 120 s, and
   the chart is the same bytes; the curve says about 90 s at 8 [M; the last G]. His other steps already use all cores but one [R `default_threads`].
3. **The engine does not know where its guitar is wrong.** Its own score of a finished chart barely ranks the 24 songs (rank correlation with F1 0.11), and
   the bars it picks to redraw are no worse than the others. A warning built on either is noise. [M]
4. **One warning is worth showing, and the page has it already:** "gap", for a guitar hole of 4 seconds or more while the stem plays (12 of 18 right on
   the fresh songs, none on the references). Holes of 2 to 4 seconds, which it flags too, are wrong 14 times in 19. No other warning tested is
   right two times in three. [M; my hole rule is close to the page's, not the same]
5. **Picking the better of two takes without a human chart: not worth building.** Agreement with the other takes beats chance on guitar
   (0.68 [0.55, 0.80], 24 songs) but wins +0.007 of a possible +0.018; the engine's own score does not beat chance (0.59 [0.47, 0.70]). [M]
6. **"A chart can differ after a restart" is too broad.** What moves is the beat finder's small-number version, and only when the *processor type*
   changes, which happens to a rented machine, not to a PC. A machine started anew on the same type gave the same bytes. The full-size version is the same on
   every type tried, and 15-45 s slower a song. [M]
7. **Bar lines are the weakest thing we ship that nobody has counted.** On 12 of the 24 fresh songs our measure lines match the human's under 90 %.
   One song (f19) is 6 % because allin1 outvotes the engine, which had it right (98 %). Using the engine's own bar lines, changing metre and all,
   gives 0.854 against 0.777, +0.077 [+0.014, +0.170], better on 10 songs and worse on 2. [M]
8. **If 0.6.0 fails on his PC, his zip will not tell us why:** the engine's own error log and its stage times are not in it. Each missing
   fact costs a question and an answer across a day. The fix is small. [R code]
9. **Too many tap notes on some songs.** Six songs of 30 get more than a fifth of their notes as taps; on five of them the human has under half as many
   (two have none). [M]

## What v0.7 should do

| # | item | recommend |
|---|---|---|
| 1 | His zip explains an engine failure and where the time went; mirror switch for the models; answers ready (section 6) | v0.7, or the first fix release |
| 2 | One separation instead of two | v0.7 if its gate opens (24 songs, one reading) |
| 3 | Threads follow the PC | v0.7, checked on the owner's PC first |
| 4 | The engine's sure bar-line vote beats allin1's | v0.7 |
| 5 | The page's gap flag starts at 4 seconds | v0.7 |
| 6 | Correct the words on repeatability | v0.7 (words) |
| 7 | The engine's bar lines as time signatures | v0.7 if its gate opens |
| 8 | Short sustains kept; fewer taps as a choice | v0.7 if the friend asks for it |
| 9 | "This one may be rough" from a second take; Done before the pictures; engine's sections for allin1's | later |
| 10 | Seed picking, fewer steps, removing notes over silence, all other warnings below, full-size beat finder | drop |

## 1. The weak spots, and whether a warning would be right

**How big** [M unless said]

| what | fresh songs | references |
|---|---|---|
| guitar F1, mean; songs under .75 | .858; one (f07 .53: twice the human's notes) | .92; none |
| next lowest guitar | f01, f24 .76; f03, f21 .80; f14 .81 | r01 .79 |
| bass F1, mean; lowest | .896; f07 .81, f13 .83 | r01 .81 (takes from .49 to .98) |
| spread between takes (SD in a song) | guitar .021, bass .020; widest guitar .12 (f24) | bass .059, all of it r01 |
| holes of 8 s and more, guitar | 10 in 96 charts, 5 songs; the human plays in 6 of them | none in 48 |
| holes of 8 s and more, bass | 16, the human plays in 1 | 18 (r01), in none |
| guitar notes over our silent guitar stem | 6,739 of 101,205; 26 % have no human note (other notes: 14 %) | 4,398; 28 % (10 %) |
| 10-second stretches under F1 .60 | guitar 10.7 % (19 songs), bass 1.6 % | guitar 5.5 % (2 songs), bass 3.7 % |
| bass moves in the right direction | 76 % of 19,864 | |
| same fret when the note is right | guitar 31 % (single notes 37 %, chords 12 %), bass 47 % | |
| our chord is a human chord / a human chord is ours | 67 % / 53 % | 83 % / |
| our open note is a human one / a human open is ours | guitar 70 % / 63 % (by song 40 / 48); bass 30 / 30 | |
| our tap is a human tap / a human tap is ours | 40 % / 74 % | 19 % / |
| our sustain is a human one / a human one is ours | 76 % / 64 % (bass 76 / 77) | 79 % / |

A wrong fret is mostly not an error a player hears: the direction and the shape matter, and two humans differ in frets too [R charting-conventions].

**Warnings, tested as if they were flags on the page** [M]. "Right" = the share of flags that point at something really wrong; "hits" = the share of
wrong things flagged; "false" = the share of good places flagged.

| flag | fresh: right / hits / false | references: right | verdict |
|---|---|---|---|
| guitar hole 8 s+, stem not silent | 6 of 10, three of five songs | no flags | keep: today's "gap" shows it |
| guitar hole 4-8 s, stem clearly playing | 6 of 8 | no flags | keep |
| guitar hole 2-4 s, same test | 5 of 12 | 0 of 7 | stop flagging |
| bass hole 8 s+ | 1 of 16 (1 of 4 with the stem playing) | 0 of 18 | no |
| 8+ guitar notes in a row over the silent stem | 53 of 184 (29 %) | 27 of 91, one song | no |
| the same, with guitar, keys and "other" all silent | notes: 44 %; right on 3 of 5 songs | 86 % on r01, 0 % on r02 | no |
| 8+ bass notes in a row over the silent bass | 0 of 2 | 14 of 14, all r01 | too few to say |
| 10 s where two takes agree under 70 % (guitar) | .60 / .28 / .02 | .37 | no; needs a second take too |
| the same, bass | .11 (9 flags) | .79, all r01 | no |
| the engine's own weakest bars (its redraw picks) | .10 / .37 / .43; chance is .11 | .04-.06 | no |
| the lowest tenth of a song by the engine's own score | .11 / .11 / .10; chance is .11 | .05, chance .06 | no |
| chord, open, tap, HOPO or sustain where two takes differ | .49-.51 each | .50 | cannot work, see below |
| bass move where 0.5's bass goes the other way | .52 / .78 / .19 | | no |
| song: a fifth of the notes or more are taps | 4 of 5 songs have under half as many | 1 of 1 | true, but he sees it himself |

- A yes/no kind (chord or not) on which two equal takes differ is wrong in one of them, so such a flag is right half the time whatever we do. Only a
  second opinion better than the first could help, and 0.5's bass is not one: where they differ ours is right 48 %, the old one 46 %.
- **Whole songs.** How far two takes agree ranks songs by F1 fairly well (guitar .64 fresh, .83 references; bass .92 and 1.0). The four worst guitar songs
  are among the five that agree least. A line such as "Two tries came out quite different: this song may be rough. Chart it differently gives
  another" could be honest, but costs a second take on every song (26-45 s guitar here) and only f07 is really bad. Later, after his words.
- The holes on f13 and f21 are long enough to spoil a song (11-18 s with 18-27 human notes). Redrawing such places is the "spots" study's.
- Removing notes over silence costs .030 F1 [R f3-trim]; the humans chart most of them.
- Sustains: our shortest-sustain rule turns 1,463 of the engine's sustains plain; the human holds 60 % of those. F1 on sustains is .672 without the rule,
  .572 with it [R new-engine-sustains]. By its bar it stays; it is the first thing to reopen if he says "notes are cut short".
- Taps: f01 25 % (human 0), f03 63 % (11 %), f08 27 % (12 %), f24 23 % (0), r01 47 % (10 %); f10 30 % (26 %) is fine. The engine has a taps setting we
  leave at its default [R]; untested.

## 2. The same chart again after a restart

| beat finder, same song, same threads [M] | raw beats against today's |
|---|---|
| kept from the first day's machine; today's | the same, 6 of 6 songs |
| today's, told it has no matrix unit (AMX) | the same, 6 of 6 |
| told it has no AVX-512 (like most home processors) | 4 to 14 of ~400 beats one 20 ms frame off, 6 of 6 songs |
| told it has AVX-512 without its small-number part | 14 of 437, and 4 beats fewer on r06 |
| kept from the restarted machine of Dec 24, another processor model | 6 of 437, 5 of 358 |
| 1, 3 or 4 threads | the same, 2 of 2 songs |
| **full-size beat model**, with and without AVX-512 | **the same as each other, 2 of 2 songs** |

- **Cause.** The two beat graphs are 8-bit ones, and the library rounds those differently on each processor type. A cloud restart can put the machine
  on another processor. I could not reproduce the exact Dec 24 result, so which part of that processor did it is open.
- Separation gave the same bytes on both processors (r06) [R fair test]. The notes too: r03's guitar and bass came out byte for byte the same with and without
  AVX-512, and the same as the copies kept from Dec 24 [M]. So the beat finder is the only part seen to move.
- **For us** it matters more than for him: a golden chart of the new engine fails on another build machine unless its beats are kept with it.
- **On his PC** a restart changes nothing here, so today's promise ("the same until it restarts") can become "the same on the same PC; another
  processor can move some beats". The kept take stays the song's copy all the same.
- **A fix exists, and is not worth it:** the full-size graphs (82 MB more). On this processor 50-54 s against 35-41 s; without AVX-512 76-97 s against 42-44 s.

## 3. Speed

**Where the 7 min 48 s went** (r03, 4:01, processor only [R the gate's log; split of the engine M, scaled])

| step | seconds | on a PC like the owner's, with a card [R estimate.py] |
|---|---|---|
| read the file | 2 | 1-2 |
| Demucs: our stems | 158 | 9-14 |
| drums | 18 | 4 |
| sections (allin1) | 31 | 40-72 |
| **the engine: its own separation** | **~80** | the same: it uses the processor only |
| the engine: beats | ~50 | the same |
| the engine: guitar notes, bass notes | ~30, ~25 | the same |
| build and four audio files | 39 | 16, twice with "split" |
| pictures and checks | 27 | 11 |

So with a card the engine is about 60 % of the wait [G]: only the engine is worth speeding up for him.

- **One separation instead of two** [M]. I gave the engine's note models our kept Demucs stems in place of its own (drums, bass, guitar, piano, other; the
  vocals channel stayed the engine's, because this study may not open a vocal track), with the same beats:

  | F1, two takes from our stems / mean of eight from its own (their range) | guitar | bass |
  |---|---|---|
  | r01 | .789, .730 / .794 (.743-.829) | .547, .928 / .754 (.490-.980) |
  | r02 | .915, .932 / .924 (.914-.933) | |
  | r03 | .955, .952 / .935 (.920-.952) | .973, .964 / .934 (.913-.952) |
  | r04 | .995, .984 / .988 (.933-.997) | .995, .990 / .993 (.984-.999) |
  | r05 | .911, .894 / .899 (.875-.912) | .975, .974 / .980 (.975-.984) |
  | r06 | .973, .975 / .975 (.972-.976) | .944, .905 / .912 (.874-.936) |
  | **ours minus its own, over songs** | **−.002 [−.017, +.009]** | **+.005 [−.009, +.021]** |

  That passes the bar set before (guitar no more than .010 under, as a mean), but six songs cannot rule out a loss of .017. It saves ~80 s less the
  10-15 s to turn our stems into the engine's tables, of 464 here and of maybe 300 on his PC [G].
  **Not shown yet:** our vocals stem as the sixth channel, and songs the note models cannot have been trained on (the references are old and well
  known). The gate is one reading on the 24 fresh songs: about 65 min of Demucs and 50 min of notes on this machine [G, from the times above].
- **Threads** [M, r03 guitar from nothing, one run each]:

| threads | separation | beats | notes | all | chart |
|---|---|---|---|---|---|
| 2 | 98 | 51 | 29 | 180 s | same bytes |
| 3 (today) | 75 | 40 | 26 | 143 s | same bytes |
| 4 | 59 | 38 | 21 | 120 s | same bytes |
| 8 | | | | ~90 s [G, from the curve] | |

  My own test, fixed before, asked for the same stem tables too, and that failed: 753 of 5 million values differ by the last rounding step at 3 threads.
  So a thread count belongs to the recipe of a chart, as the rules already say, and it is already in the engine's key. A PC with slow and fast cores may
  gain less, or lose: hence the owner's PC first.
- **A graphics card for the engine:** at best its separation and beats go to a few seconds [G]; the part that writes notes stays on the processor by the
  engine's own rule [R]. It has never run on a card under Linux, and needs the 82 MB beat graphs. With one separation gone, what is left for the card
  is the beats (~50 s). Not before the two items above: together they take the engine from ~190 to ~80 s on eight cores [G].
- **Fewer drawing steps:** 24 down to 12 saves about 12 s on guitar and 10 s on bass, 5 % of the wait, for a loss nobody has measured. Drop.
- **Demucs beside the engine:** with a card, the card's stages (55-90 s) could run while the engine uses the processor: a fifth to a quarter of the wait [G].
  Memory: 3.2 GB for the engine and up to 4.2 for allin1 [R], in the 12 GB the install gives WSL on a 16 GB PC. If the engine takes our stems, only
  the drums, the sections and the beats can overlap, so choose one: the single separation first. Without a card it gains nothing.
- **Progress and time left.** The page shows a range and a time left that held in 69 of 72 looks [R f3-page]. The engine reports each step's share; Demucs,
  allin1 and the 1.26 GB lyrics download show none. On his PC Demucs is ten seconds; the lyrics download is the one that looks stuck. Later.
- **Done sooner:** say Done when the song folder is ready and draw the pictures after: 27 s here, 11 there. But the flags come with the pictures. Later.
- **allin1's place.** It gives the bar phase (30 songs: never better than the engine's, once worse) and the section names. The engine writes names too: 10 a
  song against 14, three in four within 3 s of one of allin1's, the same kind of name in 99 of 180 [M]. Nobody has judged which are better. Dropping
  allin1 would save 40-72 s and its memory. Later: it needs a person's eye, and the drums-only chart still needs beats.

## 4. Choosing between takes without a human chart

Pairs of kept takes whose F1 differ by more than .005. "Gain" = the F1 won by keeping the best of four by that sign, against their mean. [M]

| sign | guitar, 24 songs (113 pairs, 23 songs) | bass, 9 songs (35 pairs, 8 songs) | references |
|---|---|---|---|
| **the engine's own score (primary)** | .586 [.474, .698]; gain +.007 [+.002, +.012] | .615 [.358, .856]; +.006 | guitar .54, bass .60 |
| closest to the other takes | **.682 [.554, .802]**; +.007 [+.001, +.014] | .635 [.410, .819]; +.004 | guitar .72, bass .64 |
| fewer notes over silence | .594 [.533, .662]; +.002 | .569 [.487, .663]; −.004 | .54, .58 |
| fewer notes | .576 [.425, .724]; +.002 | .540; −.003 | .70, .57 |
| the best by the human chart (ceiling) | +.018 | +.013 | +.014, +.060 |

- The primary sign is not shown to be better than chance. The one that is needs three takes or more and wins less than the vote of four already measured
  (+.0092 [+.0041, +.0152], "cannot tell" [R new-engine-takes]). All of it rests on 24 guitar songs and nine bass songs.
- The only big prize is r01's bass (+.30 for a good draw). One song cannot carry a rule. If he meets one, "Chart it differently" is the way out.

## 5. Bar lines, odd metres, changing metres, shuffles

The app writes 4/4 throughout, with one phase voted by the engine and then by allin1. Measure lines within 70 ms of the human's, F1 [M]:

| | the app now | engine's phase, 4/4 | engine's bar lines as they are |
|---|---|---|---|
| fresh, mean | .777 | .813 | **.854** |
| against now | | +.036 [−.001, +.108] | +.077 [+.014, +.170] |
| better / worse by .02 | | 1 / 0 | 10 / 2 |
| references (4/4 but for marks in r05) | .994 | .992 | .992 |

- **The overruled vote.** The two votes differ on 2 of 30 songs: f18 (the engine unsure, both equally bad) and f19 (both sure; the engine right). So the change
  costs nothing on the other 28, and its gain rests on one song.
- **Mostly not odd metres.** Only f18 (37 signatures) and f20 (12/8) are odd right through; f03, f04, f10, f14 and f16 have a few odd bars. The gains (f24 .47
  to .83, f14, f02, f16, f12, f20, f22, f13) come mostly from single short bars, the song's or a slip of the beat finder's, after which a fixed 4/4 stays off.
- **Harm:** f09 1.0 to .93 and f23 1.0 to .89: stray bars of 2 and 3 in a steady song. A rule is needed (believe a change only if the bars after it stay
  shifted), and it must be tested on songs that are not these 24.
- **Odd metre as such:** the engine calls no song 3/4, 6/8 or 12/8. The human's 12/8 shuffle (f20) comes out as a mix of 3 and 4 (beats F1 .28, bar lines
  .55 to .65). Nothing to build there; the swing fix of 0.6 already keeps shuffled notes.
- **Tempo at half the human's** on f07, f15 (and f01): their bar lines stay at .65 whatever we do.
- **Cost:** the tempo map can already hold bars of any length (`TempoMap.from_beats`); assemble refuses all but one 4/4. Lead-in, sections, star
  power and the easier levels count in fours: ~200 lines with tests [G].

## 6. The first ten things that could go wrong for him, and what to have ready

A fix release took 37 minutes from first commit to tag last time (0.5.1 [R git]) and CI 23 [R slim study]; the days go into finding out what happened.
So: more in the zip, answers that need no release, and a branch cut from the 0.6.0 tag with the version, notes and install rehearsal ready to run.

| # | he says | most likely | have ready |
|---|---|---|---|
| 1 | "The update stopped" | 1 GB from two hosts, one address each; or under 10 GB free | the "paste the line again" answer. A mirror switch exists for the program (`SONGCHARTER_AUTOCHART3_URL`), none for the models: add one; keep our own copy (slim study) |
| 2 | "The new engine failed", every song | a library or a file missing in his WSL; a damaged model | the engine's `stderr.log` tail in the job's log and the zip (now one line survives). A damaged model must say "paste the install line again", not "choose the old one" |
| 3 | "It was stopped, out of memory" | 4.1 GiB peak with a game open; WSL still at half of RAM because it was not restarted | answer: the zip's doctor-now.json shows if the 12 GB are in force; `wsl --shutdown`, chart again. The single separation cuts the peak |
| 4 | "It takes 15 minutes" | processor only, 3 threads, a busy PC | the engine's step times kept (they are deleted on success); then the estimate for his PC can be corrected from the zip |
| 5 | "It doesn't use my graphics card" | true for the new engine | one sentence for him: the stems, drums and sections do; the engine cannot yet |
| 6 | "This song is bad" | a bad draw (r01's bass, f07) | "Chart it differently" gives a new draw, or the other engine. Ask for marked spots; a script that reads his feedback.json against the kept take, tried now on a made-up one |
| 7 | "It writes notes where no guitar plays", or "nothing where it does" | stray notes over silence (not flagged on purpose); a hole | which instrument plays there? Three such songs, then reopen the silence rule for passages where nothing plays. "Redo these measures" is the spots study's |
| 8 | "The beat lines are off", "star power is in a strange place" | f19's case, or a slipped bar | item 4 finished on a branch; his zip (assemble.json has both votes) |
| 9 | "It feels worse than the old one": too many taps, notes cut short, too easy | the style changed with the engine | the two rules as ready branches: sustains without the floor, and a "fewer taps" choice. Until then the old engine is one click away, so do not remove it before he has played |
| 10 | "The song isn't in Clone Hero", or a second copy appears | Songs folder on OneDrive or moved; the update kept an old choice | clonehero.json is in the zip; the answer names the folder box. Not new in 0.6.0, but the first thing he will try |

## What could make this wrong
- 24 songs, nine with bass, one charter each. Where one song carries a result (f19, r01) it says so.
- The references may be among the songs the note models learned from: both sides of the Demucs test would then be flattered alike [G].
- Flag rates were read on songs that shaped no rule here, but I looked at many flags; the 4-second line was drawn after seeing the numbers.
- Seconds were taken while other agents ran light jobs; ratios are safer than seconds.
- Not measured: anything on Windows, WSL or a card; section names against a human's; the engine's taps setting; our vocals stem in the engine.
