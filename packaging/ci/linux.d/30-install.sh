#!/usr/bin/env bash
# 30-install.sh (M4-03): the install from the release assets, as the friend runs it, in ubuntu:26.04 as a plain user.
#   1. the shortcut's and the Windows side's tests with LnkParse3 (added to $CI_PY with uv: the suite ran without it);
#   2. packaging/release/build.sh's assets, given to the install as a folder (--from);
#   3. in `docker run ubuntu:26.04`, after `apt-get install -y curl ca-certificates git xz-utils` (the WSL image's
#      tools) and `useradd -m friend`, as friend:
#      - the install with --lane auto, killed during its uv sync's downloads;
#      - run again and killed (SIGKILL) while uv links the packages, between its "Prepared" and "Installed": uv is held
#        (SIGSTOP) every few milliseconds until a package's files are half there and uv would take it for installed;
#      - run again: exit 0, the half package installed again without a download, every file of both environments there,
#        and the cpu lane with "no NVIDIA GPU found" (the runner has no nvidia-smi);
#      - pasted again on a terminal and the terminal closed at step 7: nothing of the install runs on (its lock is free);
#      - pasted again on a terminal (`script`): nothing in runtime/ changes but what each run writes, nothing is
#        downloaded, the look at the files takes a few seconds, and the diagnostics zip has the run's log, cleaned;
#      - `songcharter doctor` exits 0;
#      - the new engine (Fretformer 3) is whole: runtime.json says so and its licence texts are beside its models;
#      - the clip ($CI_CLIP), charted on the CPU with no engine named, passes check_gate.py against the clip's own answer
#        and is the new engine's;
#      - the clip again with `--engine fretformer2`, the one from 0.5, which stays for one release: its own answer there,
#        23 guitar onsets;
#      - uninstall answering No, then the install again: exit 0, with no download (no uv "Downloading" line, no fetch
#        line);
#      - uninstall answering Yes: ~/.local/share/songcharter, ~/.cache/songcharter and the launcher are gone.
#   4. the noise check (M5-08), on the logs of the install that ran to its end and of the reinstall: no npm warning
#      ("npm warn", or "WARN"), no hub or Python warning ("Warning:"), no "unauthenticated", no carriage return (a bar
#      redrawn in place) and no bar character (█, ▏-▉). The check is tried on lines it must flag and on quiet ones
#      first. The killed install's log is not checked: it has curl's meter for uv's tarball (install.sh's download).
# The logs, runtime.json, doctor.json and the clip's report.json go to $CI_ART/30-install (no audio).
# Run by packaging/ci/run-hooks.sh with bash -euo pipefail; uses CI_PY, CI_TMP, CI_ART and CI_CLIP, uv and Docker.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
art="$CI_ART/30-install"
dist="$CI_TMP/dist"
mkdir -p "$art"

NOISE=$'npm warn|WARN|[Ww]arning:|unauthenticated|\r|█|▏|▎|▍|▌|▋|▊|▉'   # alternatives, not a bracket: any locale
noisy() {   # FILE...: prints each line that is noise (with its file and number); true when there is one
  grep -naE -- "$NOISE" "$@"
}
quiet() {   # FILE...: the logs are there and have no noise, else the hook fails
  local f
  for f in "$@"; do [ -s "$f" ] || { echo "30-install: $f is missing or empty"; exit 1; }; done
  if noisy "$@"; then echo "30-install: the install's log has noise, above (M5-08)"; exit 1; fi
  echo "30-install: no noise in $*"
}
probe="$CI_TMP/noise-probe.log"
for line in "npm warn deprecated fluent-ffmpeg@2.1.3" "npm WARN old npm" "Warning: You are sending unauthenticated" \
  "UserWarning: a Python warning" "warning: \`VIRTUAL_ENV=/x\` does not match the project environment path" \
  "unauthenticated requests" $'a bar\rredrawn' "50%|█████     | 1/2" "▏" "▉"; do
  printf '%s\n' "$line" >"$probe"
  noisy "$probe" >/dev/null || { echo "30-install: the noise check misses: $line"; exit 1; }
  if (quiet "$probe") >/dev/null; then echo "30-install: the noise check passes a log with: $line"; exit 1; fi
done
printf '%s\n' "fetch htdemucs_6s, file 2 of 2: done, 84 MB" "added 19 packages in 2s" "the lane changes: cu126 → cu132" \
  >"$probe"
if noisy "$probe"; then echo "30-install: the noise check flags a quiet line"; exit 1; fi
(quiet "$probe") >/dev/null || { echo "30-install: the noise check fails a quiet log"; exit 1; }

uv pip install --python "$CI_PY" --quiet LnkParse3==1.6.0
"$CI_PY" -m pytest -q -rs -p no:cacheprovider --basetemp="$CI_TMP/pt-install" tests/test_winshortcut.py \
  tests/test_wslsetup.py | tee "$art/tests.txt"
if grep -q skipped "$art/tests.txt"; then
  echo "30-install: a shortcut test was skipped"
  exit 1
fi

# HEAD's version, as build.sh wants it (M5-12), with 70-release's suffix
version="$(git show HEAD:songcharter/__init__.py | sed -n 's/^__version__ = "\(.*\)"$/\1/p')-ci-$(git rev-parse --short HEAD)"
PYTHON="$CI_PY" bash packaging/release/build.sh "$version" "$dist"
name="sc-install-$$"
docker run -d --name "$name" -v "$dist:/dist:ro" -v "$PWD/packaging/ci:/ci:ro" -v "$CI_CLIP:/clip.wav:ro" \
  -v "$CI_CLIP.json:/clip.wav.json:ro" \
  ubuntu:26.04 sleep infinity >/dev/null
trap 'keep /tmp/install-1.log /tmp/install-killed.log /tmp/install-2.log /tmp/clip-3.log || true   # a step that failed kept none
docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker exec -e DEBIAN_FRONTEND=noninteractive "$name" bash -euo pipefail -c \
  'apt-get update -qq && apt-get install -y -qq curl ca-certificates git xz-utils >/dev/null && useradd -m friend'

friend() {   # NAME SCRIPT: SCRIPT in the container as friend, timed
  local start=$SECONDS
  echo "-- $1"
  docker exec -u friend -e HOME=/home/friend -w /home/friend "$name" bash -euo pipefail -c "$2"
  echo "-- $1: ok in $((SECONDS - start)) s"
}
keep() {   # FILE...: copied from the container into $CI_ART
  for f in "$@"; do docker cp "$name:$f" "$art/" >/dev/null 2>&1 || true; done
}

friend "the install, killed during its uv sync" '
setsid bash /dist/install.sh --from /dist --lane auto --yes >/tmp/install-1.log 2>&1 &
pid=$!
killed=0
for _ in $(seq 1 2400); do
  if sed -n "/^== \[7\/10\]/,\$p" /tmp/install-1.log | grep -q "Downloading"; then
    kill -TERM -- "-$pid"
    killed=1
    break
  fi
  kill -0 "$pid" 2>/dev/null || break
  sleep 0.25
done
code=0
wait "$pid" || code=$?
tail -n 3 /tmp/install-1.log
[ "$killed" -eq 1 ] || { echo "30-install: the install never reached a download in its uv sync"; exit 1; }
[ "$code" -ne 0 ] || { echo "30-install: the killed install exited 0"; exit 1; }
tail -n 1 /tmp/install-1.log | grep -q "failed: .*Run the same command again to continue.$"
echo "killed during the uv sync: exit $code"'
keep /tmp/install-1.log

# what of an environment's packages is not whole, by the install's own look at them, which deletes a dist-info whose RECORD
# is gone or cut short: `look` leaves it, so that a stop at that moment is there for the next install to find
DAMAGED='
home=$HOME/.local/share/songcharter
damaged() { PYTHONPATH=$(echo "$home"/app/*) "$home/runtime/$1/bin/python" -PS -m songcharter.runtime packages "$home/runtime/$1"; }
look() { PYTHONPATH=$(echo "$home"/app/*) "$home/runtime/$1/bin/python" -PS -c "import sys, songcharter.runtime as r
r._rmtree = lambda path: None
print(*r.damaged_packages(sys.argv[1]))" "$home/runtime/$1"; }'
friend "the install again, killed while uv links the packages" "$DAMAGED"'
UV_CONCURRENT_INSTALLS=1 setsid bash /dist/install.sh --from /dist --lane auto --yes >/tmp/install-killed.log 2>&1 &
pid=$!
bad="" held=0
until compgen -G "$home/runtime/env/lib/python3*/site-packages/*.dist-info" >/dev/null; do
  kill -0 "$pid" 2>/dev/null || { tail -n 20 /tmp/install-killed.log; echo "30-install: no package was linked"; exit 1; }
  sleep 0.01
done
while ! grep -qE "^Installed [0-9]+ packages" /tmp/install-killed.log && kill -STOP -- "-$pid" 2>/dev/null; do
  held=$((held + 1))
  bad=$(look env)
  [ -z "$bad" ] || break
  kill -CONT -- "-$pid"
  sleep 0.005
done
kill -KILL -- "-$pid"
code=0
wait "$pid" || code=$?
grep -qE "^Prepared [0-9]+ packages" /tmp/install-killed.log || { echo "30-install: killed before uv had prepared the packages"; exit 1; }
if grep -qE "^Installed [0-9]+ packages" /tmp/install-killed.log; then echo "30-install: uv was done before a package was half there"; exit 1; fi
[ -n "$bad" ] && [ "$code" -eq 137 ] || { echo "30-install: not killed with a package half there"; exit 1; }
echo "killed between Prepared and Installed (exit $code, held $held times), half there: $bad"'
keep /tmp/install-killed.log

friend "the install again" "$DAMAGED"'
bash /dist/install.sh --from /dist --lane auto --yes >/tmp/install-2.log 2>&1 || { tail -n 40 /tmp/install-2.log; exit 1; }
tail -n 4 /tmp/install-2.log
grep "^songcharter.s environment: an earlier install was stopped before it was whole; installing again: " /tmp/install-2.log ||
  { echo "30-install: the next install did not name the half package"; exit 1; }
sed -n "/^songcharter.s environment: /,/^allin1.s environment: /p" /tmp/install-2.log >/tmp/repair.txt
if grep -n "Download" /tmp/repair.txt; then echo "30-install: the repair downloaded"; exit 1; fi
for env in env allin1; do
  bad=$(damaged "$env")
  [ -z "$bad" ] || { echo "30-install: not whole after the repair: $env: $bad"; exit 1; }
done
grep -q "\"lane\": \"cpu\"" ~/.local/share/songcharter/runtime/runtime.json
grep -q "\"lane_reason\": \"no NVIDIA GPU found\"" ~/.local/share/songcharter/runtime/runtime.json
du -sh ~/.local/share/songcharter ~/.cache/songcharter
du -sh ~/.local/share/songcharter/runtime/uv-cache   # in the home: its own du, as one du counts a file once
[ ! -e ~/.cache/uv ] || { echo "30-install: the install wrote ~/.cache/uv, not its own runtime/uv-cache"; exit 1; }'
keep /tmp/install-2.log /home/friend/.local/share/songcharter/runtime/runtime.json \
  /home/friend/.local/share/songcharter/doctor.json
quiet "$art/install-2.log"

friend "the window closed while it installs" "$DAMAGED"'
lock=$home/runtime/state/install.lock
script -qefc "bash /dist/install.sh --from /dist --lane auto --yes" /dev/null </dev/null >/tmp/install-closed.txt 2>&1 &
window=$!
until grep -q "== \[7/10\]" /tmp/install-closed.txt; do
  kill -0 "$window" 2>/dev/null || { tail -n 20 /tmp/install-closed.txt; echo "30-install: it never reached step 7"; exit 1; }
  sleep 0.05
done
if flock -n "$lock" true; then echo "30-install: a running install does not hold its lock"; exit 1; fi
kill -KILL "$window"   # the terminal goes with it
start=$(date +%s%N)
flock -w 10 "$lock" true || { echo "30-install: the install runs on after its window was closed"; exit 1; }
log=$(echo "$home"/logs/install-*.log)
[ -s "$log" ]
if grep -a "is installed" "$log"; then echo "30-install: the install went on to its end"; exit 1; fi
echo "all of it ended $((($(date +%s%N) - start) / 1000000)) ms after the window ($(script --version))"
rm "$log"'

friend "the line pasted again on a terminal" "$DAMAGED"'
files() { find "$home/runtime" -name __pycache__ -prune -o -path "$home/runtime/state" -prune -o -type f \
  -printf "%P %s %i %T@\n" | sort; }
files >/tmp/files-1.txt
start=$SECONDS
code=0
script -qefc "stty cols 90; bash /dist/install.sh --from /dist --lane auto --yes" /dev/null </dev/null >/tmp/install-tty.txt || code=$?
[ "$code" -eq 0 ] || { tail -n 40 /tmp/install-tty.txt; exit 1; }
echo "a healthy install pasted again: $((SECONDS - start)) s in all"
files >/tmp/files-2.txt
echo "$(wc -l </tmp/files-1.txt) files; changed:"
{ diff /tmp/files-1.txt /tmp/files-2.txt || true; } | sed -n "s/^[<>] //p" | cut -d" " -f1 | sort -u | tee /tmp/changed.txt
# what each run writes: our two notes, uv in its cache, and `uv python install` two marks of its Python
if grep -vE "^(runtime\.json|uv-cache\.key(\.part)?|uv-cache/.*|(env|allin1)/\.lock|python/[^/]*/(BUILD|lib/python3[^/]*/EXTERNALLY-MANAGED))$" \
  /tmp/changed.txt; then
  echo "30-install: the healthy install changed the files above"
  exit 1
fi
if grep -naE "installing again|cache: emptied|Download(ing|ed) |^fetch " /tmp/install-tty.txt; then
  echo "30-install: the healthy install did the above again"
  exit 1
fi
start=$(date +%s%N)
damaged env
damaged allin1
ms=$((($(date +%s%N) - start) / 1000000))
echo "the look at both environments: $ms ms"
[ "$ms" -lt 10000 ]
log=$(echo "$home"/logs/install-*.log)
[ -s "$log" ]
~/.local/bin/songcharter diagnostics --out /tmp/diagnostics.zip >/dev/null
"$home/runtime/env/bin/python" - "logs/${log##*/}" <<PY
import os, sys, zipfile
text = zipfile.ZipFile("/tmp/diagnostics.zip").read(sys.argv[1]).decode()
assert "== [7/10] The environments" in text and "is installed" in text, text
assert not [c for c in text if ord(c) < 32 and c != "\n"] and os.environ["HOME"] not in text, text
print("the diagnostics zip has the log, cleaned:", len(text), "characters")
PY'
keep /tmp/install-tty.txt /tmp/changed.txt

friend "doctor" '~/.local/bin/songcharter doctor --json /tmp/doctor-full.json'
keep /tmp/doctor-full.json

friend "the new engine is whole" '
"$HOME/.local/share/songcharter/runtime/env/bin/python" - <<PY
import json, os
from pathlib import Path
runtime = Path(os.environ["HOME"]) / ".local/share/songcharter/runtime"
got = json.loads((runtime / "runtime.json").read_text())["engine3"]
assert got == {"ready": True, "missing": []}, got
folder = runtime / "autochart"
assert (folder / "src3/engine/bin/autochart-engine.cjs").is_file()
texts = sorted(p.name for p in (folder / "models3/licenses").iterdir())
assert {"fretformer-3-model-license-1.0.txt", "fretformer-3-notice.txt", "cc-by-nc-4.0.txt"} <= set(texts), texts
print("the new engine is whole, with", len(texts), "licence texts")
PY
du -sh ~/.local/share/songcharter/runtime/autochart/src3 ~/.local/share/songcharter/runtime/autochart/models3'

friend "the clip, with nothing chosen: the new engine" '
~/.local/bin/songcharter chart /clip.wav --out ~/Songs/Clip --device cpu >/tmp/clip.log 2>&1 || { tail -n 40 /tmp/clip.log; exit 1; }
~/.local/share/songcharter/runtime/env/bin/python /ci/check_gate.py ~/Songs/Clip /clip.wav.json | tee /tmp/clip.txt
grep -q "; guitar by fretformer3;" /tmp/clip.txt || { echo "30-install: not a chart of the new engine"; exit 1; }
grep -E "^(grid|tempo map|guitar|bass|drums|stages): " /tmp/clip.log'
keep /tmp/clip.log /home/friend/Songs/Clip/report.json

friend "the clip, with the engine from 0.5" '
~/.local/bin/songcharter chart /clip.wav --out ~/Songs/"Clip old engine" --device cpu --engine fretformer2 >/tmp/clip-2.log 2>&1 ||
  { tail -n 40 /tmp/clip-2.log; exit 1; }
~/.local/share/songcharter/runtime/env/bin/python /ci/check_gate.py ~/Songs/"Clip old engine" /clip.wav.json | tee /tmp/clip-2.txt
if grep -q "guitar by fretformer3" /tmp/clip-2.txt; then echo "30-install: not a chart of the engine from 0.5"; exit 1; fi
grep -E "^(grid|tempo map|guitar|bass|drums|stages): " /tmp/clip-2.log
cp ~/Songs/"Clip old engine/report.json" /tmp/report-2.json'
keep /tmp/clip-2.log /tmp/report-2.json

friend "uninstall, keeping the downloads, then the install again" '
printf "n\n" | ~/.local/bin/songcharter uninstall
[ ! -e ~/.local/bin/songcharter ] && [ ! -e ~/.local/share/songcharter/app ] && [ -d ~/.local/share/songcharter/runtime/env ]
bash /dist/install.sh --from /dist --lane auto --yes >/tmp/install-3.log 2>&1 || { tail -n 40 /tmp/install-3.log; exit 1; }
if grep -nE "Download(ing|ed) " /tmp/install-3.log; then echo "30-install: uv downloaded on the reinstall"; exit 1; fi
if grep -n "^fetch " /tmp/install-3.log; then echo "30-install: fetch downloaded on the reinstall"; exit 1; fi
echo "the reinstall downloaded nothing"'
keep /tmp/install-3.log
quiet "$art/install-3.log"

friend "uninstall, deleting everything" '
printf "y\n" | ~/.local/bin/songcharter uninstall
for gone in ~/.local/share/songcharter ~/.cache/songcharter ~/.local/bin/songcharter; do
  [ ! -e "$gone" ] || { echo "30-install: $gone is still there"; exit 1; }
done'
echo "30-install: ok"
