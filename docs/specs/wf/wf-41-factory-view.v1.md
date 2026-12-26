---
type: Spec
spec_format: 1
id: WF-41
version: 1
---

# Open the spec in the person's own viewer with factory view

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
Reviewing the spec is the person's most important step, but the factory only shows it as a path in a terminal. To
read it properly you look up the file, in the checkout or in a worktree, and open it by hand in the viewer you like.
That happens for every ticket, at the moment when your attention should be on the content.

## Context
All code is in `factory/`, standard library only, for Python 3.10 and later on Linux, macOS and Windows.

- A ticket's **home** is the checkout that has its branch: the developer's own checkout or a worktree.
  `ticket.home(root, target)` returns it, else `root`, the checkout the command was started in. `check` and `status`
  use it, `check` through `cli._home(args)`. `ticket.target_in(home, target)` keeps a path inside the home and turns
  any other path into its ticket ID.
- `contract.find(root, spec_dir, target)` returns the repo-relative path of a spec: for an ID its highest version, for
  a path that file. It does not parse the spec, so it also finds a half-written draft. It raises `FactoryError` when
  there is none. `cli.main` prints a `FactoryError` as `factory: <message>` and exits with 2.
- `status._newer_elsewhere(root, config, spec_id, branch)` returns a text when another branch has a higher version of
  the spec, or a newer build of the same version, and an empty text otherwise. The text names the branches, and its
  last line is `Go on there: factory start <ID>` when that command would get there, else `Go on there.`. It uses
  `_state`, which reads the version from the names of the specs and of the build reports.
- `approval.approve` runs the spec's checks, prints a summary, and asks `Approve this spec? Nothing can change it
  afterwards. [y/N, d for details]`. `d` prints the details and asks again, then with `[y/N]`. After `y` it compares
  the hash of the file with the text that it checked, and stops with exit 2 and `<doc> changed meanwhile; nothing is
  approved. Run approve again` when they differ. `_ask` asks, for this question and for `Run them now?`.
- `session.interactive()` says whether standard input and output are both a terminal. `session.foreground(argv, home)`
  runs a program that shares the terminal, waits for it, lets Ctrl-C go to it, and returns its exit code. It raises
  `FactoryError` with `cannot start <program>: ...` when the program cannot be started.
- `factory/tests/fake_session.py` is a stand-in program for tests: it writes its arguments and its folder to a file,
  and exits with a code that the test chooses. The base classes of the tests, `TicketCase` in `test_ticket.py` (a repo
  with worktrees) and `FixtureCase` in `test_approval.py`, make a repo in a temporary folder.
- `/wf-design` (`phiwer/skills/wf-design/SKILL.md`) asks in its Step 7 whether the person agrees with the spec, with
  the tool AskUserQuestion. The person then runs `factory approve` in a terminal.

What was tried on 2026-12-26, on Fedora with GNOME and Obsidian 1.16.2 as the default program for `.md`:
`xdg-open <path>` on a spec in `claude-workflow.worktrees/`, which is outside every Obsidian vault, returned at once
with exit 0, and Obsidian showed the spec. For a file that does not exist `xdg-open` exits with 4.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-23 (`docs/specs/wf/wf-23-ticket-branch.v2.md`) and WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): how a
  command finds a ticket's home, and what `status` says about another branch. Still holds.
- WF-30 (`docs/specs/wf/wf-30-clear-output.v1.md`): the summary and the last question of `approve`. Changed by this:
  the question also offers `o`.
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): a program that shares the terminal. Still holds; its
  `foreground` is reused.

## Plan
A new module `factory/viewer.py` opens one file, and three places use it: the new command `factory view`, the last
question of `factory approve`, and the design session, which runs the command.

```
factory view <ID> ──► find the spec ──┐
factory approve: "o" ─────────────────┼──► viewer.show(path, home) ──► FACTORY_VIEWER, if set
/wf-design, Step 7 ─► factory view ───┘                           └──► the system's program for .md files
```

**1. `factory view <ID or path>`.** It works in the ticket's home, else in the current checkout, and opens the highest
version of the spec, or the file that a path names. It never switches a branch and changes no file. It does not
validate the spec, so a draft opens too. The absolute path goes to standard output, before anything is opened, and
everything else to standard error:

```
$ factory view WF-41
/repo/docs/specs/wf/wf-41-factory-view.v1.md
Opened with the system's program for .md files
```

When only another branch has the spec, or a higher version of it, it opens nothing and exits with 2:

```
factory: Version 1 of WF-41 is on another branch: wf-41
Go on there: factory start WF-41
```

A newer build of the same version on another branch does not matter here, because the text of the spec is the same.

**2. The viewer.** Without a setting it is what the system opens `.md` files with: `xdg-open` on Linux, `open` on
macOS, `os.startfile` on Windows. The environment variable `FACTORY_VIEWER` names another one, as a command. It is
personal, so it is not in the committed `.factory/config.json`.

- The command is split into arguments as a shell does, with quotes and without comments, but no shell runs it. On Windows a backslash is an
  ordinary character. `{path}` becomes the absolute path; when no argument contains `{path}`, the path is added as the
  last argument. Examples: `code`, `less`, `open -a Obsidian {path}`.
- In a terminal the command shares it, and the factory waits until it ends, as git does with an editor. So `less`
  works, and a window program that does not return by itself holds the terminal until it is closed.
- Without a terminal, as in the design session, the command is started with standard input, output and error all on
  `subprocess.DEVNULL`, and with `start_new_session=True`, which has no effect on Windows; no other flags are needed
  there. The factory waits for at most 3 seconds, only to notice a command that fails at once. A command that a signal
  ended has the exit code 128 + n, as in `foreground`.
- As the system's default, `xdg-open` and `open` are always started in that second way. In the setting they are a
  command like any other.
- Where there is no desktop and no setting, nothing is opened. The path is printed already, and a line on standard
  error says why. The exit code is 0. There is no desktop on Linux when neither `DISPLAY` nor `WAYLAND_DISPLAY` is
  set, and on macOS and Windows when `SSH_CONNECTION` is set. An empty variable counts as not set, and any other
  system counts as Linux. With a setting the command is always run.

| What happened | Text | Exit code of `view` |
|---|---|---|
| Opened by the system | `Opened with the system's program for .md files` | 0 |
| Opened by the setting | `Opened with FACTORY_VIEWER` | 0 |
| No desktop | `No desktop here, so nothing was opened. To read it in the terminal, set FACTORY_VIEWER to a program such as less` | 0 |
| The program ended with another code than 0 | `factory: <program> ended with exit code <n>` | 2 |
| The program cannot be started | `factory: cannot start <program>: <reason>` | 2 |
| The setting cannot be split, such as an open quote | `factory: FACTORY_VIEWER is not a usable command: <reason>` | 2 |
| Windows cannot open the file | `factory: cannot open <path>: <reason>` | 2 |

**3. `o` in `factory approve`.** The last question offers it at every turn; `d` disappears once the details are on the
screen, as now:

```
Approve this spec? Nothing can change it afterwards. [y/N, d for details, o to open it] o
/repo/docs/specs/wf/wf-41-factory-view.v1.md
Opened with the system's program for .md files

Approve this spec? Nothing can change it afterwards. [y/N, d for details, o to open it]
```

All of this goes to standard output, the path before anything is opened, with an empty line before the next question
in every case.
When the viewer fails, `approve` prints `Could not open it: <message>` in place of the text and asks again, without
ending. When the person
changed the file in the viewer and answers `y`, the existing comparison of the hash refuses: nothing is approved, and
`approve` has to run again. `Run them now?` stays as it is.

**4. The design session.** In Step 7 of `/wf-design`, the question whether the person agrees gets a choice to open the
spec first, each time it is asked. The session then runs `factory view {TICKET}`, passes on what the command printed, the path included, and asks again.
It does so whether the spec was opened, there is no desktop, or the command failed with exit 2.
Comments go straight back into the session. Because the person may have edited the file in the viewer, the session
reads the spec again after every answer that follows an opening, before it does anything else with it. When the text
changed, it says in a line or two what changed. The edits are the person's own, so a yes covers them, unless the
session sees a problem in them: then it says so and asks again.

## Assumptions
- A1 [verified: `factory/approval.py`]: after `y`, `approve` compares the file's hash with the text it checked, so a
  change made in the viewer is never approved unchecked.
- A2 [verified: `factory/contract.py`]: `find` does not parse the spec, so a draft is found.
- A3 [accepted]: on Windows `os.startfile`, and on macOS `open`, open an `.md` file with the program that is set for it.
  Only Linux was tried. If wrong: the error is shown with exit 2, the path is printed, and `FACTORY_VIEWER` helps.
- A4 [accepted]: a viewer that fails does so within 3 seconds. If wrong: the text says `Opened with ...`, and the path is
  on the screen.
- A5 [accepted]: Obsidian opens a file outside its vaults, as version 1.16.2 did. If wrong: in an older version it may
  not, so the documentation names 1.16.2 as the version that was tried.

## Decisions
- D1: refuse a spec that is only on another branch over opening a temporary copy of it, because edits in a copy would
  be lost, and `factory start` gets the person to the real file.
- D2: an environment variable over a key in `.factory/config.json`, because the viewer is personal and that file is
  committed.
- D3: a setting that is always a command, over one that can also be a link such as `obsidian://open?path=...`, because the system's default already
  opens Obsidian, and by its code Obsidian answers `Vault not found` to a link for a file outside every vault, such as
  one in a worktree.
- D4: wait for a command from the setting over never waiting, because a viewer in the terminal cannot work otherwise.
- D5: refuse after a change in the viewer over checking again inside `approve`, because that is what `approve` does
  already, and changed check commands need a new yes before they run.
- D6: only the spec over also the build report and the close record, because `status` and `close` name those paths, and
  nobody has asked to review them this way.
- D7: factory 0.11.0 and plugin 4.2.0, and the skills need factory 0.11.0, because Step 7 of `/wf-design` runs the new
  command.

## Interfaces
- `factory/viewer.py`:
  - `show(path, home) -> str`: opens the absolute path `path` and returns the text of the table for exit code 0. Raises
    `FactoryError` for the other rows, with the message after `factory: `. The command runs in the folder `home`. It
    reads the setting and the environment itself, and prints nothing.
  - `command(setting, path, windows) -> list[str]`: the setting as arguments, with the path in it.
  - `has_desktop(platform, env) -> bool`: `platform` as in `sys.platform`, `env` a mapping such as `os.environ`.
- `viewer.show` uses `session.interactive` and `session.foreground`. It looks the program up with `shutil.which`, which
  finds `code.cmd` for `code` on Windows, and uses the name as it is when that finds nothing.
- `<program>` in a message is the program as it was started: what `shutil.which` found, else the name. So the messages
  of `foreground` need no change.
- The absolute path is `os.path.normpath(os.path.join(<home>, <what contract.find returned>))`.
- `status.newer_version(root, config, spec_id) -> str`: the text of `_newer_elsewhere` for specs alone, without build
  reports. It finds the current branch itself, with `_branch`. `_newer_elsewhere` and `_state` get a parameter for it; what `status` prints does not change.
- `cli.cmd_view(args)`: a valid ID, in upper or lower case, goes through `newer_version` first, then `contract.find`; a path inside the home goes to
  `contract.find` alone, and so does an invalid ID, for its message.
- `approval._ask` returns `open` for the answer `o`, when the question offers it.

## Edge cases
- default: in `view`, open nothing, change nothing, say why on standard error, exit with 2. `approve` goes by part 3
  of the Plan.
- the setting is empty or only white space: as if it were not set.
- `{path}` more than once, or inside an argument (`--file={path}`): each is replaced. A path with spaces stays one
  argument.
- `~` and `$HOME` in the setting: not expanded, because no shell runs it.
- the home has version 1 and another branch has version 2: `view <ID>` refuses and names that branch, in the words of
  `status`; `view <path of version 1>` opens version 1.
- a closed ticket after the merge, without a home: the spec in the current checkout opens.
- a path to a spec outside the home counts for its ID only, as with the other commands.
- no spec on any branch, an invalid ID, a doc in the old format: the message of `contract.find`.
- a build is running: `view` works, because it changes nothing.
- `o` is not offered by `Run them now?`; there it counts as no, as now.
- `approve --yes` asks nothing, so it opens nothing.
- `O` counts as `o`.
- the viewer in `approve` ends with an error several times: each time the message and the question again.

## Impact
- changed `_ask` in `factory/**`
- changed `_newer_elsewhere` in `factory/**`
- changed `d for details` in `factory/**`
- removed `Version below 0.9.0`
- removed `0.10.0` in `factory/**`

## Out of scope
- Links such as `obsidian://`, and any other setting for Obsidian.
- Opening the build report or the close record, or a `--print` option.
- Opening the spec without being asked, in `approve` or in the design session.
- A check of the spec inside `view`, and a second round of checks inside `approve`.
- The entry of WF-41 in `ROADMAP.md`: the close session updates it.

## Stop if
- `status` would print something else than before.
- A test would start a real viewer.

## Checks
- viewer: `python3 -m unittest factory.tests.test_view.ViewerTest`
- view: `python3 -m unittest factory.tests.test_view.ViewTest`
- approve-open: `python3 -m unittest factory.tests.test_view.ApproveTest`
- versions: `python3 -m factory --version | grep -qF 'factory 0.11.0 ' && grep -qF 'Version below 0.11.0' phiwer/skills/wf-design/SKILL.md && grep -qF 'Version below 0.11.0' phiwer/skills/wf-init/SKILL.md && grep -qF '"version": "4.2.0"' phiwer/.claude-plugin/plugin.json`

## Acceptance criteria
- AC1 [new: viewer]: `viewer.command` shall return `["code", P]` for `code`, `["open", "-a", "Obsidian", P]` for
  `open -a Obsidian {path}`, `["my viewer", "--file=P"]` for `"my viewer" --file={path}`, with `P` a path that has a
  space, and on Windows keep the backslashes of `"C:\Program Files\x.exe" {path}`.
- AC2 [new: viewer]: `viewer.has_desktop` shall be false on `linux` without `DISPLAY` and `WAYLAND_DISPLAY` and true with
  either, and on `darwin` and `win32` false with `SSH_CONNECTION` and true without it.
- AC3 [new: viewer]: Without `FACTORY_VIEWER`, or with only white space in it, `viewer.show` shall open the path with
  `xdg-open` on Linux, `open` on macOS and `os.startfile` on Windows, each replaced by a stand-in in the test. Without a
  desktop it shall start nothing and return the text of the table.
- AC4 [new: viewer]: With `FACTORY_VIEWER` in a terminal, `viewer.show` shall run the command in the home, wait for it,
  and return `Opened with FACTORY_VIEWER`, also without a desktop. Without a terminal it shall return while a command that
  keeps running still runs.
- AC5 [new: viewer]: A command that ends with exit code 3, in a terminal and without one, a program that does not exist,
  and a setting with an open quote shall each raise `FactoryError` with the message of the table.
- AC6 [new: view]: When the home is a worktree, `factory view DEMO-1` in the main checkout shall print only the absolute
  path of the highest version in the worktree on standard output, open that file, and exit with 0. A spec that cannot
  be parsed shall open too. Branches, `HEAD` and the status of both checkouts shall be the same afterwards.
- AC7 [new: view]: When no checkout has the ticket's branch and the current checkout has the spec, `view` shall open that
  one. When only the branch `demo-1` has it, `view` shall exit with 2, open nothing, and name the branch and
  `factory start DEMO-1`. The same shall hold for a higher version on another branch, while a path to the lower version
  opens it. A newer build of the same version on another branch shall not stop `view`.
- AC8 [new: view]: When the viewer fails, `view` shall exit with 2 with the path on standard output and the message on
  standard error; without a desktop it shall exit with 0 with the path and the text.
- AC9 [new: approve-open]: When the answer to the last question of `approve` is `o`, it shall open the spec, print its
  absolute path and the text, and ask again, without running a check again. The prompt shall be
  `[y/N, d for details, o to open it]` and, once the details are shown, `[y/N, o to open it]`. `y` then approves.
- AC10 [new: approve-open]: When the viewer fails, `approve` shall print `Could not open it: ` with the message and ask
  again. When the spec changed after `o`, `y` shall exit with 2 with `changed meanwhile; nothing is approved` and write
  no approval.
- AC11 [unchanged: factory-tests]: What `status` prints, and `Run them now? [y/N]`, shall stay as they are.
- AC12 [new: versions]: The factory shall be 0.11.0 and the plugin 4.2.0, and `/wf-design` and `/wf-init` shall refuse a
  factory below 0.11.0.
- AC13 [manual]: A person runs `factory view` on a real ticket in a terminal, and `factory approve` with `o`. The spec
  opens in their viewer, and the question comes back.
- AC14 [manual]: A person reads Step 7 of `phiwer/skills/wf-design/SKILL.md`. It offers to open the spec, runs
  `factory view`, asks again, and reads the spec again after the answer that follows.
- AC15 [manual]: A person reads the changed passages of `README.md` and `factory/README.md`. They show the command, the
  exit codes, `o`, and `FACTORY_VIEWER` with examples, and say that Obsidian as the default program needs no setting.

## Chunks

### Chunk 1: Add factory view, which opens the spec in a viewer
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8
- create `factory/viewer.py`: `show`, `command` and `has_desktop`, as in Interfaces
- change `factory/cli.py`: `cmd_view` and the subcommand `view`, listed after `status`
- change `factory/status.py`: `newer_version`, and the parameter of `_newer_elsewhere` and `_state`
- create `factory/tests/test_view.py`: `ViewerTest` and `ViewTest`
- note: no test may start a real viewer or depend on the desktop of the machine: every test sets or clears
  `FACTORY_VIEWER`, `DISPLAY`, `WAYLAND_DISPLAY` and `SSH_CONNECTION` itself, and uses `fake_session.py`, a short inline
  `sys.executable -c` program or a mock. The tests also run on macOS and Windows in CI. The 3 seconds are a constant of
  the module, so that a test can shorten them.

### Chunk 2: Offer o in factory approve, to open the spec
- covers: AC9, AC10
- change `factory/approval.py`: `_ask` and the loop around the last question
- change `factory/tests/test_view.py`: `ApproveTest`
- change `factory/tests/test_output.py`: the prompts in the tests of `d` and `--details`

### Chunk 3: Offer the viewer in wf-design, and release 0.11.0 and 4.2.0
- covers: AC12, AC13, AC14, AC15
- change `phiwer/skills/wf-design/SKILL.md`: Step 7 as in part 4 of the Plan, and the minimum version in Step 0
- change `phiwer/skills/wf-init/SKILL.md`: the minimum version in Step 0b, in both places
- change `phiwer/.claude-plugin/plugin.json`: version 4.2.0
- change `factory/__init__.py`: version 0.11.0
- change `factory/README.md`: `view` in the command list, the exit codes and the paragraph on which commands work in the
  home; `o` in the paragraph on approving; a short section on the viewer with `FACTORY_VIEWER`, examples and Obsidian;
  `viewer.py` under Code; the version in the example of `--version`
- change `README.md`: a row for `factory view` in the table of The flow, the command in the list under Factory, one
  sentence on `FACTORY_VIEWER` with a link to `factory/README.md`, and `The skills of 4.2.0 need factory 0.11.0 or later`
  in place of the sentence on 4.0.0; the section Upgrading to 4.0.0 stays as it is

## Alternatives
### Open a copy of a spec that is on another branch
Handy to read a colleague's spec without leaving your ticket. But edits in the copy are lost, and the person cannot see
that it is a copy.

### A link in the setting
`FACTORY_VIEWER='obsidian://open?path={path}'` was chosen first, with the path encoded for a link. The test of
2026-12-26 showed that it is not needed, and Obsidian's code shows that it fails for a worktree outside the vaults.

### One Obsidian vault on the folder that holds the repo and its worktrees
Proposed in the roadmap. Not needed, because Obsidian opens a file outside its vaults, and such a vault indexes every
other project in the folder.

### Check again inside approve after a change
Saves typing the command again. It needs a loop around the checks, and a new yes when the check commands changed.

### Never wait for the viewer
One rule for every viewer, but `less` and `glow` cannot work.

## Decisions log
- 2026-12-26, user: tier medium; refuse a spec that is only on another branch; a personal environment variable;
  refuse after a change in the viewer.
- 2026-12-26, user: the problem is right as stated; wait for the viewer in a terminal.
- 2026-12-26, Claude: tried `xdg-open` with a copy in the worktrees folder, with the user's consent. The user saw the
  spec in Obsidian.
- 2026-12-26, user: a command only, no link, after that test.
- 2026-12-26, Claude: only the spec, not the build report or the close record (D6). Put to the user, who raised no
  objection.
- 2026-12-26, Claude: `factory check WF-41 --run-checks` exits 0.
- 2026-12-26, goldfish round 1: GAPS, 11 small guesses and 2 contradictions. Claude settled those that matter in the
  text: the streams of a viewer without a terminal, Step 7 after a failure or an edit, and `<program>` in messages.
- 2026-12-26, goldfish round 2: READY, 9 small guesses. Claude settled those that a reader could take in two ways.
- 2026-12-26, user: agreed with the design.

## Open questions
None
