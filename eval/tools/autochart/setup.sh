#!/usr/bin/env bash
# setup.sh [fretformer2|fretformer3] - install dvar0/autochart's engines beside this script, for headless runs from a
# checkout: both, or the one named. Idempotent: what is there and whole is not fetched again. Does not run autochart code.
#   fretformer3, songcharter's default for guitar and bass: its program in src3/, its models in models3/ (1 GB)
#   fretformer2, the one from 0.5, guitar only: src/ and models/ (0.5 GB)
# GPU, fretformer2 only: run.sh with AC_DEVICE=cuda. onnxruntime-node needs its CUDA provider on Linux, a download of its own
# that can fail alone: this script then says so, with the command that fetches it, and reinstalls nothing. If the engine log
# says "falling back to CPU" with the provider there, try AC_DEVICE=webgpu.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMMIT=b5a41e8e44db84d4c7288c946cf35aa2264dcbf5
WANT="${1:-both}"
case "$WANT" in both|fretformer2|fretformer3) ;; *) echo "usage: setup.sh [fretformer2|fretformer3]" >&2; exit 2 ;; esac

# npm ci empties node_modules first, so it runs only where it must: our copy of the lock in there says that it finished for
# this lock, and the library that both engines load is looked for. The CUDA provider alone is no reason to empty a folder
# that works: onnxruntime-node's own installer ends well without it (the line dropped, or it was told to skip it)
LOCK="$HERE/node_modules/.setup-lock.json"
ORT="$HERE/node_modules/onnxruntime-node/bin/napi-v6/linux/x64"
if ! cmp -s "$HERE/package-lock.json" "$LOCK" || [ ! -s "$ORT/onnxruntime_binding.node" ]; then
  (cd "$HERE" && npm ci --no-audit --no-fund)
  cp "$HERE/package-lock.json" "$LOCK"
fi
if [ ! -s "$ORT/libonnxruntime_providers_cuda.so" ]; then
  echo "note: no CUDA provider, so Fretformer 2 cannot run on CUDA (Fretformer 3 needs none). To fetch it: (cd \"$HERE\" && npm rebuild onnxruntime-node)"
fi

# the default engine first, so that nothing wrong with the older one keeps it away
if [ "$WANT" != fretformer2 ]; then
  # as an install gets it (songcharter/runtime.py): the same commit, the same two lists of sizes and SHA-256s
  # (packaging/autochart/*3-files.sha256), each file or folder moved into place only once it is whole
  (cd "$HERE/../../.." && python3 - "$HERE" <<'PY'
import sys
from pathlib import Path

from songcharter import runtime
from songcharter.errors import SongcharterError

here = Path(sys.argv[1])


class Checkout(runtime.Setup):
    autochart, downloads = here, here / "src_dl"


s = Checkout(home=here, app=Path.cwd(), lane="cpu")
try:
    runtime._get_engine3(s)
except (SongcharterError, OSError) as e:
    sys.exit(f"setup.sh: Fretformer 3 is not whole: {e}\nRun setup.sh again: it fetches only what is missing.")
print("ok: Fretformer 3, every file as pinned")
PY
  )
fi

if [ "$WANT" != fretformer3 ]; then
  # through src.part: a clone that is killed leaves a .git without the commit, and src/ is there only once it is whole.
  # A src/ without the commit is such a leftover of an earlier setup.sh, or an older pin's: it is made again
  if ! git --git-dir="$HERE/src/.git" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
    rm -rf "$HERE/src.part"
    git clone https://github.com/dvar0/autochart "$HERE/src.part"
    git -C "$HERE/src.part" checkout -q "$COMMIT"
    rm -rf "$HERE/src"
    mv "$HERE/src.part" "$HERE/src"
  fi
  git -C "$HERE/src" checkout -q "$COMMIT"
  "$HERE/fetch_models.sh"
fi
echo "setup ok"
