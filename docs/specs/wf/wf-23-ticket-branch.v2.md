---
type: Spec
spec_format: 1
id: WF-23
version: 2
---

# Start a ticket on its own branch and worktree, named after its ID

Changed from version 1: the Impact list keeps `factory/tests/test_ticket.py` for `--allow-default-branch` too,
which the test of AC9 must mention; and chunk titles no longer start with the ID, which the factory adds to the
commit subject itself. The build of version 1 parked in chunk 2 on the first
(`docs/builds/wf-23-v1-20261222T163644817348Z.md`).

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
To build a ticket, the developer has to choose and type a branch (`factory build WF-23 --branch wf-23`), and
the factory then switches the developer's own checkout to that branch. While a build runs, or while it is
parked with uncommitted work, that checkout cannot be used for anything else, and two tickets cannot be built
side by side. After a stopped build the developer also has to tell the factory what the uncommitted files are
(`--resume`), and on the default branch add `--allow-default-branch`. Until the build the spec is an uncommitted
file in the developer's checkout, so nobody else can read or comment on a draft. The branch follows from the
ticket ID, so none of this should be the developer's concern. This is step 1 of WF-22 in `ROADMAP.md`: the
ticket's branch and worktree follow from its ID, in one repo.

## Context
How it works today:
- `cmd_build` in `factory/cli.py` takes `--branch`: if the branch exists it runs `git switch` in the repo, else
  `git switch -c` after the plan is read. Every command works in `repo_root(os.getcwd())`.
- `approve` in `factory/approval.py` compares the spec with the repo, runs its checks, asks, and writes
  `<spec without .md>.approval.json` beside the spec, uncommitted. On an approved, unchanged text it prints
  "is already approved and unchanged".
- `_preflight` in `factory/steps.py` refuses the default branch unless `--allow-default-branch` is given.
  `_settle_tree` commits the design output (spec, approval, assets, ledger, reports, see `is_design_output` in
  `factory/progress.py`) as "<ID> Add design doc" when it is all that is uncommitted, and otherwise refuses,
  unless `--resume` says that the uncommitted files are work on the next chunk. With `--resume`, preflight skips
  the baseline run of the checks and checks the uncommitted work first. `_walk` in `factory/engine.py` reads
  `run.resume` before the step loop, so before preflight runs.
- `Run` in `factory/engine.py` keeps run state under `<root>/.factory/runs/` (ignored by its own `.gitignore`),
  with a `lock` file while a build runs.
- `factory status` (`factory/status.py`) prints where a ticket stands and the ways on after a stopped build.
  `_header` prints a `Branch:` line. `_build`, `_first_build` and `ways_on` write the commands, with `--resume`,
  `--branch` and `--allow-default-branch` where needed. `_started` tells whether a build of this version got
  past preflight. `split_changes` splits the uncommitted files into work and design output. `_newer_elsewhere`
  looks at every branch for a higher version or a newer build of the ticket.
- `changed_files` in `factory/common.py` uses `phiwer/scripts/run-guardrails.py`, which drops paths under
  `.claude/workflow/` and `.claude/worktrees/`, so the skills' context files never count as changes.
- WF-18: a new version after a build is built on a branch `<id>-v<n>` without the earlier version's chunks.
  `progress.advice` prints the git commands that create it (`git switch -c <id>-v<n> <start>` and more), and
  `status._unwritten_version` recognises such a branch before its spec is written.
- The skills (`phiwer/skills/`) are run in Claude Code. `/wf-design` (`wf-design/SKILL.md`) writes the spec,
  uncommitted, in the checkout the session runs in; when `worktreesEnabled` is set in
  `.claude/workflow/project-config.json` it first enters a Claude Code worktree (`.claude/worktrees/<id>` on
  branch `worktree-<id>`, with `EnterWorktree`). It finds the main checkout as `GIT_MAIN_ROOT` with
  `git worktree list | head -1 | awk '{print $1}'`, which breaks on a path with a space, and writes the context
  file `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json`. Its Step 8 prints `factory approve` and
  `factory build --branch`. `wf-design/references/stopped-build.md` runs the git commands that `status` prints
  and keeps the tree "as `--resume` needs it". `/wf-close` (`wf-close/SKILL.md`) runs on the build's branch,
  writes token rows with `--ledger-dir "{specDir}/token-ledger"`, deletes the context file, and prints
  `git worktree remove` when a worktree was recorded. `/wf-clear-context` looks for context files in
  `{GIT_MAIN_ROOT}/.claude/worktrees/*/`. `/wf-init` (`wf-init/SKILL.md`) asks whether to enable worktrees.
  `project-config.json` is git-ignored in the projects that use it, so a new worktree does not have it. The
  skills require factory 0.4.0 or later.
- The factory tests (`factory/tests/`) make a repo in `<tmp>/repo` on branch `main`, approve a spec there with
  `factory approve DEMO-1 --yes`, commit it, and build with `--branch work`.
- The project's own checks, in `.factory/guardrails.json`, are `script-tests` and `factory-tests`; the criteria
  below use them by name.

Discovery this comes from: `docs/discovery/software-factory/2026-12-14-discovery.md` for the factory; the
decisions are in WF-22 in `ROADMAP.md` (2026-12-22).

Earlier specs this builds on, with what each still says that matters here:
- WF-14 (`docs/specs/wf/wf-14-immutable-spec.md`): an approved spec is never edited; approval in a file beside
  it. Still holds.
- WF-18 (`docs/specs/wf/wf-18-way-back.v1.md`): the ways on after a stopped build, and the `<id>-v<n>` branch of
  a new version. Changed by this: the ways on need no `--resume`, and the git commands run in the ticket's
  home. The branch naming still holds.

## Plan
A ticket's work happens on its own branch, in its own worktree, from the first draft to the close:

```
~/src/claude-workflow/                     the developer's checkout, never switched by the factory
~/src/claude-workflow.worktrees/wf-23/     the ticket's worktree, on branch wf-23 (later wf-23-v2, ...)
```

The developer's flow:

```
factory start WF-23            creates the branch and worktree, prints the path
cd <path>; claude              /wf-design WF-23: drafts are committed on the branch
factory approve WF-23          approves and commits the approval
factory build WF-23            builds there, no options
/wf-close WF-23                closes there; after the merge, remove the worktree and branch
```

**The ticket's branches.** The branch of version 1 is `<ID in lower case>`; a later version n has
`<ID in lower case>-v<n>` (WF-18), with n of 2 or more written without leading zeros. Any other name, such as
`<id>-v1`, `<id>-v0` or `<id>-v02`, is not one of the ticket's branches. They are the same on every machine.

**The ticket's home** is the checkout the factory works in for the ticket. It is found from
`git worktree list --porcelain -z`, which lists every checkout of the repo (the main checkout first) with the
branch it has:
1. The checkout that has one of the ticket's branches checked out. That may be the main checkout, for example
   in CI after `git checkout wf-23`: the factory then works there. If more than one checkout has one of the
   ticket's branches, the command refuses and names them.
2. Else the default path, if git lists it as a worktree (it may be on a detached HEAD, for example in the middle
   of a rebase).
3. Else the ticket has no home.

The default path is `<parent of the main checkout>/<name of the main checkout>.worktrees/<ID in lower case>`.
The main checkout is the first entry of `git worktree list`, also when the command runs in another worktree.
The default path is used to create a worktree and in rule 2 only. Paths are `os.path.realpath` of what git prints (on Windows
git prints `C:/...`) and are compared after `os.path.normcase`. No file records the home: every command derives
it. A worktree that git lists as `prunable` (its folder was deleted by hand) does not count; only
`factory start` runs `git worktree prune`, so the other commands change nothing until they act. A worktree moved
with `git worktree move` is still found by rule 1.

**`factory start <ID>`** (new). It takes an ID only, checked with `contract.SPEC_ID`.
- If the ticket has a home: creates nothing, prints the home.
- Else it runs `git worktree prune` and creates a worktree at the default path:
  - on the ticket's highest version branch, among the local branches and the branches of the remote named
    `origin` (`refs/remotes/origin/*`, without `origin/HEAD`); no other remote is looked at. Versions are
    compared as numbers, `<id>` being version 1. When the local branch of that name exists, it is used as it
    is, even if it is behind or has diverged from `origin`'s. A branch only on `origin` gets a local branch of
    the same name that tracks it (`git worktree add --track -b <branch> <path> origin/<branch>`). It does not
    fetch.
  - else on a new branch `<id>` at the HEAD of the checkout it was started in (also a detached HEAD), like
    `git switch -c`.
- Before it creates a worktree it refuses if `.factory/config.json` or `.factory/guardrails.json` has
  uncommitted changes in the checkout it was started in, tracked or untracked
  (`git status --porcelain -- <both files>` prints anything; the worktree would not have them), and if the
  default path exists but is not a worktree of this repo. A failing `git worktree prune` or
  `git worktree add` is an error: `start` exits 2 with git's message.
- Its standard output is the home's absolute path and nothing else, so `cd "$(factory start WF-23)"` works. What
  it did goes to standard error, one line: created on a new branch at `<short commit>`, created on the existing
  branch, created from `origin/<branch>`, or already started.

**Where a command works.** `check`, `approve`, `build`, `status` and `close` turn their argument into a ticket
ID. A path to a spec is used only for its ID: the first group of `contract.FILE_NAME` on its file name, in
upper case (`wf-23-ticket-branch.v1.md` gives `WF-23`); the command then finds the spec by that ID in the home,
as it does for an ID. An ID is upper-cased as `contract.find` does; branches and paths use it in lower case. If the ticket has a home, the command works there, wherever it was started. Otherwise it
works in the checkout it was started in (`repo_root(os.getcwd())`), as today. Only `approve` and `build` also
need the home to be on one of the ticket's branches (`ticket.require_branch`): without a home they exit 2 and
print `factory start <ID>`; on a detached HEAD or another branch they exit 2 and name the branch. `check`,
`status` and `close` work in a home on any branch, for example a default-path worktree in the middle of a
rebase.

**Drafts are commits.** `/wf-design` runs in a Claude Code session in the ticket's home. Before every hand-over,
and before it suggests a fresh session, it commits the ticket's changed design output (the spec, its assets,
the ledger file) with only those paths, as `<ID> Draft version <n>`; when `git status --porcelain` shows none of
them changed, there is no commit. It never pushes. The developer pushes the
branch to share a draft.

**Approve commits the approval.** `factory approve WF-23` works in the home. First, also for a text that is
approved already, it checks that git can commit there (`git var GIT_COMMITTER_IDENT` exits 0), else it exits 2 and says that
`user.name` and `user.email` are missing. Then it compares, runs the checks and asks, as today. On yes it writes
the approval and commits the ticket's uncommitted design output in one commit `<ID> Approve version <n>: <title>`.
The files are those of `changed_files(home)` (from `factory/common.py`; it includes untracked files) for which
`progress.is_design_output` holds, as `status.split_changes` finds them. `<title>` is the spec's `title` as
`contract` parses it (the `# ` heading; the parser already refuses a spec without one). The commit uses
`commit_paths` from
`factory/common.py` (only those paths, the user's git identity and hooks). A text that is approved and unchanged
already (`approval._compare` finds today) asks nothing and runs no checks, and commits any uncommitted design
output in the same way, for example the approval file of an approve that was killed before its commit. With
nothing to commit there is no commit. On no, an error or an interrupt before the approval is written, nothing is
written.

**A new version.** WF-18 is unchanged inside the home: after a stopped build, the developer or `/wf-design` runs
the git commands of `progress.advice` in the home. They switch it to `<id>-v<n>` and bring over the records.
Rule 1 then finds the home by the new branch. Version n is written there, and `factory approve WF-23` approves
and commits it.

**Build works in the home.** `factory build WF-23` takes no `--branch`, `--resume` or `--allow-default-branch`;
argparse rejects them. It runs in the home, on the ticket's branch that is checked out there, and never switches
a branch. Preflight's refusal of the default branch is replaced by the rule above (the home must be on one of
the ticket's branches), whose message names no option. The developer's checkout is never switched.

**Resume is worked out.** Preflight sets `run.resume` and then goes on as `--resume` did (no baseline run; the
uncommitted work is checked first) when all of these hold:
- a build of this version got past preflight here: `status._started(root, spec, finished, reports)`, with the
  reports that `status.describe` passes (`close.reports` of `reportDir` plus `status._kept_reports`);
- there is an open chunk (`status.open_chunk`);
- there is uncommitted work: the first list of `status.split_changes(root, spec, config, chunk)`;
- the open chunk lists every file of it, matched with `guardrails.glob_match` as `split_changes` does.
Preflight gets the reports from `run.config["reportDir"]` and `run.spec`, and calls the helpers in `status`,
which `steps.py` already imports. Uncommitted design output that the chunk does not list is handled as
`_settle_tree` handles it today with `--resume`. Otherwise uncommitted work is refused as today, with a message that lists the files, points to
`factory status WF-23` and names no option. `_walk` reads `run.resume` after preflight, not before. This is
safe because the home belongs to the ticket: the developer's other edits happen in their own checkout.

**Status follows.** `factory status` prints a `Home: <path>` line in its header (`status._header`), right after
the `Branch:` line, whenever the ticket has a home, also when that is the checkout it runs in. Every factory
command it prints is `factory build WF-23` without options; `ways_on`'s two commands (`build` and `resume`)
become one. When the ticket has no home, every printed build command is a single line
`factory start WF-23 && factory build WF-23`. When it runs outside the home, the ways on (the text of
`ways_on`, printed once) start with one line `In <path>:`, since their git commands run there.

**Skills.** `worktreesEnabled` and `EnterWorktree` go. Each skill finds:
- `ROOT`: the session's repo root, `git rev-parse --show-toplevel`.
- `GIT_MAIN_ROOT`: the main checkout, the parent of `git rev-parse --path-format=absolute --git-common-dir`.
  It is used only to read `.claude/workflow/project-config.json`, which a worktree lacks.

The context file is `{ROOT}/.claude/workflow/{TICKET}-context.json`, and the spec, ledger and reports are read
and written under `ROOT`.
- `/wf-design`, for medium and large, once the tier is confirmed, and at once on resume: runs
  `factory start {TICKET}`, and compares its output with `ROOT` (both through `cd <dir> && pwd -P`). If they
  differ, it writes the context file in the home (`{home}/.claude/workflow/{TICKET}-context.json`, with the
  tier), tells the user to run `cd <home>` and start Claude Code there with `/wf-design {TICKET}`, and stops.
  The new session resumes from the context file. It commits drafts as above. Its hand-over is
  `factory approve {TICKET}`, then `factory build {TICKET}`, in the home.
- `stopped-build.md` runs `status`'s git commands in `ROOT`, with no `--resume`.
- `/wf-close` runs `factory start {TICKET}` and stops in the same way when its output is not `ROOT`. It passes
  `--ledger-dir "{ROOT}/{specDir}/token-ledger"` (`specDir` is relative to the repo root), deletes the context file in `ROOT` only, and prints the
  clean-up for after the merge: `git worktree remove <home>` when the home is not the main checkout,
  `git branch -d <the branch checked out>`, and `git branch -D <branch>` for each earlier version branch of the
  ticket (`git branch --list '<id>' '<id>-v*'`), which is not merged.
- `/wf-clear-context` looks for context files in `ROOT` only.
- `/wf-init` no longer asks about worktrees, and in upgrade mode offers to remove `worktreesEnabled`.
- All of them require factory 0.5.0.

## Assumptions
- A1 [verified: `factory/workers.py`]: a Claude builder reads only committed settings
  (`--setting-sources project`), so a fresh worktree lacks nothing that the builder reads.
- A2 [verified: a scratch repo with git 2.56, 2026-12-22]: `git worktree remove` succeeds when the worktree has
  only ignored files (such as `.factory/runs/`) and refuses untracked or changed files; git refuses to check out
  a branch that another worktree has checked out.
- A3 [verified: `factory/engine.py`]: run state and the lock are under the root that `Run` is given, so each
  worktree has its own, and two tickets can build side by side.
- A4 [verified: `factory/progress.py`]: the commands of `progress.advice` are git commands relative to the tree
  they run in; run in the ticket's worktree they create `<id>-v<n>` there.
- A5 [accepted]: no project's checks need files that git ignores; this repo ignores only `__pycache__/`, and
  delta-report only `target/`, which its build makes. If wrong: a check fails in the worktree, and copying such
  files is a later ticket (WF-24).
- A6 [accepted]: a Claude Code session in the worktree can read `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`,
  after one permission prompt at most. If wrong: the skill tells the user to add the main checkout with
  `/add-dir`.
- A7 [verified: `factory/against_repo.py`]: the Impact search does not look in `specDir` or `reportDir`, so old
  specs and build reports may keep the removed names.
- A8 [verified: `phiwer/scripts/run-guardrails.py`]: a context file under
  `.claude/workflow/` in the worktree is not a change to the factory, so it never makes approve or build refuse.
  `/wf-close` deletes it, so `git worktree remove` is not refused after the merge.
- A9 [verified: `phiwer/scripts/record-token-usage.py`]: the token script finds a
  session's transcript by its ID under every project folder, so a session in the worktree is recorded as one in
  the main checkout is.

## Decisions
- D1: the worktree is a sibling folder `<checkout>.worktrees/<id>` over `.factory/worktrees/<id>` and over a
  folder per user, because tools that do not read `.gitignore` (IDEs, test discovery) would see a second copy
  of the code inside the repo, and a folder per user is hard to find by hand.
- D2: a new command `factory start` creates the branch and worktree before the design, over approve or build
  creating them, because a draft must be a commit on the ticket's branch for colleagues to read and comment on
  it (WF-22), and nothing then has to be copied or moved between checkouts.
- D3: a new version keeps WF-18's `<id>-v<n>` branch, checked out in the ticket's one worktree, over settling
  "one branch and one pull request per ticket" now, which WF-22 leaves open.
- D4: `worktreesEnabled` and `EnterWorktree` are retired over kept, because the factory's worktree would
  clash with Claude Code's (`worktree-<id>` branch, `.claude/worktrees/`).
- D5: resume is worked out from the tree over the `--resume` flag, because in a home that only the ticket
  uses, uncommitted files that the open chunk lists are that chunk's work or the developer's fix of it.
- D6: `--branch`, `--resume` and `--allow-default-branch` are removed without a fallback, over accepting them
  for a while, because the workflow has no other users to migrate.
- D7: the ticket's home is found by its branch, with the default path only as a fall-back, over finding it by
  path alone and over recording it in a file. The branch follows from the ID on every machine, so a CI job that
  checks the branch out needs no worktree, a moved worktree is still found, and no state can go stale. Where
  new worktrees go (other than the sibling folder) is left to a later ticket.
- D8: factory 0.5.0 and plugin 3.3.0; the skills require factory 0.5.0, because they print commands without
  the removed options and use `factory start`.
- D9: the design session runs in the ticket's home, over a session in the main checkout that writes into the
  sibling folder, because Claude Code reads `CLAUDE.md` and asks for permission by the folder it was started in,
  and relative paths in the skills would land in the wrong checkout.
- D10: `/wf-design` commits drafts and never pushes, over pushing and offering a draft pull request, because
  pushing is the developer's choice and the push and the pull request are WF-22 step 2's `factory design`.
- D11: `start` uses a branch that exists only on `origin` and does not fetch, over fetching first and over
  ignoring remote branches. A colleague's branch is picked up after their own `git fetch`; a command that needs
  no network stays deterministic. If they forgot to fetch, the later push is refused as not a fast-forward, and
  nothing is lost.
- D12: a new branch starts at the HEAD of the checkout `start` runs in, over always the default branch, because
  that is what `git switch -c` does and the developer can see it; `start` prints the commit.
- D13: `approve` and `build` need the home to be on one of the ticket's branches, over refusing only the default
  branch, because a commit or a build on any other branch is never what the ticket wants.

## Interfaces
- `factory/ticket.py`, new:
  - `version_of(branch, spec_id)`: 1 for `<id>`, n for `<id>-v<n>` (lower case), `None` for any other name.
  - `checkouts(root)`: the entries of `git worktree list --porcelain -z`: path (realpath), branch name or `None`
    when detached, and whether it is `prunable`.
  - `default_path(root, spec_id)`: the absolute default path, from the main checkout of `root`'s repo.
  - `find(root, spec_id)`: the ticket's home by the three rules of the Plan, or `None`. Raises `FactoryError`
    when more than one checkout has one of its branches, or when the default path exists but is not a worktree
    of this repo and rule 1 found nothing. Changes nothing.
  - `home(root, target)`: the folder a command for `target` (ID or spec path) works in: `find(...)` or `root`.
  - `require_branch(path, spec_id)`: raises `FactoryError` unless the checkout at `path` is on one of the
    ticket's branches; the message names the branch, or says that HEAD is detached.
  - `start(root, spec_id, log)`: as in the Plan; returns the home's path; `log` writes to standard error.
- `factory start <ID>` in `factory/cli.py`: exit 0 with the path on standard output, 2 on a refusal.
- Reuse `contract.SPEC_ID`, `contract.FILE_NAME`, `git`, `commit_paths` and `changed_files` from
  `factory/common.py`, `progress.is_design_output`, `status._started` and `status.split_changes`.
- `Run(root, spec, flow, config, overrides=None, log=print)`: no `allow_default_branch` or `resume`
  arguments; `run.resume` is set by preflight and still written to `run.json`.
- The approval commit subject: `<ID> Approve version <n>: <title>`. The draft commit subject (skill):
  `<ID> Draft version <n>`.
- No new key in `.factory/config.json`.

## Edge cases
- default: any other refusal has a message that names the path or branch, changes nothing and exits 2.
- The default path exists but is not a worktree of this repo: `start` refuses.
- `start` for a ticket whose branch is checked out in the main checkout: it prints the main checkout, creates
  nothing.
- `start` when local `wf-23` and `wf-23-v2` exist and neither is checked out: the worktree is on `wf-23-v2`.
- `start` when only `origin/wf-23` exists: local `wf-23` tracking it, and the worktree on it.
- `start` with uncommitted changes to `.factory/config.json` or `.factory/guardrails.json` in the checkout it
  runs in, when it would create a worktree: refuses and names the file.
- `start` on a detached HEAD: the new branch starts at that commit.
- `approve` or `build` without a home: exits 2 and prints `factory start <ID>`. `status`, `check` and `close`
  work in the checkout they were started in, as today.
- `approve` when git has no identity: exits 2 before running any check.
- `approve` was killed after writing the approval and before the commit: the next `approve` finds the text
  approved and unchanged and commits the approval without asking.
- A worktree deleted by hand (`prunable`): it does not count; `start` prunes it and creates a new one on the
  existing branch.
- Paths with spaces, and Windows paths: every path goes through `os.path`; git gets them as separate arguments;
  `-z` output is split on NUL.

## Impact
- removed `--allow-default-branch`
  - keep `ROADMAP.md`: history of the decision.
  - keep `factory/tests/test_ticket.py`: tests that argparse rejects it.
- removed `allow_default_branch`
- removed `worktreesEnabled`
  - keep `ROADMAP.md`: history of the decision.
- removed `--resume`
  - keep `ROADMAP.md`: history of the decision.
  - keep `docs/prompts/wf-18-design.md`: a record of an earlier design session.
  - keep `factory/tests/test_ticket.py`: tests that argparse rejects it.
- removed `--branch`
  - keep `ROADMAP.md`: history of the decision.
  - keep `docs/prompts/wf-18-design.md`: a record of an earlier design session.
  - keep `factory/tests/test_ticket.py`: tests that argparse rejects it.
- removed `EnterWorktree`
  - keep `phiwer/scripts/record-token-usage.py`: its stray-context recovery explains a case from the past and
    still applies to a worktree that holds a context file.
- changed `GIT_MAIN_ROOT` in `phiwer/skills/**`
  - keep `phiwer/skills/wf-discover/SKILL.md`: discovery is not tied to a ticket's branch.

## Out of scope
- Where new worktrees go other than the sibling folder: an environment variable or config key, for CI or
  another disk. A later ticket.
- Testing a ticket's work from the developer's IDE (WF-24).
- `factory design`, `factory discover`, shipping the skills with the factory, pushing drafts and pull requests
  (WF-22 step 2).
- Removing the worktree or the branch after the merge: `/wf-close` prints the commands.
- Copying ignored files into the worktree.
- One branch for every version of a ticket.
- `/wf-discover`, and the small tier of `/wf-design`, which works in the session's checkout as today.
- The eval cases in `factory/evals/`.
- Updating `ROADMAP.md`.

## Stop if
- A chunk needs to change the order or kinds of steps in the built-in workflow.
- The installed git cannot run `git worktree add --track`, `remove`, `prune` or `list --porcelain -z` as used
  here on one of the CI systems.
- Making resume implicit needs more than the facts listed in the Plan (started, an open chunk, uncommitted
  work, all of it listed by the open chunk).

## Checks
- start-worktree: `python3 -m unittest factory.tests.test_ticket.StartTest`
- approve-commit: `python3 -m unittest factory.tests.test_ticket.ApproveTest`
- build-worktree: `python3 -m unittest factory.tests.test_ticket.BuildTest`
- status-worktree: `python3 -m unittest factory.tests.test_ticket.StatusTest`
- find-home: `python3 -m unittest factory.tests.test_ticket.FindTest`
- old-names-gone: `sh -c "! git grep -n -w -F -e worktreesEnabled -e EnterWorktree -e --allow-default-branch -e --resume -e --branch -e allow_default_branch -- factory phiwer/skills README.md ':!factory/tests/test_ticket.py'"`

## Acceptance criteria
- AC1 [new: start-worktree]: When `factory start DEMO-1` runs in a repo without a branch `demo-1`, the factory
  shall create `<repo>.worktrees/demo-1` on a new branch `demo-1` at that repo's HEAD, print only that path on
  standard output, exit 0, and leave the repo on its own branch with its files unchanged.
- AC2 [new: start-worktree]: When `factory start DEMO-1` runs again, from the repo or from the worktree, it
  shall print the same path and create nothing.
- AC3 [new: start-worktree]: When local `demo-1` and `demo-1-v2` exist and neither is checked out, the worktree
  shall be on `demo-1-v2`; when only `origin/demo-1` exists, on a new local `demo-1` that tracks it.
- AC4 [new: start-worktree]: When the default path exists but is not a worktree, or `.factory/config.json` has
  uncommitted changes, `start` shall exit 2, name the folder or file, and create nothing.
- AC5 [new: approve-commit]: When `factory approve DEMO-1 --yes` runs from the main checkout with the spec in
  the worktree, it shall commit the spec and its approval there in one commit
  `DEMO-1 Approve version 1: <title>`, and leave the main checkout unchanged.
- AC6 [new: approve-commit]: When the approval file exists, matches the text and is not committed, approve shall
  commit it without asking and without running checks.
- AC7 [new: approve-commit]: `factory approve DEMO-1` without a home shall exit 2 and print
  `factory start DEMO-1`; with git lacking an identity it shall exit 2 before running a check.
- AC8 [new: build-worktree]: When `factory build DEMO-1` runs from the main checkout after approve, it shall
  build in the worktree, with no option, and the main checkout's branch and files shall not change.
- AC9 [new: build-worktree]: `factory build DEMO-1` with `--branch x`, `--resume` or `--allow-default-branch`
  shall exit 2 with argparse's error.
- AC10 [new: build-worktree]: When a build parked a chunk and left its work uncommitted, running
  `factory build DEMO-1` again shall check that work first, as `--resume` did; when an uncommitted file is not
  listed by the open chunk, it shall exit 2, list the file and name `factory status DEMO-1`.
- AC11 [new: build-worktree]: `factory build DEMO-1` without a home shall exit 2 and print
  `factory start DEMO-1`; with the home on another branch it shall exit 2 and name that branch.
- AC12 [new: status-worktree]: `factory status DEMO-1` run from the main checkout shall print a `Home: <path>`
  line, and its commands shall be `factory build DEMO-1` without options; after a stopped build the ways on
  shall start with `In <path>:` when it ran outside the home.
- AC13 [new: find-home]: When the main checkout has the branch `demo-1` checked out and there is no worktree,
  `factory start`, `factory build DEMO-1` and `factory status DEMO-1` shall work in the main checkout and create
  no worktree.
- AC14 [new: find-home]: When the ticket's worktree was moved with `git worktree move`, `factory status DEMO-1`
  from the main checkout shall name the new path.
- AC15 [new: find-home]: When one checkout has `demo-1` and another `demo-1-v2`, every command for DEMO-1 shall
  exit 2 and name both paths.
- AC16 [new: old-names-gone]: nothing under `factory/` other than `factory/tests/test_ticket.py`, under
  `phiwer/skills/` or in `README.md` shall mention `worktreesEnabled`, `EnterWorktree`,
  `--allow-default-branch`, `allow_default_branch`, `--resume` or `--branch` as a whole word.
- AC17 [unchanged: factory-tests]: every factory test shall pass, also on Windows and macOS in CI.
- AC18 [unchanged: script-tests]: every script test shall pass.
- AC19 [manual]: the skills' texts: `/wf-design` runs `factory start` and sends the user to a session in the
  home when it is not `ROOT`, commits drafts as `<ID> Draft version <n>` without pushing, and hands over with
  `factory approve <ID>` and `factory build <ID>`; the stopped-build reference runs `status`'s git commands in
  `ROOT`; `/wf-close` works in the home, writes the ledger there, and prints the clean-up commands;
  `/wf-clear-context` looks only in `ROOT`; `/wf-init` no longer asks about worktrees and offers to remove
  `worktreesEnabled` in upgrade mode. `GIT_MAIN_ROOT` is found with `git rev-parse` and used only for
  `project-config.json`. All require factory 0.5.0.

## Chunks

### Chunk 1: Start a ticket in its own worktree and commit its approval
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC13, AC14, AC15
- create `factory/ticket.py`: as in Interfaces.
- change `factory/cli.py`: the `start` command; every command works in `ticket.home(...)`; `approve` needs the
  home on one of the ticket's branches.
- change `factory/approval.py`: the identity check and the commit, as in the Plan.
- create `factory/tests/test_ticket.py`: `StartTest` for AC1 to AC4, `ApproveTest` for AC5 to AC7, `FindTest`
  for AC13 to AC15. AC13's build is `factory build DEMO-1` with no option: in this chunk the options still
  exist but are optional, and on `demo-1` none is needed. Worktrees are made with real git commands in the
  temporary folder, and paths are compared after `realpath` and `normcase` (macOS's `/private/var`).
- change `factory/tests/*.py`: the shared test repo (`RepoCase.setUp` in `factory/tests/test_factory.py`, and
  the `setUp` of `test_approval.py`, `test_build.py`, `test_close.py`, `test_status.py`) does, in this order:
  `git init -b main`, commit the config, `git switch -c demo-1`, write the spec, `factory approve DEMO-1 --yes`.
  Its home is then the repo itself (rule 1). Approve commits, so the commit after it goes
  (`self.commit("spec")` after `self.approved(SPEC)` in `RepoCase.setUp`, and the same in the other `setUp`s).
- note: in this chunk `build` keeps its options and does what it did, only in `ticket.home(...)`; it does not
  call `ticket.require_branch` yet (chunk 2 adds that). A test that
  builds with `--branch work` runs from the repo on `demo-1`: the home is the repo, worked out before the
  switch, and the build then switches the repo to `work` as today. Later commands in that test find no home
  and work in the repo, as today. The test repo
  is `<tmp>/repo`, so its worktrees are under `<tmp>/repo.worktrees/` and go with the temporary folder.

### Chunk 2: Build in the ticket's home with no options
- covers: AC8, AC9, AC10, AC11, AC12
- change `factory/cli.py`: `build` needs the home on one of the ticket's branches; `--branch`, `--resume` and
  `--allow-default-branch` go.
- change `factory/engine.py`: `Run` without `allow_default_branch` and `resume` arguments; `_walk` reads
  `run.resume` after preflight.
- change `factory/steps.py`: preflight works out resume; the default-branch refusal goes.
- change `factory/status.py`: the `Home:` line, commands without options, `factory start` without a home,
  `In <path>:`.
- change `factory/progress.py`: messages that name a removed option, if any.
- change `factory/__init__.py`: version 0.5.0.
- change `factory/tests/*.py`: builds without options, on `demo-1`; every mention of the removed options and
  of `allow_default_branch` goes, for example in `test_status.py`, `test_build.py` and `test_factory.py`;
  `BuildTest` and `StatusTest` in `test_ticket.py`. AC10's parked chunk with uncommitted work is made as the
  existing resume tests in `factory/tests/test_build.py` make it (for example
  `test_resume_on_the_first_chunk_needs_no_baseline`), with the fake worker.
- note: within a chunk the impact guardrail flags only files that this chunk lists and no later chunk lists
  (`against_repo.leftovers`); verify judges the whole repo. So mentions in the skills and the READMEs may stay
  until chunk 3.
- note: after this chunk no file under `factory/` but `factory/README.md` (chunk 3) and
  `factory/tests/test_ticket.py` mentions the removed names.

### Chunk 3: Skills and docs work in the ticket's home
- covers: AC16, AC19
- change `phiwer/skills/wf-design/SKILL.md`: no `worktreesEnabled` or `EnterWorktree`; `ROOT` and
  `GIT_MAIN_ROOT`; `factory start` and the move to the home; draft commits; the hand-over; factory 0.5.0.
- change `phiwer/skills/wf-design/references/stopped-build.md`: git commands in `ROOT`; no `--resume`.
- change `phiwer/skills/wf-close/SKILL.md`: `factory start`, `ROOT`, the ledger there, the clean-up commands,
  no `EnterWorktree`, factory 0.5.0.
- change `phiwer/skills/wf-clear-context/SKILL.md`: context files in `ROOT` only.
- change `phiwer/skills/wf-init/SKILL.md`: no worktree question; `worktreesEnabled` is a retired key; context
  files in `ROOT`; factory 0.5.0.
- change `phiwer/.claude-plugin/plugin.json`: version 3.3.0.
- change `README.md`: the flow with `factory start`, the install floor 0.5.0, no `worktreesEnabled`.
- note: `old-names-gone` is due from this chunk; the factory runs a spec check only from the chunk that covers
  its criterion.
- change `factory/README.md`: `start`, the commands and "From spec to build" without the removed options; where
  the worktree is.

## Alternatives
### Approve creates the worktree
Design in the developer's checkout; approve copies the spec into a new worktree, commits it with the approval,
and removes it from the checkout. Lost: the draft is not a commit, so nobody can comment on it before approval;
and the copy, move and clean-up after a failed approve can lose the only copy of a spec.

### Build creates the worktree
Approve stays as it is and the first build moves the design output. Lost: the approval stays uncommitted until
the build, against WF-22's "approval is a local commit", and drafts are not shared either.

### Worktree in `.factory/worktrees/<id>`
Stays with the repo and is ignored by git. Lost: IDEs and test runners that do not read `.gitignore` would see
a second copy of the code inside the repo.

### Worktree in a folder per user
Out of the way, for example `~/.local/share/factory/worktrees/<repo>/<id>`. Lost: hard to find by hand, and the
path differs per system.

### Session in the main checkout, writing into the worktree
Lost: Claude Code reads `CLAUDE.md` and asks permission by the folder it started in, relative paths in the
skills land in the main checkout, and edits to `CLAUDE.md` would go on the wrong branch.

### Push drafts and offer a draft pull request now
Lost for now: pushing is the developer's choice; WF-22 step 2's `factory design` takes it on.

### Fetch before start
Lost: a network call in a command that otherwise needs none, and it can fail offline. A forgotten fetch costs a
refused push, nothing more.

### One branch for every version now
Reset the ticket branch for version 2 and keep version 1 under a tag, so a ticket is always one branch and one
pull request. Lost for now: it reopens WF-18's design and makes this ticket bigger. WF-22 keeps it open.

### Keep `worktreesEnabled`
Lost: approve and build would have to handle a spec on Claude Code's `worktree-<id>` branch in
`.claude/worktrees/`, a second worktree for the same ticket.

### Find the worktree by its path only
The path from the main checkout and the ID. Lost: the path differs per machine and per clone, a moved worktree
is lost, and a CI job would need a worktree outside its workspace instead of checking out the branch.

### Keep `--resume` as a flag
Lost: it is the developer telling the factory something that the tree already shows, once the home is the
ticket's own.

## Decisions log
- 2026-12-22, user: tier medium, with one critic round, because it changes the recovery after a parked build.
- 2026-12-22, user: worktree as a sibling folder (D1), version 2 on WF-18's branch in the same worktree (D3),
  `worktreesEnabled` retired (D4).
- 2026-12-22, Claude: resume worked out from the tree (D5), no fallback for removed options (D6), versions (D8).
- 2026-12-22, goldfish rounds 1 and 2 (the round cap) on the earlier design, where approve created the worktree:
  settled the base commit, what an already approved text does, how a new version gets its branch, that a spec
  path gives only the ID, that `find` changes nothing and only `start` prunes, the inputs of the resume rule,
  which test set-ups change, the commit helper and title, where the header line goes, case in paths.
- 2026-12-22, user: the ticket's home is found by its branch (D7); where new worktrees go is a later ticket.
- 2026-12-22, critic round 1: 0 blockers, 3 major, 5 minor, 4 nits. User: the session runs in the worktree
  (M3, D9); a branch only on `origin` is used (m8, D11). User, on M1 (approve's clean-up could delete the only
  copy): drafts could not be commented on before approval, which is a missing piece; so `factory start`
  creates the branch and worktree first (D2), drafts are commits, never pushed (D10), and approve only commits.
  This removes M1 and the copying. Accepted: the design ledger in the home (M2, by D9), `_walk` reads resume
  after preflight (m4), `factory start` printed when there is no home (m6), start on the highest version branch
  and clean-up of every version branch (m7), the identity check before the checks (n10), `-z` and no `awk` for
  paths (n11), `/wf-clear-context` (n12). n9 (approve in `GIT_MAIN_ROOT`) no longer applies.
- 2026-12-22, goldfish round 3, the first on this design: 23 guesses. Settled: the version-branch names, the
  main checkout from a worktree, `origin` only and the local branch winning, untracked config files, errors of
  prune and add, the ID from a path and its case, `require_branch` for approve and build only, approve's file
  list and title and the identity check first, where preflight gets the reports, the status lines, the test
  set-up order, removed names in the tests (chunk 2) and in `factory/README.md` (chunk 3), when
  `old-names-gone` is due, an empty draft commit. Left to the builder: the exact text of messages; AC19 is
  checked by reading the skills' diff against its list; the version lives only in `factory/__init__.py`
  (`pyproject.toml` reads it).
- 2026-12-22, Claude: the home must be on a ticket's branch for approve and build (D13); a new branch starts at
  the HEAD of the checkout `start` runs in (D12); the context file lives in the home and only
  `project-config.json` is read from the main checkout (A6).
- 2026-12-22, user: approved the design; gates 1 to 6 met (goldfish round 3 settled, critic round 1
  triaged).
- 2026-12-22, build of version 1 (`docs/builds/wf-23-v1-20261222T163644817348Z.md`): chunk 1 committed
  (`c39444a` on `wf-23`, subject "WF-23 WF-23 ...", the ID twice); chunk 2 parked because the impact guardrail
  flagged `--allow-default-branch` in `factory/tests/test_ticket.py`, which the Impact list did not keep, while
  AC9 requires the test. User: correct the plan. Version 2 is built on `wf-23-v2` from the design commit, without
  version 1's chunks; chunk 2's unfinished work is in the stash `WF-23 v1, unfinished`.
- 2026-12-22, goldfish on version 2: 14 guesses. Settled: chunk 1's build does not check the branch, the commit
  that goes from the test set-ups, how the guardrail is scoped per chunk, how AC10's parked state is made. Taken
  as the goldfish guessed (the defaults the Plan implies): the ID from a path is worked out before
  `ticket.home`; a bad ID or no repo exits 2; no `Home:` line without a home; "outside the home" compares
  `repo_root(cwd)` with it; the highest version wins also when only `origin` has it; tests assert on the path,
  the branch and the printed command, not on whole messages; "nothing is written" includes no commit; `start`'s
  status check runs in the checkout it was started in.
- 2026-12-22, user: approved version 2; gates 1 to 4 hold, since version 2 changes none of the problem,
  assumptions, design or alternatives; gates 5 and 6 redone (checks pass, goldfish settled).

## Open questions
None
