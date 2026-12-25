#!/usr/bin/env bash
# install.sh: songcharter in WSL2 (or plain Linux), from its GitHub release, for this user, with no sudo (M4-03).
#
#   bash install.sh [--lane auto|cpu|cu126|cu132] [--yes] [--from DIR|URL] [--windows-ram-gb N]
#
# Ten steps, each with a header: where it runs (WSL or not), the torch lane (from nvidia-smi, at every run), free
# disk, WSL's memory, what will be downloaded (then "Continue? [Y/n]" unless --yes), uv and Python and the app, the
# two environments (songcharter's and allin1's, with `uv sync --frozen` on exactly one lane), the rest (python -m
# songcharter.runtime setup: Node, scan-chart, autochart and its models, the pipeline's models, the new guitar and bass
# engine, which it can finish without, runtime.json, doctor.json), the Windows side (python -m songcharter.wslsetup apply: .wslconfig and the Start-menu shortcut), and
# the launcher, ~/.local/bin/songcharter. On plain Linux the Windows steps are skipped.
#
#   * Rerunnable: every step checks what is there first, downloads go through .part files (resumed), and a failure
#     ends with "songcharter: <step> failed: <one line>. Run the same command again to continue." (exit 2). A rerun
#     picks the lane again, so a new driver moves the install to the GPU build.
#   * This script's own downloads (uv, the app): up to 8 tries at each address, each going on from where the last one
#     stopped, and a connection that stalls for a minute counts as dropped. A file that is gone (HTTP 401, 403, 404,
#     410, 451 at every address) or is not the pinned one twice ends with "this version of songcharter can no longer be
#     installed ... Look for a newer version at ..." instead, as songcharter/runtime.py's downloads do.
#   * It repairs itself (order 9). After each `uv sync` every package's files are compared with the list uv installed
#     them by (python -m songcharter.runtime packages), and what an install closed at the wrong second left half there
#     is linked again from uv's cache; npm's packages are swapped in whole (songcharter/runtime.py); a damaged model is
#     downloaded again. A stop at any step is put right by pasting the line again.
#   * uv's cache is emptied once when the lane or a lock's packages change (cache_key; runtime/uv-cache.key says which
#     the cache is for): the packages in use are hard links and stay, the older version's would stay on C: for good.
#   * On a terminal, with `script` (Ubuntu's bsdutils), the install runs inside it and all it shows is kept in
#     <home>/logs/install-<time>.log (record), which a failure names as the file to send, and the diagnostics zip takes.
#   * Closing the window ends the install, and one runs at a time: from step 6 on it holds a lock (one_at_a_time), so a
#     line pasted while another install runs stops, exit 2, having changed nothing.
#   * --from takes the release assets (this script's tarball) from a folder or a URL prefix: for CI, and for a candidate
#     that is handed over as files before any release (docs/work-orders/new-engine-pc-check.md);
#     $SONGCHARTER_RELEASE_URL replaces the release URL prefix (M4-07's check runs the guide's line against a local
#     server). $SONGCHARTER_HOME moves the install (default ~/.local/share/songcharter).
#   * uv's cache is songcharter's own, runtime/uv-cache ($UV_CACHE_DIR for every uv call here), never the person's
#     ~/.cache/uv, which other uv projects share: the disk check counts only songcharter's folders, and uninstall
#     deletes only them.
#   * Never under a running songcharter (M5-13): step 6 deletes the older app/<version> and step 7 re-syncs the
#     environment its page server runs from, which may be charting. So before step 6, the first that changes
#     anything, a songcharter server answering /api/hello on 127.0.0.1 (songcharter ui's ports, 8765-8784; any
#     version) stops the install, exit 2: "close the songcharter window first, then paste the line again".
#   * packaging/release/build.sh fills in the @...@ values below; this file in the repository is the template.
#   * Needs bash, curl or wget, tar, xz and sha256sum, which Ubuntu's WSL image ships. Refuses to run as root.
set -Eeuo pipefail

VERSION="@VERSION@"
APP_SHA256="@APP_SHA256@"
RELEASE_URL="${SONGCHARTER_RELEASE_URL:-@RELEASE_URL@}"
UV_URL="@UV_URL@"
UV_SHA256="@UV_SHA256@"
NOTICE_URL="@NOTICE_URL@"   # this build's NOTICE.txt, by its commit: what the licence prompt names until the app is here
UV_VERSION=0.13.5
PYTHON_VERSION=3.13.17
WSL_NVIDIA_SMI=/usr/lib/wsl/lib/nvidia-smi   # WSL's, from the Windows driver [doc: NVIDIA's WSL guide]
SMI_TIMEOUT_S=15                             # songcharter.device's: a slower nvidia-smi is a GPU out of reach
# uv's addresses in the order they are tried, both its publisher's; one hash for all (songcharter/runtime.py's _URLS)
UV_URLS="$UV_URL https://releases.astral.sh/github/uv/releases/download/$UV_VERSION/uv-x86_64-unknown-linux-gnu.tar.gz"
RELEASES_PAGE=https://github.com/neb882/song-charting/releases   # where a version that still installs is
DOWNLOAD_TRIES=8                             # tries at each address of a file
DOWNLOAD_PAUSE_S=3                           # between two of them
UI_PORTS=$(seq -s ' ' 8765 8784)             # songcharter ui's (songcharter/ui/server.py's PORTS; v0.1.0's too)
UI_TIMEOUT_S=3                               # each port's answer: a server busy with a chart may be slow
LOCK_WAIT_S=5                                # for the lock: an install whose window was just closed may still be ending
GB=1000000000
# free disk each lane needs, in GB: the downloads unpacked plus the work folders' 5 GB [decision; M4-05, M4-08 measure]
# cpu: 2.8 GB installed (M4-05's CI), 1.0 GB for the new engine (packaging/autochart's two lists; on every lane) and
# 5 GB of work folders. An update's is checked with it, in step 3, before anything is replaced
need_gb() { case $1 in cpu) echo 9 ;; *) echo 16 ;; esac; }
# what each lane downloads, in GB: the Python packages, then the rest (Node, autochart and its models, the CUDA
# provider on a GPU lane, the pipeline's models, the new engine) [here: the locks' wheel sizes; M4-05 confirms]
packages_gb() { case $1 in cpu) echo 0.45 ;; cu126) echo 3.9 ;; cu132) echo 3.2 ;; esac; }
REST_GB=2
KEPT_LOGS=5                                  # the newest install logs that stay; uv's progress bars make them big

step=start
fail() {   # the one last line of a failure, then exit 2
  trap - ERR
  echo "songcharter: $step failed: $*. Run the same command again to continue." >&2
  exit 2
}
fail_gone() {   # the same for a file no address has any more: no rerun can help (songcharter/runtime.py's GONE)
  trap - ERR
  echo "songcharter: $step failed: this version of songcharter can no longer be installed, because a file it needs was removed or changed by its publisher. Look for a newer version at $RELEASES_PAGE" >&2
  exit 2
}
on_error() { fail "'$2' exited $1"; }
header() { step=$1; echo; echo "== [$2/10] $3"; }
have() { command -v "$1" >/dev/null 2>&1; }
trim() { local s=$1; s=${s#"${s%%[![:space:]]*}"}; printf '%s' "${s%"${s##*[![:space:]]}"}"; }
gb() { awk -v b="$1" 'BEGIN { printf "%.1f", b / 1e9 }'; }

usage() {
  echo "usage: bash install.sh [--lane auto|cpu|cu126|cu132] [--yes] [--from DIR|URL] [--windows-ram-gb N]"
}

# ------------------------------------------------------------------------------------------------ helpers

sha_of() { sha256sum "$1" | cut -d' ' -f1; }

fetch_once() {   # URL PART: one try, going on from what PART holds; its status is curl's (or wget's), and $http the
  # last HTTP status, or empty. A connection under 1000 bytes/s for a minute ends (wget: silent for a minute)
  local code=0
  http=""
  if have curl; then
    http=$(curl -fL --connect-timeout 30 --speed-limit 1000 --speed-time 60 -C - -o "$2" -w '%{http_code}' "$1") ||
      code=$?
  else
    wget -c -t 1 -T 60 -O "$2" "$1" || code=$?
    if [ "$code" -eq 8 ] || [ "$code" -eq 6 ]; then   # the server's error (6: a 401): which, asked without the file
      http=$({ wget --spider -S -t 1 -T 30 "$1" 2>&1 || true; } | sed -n 's|^ *HTTP/[0-9.]* \([0-9]*\).*|\1|p' | tail -n 1)
    fi
  fi
  return "$code"
}

download() {   # URLS DEST SHA256: DEST, checked against SHA256, from the first of the addresses URLS (separated by
  # spaces) that has it, through DEST.part (resumed when it holds a start)
  local urls=$1 dest=$2 sha=$3 part=$2.part url try code got http wrong failed=""
  if [ -f "$dest" ] && [ "$(sha_of "$dest")" = "$sha" ]; then return 0; fi
  rm -f "$dest"
  mkdir -p "$(dirname "$dest")"
  if [ -s "$part" ] && [ "$(sha_of "$part")" = "$sha" ]; then mv -f "$part" "$dest"; return 0; fi
  have curl || have wget || fail "neither curl nor wget is installed (sudo apt install curl)"
  for url in $urls; do
    echo "downloading $url"
    wrong=0
    for ((try = 1; try <= DOWNLOAD_TRIES; try++)); do
      code=0
      fetch_once "$url" "$part" || code=$?
      if [ "$code" -eq 0 ]; then
        got=$(sha_of "$part")
        if [ "$got" = "$sha" ]; then mv -f "$part" "$dest"; return 0; fi
        rm -f "$part"
        echo "$url has SHA-256 $got, not the pinned $sha"
        wrong=$((wrong + 1))
        if [ $wrong -eq 2 ]; then continue 2; fi   # as if it were gone: a second download, from the start, is no better
        echo "downloading it again from the start"
        continue
      fi
      case $http in
        401 | 403 | 404 | 410 | 451) echo "$url: HTTP $http"; continue 2 ;;
        416) rm -f "$part" ;;   # the .part has all the file's bytes or more, and its hash was wrong
        408 | 429) ;;
        4??) failed="$url (HTTP $http)"; continue 2 ;;   # no use asking again
      esac
      case $code in 33 | 36) rm -f "$part" ;; esac   # curl: the server cannot go on from the middle
      if [ $try -lt "$DOWNLOAD_TRIES" ]; then
        echo "the download stopped; going on with it (try $((try + 1)) of $DOWNLOAD_TRIES)"
        sleep "$DOWNLOAD_PAUSE_S"
      fi
    done
    failed="$url ($DOWNLOAD_TRIES tries)"
  done
  if [ -n "$failed" ]; then fail "could not download $failed"; fi
  fail_gone
}

asset() {   # NAME DEST SHA256: a release asset, from --from (a folder or a URL prefix) or the release
  if [ -n "$from" ] && [ -d "$from" ]; then
    [ -f "$from/$1" ] || fail "$from has no $1"
    cp -f "$from/$1" "$2.part"
    [ "$(sha_of "$2.part")" = "$3" ] || { rm -f "$2.part"; fail "$from/$1 is not the file this install.sh was built with"; }
    mv -f "$2.part" "$2"
  else
    download "${from:-$RELEASE_URL}/$1" "$2" "$3"
  fi
}

win_cmd() {   # ARGS...: cmd.exe through WSL's interop, run from /mnt/c so it does not warn about a UNC folder
  [ -n "$cmd_exe" ] || return 1
  (cd /mnt/c 2>/dev/null || cd /; timeout 10 "$cmd_exe" /d "$@")
}

previous_lane() {   # the lane in runtime.json, if there is one
  sed -n 's/^ *"lane": *"\([a-z0-9]*\)".*/\1/p' "$home/runtime/runtime.json" 2>/dev/null | head -n 1 || true
}

choose_lane() {   # ASKED (auto or a lane): sets lane, lane_reason and lane_warning; refuses a silent move to cpu
  local asked=$1 smi="" out="" code=0 name="" driver="" cap="" major=0 cap10=-1 state
  lane_warning=""
  smi=$(command -v nvidia-smi || true)
  if [ -z "$smi" ] && [ -x "$WSL_NVIDIA_SMI" ]; then smi=$WSL_NVIDIA_SMI; fi
  if [ -z "$smi" ]; then
    state=missing
  else
    out=$(timeout "$SMI_TIMEOUT_S" "$smi" --query-gpu=name,driver_version,compute_cap --format=csv,noheader,nounits \
      2>&1) || code=$?
    if [ "$code" -eq 124 ]; then
      state=failed   # a timeout too: songcharter.device counts it as a GPU out of reach
      out="nvidia-smi did not answer within $SMI_TIMEOUT_S s"
    elif [ "$code" -ne 0 ]; then
      state=failed   # there but failing: a GPU it cannot reach (songcharter.device's SMI_FAILED), not no GPU
      out="nvidia-smi failed (exit $code): $(printf '%s' "$out" | tr -s '\r\n\t ' ' ' | cut -c1-200)"
    elif [ -z "$(printf '%s' "$out" | tr -d '[:space:]')" ]; then
      state=none
    else
      state=ok
      IFS=, read -r name driver cap _ <<<"$(printf '%s\n' "$out" | head -n 1)"
      name=$(trim "$name"); driver=$(trim "$driver"); cap=$(trim "$cap")
      major=${driver%%.*}
      if [[ $major =~ ^[0-9]+$ ]]; then major=$((10#$major)); else major=0; fi
      if [[ $cap =~ ^([0-9]+)\.([0-9])$ ]]; then cap10=$((10#${BASH_REMATCH[1]} * 10 + BASH_REMATCH[2])); fi
    fi
  fi
  if [ "$asked" != auto ]; then
    lane=$asked lane_reason="asked for with --lane $asked"
    return 0
  fi
  case $state in
    missing | none) lane=cpu lane_reason="no NVIDIA GPU found" ;;
    failed)
      local before
      before=$(previous_lane)
      if [ "$before" = cu126 ] || [ "$before" = cu132 ]; then
        fail "$out: the GPU is out of reach, not missing, so this $before install is not moved to the CPU build. Restart Windows (or update the NVIDIA driver) and run the same line again; or add --lane cpu to move to the CPU build"
      fi
      lane=cpu lane_reason="nvidia-smi failed, so CUDA cannot run: $out"
      # a first install (or a cpu one): said at step 2 and at the end, as nothing later would say it
      lane_warning="the GPU is out of reach, not missing, so this is the CPU build: restart Windows (or update the NVIDIA driver), then paste the install line again: it switches to the GPU build (about 3 GB)"
      ;;
    ok)
      if [ "$major" -lt 528 ]; then
        lane=cpu lane_reason="$name with driver $driver: update the NVIDIA driver to 528 or newer, then paste the install line again"
      elif [ "$major" -ge 580 ] && { [ "$cap10" -ge 75 ] || [ "$cap10" -lt 0 ]; }; then
        lane=cu132 lane_reason="$name, driver $driver, compute capability ${cap:-unknown}"
      elif [ "$cap10" -ge 120 ]; then
        lane=cpu lane_reason="$name (compute capability $cap) needs a 580 or newer driver, and this one is $driver (the cu126 build has no kernels for it): update the NVIDIA driver to 580 or newer, then paste the install line again"
      else
        lane=cu126 lane_reason="$name, driver $driver, compute capability $cap"
        if [ "$major" -lt 580 ]; then
          lane_warning="songcharter's engine from 0.5 charts the guitar on the CPU: update the NVIDIA driver to 580 or newer, then paste the install line again: it switches to the GPU build (about 3 GB)"
        else
          lane_warning="songcharter's engine from 0.5 charts the guitar on the CPU: compute capability $cap is under 7.5, which the GPU build for the guitar (cu132) needs"
        fi
      fi
      ;;
  esac
}

helper() {   # WHAT COMMAND...: one of the install's Python helpers (steps 8 and 9), its exit status in helper_code
  # 0 and 1 come back. Any other end (an error, a bug, a signal such as the out-of-memory killer's SIGKILL) ends the
  # install with the one failure line: the helper's own, when it wrote it to $SONGCHARTER_FAILURE as it printed it
  # last, else this one.
  local what=$1 failure=$state/failure
  shift
  rm -f "$failure"
  helper_code=0
  SONGCHARTER_FAILURE=$failure "$@" || helper_code=$?
  case $helper_code in 0 | 1) return 0 ;; esac
  if [ -s "$failure" ]; then trap - ERR; exit "$helper_code"; fi
  local why="exit $helper_code"
  if [ "$helper_code" -gt 128 ]; then
    local sig=$((helper_code - 128))
    why="killed by signal $sig ($(kill -l "$sig" 2>/dev/null || echo ?))"
    if [ "$sig" -eq 9 ]; then why="$why: perhaps Linux ran out of memory"; fi
  fi
  fail "$what stopped before it finished ($why)"
}

sync_env() {   # WHAT PROJECT ENVIRONMENT [OPTIONS...]: `uv sync --frozen` of one environment on the chosen lane,
  # then every package's files against the disk (songcharter.runtime's damaged_packages, the copy in $app, run with the
  # standard library alone). uv takes a package whose dist-info is there for installed, so one it was stopped in stays
  # half linked; it is installed again by name, from uv's cache where that has it, and all of them if that is not enough
  case ${lane:-} in
    cpu | cu126 | cu132) ;;
    *) fail "no torch lane is chosen (${lane:-none}): it is cpu, cu126 or cu132. Without one, uv sync would install PyPI's CUDA torch (about 3 GB), and allin1 would have no torchaudio" ;;
  esac
  local what=$1 project=$2 env=$3 bad name code again=()
  shift 3
  local sync=("$uv" sync --project "$project" --frozen --no-dev --managed-python --python "$PYTHON_VERSION"
    --extra "$lane" "$@")
  echo "$what: $env (lane $lane)"
  export UV_PROJECT_ENVIRONMENT="$env"
  # never uv on a folder a stop left with no Python in it, which uv refuses for good, or with no sound pyvenv.cfg: uv
  # takes that for the Python it links to, and removes and adds packages there
  if [ -e "$env" ] && ! { [ -x "$env/bin/python" ] && grep -qsE '^home *= */' "$env/pyvenv.cfg"; }; then rm -rf "$env"; fi
  # uv stops for good at a RECORD it was once stopped in writing, before anything could be looked at: the look takes
  # such a package's dist-info away and names it, and uv is asked once more
  "${sync[@]}" || {
    code=$?
    bad=$(damaged "$env" 2>/dev/null) || bad=""
    [ -n "$bad" ] || fail "uv sync of $what exited $code (its error is above)"
    echo "$what: an earlier install was stopped before it was whole ($bad); trying again"
    "${sync[@]}" || fail "uv sync of $what exited $? (its error is above)"
  }
  bad=$(damaged "$env") || fail "the check of $what stopped (its error is above)"
  if [ -n "$bad" ]; then
    echo "$what: an earlier install was stopped before it was whole; installing again: $bad"
    for name in $bad; do again+=(--reinstall-package "$name"); done
    # --offline: a reinstall asks each package's server about its cached file again, which needs no asking
    "${sync[@]}" --offline "${again[@]}" 2>/dev/null || "${sync[@]}" "${again[@]}" ||
      fail "uv sync of $what exited $? (its error is above)"
    bad=$(damaged "$env") || fail "the check of $what stopped (its error is above)"
  fi
  if [ -n "$bad" ]; then   # the cache's own files are the damaged ones, or more than the packages named
    echo "$what: installing all of it again (still not whole: $bad)"
    # shellcheck disable=SC2086   # one name each
    "$uv" cache clean $bad || true
    "${sync[@]}" --reinstall || fail "uv sync of $what exited $? (its error is above)"
    bad=$(damaged "$env") || fail "the check of $what stopped (its error is above)"
    [ -z "$bad" ] || fail "files of $what are missing right after they were installed ($bad): the disk may be failing, or another program deletes them"
  fi
  unset UV_PROJECT_ENVIRONMENT
}

damaged() {   # ENVIRONMENT: the packages in it whose files are not as installed, on a line (sync_env)
  PYTHONPATH="$app" "$1/bin/python" -PS -m songcharter.runtime packages "$1"
}

cache_key() {   # APP LANE: what uv's cache is filled for: the lane, and the packages of the two locks in the app folder
  # APP. songcharter's own version, which each release changes in its lock, is left out: it is no download
  local lock
  printf '%s ' "$2"
  for lock in "$1/uv.lock" "$1/packaging/allin1/uv.lock"; do
    if [ -f "$lock" ]; then
      awk '/^name = "songcharter/ { print; if ((getline line) > 0 && line !~ /^version = /) print line; next } { print }' "$lock"
    fi
  done | sha256sum | cut -d' ' -f1
}

here_bytes() {   # [KEY]: the bytes here already of what the lane needs, and that stay: what runtime/ holds and the
  # models. The environments and uv's cache count only while they are for the lane and the packages KEY names (without
  # one, for the lane: a new version's locks are known once step 6 has them). The songs' work folders never do
  local key=${1:-} p there=() cached="" installed="" size=0
  if [ -f "$uv_key" ]; then cached=$(cat "$uv_key"); else cached=$before; fi
  if [ -f "$state/install.done" ]; then installed=$(sed -n 's/^packages=//p' "$state/install.done" | tail -n 1); fi
  installed=${installed:-$before}
  for p in "$runtime"/* "$cache/songcharter/models"; do
    [ -e "$p" ] || continue
    case ${p#"$runtime/"} in
      uv-cache) same_packages "$cached" "$key" || continue ;;
      env | allin1) same_packages "$installed" "$key" || continue ;;
    esac
    there+=("$p")
  done
  if [ ${#there[@]} -gt 0 ]; then
    size=$({ du -scb -- "${there[@]}" 2>/dev/null || true; } | tail -n 1 | cut -f1)   # a file linked twice counts once
  fi
  if [[ $size =~ ^[0-9]+$ ]]; then echo "$size"; else echo 0; fi
}

same_packages() {   # HAVE KEY: whether HAVE (a cache_key, only a lane from an older install, or nothing known) is for
  # this lane and, where both say, KEY's packages
  local have_lane=${1%% *} have_locks="" locks=""
  if [[ $1 == *" "* ]]; then have_locks=${1#* }; fi
  if [[ $2 == *" "* ]]; then locks=${2#* }; fi
  [ -z "$have_lane" ] || [ "$have_lane" = "$lane" ] || return 1
  [ -z "$have_locks" ] || [ -z "$locks" ] || [ "$have_locks" = "$locks" ]
}

check_disk() {   # [KEY]: the lane's need against the free disk
  local need present left free_home free_c="" on_c=""
  need=$(($(need_gb "$lane") * GB))
  present=$(here_bytes "${1:-}")
  left=$((need > present ? need - present : 0))
  free_home=$(df -B1 --output=avail -- "$HOME" | tail -n 1 | tr -d ' ')
  if [ $in_wsl -eq 1 ] && [ -d /mnt/c ]; then free_c=$(df -B1 --output=avail -- /mnt/c 2>/dev/null | tail -n 1 | tr -d ' ' || true); fi
  echo "lane $lane needs about $(need_gb "$lane") GB (the downloads unpacked, and 5 GB of work folders); $(gb "$present") GB of it is here already"
  if [ -n "$free_c" ]; then on_c=", $(gb "$free_c") GB on C: (where WSL's disk grows)"; fi
  echo "free: $(gb "$free_home") GB in $HOME$on_c"
  if [ "$free_home" -lt "$left" ] || { [ -n "$free_c" ] && [ "$free_c" -lt "$left" ]; }; then
    fail "not enough free disk: lane $lane needs about $(need_gb "$lane") GB, of which $(gb "$present") GB is here already: $(gb "$left") GB more are needed, and there are $(gb "$free_home") GB free in $HOME${free_c:+ and $(gb "$free_c") GB on C:}. Free some disk space first"
  fi
}

fresh_cache() {   # uv's cache for this lane and this version's packages: emptied when it is for others, once. The key
  # is written before the sync fills it, so an update stopped after this goes on with what it has downloaded
  local key
  key=$(cache_key "$app" "$lane")
  if [ -d "$uv_cache" ] && [ -f "$uv_key" ] && [ "$(cat "$uv_key")" != "$key" ]; then
    check_disk "$key"
    echo "uv's cache: emptied (it holds the packages of the older version or of another lane)"
    rm -rf "$uv_cache"
  fi
  printf '%s\n' "$key" >"$uv_key.part"
  mv -f "$uv_key.part" "$uv_key"
}

record() {   # ARGS...: on a terminal, the install run again inside `script`, which keeps what it shows in a log (a pipe
  # to tee would take uv's progress bars away), and its exit status; back here when that cannot be. Closing the window
  # ends this bash (SIGHUP), but not script, which blocks that signal: setpriv has the kernel kill script when this
  # bash is gone. That closes the inner terminal, and so ends the inner install and all it runs, as closing the window
  # does without the recording
  local log code=0 old shown
  [ -z "${SONGCHARTER_INSTALL_LOG:-}" ] && [ -t 0 ] && [ -t 1 ] && [ -f "$0" ] && have script || return 0
  SHELL=/bin/bash setpriv --pdeathsig KILL script -qefc true /dev/null </dev/null >/dev/null 2>&1 || return 0
  mkdir -p "$home/logs" 2>/dev/null || return 0
  log=$home/logs/install-$(date +%Y%m%d-%H%M%S).log
  { ls -1r "$home/logs"/install-*.log 2>/dev/null || true; } | tail -n +"$KEPT_LOGS" | while read -r old; do rm -f -- "$old"; done
  trap - ERR INT TERM
  SONGCHARTER_INSTALL_LOG=$log SHELL=/bin/bash \
    setpriv --pdeathsig KILL script -qefc "$(printf '%q ' bash "$0" "$@")" "$log" || code=$?
  if [ "$code" -gt 1 ]; then
    shown=$(wslpath -w "$log" 2>/dev/null || true)
    shown=${shown:-$log}
    printf '\nIf pasting the line again does not help, send this file to the person who helps you with songcharter:\n%s\n' "$shown" >&2
  fi
  exit "$code"
}

running_ui() {   # "PORT VERSION" of the first songcharter server answering /api/hello on 127.0.0.1 (UI_PORTS), else
  # status 1. Through bash's /dev/tcp, so it needs neither curl nor wget; a port nothing listens on refuses at once,
  # and one that does not answer within UI_TIMEOUT_S is not songcharter's (its own find_running gives up sooner)
  local port reply version
  for port in $UI_PORTS; do
    reply=$(timeout "$UI_TIMEOUT_S" bash -c 'exec 3<>"/dev/tcp/127.0.0.1/$1" || exit 1
      printf "GET /api/hello HTTP/1.0\r\nHost: 127.0.0.1:%s\r\n\r\n" "$1" >&3
      head -c 65536 <&3' _ "$port" 2>/dev/null) || true
    if [[ $reply =~ \"app\"[[:space:]]*:[[:space:]]*\"songcharter\" ]]; then
      version=$(printf '%s\n' "$reply" | sed -n 's/.*"version": *"\([0-9A-Za-z.+-]\{1,40\}\)".*/\1/p' | head -n 1)
      echo "$port${version:+ $version}"
      return 0
    fi
  done
  return 1
}

refuse_if_running() {   # before step 6 (the header): a running songcharter stops the install, exit 2, nothing changed
  local found port version=""
  found=$(running_ui) || return 0
  read -r port version <<<"$found"
  trap - ERR
  echo "songcharter: songcharter${version:+ $version} is still running (port $port): close the songcharter window first, then paste the line again. Nothing was changed." >&2
  exit 2
}

one_at_a_time() {   # LOCK: from here to the end this install, with every program it starts, holds the file LOCK: two at
  # once would write the same downloads and environments
  have flock || return 0
  exec 9>>"$1"
  flock -w "$LOCK_WAIT_S" 9 && return 0
  trap - ERR
  echo "songcharter: another songcharter install is still running: wait until it has finished, then paste the line again. If you see no other install, restart the PC first. Nothing was changed." >&2
  exit 2
}

# ------------------------------------------------------------------------------------------------ the steps

main() {
  local lane_asked=auto yes=0 ram_gb=${SONGCHARTER_WINDOWS_RAM_GB:-} args=("$@")
  from=""
  while [ $# -gt 0 ]; do
    case $1 in
      --lane) [ $# -ge 2 ] || { usage >&2; exit 2; }; lane_asked=$2; shift 2 ;;
      --lane=*) lane_asked=${1#*=}; shift ;;
      --yes | -y) yes=1; shift ;;
      --from) [ $# -ge 2 ] || { usage >&2; exit 2; }; from=${2%/}; shift 2 ;;
      --from=*) from=${1#*=}; from=${from%/}; shift ;;
      --windows-ram-gb) [ $# -ge 2 ] || { usage >&2; exit 2; }; ram_gb=$2; shift 2 ;;
      --windows-ram-gb=*) ram_gb=${1#*=}; shift ;;
      -h | --help) usage; exit 0 ;;
      *) usage >&2; echo "songcharter: unknown option $1" >&2; exit 2 ;;
    esac
  done
  case $lane_asked in auto | cpu | cu126 | cu132) ;; *) usage >&2; exit 2 ;; esac
  trap 'on_error $? "$BASH_COMMAND"' ERR
  trap 'echo; fail interrupted' INT TERM
  case $VERSION in @*) fail "this is install.sh's template: make the release with packaging/release/build.sh" ;; esac
  [ "$(id -u)" -ne 0 ] || fail "songcharter installs for your own user: run it as your Ubuntu user, without sudo"
  for tool in tar xz sha256sum; do have "$tool" || fail "$tool is not installed (sudo apt install xz-utils coreutils tar)"; done

  home=${SONGCHARTER_HOME:-$HOME/.local/share/songcharter}
  record "${args[@]}"
  local runtime=$home/runtime state=$home/runtime/state dl=$home/runtime/state/downloads
  local app=$home/app/$VERSION launcher=$HOME/.local/bin/songcharter
  local cache=${XDG_CACHE_HOME:-$HOME/.cache} uv=$home/bin/uv py=$home/runtime/env/bin/python
  local uv_cache=$home/runtime/uv-cache   # songcharter's own (the header): uninstall's No keeps it, Yes deletes it
  local uv_key=$uv_cache.key               # which lane and packages it is for (cache_key)
  mkdir -p "$home/bin" "$home/app" "$dl"
  echo "songcharter $VERSION: the install, into $home"

  header where 1 "Where am I"
  in_wsl=0 cmd_exe=""
  if [ -n "${WSL_DISTRO_NAME:-}" ] || grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null; then in_wsl=1; fi
  if [ $in_wsl -eq 1 ]; then
    cmd_exe=$(command -v cmd.exe || true)
    if [ -z "$cmd_exe" ] && [ -x /mnt/c/Windows/System32/cmd.exe ]; then cmd_exe=/mnt/c/Windows/System32/cmd.exe; fi
    if [ -n "$cmd_exe" ] && win_cmd /c "exit 0" >/dev/null 2>&1; then
      echo "WSL (${WSL_DISTRO_NAME:-?}), with Windows interop"
    else
      cmd_exe=""
      echo "WSL (${WSL_DISTRO_NAME:-?}), but Windows interop is off: .wslconfig and the Start-menu shortcut are left to you"
    fi
  else
    echo "plain Linux: the Windows steps (WSL's memory, .wslconfig, the Start-menu shortcut) are skipped"
  fi

  header lane 2 "The torch lane"
  choose_lane "$lane_asked"
  local before
  before=$(previous_lane)
  echo "lane $lane: $lane_reason"
  if [ -n "$lane_warning" ]; then echo "warning: $lane_warning"; fi
  if [ -n "$before" ] && [ "$before" != "$lane" ]; then echo "the lane changes: $before → $lane (uv swaps torch and the CUDA wheels)"; fi

  header disk 3 "Disk"
  local key=""
  # this version's packages, when an earlier run has unpacked it
  if [ -f "$app/uv.lock" ]; then key=$(cache_key "$app" "$lane"); fi
  check_disk "$key"

  if [ $in_wsl -eq 1 ]; then
    header memory 4 "WSL's memory"
    local total wslconfig="unknown (no Windows interop)" profile
    total=$(awk '/^MemTotal:/ { printf "%.1f", $2 * 1024 / 1e9 }' /proc/meminfo)
    if [ -n "$cmd_exe" ]; then
      profile=$(win_cmd /u /c "echo %USERPROFILE%" 2>/dev/null | iconv -f UTF-16LE -t UTF-8 2>/dev/null | tr -d '\r\n' || true)
      profile=$(wslpath -u "$profile" 2>/dev/null || true)
      if [ -z "$profile" ]; then wslconfig="unknown (%USERPROFILE% not found)"
      elif [ -f "$profile/.wslconfig" ]; then wslconfig="$profile/.wslconfig exists"
      else wslconfig="none yet"; fi
    fi
    echo "WSL has $total GB of memory; .wslconfig: $wslconfig"
    echo "after the downloads, WSL's memory is set to Windows' RAM less 4 GB (12 GB on a 16 GB PC), with 8 GB of swap"
  fi

  header plan 5 "What will be downloaded"
  local total_gb
  total_gb=$(awk -v a="$(packages_gb "$lane")" -v b=$REST_GB 'BEGIN { printf "%.1f", a + b }')
  echo "about $total_gb GB: the Python packages for lane $lane ($(packages_gb "$lane") GB), then Node, autochart and its models$([ "$lane" = cpu ] || echo ", the CUDA provider"), the pipeline's models and the new guitar and bass engine, Fretformer 3 (about $REST_GB GB)"
  awk -v g="$total_gb" 'BEGIN { printf "time: about %d min at 25 Mbit/s, %d min at 100 Mbit/s (less when an earlier run got part of it)\n", g * 8000 / 25 / 60 + 0.5, g * 8000 / 100 / 60 + 0.5 }'
  if [ $yes -ne 1 ]; then
    local answer="" notice=$NOTICE_URL
    # the app's own copy once a run has unpacked it (step 6); before that, on a first install, the release's
    if [ -f "$app/NOTICE.txt" ]; then notice=$app/NOTICE.txt; fi
    printf 'Licences: %s (some of the models are for non-commercial use only)\nContinue? [Y/n] ' "$notice"
    read -r answer || answer=""
    case $answer in [nN]*) echo "songcharter: stopped; nothing was downloaded."; exit 1 ;; esac
  fi

  refuse_if_running   # the steps from here change the install, under a server that may be charting (the header)
  one_at_a_time "$state/install.lock"
  header downloads 6 "uv, Python and the app"
  export UV_HTTP_TIMEOUT=300 UV_HTTP_RETRIES=5 UV_PYTHON_INSTALL_DIR="$runtime/python" UV_CACHE_DIR="$uv_cache"
  if [ -x "$uv" ] && [ "$("$uv" --version 2>/dev/null | cut -d' ' -f2)" = "$UV_VERSION" ]; then
    echo "uv $UV_VERSION: already here"
  else
    download "$UV_URLS" "$dl/uv.tar.gz" "$UV_SHA256"
    rm -rf "$dl/uv.x"
    mkdir -p "$dl/uv.x"
    tar -xzf "$dl/uv.tar.gz" -C "$dl/uv.x" --strip-components=1
    [ -x "$dl/uv.x/uv" ] || fail "uv's tarball holds no uv"
    mv -f "$dl/uv.x/uv" "$uv"
    rm -rf "$dl/uv.x" "$dl/uv.tar.gz"
    echo "uv: $("$uv" --version)"
  fi
  if [ -f "$app/.release-sha256" ] && [ "$(cat "$app/.release-sha256")" = "$APP_SHA256" ]; then
    echo "songcharter $VERSION: already here"
  else
    local tarball=songcharter-$VERSION.tar.gz
    asset "$tarball" "$dl/$tarball" "$APP_SHA256"
    rm -rf "$app.part"
    mkdir -p "$app.part"
    tar -xzf "$dl/$tarball" -C "$app.part" --strip-components=1
    echo "$APP_SHA256" >"$app.part/.release-sha256"
    rm -rf "$app"
    mv "$app.part" "$app"
    rm -f "$dl/$tarball"
    echo "songcharter $VERSION: in $app"
  fi
  for old in "$home/app"/*; do
    [ "$old" != "$app" ] || continue
    # an install by 0.5.1 or older has no key: what its cache and environments are for, from its locks before they go
    if [ ! -f "$uv_key" ] && [ -n "$before" ] && [ -f "$old/uv.lock" ]; then
      key=$(cache_key "$old" "$before")
      if [ -f "$state/install.done" ]; then printf 'packages=%s\n' "$key" >>"$state/install.done"; fi
      printf '%s\n' "$key" >"$uv_key"
    fi
    rm -rf -- "$old"
  done
  "$uv" python install --no-bin "$PYTHON_VERSION" || fail "uv python install $PYTHON_VERSION exited $?"

  header environments 7 "The environments (uv sync)"
  fresh_cache
  sync_env "songcharter's environment" "$app" "$runtime/env" --no-editable --extra app
  sync_env "allin1's environment" "$app/packaging/allin1" "$runtime/allin1"

  header setup 8 "Node, scan-chart, autochart and the models"
  # -P: songcharter from the install's environment, never from a songcharter/ folder in the current one
  local code doctor_before
  doctor_before=$(stat -c %y "$home/doctor.json" 2>/dev/null || echo none)
  export PYTHONUNBUFFERED=1
  helper "python -m songcharter.runtime setup" "$py" -P -m songcharter.runtime setup --home "$home" --app "$app" \
    --lane "$lane" --lane-reason "$lane_reason"
  code=$helper_code
  # 1 is doctor's problems only when doctor.json is this run's (its mtime, to the nanosecond); else Python's own 1
  if [ "$code" -eq 1 ] && [ "$(stat -c %y "$home/doctor.json" 2>/dev/null || echo none)" = "$doctor_before" ]; then
    fail "python -m songcharter.runtime setup exited 1 before doctor ran (its error is above)"
  fi

  local flag=$state/restart-wsl
  rm -f "$flag"
  if [ $in_wsl -eq 1 ]; then
    header windows 9 "The Windows side: WSL's memory and the Start-menu shortcut"
    args=(apply --home "$home" --launcher "$launcher" --restart-flag "$flag")
    if [ $yes -eq 1 ]; then args+=(--yes); fi
    if [ -n "$ram_gb" ]; then args+=(--windows-ram-gb "$ram_gb"); fi
    helper "python -m songcharter.wslsetup apply" "$py" -P -m songcharter.wslsetup "${args[@]}"
  fi

  header launcher 10 "The launcher"
  mkdir -p "$(dirname "$launcher")" "$state"
  printf '#!/bin/sh\nexec "%s" -P -m songcharter.launch "$@"\n' "$py" >"$launcher.part"
  chmod 755 "$launcher.part"
  mv -f "$launcher.part" "$launcher"
  printf 'version=%s\nlane=%s\npackages=%s\n' "$VERSION" "$lane" "$(cat "$uv_key")" >"$state/install.done.part"
  mv -f "$state/install.done.part" "$state/install.done"
  echo "launcher: $launcher"
  # doctor.json's summary. Step 8 wrote it before step 9 set WSL's memory, which applies once WSL restarts: when step 9
  # wrote .wslconfig (its flag), the restart below follows, so what doctor said of WSL's memory is left out (the
  # problem under 8 GB, the note under 11 GB, .wslconfig as it was) and the exit status is the other problems'. With
  # no flag (.wslconfig kept, a No, a rerun after an interrupted restart, plain Linux) it is printed as it is (M5-08).
  local after=none summary=0
  if [ -f "$flag" ]; then after=restart; fi
  "$py" -P - "$home/doctor.json" "$after" <<'PY' || summary=$?
import json, sys, traceback
try:   # a bug here is exit 3, never 1: only 0 and 1 are doctor's verdict, and a crash leaves setup's status
    from songcharter import device
    r = json.load(open(sys.argv[1], encoding="utf-8"))
    restart = sys.argv[2] == "restart"
    problems, notes, ok = r.get("problems") or [], r.get("notes") or [], r.get("ok")
    if restart:
        w = r.get("wsl") or None
        unmeasured = {**r, "ram": {**(r.get("ram") or {}), "total_mb": None},
                      "wsl": w and {**w, "memory_matches_config": None}}
        gone = [set(a) - set(b) for a, b in zip(device.findings(r), device.findings(unmeasured))]
        problems = [p for p in problems if p not in gone[0]]
        notes = [n for n in notes if n not in gone[1]]
        ok = not problems
        r = {**r, "problems": problems, "notes": notes,
             "wsl": w and {**w, "wslconfig": {"exists": False}, "memory_matches_config": None}}
    for line in device.summary(r):
        if restart and line.startswith("WSL: ") and line.endswith("; no .wslconfig"):
            line = line.removesuffix("; no .wslconfig") + "; .wslconfig: just written"
        print(line)
    n = len(problems)
    print("doctor: OK" if ok else f"doctor: {n} problem{'s' * (n != 1)}")
    if restart:
        print("WSL's memory is measured again after the restart.")
except Exception:
    traceback.print_exc()
    sys.exit(3)
sys.exit(0 if ok else 1)
PY
  if [ "$after" = restart ] && [ "$summary" -le 1 ]; then code=$summary; fi   # else setup's
  echo
  if [ -n "$before" ] && [ "$before" != "$lane" ]; then echo "lane changed: $before → $lane"; fi
  echo "songcharter $VERSION is installed (lane $lane: $lane_reason)."
  if [ -n "$lane_warning" ]; then echo "warning: $lane_warning"; fi
  if [ $in_wsl -eq 1 ]; then echo "Start it from the Start menu (songcharter), or type songcharter in Ubuntu."
  else echo "Start it by typing songcharter."; fi
  case ":$PATH:" in
    *":$(dirname "$launcher"):"*) ;;
    *) echo "($(dirname "$launcher") is not on PATH in this window yet: open a new window first, or run $launcher.)" ;;
  esac
  if [ -f "$flag" ]; then
    rm -f "$flag"
    echo "WSL restarts now so the new memory setting takes effect. Then start songcharter from the Start menu."
    sleep 5   # time to read it: the shutdown closes this window
    win_cmd /c wsl.exe --shutdown || true
  fi
  trap - ERR
  exit "$code"   # 1 when doctor found problems (listed above; with the restart, those that remain)
}

# run unless sourced (the tests source it for its functions)
if ! (return 0 2>/dev/null); then
  main "$@"
fi
