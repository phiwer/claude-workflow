---
type: Spec
spec_format: 1
id: WF-45
version: 1
---

# Design a ticket that touches several repos in one session

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
A ticket, its home and its design session belong to one repo. Some changes touch more than one: OPS-15 changes how two
sites are deployed, in `server-provisioning`, `five-forks` and `fishing`. Today the developer starts a session by hand
with access to the right folders and explains the repos to it. When the design is agreed, nothing leads from the shared
decisions to the work in each repo, or keeps the order between them. This is needed before OPS-15 is specified.

## Context
`factory start <ID>` (`ticket.start` in `factory/ticket.py`) gives a ticket its **home** in the repo it runs in: a
checkout on the ticket's branch. With `--worktree` that is a new worktree at `<main checkout>.worktrees/<id>`
(`ticket.default_path`). `ticket.find` finds a home from `git worktree list`; no file records it.

`factory design <ID>` (`design.run` in `factory/design.py`) starts the ticket, runs the argv of `design.command` in the
home (`foreground` in `factory/session.py`), and afterwards prints `status.describe` and validates the spec. The default
command is `claude "/phiwer:wf-design {ticket} {description}"`, in `factory/defaults/config.json`.

`/wf-design` (`phiwer/skills/wf-design/SKILL.md`) takes the repo of its start folder as `ROOT` and does everything there.
It dispatches the goldfish and the critic with only the path of the spec.

A trial by hand on 2026-12-28 showed what is missing. A session in a small git repo beside the code repos, with a routing
file, chose the right repos and kept all decisions in one file there. It then had no way on to the specs. The order it
found has steps that no command can see: apply a change on the host, check it, wait some days. Of the three repos only
`server-provisioning` needs a spec; the other two mostly delete files.

Discovery this comes from: none. The brief is `docs/prompts/wf-45-design.md`; it was written before the ticket folder was
dropped, so this spec wins where they differ.

Earlier specs this builds on, with what each still says that matters here:
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): `factory design` starts the session in the home. Still holds in a
  code repo; changed by this: in a workspace it starts in the workspace.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): a ticket is worked on in the current checkout, or in a worktree
  by option or config. Still holds.

## Plan
A **workspace** is a git repo that has the file `.factory/repos.json`. It lies beside the code repos and holds what no
single repo owns: the list of repos, and one folder per ticket with the shared notes. Where a command is run decides
what it does: in a code repo everything works as today, in a workspace `design` and `status` work for several repos.

```
~/sources/personal/
  workspace/                       a git repo; the session starts here
    AGENTS.md                      written by people; points to .factory/repos.json
    .factory/repos.json            the repos, and what each is for
    ops/ops-15/notes.md            decisions, contracts, the repos and the order of OPS-15
  server-provisioning/             the developer's own checkout: read, never written to
  server-provisioning.worktrees/
    ops-15/                        the home in that repo, with its spec, as today
  five-forks/
  fishing/
```

**1. The list.** `.factory/repos.json`, committed:

```json
{
  "version": 1,
  "repos": {
    "five-forks": {
      "url": "git@github.com:phiwer/five-forks.git",
      "for": "the recipe site and its image",
      "alsoCalled": ["recipes", "recept.phiwer.com"]
    }
  }
}
```

The name is also the folder: `five-forks` is `<parent of the workspace>/five-forks`. `alsoCalled` is optional. An empty
workspace has `{"version": 1, "repos": {}}`, which a person writes once.

**2. `factory repo add <git URL> [--for <text>] [--also <name>]...`,** in a workspace:
1. The name is the last part of the URL, without `.git`.
2. Without `--for` it asks `What is <name> for? One line: `.
3. When the folder does not exist, it clones the URL there. When it does, it has to be the root of a git repo whose
   `origin` is the same repo; it is used as it is and never changed.
4. It writes the entry, commits only `.factory/repos.json` in the workspace, and prints
   `Added <name>: <folder>, committed as <commit>` on standard output. Progress goes to standard error. It never pushes.

Run again for a repo of the list, it asks nothing, ignores `--for` and `--also`, clones a missing folder, commits the file
when it differs from `HEAD`, and prints `<name> is in the list: <folder>`.

**3. `factory design <ID> [description]`,** in a workspace:
1. It refuses, in this order: `--worktree` or `--no-worktree`, a workspace with a detached `HEAD`, an empty list.
2. It checks the folder of every repo of the list that exists, as `repo add` does. One that is no git repo, or has another
   or no `origin`, is left out with a warning that names the reason and `.factory/repos.json`. Then it names the missing
   ones, a line each, and asks once `Clone them now? [y/N]`. With no, it goes on and prints `Without <name>, <name>`. For
   the others it prints a line each, such as `five-forks: master, 1 uncommitted file`, with `no uncommitted files` for
   none and `no branch` for a detached `HEAD`. The files are those of `changed_files`. All of this but the question goes to
   standard error.
3. It collects the folders that the session needs: each repo's main checkout, its `<main checkout>.worktrees` folder, and
   the ticket's home when that is somewhere else. A missing `.worktrees` folder is created, because Claude Code ignores
   an added folder that does not exist.
4. It runs `design.command` of the workspace's own config, in the workspace. The new argument `{folders}` in it becomes
   one argument per folder, made from the new key `design.folder`. The defaults:

   ```
   "design": {"command": ["claude", "{folders}", "/phiwer:wf-design {ticket} {description}"],
              "folder": "--add-dir={folder}"}
   ```

   In a code repo `{folders}` becomes nothing, so the command is the same as today.
5. When the session ends, or cannot be started, it removes the `.worktrees` folders that it created and that are still
   empty. After a session it prints a warning for each main checkout whose branch, `HEAD` or uncommitted files are not
   the same as before, commits the ticket's folder in the workspace when it has uncommitted files, whoever changed them,
   and prints the status of part 4. After that it validates the spec of each home as today, with a line `== <name>` before
   each home that has a spec. The exit code is the session's.

It creates no branch or worktree itself. The session runs `factory start --worktree <ID>` in a repo when it is about to
write that repo's spec.

**4. `factory status <ID>`,** in a workspace: for each repo with a home for the ticket, a heading and what
`factory status` prints there today:

```
== server-provisioning: run its commands in /home/me/server-provisioning.worktrees/ops-15
OPS-15 version 1: ...
```

The blocks are separated by an empty line. Everything goes to standard output, and the exit code is 0, also when a repo
has only a message to show: that is printed without `factory: `. A home without a spec shows that message, then its
branch and its uncommitted files, so that a small change that waits there is seen. When `ticket.find` raises, the heading
is `== <name>`. `status` and the validation use the config of each home.

Without any: `No repo of this workspace has a home for OPS-15 yet`.

**5. The other commands** (`start`, `check`, `approve`, `build`, `view`, `close`) refuse in a workspace and name the way:
`<folder> is a workspace. Run factory <command> <ID> in one of its repos; factory status <ID> shows where`. That comes
before any other check of these commands. The ID is what `ticket.spec_id_of` finds in the argument, else the argument.
Without this, `factory start` would switch the workspace to the ticket's branch.

**6. The design session.** In Step 0 of `/wf-design`, when `ROOT` has `.factory/repos.json`, the session follows the new
reference `several-repos.md`. That file leads from there on, and wins over `SKILL.md` where they differ. It starts with
the rule that the session never writes, commits or switches a branch in a main checkout of a code repo.

| Part of `SKILL.md` | In a workspace |
|---|---|
| Step 0, the factory's version | checked first, once |
| Step 0, config | read per repo with a spec, from its main checkout; when the two `specDir` differ, the person changes and commits it on the repo's default branch, and the session waits |
| Step 0, the ticket's home; Step 1; Step 2 | replaced by the numbered steps below |
| Step 2b and every other Jira part | not done |
| Step 3, the check of the factory's files in `HEAD` | done in the home; a missing file is written and committed there by the person |
| Steps 3 to 7 | done per repo with a spec, with its home as `ROOT`, in the order of `notes.md`; the approval is asked per spec, and the rounds of goldfish and critic count per spec |
| Step 8 | the draft commit and the look for other uncommitted files are done in each home; the tokens and the hand-over once, as below |

Every command of Steps 3 to 8 runs in the home, except the token script: `cd "<home>" && factory check <ID>`. The
goldfish and the critic get the absolute path of the spec. The session itself never ends to move to a home.

1. *Find out where things stand.* In the workspace, read `.factory/repos.json`, `<prefix>/<id>/notes.md` if it exists, and
   the discovery that the description or the notes name, at the path given there. Then:
   - Run `factory status <ID>` in the workspace, and again in each home that it shows, because only there the exit code
     tells something. For a repo with a spec, go by Step 1 of `SKILL.md` from its case "A spec exists" on;
     `references/stopped-build.md` applies there too.
   - Look for the ticket without a home, in each repo that the notes name or, without notes, in every repo of the list:
     `git -C <repo> for-each-ref --format='%(refname)' 'refs/heads/<id>' 'refs/heads/<id>-v*' 'refs/remotes/origin/<id>'
     'refs/remotes/origin/<id>-v*'`. A branch that it finds is where that repo goes on, with step 5.
2. *Name the repos.* Say which repos the ticket touches, and why, and let the user correct it. When one is missing from the
   list, name `factory repo add <git URL>`, to be run in the workspace, and a new start of `factory design <ID>`, which
   goes on from the notes. Before reading in a repo:
   - Look at its branch, commit and uncommitted files. When the checkout is not on the default branch, or a file that
     matters has changed, say so and read the default branch with `git show` and `git grep`, because a home starts there.
     Give a researcher that ref too. Once the repo has a home, read there.
   - Read its `AGENTS.md`, or `CLAUDE.md`, and its `.claude/rules/`: they do not load by themselves.
3. *Design together.* The advice of Step 4 of `SKILL.md` on planning and Step 5's researcher apply here, one researcher
   per repo and question. Gates, `factory check`, goldfish and critic come later, for each spec. Write every decision into
   `notes.md` when it is made. It is plain markdown with these headings: Problem, Decisions, Contracts, Repos, Order,
   Considered and not chosen, Facts, Open. When a spec is written, its gates 1 to 4 pass with what the notes settled.
4. *Agree on a tier per repo,* recorded under Repos with the commit that was read. Medium and large get a spec. A small
   change is not made in this session, it goes under Order. A repo that belongs to someone else, or that has no
   `.factory/guardrails.json` and shall not get one, is only read; what it needs is a line under Order for its owner. When
   every repo is small, no spec is written, and the session goes on with step 6.
5. *Write the specs.* First run `factory start --worktree <ID>` in the main checkout of every repo with a spec, before any
   spec is written. The path that it prints is the home. Then, per repo:
   - When the home is the main checkout, because the developer started the ticket there, stop for this repo: ask the
     person to switch it back to the default branch, and run the command again. It then makes a worktree on the branch.
   - When the command is refused, or the home is not on a branch of the ticket, show the message and go on with the other
     repos. What is open is a line in `notes.md`.
   - Look for a spec of the ticket in the home before writing one. When there is one, go by Step 1 of `SKILL.md`.
   - A spec stands alone: it names `notes.md` and the other repos, but repeats what its builder needs. A contract between
     two repos has the same words in both specs, copied from `notes.md`. A claim about another repo has as its source the
     repo, the commit and the file, without backticks, because the factory looks for a path in backticks in the spec's own
     repo.
6. *Write the order.* Order is a numbered checklist of everything: approvals, builds, merges, small changes, and steps by
   hand such as applying a change on a host. Each line names the repo and the folder, and what has to be finished first.
   A small change has a line each for the command
   `factory design --worktree <ID> "<what to change>"`, for the commit in its home, for the merge, and for removing the
   worktree and the branch. The person ticks the lines off and commits the ticks in the workspace.
7. *Finish.* Run the token script once, with the workspace as `ROOT`: `--ticket {TICKET}`, `--context
   "{ROOT}/.claude/workflow/{TICKET}-context.json"`, `--ledger-dir "{ROOT}/<prefix>/<id>"`, and the phase key as in Step 8.
   Before it, write that context file with `featureId`, `tier` (the highest of the repos) and `lastPhase`, keeping its
   other keys. Each home gets its own context file as in Step 3, without tokens, because `factory close` reads it. The
   session does not commit in the workspace: the factory commits the ticket's folder when the session ends. Then give one
   hand-over: Order, with the folder of each command.

**When one repo's build passes and another's parks,** Order says whether the first may be merged alone. The factory does
not check it.

## Assumptions
- A1 [verified: `factory/ticket.py`]: for a ticket without a home, `factory start --worktree` changes nothing in the main
  checkout and works when that has uncommitted files, unless they are `.factory/config.json` or `.factory/guardrails.json`. Tried 2026-12-28 in clones
  of the three pilot repos.
- A2 [accepted]: `claude --add-dir=<folder>`, repeated, gives access to each folder, and one that does not exist is
  ignored without a word. Tried 2026-12-28 with Claude Code 2.1.358. If wrong: the session asks for permission.
- A3 [accepted]: with `--add-dir` alone, Claude Code does not load a repo's `CLAUDE.md`, also not after reading a file
  there. Tried on the same day. If wrong: the session reads a file twice.
- A4 [verified: `factory/schemas/config.schema.json`]: `design` allows no other key than `command` today, so `folder`
  needs a change of the schema.
- A5 [verified: `factory/common.py`]: `commit_paths` commits only the given paths, and unstages whatever else is staged.

## Decisions
- D1: one list, `.factory/repos.json`, over a table in `AGENTS.md` beside it, because two lists drift apart. In
  `.factory/` over the root of the repo, because a file there cannot be mistaken for something else of a code repo.
- D2: `factory repo add` clones beside the workspace over clones inside it, because developers keep their normal
  checkouts.
- D3: a permanent workspace over a folder with worktrees per ticket, because of the developer's experience: one place to
  start, and worktrees only for the repos that get a spec.
- D4: the folder of the command decides over an option such as `--repo`, because the routing finds the repos and a ticket
  in one repo stays as it is.
- D5: a neutral list with the vendor's option in `design.folder` over a settings file of Claude Code, because the
  workspace then has no file of one vendor.
- D6: a spec only for a repo that needs one over one per repo, because a small change with a spec, an approval, a build
  and a close costs more than it gives.
- D7: the order is kept by hand in `notes.md` over a check in `approve` or `build`, because it has steps that the factory
  cannot see.
- D8: every repo of the list is accessible over only some, because the session is to find the repos itself. A repo that
  it shall not read is left out of the list.
- D9: stop for a repo whose home is its main checkout over working there, because the rule that a design never writes in a
  main checkout then has no exception.
- D10: factory 0.12.0 and plugin 4.3.0, and the skills need factory 0.12.0, because `/wf-design` uses the new commands.

## Interfaces
- `factory/workspace.py`:
  - `LIST = ".factory/repos.json"`.
  - `is_workspace(root) -> bool`: whether the checkout `root` has that file.
  - `load(root) -> dict`: name to `{"path", "url", "for", "alsoCalled"}`, in the order of the file, with the absolute path.
    `url` and `for` are required; without `alsoCalled` it is an empty list. Validates against
    `factory/schemas/repos.schema.json`, and the names in code: a name has only letters, digits, `.`, `_` and `-`, and is not
    `.` or `..`.
  - `add(root, url, purpose, also, log) -> int`: part 2.
  - `design(root, spec_id, description, log, worktree=None) -> int`: part 3. It refuses a `worktree` that is not None.
  - `describe(root, spec_id) -> str`: part 4.
  - `refuse(root, command, target)`: raises the `FactoryError` of part 5 in a workspace.
  - `same_repo(a, b) -> bool`: whether two git URLs name the same repo. `git@host:a/b.git`, `ssh://git@host/a/b` and
    `https://host/a/b.git` are the same; the host without case,
    the user, a port, a trailing `/` and a trailing `.git` do not count. A local path, which is an absolute path or a
    `file://` URL, is compared with `ticket.same_path`; `C:\a` is a local path, not a host. A `:` before the
    first `/` means a remote repo, except after a single letter; anything else that is not absolute is a relative path.
- The name in a URL is what follows the last `/`, `\` or `:`, after a trailing `/` and `.git` are gone.
- `design.folder` in the schema is an optional text.
- `design.command(config, spec_id, description, folders=())`: `{folders}` counts only as a whole argument.
- `design.run` hands over to `workspace.design` in a workspace, after its check for a terminal.
- `origin` is read with `git config remote.origin.url`. "No terminal" in `repo add` means that standard input is none.
- `status.describe` and `design.validate` are used for each repo as they are, with the home as `here`.
- The question about clones uses `approval._ask`. The ticket's folder is `<ID before the dash, lower case>/<id, lower
  case>`.
- The commits: `Add <name> to the repos` and `<ID> Update the ticket's folder`.

## Edge cases
- default: exit with 2, say why on standard error, change nothing.
- `repo add` outside a workspace: refuse, and say that a workspace is a git repo with `.factory/repos.json`, with the text
  of an empty one. The same outside any git repo.
- `repo add` with a name of the list and another URL: refuse and name the URL of the list.
- `repo add` where the folder exists and is no git repo, is inside another one, or has another or no `origin`: refuse.
- an `http` or `https` URL with a user or password in it: refuse, without repeating the URL, because the file is committed.
- a relative path as the URL: refuse. An absolute path is allowed.
- no `--for` and no terminal, or an empty answer: refuse, before anything is cloned.
- a name that breaks the rule in Interfaces: refuse.
- the clone fails: nothing is added; git's message is shown.
- the commit fails after the clone: the clone and the changed file stay, and the message says so. Running it again
  commits the file, with whatever else a person changed in it.
- `repo add` in a workspace with a detached `HEAD`: refuse before anything else, because the commit would be lost.
- `repo add` for a name of the list whose folder exists: its `origin` is still checked. A missing one is cloned from the
  URL of the list.
- `design` in a workspace without repos: refuse and name `factory repo add`.
- `design` without a terminal in a workspace: refuse, without the advice to use `factory start`.
- `design` when every repo of the list is missing or left out: start the session, and say that it has no repo to read.
- reading a repo's files or config fails after the session: say so on standard error and go on with the next repo.
- a clone that fails during `design`: refuse; what was cloned before it stays.
- `design.command` without `{folders}`, or no `design.folder`, in a workspace: start the session, and say on standard
  error that it gets no access to the repos.
- the commit after the session fails: say so on standard error; the exit code stays the session's.
- files that changed elsewhere in the workspace during the session: not committed.
- `ticket.find` raises for one repo, such as two checkouts of the ticket: `status` shows the message under its heading and
  goes on; `design` prints it as a warning and gives access to the main checkout and the `.worktrees` folder.
- a repo with a home and no spec, such as a small change: `status` shows the message of `contract.find`.
- a repo of the list that is not on disk: `status` leaves it out.
- `status` with a path in a workspace: refuse; it needs an ID.

## Impact
- changed `design.command` in `factory/README.md`
- removed `Version below 0.11.0`
- removed `0.11.0` in `factory/**`

## Out of scope
- `factory approve`, `build` and `close` for several repos at once, one spec for all repos, and pull requests (WF-46).
- The index of contracts and routing files in the repos (WF-49), and discovery in a workspace (WF-50).
- `factory repo remove`, creating a workspace, updating checkouts with `git fetch`, and pushing anything.
- Checking the order, or that a contract reads the same in two specs.
- Making the design session itself independent of Claude Code (WF-22).
- The workspace in `~/sources/personal/workspace`: it is another repo. A person adds the list there after the release.
- The changes of OPS-15 and OPS-19, and the entries in `ROADMAP.md`.

## Stop if
- A command in a repo without `.factory/repos.json` would do something else than before. Help texts, the version and the new
  command `repo` do not count.
- A change needs a main checkout of a code repo to be switched or written.

## Checks
- repo-add: `python3 -m unittest factory.tests.test_workspace.RepoAddTest`
- design-repos: `python3 -m unittest factory.tests.test_workspace.DesignTest`
- status-repos: `python3 -m unittest factory.tests.test_workspace.StatusTest`
- refuse: `python3 -m unittest factory.tests.test_workspace.RefuseTest`
- repos-example: `python3 -m unittest factory.tests.test_docs.ReposExampleTest`
- versions: `python3 -m factory --version | grep -qF 'factory 0.12.0 ' && grep -qF 'Version below 0.12.0' phiwer/skills/wf-design/SKILL.md && grep -qF 'Version below 0.12.0' phiwer/skills/wf-init/SKILL.md && grep -qF '"version": "4.3.0"' phiwer/.claude-plugin/plugin.json`

## Acceptance criteria
- AC1 [new: repo-add]: When the folder does not exist, `factory repo add <URL of a local bare repo> --for "a thing" --also
  x` in a workspace shall clone it beside the workspace, write the entry with `url`, `for` and `alsoCalled`, and commit
  only `.factory/repos.json`, also when another file is changed. Without `--for` it shall ask, and use the answer.
- AC2 [new: repo-add]: When the folder exists with the same `origin`, `repo add` shall add the entry and leave the branch,
  `HEAD` and the uncommitted files of that checkout as they are. Run a second time it shall exit with 0 and make no
  commit; when the folder is gone, it shall clone it again.
- AC3 [new: repo-add]: `repo add` shall exit with 2 and change nothing outside a workspace, for a folder that is no repo
  or has another `origin`, for a name of the list with another URL, for `https://user:secret@host/a.git` without printing
  `secret`, for a relative path, for an empty purpose, with a detached `HEAD`, and for a clone that fails.
- AC4 [new: repo-add]: `same_repo` shall be true for each pair of the three forms in Interfaces and for `GitHub.com`
  against `github.com`, and false for another owner, name or host.
- AC5 [new: design-repos]: In a workspace with two repos, `factory design DEMO-1 fix it` shall run the command in the
  workspace, with one argument per folder in the place of `{folders}`: each main checkout and each `.worktrees` folder,
  all of which exist while the session runs. Afterwards the empty `.worktrees` folders that it created shall be gone. No
  repo shall have a new branch or worktree, and the branch and files of each checkout shall be the same. The folders
  shall also be gone when the command cannot be started. When the session writes a file in a main checkout, a warning
  shall name that repo.
- AC6 [new: design-repos]: When the session writes `demo/demo-1/notes.md` and another file in the workspace, only the
  ticket's folder shall be committed, with the subject `DEMO-1 Update the ticket's folder`. When it changes nothing there,
  no commit shall be made. The exit code shall be the session's.
- AC7 [new: design-repos]: When a repo of the list is missing, `design` shall ask once, clone it after `y`, and after any
  other answer start the session without its folders. It shall print the branch and the number of uncommitted files of
  each repo before the session.
- AC8 [new: design-repos]: `design` shall start no session and exit with 2 without repos in the list, with a detached
  `HEAD` in the workspace, and with `--worktree`. A folder that is another repo shall be left out with a warning, and the
  session shall get the other repos. With a command without `{folders}` it shall start the session and say that it
  gets no access.
- AC9 [new: status-repos]: `factory status DEMO-1` in a workspace shall print, for each repo with a home for DEMO-1, the
  heading with the home's path and then the text that `factory status DEMO-1` prints in that home; repos without one shall
  not appear. A home without a spec shall show its branch and its uncommitted files. Without any home it shall print the sentence of the Plan and exit with 0.
- AC10 [new: refuse]: `start`, `check`, `approve`, `build`, `view` and `close` with DEMO-1 in a workspace shall exit with
  2, name `factory status DEMO-1`, and leave the workspace's branch as it is.
- AC11 [unchanged: factory-tests]: In a code repo every command shall still do what it does today, and the default
  command of `factory design` shall start `claude` with the same arguments.
- AC12 [new: repos-example]: `factory/README.md` shall show a `repos.json` that `workspace.load` accepts, and the test of
  the documentation shall refuse one with an unknown key.
- AC13 [new: versions]: The factory shall be 0.12.0 and the plugin 4.3.0, and `/wf-design` and `/wf-init` shall refuse a
  factory below 0.12.0.
- AC14 [manual]: A person reads `phiwer/skills/wf-design/references/several-repos.md` beside part 6 of the Plan. It says
  the same, says in which folder each step runs, and never tells the developer to run a skill.
- AC15 [manual]: A person reads the new section of `factory/README.md`. It explains the workspace, `repo add`, `design`
  and `status` to someone who has not read this spec.
- AC16 [manual]: After the release, a person adds the three pilot repos to `~/sources/personal/workspace` and runs
  `factory design OPS-15` there. The session finds the notes, asks no permission to read the repos, and writes the spec
  in the home in `server-provisioning`.

## Chunks

### Chunk 1: Add factory repo add and the list of repos
- covers: AC1, AC2, AC3, AC4
- create `factory/workspace.py`: `LIST`, `is_workspace`, `load`, `add` and `same_repo`, as in Interfaces
- create `factory/schemas/repos.schema.json`: the format of part 1, with no other keys allowed
- change `factory/cli.py`: the subcommand `repo`, with the action `add` as a positional argument
- create `factory/tests/test_workspace.py`: `RepoAddTest`, and a base case with a workspace and local bare repos beside it
- change `factory/README.md`: `factory repo add` in the list of commands
- note: no nested subparsers, because the test of the documentation reads the options from `factory repo --help`. The
  tests use local repos only, no network, and run on macOS and Windows in CI too.

### Chunk 2: Design and show a ticket in several repos
- covers: AC5, AC6, AC7, AC8, AC9, AC10
- change `factory/workspace.py`: `design`, `describe` and `refuse`
- change `factory/design.py`: `{folders}` in `command`, and the hand-over in `run`
- change `factory/cli.py`: `status` and the refusals of part 5, and the help texts of `design` and `status`
- change `factory/schemas/config.schema.json`: `design.folder`, and the placeholders in the description
- change `factory/defaults/config.json`: the defaults of part 3
- change `factory/README.md`: `design.command` and `design.folder` in the table of config keys, and `{folders}` in the
  example under Workers
- change `factory/tests/test_workspace.py`: `DesignTest`, `StatusTest` and `RefuseTest`
- change `factory/tests/test_design.py`: `{folders}` in a code repo
- note: the tests start `fake_session.py` as the session and mock `interactive`, as `test_design.py` does. It can write
  files already, with `FAKE_SESSION_WRITE`, so it needs no change.

### Chunk 3: Teach wf-design several repos, release 0.12.0 and 4.3.0
- covers: AC12, AC13, AC14, AC15, AC16
- create `phiwer/skills/wf-design/references/several-repos.md`: part 6 of the Plan as instructions, with the headings of
  `notes.md`
- change `phiwer/skills/wf-design/SKILL.md`: in Step 0, right after `ROOT` is found, go to that reference when `ROOT` has
  `.factory/repos.json`; and the minimum version
- change `phiwer/skills/wf-init/SKILL.md`: the minimum version, in both places
- change `phiwer/agents/goldfish.md`: the project is the repo that holds the doc, which may not be the working folder: paths
  in the doc and all searches start at its root
- change `phiwer/agents/critic.md`: the same, and that the project's rules are read there
- change `phiwer/.claude-plugin/plugin.json`: version 4.3.0
- change `factory/__init__.py`: version 0.12.0
- change `factory/README.md`: a section on a ticket in several repos with the example of `repos.json`, `workspace.py`
  under Code, and the version wherever it is named
- change `docs/reference.md`: one paragraph on several repos, with a link to that section
- change `docs/upgrading.md`: `The skills of 4.3.0 need factory 0.12.0 or later` in place of the sentence on 4.2.0
- change `factory/tests/test_docs.py`: a JSON block with `repos` is checked with `workspace.load`, and `ReposExampleTest`,
  which fails when the README has no such block

## Alternatives
### A ticket folder with one worktree per repo, and the session in the folder above
Every repo is on the ticket's branch and inside the start folder. It lost on the developer's experience: one more folder
per ticket, and worktrees that are not needed before a spec is written.

### The session in the home of one repo, with the others added
`ROOT`, `factory status`, settings and hooks would work as today. It lost because it makes one repo the main one.

### A Claude Code settings file in the workspace that lists the repos
It works, also with relative paths. It lost because it is specific to one vendor and repeats the list of repos.

### Loading the rules of every repo at the start
Claude Code does it with an environment variable. It lost because it is specific to one vendor and fills the context with
the rules of repos that the ticket does not touch, about 730 lines for the pilot.

### Clones or worktrees of the repos inside the workspace
Any agent that is limited to its start folder could read them without an option. It lost because developers would have two
checkouts of each repo, and somebody has to keep the second one fresh.

## Decisions log
- 2026-12-28, user: tier medium.
- 2026-12-28, user: the map is split out of WF-45; sessions with and without a hand-written map are compared first.
- 2026-12-28, another session of the user: guardrails committed and pushed in `five-forks` (`dd9105f`) and `fishing`
  (`7c2a3d1`), and the brief corrected.
- 2026-12-28, Claude: compared read-only sessions with and without a hand-written map of about 25 lines, with two
  questions about deploys and two runs of each, on Opus. Both groups gave the same steps and found the same causes.
  With the map: 12 tool calls and 30 seconds on average; without: 19 and 39 seconds; the cost was about the same
  (0.71 and 0.67 USD). All sessions started in `server-provisioning`, whose `CLAUDE.md`, roadmap and links already lead
  to the other repos, so this says nothing about a start in a repo that names no other.
- 2026-12-28, user: the session starts in the root of a ticket folder, as the roadmap entry says. Claude had proposed the
  home of one repo.
- 2026-12-28, user: the information model gets a ticket of its own, but a pointer to where things live makes sense here.
- 2026-12-28, user: doubts about the ticket folder from the developer's side, then a trial with a permanent workspace,
  made by hand in `~/sources/personal/workspace`. This replaces the ticket folder above. What the trial shows is missing
  becomes the scope of this ticket.
- 2026-12-28, user: vendor-neutral markdown files and formats, and as little that is specific to Claude as possible.
- 2026-12-28, user: a routing file in each repo too, kept by its team. Claude proposed to do that part in the ticket for
  the information model.
- 2026-12-28, user: the list of repos is neutral, and `factory design` turns it into the agent's option.
- 2026-12-28, Claude: tried a session in the workspace. It chose the right repos, but Claude Code blocked shell reads of
  the repos beside it until they were added as folders.
- 2026-12-28, user: the repos are in a configuration that the factory reads; the factory also checks a repo out and adds
  it to that configuration.
- 2026-12-28, user: agreed to D1 and D2. The repos of a ticket are ideally found during discovery and added before the
  design starts.
- 2026-12-28, user: did the trial on OPS-15. The session named the right three repos in 40 seconds.
- 2026-12-28, user: agreed to the scope after the trial: a shared file per ticket, a spec only for a repo that needs one,
  and the order by hand.
- 2026-12-28, Claude: the folder of the command decides, not an option (D4), and the list is in `.factory/` (D1).
- 2026-12-28, user: agreed to D1 and D4 as written here.
- 2026-12-28, Claude: `factory check WF-45 --run-checks` exits 0.
- 2026-12-28, goldfish round 1: GAPS, 25 guesses and 3 contradictions, the large ones about the design session. Claude
  settled them in the text: which steps of the skill apply in a workspace, resuming, small repos, tokens and the hand-over.
- 2026-12-28, goldfish round 2, the last for this tier: GAPS, 21 guesses, most of them about messages and the order of
  checks. Claude settled them in the text.
- 2026-12-28, critic with the lens "repo, folder, branch and uncommitted files": 0 blocker, 5 major, 6 minor, 2 nits. All
  accepted and settled in the text.
- 2026-12-28, user: agreed to the fixes, and that the session stops for a repo whose home is the main checkout, over
  accepting it as the home.
- 2026-12-28, user: agreed with the design, and accepted that no fresh reader has tested the edits after the second
  goldfish round and the critic.

## Open questions
None
