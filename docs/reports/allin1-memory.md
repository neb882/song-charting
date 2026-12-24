# allin1's memory: the runner's own beat decoder (audit order 8)

Branch `allin1-memory` from main 49c751a.

- 8cc1c6c separate: the stems scaled back in place, not copied twice
- 20d05ab allin1: the runner's own beat decoder. (Its subject says "a third of the memory". That is wrong: the peak is
  40 % at 9:15 and 46 % at 2:55. The branch was pushed, so the message stays.)

## What changed

- `engines/allin1_runner.py`: `viterbi` stands in for madmom-infer 0.2.0's decoder. Densities are looked up a frame at
  a time, and back pointers are kept only for the states with several predecessors (180 of 11,157 and 240 of 14,876).
  Both of the library's guards are kept: a NaN score becomes -inf at every frame, and an impossible path returns empty
  with the warning. `use_decoder` patches the class only for `allin1_infer` with madmom_infer 0.2.0 exactly.
- The probe and the result name the decoder: "songcharter", or the library's name and version. engine.json has it as
  `allin1.decoder`. A cached hit keeps the decoder of the run that made it.
- `engines/sections.py`: the skip and the kill's sentence take the memory line of the decoder the probe names. Without
  a name (an older doctor.json, another version) the old line holds.
- `device.py`: doctor's note does the same. A quick report has no probe, so it no longer gives a figure. The order did
  not ask for that: the figure now depends on the decoder, and the old one would understate the usual install by 14 min.
- `separate.py`: `out.mul_(std).add_(mean)`, and the stems are views of the output, not copies. One stem kept alone
  would keep all six in memory; the pipeline holds and drops them together.
- `docs/DESIGN.md` 2.5 and 4.7.

One case is not exact, and the DBN cannot reach it: a transition of probability 0 out of a state whose score is +inf.

## Measured

allin1's input was built from the reference songs' separated stems with the voice silent (its file was not opened).
Joined songs are the six references end to end, cut to length. Fold 0, CPU, 3 threads.

**The decoder against the library's own**, on the activations the real network gave it (8 comparisons on four songs, 2
on the joined 9:15 one): path and log probability equal to the last bit in 10 of 10.

| song | length | frames decoded |
|---|---|---|
| all_the_small_things | 2:55 | 16,096 |
| drunk_drivers | 3:45 | 20,936 |
| creep | 4:00 | 22,815 |
| kimochi_warui | 4:48 | 27,984 |
| joined | 9:15 | 55,225 |

Also equal on 15 made-up inputs times two models: ties (one value; rounded to 0.1), NaN (random cells, a whole frame,
all), impossible (zeros for 2 s, all zeros, 0-and-1), one frame, no frames. A NaN that leaves a path is covered too.

**The whole runner, old and new:**

| length | peak MiB, old -> new | total s, old -> new | segments, bpm, beats, downbeats |
|---|---|---|---|
| 2:55 | 3355 -> 1547 | 45 -> 17 | equal |
| 3:45 | 4218 -> 1892 | 61 -> 24 | equal |
| 4:00 | 4502 -> not run | 74 -> not run | not compared (its paths are equal) |
| 4:48 | 5528 -> 2331 | 72 -> 27 | equal |
| 9:15 | 10336 -> 4184 | 170 -> 60 | equal |
| 15:00 | not run -> 6550 | 87 new | - |
| 22:00 | not run -> 9395 | 140 new | - |

Fit of the six new peaks: 355.8 + 6.861 MiB a second, residuals -18 / +20. The margin (202 MiB + 1 GiB) is unchanged.
Longest song by the skip, arrays released: 10.2 GiB 7:52 -> 19:34; 11.2 GiB 8:50 -> 21:58; 11.7 GiB 9:19 -> 23:10;
12 GiB 9:36 -> 23:53. Limits past 22:00 are extrapolated.

**separate.py.** On all_the_small_things' real network output, the old and the new expression give the same bytes for
all six stems. On a 20 s cut, main and this branch in separate processes give the same hash at 1, 2 and 3 threads. The
step's peak above the mix with a stand-in network, 3 minutes: 1127 -> 460 MB.

## Tests

`tests/test_engines_sections.py tests/test_separate.py tests/test_device.py tests/test_ui_server.py`: 185 passed.
CI run 51505111073 on 20d05ab: success on linux and windows. Suite 1563 passed, 5 skipped. Hook 10-lanes.sh: 7 passed,
none skipped, the comparison with the real madmom-infer among them.

20 planted faults, each alone, each caught:

- decoder (test_the_runners_decoder_*): no NaN guard; no empty path; the last predecessor wins a tie; one-byte back
  pointers; no predecessor scores 0; padding scores 0; back pointers a frame late; the whole density table kept
- which decoder: any version patched; class never patched (test_only_the_madmom_infer_...); the probe names none
  (test_the_runner_on_a_fake_package); a hit takes the probe's decoder (test_engine_json_says_...)
- memory line: the light line for all; the library's for all; the skip not told (test_allin1_is_left_out_...,
  test_m8_03s_lines_...); doctor not told; a figure without a probe (test_doctor_names_...)
- separate (test_the_stems_are_scaled_back_...): copied; out of place; mean added first

A 21st was missed at first: a NaN guard for the +inf case above. The guard was removed, not tested.
`test_a_probed_allin1_python_decodes_exactly_as_its_library_does` compares with the real madmom-infer. The suite skips
it; the CI hook 10-lanes.sh runs it on the installed allin1, since it selects tests by "probe".

## Not done, not measured, for the orchestrator

- The golden diff: not run (the orchestrator's).
- The voice was silent in every allin1 run here, so these activations are not a chart's own.
- The parent's memory line is still M8-03's, fitted up to 9:43. The other stages were not measured on songs over 10
  minutes; allin1's skip says nothing about them.
- No CUDA here. Decoding runs on the CPU there too, so the host memory should fall by the same amount: not measured.
- The install still leaves allin1 out under 11 GB of WSL memory. By the new line 8 GiB fits about 14 minutes, so that
  rule could be lowered; the order did not include it.
- My whole-song separation at 3 threads did not reproduce the cached stems of sepcache, although the key is the same.
  Old and new code agree with each other, so this change is not the cause. The cache was made before the machine's
  last restart; a different CPU is possible but not checked. The thread count changes the stems' bytes and is not in
  the cache key.
- One breach of the limits: a first 4:48 run peaked at 2.3 GB outside tools/heavy.sh (52 s, 2 threads). A 2:55 run
  after it stayed under 2 GB. All later whole-song runs held the lock (03:25-03:42 UTC).

The added lines were scanned (scan_added.py): 0 found.

## Review fixes

Commit be2a6c2, tests only; the code under review is unchanged. Both findings were real test gaps.

- **exact-1** (run() could decode with the library's decoder while naming its own): new test
  `test_a_run_decodes_with_the_decoder_it_names`. The fake package gets a stand-in madmom_infer, and its
  postprocessing notes the class's `viterbi` when it is called. With 0.2.0 it must be the runner's, with 0.2.1 the
  library's own, and the result and the probe must name the same one. run() goes first, since a probe in the same
  process would already have replaced the decoder. The case without madmom_infer stays in
  `test_the_runner_on_a_fake_package`.
- **exact-2** (the kill's sentence could take the wrong memory line):
  `test_a_runner_ended_by_sigkill_is_named_as_most_likely_memory` now uses a 10 s song (0.4 against 0.5 GiB) and runs
  for "songcharter", "madmom-infer 0.2.1" and no name.

Planted faults, each alone, the whole file each time with the real allin1 Python set:

| fault | result |
|---|---|
| none | 66 passed |
| run() patches after `_infer` | 1 failed (the new test, 0.2.0) |
| run() only names the decoder, never patches | 1 failed (the new test, 0.2.0) |
| `stopped_line(seconds, None)` | 1 failed (sigkill, songcharter) |
| `stopped_line(seconds, LIGHT_DECODER)` | 2 failed (sigkill, the other two) |

**Also fixed, not a finding (5cbff2a).** `test_the_runner_on_a_fake_package` failed now and then: it compared the
runner's reported peak with a second reading for equality, and the peak can grow by 0.1 MB in between. It is older
than this branch: the same line is on main, and the test file of 20d05ab failed 1 of 25 repeats. It allows 5 MB now:
30 of 30 repeats passed; a peak reported as None or 10 % too low is still caught. be2a6c2 was pushed before this was
found, so its CI run could have failed on it.

The final test file: 66 passed with the real allin1 Python set. The new test uses a stand-in library: that the real
package decodes through the replaced method rests on the peaks measured above, not on a test. The added lines were
scanned (scan_added.py) before each push: 0 found.

CI run 51516680004 on 5cbff2a: success. The run on be2a6c2 was cancelled by that push.
