# The golden baseline

`summary.json` is `python -m eval.golden run`'s summary of the six public songs of the reference set, built on the
evaluation machine on 2026-12-24 from main's charts at f1b5934 (every level, one guitar take, CPU, 3 threads,
`--rerun sections`) and scored again the same day (`golden rescore`) by the scorer of audit order 11: disco flips
resolved, and a metronome's F1 beside every F1. It holds, per song, part and difficulty, the onsets, notes,
scan-chart's track hash and the F1 against the human charts; no audio, charts or lyrics. Every path in its `run`
section is cut to its last part.

The owner's test song is not in it: the machine did not have its file. Its last hashes are in
`summary.json`'s history, in the baseline of 2026-11-03 (main at 072ed20, seven songs, the first dev container). Every
F1 of the six songs is the same in both; 36 of their 72 track hashes moved with the versions between.

The machine is gone once its session ends, so this is the record of what its charts were. A rebuilt machine
(`eval/README.md`, "Rebuilding the dev machine") makes its own base and compares changes against that one: its
torch and library builds may move hashes. Diffing its base against this summary shows how far its charts are from
these; `diff` says so when the two were scored by different scorers.
