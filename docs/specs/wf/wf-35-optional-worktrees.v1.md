---
type: Spec
spec_format: 1
id: WF-35
version: 1
---

# Work on a ticket in your own checkout, with a worktree as an option

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
Since WF-23 every ticket is worked on in a git worktree, a second folder beside the developer's checkout. For
one person with one ticket at a time that is more trouble than it is worth. The IDE, the run configurations and
local files such as `.env` do not follow to the other folder, and files that are edited in both folders drift
apart: in WF-26 the same roadmap entry ended up in two checkouts and blocked the close. Developers want to work
on a ticket where they already are, and to ask for a second folder only when they want two tickets side by side.

## Context
**Home.** Every ticket has a home: the checkout that the factory works in for it. `ticket.find` in
`factory/ticket.py` derives it from `git worktree list`, and no file records it: (1) the checkout, the main one
included, that has one of the ticket's branches checked out (`<id>` for version 1, `<id>-v<n>` for a later
version n); (2) else the worktree at the default path `<parent of main>/<main>.worktrees/<id>`; (3) else there
is none. `approve` and `build` need a home that is on one of the ticket's branches. `check`, `status` and
`close` without a home work in the checkout they were started in. So a ticket whose branch is checked out in the
main checkout already works today, in every command.

**Start.** `ticket.start(root, spec_id, log)` returns the home, or creates one: it runs `git worktree prune`,
then `git worktree add` at the default path, on the ticket's highest version branch (local, else at `origin`),
or on a new branch `<id>` at the `HEAD` of `root`, the checkout it was started in. It refuses when
`.factory/config.json` or `.factory/guardrails.json` has uncommitted changes. It is called by `cmd_start` in
`factory/cli.py` and by `design.run` in `factory/design.py`. `factory design` then runs the interactive session
in the home. `/wf-design` and `/wf-close` run `factory start` too, and compare its output with the folder of
their session: the same folder means that the session goes on, another one that it sends the user there.

**Build.** `engine.build` holds a lock file, `<root>/.factory/runs/lock`, while it runs. For each chunk a
builder edits the tree, `run-guardrails.py` checks that only files of the chunk changed, and the `commit` step
commits. A failed scope check goes back to the builder as feedback. The run ends with a build report that
`report.write` commits; when that fails, the report stays in the run's folder and the build prints a warning.
Nothing checks during the run that the checkout is still on the branch it started on. `preflight` refuses
uncommitted files that are not the ticket's design output or work on the open chunk.

**Changed files.** `changed_files` in `factory/common.py` lists every changed, staged and untracked file, without
those that git ignores and those under `.claude/workflow/` and `.claude/worktrees/`.

**The project's own checks** are in `.factory/guardrails.json`: `branch-names`, `script-tests` and
`factory-tests` (all tests under `factory/tests`). AC15 uses the last one by name.

Discovery this comes from: none. The roadmap entry is WF-35 in `ROADMAP.md`.

Earlier specs this builds on, with what each still says that matters here:
- WF-23 (`docs/specs/wf/wf-23-ticket-branch.v2.md`): a ticket's branches and how its home is found still hold.
  Changed by this: the home is a worktree only on request, the factory may switch the developer's checkout, and
  a new branch starts at the default branch and not at `HEAD` (its D12). Its D5, uncommitted files that the open
  chunk lists are work on that chunk, still holds.
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): `factory design` runs the session in the home. Still holds;
  the home may now be the checkout it was started in.

## Plan
`factory start <ID>`, and so `factory design <ID>`, gets two modes. Everything after it finds the home by its
branch, as today.

```
                          has the ticket a home?
                 yes  /                         \  no
        print it, change nothing         worktree wanted?
        (setting and option ignored)     (option, else "worktrees" in the config, else no)
                                          no /            \ yes
                         switch this checkout to          create <repo>.worktrees/<id>
                         the ticket's branch              on the ticket's branch
```

**Which mode.** `--worktree` or `--no-worktree` on the command line decides; without either, the key
`"worktrees"` (true or false) in `.factory/config.json` of the checkout the command runs in; without the key,
false. They are read only when the ticket has no home, so a ticket that is started stays where it is.

**Which branch**, in both modes: the ticket's highest version branch, local, else at `origin` (then a local
branch that tracks it), as today. Else a new branch `<id>` that starts at the tip of the default branch:
`refs/heads/<name>` with the name that `default_branch` in `factory/common.py` gives, else
`refs/remotes/origin/<name>`; when there is no default branch, at `HEAD`. The new branch tracks nothing.

**Checkout mode** works in `root`, the checkout the command was started in, and does this in order. Every refusal
exits 2 and leaves branch, index and files as they were:
1. Refuse when `root` is a worktree that the factory made for a ticket, which is when its parent folder is
   `<parent of main>/<main>.worktrees`. Switching it would take another ticket's home away. The message names
   the main checkout and `--worktree`.
2. Refuse when a build is running in `root`, which is when the lock file exists. The tree is clean between two
   chunks, so the next rule alone would let the switch through. The message names the lock file, to delete if no
   build is running.
3. Refuse when `changed_files(root)` lists anything. The message lists every file and the ways out: commit them,
   move them away, or have git ignore them (`.gitignore`, or `.git/info/exclude` for one person's files).
4. Run `git worktree prune`, since git refuses a branch that a deleted worktree still holds.
5. Run `git switch --no-overwrite-ignore` to the branch, creating it when needed. Without that option git
   silently replaces an ignored file, such as `.env`, when the target branch tracks that path. Git itself refuses
   in the middle of a merge or a rebase; its message is shown.
6. Print the folder on standard output and one line on standard error that says what was checked out before and
   what is now, with the start commit of a new branch:
   `Switched <folder> from main to a new branch wf-35 at d3fafba`, `... to the existing branch wf-35`, or
   `... to wf-35 from origin/wf-35`. For a detached `HEAD` the "from" is its short commit.

**Worktree mode** is today's, with the start point above.

**The second ticket.** With the first one parked, its uncommitted work makes step 3 refuse. With the first one
building, step 2 refuses. With the first one's work all committed, the checkout is switched, and
`factory start <first>` switches back. `--worktree` gives the second ticket its own folder in all three cases.

**A build in a checkout that the developer edits.** This holds for every build, also in a worktree, since `build`
does not know how the ticket was started. The builder cannot tell the developer's edits from its own, so an edit
during a build may be reverted or committed. `factory build` says so before it starts, right after its
"Building ..." line: `Until it ends, do not edit files in <root> or switch its branch.` It does not detect edits.
It does detect a switched branch: `engine.build` records the checked-out ref at its start, and before every step
compares it with the current one. If they differ, the run ends as `parked`, before that step runs, with a message
that names both branches and says to switch back and run `factory build <ID>` again. `report.write` makes the same
comparison before it writes anything: on another branch it renders the report straight into the run's folder and
sets `run.report` and `run.warning`, and does not touch the tree, the index or the ledger file. Its existing way
out for a failed commit does not fit, because that runs `git reset` and would unstage what the developer has staged
on the other branch. The warning is the existing one, with the reason
`the checkout was switched from <branch> to <branch> during the build`. That the kept report then shows the other
branch's `HEAD` is accepted: a later build of the ticket writes a new report. In that case
`cmd_build` leaves out the ways on, whose commands are for the right branch.

**Status.** A ticket that is not checked out anywhere is now normal, because the checkout moved on to another
one. `factory status` then says `Version 1 of WF-1 is on another branch: wf-1` and `Go on there.` When the ticket
has no home and the ref that `factory start` would choose is among the refs with that newer state, the last line
becomes `Go on there: factory start WF-1`. Full refs are compared, not names: when local `wf-1` exists and only
`refs/remotes/origin/wf-1` has the newer state, `start` would choose the local one and not get there, so the line
stays `Go on there.`

**Skills and docs.** They describe a home that is the developer's checkout by default and a worktree on request.
One instruction would be wrong otherwise: in `/wf-design` Step 1, "No new-format spec here, but one on another
branch" stops when the home is the session's folder, but `factory start` may just have switched that folder to
the branch with the spec. It has to look for the spec again first, and go on with it when it is there. The same holds
for the case "A spec exists without a close record": the switch may have brought another version of the file, so
the spec is looked up again after `factory start`.

## Assumptions
- A1 [verified: `factory/ticket.py`]: `find` returns the main checkout when it has one of the ticket's branches,
  and `require_home`, `home` and `start` all go through it.
- A2 [verified: `factory/tests/test_ticket.py`]: approve, build and status work with the ticket's branch in the
  main checkout; `FindTest.test_the_branch_in_the_main_checkout` runs them.
- A3 [verified: a scratch repo with git 2.56.1, 2026-12-25]: `git switch` silently overwrites an ignored file that
  the target branch tracks; with `--no-overwrite-ignore` it exits 1 and changes nothing. It refuses during a merge
  and a rebase also when the tree is clean, and refuses a branch that a deleted, unpruned worktree holds.
- A4 [verified: `phiwer/scripts/run-guardrails.py`]: `changed_files` includes untracked files, and leaves out
  ignored ones and the skills' context files under `.claude/workflow/`.
- A5 [verified: `factory/engine.py`]: the lock file is under the root of the checkout that is built, and the
  run's folder ignores itself, so earlier runs do not make the tree dirty.
- A6 [accepted]: files that git ignores do not stop a start, and a check can depend on them in the developer's
  checkout. If wrong: the check fails in CI, on a fresh checkout.
- A7 [accepted]: a design session that is open for another ticket in the same checkout is not noticed. If wrong:
  the developer switches back with `factory start <the other ticket>`; an uncommitted draft stops the switch.

## Decisions
- D1: the developer's checkout by default over a worktree by default, because one ticket at a time is the usual
  case. This reverses WF-22's "the factory never switches the developer's checkout".
- D2: a config key and an option that overrides it over either alone. The key alone is committed, so one
  person's or one ticket's choice would need a commit; the option alone has to be typed for every ticket by those
  who always want worktrees.
- D3: a new branch starts at the local default branch, in both modes, over the `HEAD` of the checkout. After a
  close the checkout is still on that ticket's branch, and with `--worktree` beside a parked ticket it is on the
  parked one, so `HEAD` would silently stack the new ticket on unmerged work. To stack on purpose, create the
  branch with git; `start` then finds it.
- D4: a start that has to switch needs a tree without changed, staged or untracked files, over letting git carry
  them along, because a check can pass thanks to a file that is not committed. Nothing is stashed for the user.
- D5: a build warns against edits and checks the branch over detecting edits, because the factory cannot tell
  them from the builder's, and over building in a temporary worktree, which brings back the second folder.
- D6: checkout mode switches the checkout it was started in over always the main checkout, because a command that
  switches another folder than the one it runs in surprises. In a ticket's own worktree it refuses.
- D7: a build whose branch was switched parks over switching back by itself, because the developer may have work
  on the other branch by then.
- D8: factory 0.7.0 and plugin 3.5.0; the three skills that check the version require factory 0.7.0.

## Interfaces
- `factory/ticket.py`: `start(root, spec_id, log, worktree=None)`; `worktree` is True, False, or None for the
    config's choice. It reads the config with `workflow.load_config(root)`, always when there is no home (also
  with an option,
  so an invalid config is refused) and never when there is one.
- `factory/cli.py`: `--worktree` / `--no-worktree` on `start` and `design`, with
  `argparse.BooleanOptionalAction`, default None. `design.run(here, spec_id, description, log, worktree=None)`
  passes it on.
- `.factory/config.json`: `"worktrees"`, a boolean, in `factory/schemas/config.schema.json`, and `false` in
  `factory/defaults/config.json`.
- `factory/common.py`, new: `lock_path(root)`, used by `engine.py`, `status.py` and `ticket.py`; and
  `current_ref(root)`, the full ref that is checked out (`git symbolic-ref -q HEAD`) or an empty text when
  detached, used by `ticket.start` (what was checked out before), `ticket.require_branch`, `engine.py`, `report.py`
  and `cli.py`. Never a short form of a branch
  name from git: the check `branch-names` refuses it (GIT-1 in `CLAUDE.md`). Messages show the ref without its
  `refs/heads/`, removed in Python.
- `factory/ticket.py`, new: `next_ref(root, spec_id)`, the full ref of the ticket's highest version branch, local or
  at `origin`, or None; used by `start` and `status.py`.
- `Run.branch`: the ref at the start of the build, set in `engine.build`. `cmd_build` compares it with
  `current_ref(root)` after the
  build to know whether the branch was switched.
- Reuse `default_branch`, `changed_files`, `git`, `default_path`, `checkouts` and `_branches`. Give git full refs
  as start points (`refs/heads/main`), since a tag can have a branch's name.

## Edge cases
- default: refuse with exit 2 and a message that names the path or branch, and change nothing.
- The ticket has a home and the option or the key asks for the other mode: print the home, change nothing.
- An invalid `.factory/config.json`: refused, exit 2, when there is no home; not read when there is one.
- The default path exists but is not a worktree of this repo: refused in both modes, as today (`find`).
- `HEAD` is detached and the tree is clean: checkout mode works, and the line on standard error names the commit
  that was checked out.
- Uncommitted `.factory/config.json` or `.factory/guardrails.json`: worktree mode refuses as today; checkout mode
  lists it with the other files.
- `HEAD` becomes detached during a build: the same as a switched branch; the message says "a detached HEAD".
- The branch is switched after the last step and before the report: the build has passed, and the report is in the
  run's folder with the warning.
- `design` without a terminal: refused before anything is switched, as today.

## Impact
- removed `Your own checkout is never switched`
- changed `factory start` in `phiwer/**`
- changed `ticket.start`

## Out of scope
- Moving a started ticket between a worktree and the checkout.
- Switching back to the default branch, merging or deleting branches after a close; `/wf-close` prints commands.
- Detecting edits during a build, or stashing anything for the user.
- Copying ignored files into a worktree.
- `factory close` starting the close session (WF-29), and clearer output in general (WF-30).
- Migration of worktrees that exist: they stay homes, because their branch is checked out there.
- Updating `ROADMAP.md`, and what is left of WF-24.

## Stop if
- A command other than `start` and `design` needs to know which mode a ticket was started in.
- The change needs another order or kind of steps in the built-in workflow.

## Checks
- checkout-start: `python3 -m unittest factory.tests.test_checkout.StartTest`
- checkout-refuse: `python3 -m unittest factory.tests.test_checkout.RefuseTest`
- mode: `python3 -m unittest factory.tests.test_checkout.ModeTest`
- start-point: `python3 -m unittest factory.tests.test_checkout.StartPointTest`
- build-branch: `python3 -m unittest factory.tests.test_checkout.BuildTest`
- status-start: `python3 -m unittest factory.tests.test_checkout.StatusTest`
- versions: `grep -q '"0.7.0"' factory/__init__.py && grep -q '"version": "3.5.0"'
  phiwer/.claude-plugin/plugin.json`

## Acceptance criteria
- AC1 [new: checkout-start]: When `factory start DEMO-1` runs on a clean `main` without the key or an option, the
  checkout shall be on a new branch `demo-1` at main's commit, only its path shall be on standard output, the exit
  code shall be 0, and `git worktree list` shall still list one checkout.
- AC2 [new: checkout-start]: When local `demo-1` and `demo-1-v2` exist, the checkout shall be switched to
  `demo-1-v2`; when only `origin/demo-1` exists, to a local `demo-1` that tracks it; when a worktree with
  `demo-1` was deleted by hand, to `demo-1`.
- AC3 [new: checkout-start]: From the first start on, `approve`, `build` and `status` for DEMO-1 shall work in that
  checkout, and `factory design DEMO-1` shall run its session there.
- AC4 [new: checkout-start]: When DEMO-1 is committed and checked out, `factory start DEMO-2` and then
  `factory start DEMO-1` shall switch to `demo-2` and back to `demo-1`, with DEMO-1's files as they were.
- AC5 [new: checkout-refuse]: When the tree has a changed, a staged or an untracked file, `factory start DEMO-1`
  shall exit 2, name each file and the three ways out, and leave branch, index and files as they were. A file
  under `.claude/workflow/` or an ignored file shall not stop it.
- AC6 [new: checkout-refuse]: When `.factory/runs/lock` exists in a clean checkout, `factory start DEMO-2` shall
  exit 2, name the lock file and not switch.
- AC7 [new: checkout-refuse]: When an ignored file `.env` exists and the branch `demo-1` tracks `.env`,
  `factory start DEMO-1` shall exit 2 and the file shall keep its content.
- AC8 [new: checkout-refuse]: When `factory start DEMO-2` runs in `<repo>.worktrees/demo-1` in checkout mode, it
  shall exit 2, name the main checkout and `--worktree`, and not switch.
- AC9 [new: mode]: `--worktree` shall create the worktree with the key absent or false, `--no-worktree` shall
  switch the checkout with the key true, and the key true alone shall create the worktree, for `start` and for
  `design`. A value that is not a boolean shall be refused with exit 2.
- AC10 [new: mode]: When DEMO-1 has a home, `start` with either option shall print that home and create or switch
  nothing.
- AC11 [new: start-point]: When a checkout is on another branch with a commit that `main` lacks, or on a detached
  `HEAD`, a new ticket branch shall start at main's commit in both modes; when the repo has no default branch, at
  `HEAD`; when the default branch is only at `origin`, there, without an upstream.
- AC12 [new: build-branch]: `factory build` shall print, before its first step, the line that tells not to edit
  files in the checkout or switch its branch.
- AC13 [new: build-branch]: When the checkout is switched to another branch at the same commit while a builder
  runs, the build shall exit 1 as parked, name both branches, commit nothing on either branch, and keep the
  builder's work in the tree and the report in the run's folder; a file that
    was staged on the other branch shall still be staged. After that file is removed and the checkout is
  switched back, `factory build DEMO-1`
  shall check that work first and finish.
- AC14 [new: status-start]: When DEMO-1's approved spec is only on `demo-1` and the checkout is on `main`,
  `factory status DEMO-1` shall print `Go on there: factory start DEMO-1` and change nothing. When DEMO-1 has a home
  and a newer version is on another branch, it shall print `Go on there.` as today.
- AC15 [unchanged: factory-tests]: With `"worktrees": true`, `start`, `design` and every later command shall work as
  before this change, apart from the start point of a new branch.
- AC16 [new: versions]: The factory shall have version 0.7.0 and the plugin 3.5.0.
- AC17 [manual]: README.md, factory/README.md and the skills describe the developer's checkout as the default and
  the worktree as the option, with the key, both options, the clean-tree rule, the start point and the warning
    about edits during a build. No passage still says that every ticket has its own worktree; the section
  "Upgrading to 3.3.0"
  in README.md says it as history, for that version.
- AC18 [manual]: `/wf-design` Step 1 looks for the spec again after `factory start` when the home is the session's
  folder, in both cases that run it, and goes on with it when it is there.

## Chunks

### Chunk 1: Start a ticket in the current checkout by default
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC11
- change `factory/ticket.py`: the two modes of `start`, the refusals, the start point and `next_ref`;
  `require_branch` uses `current_ref`
- change `factory/cli.py`: the option on `start` and `design`, and their help texts
- change `factory/design.py`: pass the option on
- change `factory/common.py`: `lock_path` and `current_ref`
- change `factory/engine.py`: use `lock_path`
- change `factory/status.py`: use `lock_path`
- change `factory/schemas/config.schema.json`: the key `worktrees`
- change `factory/defaults/config.json`: `"worktrees": false`
- create `factory/tests/test_checkout.py`: StartTest, RefuseTest, ModeTest, StartPointTest
- change `factory/tests/test_ticket.py`: `TicketCase` sets `"worktrees": true`; the start on a detached HEAD
- change `factory/tests/test_design.py`: only where a test depends on the mode or the start point
- note: `TicketCase` in `factory/tests/test_ticket.py` keeps testing worktrees, so its config gets the key; the
  classes of the new file derive from it and take the key out again

### Chunk 2: Park a build whose branch was switched
- covers: AC12, AC13
- change `factory/engine.py`: record the branch, and compare it before every step
- change `factory/report.py`: on another branch, the report goes to the run's folder and nothing else is touched
- change `factory/cli.py`: the line before the build, and no ways on when the branch was switched
- change `factory/tests/test_checkout.py`: BuildTest
- note: a call of `factory/tests/fake_worker.py` can run a shell command, so a test can switch the branch with it

### Chunk 3: Name factory start in the status of a ticket elsewhere
- covers: AC14
- change `factory/status.py`: the last line of `_newer_elsewhere`
- change `factory/tests/test_checkout.py`: StatusTest
- change `factory/tests/test_status.py`: only where a test expects the old line
- change `factory/tests/test_approval.py`: only where a test expects the old line

### Chunk 4: Describe worktrees as an option in the docs and skills
- covers: AC16, AC17, AC18
- change `README.md`: the flow, the command list, the Worktrees section, the line that names the factory version the
  skills need, and a section "Upgrading to 3.5.0": upgrade the factory to 0.7.0; tickets start in the current
    checkout now, and "Upgrading to 3.3.0" is reworded as history; `"worktrees": true` in `.factory/config.json`
  keeps worktrees; those that exist stay in use
- change `factory/README.md`: the command list, "Where a ticket is worked on", the config key, the build's warning,
  and every other place that says "in the ticket's worktree"
- change `factory/__init__.py`: 0.7.0
- change `phiwer/.claude-plugin/plugin.json`: 3.5.0
- change `phiwer/skills/wf-design/SKILL.md`: "The ticket's home", the reason for committing the config first, the
  second look for the spec in Step 1, and factory 0.7.0
- change `phiwer/skills/wf-close/SKILL.md`: "The ticket's home", factory 0.7.0, and in the clean-up of a home that
  is the main checkout `git switch <default branch>` as the first command, with the name from
  `git symbolic-ref refs/remotes/origin/HEAD` without `refs/remotes/origin/`, else `main` or `master`, whichever
  exists; when there is none, today's sentence stays
- change `phiwer/skills/wf-init/SKILL.md`: the introduction, the commands at the end, the reasons that name a new
  worktree, the text about the retired switch in `project-config.json`, and factory 0.7.0
- change `phiwer/skills/wf-clear-context/SKILL.md`: one checkout can hold the files of several tickets
- note: the retired key in `project-config.json` stays retired; the new one is in `.factory/config.json`. In the
  READMEs, write the option before the ID (`factory design --worktree TRA-1 fix it`): Python before 3.12 may not
  accept it between the ID and the description

## Alternatives
### Only a config key, or only an option
The roadmap proposed the key alone. It is committed, so a choice for one ticket would need a commit first, and
the moment to want a worktree is usually when another ticket is parked. The option alone was Claude's proposal:
less to maintain, but those who always want worktrees would type it every time. The user chose both.

### Start a new branch at HEAD, or refuse off the default branch
`HEAD` is what `git switch -c` does and was WF-23's choice, made when the developer's checkout stayed on the
default branch. Refusing is the most explicit, but costs a step for every ticket after the first.

### Build in a temporary worktree
Design in the checkout, build in a worktree that goes away afterwards. It protects the developer's edits, but a
parked chunk is then again in another folder than the IDE, which is the problem this ticket solves.

### Always switch the main checkout
It would make `factory start` do the same from every folder. But it changes a folder that the developer is not
looking at, and someone with a worktree of their own expects the command to act where they are.

## Decisions log
- 2026-12-25, user: tier medium; the key and the option both; new branches start at the default branch; the build
  warns about edits and checks its branch, and does not detect edits.
- 2026-12-25, user (roadmap): a start that switches needs a clean tree, untracked files included.
- 2026-12-25, Claude: the default branch is the start point in worktree mode too (D3), because `--worktree` is
  mostly used while the checkout is on another ticket's branch.
- 2026-12-25, Claude: a scratch repo showed that a plain `git switch` overwrites ignored files; hence
  `--no-overwrite-ignore`.
- 2026-12-25, user: agreed to the problem statement, to the default branch as the start point in both modes (D3),
  and to the risks A6 and A7.
- 2026-12-25, goldfish round 1: goal and current system understood; nine guesses, all settled in the text. The main
  ones: the report on a switched branch touches nothing in the tree or index, `status` compares full refs, the build
  warning is printed in every mode, and `current_ref` comes in chunk 1.
- 2026-12-25, goldfish round 2: ready, no contradictions; eight small guesses, settled in the text.
- 2026-12-25, user: approved the design in the session, without the optional critic.

## Open questions
None
