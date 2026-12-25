# How work is run

How songcharter is built with agents. CLAUDE.md has the commands and the hard rules; this file has the process.
Adopted on 2026-11-03 from Anthropic's guidance on agentic work and from the Overclock project's pipeline (sources
in `docs/PROGRESS.json`), and revised on 2026-11-04 after an advisor's review (`docs/reports/pipeline-review.md`)
and on 2026-11-09 after an advisor's review of every rule.
Each rule's reason is in brackets, so a rule can be dropped once its reason no longer holds.

## Roles

The agent types live in `.claude/agents/`. Each definition pins its effort, its tools, its turn cap and a one-hour
prompt cache, and the harness enforces them. [A reviewer that can edit can quietly fix what it is reviewing.] The
folders a role may write to are the role's own rule, not the harness's.
- **The one-hour cache** (`experimental.cacheTtl`) is for agents that wait on jobs longer than five minutes. [A
  subagent's cache otherwise lasts five minutes, so each wait on a 13-minute suite made its next turn re-send its
  whole context.] Claude Code ignores it while the plan draws on usage credits.
- **The model** is left out of the definitions, since model names stay out of the repository: it is chosen when the
  agent is started, and a model named in the call takes precedence over the file.
- **A role file** loads when `.claude/agents/` existed at the session's start; otherwise start a general agent and
  tell it to follow the file.

| Role | Does | Effort | Model to start it on | Can edit |
|---|---|---|---|---|
| orchestrator (the main session) | writes briefs, merges, keeps PROGRESS | session's | the largest | yes |
| planner | turns a milestone into work orders | xhigh | the most capable, as a fresh agent that reads only the repository | its plan branch only |
| `sc-builder` | builds one order | high, a trial for the next two orders (then kept, or xhigh again) | the largest | its worktree only |
| `sc-reviewer` | reviews a diff, testing the tests | high | the largest | no |
| `sc-skeptic` | tries to refute a major finding | xhigh | the largest | no |
| `sc-inspector` | facts from fresh checkouts | medium | a smaller one | no |
| `sc-measurer` | measurements and lookups | medium | a smaller one | scratch only |
| advisor | a second opinion on a plan, a measurement report and a release with a full review (Gates) | xhigh | a different model from the one that wrote what it reviews | no |

Never set `CLAUDE_CODE_EFFORT_LEVEL`. [It overrides every agent's own effort.]

**What enforces a rule.** In a cloud session with several repositories, Claude Code reads only the plugin keys of each
repository's `.claude/settings.json`: its permission rules and hooks don't apply there (code.claude.com/docs/en/settings,
"Settings in cloud sessions"). So a rule that must hold every time lives in code or in CI: the heavy-job lock in
`tools/heavy.sh` and `eval/golden.py`, the checks in `packaging/ci/`. The settings file's deny list on force pushes is
a backstop for single-repository and local sessions. [If something has to happen every time, Anthropic's guidance
is to enforce it rather than write it down; on 2026-11-04 two builders each ran a golden run at once, against a
written rule, because neither could see the other's.]

## Size the process to the risk

[On 2026-11-03 a full workflow of about 28 agents found 20 issues, 1 of them major. A four-lens re-review of
reviewed, merged work then found 3 real issues, none of them major.]

- **Direct:** merges, doc edits and small fixes.
- **An order** (the normal case): the lifecycle below.
- **The full workflow** (build, review lenses, a skeptic per major finding, fix): big or risky integrations only. It
  is saved as `.claude/workflows/full-review.js`, and runs over a friend release only when its diff touches what
  the release gate names (Gates, step 4).
  It routes findings as an order's review does (step 4 below): the minor ones and the test gaps go to the fixer
  unverified.
- **Usage.** Read the usage meter (`mcp__usage-meter__usage`) before each wave, before starting any builder and before
  a big run, and give a workflow a token budget. Never draw on usage credits: they are the owner's money. Each order
  names the friend-visible change or the decision it buys; a measurement names the smallest effect it can detect.
  [Work that changes nothing he sees and decides nothing spends the usage for nothing.]
  The meter is a mod whose source is `.claude/mods/usage-meter/`: a new session installs it as that folder's README
  says (a mod is not loaded from the repository). [On 2026-11-05 a new session had no way to read the usage until the
  owner relayed the mod from the old one.]

## An order, from brief to merge

1. **The brief** is a work order in `docs/work-orders/`, or a short brief for a small job. It says:
   - the intent: the friend-visible change or the decision it buys;
   - the files it may and may not touch;
   - the spec;
   - what done means: each check with its command, marked CI, dev container or hardware;
   - its branch and worktree;
   - a time budget, after which the builder stops and reports.

   The agent role holds the standing rules, so a brief carries only what is specific to the job. [A check that is
   not written down is judged by "looks done".]
   - A brief that sets a hard rule's limits (an owner's exception) is committed as a work order before the build.
   - When an order starts, add it to PROGRESS's `in_flight`: its branch, worktree, stage and report file. [On
     2026-11-04 two orders were building while `in_flight` was empty, and one of them carried a hard-rule exception
     that only its brief in the session's scratch folder held: a fresh session could not have picked either up.]
2. **`sc-builder`** builds in its own worktree.
   - It reads CLAUDE.md and its brief, plus the files the brief names. This file is the orchestrator's; PROGRESS is
     read only when the brief says so.
   - It runs the affected test files; the full suite runs on CI, which must be green before a merge. [CI runs the
     whole suite on every push, in about 15 minutes, on a machine no other agent shares.]
   - It says which test covers each change; the reviewer breaks them (step 3).
   - It runs the golden charts when the change touches the charting path.
   - It pushes its branch, which runs CI, and writes its full report to a file.
3. **`sc-reviewer`** reviews the diff for correctness only, and tests the tests: it breaks each new check a few ways.
   [A reviewer asked to find problems always finds something; on 2026-11-03, two of three findings that slipped past
   single reviewers were checks whose own tests could be gutted unnoticed.]
4. **Findings:**
   - **A major finding that would change code** goes to `sc-skeptic` first. [On 2026-11-03 a skeptic refuted a
     "major" Windows crash that would have cost a pointless fix.]
   - **A test gap the reviewer proved by breaking the code** goes straight to the fixer: the fix is the test, which
     is never wasted.
   - **Minor findings:** the fixer reproduces each one, fixes the cheap ones, and lists the rest under `deferred` in
     PROGRESS.
   - **The fixer** is the order's builder, resumed with its context.
5. **The inspection** is CI on GitHub, on every push to any branch: a fresh checkout on a clean runner, running the
   full suite and the hooks, reporting pass or fail. Read its log to make sure the order's own hook ran and wasn't
   skipped. Golden charts run locally, by the builder or by `sc-inspector`, when the charting path changed, since CI
   can't run them.
6. **The merge** is `--no-ff`, with a message that says what the order did and how it was checked. Before it, read
   the CI run on the branch's head commit yourself (its conclusion and head SHA), not only the builder's word: it must
   be green. Then:
   - **The report:** copy the builder's report (and the review's, and a skeptic's) into `docs/reports/<order>.md`,
     after scanning it for personal details and lyrics. Replace the machine's paths with placeholders (`<scratchpad>`,
     `$DEV`, `<wt>`), and the stress set's package md5s (or their prefixes) and song titles with `<primary>` / `<alt>`
     and the songs' ids: the package list stays outside the repository. Check for lyrics by counting, never printing,
     the matches of a few distinctive words of the owner's lyrics text. [Reports left in the session's scratch folder
     vanish with the container; DESIGN.md once cited evidence nobody could re-check. On 2026-11-05 a builder's
     report named the packages by md5 prefix.]
   - **The privacy check** before every push to main: `EVAL_DATA=<dev>/eval python -I eval/privacy_check.py`
     (every tracked file; or the report's file before it is committed) finds the stress set's md5s, their prefixes
     and its titles, artists and charters, printing only where; exit 1 stops the push. [v0.2.0's full review found a
     committed plan review naming five packages by 4-digit md5 prefixes, and three docs naming the rock song by
     title and artist, 2026-11-06; the history keeps them.]
   - Update PROGRESS (the order leaves `in_flight`), and append to the later orders anything this one deferred to
     them.
   - Remove the worktree, and delete the order's scratch and `/dev/shm` folders; note `df -h /` in the merge's
     report. [The disk filled twice on 2026-11-03.] Remote branches are deleted by the owner (The owner's limits).

## Measurements and bars

A plan fixes each question's bar before any number is seen, and each order restates its own.
- **One primary measure** per question, one that sees its aim (chords: chord precision; repeats: consistency), named
  before the numbers. Fast runs are two questions, never one F1 [extra notes win an F1 there wherever they land]:
  - *thinness*: `fast_runs.notes.ratio_cand_ref` moving toward 1.0 and not above about 1.05, with `peak_1s` beside it;
  - *placement*: `fast_runs.placement_25ms.f1`, read against `even` (as many notes spread evenly) as its floor and the
    quantized human chart as its ceiling.
- **The metronome beside every F1.** An F1 is reported with score.py's metronome beside it; a gain on a song where ours is
  below it is not called a good chart. The constant offset is reported as its own number, for the player hears it.
- **Cut the noise before widening a margin.** Compare old and new code on the same takes, or average the seeds there are.
- **Adopt** when the 95 % confidence interval of the primary measure's difference is above 0, and the lower end of F1@50's
  difference is above the guard: **-0.005** for a change judged on the same takes, **-0.015** only for a change that must
  redraw the takes (an engine setting, another device). [At the spread of redrawn takes, se 0.0048, -0.005 refuses 82 % of
  changes that cost nothing; -0.015 passes 88 % of them and 18 % of true losses of 0.01; -0.020 would pass 55 % of those,
  so it is not used.]
- **A limit on the sum:** the pooled F1@50 of any part stays within 0.01 of v0.5.0's on the reference set, however many
  changes were let through one by one. [Small accepted losses add up unseen.]
- **Compute a bar's pass rate before the run,** at the effect the bar itself names, from the spread already measured. Under
  about 60 % the run is not made: more songs, less noise or another bar first. [M7-01's HOPO bar would have passed a true
  +0.02 in 3 % of runs.]
- **The worst song** is looked at or listened to, and said in the report; it is not a veto by itself. [One song's drop
  is often its alignment or its human chart; looking finds breakage a number hides.]
- **Each bar states its smallest detectable effect** at the songs it has. [So a null result reads as "could not see
  it", not "no effect".]
- **Neither adopted nor refuted:** the result is recorded as `inconclusive`, with the condition that reopens it, or
  ships as an option for the friend to compare. PROGRESS's `dead_ends` holds refuted ideas only. [`dead_ends` stops
  an idea being tried again, which an underpowered null must not do.]
- **The held-out songs,** six to eight of the owner's picks, are scored only at a friend release, never used to tune
  a rule. This holds from when the owner has picked them; until then the release gate skips their step, and its
  report says so. [The bars' songs have been used to tune rules, so their scores flatter us.]

## Gates

- **A plan, before its build:** the advisor, a different model from the planner's, reviews the work orders. It
  advises; it doesn't direct, and a finding of its that changes an order's scope gets a skeptic like a review's major.
  [A mistake found in an order costs minutes; one found after a build costs hours. On 2026-11-03 it moved the GPU
  test from last to first.]
  - From M5 on, the planner is the most capable model, as a fresh agent that reads only the repository and the
    owner's goals, writes the orders and PROGRESS to a plan branch, and ends; the orchestrator runs the waves.
    [Both of M4's plans needed a full round of the advisor's corrections (11, then 12, all accepted). Planning is the
    cheap phase, and a fresh agent also tests that the repository holds everything a new session needs.]
- **A measurement report, before anything in it is closed** (adopted, refuted or `inconclusive`): the advisor
  reviews it. [A different model does not share the orchestrator's blind spots.]
- **Between friend releases,** main carries internal candidates, gated by CI, the golden charts when the charting
  path changes, and one reviewer per order.
- **A friend release** is cut when the friend has played the last one and sent his feedback, or for a fix he is
  waiting on. The owner approves each. [A release he has not played teaches nothing.] Before the friend gets it:
  0. The version is the release's: `songcharter/__init__.py`, `pyproject.toml` and `uv.lock` say it before the
     gate's runs, so the commit the gate measures is the one that is tagged (`build.sh` refuses another version,
     M5-12). [v0.2.0's candidate still said 0.1.0: its page would have told the friend, after the update, that
     0.2.0 is out, every day.]
  1. CI is green on the release's commit: the full suite passes.
  2. The golden charts show no UNEXPECTED change on the whole reference set: `eval/README.md`'s commands (Golden
     charts), run from the release's checkout with the last friend release checked out at `/dev/shm/golden-old` and
     every variable it names set. Read `report.md`: the pooled F1 per part, and the engines that ran.
     - Each engine for guitar and bass has golden charts of its own, a run and a diff for each. A release up to 0.5.1 has
       only the one from 0.5 (`--engine fretformer2`): against it the new engine's charts are compared with main's.
     - When the release's version number is new, both of the old engine's runs need `--rerun bass` as well: the bass
       engine's key holds songcharter's version (`versions()` in `songcharter/engines/bass.py`), so without it the run stops.
     - `golden diff` exits 1 on WORSE too: a pooled F1@50 or beat F1 down more than 0.002, on a part `--expect` names as well.
       A meant fall is let through with `--accept-drop part:difficulty=size`, by the orchestrator, and the merge's report says
       which and why. A base made before a scorer change is scored again first (`python -m eval.golden rescore OLD`).
     - A change to a measuring tool runs `python eval/scorer/plant_faults.py` and adds its own faults to it.
  3. The held-out songs are scored (Measurements and bars), and their numbers go in the gate's report. Until the
     owner has picked them, the gate skips this step and its report says so.
  4. The full review workflow runs over the integrated release only when its diff from the last friend release
     touches `packaging/`, the install or update path, the library or the state files (`<home>/library/`,
     `<home>/state/`); its confirmed findings are fixed. [Those are the parts whose failure breaks his install or
     loses his charts.]
  5. The test song runs end to end with the gate ok, and someone has looked at its preview.
  6. The advisor reviews the release candidate, only when the full review ran.
  7. The owner approves the release.

  [The Overclock project's per-change checks missed a flashing chorus that only a whole-film check caught.]

## The owner's limits

- No release published without the owner; no force push; no usage credits.
- **Branches:** remote branches are deleted by the owner; a session can't. From when the owner turns on GitHub's
  "automatically delete head branches", with merges through pull requests and a required CI check: every merge goes
  through a pull request, CI must pass before it, and the branch is deleted on merge.
- **His PC:** a session uses it only when he asks. The prepared option, attached when he turns it on: a dedicated eval
  WSL distro, with Windows drive mounting and interop off, holding only the app and the eval set, and returning
  numbers-only results. WSL distros share one VM, so it is weaker isolation than a separate machine.

## Briefs and reports

- **Reports:** an agent writes its full detail to a file and returns about 1–2k tokens, with the file's path.
  [Reports of 5–10k tokens filled the orchestrating session's context and forced a compaction.]
- **Every brief also gives:**
  - the session's paths (Python, scratch);
  - the commit trailer lines the session's instructions name;
  - the disk and memory budget when other agents run at the same time.

## Long runs

- Commit at milestones.
- **Heavy jobs** (the full suite, a golden run, a full install, a real chart) run one at a time, as
  `tools/heavy.sh <command>`; a golden run takes the lock itself. The script waits behind another agent's job, naming
  it, and refuses to start with under 5 GB of disk free. [A golden run's guitar engine was killed for memory while two
  suites ran beside it on this 4-core, 15 GB machine.]
- **Parallel builds** only for orders whose files don't overlap, each in its own worktree, and at most two at once.
  A builder resumed to fix its review's findings counts as one of the two; reviewers, skeptics and measurers don't.
  An order waiting for a slot waits: its review fixes go first when the slot frees.
- **The orchestrator's own commits** (PROGRESS, reports, merges) are made in a worktree of its own, detached at
  `origin/main` and pushed with `git push origin HEAD:main` (through a pull request, from when the owner turns that
  on: The owner's limits), never in the checkout a golden run may be reading.
- **A pushed branch is never rebased**: bring main in by a merge (a rebase needs a force push, which is forbidden). A
  branch already rebased is pushed under a new name, and the owner deletes the stale one.
- **A commit a branch was made from is never amended**, pushed or not: fix it with a new commit. [M5-11's branch
  was made from a local report commit that was then amended for its CI line; main took the old commit back by a
  merge, 2026-11-06.]
- **Stalls:** a stall is 20 minutes with no commit, no new line in the agent's output and no heavy job running. Check
  the job with `cat /dev/shm/songcharter-heavy.lock.who` and `pgrep -a -f 'pytest|eval.golden|songcharter.cli' | cut -c1-80`
  (a process's arguments can hold a stress song's title: never print them whole); a long
  command alone isn't one. [A verifier hung for an hour on 2026-11-03. Twice, a quiet log during a long golden run
  was a false alarm.]
- Resume from the failure instead of starting over. [A message sent while a workflow ran stopped its agents.]
- Check in at least every 55 minutes. [The prompt cache lasts about an hour; a later check-in costs far more.] While
  agents run, schedule the next check-in yourself (a one-shot message to this session about 50 minutes ahead) with
  what to look at: the usage, the lock's holder, the progress logs, what to do when each agent reports. Agents'
  completions wake the session anyway; the check-in catches a stall.
- **A wait on remote work (CI) keeps a tracked local task running** (a `sleep` in the tool's background mode): with
  nothing tracked on the machine, the idle container is reclaimed while CI runs. [2026-11-06, about 10:00 UTC.]
- **Long jobs run as tracked background tasks** (the tool's background mode, or inside an agent), never detached
  (`setsid nohup`) with nothing tracked: a session with no turn running and no tracked task is idle, and a cloud
  container is reclaimed after a few idle minutes, killing every process. A detached job is fine only with a tracked
  waiter beside it (a background loop until the job's log says done). Make each long job resumable (each stage
  kept on disk) and after a restart resume it rather than start over. [On the night of 2026-11-05 the container
  restarted five times in two hours, 5 to 10 minutes after each turn ended, while the stress rebuild ran detached;
  with a tracked waiter beside it, none.]
- **Messages between sessions** may be refused (a cloud session cannot always message another; on 2026-11-05 a reply
  to the earlier session needed a trusted device). Then the owner relays them; don't wait on a reply.
