Linux CI hooks: the `linux (hooks)` job of .github/workflows/ci.yml (ubuntu-latest, 120 min for the whole job)

Each work order lands its own CI checks here as hook files, the day it lands. Only M4-05a edits ci.yml and the
runners; an order adds or changes its own hooks and nothing else in packaging/ci/.

How they run
- `bash packaging/ci/run-hooks.sh linux` runs every *.sh file in this folder in name order (bytewise), each as
  `bash -euo pipefail <hook>`, from the repository's root, with stdin from /dev/null.
- The suite runs beside them, in a job of its own (`linux (suite)`), with the same Python. So a hook does not run the
  suite's tests again: only those that the suite skips and the hook makes possible (10's real allin1, 30's LnkParse3).
- A push that changes only docs runs neither (scope.py, below). Every push has the whole commit checked for audio.
- Each hook gets a header and its time in the log. The first hook that exits non-zero fails the job, and the hooks
  after it do not run.
- Only README.txt and *.sh files belong here: anything else (another extension such as .bash, no extension, a hidden
  file, a folder), or no linux.d at all, stops the runner with exit 2 before any hook runs. With only README.txt, the
  runner prints "no Linux hooks" and passes.
- By hand, from the repository's root: `CI_PY=<a Python with songcharter> bash packaging/ci/run-hooks.sh linux`.

Names: NN-name.sh, NN being the order that adds the hook
  10 lanes (M4-01)          40 UI (M4-04)               70 release (M4-07)
  20 device (M4-02)         50 end to end (M4-05)       75 update (M5-07)
  30 install (M4-03)        60 results (M4-06)
  35 downloads (order 9)
Windows hooks (../windows.d) reuse the same numbers.

What a hook sees
  CI_PY    the Python with songcharter installed, with the extras the suite uses (the suite's own Python):
           setup-python's 3.13 with `pip install -e ".[dev,separate,drums,bass,sections,preview]"` and torch from
           PyTorch's cpu index; once uv.lock exists, the project's .venv from
           `uv sync --frozen --extra cpu --extra app --extra dev`.
  CI_ART   a folder for artifacts, uploaded when the job ends, pass or fail (artifact `ci-linux`). Never audio:
           check_no_audio.py runs on it first, and one audio file fails the job and stops the upload.
  CI_TMP   scratch, gone with the runner.
  CI_CLIP  a 30-s synthetic clip (WAV, stereo, 44.1 kHz), written by make_clip.py before the first hook, and
           its answer beside it, $CI_CLIP.json. The clip is audio: never copy it into CI_ART.
  Also: the working folder is the repository's root; node and npm (Node 24.19.0); tools/scan-chart/node_modules
  (npm ci) and SONGCHARTER_SCAN_CHART pointing at tools/scan-chart/scan.cjs; uv 0.13.5 once uv.lock exists; Docker
  (ubuntu-latest has it); the network.

Helpers (packaging/ci/; check_gate.py and check_no_audio.py need only the standard library)
  make_clip.py OUT.wav [SECONDS]    the clip (default 30 s), deterministic, and OUT.wav.json: where its notes are
  check_gate.py SONG_FOLDER [ANSWER.json]
                                    a built song folder passed its gate: the four files, gate.ok, scan-chart ran and
                                    found it playable with 0 chart issues, Expert onsets on guitar, bass and drums,
                                    and no SONG_FOLDER.failed beside it (the latest build into it failed); with
                                    the clip's answer, the drums, bass and tempo are the clip's, and the new engine's guitar
  check_no_audio.py PATH ...        no audio in a folder or a file, by extension or by first bytes, also inside zip
                                    and tar archives (gz, xz, bz2) at any depth up to 4; exit 1 lists each file
  scope.py                          whether only docs changed since a commit that passed (ci.yml's first step)
  test_ci.py                        the tests of the runners and of these helpers (pytest; CI runs it on Linux, before
                                    the suite, and on Windows); not part of the suite in tests/
