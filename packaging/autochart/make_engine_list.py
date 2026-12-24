"""Write (or check) the lists of autochart's files songcharter pins: the engine at two commits, and the new models.

    python packaging/autochart/make_engine_list.py <autochart checkout>            # writes that commit's lists
    python packaging/autochart/make_engine_list.py <autochart checkout> --check    # exit 1 if a list differs

The checkout's HEAD says which: at b5a41e8 (Fretformer 2, songcharter's engine) engine-files.sha256; at ced7d2a
(Fretformer 3, the new engine beside it) engine3-files.sha256 and models3-files.sha256.

Every PC fetches autochart (AGPL) from its own repository as GitHub's archive of the pinned commit; songcharter never
ships it. GitHub does not promise that an archive's bytes stay the same, so its files are checked one by one against
this list instead: `<sha256>  <size>  <path>` per tracked file, from the commit's blobs (`git ls-files -s`, `git
cat-file`), sorted by path. Neither commit has export-ignore, LFS or symlink entries, so its archive holds exactly
these files with these bytes. The first-launch setup (songcharter.runtime) and the WebGPU spike
(packaging/spike/spike-webgpu.ps1) read it.

models3-files.sha256 is the same for the new engine's models: the files its own catalogue (engine/catalog.json) gives
for guitar and bass and the components they need, by their paths in the models folder, with the licence texts the
engine brings (licenses/). The parts guitar and bass do not need are left out. The beat finder's two files for a
graphics card (82 MB) are not, though songcharter runs this engine on the processor only: the engine takes a beat finder
for missing when they are not on the disk (bin/autochart-engine.cjs asks for each graph's file without a device). A
comment line names each repository and revision, which songcharter/runtime.py's MODELS3_URLS must be
(tests/test_engine3_install.py).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

COMMIT = "b5a41e8e44db84d4c7288c946cf35aa2264dcbf5"   # engines/autochart.py's install (eval/tools/autochart/setup.sh)
COMMIT3 = "ced7d2aa2e259afe7066792d9693fb4859a5e28e"  # engines/fretformer3.py's
LIST = Path(__file__).with_name("engine-files.sha256")
LIST3 = Path(__file__).with_name("engine3-files.sha256")
MODELS3 = Path(__file__).with_name("models3-files.sha256")
PARTS3 = ("f3-guitar-1", "f3-bass-1")   # the catalogue's components songcharter uses; what they require comes with them


def git(checkout: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(checkout), *args], check=True, capture_output=True).stdout


def entries(checkout: Path) -> list[str]:
    """The list's lines for the checkout's commit, read from its object store."""
    lines = []
    for row in git(checkout, "ls-files", "-s", "-z").split(b"\0"):
        if not row:
            continue
        meta, path = row.split(b"\t", 1)
        mode, blob, _stage = meta.decode().split()
        if mode not in ("100644", "100755"):
            raise SystemExit(f"{path.decode()} has mode {mode}: the archive would not hold it as a plain file")
        data = git(checkout, "cat-file", "blob", blob)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {len(data)}  {path.decode('utf-8')}")
    return sorted(lines, key=lambda line: line.split("  ", 2)[2])


def models(catalog: dict) -> tuple[dict[str, list[str]], list[str]]:
    """({"hub@revision": the folders it holds}, the list's lines) for PARTS3 from engine/catalog.json."""
    components, wanted = {c["id"]: c for c in catalog["components"]}, []
    for part in PARTS3:
        wanted += [c for c in (*components[part].get("requires", []), part) if c not in wanted]
    repos, files = {}, {}
    for name in wanted:
        repo = catalog["repos"][components[name]["repo"]]
        repos.setdefault(f"{repo['hub']}@{repo['revision']}", []).append(name)
        for f in components[name]["files"]:
            licence = f["source"] == "bundled-license"
            if f["path"].split("/")[0] != ("licenses" if licence else name) or f.get("remotePath", f["path"]) != f["path"]:
                raise SystemExit(f"{name}: {f['path']} is not where songcharter/runtime.py looks for it")
            files[f["path"]] = f"{f['sha256']}  {f['size']}  {f['path']}"
    return repos, [files[path] for path in sorted(files)]


def render(commit: str, lines: list[str]) -> str:
    return (f"# autochart {commit}: <sha256>  <size>  <path> of every file in its archive "
            f"(packaging/autochart/make_engine_list.py)\n" + "\n".join(lines) + "\n")


def render_models(repos: dict[str, list[str]], lines: list[str]) -> str:
    return (f"# autochart {COMMIT3}'s catalogue: <sha256>  <size>  <path> of the models for guitar and bass "
            f"(packaging/autochart/make_engine_list.py)\n"
            + "".join(f"# {repo}: {' '.join(names)}\n" for repo, names in repos.items()) + "\n".join(lines) + "\n")


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    checkout = Path(argv[0])
    head = git(checkout, "rev-parse", "HEAD").decode().strip()
    if head == COMMIT:
        texts = {LIST: render(COMMIT, entries(checkout))}
    elif head == COMMIT3:
        catalog = json.loads(git(checkout, "cat-file", "blob", "HEAD:engine/catalog.json"))
        texts = {LIST3: render(COMMIT3, entries(checkout)), MODELS3: render_models(*models(catalog))}
    else:
        raise SystemExit(f"{checkout} is at {head}, not a pinned commit ({COMMIT} or {COMMIT3})")
    same = True
    for path, text in texts.items():
        if "--check" in argv[1:]:
            matches = path.is_file() and path.read_text(encoding="utf-8") == text
            same &= matches
            print(f"{path}: {'matches' if matches else 'DIFFERS from'} the checkout")
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"{path}: {sum(not line.startswith('#') for line in text.splitlines())} files")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
