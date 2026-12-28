---
type: Spec
spec_format: 1
id: WF-51
version: 1
---

# Run every factory command from the workspace, without the ticket's folder

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
A developer who works on a ticket in several repos starts in one folder, the workspace, but cannot stay there. To approve,
build, view or close a spec they first have to find the ticket's folder in the right repo and go to it; the plan of OPS-15
sent them to three folders. Inside one repo this is not needed, because every command finds the folder by the ticket's ID.
The design session there is also not told how to find the ticket's roadmap entry, which is in one of the code repos.

## Context
**The home.** A ticket is worked on in a checkout of its own branch, its home: the developer's main checkout, or a worktree at
`<main checkout>.worktrees/<id>`. `ticket.find` in `factory/ticket.py` finds it from git, given any checkout of the repo.
`ticket.home` gives the home or, without one, the checkout it was given; `ticket.require_home` refuses without one. So in a
code repo each command works in every checkout.

**The workspace** (WF-45, `factory/workspace.py`) is a git repo beside the code repos, with `.factory/repos.json`: name to `url`,
`for` and `alsoCalled`. The name is also the folder beside the workspace. There, `factory design` runs one session for all
repos, and `factory status` prints a block per repo that has a home for the ticket, under
`== <name>: run its commands in <home>`. `cmd_check`, `cmd_start`, `cmd_approve`, `cmd_build`, `cmd_view` and `cmd_close` in
`factory/cli.py` call `_refuse_in_workspace`, which calls `workspace.refuse` and ends with exit 2.

**Printed commands.** Messages name the next command as `factory <command> <ID>`. Others are git commands that only work in
the right folder: the ways on after a stopped build (`ways_on` in `factory/status.py`, `advice` in `factory/progress.py`),
which start with `In <home>:` when the command was started elsewhere, the command that records a chunk
(`progress.record_command`, printed by the step `preflight` in `factory/steps.py`), and the clean-up after a close
(`after_merge` in `factory/close_session.py`).

**The skill.** In a workspace, `/wf-design` follows `phiwer/skills/wf-design/references/several-repos.md`. It runs every command
as `cd "<home>" && factory ...`, and has the session write a folder on each line of Order in the ticket's `notes.md`.

**The roadmaps** are in the code repos, such as `ROADMAP.md` in server-provisioning. A repo's git-ignored
`.claude/workflow/project-config.json` names the file as `roadmapFile`. The prefix of an ID does not tell the repo: in some
teams it names the team.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-45 (`docs/specs/wf/wf-45-several-repos.v1.md`): the workspace, the list, `design` and `status` there. Changed by this: its
  part 5 (the six commands refuse) and D4 (the folder decides, no option `--repo`) no longer hold, and the headings of
  `status` change.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): the current checkout or a worktree as the home. Still holds in a code
  repo. With `--repo` in a workspace it is always a worktree.
- WF-29 (`docs/specs/wf/wf-29-factory-close.v1.md`) and WF-41 (`docs/specs/wf/wf-41-factory-view.v1.md`): `close` and `view`.
  Still hold.

## Plan
In a workspace, a command for one repo first chooses the repo. From there it does exactly what it does when it is started in
the main checkout of that repo. Nothing changes for a command that is started in a code repo, except how it prints git
commands for another folder.

```
factory build OPS-15, in the workspace
   |
   |-- --repo given?                      yes --> that repo
   |-- repos where OPS-15 has a home with a spec:
   |      none     --> refuse, name --repo
   |      one      --> that repo
   |      several  --> refuse, one ready command per repo
   v
"OPS-15: server-provisioning" on standard error, then as in that repo
```

**1. The choice,** for `check`, `approve`, `build`, `view` and `close` in a workspace, as in the diagram. A repo of the list whose
folder is missing does not count. "Has a spec" means that `contract.versions` finds a version in the home, approved, closed or
neither; the home may be the main checkout. The first line on standard error is `<ID>: <name>`, the ID in
capitals, also with `--repo`; `cli` prints it right after the choice, before any later refusal. The commands of part 2 do not
print it. When several repos have a spec, the command changes nothing, and its message has one
line per repo: the command with the options that the user gave, and `--repo <name>`.

**2. The other commands** in a workspace:
- `factory status <ID>` is as today, a block per repo with a home. With `--repo` it is what `factory status` prints in that
  repo, with that exit code. The heading of a block becomes `== <name>: <home>`.
- `factory start <ID>` needs `--repo`, because it creates something. The refusal shows
  `factory start --repo <name> <ID>`, with `<name>` as it stands here, and the names of the list. It always creates a worktree when the ticket has no home, whatever the repo's config says.
- `factory design <ID> [description]` is as today, one session for all repos. With `--repo` it is `factory design` of that
  repo, in a worktree when the ticket has no home.
- `--worktree` is allowed with `--repo` and changes nothing; `--no-worktree` is refused. Without `--repo`, `design` refuses both as
  today, and its message names `factory start --repo <name> <ID>` as what the session runs.

**3. Printed commands work where the developer is.** When a command was started in a workspace, every `factory` command that it
prints for the person has `--repo <name>`, also when there is only one repo: such a line stays right when a second repo gets a
spec. When it was started in another folder than the one a printed git command is for, also in a code repo, the command is
`git -C <folder> ...`. Paths stay in the text as information.

| Where | Started in that folder, as today | Started elsewhere |
|---|---|---|
| the ways on | git commands as they are | `git -C <home> ...`, and `The files are in <home>.` instead of `In <home>:` |
| recording a chunk | `git commit ...` | `git -C <home> commit ...` |
| the clean-up after a close, which is for the main checkout | `After the merge, in <main>:` | `After the merge:`, with `git -C <main> ...`; also when `close` was started in a home that is a worktree |
| its line without a default branch | `(first switch this checkout to ...)` | `(first switch <main> to ...)` |

`--repo` is always the first argument after the command, before other options and the ID:
`factory design --repo five-forks OPS-15 "Delete deploy/"`. With the ID first, Python 3.10 refuses the description.

Only whole commands with an ID change. Prose stays as it is: "here" and "there", "with git cherry-pick", "its checks run in
factory approve". When the ticket has no home, the git commands of the ways on are for the checkout that `status` reads, and the
line `The files are in ...` is left out, as `In <home>:` is today.

Text for a session or a committed file has no `--repo` and no `-C`: the prompt of the close session, and the reason in a
build report. The end of a build prints that reason as `Why:`, and it stays plain there too.

**4. The skill.** `several-repos.md` runs `factory` commands in the workspace with `--repo <name>`, and git with
`git -C "<home>"`. It finds the ticket's roadmap entry by the exact ID: it searches a `ROADMAP.md` at the root of the workspace, if
there is one, and the roadmap of each repo of the list. That is the `roadmapFile` in
`<main checkout>/.claude/workflow/project-config.json`, a path from the repo's root, else a `ROADMAP.md` there. A heading with
the whole ID is the entry, so OPS-1 does not find OPS-15. It is read as step 2 of that file says: from the
default branch when the checkout is on another one. With none, the user's description is enough, for example for a
ticket in Jira; with several, it asks the user.

Order in `notes.md` names a repo and a command that can be pasted in the workspace. No line says to go to a folder; the lines
for a commit, a merge and the removal of a worktree or branch have the path inside `git -C <folder> ...`. A step that no command
does, such as applying a change on a host, stays prose. Other commands of the session itself may still use `cd`. Two examples of its lines:

```markdown
1. [ ] server-provisioning: `factory approve --repo server-provisioning OPS-15`
7. [ ] five-forks, after 6: `factory design --repo five-forks OPS-15 "Delete deploy/ and docker-compose.yaml"`
8. [ ] five-forks, after 7: `git -C ~/sources/five-forks.worktrees/ops-15 commit -a -m "OPS-15 Delete the deploy files"`
```

## Assumptions
- A1 [verified: `factory/cli.py`]: the commands get their folder only from `repo_root(os.getcwd())`, so starting them from another
  folder means replacing that value.
- A2 [verified: `factory/ticket.py`]: `start` with `worktree=True` leaves the main checkout as it is.
- A3 [accepted]: `git -C <folder> stash push -u -- ':(literal)<path>'` takes the path relative to `<folder>`. Tried 2026-12-28 with
  the installed git. If wrong: print the paths absolute.
- A4 [accepted]: Python 3.10 refuses `factory design OPS-15 --repo five-forks "text"`, and 3.12, 3.13 and 3.14 accept it. With
  the option first, all accept it. Tried 2026-12-28. If wrong: nothing breaks.
- A5 [verified: `factory/progress.py`]: the texts of `progress.advice` and `progress.record_command` get into no committed file.
  They are printed by `status`, the end of a build and `preflight`, and in the errors of `progress.read`, also from `check`,
  `approve` and the validation after `design`. A build that stops in `preflight` writes no report.

## Decisions
- D1: with several specs and no `--repo`, stop and list, over a repo that the prefix of the ID names, because in some teams
  the prefix names the team and not a repo.
- D2: only a repo where the ticket has a home with a spec counts, over any repo that has the spec, because one that is merged
  and cleaned up would else stand in the way of the one that is still open.
- D3: a search for the exact ID over ticket prefixes in `.factory/repos.json`, because it works for every prefix and nobody has
  to keep a list true.
- D4: a search in the workspace and in every repo over one fixed place for roadmaps, because where the roadmap of a ticket in
  several repos belongs is not decided. This ticket moves none.
- D5: `start` always needs `--repo` over using the only repo with a home, because it creates a branch and a worktree.
- D6: always `--repo` in the commands printed in a workspace over only where it is needed, because a pasted line then never
  runs in another repo.
- D7: `git -C <folder>` over new commands for commit, merge and clean-up, because those are a ticket of their own.
- D8: the place where a command was started is kept once per run in `factory/commands.py`, over a parameter through every
  function that can raise a message, because more than ten functions would carry it only to pass it on.
- D9: factory 0.13.0 and plugin 4.4.0, and the skills need factory 0.13.0, because `/wf-design` uses `--repo`.

## Interfaces
- `factory/commands.py`, new:
  - `started_in(here, repo=None)`: a context manager that sets the place for the code inside it and restores the one before.
    `here` is the root of the checkout that the command was started in, or None; `repo` is a name of the list, only in a
    workspace. `cli.main` opens one around each command, so that nothing is left over between two calls in one process. In a
    workspace a second one is opened inside it, with the name, as soon as the repo is known: after the choice, for each
    block of `status`, and for each repo that `workspace.design` validates. Its `here` stays the workspace.
  - `factory(command, spec_id, *options, repo=None) -> str`: `factory build OPS-15`, or with a repo
    `factory build --repo five-forks OPS-15`, the options between the repo and the ID. `repo` wins over the one of the place.
    Quoted with `shlex`.
  - `elsewhere(folder) -> bool`: whether `here` is set and is another folder.
  - `git(folder, argv) -> list`: `argv`, which starts with `git`, with `-C <folder>` after it when `elsewhere(folder)`.
- `same_path` moves to `factory/common.py`, and `factory/ticket.py` imports it, so that `commands.py` needs no other module. Callers of
  `ticket.same_path` stay as they are.
- `progress.record_command(spec, number, root=None)`: with `root`, the command goes through `commands.git`. `preflight` gives it.
- `status.describe` and `status.ways_on` lose the parameter `here`; they use `commands`.
- `factory/workspace.py`:
  - `choose(root, spec_id, repo, command, options) -> (name, folder)`: part 1. `folder` is the repo's main checkout. `command` and
    `options`, a list of texts rebuilt from the parsed arguments in the order of the help, are for the lines of the refusal.
    A line with the literal `<name>` is written without `commands.factory`, which would quote it.
  - `refuse` goes away.
- An ID is needed in a workspace: a path to a spec is refused by every command, as `status` does today.

## Edge cases
- default: exit with 2, say why on standard error, change nothing.
- a text that this spec does not give: the builder words it, with what is wrong and the command or option that helps.
- `--repo` outside a workspace, also outside any git repo: refuse, and say that it is for a workspace.
- `--repo` with a name that is not in the list: refuse, and name those of the list. A name under `alsoCalled` does not count.
- `--repo` with a folder that is missing, or that `workspace.problem` finds wrong: refuse. For a missing one, name
  `factory repo add <url>`.
- `--repo` with a repo where the ticket has no home: as in that repo's main checkout today. `check`, `view`, `status` and
  `close --record-only` work there; `approve`, `build` and `close` refuse and name `factory start --repo <name> <ID>`.
- without `--repo`, no repo has a home with a spec: refuse; say so, and name `--repo <name>` and `factory status <ID>`.
- without `--repo`, a repo of the list whose home, config or spec folder cannot be read, or that `workspace.problem` finds
  wrong: refuse with the repo's name and the reason, and say that `--repo` chooses another one. Going on could run the
  command in the wrong repo.
- `start` or `design` with `--repo`, and the ticket's home is the repo's main checkout: used as it is, as in the repo.
- the workspace is on a detached `HEAD`: no reason to refuse a command for one repo.
- `check --json` and `view`: standard output stays as it is; the lines about the repo go to standard error.
- a relative path after `--workflow`: from the folder that the command was started in, as today.
- `close --record-only` in a workspace: chooses the repo in the same way.

## Impact
- removed `_refuse_in_workspace`
- removed `run its commands in`
  - keep `ROADMAP.md`: it quotes today's text as the problem
- changed `Version below 0.12.0`
- changed `after_merge` in `factory/**`
- changed `ways_on` in `factory/**`

## Out of scope
- New commands for committing, merging and cleaning up, and a check for a lock that a killed build left behind.
- Commands without the ID (WF-25), a shell that follows into the home (WF-40), one spec for several repos (WF-46).
- Knowing whose turn it is, or reading Order.
- Finding a ticket of another repo from a code repo, and any command outside a repo and a workspace.
- Any change of `.factory/repos.json` and of `factory repo add`.
- Deciding where roadmaps belong, moving one, and reading or changing a roadmap in the factory.
- `ROADMAP.md`.

## Stop if
- A command that is started in the ticket's home, in a code repo, would print or do something else than before. Help texts, the
  version, new options, and the clean-up after a close in a worktree (AC2) do not count.
- A main checkout would have to be switched for a command from the workspace.
- An absolute path or `--repo` would get into a file that the factory commits.

## Checks
- printed: `python3 -m unittest factory.tests.test_commands`
- one-repo: `python3 -m unittest factory.tests.test_workspace.OneRepoTest`
- start-repo: `python3 -m unittest factory.tests.test_workspace.StartRepoTest`
- versions: `python3 -m factory --version | grep -qF 'factory 0.13.0 ' && grep -qF 'Version below 0.13.0' phiwer/skills/wf-design/SKILL.md && grep -qF 'Version below 0.13.0' phiwer/skills/wf-init/SKILL.md && grep -qF '"version": "4.4.0"' phiwer/.claude-plugin/plugin.json`

## Acceptance criteria
- AC1 [new: printed]: When a stopped build's ticket has its home in a worktree, `factory status DEMO-1` in the main checkout shall
  print `The files are in <home>.` and each git command of the ways on with `-C <home>`. The printed command that stashes the
  unfinished work, run in the main checkout, shall leave the home without it. In the home the output shall have no ` -C `.
- AC2 [new: printed]: `after_merge` for a home in a worktree shall print `After the merge:` and `git -C <main> worktree remove <home>` when
  it was started in the home, and the text of today when it was started in the main checkout.
- AC3 [new: one-repo]: In a workspace where only `beta` has a home with a spec for DEMO-1, `check`, `approve --yes`, `build`, `view`
  and `close --record-only` with DEMO-1 shall do in `beta` what they do there: the approval is committed on the branch
  `demo-1` of `beta`, and the build runs in its home. `DEMO-1: beta` shall be on standard error. The workspace's files and
  branch, and the branches and files of both main checkouts, shall stay as they are.
- AC4 [new: one-repo]: When `alpha` and `beta` both have a home with a spec, `factory check --details DEMO-1` shall exit with 2, change
  nothing, and print `factory check --repo alpha --details DEMO-1` and the same for `beta`. `factory view --repo beta DEMO-1` shall
  print the path in `beta`.
- AC5 [new: one-repo]: When `alpha` has the spec only in its main checkout, and `beta` has a home with one, `factory view
  DEMO-1` shall print the path in `beta`. When no repo has a home with a spec, it shall exit with 2 and name `--repo`.
- AC6 [new: one-repo]: `factory status DEMO-1` in a workspace shall have the heading `== beta: <home>`, and print
  `factory approve --repo beta DEMO-1` for a spec that is not approved and `factory build --repo beta DEMO-1` for an approved one.
  `factory status --repo beta DEMO-1` shall print the text of that block without its heading, and exit with 2 when `beta` has no spec
  for DEMO-1.
- AC7 [new: one-repo]: `--repo` shall exit with 2 in a code repo, with a name that is not in the list, and with a missing folder, where it
  names `factory repo add`. A path instead of an ID shall exit with 2 in a workspace. Without `--repo`, a repo of the list with an
  invalid `.factory/config.json` in its home shall make `factory view DEMO-1` exit with 2 and name that repo.
- AC8 [new: start-repo]: `factory start --repo beta DEMO-1` in a workspace shall create the worktree `beta.worktrees/demo-1`, print its path
  and leave the main checkout of `beta` as it is, also when its config has `"worktrees": false`. Without `--repo`, and with
  `--no-worktree`, it shall exit with 2 and create nothing.
- AC9 [new: start-repo]: `factory design --repo beta DEMO-1 fix it` in a workspace shall run the design command of `beta` in the home in
  `beta.worktrees/demo-1`, without the folders of other repos, and commit nothing in the workspace. The exit code shall be
  the session's.
- AC10 [unchanged: factory-tests]: In a code repo, every command that is started in the ticket's home shall still print and do what
  it does today, except for the clean-up of AC2, and the prompt of the close session shall still name
  `factory close --record-only <ID>`.
- AC11 [new: versions]: The factory shall be 0.13.0 and the plugin 4.4.0, and `/wf-design` and `/wf-init` shall refuse a factory below
  0.13.0.
- AC12 [manual]: A person reads `phiwer/skills/wf-design/references/several-repos.md`. No step and no line of Order sends the developer to
  another folder, and it says how the ticket's roadmap entry is found.
- AC13 [manual]: After the release, a person takes the next ticket in `~/sources/personal/workspace` from design to close without leaving that folder.

## Chunks

### Chunk 1: Print commands that work in any folder
- covers: AC1, AC2
- create `factory/commands.py`: as in Interfaces
- change `factory/common.py`: `same_path`
- change `factory/ticket.py`: imports `same_path`; its messages use `commands`
- change `factory/cli.py`: `started_in` around each command, and its own messages
- change `factory/status.py`: the ways on and the next commands, without the parameter `here`
- change `factory/progress.py`: `advice` and `record_command`
- change `factory/approval.py`: the message of `verify`
- change `factory/close_session.py`: `after_merge` and the messages for the person
- change `factory/design.py`: its messages, and the call of `describe`
- change `factory/steps.py`: the messages of `preflight` that name a command
- change `factory/workspace.py`: only what the new signatures need
- create `factory/tests/test_commands.py`: the functions of `commands.py`, the ways on and the clean-up
- change `factory/tests/test_ticket.py`: the ways on outside the home
- change `factory/tests/test_design.py`: the call of `describe`
- change `factory/tests/test_workspace.py`: the call of `describe`
- change `factory/tests/test_close_session.py`: only if a text that it compares changes
- change `factory/tests/test_status.py`: only if a text that it compares changes
- change `factory/README.md`: the paragraph on the ways on outside the home, the row "The plan" of its table, and `commands.py` in the
  list of modules
- note: the texts for a command started in the ticket's home stay letter for letter, except for the clean-up of AC2. A build's reason in the report, such as the one of
  `_step` in `factory/engine.py`, stays plain.

### Chunk 2: Run the commands of one repo from the workspace
- covers: AC3, AC4, AC5, AC6, AC7, AC8, AC9
- change `factory/workspace.py`: `choose`, the heading of `describe` and the place for each block; without `refuse`
- change `factory/cli.py`: `--repo` for `check`, `start`, `design`, `approve`, `build`, `status`, `view` and `close`, the choice, the help
  texts; without `_refuse_in_workspace`
- change `factory/design.py`: only if the hand-over to `workspace.design` needs it
- change `factory/tests/test_workspace.py`: `OneRepoTest`, `StartRepoTest`, the headings; `RefuseTest` goes away, because the commands
  no longer refuse and `refuse` is gone
- change `factory/README.md`: the commands at the top, "Where a ticket is worked on", and "A ticket in several repos"
- note: the tests use local repos only, and run on macOS and Windows in CI too. For `build` they use `fake_worker.py` and for `design`
  `fake_session.py`, as the other tests do.

### Chunk 3: Keep the design session in the workspace, release 0.13.0
- covers: AC11, AC12, AC13
- change `phiwer/skills/wf-design/references/several-repos.md`: part 4 of the Plan. The table of what applies, steps 1, 2, 5, 6 and 7, and
  their examples. The search for the roadmap entry goes into step 1
- change `phiwer/skills/wf-design/references/stopped-build.md`: how `status` prints its git commands outside the home
- change `phiwer/skills/wf-design/SKILL.md`: the needed version, and in Step 8 "in any folder of the repo" instead of `{ROOT}`
- change `phiwer/skills/wf-init/SKILL.md`: the needed version, twice
- change `phiwer/.claude-plugin/plugin.json`: 4.4.0
- change `factory/__init__.py`: 0.13.0
- change `factory/README.md`: the version in the example
- change `docs/upgrading.md`: the versions under Updating

## Alternatives
### Ticket prefixes per repo, with the owner as the default
Each repo in `.factory/repos.json` would list its prefixes, such as OPS. The design session would look up the roadmap there, and
a command without `--repo` would run in that repo. It fits one developer's repos, where no prefix is in two roadmaps. In the
user's team setup the prefix is the team's, so it names no repo, and nothing would notice when the list is wrong.

### A main repo recorded for each ticket
The design session would write one repo per ticket into the workspace, as the default. Shorter commands, but a new file to keep
true, and the command could still run in a repo before its turn.

### Pick the repo by state
The command would run in the only repo where it is the next step. It cannot see that another repo has to be merged or
rolled out first, and which repo it takes changes from one call to the next.

### A declared order that the factory follows
The order between the repos would be a file that `approve` and `build` read. It is a new format that WF-46 may replace, and
Order has steps, such as applying a change on a host, that no command sees.

### Wait for WF-46
One spec for all repos would change how the repo is chosen. It is large and not decided, and `--repo` is little code.

## Decisions log
- 2026-12-28, user: medium tier.
- 2026-12-28, user: `--repo` also for `design` and `start`, always in a worktree; git commands are printed with their path.
- 2026-12-28, user: first asked for ticket prefixes in the workspace's list, with the owner as the default when several repos
  have a spec. Taken back the same day, because in a team the prefix names the team and not a repo.
- 2026-12-28, user: no prefixes and no owner. The session searches the roadmaps for the exact ID, and a command stops and
  lists when several repos have a spec.
- 2026-12-28, Claude: only a home with a spec counts (D2), found by going through a ticket whose first repo is merged before the second is built.

- 2026-12-28, user: where a roadmap for several repos belongs need not be decided now. Claude: so the search also looks in the
  workspace, and D4 no longer settles it.
- 2026-12-28, goldfish round 1: gaps. Settled since: how the chosen repo reaches the messages, `--repo` before every other
  option, the signature of `record_command`, which prose stays, what "has a spec" means, and Order lines with git commands.
- 2026-12-28, goldfish round 2: gaps, the last round for this tier. Fixed since, read by no fresh reader: the clean-up of a
  close in a worktree is an exception to "nothing changes in the home", `close --record-only` works without a home, A5 named
  too few callers, and small points on `started_in`, `choose`, the order and the roadmap search.
- 2026-12-28, user: agreed to the spec, and accepted that no fresh reader has read the fixes after round 2.

## Open questions
None
