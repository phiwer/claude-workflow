---
type: Spec
spec_format: 1
id: WF-18
version: 1
---

# Show the way on after a stopped build, and write version 2 of a spec

## Design gates
<!-- Planning checklist of /wf-design, tier medium (confirmed by the user 2026-12-21). -->
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish: both rounds used, what is left is trivial. Critic: both rounds used, no major left open

## Problem
When `factory build` stops before it is done, a person has to choose how to go on, and the only help is the
text the factory prints at that moment. That text is wrong or missing in several situations, and it is gone
once the terminal is closed. If the plan was wrong, `/wf-design` cannot help: it stops at an approved spec.
Both skills can also pick up version 1 of a spec when there is a version 2. No build in this repo has stopped
for real yet, so this ticket corrects what is shown to be wrong and adds the shortest path to a version 2, not
more.

## Context

### Words used here
- **Stopped build:** a run of `factory build` that got past its first step, `preflight`, and did not pass. Its
  result is `parked` (a chunk failed or its builder stopped), `failed` (the last run of all checks, the step
  `verify`, failed), `error` (no verdict, such as a worker that crashed) or `interrupted` (Ctrl-C).
- **Build report:** `docs/builds/<id>-v<version>-<run>.md`, committed by every run that got past `preflight`.
  Its section `## Why it stopped` quotes the reason, with the builder's explanation if it gave one.
- **Chunk commit:** the commit of a finished chunk. A line `Factory-Chunk: <ID> v<version> chunk <n>` in its
  message is what marks the chunk as finished.
- **Design output:** the files of one ticket that the design and the build produce: specs, approvals, assets,
  token ledger, build reports (`is_design_output` in `factory/progress.py`).
- **Open chunk:** the first chunk, in the spec's order, that has no chunk commit. There is none when all chunks
  are finished, for example after a failed `verify`.
- **Unfinished work:** uncommitted changes (`changed_files`: staged, unstaged and untracked) that are not design
  output. After a stopped build they are the work on the open chunk, because a build starts only from a clean
  tree. Before the first build they are just the user's other work.
- **Started:** a build of this version has got past `preflight` here: there is a report of the version, a finished
  chunk, or a run folder in `.factory/runs/<ID>/` whose `run.json` has the spec's `sha256` and whose `preflight` step
  has the verdict `pass` (`_earlier_answers` in `factory/steps.py` tests the same).
- **Way on:** what a person can do after a stopped build. There are three: run it again, fix the code, correct
  the plan.

### How it works today
- `cmd_build` in `factory/cli.py` prints two options and `progress.advice(...)` after a `parked` or
  `interrupted` run.
- `advice` in `factory/progress.py` says how to start a new version. If a chunk is committed, it prints git
  commands that stash the unfinished work, create the branch `<id>-v2` from the merge base with the default
  branch, and check out the design output there. If no chunk is committed, it says only `write version 2`.
- `factory build <ID> --resume` checks the unfinished work first. If it passes, it is committed; if not, a
  builder gets it, up to the maximum number of attempts.
- An ID given to the factory means its highest version in the working tree (`contract.find`). A spec from
  version 2 on must start with `Changed from version <n-1>:`. An approved spec is never edited.
- `/wf-design` is `phiwer/skills/wf-design/SKILL.md`. Its Step 1 finds the spec and decides where to go on, Step
  3 creates the context file and the spec, Step 8 records tokens and prints the next commands. `/wf-close` is
  `phiwer/skills/wf-close/SKILL.md`; Step 1 finds the spec, Step 2 runs `factory close`.
- The context file `.claude/workflow/<ID>-context.json` holds a ticket's `docPath`, `tier`, `worktreePath` and
  more. The factory ignores that folder.

### What goes wrong today
Tried on 2026-12-21 with factory 0.3.0, in scratch repos, with a script in place of the LLM:

| Situation | What happens |
|---|---|
| Parked in chunk 1 with unfinished work | It says only `write version 2`. `factory check` on version 2 then fails with "check count passes already", because of the unfinished work. |
| The builder stopped without changing a file | It says that the work is in the tree and offers `--resume`, which then refuses because the tree is clean. |
| The branch had another commit before chunk 1 | The branch for version 2 starts at the merge base, so that commit is missing there, and nothing says so. `/wf-design` itself asks for such commits, for example of `.factory/guardrails.json`. |
| `failed` or `error` | No way on is printed. |
| The ledger is changed after the stop, then `--resume` | The ledger fails the chunk's scope check, and all attempts of the builder are spent on it. |
| `factory check` on a parked chunk that created a file | It fails with "it already exists at that point". |

From the printed commands to a version 2 that is built and closed, everything works already.

### Earlier specs this builds on
- WF-14 (`docs/specs/wf/wf-14-immutable-spec.md`): versions, progress in commits, `advice`. Changed by this:
  the branch for a new version starts before the first chunk commit, not at the merge base. That a new
  version does not reuse finished chunks still holds.
- WF-16 (`docs/specs/wf/wf-16-skills-new-spec.v1.md`): the skills and `factory close`. Changed by this:
  `/wf-design` can write a new version, both skills take the highest version, and the generated part of the
  close record names earlier versions.

Discovery this comes from: `docs/discovery/software-factory/2026-12-14-discovery.md`, steps 10 to 12.

## Plan

```
factory build ── stops ──> prints the ways on
                                │ the same text, any time later
factory status <ID> ────────────┤
                                ▼
/wf-design <ID>:  runs status, reads the build report, recommends, the user chooses
   1. run it again      ─> prints the command, ends
   2. fix the code      ─> prints the files and the command, ends; the user fixes, or a builder does
   3. correct the plan  ─> runs the printed git commands, writes version 2, goes through the gates,
                           hands over factory approve and factory build
/wf-close <ID>:   closes the highest version; the record names the earlier ones
```
Facts about versions, commits and branches come from the factory. The skill explains them, recommends and
writes the spec.

### `factory status <ID>`
A new, read-only command, in a new module `factory/status.py`. It prints text and exits with 0 in every case of
the list below, also when the commits do not fit or the spec is not approved. Only when it cannot tell (no such
spec, a spec that does not parse) does it exit with 2, as the other commands do. After a stop:

```
DEMO-1 version 1: Show amounts with a currency in the report
docs/specs/demo/demo-1-amounts.v1.md, approved by Ada at 2026-12-21T15:58:38+00:00
Branch: demo-1
Last build: parked, docs/builds/demo-1-v1-20261221T155849883017Z.md
  > implement chunk 2 attempt 1/3: tests/test_export.py has to change, and no chunk lists it
Chunks: 1 of 2 finished
Unfinished work: report.py

Ways on. Add the options that you gave the build, such as --worker.

1. Neither the code nor the plan is wrong (a cost limit, a crashed worker, a flaky check): run it again.
     factory build DEMO-1 --resume
   Or put the unfinished work away and start chunk 2 over:
     git stash push -u -m 'DEMO-1 v1, unfinished' -- report.py && factory build DEMO-1
2. The code is wrong: fix it, only in the files that chunk 2 lists. The work is checked first; if it fails, a
   builder goes on with it.
     change report.py
     change tests/test_report.py
     factory build DEMO-1 --resume
3. The plan is wrong, for example because the fix needs a file that chunk 2 does not list: version 2 needs a
branch without these chunks. Run:

git stash push -u -m 'DEMO-1 v1, unfinished' -- report.py &&
git switch -c demo-1-v2 94279c1d45fba82f30bcf4ab78dfd2b6916361d1 &&
git checkout demo-1 -- docs/builds/demo-1-v1-20261221T155849883017Z.md &&
git commit -q -m 'DEMO-1 Bring over the records of version 1'

Then write version 2 there.
```

Under 2 it lists every file line of the open chunk, as `<create|change|delete> <path>`, whether the file has
changed or not. The wording may differ, but these have to be as shown, and tests may rely on them: the starts of
the lines `Last build:`, `Chunks:`, `Unfinished work:` and `Stashes:`, the numbers `1.` to `3.`, and every command.

It decides in this order. Cases 1 and 2 print only their own text; from 4 on, the first case that applies comes
after the header:

1. **A newer state on another branch.** A state is a pair: the highest version among the file names of the ID's
   specs and build reports, and the newest run id among the build reports of that version, or nothing. Run ids
   are timestamps, so they compare as text. Read the file names with `git ls-tree` for every ref under `refs/heads` and `refs/remotes` except the
   current branch and `origin/HEAD`; nothing is checked out and no content is read. If the highest pair is higher
   than the working tree's, print the version, or that the same version has a newer build, and the short names of
   all refs that have this pair, such as `demo-1-v2, origin/demo-1-v2`. This also covers a working tree without a
   spec of the ID, and a current branch that is behind its remote one.
2. **A build is running** (`.factory/runs/lock` exists): say so, and name the file to delete if it is not true.
3. The header: title, path, branch, last build with the reason from the report, finished chunks, unfinished
   work, uncommitted design output, and stashes with the message `<ID> v<n>, unfinished`, each as
   `stash@{<i>} <message>`. Lines without content are left out. Then:
4. **The branch is for a version that is not written yet:** it is named `<id>-v<n>`, and `n` is higher than the
   highest version in the tree. Say to write version `n` here, and nothing about building the earlier one.
   Also print the commits that stayed behind, from the body of the newest commit `<ID> Bring over the records of ...`.
   Otherwise, **the commits do not fit** (`progress.read` raises): its message.
5. **Not approved, or changed since:** the message of `approval.verify`. With unfinished work, also that
   these files have to be committed or put away first, since the checks of `approve` would run with them. No stash
   command here, because they may be the user's other work.
6. **A build of this text passed**, by the rule of `factory close` (`_passed_report`: any report of this version and
   hash in `reportDir`, also when a later run did not pass): `factory close <ID>`, or that the ticket is closed when
   the close record has its generated part. If the only passed report is in a run's folder: `factory build <ID>`,
   which goes straight to the checks and writes a new report.
7. **Not started:** `factory build <ID>`, and if there is unfinished work, first that these files have to be committed
   or put away, without a stash command and without `--resume`. On the default
   branch with `--branch <id>-v<n>` if version `n` is 2 or higher and that branch exists, else with `--branch <id>`.
8. **Otherwise the ways on.** This includes a build that was killed and left no report.

**The last build** is the newest report of this version, by run id. A report that could not be committed has the
same file name in its run's folder, `.factory/runs/<ID>/<run>/`, so look there too; the newest run id wins wherever
it is.

### The ways on
One function, used by `status` and by `cmd_build`, which prints it after every run that got past `preflight` and
did not pass. `cmd_build` prints only this text, without the header of `status`. It goes by the state of the tree,
not by the result:

| Open chunk | Unfinished work | 1. Run again | 2. Fix the code |
|---|---|---|---|
| yes | yes | `--resume`, or stash and build | edit the chunk's files, then `--resume` |
| yes | no | build | make the chunk's change by hand, then `--resume` |
| no | no | build: it goes straight to the checks | commit a fix, then build |
| no | yes | stash and build | commit it, then build |

- The third way is always `progress.advice`, printed as it is, so that its commands can be copied.
- When design output that the open chunk does not list is uncommitted, and there is a finished chunk or
  unfinished work, the text starts with `First commit or restore:` and those files.
- Without an open chunk, way 2 lists no files, and way 3 says `the plan is wrong` without the example.
- On the default branch, the build commands get `--allow-default-branch`.

### Changes to `advice`
The stash message stays `<ID> v<n>, unfinished`, with the last version that has a chunk commit, or the version of
the spec when none has.
- **No chunk is committed, but there is unfinished work:** print the stash command, and that version 2 can then
  be written on this branch, in the same form as the other commands: `Run:`, an empty line, the command, an empty
  line, `Then write version 2 here.` With a clean tree it stays `write version 2`.
- **The start of the new branch** is the first parent of the oldest chunk commit of this ID, of any version (the
  first entry of `_built`), not the merge base. So commits made on the branch before it are kept, and no default
  branch is needed. When that commit has no parent, there is no start, and the message says so.
  *Exception:* a chunk can be recorded by hand with an empty commit (`record_command`), after a squash for example;
  its parent already holds the chunk's code. So when any chunk commit of this ID changes no file, start at the merge
  base as today, with today's message when there is no default branch.
- **The files that are brought over are committed**, as the last command: `git commit -q -m '<ID> Bring over the
  records of version <n>'`. Left staged, they would block a cherry-pick and get lost when someone switches to
  the old branch and back. Without such files there is no `git checkout`, and a
  `git commit` only when commits stay behind, then with `--allow-empty`.
- **Commits that stay behind:** after the line that starts with `Then`, list the commits of `<start>..HEAD` on
  the first-parent line, each as `<short id> <subject>`, that are neither chunk commits nor changes to design output
  only. Merges without a `Factory-Chunk` line are always listed. The person decides which version 2 needs. Say that a
  merge is not cherry-picked but made again with `git merge`. Without such commits, print nothing about them.
  The order is oldest first, the order in which to pick them. The same lines are the body of the commit that brings the
  records over, so that they are not forgotten when the session ends.
- **The new branch exists already**, here or as a remote-tracking branch: stash the unfinished work, `git switch
  <name>` (which creates the local branch from the remote one), then check out and commit only the design output that
  this branch has and the other lacks, and say to run `factory status` there. Never `git switch -c`, and never a
  file over one that is there. If another worktree has the branch checked out, print its folder and no commands. If the
  current branch itself has that name, print no commands and say that this branch has to be renamed first.
- A merged version still asks for a new ticket ID, and changed design files must still be committed first.

### `--resume` with changed design output
`factory build --resume` refuses in `preflight`, before any LLM call, when design output is uncommitted that the
open chunk does not list, and names the files. Today they count as the chunk's work and fail it.

### The close record
The generated part gets one more entry after `later runs that did not pass`, for the versions below the one that
is closed:
```
- earlier versions:
  - version 1: 2 runs (parked, failed), 3.20 USD, last report `docs/builds/demo-1-v1-20261221T155849883017Z.md`
```
One line per version, lowest first, with the results in the order of the runs, the sum of the reports' `cost_usd`,
and `1 run` for a single one. The reports in the working tree count, as they do for the build cost. A version that
has a spec file and no report is `- version 1: no build report`. Without any: `- earlier versions: None`. The close
format stays 1, because the parts that a person writes do not change.

### `/wf-design`
**Step 0** needs factory 0.4.0. **Step 1** takes the highest version that the glob finds; `docPath` in the
context file is only information. For a spec without a close record (no file
`<spec without .md>.close.md`) it checks the factory (Step 0) and runs `factory status {TICKET}`, and goes by what it
prints:
- it exits with 2, and the spec has no approval file: the spec is half written. Resume the design, as today
- a build is running: say so, and stop
- another branch: tell the user which one, or which worktree has it (`git worktree list`), and stop
- passed: point at `/wf-close`
- not started: give the build command. If the user wants to change the approved plan, go to "Write the new
  version" in the new reference
- stopped, commits that do not fit, or a branch for a version that is not written yet: follow the new reference
- not approved, and there is no approval file: resume the design, as today
- there is an approval file, but the text is another one or does not parse: show the message, and offer to restore the
  text with `git checkout`, or to save it as the next version. Never go on editing it

The new reference is `phiwer/skills/wf-design/references/stopped-build.md`, read only then. It says:

**1. See what happened.** Read the build report and the open chunk in the spec. Open changed files only if the
report leaves the cause open. Say in a few sentences what failed, and recommend a way on with the reason:

| Sign | Points to |
|---|---|
| cost limit, worker error or timeout, a missing tool, a check that has nothing to do with the chunk | run again |
| a check fails because of code in files that the chunk lists; a listed file is missing | the code |
| the fix needs a file that the chunk does not list; a removed name is left in such a file | the plan |
| the builder stopped because an assumption, a criterion, a check or a decision is wrong | the plan |
| "something was committed during the chunk" | run again, after `git revert --no-edit <commit>` for each commit that the builder made; `status` does not know this case, and its commands fail without the revert |

**2. Ask.** Show the commands from `status`, then ask with AskUserQuestion, the recommended way first. The option
for the plan says that choosing it runs the shown git commands.

**3. Run again, or fix the code.** Print the command, for a fix also the files the chunk may change, and end.
Do not build, do not fix the code, and **write nothing**: no token rows, no spec change. The tree has to stay as
`--resume` needs it.

**4. Correct the plan.**
1. If `status` names files to commit or restore first, settle that with the user and run `status` again.
2. Run the shown commands unchanged, in one call. If one fails, show the message and stop. If the advice has no
   commands, stay on the branch. If it asks for a new ticket ID, stop and say so.
3. If commits stay behind, ask which ones version 2 needs. Cherry-pick those that are not there yet, oldest first;
   for a merge, merge the same branch again. If git reports a conflict, abort it, show it and ask.
4. **Write the new version:** copy the spec to the next version's file name, set `version`, and put
   `Changed from version <n>: <what and why>` under the title, with the path of the build report. The copy has to
   stand alone, because a builder reads nothing else. Keep the IDs of what stays. Add to the Decisions log what
   the build found, the commits that stayed behind and the stash, and keep the earlier lines.
   Set `docPath` in the context file `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json`; inside a worktree that write is refused, so set it in the same path under the worktree, if that file exists. The
   tier stays, unless the user wants another.
5. **Go through the gates that the change touches.** Untick all. Gates 1 to 4 are ticked again when the user
   confirms that they still hold; what the build disproved is redone:
   the wrong assumption is replaced, the choice that failed goes to Decisions and Alternatives. Gates 5 and 6 are
   always redone, with a new goldfish. The chunks all stay, since version 2 starts without the ones built before.
6. Go on with Steps 5 to 8 of the skill.

**Step 8**: for version 2 and later, `{branch}` is the branch that is checked out, if it is named
`<id>-v<n>` or the tree has a build report of an earlier version. Without a committed chunk that is the earlier
version's own branch. If no earlier version was ever built, and for version 1, nothing changes.

**Jira**: `approved` was posted for version 1, so a later version posts `approved-v<n>`: what the build found and
what changed.

### `/wf-close`
- Step 1 takes the highest version that the glob finds. Factory 0.4.0 is needed.
- Step 2, exit 2 because no build passed: run `factory status {TICKET}`, show it, and point at
  `/wf-design {TICKET}`.
- Step 6: for a ticket with earlier versions, read their last build reports. The retrospective says what each
  got wrong and at which gate it could have been caught.
- Step 11 removes the specs and approvals of every version.
- Step 13 names what is left over from earlier versions, with the commands to delete it: every stash
  `<ID> v<n>, unfinished`, dropped from the highest number to the lowest because the numbers shift, and the old
  branch: a local branch other than the current one that has chunk commits of an earlier version of this ID; none when
  version 2 was written on version 1's branch. It deletes nothing itself.

### Which git state each step runs in

| Step | Branch | Uncommitted | Stashed |
|---|---|---|---|
| build stops | the build's branch, or its worktree | the open chunk's work, or nothing | nothing |
| `factory status`, reading, asking | the same; on any other branch `status` names the right one | unchanged | nothing |
| run again, fix the code | the same | only the open chunk's work | the work, if it was put away |
| git commands of `advice`, a chunk committed | from the build's branch to `<id>-v<n>` | nothing; the design output that was brought over is committed | the unfinished work |
| cherry-pick what stayed behind | `<id>-v<n>` | nothing | unchanged |
| the session ends here and a new one starts | `<id>-v<n>`; `status` says to write version `n` and lists what stayed behind | nothing | unchanged; `status` names it |
| the same, no chunk committed | stays on the build's branch | nothing | the unfinished work |
| write version 2, gates, token rows, `factory approve` | version 2's branch | design output only | unchanged |
| `factory build --branch <that branch>` | the same | commits the design output first | unchanged |
| `/wf-close` | the same | the close record and the ledger | unchanged; named at the end |

With a worktree, all of this happens inside it: `git switch` changes the worktree's branch, not its folder.

### Release
Factory 0.4.0, plugin 3.2.0. The merge has to be followed by `uv tool upgrade phiwer-factory`, because the skills
stop at an older factory.

### Trial run, right after the build
Skills have no tests, so a person tries them before the close (AC16 to AC18). A problem found there is fixed in a
commit on the branch, which `/wf-close` then has reviewed.
1. `uv tool install --force git+file://<this repo>@<the build's branch>` installs the built factory.
2. `sh docs/specs/wf/wf-18-assets/trial.sh <new folder>` makes a scratch repo. Its spec has two chunks; the plan
   of the second is wrong, because a test that no chunk lists expects the old text. There, run
   `factory approve DEMO-1` and `factory build DEMO-1 --branch demo-1`. It should park in chunk 2.
3. Start `claude --plugin-dir <this repo>/phiwer` there, with an installed `phiwer` plugin disabled, and run
   `/phiwer:wf-design DEMO-1`.
4. After the merge, `uv tool install --force git+https://github.com/phiwer/claude-workflow` brings the published
   factory back.

## Assumptions
- A1 [verified: `factory/tests/test_build.py`]: From a parked version 1, the printed commands lead to a version 2
  that is approved and built (`test_from_a_parked_version_1_to_a_built_version_2`). Closing it was tried by hand.
- A2 [verified: `factory/progress.py`]: `_built` lists chunk commits oldest first, parents before children, so no
  ancestor of the first one is a chunk commit of this ID.
- A3 [verified: `factory/contract.py`]: A spec from version 2 on must start with `Changed from version <n-1>:`.
- A4 [verified: `factory/report.py`]: Every run that got past `preflight` leaves a report, in `reportDir` or, if git
  refuses the commit, in the run's folder.
- A5 [verified: `factory/close.py`]: The build cost in the close record already covers every version, and the token
  table every phase, so nothing has to be added up by the skills.
- A6 [accepted]: Which way on fits is judged by the skill and the user from a few signs, with no real stopped
  build to learn from. If wrong: the user chooses another way, and the table of signs is corrected later.
- A7 [accepted]: Reading the file names of every branch is fast enough for `status`. If wrong: it is slow in repos
  with very many branches; that is a later ticket.

- A8 [verified: scratch repos, 2026-12-21]: With the reports only staged, `git cherry-pick` refuses, and a switch to
  the old branch and back loses them. With the commit, a commit that stayed behind can be picked, and version 2 is
  approved and built. After a commit by the builder, `git revert` and a plain build pass.

## Decisions
- D1: a new command `factory status` over extending `factory check`, because `check` compares the spec with a tree
  that it expects to be untouched and fails on a parked one
- D2: `/wf-design` takes the way back over a new skill, because writing version 2 is its work, and one entry per
  ticket is easier to remember
- D3: the skill recommends and the user chooses over the factory deciding, because the sign is often in the
  builder's prose
- D4: `/wf-design` runs the printed git commands after a yes over the user copying them, because the user chose so;
  nothing is deleted by them
- D5: the user or a builder fixes the code over the design session doing it, because diffs and test output do not
  belong in that expensive context
- D6: the branch for a new version starts before the first chunk commit over the merge base of WF-14, because
  commits made before the build were silently lost; the merge base stays for chunks recorded by hand, whose parent holds
  their code
- D7: finished chunks are not reused over keeping them, because WF-14 decided so and nothing concrete speaks
  against it
- D8: `--resume` refuses uncommitted design output over leaving it to the skill's care, because the mistake costs
  every attempt of a paid builder
- D9: earlier versions go into the generated part over a line that a person writes, because the build reports have
  the facts; the reasons go in the retrospective
- D10: three ways on over the two of the roadmap, because a cost limit or a crashed worker needs neither a fix nor a
  new version

- D11: the printed commands commit what they bring over, over leaving it staged for the build to commit, because
  staged files block a cherry-pick and get lost on a switch
- D12: a commit made by the builder is explained in the skill, over `status` detecting it, because the builder is told
  not to commit; `git revert` over `git reset --soft`, because the reset would uncommit the build report too

## Interfaces
- `factory/status.py`: `describe(root, config, target)` returns the text of the command, and
  `ways_on(root, spec, config, finished)` the text that `cmd_build` prints too. `finished` is what `progress.read`
  returns.
- `factory/close.py`: `_reports(root, spec, config)` becomes `reports(root, spec_id, folder)`, for `status` to use
  with `reportDir` and with run folders. It returns what it returns today, the frontmatter of each report with `path`,
  `run`, `number` and `cost`, sorted by version and run, and still raises for one that it cannot read.
- `factory/close.py`: `_log` and `_files_of` move to `factory/progress.py` as `log` and `files_of`, for `advice` to
  use.
- `progress.advice(root, spec, config)` keeps its signature. Its commands stay between `Run:`, an empty line, and
  an empty line followed by `Then`; the tests cut them out there.
- Do not give `status` a `--json` option, and do not let it write or commit anything.

## Edge cases
- default: `status` prints the facts that it has and exits with 0; with no usable spec it exits with 2 and a
  message, and changes nothing.
- no spec of the ID anywhere: the message of `contract.find`, exit 2.
- a detached `HEAD`: the branch line says `none`, and the commands of `advice` take the records from the id of `HEAD`,
  not from the last chunk commit, which does not have the build report yet.
- a build report without readable frontmatter: exit 2 and its path, as in `factory close`.
- unfinished files with spaces or brackets in their names, or deleted with `git rm`: the stash command works for
  them, as in `advice` today.
- a chunk that lists a file of its own design output, such as an asset: that file is no obstacle to `--resume`.
- version 2 is parked as well: the same way leads to version 3, with version 2's branch as the start.
- `/wf-design` on a stopped build with no context file: ask the user for the tier.

- a repo hook refuses the commit of the brought-over files: the commands stop there with git's message; the files
  stay staged and nothing is lost.
- version 1's report was never committed: it is not brought over, and the close record says `no build report`.

## Impact
- removed `_reports` in `factory/**`
- removed `_files_of` in `factory/**`
- removed `If the spec was wrong`
- removed `planned as WF-18`
- removed `0.3.0`
  - keep `ROADMAP.md`: says what WF-19 needed
- removed `3.1.0`
- changed `progress.advice`
  - keep `docs/prompts/**`: the briefs of tickets are history
- changed `docPath` in `phiwer/**`
  - keep `phiwer/skills/wf-discover/SKILL.md`: there it is the path of a discovery

## Out of scope
- A builder that proposes changes to the plan, running the factory in CI, and the factory's own repo (WF-21).
- Reusing finished chunks in a new version.
- Changes to `factory check` and `factory approve`.
- A fallback for other projects or for an older factory.
- Marking WF-18 as done in `ROADMAP.md`: `/wf-close` does that.

## Stop if
- The branch start before the first chunk commit breaks a case that a test for the merge base covered, other than
  the missing default branch.
- `status` cannot reuse the readers in `close.py` and `progress.py` without an import cycle.

## Checks
<!-- script-tests and factory-tests come from .factory/guardrails.json. -->
- new-version-tests: `python3 -m unittest discover -s factory/tests -k new_version`, timeout 300
- status-tests: `python3 -m unittest discover -s factory/tests -p test_status.py`, timeout 300
- earlier-versions-tests: `python3 -m unittest discover -s factory/tests -k earlier_versions`, timeout 300
- factory-version: `python3 -c "import factory, sys; sys.exit(factory.__version__ != '0.4.0')"`, timeout 60
- design-skill: `grep -q "factory status" phiwer/skills/wf-design/SKILL.md && grep -q "stopped-build.md" phiwer/skills/wf-design/SKILL.md && grep -q "Changed from version" phiwer/skills/wf-design/references/stopped-build.md && grep -q "approved-v<n>" phiwer/references/jira.md`, timeout 60
- close-skill: `grep -q "factory status" phiwer/skills/wf-close/SKILL.md && ! grep -q docPath phiwer/skills/wf-close/SKILL.md`, timeout 60
- plugin-version: `grep -q '"version": "3.2.0"' phiwer/.claude-plugin/plugin.json`, timeout 60

## Acceptance criteria
- AC1 [new: new-version-tests]: When chunk 1 is parked with unfinished work and no chunk is committed, `advice` shall
  print a stash command; after running it, a version 2 with the same checks can be approved on that branch.
- AC2 [new: new-version-tests]: When a commit that adds `setup.cfg` came before the first chunk commit, the printed
  commands shall create `<id>-v2` with `setup.cfg` in it and without any chunk commit, also when the repo has no
  default branch.
- AC3 [new: new-version-tests]: When a commit after chunk 1 changes `other.py` and has no `Factory-Chunk` line,
  `advice` shall list its short id and subject as staying behind; a commit that changes only the ledger shall not be
  listed. After the printed commands, `git status` is clean but for a version 2 that was there before, and
  `git cherry-pick` of the listed commit succeeds.
- AC4 [new: new-version-tests]: When the branch `<id>-v2` exists, the commands shall switch to it and shall not
  contain `git switch -c`; they shall check out only design output that the other branch lacks. When another worktree
  has that branch, its folder shall be printed and no command.
- AC5 [new: status-tests]: After a build that parked in chunk 2 of 2, `factory status` shall exit with 0 and name the
  result, the reason from the report, 1 of 2 finished chunks, the unfinished files, the files that chunk 2 lists, and
  the three ways on; `factory build` shall have printed the same ways on.
- AC6 [new: status-tests]: When the builder stopped without changing a file, the ways on shall say to run
  `factory build <ID>` without `--resume` for running again, and shall not claim that there is work in the tree.
- AC7 [new: status-tests]: After a failed `verify`, `factory build` and `factory status` shall say to commit a fix and
  run `factory build <ID>`; after a worker error, both shall print the ways on.
- AC8 [new: status-tests]: When another branch has a higher version of the spec, or a newer build report of the same
  version, `factory status` shall name that branch and print no way on; the same when the working tree has no spec of
  the ID.
- AC9 [new: status-tests]: `factory status` shall name `factory approve` for a spec that is not approved, `factory
  build` for one that is approved and not started, and `factory close` for one whose last build passed. It shall
  leave `git status` as it was.
- AC10 [new: status-tests]: When the ledger is uncommitted, `factory build --resume` shall exit with 2, name the file,
  and call no worker.
- AC11 [new: earlier-versions-tests]: When version 2 is closed after a version 1 with the runs `parked` and `failed`,
  the generated part shall list version 1 with both results, its cost and its last report; for a ticket with one
  version it shall say `- earlier versions: None`.
- AC21 [new: new-version-tests]: When chunk 1 was recorded with an empty commit after a squash, the new branch shall
  start at the merge base and not hold the code of chunk 1.
- AC22 [new: status-tests]: On `<id>-v2` without a version 2, `factory status` shall say to write version 2 there, name
  the stash `<ID> v1, unfinished` and a commit that stayed behind, and not print `factory build`.
- AC23 [new: status-tests]: When a build of this text passed and a later run failed, `factory status` shall name
  `factory close`; when the only passed report is in a run's folder, `factory build <ID>`.
- AC24 [new: status-tests]: When a spec is approved, no build has run and an unrelated file is modified, `factory
  status` shall name that file as one to commit or put away and print neither `--resume` nor `git stash`.
- AC12 [unchanged: factory-tests]: The other tests of `check`, `approve`, `build` and `close` shall still pass; only
  tests of the texts and the branch start that this spec changes may be changed.
- AC13 [new: factory-version]: The factory's version shall be 0.4.0.
- AC14 [new: design-skill]: `/wf-design` shall use `factory status` for a spec without a close record and follow
  `references/stopped-build.md` after a stopped build.
- AC15 [new: close-skill]: `/wf-close` shall not read `docPath`, and shall use `factory status` when no build passed.
- AC16 [manual]: In the trial repo, `/wf-design DEMO-1` says that `tests/test_export.py` is in the way and that the
  plan is wrong, recommends version 2, and asks. After a yes it is on `demo-1-v2` with the work stashed, writes
  a version 2 whose chunk 2 lists `tests/test_export.py`, and ends with `factory approve DEMO-1` and
  `factory build DEMO-1 --branch demo-1-v2`, without running them.
- AC17 [manual]: In a second trial repo, the user chooses to fix the code. The skill names `report.py` and
  `tests/test_report.py` and the `--resume` command, and `git status` is the same as before the session.
- AC18 [manual]: Version 2 from AC16 is built and closed with `/wf-close DEMO-1`, whose record lists version 1
  under earlier versions and says in the retrospective what its plan got wrong.
- AC19 [new: plugin-version]: The plugin's version shall be 3.2.0.
- AC20 [manual]: `README.md` and `factory/README.md` describe `factory status`, the three ways on and how version 2
  starts, and nothing in them still says that a new branch always starts at the merge base or that `--resume` is the only
  way on.

## Chunks

### Chunk 1: Start a new version from before the first chunk
- covers: AC1, AC2, AC3, AC4, AC21
- change `factory/progress.py`: the changes to `advice`; `log` and `files_of` move here; `_merge_base` stays for
  chunks recorded by hand
- change `factory/close.py`: use `progress.log` and `progress.files_of`
- change `factory/tests/test_approval.py`: tests with `new_version` in their names for AC1 to AC4 and AC21; adapt the tests
  of the commands and of the missing default branch
- change `factory/tests/test_build.py`: adapt the tests of version 2, if the new start needs it
- note: `cmd_build` and `_preflight` print the text of `advice`, so its first words have to fit after a colon.

### Chunk 2: Add factory status and print the ways on
- covers: AC5, AC6, AC7, AC8, AC9, AC10, AC13, AC22, AC23, AC24
- create `factory/status.py`: `describe` and `ways_on`
- create `factory/tests/test_status.py`: AC5 to AC10, AC22 to AC24
- change `factory/cli.py`: the command `status`; `cmd_build` prints `ways_on` after every run that got past
  `preflight` and did not pass
- change `factory/close.py`: `_reports` becomes `reports`
- change `factory/steps.py`: `_settle_tree`, which `_preflight` calls, refuses uncommitted design output with
  `--resume`; its message about the spec or approval itself still comes first
- change `factory/tests/test_build.py`: move the helpers of `FixtureBuildTest` to a base class without tests, for
  `test_status.py` to use; adapt tests to the new texts
- change `factory/tests/test_factory.py`: adapt tests to the new texts, if needed
- change `factory/__init__.py`: version 0.4.0
- change `factory/README.md`: the command and its exit codes, the three ways on, how a new version starts, the
  `--version` example, `status.py` under Code

- note: `cmd_build` has a local variable `status`, which would hide the new module.

### Chunk 3: Name earlier versions in the close record
- covers: AC11
- change `factory/close.py`: the entry `earlier versions`
- change `factory/tests/test_close.py`: tests with `earlier_versions` in their names; adapt the test of the whole
  generated part
- change `factory/README.md`: the generated part names earlier versions

### Chunk 4: Let wf-design go on after a stopped build
- covers: AC14, AC16, AC17
- change `phiwer/skills/wf-design/SKILL.md`: Step 0 (0.4.0, when to check the factory), Step 1, Step 8, the key
  `approved-v<n>` in Step 7
- create `phiwer/skills/wf-design/references/stopped-build.md`: what the Plan says for it
- change `phiwer/references/jira.md`: the milestone key `approved-v<n>`

### Chunk 5: Let wf-close handle versions, and release 3.2.0
- covers: AC15, AC18, AC19, AC20
- change `phiwer/skills/wf-close/SKILL.md`: Steps 1, 2, 6, 11 and 13
- change `phiwer/skills/wf-init/SKILL.md`: factory 0.4.0
- change `phiwer/.claude-plugin/plugin.json`: version 3.2.0
- change `README.md`: factory 0.4.0; `factory status`; what to do after a stopped build, in the flow and in the part
  on guardrails; versions under Specs

## Alternatives

### A new skill for a stopped build, such as `/wf-resume`
It would keep `/wf-design` shorter and could run on a cheaper model, since most of what it does for the first two
ways on is to explain. It lost because the third way is a design session, so it would have to hand over to
`/wf-design` in the middle, with the git state half changed. The reference file keeps the cost down instead.

### Print the ways on in `factory check`
No new command to learn. But `check` answers "does this spec fit the repo", and on a parked tree the honest
answer is often no: a created file "already exists", a new check "passes already". Making it compare with `HEAD`
would change what it means for a spec that is being written.

### Only correct the factory's texts
The cheapest version, and the user was offered it, since no build has stopped for real. It leaves `/wf-design`
unable to write version 2, which is needed the first time a plan is wrong.

### Let the session fix the code
It has just read the report, so it could. It would bring diffs and test output into the design context, and
`--resume` already gives a builder new attempts at the same work.

### Always keep the merge base, and list what is lost
Smaller change to WF-14's code, but it leaves the person to cherry-pick commits that nobody meant to leave out.

### Let version 2 keep finished chunks
Saves the cost of building them again. The checks and assumptions of version 2 would then be judged on a tree that
already holds part of it, which is why WF-14 decided against it.

## Decisions log
- 2026-12-21, Claude: tried the stopped states in scratch repos; the table under "What goes wrong today" is the result.
- 2026-12-21, user: tier medium; scope `factory status` and both skills; the new branch starts before the first chunk
  commit; the skill runs the git commands after a yes.
- 2026-12-21, Claude: the brief's trial case parks in chunk 1 with nothing committed, so it never reaches the branch
  switch. `wf-18-assets/trial.sh` makes a repo that parks in chunk 2 instead.

- 2026-12-21, goldfish round 1: gaps. Defined the open chunk, how states on branches compare, what tests may rely on,
  the form of the lists, exit codes, and which copy of the context file is written.
- 2026-12-21, goldfish round 2, the last one for this tier: goal and system understood; what it still guessed, it
  guessed right. Wrote down four of those guesses; the rest is wording that is left to the builder.
- 2026-12-21, user: the Problem is right as worded; all findings of critic round 1 are accepted; a second round with the
  git-state lens only.
- 2026-12-21, critic round 1 (general and git-state): 7 majors after merging. Changed: the brought-over files are
  committed, an existing branch gets what it lacks, a half-written spec is resumed, the branch in Step 8, the start
  for recorded chunks, `keep docs/prompts/**`, commits made by the builder. The minor findings are in as well.
- 2026-12-21, critic round 2 (git-state), the last: 2 majors, both fixed: unrelated files before the first build are not
  unfinished work, and the commits that stay behind are kept in a commit message. Also fixed: a detached `HEAD`, any
  recorded chunk, an approved text that was changed, the branch in Step 8, the order of the picks, the old branch.
- 2026-12-21, Claude, residue: (a) if the user goes back to version 1's branch and builds there again after
  `<id>-v2` was made, ledger rows written there later are not brought over, so the token table is too low;
  (b) if chunk code was committed without a progress line and the plan is wrong, version 2 is written on top of it
  and `factory check` reports it, but nothing says why.
- 2026-12-21, user: agrees with the design, and accepts the residue (a) and (b) as known risks.

## Open questions
None
