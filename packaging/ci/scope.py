"""python packaging/ci/scope.py: may this run of CI skip its long steps, because only docs changed?

It writes `short=yes` to $GITHUB_OUTPUT when it may, and always says why on stdout. ci.yml then leaves out the suite and
the hooks, and the job still ends green, so "CI is green" keeps meaning that this commit's code passed.

**The rule.** The run is a push to a branch, on its first attempt, and every file that differs between this commit and
the newest commit before it that this workflow passed is a doc (`docs_only`), added or changed. That commit is what the
diff is taken from, not the push's own `before`: a docs push that follows a red or cancelled run of code would
otherwise turn the branch green with nothing tested. Two trees that differ only in docs behave the same, so it does not
matter how the history between them runs.

**In full, always:** a tag, a run started by hand (which is how to test a release commit that took the short path), a
pull request, a re-run, no passed commit within the checkout's history, nothing that differs, and any failure on the way
(git, the network, an answer that is not one). ci.yml also runs in full when this script writes nothing.

**What counts as docs:** docs/, but not docs/guide/ and docs/CHANGES.md, which the release is built from and tests
read, nor the owner's sheet for a candidate, whose figures a test holds against the installer. A file whose only reader
is a person belongs here; packaging/ci/test_ci.py fails when a test, a hook or the release build reads one. Standard
library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Mapping

EVENTS = ("push", "workflow_dispatch")   # whose runs tested the commit itself (a pull request's tests a merge)
TIMEOUT_S = 30
READ = ("docs/CHANGES.md", "docs/work-orders/new-engine-pc-check.md")   # docs that tests read


def docs_only(path: str) -> bool:
    return path.startswith("docs/") and not path.startswith("docs/guide/") and path not in READ


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, encoding="utf-8", check=True, timeout=TIMEOUT_S).stdout


def passed(env: Mapping[str, str]) -> set[str]:
    """The commits of ci.yml's latest passed runs, from GitHub's API."""
    url = f"{env['GITHUB_API_URL']}/repos/{env['GITHUB_REPOSITORY']}/actions/workflows/ci.yml/runs"
    request = urllib.request.Request(f"{url}?status=success&per_page=100", headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {env['GITHUB_TOKEN']}"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as r:
        runs = json.load(r)["workflow_runs"]
    return {x["head_sha"] for x in runs if x["event"] in EVENTS and x["conclusion"] == "success"}


def scope(env: Mapping[str, str], green: Callable[[Mapping[str, str]], set[str]] = passed) -> tuple[bool, str]:
    """(may the long steps be skipped, why)."""
    event, kind, attempt = (env.get(f"GITHUB_{x}", "") for x in ("EVENT_NAME", "REF_TYPE", "RUN_ATTEMPT"))
    if (event, kind, attempt) != ("push", "branch", "1"):
        return False, f"in full: not a branch's push on its first attempt ({event}, {kind}, attempt {attempt})"
    ok = green(env)
    base = next((x for x in git("rev-list", "HEAD").split()[1:] if x in ok), None)
    if base is None:
        return False, "in full: no commit before this one, in the history here, is known to have passed"
    fields = git("diff", "--no-renames", "--name-status", "-z", base, "HEAD").split("\0")[:-1]
    changed = list(zip(fields[::2], fields[1::2], strict=True))
    if not changed:
        return False, f"in full: nothing differs from {base[:7]}, which passed"
    others = [path for how, path in changed if how not in ("A", "M") or not docs_only(path)]
    if others:
        return False, f"in full: {len(others)} files that are not docs differ from {base[:7]}, {others[0]!r} first"
    return True, f"short: only docs differ from {base[:7]}, which passed: {', '.join(p for _, p in changed)}"


def main() -> int:
    try:
        short, why = scope(os.environ)
    except Exception as e:  # noqa: BLE001  when it cannot be worked out, everything runs
        short, why = False, f"in full: what changed could not be worked out ({type(e).__name__}: {e})"
    print(f"::notice title=CI scope::{why}")
    if short:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("short=yes\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
