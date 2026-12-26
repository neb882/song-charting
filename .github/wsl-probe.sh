#!/usr/bin/env bash
# The player's side of .github/workflows/wsl-probe.yml, run inside WSL2 as an ordinary user: wsl-probe.sh STEP REPO
set -uo pipefail
step=$1 repo=$2
sc=~/.local/bin/songcharter home=~/.local/share/songcharter
case $step in
install)
  tag=v0.6.0 url=https://github.com/neb882/song-charting/releases/download/v0.6.0
  cd ~ && . /etc/os-release && echo "$PRETTY_NAME, $(uname -r), user $(id -un), tag $tag"
  curl -fsSLO "$url/install.sh" && curl -fsSL "$url/SHA256SUMS" | grep ' install.sh$' | sha256sum -c - || exit 1
  t=$SECONDS; bash install.sh --yes --lane cpu; code=$?
  echo "RESULT install: exit $code after $((SECONDS - t)) s"
  df -h / /mnt/c | cat
  exit $code ;;
chart)
  free -m; "$sc" doctor; echo "RESULT doctor: exit $?"
  cp "$repo/clip.wav" "$repo/clip.wav.json" ~/ || exit 1
  ( low=99999999; while :; do a=$(awk '/MemAvailable/{print $2}' /proc/meminfo); ((a < low)) && { low=$a; echo "$low" >~/low; }; sleep 1; done ) &
  watch=$!
  t=$SECONDS; "$sc" chart ~/clip.wav --out ~/Songs/Clip; code=$?
  kill $watch
  echo "RESULT chart: exit $code after $((SECONDS - t)) s, lowest memory left $(($(cat ~/low) / 1024)) MB of $(free -m | awk '/Mem:/{print $2}')"
  sudo -n dmesg 2>/dev/null | grep -i 'out of memory' && echo "RESULT killed for memory"
  "$home/runtime/env/bin/python" "$repo/packaging/ci/check_gate.py" ~/Songs/Clip ~/clip.wav.json; echo "RESULT the chart against the clip's own answer: exit $?"
  ls -la ~/Songs/Clip
  exit $code ;;
esac
