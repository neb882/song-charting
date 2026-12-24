# Order 1: the gate refuses only a chart that is broken

Branch `gate-broken-only`, two commits on main 0e88225. A first builder was cut off with the work uncommitted; a second
one read its whole diff against the order, kept it (three over-long lines re-wrapped, eval/README.md and one more DESIGN line brought up to date),
and ran the checks below.

## What changed

- **One table**, `reduce.STYLE_NOTES`: `isDefaultBPM`, `noStarPower`, `noDrumActivationLanes`, `difficultyNotReduced`,
  `ladder`, `hardNotThinned`. `reduce.Issue` and `assemble.GateIssue` read it when the caller does not say whether an
  issue is an error, so `check_reductions`, `check_phrases`, `scan_rules` and `scan_chart_issues` all follow it. A kind
  the table does not name is an error, a scan-chart kind nobody has seen included.
- **Star power** (`starpower.place_star_power`): when no measure qualifies with two onsets, measures with one do. Only
  on a guitar or bass part long enough for `noStarPower` (over 50 onsets and 60 s). report.json's
  `star_power_count.rules.min_onsets` is then 1.
- **Levels** that equal the one above are written. Nothing dropped them before; the gate refused the song.
- **`golden diff` and `stress.py compare`** flag a kind of issue (`warning:ladder`, ...) that the old run's gate did not
  find. golden's summary.json and stress_scores.json now hold `gate_kinds` (report.json's `gate.by_kind`). An old
  summary without them is noted, not failed.
- DESIGN 2.13 (and the lines elsewhere that called `hardNotThinned` an error), eval/README.md.
- `_install` and `check_output` are untouched. No tempo is altered to dodge `isDefaultBPM`.

## Why no chart that passes today can change

- `Issue.__post_init__`, `GateIssue.__post_init__`, `check_reductions`, `check_phrases`, `scan_rules`,
  `scan_chart_issues`: they only judge. None writes to a track. The table only turns errors into warnings, so a build
  with no error before has none now: it goes to the same folder with the same chart.
- `place_star_power`: the only function changed that writes notes.chart's content. The first pass is the old code with the same
  threshold. The new pass needs three things: no candidate at all (the old result was then no phrase), not drums, and
  `_long(onsets)`. That is the very test, on the same Expert onsets, by which `check_phrases` reported `noStarPower`
  as an error. So every part that reaches the new pass had its song refused before. (Notes are clipped to the audio
  before the phrases are placed, and `fit_chart` changes phrases only, so the onsets are the same at both points.)
- `_SOURCE_LADDER_KINDS`: lost `ladder`, `share` and `hardNotThinned`, which are warnings now without it.
- report.json: `by_kind` and `issues` of a passing build are unchanged: it had none of the six kinds as an error, and
  those it had as a warning (`ladder` and `hardNotThinned` on a source's own levels) still are.

Tried on 960 made-up guitar and bass parts, each with every level and with Expert only (1,920 charts; the auditor's
fuzz.py generator, no audio, no scan-chart, the Python rules only), old code against new: 1,100 passed before, all pass
now, and all 1,100 notes.chart texts are byte-identical. The 820 refused before all pass now. That is not the golden
diff, which is still to be run.

## Checks

The Python is the dev venv's, with PYTHONPATH on this worktree; scan-chart 8.0.3 ran for real.

| check | last line |
|---|---|
| tests/test_assemble.py | 87 passed in 389.70s |
| tests/test_starpower.py, test_reduce.py, test_golden.py, test_eval_stress.py, test_package.py | 253 passed in 146.53s |
| tests/test_diagnostics.py, test_lyrics.py, test_pipeline.py | 104 passed in 1801.96s |
| the new and changed tests on main's code: star power, reduce, golden, stress | 7 failed, 240 passed |
| the same, test_assemble.py's | 5 failed, 1 passed (the three songs end in `out.failed`) |
| the auditor's nsparse.py: 1 to 80 random onsets, all levels, 100 draws each | refused 17-100 % before, 0 % now |

## Which test covers what, and the faults planted

| change | test | fault planted, all red |
|---|---|---|
| a steady 120 BPM song passes | test_a_steady_120_bpm_song_passes | the kind taken out of the table (caught by test_scan_rules_song_level and test_an_unknown_scan_chart_issue_refuses; this test was not in that run) |
| a held part passes, with star power | test_a_part_that_holds_one_chord_a_measure_passes_with_star_power | no second pass; one onset from the start |
| sparse guitar, bass and drums pass with four levels | test_sparse_parts_pass_with_every_level | `ladder`, `hardNotThinned`, `difficultyNotReduced` out of the table |
| an unknown kind refuses | test_an_unknown_scan_chart_issue_refuses, test_check_reductions_reports_broken_ladders | errors never raised, in reduce.py and in assemble.py |
| the table in our own rules | test_scan_rules_song_level, test_check_phrases_flags_what_scan_chart_and_our_rules_reject | `noStarPower`, `noDrumActivationLanes`, `isDefaultBPM` out of the table |
| the second pass only as a fallback | test_a_part_of_one_onset_a_measure_gets_star_power_only_as_a_fallback | on drums too; on short parts too |
| golden diff flags a new kind | test_a_new_kind_of_gate_issue_is_unexpected, test_run_makes_each_kept_folder_once_and_never_writes_into_it | the finding turned off |
| stress compare flags a new kind | test_compare_exits_1_on_a_new_kind_of_gate_issue, test_score_scores_ours_against_every_chart_and_the_humans_against_the_primary | the finding turned off |

## Open

- **The golden diff has not been run** (no baseline on this machine). A baseline made before this branch has no
  `gate_kinds`: the diff then notes that the kinds were not compared. The next baseline should be made with this code.
- The full suite and CI have not run: nothing was pushed.
- The 120 BPM test sets the grid's beats exactly on the click the audio was made to; the real beat pass leaves them a few
  ms off, which can write a second marker (the auditor got the single marker on 7 of 24 made-up songs).
- `packaging/ci/check_gate.py` still wants 0 scan-chart issues on CI's own clip, style notes included. That is a
  developer's check on one fixed clip, and was left alone.
- The command line's summary prints the style notes as "warnings by kind", as it does for every warning.
- `eval/privacy_check.py` was not run: it needs the owner's private list. The diff and commit messages were read for lyrics, names, paths and
  model names: none but the trailer.

---

# gate-broken-only: the review's four minors

Commit fd2b36b on branch `gate-broken-only` (on fadf81f), pushed.

## What changed

- **F1, F3: tests only.** See the table.
- **F2: `songcharter/assemble.py`, the checks.** A requested level with no note adds a line to report.json's `warnings`:
  "drums: no Easy level, none of the part's notes fit it". A part whose Expert has no note left adds one line instead:
  "bass: no notes are left in this part, so it is not in the chart". The song still passes.
- **F4 and F2's sentence: `docs/DESIGN.md`**, 2.0 (`reduce.py`'s row), 2.11 and 2.13.

## Where the person sees the warning

- The command line's summary ("  warning: ...").
- The page's Done screen, inside the fold "What the build reported", which is closed when the chart passed.
- Not in the page's own list of warnings: that takes the pipeline's warning events, and none of assemble's warnings are
  sent there. Read in the code (pipeline.py's `warn`, app.js), not tried in a browser.

## Decided here

- The order's wording "too few hits to thin" was not used: 200 kicks and nothing else also leave Easy empty, so the
  number of hits is not the reason.
- The line for a whole part left empty was not in the order. Such a song passed without a word too.

## Tests, and the faults planted (each in a copy of the worktree)

"1a" to "1d" are the order's (a) to (d) of F1; "2" is F2; "3" is F3.

```
RED | 1a selfCheck in the table | tests/test_assemble.py lost_tempo | 1 failed, 90 deselected in 14.37s | E   AssertionError: assert set() == {'selfCheck'}
RED | 1b selfCheck in the table | tests/test_reduce.py style_notes | 1 failed, 113 deselected in 0.32s | E   AssertionError: assert frozenset({'d...rPower', ...}) == {'difficultyN...'noStarPower'}
RED | 1b a kind taken out | tests/test_reduce.py style_notes | 1 failed, 113 deselected in 0.62s | E   AssertionError: assert frozenset({'d...noStarPower'}) == {'difficultyN...'noStarPower'}
RED | 1c scanChartFailed in the table | tests/test_assemble.py that_fails_refuses | 1 failed, 90 deselected in 12.88s | E   AssertionError: assert [] == [('scanChartF...sh: made up')]
RED | 1d source-ladder kinds on our own ladders | tests/test_assemble.py does_not_have | 1 failed, 90 deselected in 20.90s | E   AssertionError: assert {('bass', 'ha...hard', False)} <= {('bass', 'ea...hard', False)}
RED | 1d a source's notNested an error | tests/test_assemble.py does_not_have | 1 failed, 90 deselected in 21.09s | E   AssertionError: assert {('bass', 'ha...hard', False)} <= {('bass', 'ea...'hard', True)}
RED | 2 no line for an empty level | tests/test_assemble.py comes_out_empty | 1 failed, 90 deselected in 15.51s | E   assert ['bass: no no...in the chart'] == ['bass: no no...notes fit it']
RED | 2 no line for an empty part | tests/test_assemble.py comes_out_empty | 1 failed, 90 deselected in 21.28s | E   assert ['drums: no E...notes fit it'] == ['bass: no no...notes fit it']
RED | 3 golden: {} taken for not recorded | tests/test_golden.py new_kind | 1 failed, 34 deselected in 0.85s | E   assert (0 == 1)
RED | 3 stress: {} taken for not recorded | tests/test_eval_stress.py new_kind | 1 failed, 53 deselected in 0.65s | E   assert (0 == 1)
RED | 3 candidates(0) | tests/test_starpower.py fallback | 1 failed, 44 deselected in 0.57s | E   IndexError: list index out of range
RED | 3 _long over 0 s | tests/test_starpower.py fallback | 1 failed, 44 deselected in 0.56s | E   assert [Phrase(tick=...=768, kind=2)] == []
```

## Checks

| check | result |
|---|---|
| tests/test_assemble.py | 91 passed in 397.17s |
| tests/test_starpower.py | 45 passed |
| tests/test_reduce.py | 114 passed |
| tests/test_golden.py | 35 passed |
| tests/test_eval_stress.py | 54 passed |
| notes.chart of three made-up songs, fadf81f against this code | the same SHA-256 each |
| scan_added.py against 0e88225 | 423 added lines scanned, 0 found |

The change only appends to the list of warnings; it touches no track. The three songs are test_assemble.py's own, the
empty-level one included.

## Not done

- test_pipeline.py, test_lyrics.py and test_diagnostics.py, the full suite and the golden charts were not run here.
- CI run 51487395792 was queued when this was written.
- main has moved on since the branch was cut and was not merged in.
- The commit message has no blank line after its first line, so git shows its text as one long subject. It was pushed
  before this was seen, and mending it needs a force push.
