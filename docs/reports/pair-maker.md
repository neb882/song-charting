# The pair maker (tools/pair.py)

Branch pair, commit fa3dc60, on main 9ce5b86. Files: `tools/pair.py`, `tests/test_pair.py`, a short paragraph
in `eval/README.md`. No charting code changed, so no golden run is needed.

`python tools/pair.py A B --audio SONG --part drums --out DIR --key FILE [--seed N]`

## How it does what the order asks

- **One place for the difference.** Each chart's silence is measured: its folder's audio against `--audio`, to the
  sample, which also shows it is the same song. Without audio in the folder: report.json's `lead_in`; else none; a
  songcharter chart with neither is refused. Both folders then get the same audio with 2 s or a little more of silence
  in front, and in both charts everything before the first measure line inside the song gives way to whole empty
  measures that end on that line. The [Song] Offset is 0 in both. A tempo is a multiple of 0.001 BPM, which costs under 0.1 ms.
- **Resolutions**: the least common multiple, so every tick is whole. A beat that is not a whole number of ticks, or a
  common multiple over 100,000, is refused.
- **The gate** is `assemble.verify_folder` with scan-chart required. The one error forgiven is `noSections`, because
  this tool takes the sections out. No star power and no drum fills are never errors there (STYLE_NOTES). Any other
  error refuses the pair, and nothing is written.
- **The names** come from the chart that knows more, gaps filled from the other, whichever was given first. The song is
  called "Title (1)" and "Title (2)" in the song list too: without the number the player could not say which one to keep.
  The charter is "Blind test", the difficulty 3 in both, pro_drums the same in both.
- **The key** holds the draw, the seed, the SHA-256 of what went in, the silences and what the gate named. It is refused
  inside DIR (through a link too), as DIR.zip, or over an existing file.

## Reused, and where songcharter's own code is not exact

Used: importers' block splitter, line parser and note rules (they keep ticks), TempoMap, write_chart, write_ini, encode_ogg,
verify_sync, verify_folder. Not used, or changed: `read_song` gives seconds, not ticks, so it only checks the result;
`FretNote` has one length for a chord, so `Chord` writes each fret's own; `build_song_folder` encodes once per folder;
`zip_folder` takes one folder and the files' own dates; `runtime.extract_zip` has no size limit and no check for links.

## Decided here (the orchestrator read the tool and agreed)

1. **Roll lanes** (`S 65`, `S 66`) are taken out of both. The order names them neither as kept nor as taken out; it
   lists what is kept, and they are not on that list. In the real pair only the new engine's chart had any (2), so they
   would also give it away.
2. The charts' **own tempo maps stay**, as the order says, and they are a tell for somebody who opens notes.chart and
   knows the engines: one has a marker on most beats, rounded to 0.5 BPM, the other fewer, to 0.001. On the screen
   it shows only as beat lines. "Nobody can tell from the files" holds for everything but the tempo map and the notes.
3. A chart is refused when its last note is more than a quarter of the song from the other's last note.

## The real pair: creep, drums (A = golden/wave3d, B = own-s1), seed 1

Checked with scan-chart's own note times on the source folders and on the made ones, not with the tool's reader:

```
lead 88200 2.0
A silence measured 111274 expected 111274 | notes 1150 1150 | same pads and flags True | worst ms 0.0055 | playable True tracks 1 sections 0 star power 0 | scan-chart ['noAlbumArt'] [] ['noSections'] | gate named ['noSections']
B silence measured 0 expected 0 | notes 1204 1204 | same pads and flags True | worst ms 0.0 | playable True tracks 1 sections 0 star power 0 | scan-chart ['noAlbumArt'] [] ['noSections'] | gate named ['noSections']
audio same bytes True same samples True length 0
against the song: sync OK: worst offset 0.00 samples over 9 windows, lowest correlation 0.995, length difference 0 samples
swapped 1 notes.chart differs
swapped 1 song.ini same
swapped 1 song.ogg same
swapped 2 notes.chart differs
swapped 2 song.ini same
swapped 2 song.ogg same
swapped charts trade places: False False
```

Both pass the gate. "Differs" and "False False" are the number in the chart's Name: without that line, folder 1 of one run
is byte-identical to folder 2 of the other, both ways (compared by SHA-256). The pair, its .zip and its key stay
outside the repository.

## Tests and planted faults

`tests/test_pair.py`: 27 pass (with test_docs and test_privacy_check: 42 passed). Song and charts are made up in the test
(noise, not a pure tone: a tone lines up with itself at every period); what a folder plays is read by scan-chart. Each fault
below was planted in a copy of the tool and the named test (a -k word) run on it. All were caught. "caught ... E" shows the
first error line; the last group has the tool's own read-back turned off, so the test alone had to see the fault.

```
caught | silence ignored | known_second 
caught | Offset ignored | known_second 
caught | delay ignored | delay_in_song_ini 
caught | lead 1 ms long | known_second 
caught | cymbals lost | known_second 
caught | 2x kicks lost | known_second 
caught | accents lost | known_second 
caught | ghosts lost | known_second 
caught | read-back check off, cymbals lost | known_second 
caught | encoded per folder | whole_song_once 
caught | song cut short | whole_song_once 
caught | audio differs by folder | whole_song_once 
caught | time signatures lost | own_tempo_map 
caught | chart's own lead kept | own_tempo_map 
caught | anchors written | taken_out 
caught | events read | never_reach_a_parser 
caught | charter carried | nothing_else_differs 
caught | dates left | nothing_else_differs 
caught | zip dates left | nothing_else_differs 
caught | names from the first chart | swapped_with 
caught | pro_drums per chart | without_cymbals 
caught | no draw | order_is_drawn 
caught | draw by content, not place | swapped_with 
caught | fixed seed | order_is_drawn 
caught | key printed | file_alone 
caught | key inside allowed | sent_or_lost 
caught | key by a link allowed | sent_or_lost 
caught | old key overwritten | sent_or_lost 
caught | full folder replaced | sent_or_lost 
caught | zip path escapes | unsafe_zip 
caught | zip link allowed | unsafe_zip 
caught | zip size unlimited | zip_too_big 
caught | zip count unlimited | zip_too_big 
caught | damaged zip crashes | zip_too_big 
caught | two songs in a zip | zip_too_big 
caught | no part goes on | missing_part 
caught | midi beside it ignored | missing_part 
caught | five lanes let in | missing_part 
caught | any audio accepted | two_different_songs 
caught | end not checked | two_different_songs 
caught | start not checked | two_different_songs 
caught | ends not compared | two_different_songs 
caught | no search for the silence | never_guessed 
caught | lost silence guessed as none | never_guessed 
caught | resolution rounded | resolutions_that 
caught | resolution limit off | resolutions_that 
caught | gate off | gate_forgives 
caught | gate forgives nothing | known_second 
caught | one length per chord | guitar_keeps 
caught | forcing lost | guitar_keeps 
caught | taps lost | guitar_keeps 
caught | ini settings carried silently | ini_plays_another_way 
caught | Offset ignored, read-back check off | known_second 
caught | lead 1 ms long, read-back check off | known_second 
caught | cymbals lost, read-back check off | known_second 
caught | 2x kicks lost, read-back check off | known_second 
caught | accents lost, read-back check off | known_second 
caught | ghosts lost, read-back check off | known_second 
caught | key names the wrong chart | known_second 
```

The tests found one bug, fixed: a damaged compressed .zip crashed (zlib.error) instead of saying so.

## Not done, not measured

- Not opened in Clone Hero: only scan-chart has read the folders.
- Only one real pair was made, drums only. Guitar and bass: guitar on made-up charts, bass not run.
- A .zip with a password is refused by the same line as a damaged one, but no test has one.
- The full suite was not run on this machine; CI ran it (below).
- Refusals the order did not ask for: a notes.mid beside the chart, five-lane drums, a song.ini setting that changes how the
  notes are played (hopo_frequency and the like).

## CI and the scan

Run https://github.com/neb882/song-charting/actions/runs/51610998053 on fa3dc60: success, all three jobs. Suite: 1897
passed, 6 skipped, none of them this tool's. No CI hook was added: the suite runs the tests. scan_added.py before the
push: 962 added lines, 0 found.

## Review fixes

Commit 5aa2a70. The review's four findings, each reproduced first: its seven faults, planted in two groups in a copy of
the tool, left the old tests green both times (27 passed); three guitar and bass pairs were refused as it says.

1. **Time signature before the cut: a real gap, fixed.** New test: a 2/4 pickup bar before the song starts, then 6/8.
2. **Tempo changes, other denominators, three notes on one tick: a real gap, fixed** by the same test: 100, 120, 90 and
   130 BPM, 6/8 then 4/4, with the seconds worked out by hand.
3. **Read-back for drums, sync check: a real gap, fixed.** New tests: the last drum note of B lost, 2 ms late, or
   without its cymbal between the source and the written chart; a song.ogg that is 10 ms late. Each refuses the pair and
   leaves nothing.
4. **Refused guitar and bass pairs: the message was wrong and is fixed, the gate is not changed.** The message said
   "Clone Hero's checks" for songcharter's own stricter ones; it now says "songcharter's own checks". The order asks for
   the gate as songcharter runs it, so what is refused stays the same. A new test holds both.

**Decided:** no allowance now. By the review's count 5 of 11 real guitar and bass pairs are refused, because a sustain is
under Encore's 200 ms or a note comes soon after one. Drums, the test this tool was made for, are not affected. If a blind
guitar or bass test is wanted, give both charts of a pair the same allowance first.

In the tool only that message changed. The real pair, made again with seed 1, is byte for byte the first one
(folders, .zip and key).

Known and left: when the read-back refuses a chart, its message always blames settings in song.ini, also if the cause
were a fault in this tool.

Planted faults, each in a copy, on the new test alone ("read-back off": without the tool's own check, so the test itself
had to see it):

```
caught | first time signature, not the one at the cut | before_and_after_the_cut
caught | tempo changes after the cut dropped (and with read-back off) | before_and_after_the_cut
caught | denominator ignored (and with read-back off) | before_and_after_the_cut
caught | first tempo, not the one at the cut (and with read-back off) | before_and_after_the_cut
caught | only two notes of a tick (and with read-back off) | before_and_after_the_cut
caught | read-back off for drums | not_the_sources
caught | read-back without times | not_the_sources
caught | read-back without cymbals | not_the_sources
caught | sync check off | out_of_step
caught | short sustains forgiven | encores_limit
caught | message in Clone Hero's name | encores_limit
```

tests/test_pair.py: 33 passed. test_docs and test_privacy_check: 15 passed. scan_added.py before the push: 1041 added
lines, 0 found. The full suite was not run on this machine. CI: run
https://github.com/neb882/song-charting/actions/runs/51619751927 on 5aa2a70: success, all three jobs; suite 1903 passed (1897 before, 6 new), 6
skipped, none of them this tool's.
