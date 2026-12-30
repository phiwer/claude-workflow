---
type: Spec
spec_format: 1
id: WF-53
version: 1
---

# Run the project's setup when a ticket's worktree is started

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean

## Problem
A new worktree holds only the files that git tracks, so packages that a project installs inside its folder, such as
`frontend/node_modules`, are missing. A developer or a design session that runs a test there gets a failure although the code is
fine, and has to know what to install. utopia-game works around it by starting its frontend check with `pnpm install`, which helps
only once that check has run, and every other project has to find the same trick. In a workspace every new ticket gets a worktree, so
it happens for each one.

## Context
- **Home.** `factory start <ID>` finds or creates the ticket's home, the checkout of its branch: the developer's own checkout by
  default, or a worktree at `<repo>.worktrees/<id>`. All of it is `start` in `factory/ticket.py`. With a home it logs `already started`
  and returns; without one it calls `_in_worktree` or `_in_checkout`.
- **Callers.** `cmd_start` in `factory/cli.py` prints the returned path on standard output, and nothing else goes there, so that
  `cd "$(factory start X)"` works. `run` in `factory/design.py` starts the session in the returned folder. In a workspace, `start --repo` and
  `design --repo` go through the same two callers. `/wf-design` runs
  `factory start` in a code repo in every session, also when it resumes. `factory design <ID>` in a workspace, without `--repo`, starts no home; its
  session runs `factory start --repo` once per repo, before it writes a spec.
- **Config.** `load_config` in `factory/workflow.py` reads `.factory/config.json` of a folder and validates it against
  `factory/schemas/config.schema.json`, which refuses unknown keys. `start` reads it only when there is no home.
- **Shell.** `shell_argv` in `factory/common.py` gives the argv that runs a command as the project's checks are run: bash, on Windows the
  one of Git for Windows.
- **Terminal.** `foreground` in `factory/session.py` runs a child in the terminal, leaves Ctrl-C to it, and returns its exit code, or
  128 + n for signal n.
- **Lock.** A build holds the file `lock_path(root)` (`factory/common.py`) in its home while it runs.
- **Tests.** `TicketCase` in `factory/tests/test_ticket.py` has a repo whose config asks for worktrees; `DesignCase` in
  `factory/tests/test_design.py` adds a fake session. Both catch `sys.stderr`, not file descriptor 2. A test in `factory/tests/test_docs.py`
  requires every config key in the table "Config keys" of `factory/README.md`.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-23 (`docs/specs/wf/wf-23-ticket-branch.v2.md`): a ticket's home is found from git, and nothing records it. Still holds.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): the developer's checkout by default, worktrees on request, and a home stays
  where it is. Still holds. Changed by this: `start` on an existing worktree reads the home's config and can run a command.
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): `factory design` starts the session in the home. Still holds; a failed setup now
  stops it before the session.

## Plan
The project says what to run, and the factory decides when. `.factory/config.json` gets the optional key `setup`, a shell command such as
`script/setup`.

```
factory start / design
  -> find or create the home          (as today)
  -> home is the main checkout?       yes: done, no setup
  -> read the home's config; "setup"? no:  done
  -> a build holds the home's lock?   yes: say so, skip the setup, done
  -> run the command in the home      exit 0: done; else exit 2, the worktree stays
```

- `start` in `factory/ticket.py` runs these steps after today's code, for a home that it found and for one that it created. So the same
  command is also the way to run it again: after a failure, after a rebase, and in a worktree from before the key existed.
- The command and the files it names are taken from the home's working tree, so a broken script is fixed there and tried again
  without a commit.
- Its standard output and standard error both go to the factory's standard error, live, since an install can take a minute. Its
  standard input is empty, so it cannot wait for an answer. There is no timeout; Ctrl-C ends it and counts as a failure.
- Before it, the factory logs `Setting up <home>: <command>`. After success it logs `Setup done, <n>s`, in whole seconds.
- `check`, `approve`, `build`, `status`, `view` and `close` never run it, and neither does `factory design <ID>` in a workspace without
  `--repo`. There `factory start --repo <name> <ID>` runs it again when needed.
- `/wf-init` proposes a script and the key once, for a project that installs packages inside its folder.

## Assumptions
- A1 [verified: `factory/ticket.py`]: every path to a home that may be created goes through `start`, in a code repo and with `--repo` in a
  workspace.
- A2 [verified: `ROADMAP.md`]: running an install again is cheap: in utopia-game `pnpm install --frozen-lockfile` took 62 s in a new
  worktree and about a second after that.
- A3 [accepted]: the project's setup command is safe to run again. If wrong: each `factory start` repeats its effect in the worktree; the
  README says that it has to be safe.
- A4 [accepted]: the command runs before the developer has looked at the branch, also for a branch from `origin`. `factory design` opens an
  agent session in that same folder anyway, and the command is printed before it runs. If wrong: the project leaves the key out.

## Decisions
- D1: a key in `.factory/config.json` over a line in `AGENTS.md` alone, because code runs the setup before any LLM reads a file.
- D2: at every start of a worktree over only when it is created, because one rule then covers a retry, a rebase and older worktrees,
  without recording anything.
- D3: `start` and `design` only over also before `approve`, `build` and `close`, because a check whose packages can change in a chunk can
  install them itself, as in utopia-game.
- D4: never in the main checkout over every home, because that folder is the developer's own and is set up already.
- D5: a failure stops with exit 2 over a warning, because a home that looks ready but is not is the problem this ticket solves. The
  user accepted that a broken script or a missing network then also stops `factory design` from reopening a ticket.
- D6: a shell command over a path to a script, because the project's checks are written that way too, and a path is a valid command.
- D7: skip the setup while a build runs in the home over refusing, because installing under a running build can break its checks, and
  `start` has to go on printing the path.
- D8: the project's script copies ignored files such as `.env` over a list in the factory's config, because the script can find the main
  checkout through git, and only the project knows what is needed.

## Interfaces
- `factory/ticket.py`: `start` keeps its signature. A private function, for example `_set_up(home, spec_id, log)`, does the steps under Plan
  after "find or create". The main checkout is `checkouts(home)[0]["path"]`, compared with `same_path`.
- `factory/session.py`: `foreground(argv, home, **options)` passes `options` on to `subprocess.Popen`. The setup uses
  `stdin=subprocess.DEVNULL, stdout=2, stderr=2` and `shell_argv(command)`. Do not write a second way to run a child.
- The error, a `FactoryError`, with `commands.factory` for the last line so that it is right in a workspace too:
  ```
  the setup command failed with exit code <n> in <home>: <command>
  The worktree stays. Fix the cause there, then run: factory start <ID>
  ```
- The skipped setup, logged: `A build is running in <home>, so the setup was not run. If no build is running, delete <lock>`
- Schema: `"setup": {"type": "string", "minLength": 1, "pattern": "\\S", "description": ...}`. No default in `factory/defaults/config.json`.

## Edge cases
- default: exit 2 with a clear message, nothing on standard output, and the worktree and its branch stay
- no `setup` key: nothing runs and nothing about it is printed
- the home is the main checkout: nothing runs, and its config is not read when the home existed already, as today
- the home is a worktree that the factory did not make: the setup runs
- an invalid config in an existing worktree: exit 2 with the validation message, where `start` ignored it before
- the script is missing or not executable: the shell's own exit code, 127 or 126, reported as a failure
- the script was never committed: it is not in a new worktree, so the same failure
- the setup leaves changed files that git does not ignore: not looked at; `approve` and `build` name uncommitted files as today

## Impact
None: no name is removed or redefined. The key is new, and without it one thing differs: an invalid config in an existing worktree is refused

## Out of scope
- Any change in utopia-game as part of this build; AC13 tries the result there afterwards. Its frontend check keeps its `pnpm install`, which a chunk that adds a package needs.
- Detecting package managers or lock files in the factory.
- A command of its own such as `factory setup`, a timeout setting, or a record of when the setup last ran.
- Copying ignored files (`.env`) by the factory; WF-24 has what is left of that.

## Stop if
- a test that existed before fails for another reason than the text of a message this spec changes

## Checks
- setup-start: `python3 -m unittest factory.tests.test_setup.StartTest`, timeout 180
- setup-design: `python3 -m unittest factory.tests.test_setup.DesignTest`, timeout 180
- setup-init: `grep -q 'script/setup' phiwer/skills/wf-init/SKILL.md && grep -q '0\.17\.0' phiwer/skills/wf-init/SKILL.md`, timeout 30
- versions: `grep -q '"0.17.0"' factory/__init__.py && grep -q '"version": "4.8.0"' phiwer/.claude-plugin/plugin.json && grep -q 'factory 0.17.0' docs/upgrading.md`, timeout 30

## Acceptance criteria
- AC1 [new: setup-start]: When the committed config has a `setup` command that writes a file, `factory start DEMO-1` with a new worktree
  shall exit with 0, and the file shall be in the worktree and not in the main checkout.
- AC2 [new: setup-start]: When `factory start DEMO-1` runs again, from the main checkout or from the worktree, the command shall run again
  in the worktree. The same shall hold for a worktree that was made before the key was committed on its branch.
- AC3 [new: setup-start]: When the command writes to standard output and standard error, `python3 -m factory start DEMO-1` as a process of
  its own shall print only the worktree's path on standard output, and both texts on standard error.
- AC4 [new: setup-start]: When the command exits with 3, `factory start` shall exit with 2, print nothing on standard output, and name the
  exit code, the command, the worktree and `factory start DEMO-1` on standard error. The worktree shall still exist on branch `demo-1`.
  After the script is corrected in the worktree without a commit, the same command shall exit with 0.
- AC5 [new: setup-start]: When the home is the main checkout, new or existing, the command shall not run, in a repo where it does run for a
  worktree.
- AC6 [new: setup-start]: When the worktree has the lock file of a build, `factory start` shall exit with 0, print the path, not run the
  command and name the lock file on standard error.
- AC7 [new: setup-start]: A `setup` that is empty, only spaces or not a text shall be refused with exit 2 and a message that names `setup`,
  before a worktree is made.
- AC8 [new: setup-design]: `factory design DEMO-1` shall run the command before the session starts. When the command fails, it shall exit
  with 2 and the session shall not start.
- AC9 [new: setup-init]: The skill `/wf-init` shall describe the offer of a setup script and that it needs factory 0.17.0.
- AC10 [new: versions]: The factory shall have version 0.17.0 and the plugin 4.8.0, and the upgrade notes shall name factory 0.17.0.
- AC11 [unchanged: factory-tests]: All other tests of the factory shall still pass, among them that an invalid config is not read when the
  home is the main checkout.
- AC12 [unchanged: script-tests]: All tests of the plugin's scripts shall still pass.
- AC13 [manual]: A person starts a ticket with a worktree in utopia-game, after the build and with this checkout's
  factory, with a committed `script/setup` that runs `pnpm install --frozen-lockfile` in `frontend/` and the key `setup`, and runs `npm test` there at once. The tests run without installing anything by hand.

## Chunks

### Chunk 1: Run the setup command when a worktree is started
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC11, AC13
- change `factory/ticket.py`: `start` runs the setup for a home that is a worktree, and its docstring says so
- change `factory/session.py`: `foreground` passes options on to the child
- change `factory/schemas/config.schema.json`: the key `setup`, with a description
- change `factory/cli.py`: the help of `start` and `design` says that the setup runs in a worktree
- create `factory/tests/test_setup.py`: `StartTest` for AC1 to AC7, on `TicketCase`, and `DesignTest` for AC8, on `DesignCase`
- change `factory/README.md`: the row `setup` under "Config keys"; under "Where a ticket is worked on" a part on the setup: when it runs and
  when not, that it has to be safe to run again, what a failure does, how to run it again, an example script that also copies
  `.env` from the main checkout, that `AGENTS.md` should name the script in one line for people and other agents, and that a check whose
  packages can change in a chunk still installs them itself; correct "Run again, it changes nothing", the sentence that
  `start` prints an existing home and changes nothing, the one on when an invalid config is refused, and the exit codes of `start` and `design`
- note: the example script finds the main checkout with `dirname "$(git rev-parse --path-format=absolute --git-common-dir)"`, and never
  replaces a `.env` that is there.

### Chunk 2: Offer a setup script in /wf-init
- covers: AC9, AC12
- change `phiwer/skills/wf-init/SKILL.md`: in Step 4, after the guardrails, the offer of a setup script as described in the note; in
  Step 4U an item 6 that makes the same offer, and its introduction, since the item does not need `project-config.json`; in Step 7 a line
  `Setup: {command | none | not needed}` under Config, in every mode
- change `phiwer/skills/wf-design/SKILL.md`: where it runs `factory start`: it may run the project's setup, so use the longest timeout that
  the tool allows, and exit 2 can also be a failed setup
- change `phiwer/skills/wf-design/references/several-repos.md`: the same, where it runs `factory start --repo`
- note: the offer is an AskUserQuestion with the header "Setup script", "Yes (Recommended)" and "No". Make it only when the project installs packages inside its folder, such as
  `node_modules` or a virtual environment, the config has no `setup`, and the installed factory is 0.17.0 or later; an older one
  refuses the whole config because of the unknown key, so then name `uv tool upgrade phiwer-factory` instead. Without an installed factory make no offer; Step 0b has printed the install lines. Maven, Gradle, Go and Cargo keep
  packages outside the folder and need no offer. On yes, show a draft of `script/setup` (`#!/bin/sh`, `set -e`, change to the repo's root, the
  install command that respects the lock file), confirm it with "Use it" and "Edit it" as the guardrail
  checks are confirmed, and write it executable. When `script/setup` exists already, show no draft and leave it as it is. Then set only the key `setup` in `.factory/config.json`, creating the file as `{"version": 1, "setup": "script/setup"}` when missing,
  and ask in a question of its own whether to add one line to the rule file that names the script; without a rule file, skip that. The user commits all of it.

### Chunk 3: Document the setup, release 0.17.0 and 4.8.0
- covers: AC10
- change `docs/upgrading.md`: under "Updating" a sentence that the skills of 4.8.0 need factory 0.14.0 or later and that the key `setup` needs
  factory 0.17.0 or later; a section "Upgrading to 4.8.0", with its link in the contents and in the list of what to read when coming from
  an older version (4.7 or earlier reads 4.8.0, 4.6 or earlier also 4.7.0): everyone who works in the repo upgrades the factory before the key is committed, because an older factory
  refuses the config; then add the script and the key, by hand or with `/wf-init`
- change `factory/README.md`: the version in the example of `factory --version`
- change `factory/__init__.py`: 0.17.0
- change `phiwer/.claude-plugin/plugin.json`: 4.8.0
- change `ROADMAP.md`: mark WF-53 as done in the order at the top, as WF-57 is

## Alternatives
### Only when the worktree is created
The simplest rule, and the one the roadmap had. After a failure, a rebase or in an older worktree the developer would run the script by hand,
in a folder that they otherwise never have to visit. It lost because running it again costs about a second.

### Before every run of the checks too
Always fresh, also when a chunk adds a package. It lost because it touches four more commands, and a check can install by itself.

### Run it again only when the lock file changed
Saves the second, but the factory would have to know lock files and record what it saw. It knows no package manager on purpose.

### Leave it to the checks
utopia-game does this now, and it works for a build. It does nothing before the first check, and each project has to find it.

### Go on with a warning when the setup fails
It would let someone without a network reopen a design. It lost because the failure would then surface later, as a failing test.

## Decisions log
- 2026-12-30, user: the project owns its setup script and the factory runs it (roadmap).
- 2026-12-30, Claude: since the same day utopia-game's one frontend check starts with `pnpm install`, so the need is smaller than when the ticket
  was written. The user still wants it built.
- 2026-12-30, user: medium; the setup runs at every start of a worktree (D2).
- 2026-12-30, Claude: a start during a build skips the setup (D7), which follows from running it at every start.
- 2026-12-30, Claude: the goldfish found the spec ready, with 8 small guesses and 3 inconsistencies. All are settled in the text: the texts
  of the offer in `/wf-init`, what a workspace does, what Impact says about an invalid config, and when AC13 is done.
- 2026-12-30, user: approved the design in the session, with the problem statement and the accepted risks A3 and A4.

## Open questions
None
