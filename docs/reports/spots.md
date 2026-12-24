# Order 10: a marked spot says which instrument, and the page remembers your choices

Branch `spots`, from 0f991c1, pushed. Four commits: 84781d0 (the choices), afc0f67 (the spots), 7f455f2 (the review
fixes), c29881a (one docstring wrapped). CI on afc0f67: green,
https://github.com/neb882/song-charting/actions/runs/51626709245. CI on c29881a: see Review fixes, at the end.

## Done when

- **A drum spot's record names drums and holds drum hits.** `test_a_drum_spot_names_the_drums_and_holds_drum_hits`:
  through the real routes and the real zip, the saved record says `part: "drums"`, and its `around` holds the hits with
  pad, cymbal and double kick. A guitar spot at the same second holds the guitar's notes.
- **Old feedback files still load.** `test_an_older_songcharters_spots_still_load`: a file in the shape 0.5 saved
  loads whole, takes a new spot, and goes into the zip as "not said" with the guitar's notes as before.
- **A second song starts with last time's choices and says so.** `test_a_second_song_starts_with_last_times_choices`
  (server, and again after a restart) and `test_a_second_song_starts_as_last_time_and_says_so` (real Chrome).

## What changed

| What | What a person sees | Where | Test |
|---|---|---|---|
| A spot's instrument | Guitar / Bass / Drums when the chart has several; one must be chosen; the last choice is ticked. A chart with one asks nothing | `feedback._part`, `chart_parts`, `public`; app.js `renderFeedback` | test_ui_feedback `..needs_its_instrument..`, `..starts_with_the_instrument..`, `..charts_instruments..`; test_ui_browser `..says_which_instrument` |
| Refusals | A part that is missing (chart of several), unknown, or not the chart's: refused in words, nothing saved | `feedback._part` | `..needs_its_instrument..` |
| Drum reasons | "Wrong drum or cymbal", "The pattern changes from bar to bar"; no "Too many chords" | `REASONS`, `ONLY`; app.js `offerReasons` | the same, and the browser test |
| The notes sent | The spot's own instrument's. 400 a spot and 10,000 a file, as before | `expert_notes`, `around`, `for_diagnostics` | `..holds_drum_hits`; the older zip tests |
| Old spots | "Instrument not said: ..." on a chart with several | `_spots`, `NOT_SAID` | `..older_songcharters..`, the browser test |
| Remembered choices | "As last time: Guitar and Drums, Best chart. Back to the defaults", by the top "Chart it", only when it is not the defaults. After a change it reads "Last time: ..." | `ui/remembered.py`; server `last`, `offered`, `remember`; app.js `fillLast`, `toDefaults` | tests/test_ui_remembered.py; the browser test |
| Corrected title | The same song file dropped again has the title and artist of its last chart | server `corrected` | `..corrected_title_back` |
| What is sent | The zip's `about` and manifest, the page's footer, the guide and the README say "the chart's notes around each spot" | `for_diagnostics`, `HOLDS`, `FED_LINES` | test_docs (the four agree); `about` in `..holds_drum_hits` |

Remembered: instruments, levels, one audio file, stems, Quick or Best, in `<home>/state/choices.json`. Not remembered:
the device, title, lyrics, pictures, solos, preview, a typed number of takes. The file changes only once the queue has
taken a song.

**The engine choice that comes next** is one `Choice(...)` line in `remembered.CHOICES` and its radios in index.html; the
page fills and reads fields by name. Tried in a throwaway copy on the server side only (kept, read back, named in the
line, and default when not offered). Without the radios, `test_the_form_has_a_field_for_each_choice` fails.

## Decisions the order did not make

- An old spot on a chart with only one instrument gets that instrument's notes, not the guitar's: a drums-only chart
  has no guitar notes to send. It still says "not said".
- Before an instrument is chosen, the form shows only the reasons that fit every instrument of the chart.
- "Try again" and "Chart it differently" do not change what is remembered.
- Best remembered, then a day without the graphics card: the form starts at Quick and says nothing, and Best is back
  with the card.
- A title is given back only where it differs from what songcharter would call the file by itself.
- importers.py needed no change: it already reads drums.

## Things to know

- **Best with no guitar is refused, as before** ("takes are guitar takes: ..."). Best is now remembered, so a person who
  used Best and then unticks the guitar meets that refusal more easily. I did not change it: the rule is not this order's.
  Choosing Quick once cures it, and is then remembered. (The form itself no longer starts in that state: Review fixes, spots-4.)
- The same file dropped under a **new name** gets the new name's title (Review fixes, spots-1), as long as its upload is
  still there: an upload untouched for 7 days is deleted when the server starts, and its earlier names with it. After
  that the old automatic title may still come back as if it were a correction. It can be seen and changed in the field.
- Songs dropped together still take their titles from their own files, so a corrected title is not used there.
- docs/CHANGES.md "Next" already had its six lines, so I widened two lines from other orders.

## Tests

- **CI, the whole suite: 2024 passed, 6 skipped** (1058 s). None of the skips is in this order's files: 2 in
  test_engines_sections (no allin1 Python on the runner), 1 in test_runtime (no onnxruntime-node installed), 3 in
  test_winshortcut and test_wslsetup (LnkParse3 not installed). The Windows job and the Linux hooks passed too, with
  40-ui and 60-results, which drive the page's server on a clip.
- **Here, on the committed code: 141 passed, 0 skipped** (156 s): test_ui_browser, test_ui_remembered, test_ui_feedback,
  test_docs, test_diagnostics and test_ui_server's `test_uploads`, with SONGCHARTER_SCAN_CHART set.
- An earlier run here of seven files, test_ui_server, test_ui_library and test_ui_queue among them: 231 passed, 1 failed:
  `test_uploads`, whose list of the answer's keys lacked `last`. I updated the test. Those files were not rerun whole
  here after the last small edits; CI ran them.
- New: 18 tests in test_ui_remembered.py, 6 in test_ui_feedback.py, 2 in test_ui_browser.py.

## Faults planted

40 faults, one at a time, in a throwaway copy; each made its test fail.

- **Spots (14):** the part not saved; the guitar's notes around every spot; the cymbal lost; a missing part taken for the
  first; an unknown part taken for the first; a guitar reason accepted for drums; the last instrument not kept; an
  instrument offered that the chart has not; a 500 when it cannot be remembered; old spots left out; old spots called the
  guitar's; `tracks` not read; no instrument for a report that names none; the `about` text without the drum hit's keys.
- **Choices (14):** the device remembered; a choice missing from the line; a damaged file an error; an unknown value kept;
  Best lost on a PC without a GPU; `offered` ignored; 3 takes kept as Quick; one writer dropping the other's key; a value
  in the page alone; a choice with no field; `last` missing from the answer; kept before the queue took the song; the
  GPU asked the wrong way round; a 500 when the choices cannot be written.
- **Title (3):** not given back; the oldest chart's; an automatic title taken for a correction.
- **Page, in Chrome (9):** no radios; a hidden reason still ticked; an old spot called the guitar's; the instrument lost
  when the form is made again; the form not filled in; Best ticked with the takes left empty; "As last time" said of a
  changed form; the title lost with the defaults; the focus lost.

## Screenshots

24 in `spots-shots`: six states (one part, three parts, drums, an old record, "As last time", after "Back to the
defaults"), light and dark, 1280 and 420 wide. I looked at all 24 one by one and found nothing to fix. The script checked
each for sideways scroll: none. The songs and the graphics card in them are made up.

## Not run, not measured

- The golden charts: no charting code changed.
- The whole suite on this machine: CI runs it.
- No real feedback file from 0.5 was tried, only a made-up one of its shape; no real song was charted; not tried on
  Windows or in a browser other than Chrome.

## Outside the order's list of files

README.md, songcharter/diagnostics.py, app.css, docs/DESIGN.md, docs/CHANGES.md: the words about what is sent, the
look, the docs. New: songcharter/ui/remembered.py, tests/test_ui_remembered.py.

The diff and the commit messages were scanned before the push: 0 found.

## Review fixes

Five minor findings; all five were real and are fixed. Two were faults in the code (spots-1, spots-4); three were gaps in
the tests, with the code right as built.

| Finding | What was done | Test that fails without it |
|---|---|---|
| spots-1: a renamed file got its old automatic title back, marked as given | upload.json keeps every name the file was dropped under (`names`; an older upload.json's one name is read too), and a title or artist that came from one of them is not a correction (`server.upload_names`, `corrected`) | test_ui_remembered `test_a_renamed_file_gets_its_new_name` |
| spots-2: the last spot's instrument could win over the one chosen, unseen | the browser test has the guitar remembered before the rating is pressed, with Drums chosen | test_ui_browser `test_a_spot_says_which_instrument` |
| spots-3: blue, green, their cymbals and the drums' share of the 10,000 notes untested | blue and green cymbals and toms in the made-up drum chart; a new test of the file's budget over drums and guitar | test_ui_feedback `test_a_drum_spot_names_the_drums_and_holds_drum_hits`, `test_drum_hits_count_in_the_files_notes` |
| spots-4: the form could start as "Drums only, Best chart", which is refused | a choice can say what it needs of the choices above it (`Choice.fits`); Best needs the guitar, else the form starts with Quick. The kept Best stays, and is back with the guitar | test_ui_remembered `test_best_is_not_filled_in_without_the_guitar`, `test_the_form_as_filled_in_is_taken` |
| spots-5: a damaged saved instrument, and the picture kept by "Back to the defaults", untested | a test with six damaged values, on the page's answer and in the zip; a picture chosen in the browser test before the button | test_ui_feedback `test_a_damaged_part_is_not_said`; test_ui_browser `test_a_second_song_starts_as_last_time_and_says_so` |

- **Reproduced:** spots-1 and spots-4 by their new tests, run first on the code as it was (3 failed, 97 passed). spots-2, 3
  and 5 by planting the reviewer's own breaks.
- **Faults planted:** 11, one at a time in a throwaway copy, all caught: earlier names not kept; an older upload.json's
  name not read; only the last two names kept; the last spot's instrument over the one chosen; blue and green swapped;
  cymbals on yellow alone; drum hits not counted; Best without the guitar (two tests); the saved instrument sent as it
  is; the pictures cleared.
- **One earlier test changed:** `test_a_pc_without_a_gpu_does_not_offer_best` expected "Bass only, Best chart", which is
  the refused form of spots-4. It now uses guitar and bass.
- **For the engine choice that comes next:** still one line; `fits` is there for "Quick or Best only for the old one", if
  the engine's line stands above `how`.
- **Left as it is:** a title typed by hand that equals one the file's earlier name gave is taken for automatic, so it is
  not given back.
- **Tests here:** test_ui_remembered, test_ui_feedback, test_ui_server, test_docs and test_ui_browser: 231 passed, 0
  skipped, with SONGCHARTER_SCAN_CHART set. Only docstring lines changed after that run.
- **No new screenshots:** nothing the page draws was changed (no change in app.js, app.css or index.html).
- docs/DESIGN.md says both rules. The diff (scan_added.py: 0 found) and the commit messages were scanned before each push.
- **CI on c29881a:** green (the suite, the 9 Linux hooks with 40-ui and 60-results, Windows):
  https://github.com/neb882/song-charting/actions/runs/51634077767. The suite: 2034 passed, 6 skipped, the same six as
  before. The run on 7f455f2 was cancelled by the push after it.
