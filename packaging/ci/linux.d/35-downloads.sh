#!/usr/bin/env bash
# 35-downloads.sh (order 9): what the install downloads, where 30-install's cpu lane and the suite's stand-ins cannot
# see it.
#   1. onnxruntime-node from npm, with the flags the install uses: the package, version and paths songcharter/runtime.py
#      pins for the CUDA provider are the ones its own installer reads (a test that fails here when it is skipped);
#   2. runtime.step_provider for the cu132 lane, for real: NuGet's 212 MB package, its hash, the two libraries out of it
#      and linked into node_modules, the package deleted; then node_modules made again by npm ci, and the libraries
#      linked back with every download forbidden;
#   3. install.sh's download with ubuntu:26.04's own curl, the WSL image's: 10 MB over a line that drops every 3 MB, and
#      a file that is gone.
# The logs go to $CI_ART/35-downloads (none of the libraries). Run by packaging/ci/run-hooks.sh with bash -euo pipefail;
# uses CI_PY, CI_TMP and CI_ART, npm, Docker and the network.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
art="$CI_ART/35-downloads"
home="$CI_TMP/downloads-home"
mkdir -p "$art" "$home/runtime/autochart"

cp eval/tools/autochart/package.json eval/tools/autochart/package-lock.json "$home/runtime/autochart/"
npm_ci() { (cd "$home/runtime/autochart" && npm ci --omit=dev --ignore-scripts --no-audit --no-fund); }
npm_ci
SONGCHARTER_ORT_PACKAGE="$home/runtime/autochart/node_modules/onnxruntime-node" "$CI_PY" -m pytest -q -rs \
  -p no:cacheprovider --basetemp="$CI_TMP/pt-downloads" tests/test_runtime.py -k "pinned_provider" | tee "$art/tests.txt"
if ! grep -q "passed" "$art/tests.txt" || grep -q "skipped" "$art/tests.txt"; then
  echo "35-downloads: the test of onnxruntime-node's own metadata did not run"
  exit 1
fi

provider() {
  "$CI_PY" - "$home" <<'PY'
import sys
from pathlib import Path
from songcharter import runtime
s = runtime.Setup(home=Path(sys.argv[1]), app=Path.cwd(), lane="cu132")
runtime.step_provider(s)
assert runtime.provider_ok(s.provider), "runtime/cuda-provider is not as pinned"
assert runtime.provider_ok(s.autochart / runtime.ORT_BIN), "node_modules has not the libraries"
left = [p.name for p in s.downloads.iterdir()]
assert not left, f"left in the downloads folder: {left}"
PY
}
provider 2>&1 | tee "$art/provider.txt"
grep -q "^fetch .*: done, 211 MB" "$art/provider.txt"
npm_ci
[ ! -e "$home/runtime/autochart/node_modules/onnxruntime-node/bin/napi-v6/linux/x64/libonnxruntime_providers_cuda.so" ]
SONGCHARTER_OFFLINE=1 provider
echo "35-downloads: the CUDA provider came once, and outlived npm ci"
rm -rf "$home"

"$CI_PY" - "$CI_TMP" >"$art/server.txt" 2>&1 <<'PY' &
import hashlib, os, sys, time
sys.path[:0] = ["tests", "."]
from test_runtime import Server
s, data = Server(), os.urandom(10_000_000)
s.files["/file"], s.every["/file"] = data, 3_000_000
with open(os.path.join(sys.argv[1], "downloads-server.part"), "w") as f:
    f.write(f"{s.url} {hashlib.sha256(data).hexdigest()}\n")
os.replace(f.name, f.name.removesuffix(".part"))
time.sleep(900)
PY
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for _ in $(seq 1 240); do
  if [ -f "$CI_TMP/downloads-server" ] || ! kill -0 "$server" 2>/dev/null; then break; fi
  sleep 0.5
done
read -r url sha <"$CI_TMP/downloads-server" || { cat "$art/server.txt"; exit 1; }
docker run --rm --network host -e DEBIAN_FRONTEND=noninteractive -e URL="$url" -e SHA="$sha" \
  -v "$PWD/packaging/linux/install.sh:/install.sh:ro" ubuntu:26.04 bash -euo pipefail -c '
apt-get update -qq && apt-get install -y -qq curl ca-certificates >/dev/null
curl --version | head -n 1
source /install.sh
step=test DOWNLOAD_PAUSE_S=0
download "$URL/file" /tmp/file "$SHA"
echo "$SHA  /tmp/file" | sha256sum -c -
code=0
(download "$URL/gone" /tmp/gone "$SHA") || code=$?
echo "a file that is gone: exit $code"
[ "$code" -eq 2 ]' >"$art/install-sh.txt" 2>&1 || { cat "$art/install-sh.txt"; exit 1; }
grep -v "^ *[0-9]" "$art/install-sh.txt"   # without curl's meter
[ "$(grep -c "going on with it" "$art/install-sh.txt")" -eq 3 ]
grep -q "^songcharter: test failed: .*Look for a newer version at https://" "$art/install-sh.txt"
if grep -q "Run the same command again" "$art/install-sh.txt"; then echo "35-downloads: a file that is gone says to run it again"; exit 1; fi
echo "35-downloads: ok"
