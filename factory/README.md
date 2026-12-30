# Factory

Builds an approved spec from the command line. Python code decides what runs next, whether it
passed, and what is committed. An LLM is called only inside single steps, and it can be any
vendor's.

| To do | Command |
|---|---|
| Install | `uv tool install git+https://github.com/phiwer/claude-workflow` |
| Put uv's tools on the `PATH`, once, if uv warns about it | `uv tool update-shell` |
| Update | `uv tool upgrade phiwer-factory` |
| Remove | `uv tool uninstall phiwer-factory` |

Needs git, and uv or pipx. Python 3.10 or newer, which uv can fetch itself. On Windows also Git for
Windows and the native install of Claude Code (the npm version starts through a `.cmd` file, which the
factory does not support).

Tested on Linux, macOS and Windows without an LLM, in CI: a branch on Linux only, `main` on all three.
A build with an LLM has only been run on Linux.

```bash
factory start DEMO-1                    # switch this checkout to the ticket's branch; prints its folder
factory start --worktree DEMO-1         # or give the ticket a worktree of its own
factory design DEMO-1 [description]     # start the ticket, and the design session in its home
factory check DEMO-1                    # validate the spec, show its summary; --details adds the steps
factory approve DEMO-1                  # run its checks, show a summary, ask, record and commit the approval
factory build DEMO-1                    # build it, in the ticket's home
factory status DEMO-1                   # show where it stands and how to go on; changes nothing
factory view DEMO-1                     # open the spec in your viewer; prints its path; changes nothing
factory close DEMO-1                    # the close session in the ticket's home, then check and commit the record
factory close --record-only DEMO-1      # only check and complete the close record: no session, no commit
factory eval all                        # test the single steps (calls the LLM)
factory template                        # print the spec template
factory repo add <git URL> --for <text> # in a workspace: list the repo, clone it beside it, commit the list
factory build --repo five-forks DEMO-1  # in a workspace: the command in that repo of its list
factory --version                       # e.g. factory 0.16.0 (a1b2c3d4e5), spec format 1, close format 1
```

`--version` shows the version, the commit that is installed, and the formats of the spec and the close
record that this factory reads. `template` prints [`spec-template.md`](spec-template.md) and works
outside a repo. The build report names the factory that made it, in its `factory` key; so do `run.json`
and the `results.json` of an eval.

| Exit code of `build` | Meaning |
|---|---|
| 0 | Built. Review findings, if any, are in the build report. |
| 1 | Parked or failed. A person has to decide. |
| 2 | No verdict: not approved, invalid input, a broken environment, an unusable answer. |

`status` exits with 0 whatever it has to tell, also when the spec is not approved or its last build failed.
It exits with 2 when it cannot tell: there is no such spec, or the spec or a build report cannot be read.
`check` and `approve` exit with 2 when they find a problem, and `approve` with 1 when you say no.
`start` exits with 0 and prints only the folder on standard output, or with 2 when it refuses or the setup of
a worktree fails (see [The setup of a worktree](#the-setup-of-a-worktree)).
`view` exits with 0 when it opened the spec, or when there is no desktop and nothing was opened, and with 2
when the viewer fails or cannot be started, or there is no such spec here, or only another branch has it or a
higher version of it. It prints only the absolute path on standard output, always before anything is opened.
`design` exits with the session's exit code (128 + n when a signal n killed it), or with 2 when it refuses
before the session: no terminal, an invalid ID or config, a program that cannot be started, a start that
`start` refuses, or a failed setup of the worktree. No terminal is noticed before anything is switched.
`close` exits with 0 when the ticket is closed: the close record is complete and committed. It exits with
1 when a person has something to do, and with 2 when it cannot close at all, or refuses before the session:
no terminal, an invalid ID, no home, no committer identity, no passed build, or a program that cannot be
started. The session's own exit code decides nothing; when it is not 0, `close` says so on standard error.
`close --record-only` exits with 0 when the record is complete, 1 and 2 as `close`, and commits nothing.
`--record-only` and `--force` exclude each other.

## Where a ticket is worked on

Each ticket has a checkout of its own branch, its **home**: `demo-1` for version 1, `demo-1-v<n>` for a
later version n. `factory start DEMO-1` gives it one when it has none, in one of two modes:

- **The current checkout**, by default. It switches the checkout it runs in to the ticket's branch, with
  `git switch --no-overwrite-ignore`, so an ignored file such as `.env` is never replaced. It refuses,
  with exit 2 and nothing changed, in a worktree that the factory made for another ticket (it names the
  main checkout and `--worktree`), while `.factory/runs/lock` says that a build runs there (delete the
  file if none does), and when the tree has any changed, staged or untracked file that git does not
  ignore, files under `.claude/workflow/` aside. It lists those files, with the ways out: commit them,
  move them away, or have git ignore them (`.gitignore`, or `.git/info/exclude` for one person's files).
  Git itself refuses in the middle of a merge or a rebase. On standard error it says what was checked
  out before and what is now, as in `Switched <folder> from main to a new branch demo-1 at d3fafba`.
- **A worktree**, with `--worktree`, or with `"worktrees": true` in `.factory/config.json` of the
  checkout it runs in: a git worktree at
  `<parent of the main checkout>/<name of the main checkout>.worktrees/demo-1`. It refuses while
  `.factory/config.json` or `.factory/guardrails.json` has uncommitted changes, because the worktree
  would not have them.

Your own checkout is the simplest: your IDE, its run configurations and your ignored files such as `.env` stay
where they are. Choose a worktree to work on two tickets side by side.

`--no-worktree` chooses the first mode when the config says `true`. `factory design` takes the same
options; write them before the ID (`factory design --worktree DEMO-1 fix it`). The option and the key are
read only when the ticket has no home: a ticket that has one stays there, and `start` prints it and
switches or creates nothing; in a worktree it runs the setup again. An invalid config is refused when the
ticket has no home, and when its home is a worktree, whose config is read for the setup; the config of a
main checkout that is the home already is not read.

In both modes the branch is the ticket's highest version branch, local or on `origin` (it does not fetch;
then a local branch that tracks it), else a new branch `demo-1` that tracks nothing and starts at the
default branch: the local one, else the one on `origin`, else, in a repo without one, at `HEAD`. To stack
a ticket on another branch, create its branch with git first. `start` also refuses when the worktree's
folder exists but is not a worktree of the repo. It prints the folder on standard output and what it did
on standard error, so `cd "$(factory start DEMO-1)"` works. Run again, it switches or creates nothing and
prints the same folder; in a worktree it runs the setup again.

From a workspace, the same commands take `--repo <name>`, a repo of its list, and then work as in the main
checkout of that repo; see [A ticket in several repos](#a-ticket-in-several-repos). There `start` always
creates a worktree for a ticket without a home.

Nothing records the home, or the mode it was started in: every command finds it in `git worktree list`,
as the checkout that has one of the ticket's branches (the main checkout, or any worktree), else the
worktree at the folder above. Two checkouts with the ticket's branches are an error. `check`, `approve`,
`build`, `status`, `view` and `close` work in the home wherever they are run; a path to a spec counts only
for its ID. Without a home, `check`, `status`, `view` and `close` work in the checkout they are run in, and
`approve` and
`build` refuse and name `factory start DEMO-1`. `approve` and `build` also refuse when the home is on
another branch or on a detached `HEAD`. A ticket that is checked out nowhere, because the checkout moved
on to another ticket, is normal: `status` then says which branch has it, and `Go on there: factory start
DEMO-1` when that command would get there. With the first ticket's work committed, `factory start DEMO-2`
switches the checkout to the second one, and `factory start DEMO-1` switches it back.

The skills' context file lives in the home too, under `.claude/workflow/`; only `project-config.json` is
read from the main checkout, which a worktree lacks.

### The setup of a worktree

A new worktree has only the files that git tracks, so what a project installs inside its folder, such as
`frontend/node_modules`, is missing there. The key `setup` of `.factory/config.json` names a shell command that
sets the worktree up, such as `script/setup`:

```json
{"version": 1, "setup": "script/setup"}
```

- **When.** `factory start` and `factory design` run it in the home each time it is a worktree, whether it was
  found or just created; with `--repo` in a workspace too. The command and the files it names are taken from
  the worktree, so a script that is not committed is not there, and a fix in the worktree is used without a
  commit. Its standard output and standard error both go to the factory's standard error, live; its standard
  input is empty. There is no timeout, and Ctrl-C ends it. Before it, the factory logs
  `Setting up <home>: <command>`, after it `Setup done, <n>s`.
- **When not.** Never in the main checkout, without the key, while `.factory/runs/lock` says that a build runs
  in the worktree (it says so, names the file and goes on), and never in `check`, `approve`, `build`, `status`,
  `view` or `close`, nor in `factory design <ID>` in a workspace without `--repo`.
- **Safe to run again.** Since it runs at every start, the command has to be safe to run again; an install that
  respects the lock file is, and is quick once it has run.
- **A failure.** When the command exits with anything but 0, or cannot be found (127) or run (126), `start`
  exits with 2 and prints nothing on standard output, and `design` starts no session. The worktree and its
  branch stay. Fix the cause in the worktree, then run `factory start DEMO-1` again; the same command runs
  the setup again after a rebase, and in a worktree from before the key.
- **Ignored files.** The factory copies nothing. A script that needs a file that git ignores, such as `.env`,
  copies it from the main checkout, as below.
- **The checks.** The setup runs before a design and a build, not before every check. A check whose packages
  can change in a chunk still installs them itself, as in `pnpm install && pnpm test`.

An example `script/setup`, committed and executable:

```sh
#!/bin/sh
set -e
cd "$(git rev-parse --show-toplevel)"
main="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
if [ ! -e .env ] && [ -e "$main/.env" ]; then
  cp "$main/.env" .env      # never replaces a .env that is there
fi
(cd frontend && pnpm install --frozen-lockfile)
```

Name the script in one line of `AGENTS.md` too, such as "Run `script/setup` in a new checkout", for people and
other agents that start a checkout without the factory.

## A ticket in several repos

Some tickets change more than one repo: a deploy that touches the server's setup and two sites, say. Their
shared decisions, and the order of the work between the repos, belong to none of them. They live in a
**workspace**: a git repo of its own, beside the code repos, with the file `.factory/repos.json`.

```
~/sources/
  workspace/                       a git repo; the design session starts here
    AGENTS.md                      written by people; points to .factory/repos.json
    .factory/repos.json            the repos, and what each is for
    ops/ops-15/notes.md            decisions, contracts, the repos and the order of OPS-15
  server-provisioning/             your own checkout: read, never written to
  server-provisioning.worktrees/
    ops-15/                        the ticket's home in that repo, with its spec
  five-forks/
  fishing/
```

In a code repo everything works as described in the rest of this file. In a workspace, `design` and `status`
work for several repos, `repo add` fills the list, and every other command works in one repo of the list,
so that you never leave the workspace:

- `check`, `approve`, `build`, `view` and `close` (also `--record-only`) choose the repo. `--repo <name>`
  names it; without it, it is the only repo where the ticket has a home with a spec, approved or not. A repo
  whose folder is missing does not count, nor one with the spec only in its main checkout on another branch.
  With none, the command refuses and names `--repo` and `factory status <ID>`. With several, it changes
  nothing and prints the same command once per repo, with `--repo <name>`. A repo whose home, config or spec
  folder cannot be read, or whose folder is another repo, is refused by name, since going on could run the
  command in the wrong repo. Then it prints `<ID>: <name>` on standard error, and does in that repo exactly
  what it does in its main checkout: `approve` commits on the ticket's branch there, and `build` runs in its
  home. Without a home there, `approve` and `build` refuse and name `factory start --repo <name> <ID>`.
- `start` needs `--repo`, because it creates a branch, and creates a worktree for a ticket without a home,
  whatever the repo's config says; `--no-worktree` is refused. A home that the ticket has, also the main
  checkout, is used as it is.
- `design --repo <name> <ID> [description]` is `factory design` of that repo, in a worktree when the ticket
  has no home. Without `--repo` it is the session for all repos below.
- `status --repo <name> <ID>` prints what `factory status` prints in that repo, with its exit code.

`--repo` goes first, before the other options and the ID: `factory design --repo five-forks OPS-15 "Delete
deploy/"` (Python 3.10 refuses the description when the ID comes first). It is refused outside a workspace,
with a name that is not in the list (a name under `alsoCalled` does not count), and with a folder that is
missing, where it names `factory repo add <url>`, or another repo. In a workspace every command needs a
ticket ID; a path to a spec is refused. Every `factory` command that a command in a workspace prints has
`--repo <name>`, and its git commands have `-C <folder>`, so each line can be pasted in the workspace.

**The list.** `.factory/repos.json` is committed, and validated against
[`repos.schema.json`](schemas/repos.schema.json). Each name is also the repo's folder beside the workspace:
`five-forks` is `<parent of the workspace>/five-forks`. A name has only letters, digits, `.`, `_` and `-`.
`for` says in one line what the repo is for, so the design session can find the repos a ticket touches;
`alsoCalled` is optional, other names that people use for it. An empty workspace has
`{"version": 1, "repos": {}}`, which you write once and commit.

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

**`factory repo add <git URL> [--for <text>] [--also <name>]...`**, in the workspace, adds a repo. Its
name is the last part of the URL, without `.git`. Without `--for` it asks what the repo is for. When the
folder beside the workspace does not exist, it clones the URL there; when it does, it has to be a git repo
whose `origin` is the same repo, and it is used as it is. It commits only `.factory/repos.json`, prints
`Added <name>: <folder>, committed as <commit>`, and never pushes. Run again for a repo of the list, it
asks nothing, clones a missing folder, commits the list when it differs from `HEAD`, and prints
`<name> is in the list: <folder>`. It refuses a URL with a user or password in it, a relative path, a name
of the list with another URL, and a folder that is another repo.

**`factory design OPS-15 [description]`**, in the workspace, starts one design session for all the repos:
1. It refuses `--worktree` and `--no-worktree` (they are for `--repo`), a workspace with a detached `HEAD`,
   and an empty list.
2. It checks each repo's folder as `repo add` does, and leaves out one that is no git repo or has another
   `origin`, with a warning. It names the missing ones and asks once whether to clone them. For each repo it
   prints the branch and the number of uncommitted files, such as `five-forks: master, 1 uncommitted file`.
3. It runs `design.command` in the workspace, with `{folders}` as one argument per folder that the session
   needs: each repo's main checkout, its `<main checkout>.worktrees` folder, and the ticket's home when that
   is somewhere else. Each argument is made from `design.folder`, by default `--add-dir={folder}`. A missing
   `.worktrees` folder is created for the session and removed afterwards if it is still empty.
   Claude Code asks whether you trust a repo that you have not trusted before, because the repo's skills and
   git settings can run commands. `--add-dir` gives access and does not answer that, and a yes there holds
   for that session only. To be asked no more, start `claude` once in the repo's folder and accept it there.
4. Afterwards it warns about each main checkout whose branch, `HEAD` or uncommitted files changed, commits
   the ticket's folder (`ops/ops-15`) in the workspace when it has uncommitted files, as
   `OPS-15 Update the ticket's folder`, prints `factory status OPS-15`, and validates the spec in each home
   that has one, under a line `== <name>`. Nothing else of the workspace is committed. The exit code is the
   session's.

`design` creates no branch or worktree itself. The session keeps the shared decisions, the contracts between
the repos and the order of the work in `notes.md` of the ticket's folder. A repo that needs a spec gets a
home: the session runs `factory start --repo <name> OPS-15` in the workspace, and writes the spec there.
A small change gets no spec; it is a line in the order, to be designed later with
`factory design --repo <name> OPS-15 "<what to change>"` in the workspace. The order also holds the steps that no
command sees, such as applying a change on a host; you tick its lines off and commit them in the workspace.
Approve, build and close each spec from the workspace, with `--repo` when more than one repo has a spec.

**`factory status OPS-15`**, in the workspace, shows each repo that has a home for the ticket, under a heading
with its home, followed by what `factory status --repo <name> OPS-15` prints, with the commands for that repo:

```
== server-provisioning: /home/me/server-provisioning.worktrees/ops-15
OPS-15 version 1: ...
OPS-15 version 1 is not approved; run: factory approve --repo server-provisioning OPS-15
```

A home without a spec, such as a small change, shows its branch and its uncommitted files. Repos without a
home are left out; without any it prints `No repo of this workspace has a home for OPS-15 yet`. It always
exits with 0.

## From spec to build

1. **Write** a spec, see [the input](#1-input-the-spec). `/wf-design` writes this format.
2. **Approve** it. `approve` compares the spec with the repo: do the listed files exist, is every
   mention of a removed or changed name covered, do the checks for new behaviour fail now and do all
   others pass? It asks before it runs the spec's own commands and again before it approves. Each check's
   line says what its result means, such as `ok, fails until the build` or `PROBLEM: passes already`.
   With a problem it stops with exit 2, and `What to do:` says how to fix each kind. Otherwise it prints
   a summary that starts with what a person needs: the title and path, the verdict
   (`Checks: all 6 as expected`), how many files the build may change in which chunks, the protected
   files among them, and the first sentence of each manual criterion, for you to check after the build.
   At the question, `d` prints the details (the files per chunk, a row per criterion, the names under
   Impact, the manual criteria in full, the sections the factory does not read) and asks again,
   without running a check again. `--details` prints them right away. `o` opens the spec in
   [your viewer](#the-viewer), prints its path and how it was opened, and asks again, also without running
   a check again; if the viewer fails, it prints `Could not open it:` with the reason and asks again. When
   you changed the spec in the viewer, `y` approves nothing (`changed meanwhile`): run `approve` again.
   `--yes` skips both questions, for scripts. The answer goes into `<spec>.approval.json`, with the SHA-256 of
   the text (after CRLF becomes LF), and it is committed with the spec and the rest of the ticket's
   uncommitted design output as `DEMO-1 Approve version 1: <title>`. It first checks that git can commit
   (`user.name` and `user.email`). Once you agree, it also writes the results of the checks to
   `.factory/runs/checks.json`, which git ignores, for the build to start from, see
   [Checks that are not run again](#checks-that-are-not-run-again). When you say no, it writes nothing. Run
   on a text that is approved already, it asks nothing, runs no checks, leaves `checks.json` as it is, and
   commits what is left uncommitted, such as an approval whose commit was interrupted.
3. **Build.** In the home, on the ticket's branch, with no branch option. Right after its `Building ...`
   line it says `Until it ends, do not edit files in <home> or switch its branch.`: the builder cannot
   tell your edits from its own, so an edit may be reverted or committed. Edits are not detected; a
   switched branch is. Before every step the build compares the checked-out branch with the one it started
   on, and when they differ (also a detached `HEAD`) it ends as parked before that step, names both
   branches, and says to switch back and run `factory build DEMO-1` again. The spec is never edited again,
   by anyone. If its text differs from the approved one, or the repo has moved on so that it no longer
   fits, the build refuses before any LLM call. If the spec's design output is all that is uncommitted,
   it commits it for you. Its first step takes the approval's check results when nothing they check has
   changed, and after each chunk and at the end it leaves out the checks that passed on the same files,
   see [Checks that are not run again](#checks-that-are-not-run-again).
4. **Close.** On the build's branch, before the merge, `factory close DEMO-1` in a terminal, anywhere in
   the repo. It refuses a ticket without a home, writes the skeleton of
   [the close record](#5-the-close-record), and starts the close session in the home, sharing the
   terminal. The session goes through the record with you; the factory then checks it again, whatever the
   session did or how it ended, completes it, commits it with the ticket's uncommitted design output as
   `DEMO-1 Close version 1` with the line `Factory-Close: DEMO-1 v1`, and prints the commands for after the
   merge, running none. A complete record needs no session: it is only committed; `--force` opens the
   session anyway. `--record-only` only checks and completes the record, for scripts and for the session's
   own feedback. After a rebase, a merge or commits that followed the build, it runs every check again and
   searches for removed names.
5. **Merge** the branch as you always do. A rebase between the build and the close is fine; a squash is not,
   because `factory close` finds the build by its commits. Then run the clean-up that `close` printed.

**With `/wf-design`.** `factory design DEMO-1 [description]` runs `factory start`, then opens the
`/wf-design` session in the ticket's home, with your description. `/wf-design` started by hand runs
`factory start` itself: when the home is the checkout of its session, it goes on there; when it is a
worktree, it sends you to `factory design DEMO-1`, which goes on in the worktree with the description you
gave it (attach any images again there). `/wf-design` commits each draft in the home (`DEMO-1 Draft
version 1`) and never pushes: push the branch to share a draft. It runs `factory view` when you ask it to
open the spec, and `factory check --run-checks` before it asks whether you agree. It prints `factory
approve` and `factory build` and runs neither.

`check` prints the same summary, with `Valid, and fits the repo.` and the approval's state under the path,
and says `Checks: not run` unless `--run-checks` runs them too, without asking. `--details` adds the details
and the steps with their workers. An approval records who decided what; it is not a security control.

**What a build prints.** The steps are numbered, with the chunks among them, and named by their `title`:

```
[1/4] Checking the starting point
        Checks: all 6 as expected
        ok, 100s
[2/4] Chunk 1 of 1: Read the last two branch names from their full refs
        writing the code, attempt 1 of 3
        ok, 178s, $0.44
        checking the change
        problem, 61s: check factory-tests. Trying again.
        ...
[3/4] Checking the finished work
        ok, 60s
[4/4] Reviewing the changes
        ok, 32s, $0.35

Built: WF-26 version 1, $0.79
```

After a step comes `ok`, `problem` (the chunk is tried again), `not clean` (a step with `onFail: continue`;
the build goes on, and `Look at this:` repeats it after `Built:`) or `stopped`. Then come the build report,
the records, the manual criteria `For you to check:` and the next command. A run that ends early says
`Parked, a person has to decide`, `Failed`, `Stopped by an error` or `Interrupted`, and after `Why:` the
step and the reason, such as `Chunk 2, writing the code, attempt 1 of 3: the plan is wrong`. The build
report and `factory status` show the same reason.

**A correction is a new version:** a new file ending in `.v2.md`, approved again. It starts over, without
version 1's chunks, see [After a stopped build](#after-a-stopped-build).

**Progress is in the commits.** The message of each chunk's commit ends with

```
Factory-Chunk: DEMO-1 v1 chunk 1 sha256:0123456789abcdef
```

and a chunk with such a line on the branch is never built again. A rebase keeps the lines, and so does
a squash as long as its message contains them. If they are lost, the build stops and prints the command
that records a chunk as done. After a reverted chunk, it asks for a new version.
*Known limit:* it does not notice a revert that was rebased afterwards, or the revert of a merge commit.

### The viewer

`factory view DEMO-1` opens the highest version of the spec in the ticket's home, and `factory view <path>`
that file; a draft that is not valid yet opens too. It never switches a branch.

```
$ factory view WF-41
/repo/docs/specs/wf/wf-41-factory-view.v1.md
Opened with the system's program for .md files
```

When only another branch has the spec, or a higher version of it, it opens nothing and names the branch, as
`status` does.

Without a setting it opens the file with the program that the system opens `.md` files with: `xdg-open` on
Linux, `open` on macOS, `os.startfile` on Windows. If that is Obsidian, it needs no setting: Obsidian
1.16.2 opened a spec in a worktree outside every vault. Where there is no desktop (on Linux neither
`DISPLAY` nor `WAYLAND_DISPLAY` set, on macOS and Windows `SSH_CONNECTION` set) it opens nothing and says so.

The environment variable `FACTORY_VIEWER` names another viewer, as a command. It is personal, so it is not
in `.factory/config.json`. It is split as a shell does, with quotes, but no shell runs it, so `~` and `$HOME`
are not expanded; on Windows a backslash is an ordinary character. `{path}` becomes the absolute path, else
the path is added at the end:

```bash
export FACTORY_VIEWER=code                       # VS Code
export FACTORY_VIEWER=less                       # in the terminal
export FACTORY_VIEWER='open -a Obsidian {path}'  # macOS, a given program
```

In a terminal the factory waits until the command ends, as git does with an editor, so `less` works, and a
window program that does not return by itself holds the terminal until you close it. Without a terminal, as
in the design session, it only waits 3 seconds, to notice a command that fails at once.

### Files under .claude/

Claude Code refuses a worker's edits under a `.claude` folder, even with the factory's options. So for these files
the builder edits copies, and the factory writes them back, only to the exact paths that the approved spec lists.

**Who edits what.** A path is under `.claude/` when one of its folders is named `.claude`, in any mix of upper and
lower case. The factory writes an exact path in a chunk whose folder is spelled `.claude` and that ends in `.md`:
rules, agents, skills and commands. Paths under `.claude/workflow/` and `.claude/worktrees/` are not among them. A
person edits every other file, such as `settings.json`, a hook script or `.Claude/x.md`, before or after the build:
`factory check` and `factory approve` exit with 2 for a chunk that lists one, for a glob with a `.claude` folder in
it, and for a path that is or goes through a symbolic link. A finished chunk is left out. Every file under a
`.claude` folder is protected (`**/.claude/**`), so it may change only when a chunk lists its exact path.

**The copies.** Before the builder of a chunk, the factory copies each such file to
`<step folder>/files/<path>`, with every folder named `.claude` written as `dot-claude`, and gives the builder the
brief line

```
Copies: .claude/rules/a.md -> .factory/runs/DEMO-1/<run>/steps/<step>/files/dot-claude/rules/a.md
```

for each `create` and `change`. A `delete` gets no copy: the factory deletes the file itself. After the builder,
whatever it answered, also after a failed call or Ctrl-C, the factory takes the copy if it changed, else the real
file as it is now, and writes it back when nothing is wrong with it. When something is wrong, it puts back what was
there before, and a `DONE` becomes a failed attempt with the reason in the next builder's report. The deletes
happen only after a `DONE` with nothing wrong. Then the guardrails judge the tree as for any other file. The
build prints `Written for the builder: <paths>`.

**The frontmatter.** An agent, skill or command can give itself tools, hooks or a permission mode in its
frontmatter, so a person decides about that, in the spec. The builder may add, change or remove these keys:
`name`, `description`, `paths`, `argument-hint`, `model`, `effort` and `color`. Any other top-level key keeps its
lines, or gets exactly the line that the spec states. The spec states a line in the text of the file's line in
the chunk, in backticks after the word `frontmatter`, several joined with `, `:

```
- create `.claude/agents/qa.md`: the test agent, with the frontmatter `tools: Read, Grep`, `permissionMode: plan`
```

A stated line has to be there, or the file is not written. Removing a key cannot be stated: an agent without
`tools` gets all of them, so that stays with a person, and `check` refuses a chunk that creates an agent without
stating its `tools`.

**What the summary says.** `check` and `approve` print, under the protected files,

```
The factory writes these for the builder: .claude/agents/qa.md, .claude/rules/a.md
  .claude/agents/qa.md gets the frontmatter `tools: Read, Grep`
```

and no such line when the spec lists no such files.

**After a killed build or a refused edit.** While the builder works, `.factory/runs/copies.json` names the paths
and their copies; afterwards only the refused files stay in it, with the reason, and a refused edit that a worker
made to the real file is saved as its copy. A file is open when it has a reason, or when its copy differs from the
real file. The next `factory build` then exits with 2, names each path, its copy and the reason, and calls no
worker; `factory status` shows the same notice. Take over what you need from the copy into the real file, or
leave it, delete `.factory/runs/copies.json` and build again. Without open files the build deletes
`copies.json` and goes on. When a build parks because the last attempt's edit was refused, write version 2 if
the spec has to state another frontmatter line, or edit the file yourself.

### The proof of new checks

A `new` check fails before the build, but usually only because its test does not exist yet. The builder
writes both the test and the code, so a test that checks nothing would pass. The `guardrails` step
therefore proves each new check once, in the chunk where it becomes due, after everything else in the step
has passed:

1. **Set aside.** Every file that differs from the state before the first chunk that covers the check, and
   that does not match `testPaths` in `.factory/guardrails.json`, is copied to `.factory/runs/set-aside/`,
   with the baselines under `shrinkOnlyPaths`. The ticket's design output, such as a build report, and
   files under `.claude/workflow/` and `.claude/worktrees/` are never set back.
2. **Set back.** Those files get their content from before; a file that the chunk created is deleted.
3. **Run.** Each check runs on that tree and has to fail. A timeout or a command that cannot start counts
   as failing.
4. **Put back.** The copies are restored, baselines included, and the factory checks that the tree is the
   one that passed the guardrails.

It runs in the ticket's checkout, not in a worktree, so ignored files such as `.venv` or `node_modules`
are there. A check that passes without the code is a failure of the kind `unproven`, and the chunk is tried
again with that report for the builder. When only test files differ from the state before, the check is
not run. The result goes into the chunk's commit message, after the `Factory-Worker:` lines:

```
Factory-Proof: prove: fails without the code
Factory-Proof: docs: not tried, only tests changed
```

Without `testPaths`, or with an empty list, there is no proof and the build goes on; the summary of `check`
and `approve` and the build report say `New checks are not tried without the code: testPaths is missing or
empty in .factory/guardrails.json`. The `verify` step and `factory close` prove nothing.

**What it shows, and what not.** It shows that each new check depends on code that the build changed: a test
that asserts nothing, or that only tests itself, is caught. It does not show that the test is good. For a new
module, a check fails without the code whatever its test asserts, and a check that runs several tests fails
as soon as one of them does. Lines that the build removed from tests that existed before are not stopped
either; the build report lists them, see below.

**In the build report.** The table of criteria has a column `Without the code`: `fails`, `passes`, `not
tried, only tests changed` or `not tried` (no proof, a chunk recorded by hand or built by an older factory)
for each new criterion, also for chunks of earlier runs, from their `Factory-Proof:` lines. The section
`## Removed from existing tests` lists, per test file that existed before the first chunk, the lines that
the build removed, at most 30 per file; changes in white space alone are left out. A passed build then
says `Look at this: Existing tests: <n> lines removed from <n> files, see the build report`.

**When it parks a build.** After the last attempt with `unproven`, the build parks with the chunk's work
uncommitted. Read the check's test: does it test the behaviour of the criterion, or only that a file or a
name exists? The ways on are the usual ones, see [After a stopped build](#after-a-stopped-build):

- **Fix the code** when the test can depend on the behaviour: make it fail without the chunk's code, then
  build again.
- **Correct the plan** when the check cannot depend on this chunk's code, for example because an earlier
  commit outside the build already has it, or because the check is in the wrong chunk: write version 2.
- **`testPaths` is wrong** when a test file was set back with the code, or a code file was taken for a
  test: correct `testPaths` and commit it, then build again. No chunk can change that file.

**A killed build.** There is one `.factory/runs/set-aside/` per checkout, and it exists only during a
proof. It holds `manifest.json`, `aside/` with the files as the chunk left them, and `back/` with the same
files from before. When a build is killed in between, `factory status` names the files that are set aside,
and the next `factory build` of any ticket in that checkout puts them back first, once the build's lock is
deleted. When one of those files was edited since, or `HEAD` moved, it restores nothing and exits with 2:
copy what you need from `.factory/runs/set-aside/aside/`, then delete `.factory/runs/set-aside`.

### Checks that are not run again

A check that passed is not run again in a build while its command and the files it checks are the same. The
finished code is still proved by every check.

**The files.** Before a step runs checks, the factory lists the files of the working tree: path, mode and git's
hash of the content of each file that git tracks, or that is new and not ignored. The ticket's design output
and the paths under `.claude/workflow/` and `.claude/worktrees/` are left out. A chunk before and after its
commit gives the same list. A check's key is a hash over its id, its command, the shell and the list. A project
check with `paths` in `.factory/guardrails.json` also has a narrow key, over the globs and only the files that
match them. Only a check that really ran and passed counts, with both keys, also when the attempt then fails for
another reason; the keys are kept in memory, for this build only.

| Step | A check is not run when |
|---|---|
| `preflight` | `factory approve` got the expected result with the same key: `pass`, or for a new check `fail` or `not started` |
| `guardrails` | it passed earlier in this build with the same key or the same narrow key |
| `verify` | it passed earlier in this build with the same key; `paths` does not count here |

So after a chunk that changed no file under a check's `paths`, that check is not run, and it runs in `verify`.
Globs that are too narrow are found there, and the build fails as it does whenever `verify` fails. After a
failed attempt, the checks that passed before the failing one count as passed on those files; the ones after
it do not.

**From the approval.** `factory approve` writes its results, with their keys, to `.factory/runs/checks.json`
in the checkout, which git ignores, and replaces an earlier file. `preflight` reads it, whatever its age, and
never writes it. A file that is missing, cannot be read or has another shape counts as missing: every check
runs, and nothing is said about it. A build that goes on after finished or resumed work runs no checks in
`preflight`, as before, and does not read the file. A file that a builder writes changes nothing in that
build: it was read before the first builder started.

**What you see.** A check taken from the approval has `, not run again` after its line in the first step. In
`guardrails` and `verify` the build prints, before the checks run,

```
        Not run again, nothing they check has changed: frontend-types, frontend-tests
```

and no line when nothing is left out. In the step's report the factory adds each check that was left out to
`checksRun`, as `{"id": ..., "exit": 0, "seconds": 0, "reused": true}`: in `verify` always, in `guardrails`
when the other checks passed. So the build report still gives each criterion its result.

**What is not noticed.** Only the listed files count. A change to a file that git ignores (such as `.env`), to
installed packages, to Docker images, or to git's history for a check that reads it, does not make a check run
again, within a build or from the approval to the build. A check that would now fail then counts as passed until
CI runs it, or `factory close` when the branch was rebased or got commits after the build. When in doubt, delete
`.factory/runs/checks.json` before the build. `factory close` and `factory check --run-checks` run every
check and neither read nor write the file, and the proof of new checks always runs its checks.

When to give a check `paths`, and the rule that a check with `paths` neither needs files that another check
makes nor makes files that another check needs, is in
[the guardrails reference](../phiwer/references/guardrails.md#in-a-build).

### After a stopped build

A build that stops after `preflight` prints the ways on, with every command. `factory status DEMO-1` prints
them again at any later time, with the reason from the build report, the finished chunks, the uncommitted
files and the stashes. If another branch has a newer version or a newer build, it names that branch instead.

| What was wrong | Way on |
|---|---|
| Neither the code nor the plan, for example a cost limit or a crashed worker | Run it again. Or stash the chunk's uncommitted work and start the chunk over. |
| The code | Fix it in the files that the chunk lists, then build again. When every chunk is committed, for example after a failed `verify`, commit the fix and build: that goes straight to `verify`. |
| The plan | Run the printed git commands, then write version 2 in the home. |

`/phiwer:wf-design DEMO-1` helps you choose: it runs `factory status`, reads the build report, says what failed
and recommends a way on. For the first two it prints the command and ends. For the third it runs the printed git
commands once you agree, writes version 2, and goes through the design gates that the change touches.
`factory close` closes the highest version, the close session names the earlier ones in the close record, and
the clean-up that it prints lists the ticket's stashes and the old branches that you can delete.

**Going on with a chunk** needs no option. When a build of this version got past `preflight` before, a
chunk is open, and every uncommitted file is one that the open chunk lists, the build checks that work first,
and it goes to a worker only if it fails. The commit still lists the deviations that the earlier run's worker
reported, as long as that run's folder exists. Any other uncommitted file is refused, with a pointer to
`factory status DEMO-1`; so are the spec's own records, such as its token ledger, when they are uncommitted
and the chunk does not list them: commit or restore them first. When `status` runs outside the home, its
ways on start with `The files are in <home>.`, and each git command has `-C <home>`, so that it works where you
are. The same goes for the clean-up after a close, which has `git -C <main checkout>` when `close` runs in a
worktree, and for the command that records a chunk.

**Where version 2 starts:**

- **No chunk is committed:** on the same branch, after the unfinished work is stashed.
- **A chunk is committed:** on a new branch, `demo-1-v2`, that starts right before the first chunk commit, so
  commits made earlier on the branch are kept. The commands stash the unfinished work and commit version 1's
  spec, approval, ledger and build reports there. Other commits made after the first chunk stay behind; they are
  listed, for you to cherry-pick.
- **A chunk was recorded by hand,** with an empty commit: the new branch starts at the merge base with the
  default branch, because the commit's parent holds the chunk's code already.
- **`demo-1-v2` exists already:** the commands switch to it and add only the records that it lacks.

## What the steps pass on

Blue steps are code and orange ones call an LLM. The grey shapes are what one step leaves for the next.

```mermaid
flowchart TB
    spec(["spec"]) --> approve["approve"]
    approve --> approval(["approval"])
    approval --> preflight["preflight"]
    preflight -- "open chunks, one at a time" --> implement

    subgraph chunk [" "]
        implement["implement"]
        implement --> changes(["uncommitted<br/>changes"])
        implement --> answer(["builder's<br/>answer"])
        changes --> guardrails["guardrails"]
        guardrails -. fail .-> failure(["failure<br/>report"])
        failure -. "next attempt" .-> implement
        guardrails -- pass --> commit["commit"]
        answer --> commit
        commit --> commits(["chunk<br/>commit"])
        commits -- "progress.md,<br/>next chunk" --> implement
    end

    commits -- "after the last chunk" --> verify["verify"]
    verify --> results(["check<br/>results"])
    verify -- "pass: change.diff,<br/>progress.md" --> review["review"]
    review --> findings(["findings"])
    results --> report["report"]
    findings --> report
    report --> output(["build report,<br/>token ledger"])

    classDef llm fill:#fde7c8,stroke:#b45309,color:#1f2937
    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#1f2937
    classDef artifact fill:#f3f4f6,stroke:#6b7280,color:#1f2937
    class implement,review llm
    class approve,preflight,guardrails,commit,verify,report code
    class spec,approval,changes,answer,failure,commits,results,findings,output artifact
    style chunk fill:none,stroke:#6b7280,stroke-dasharray:4
```

The dashed box repeats for each chunk. If the last attempt fails, or the builder stops, the run goes
straight to `report`, and so does a failed `verify`.

| Artifact | What is in it | Used by | Kept in |
|---|---|---|---|
| Spec | the files each chunk may change, checks, criteria | every step | git |
| Approval | SHA-256 of the spec, check results before the build | `preflight`, `report` | git |
| `checks.json` | the approval's check results, with their keys | `preflight` | `.factory/runs/`, which git ignores |
| Uncommitted changes | the builder's work on one chunk | `guardrails`, `commit` | working tree |
| Copies, `copies.json` | the builder's copies of the files under `.claude/` that the chunk lists; the paths, and the refused files with the reason | `implement`, then `preflight` and `status` while one is open | step folder; `.factory/runs/` |
| Builder's answer | status, deviations, spec gaps | the runner, `commit` | run folder |
| Failure report | what failed and the end of its output | the next attempt | run folder |
| Chunk commit | the changes; in its message the deviations and the `Factory-Chunk` line | `preflight` of a later build, `verify`, `report` | git |
| `progress.md` | message and file list of each chunk commit; for a builder also the due checks of its chunk's criteria, which it runs, and the others, which the factory runs after it (after a failed attempt it runs them all) | `implement`, `review` | run folder |
| `change.diff` | everything on the branch | `review` | run folder |
| Check results | pass or fail for every check; a check that was not run again has `"reused": true` | `report` | run folder |
| Findings | severity, place, problem, suggestion | `report` | run folder |
| Build report, token ledger | the result for people, and the token counts | you | git |

The run folder is `.factory/runs/<id>/<run>/`, which git ignores. The keys of the checks that passed in a
build are kept in memory only, see [Checks that are not run again](#checks-that-are-not-run-again).

## The five formats

Every format but the close record has a JSON Schema in [`schemas/`](schemas).

### 1. Input: the spec

One Markdown file, `docs/specs/demo/demo-1-slugify.v1.md`: the folder is the part of the ID before the
`-`, and the highest version counts. [`spec-template.md`](spec-template.md) explains every section,
and [a complete example](tests/fixtures/complete/docs/specs/demo/demo-2-slugs.v1.md) is among the
tests. Any tool or person can write one. The shortest spec looks like this:

```markdown
---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Add slugify

## Problem
Article addresses are typed by hand and contain typos.

## Plan
`slugify` in `textkit.py` builds an address from a title.

## Assumptions
- A1 [accepted]: Titles are in English. If wrong: other letters count as separators.

## Decisions
None

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
Transliteration.

## Checks
- slug-tests: `python3 -m unittest tests.test_slugify`

## Acceptance criteria
- AC1 [new: slug-tests]: When the title is `Hello, World!`, `slugify` shall return `hello-world`.

## Chunks

### Chunk 1: Add slugify
- covers: AC1
- change `textkit.py`: add `slugify`
- create `tests/test_slugify.py`: AC1
```

- **The file lines are a permission:** a chunk that changes any other file, or does something else
  with a listed one, fails. A listed file that was not created or deleted fails too.
- **A criterion names a check,** from `## Checks` or from `.factory/guardrails.json`. With `new` it has to
  fail before the build and runs from the last chunk that covers it. With `unchanged` it has to pass
  all the time. `manual` is for a person, after the build.
- **A `removed` name** under Impact may not be left in any file except those under `keep`.

The runner reads this into [`spec.schema.json`](schemas/spec.schema.json); `check --json` prints it.
The approval has [a schema](schemas/approval.schema.json) too.

### 2. The build steps

[`defaults/build.json`](defaults/build.json), or the project's own `.factory/build.json`. Each
step has an `id` and exactly one of:

| Key | The step is |
|---|---|
| `uses` | a built-in action: `preflight`, `guardrails`, `commit`, `checks` |
| `run` | a shell command; exit 0 passes |
| `prompt` | an LLM call: a prompt file, a `role`, `access` (`read` or `write`), a `brief`, and a JSON Schema for the answer (`output`) |
| `forEach: chunk` | a group of steps, repeated per chunk |

To add a linter to every chunk, put `{"id": "lint", "run": "npm run lint"}` after `implement`.

- **`verdict`** says how code derives pass or fail from an LLM's answer: the reviewer lists
  findings, and the runner decides what they mean.
- **`onFail`** is `retry` (default in a group: start the chunk again with the failure report, up
  to `maxAttempts`, then park), `halt` (default elsewhere) or `continue` (record only).
- **Not configurable:** a group ends with `guardrails` and then `commit`, and only a step in a
  group may write. So no workflow can commit unchecked work. The build report is not a step: every
  run that gets past `preflight` writes one.

A step may have a `title`, which a build prints in place of its `id`; the default workflow gives each step
one, such as `Checking the starting point` for `preflight`. On a `forEach` group it has no effect.

Paths are relative to the workflow file. The checks themselves are in `.factory/guardrails.json`,
see [the guardrails reference](../phiwer/references/guardrails.md); a build needs that file committed.

### 3. Workers

Built-in defaults, overlaid by `.factory/config.json`. `roles` maps a role to a worker, and
`--worker builder=<name>` overrides it for one run. The spec has no say.

```json
{
  "version": 1,
  "roles": {"reviewer": "other"},
  "workers": {
    "other": {"adapter": "command", "command": ["other-cli", "--schema", "{schema_file}", "--out", "{output_file}"]}
  }
}
```

- **`claude`** runs Claude Code headless, without personal settings, hooks, plugins or MCP
  servers, so that it behaves the same for everyone.
- **`command`** runs any program. It gets the prompt on stdin and returns one JSON object that
  fits the schema, in `{output_file}` if the command names it, else on stdout. It edits files in
  the current folder. `other-cli` is a placeholder; no second vendor has been tried yet.

`design` is the interactive session that `factory design` starts in the ticket's home, sharing the
terminal. Its `command` is an argv, not a shell string. `{ticket}` becomes the ID in upper case and
`{description}` the description's words joined by single spaces; an argument with `{description}` is
stripped of white space around it. `{folders}`, as a whole argument, becomes one argument per folder that
the session needs in a workspace, each made from `design.folder` with `{folder}` as the folder's absolute
path; in a code repo it becomes nothing. A project's `design` replaces the default whole, so keep
`folder` when you change `command`:

```json
{
  "version": 1,
  "design": {"command": ["claude", "--model", "opus", "{folders}", "/phiwer:wf-design {ticket} {description}"],
             "folder": "--add-dir={folder}"}
}
```

After the session, `factory design` prints `factory status` of the ticket and, when the spec is not
approved, validates it as `factory check` does, without running its checks.

`close` is the interactive session that `factory close` starts in the ticket's home, in the same way.
`{ticket}` becomes the ID and `{prompt_file}` the path, relative to the home, of the prompt that the factory
writes to `.factory/runs/<id>/close/prompt.md`: the facts of the ticket, then
[`prompts/closer.md`](prompts/closer.md). A project's `close` replaces the default whole:

```json
{
  "version": 1,
  "close": {"command": ["claude", "--model", "sonnet", "Read {prompt_file} and follow it, to close {ticket}."]}
}
```

A builder has a shell and is **not sandboxed**. The guardrails judge what it leaves in the repo,
not what it does elsewhere. Run builds in a container when that matters.

### Config keys

`.factory/config.json` is committed, and validated against [`config.schema.json`](schemas/config.schema.json).
Without the file the defaults of [`defaults/config.json`](defaults/config.json) apply. A key of the file
replaces the default, except `roles` and `workers`, which are merged by name. The factory does not read
`.claude/workflow/project-config.json`: if the project's `specDir` is not `docs/specs`, it has to be in both
files.

```json
{"version": 1, "specDir": "docs/my-specs"}
```

| Key | Meaning | Default |
|---|---|---|
| `version` | the integer `1`; required | |
| `specDir` | the folder of the specs, one subfolder per ID prefix | `docs/specs` |
| `reportDir` | the folder of the build reports | `docs/builds` |
| `maxCostUsdPerRun` | the cost limit of one build, in USD: once its LLM calls have cost this much, it stops before the next one | `25` |
| `worktrees` | `true`: a new ticket gets a worktree of its own; `false`: `factory start` switches the checkout it runs in, see [Where a ticket is worked on](#where-a-ticket-is-worked-on) | `false` |
| `setup` | a shell command that sets up a ticket's worktree, such as `script/setup`; `factory start` and `factory design` run it in every worktree they start, never in the main checkout, see [The setup of a worktree](#the-setup-of-a-worktree). Not empty | |
| `design` | the design session of `factory design`; replaces the default whole | |
| `design.command` | its argv, with `{ticket}`, `{description}` and `{folders}`, which as a whole argument becomes one argument per folder of the repos in a workspace, and nothing in a code repo | `["claude", "{folders}", "/phiwer:wf-design {ticket} {description}"]` |
| `design.folder` | one argument of `{folders}`, with `{folder}`, the absolute path of a folder | `--add-dir={folder}` |
| `close` | the close session of `factory close`; replaces the default whole | |
| `close.command` | its argv, with `{ticket}` and `{prompt_file}` | `["claude", "--model", "sonnet", "Read {prompt_file} and follow it, to close {ticket}."]` |
| `roles` | the worker of each role, `builder` and `reviewer`; `--worker <role>=<name>` overrides one for a run | `{"builder": "opus", "reviewer": "opus"}` |
| `workers` | the workers by name; the built-in ones are `opus` and `sonnet`, whose values are the defaults below. A worker of the file replaces the built-in one of the same name whole | |
| `workers.<name>.adapter` | `claude` or `command`; required | `claude` for both |
| `workers.<name>.model` | the model; required for `claude` | `claude-opus-5-5` for `opus`, `claude-sonnet-5-5` for `sonnet` |
| `workers.<name>.effort` | the effort, passed to Claude Code as `--effort` | `medium` for both |
| `workers.<name>.maxCostUsd` | the cost limit of one LLM call, in USD | `5` for `opus`, `3` for `sonnet` |
| `workers.<name>.timeoutSec` | after this many seconds the call is stopped and fails | `3600` for both |
| `workers.<name>.command` | the argv of a `command` worker, and only there; with `{prompt_file}`, `{schema_file}`, `{output_file}`, `{model}`, `{effort}` and `{access}` | |

So by default the builder and the reviewer run on Opus, the design session on the model that
`/wf-design` asks for in its first turn and on your own default model after that, and the close session on
Sonnet. To run the whole design session on one model, set `design.command`, as in the example under
[Workers](#3-workers).

### 4. Output

- **Build report:** `docs/builds/<id>-v<version>-<run>.md`, `type: Build Report`. One per run, never
  overwritten, also when the run parks or fails. It holds the result, every criterion with its check
  before the build and now, deviations, review findings and cost. If git refuses to commit it, or the
  checkout was switched to another branch during the build, it stays in the run's folder below, and the
  build prints a warning. After a switch nothing in the tree, the index or the ledger is touched.
- **Records:** `.factory/runs/<id>/<run>/steps/<n>-<step>/` holds `input.json`, the prompt,
  the raw answer and `result.json` of every step, all in [one shape](schemas/step-result.schema.json).
  Git ignores the folder.

### 5. The close record

One Markdown file beside the spec, `<spec without .md>.close.md`, `type: Close Record`. The first
`factory close` writes its skeleton; the close session fills in these parts with you, and
`factory close --record-only` checks them:

| Section | What a person or the close session writes |
|---|---|
| Manual criteria | `- AC3 [pass]: <what was seen>` or `- AC3 [accepted]: <why>`, for each `manual` criterion |
| After the build | `- build review: <text>` when the build's review was not clean; `- review <from>..<to>: <text>` when commits followed the build, up to the newest one, with commit ids and not names such as `HEAD` |
| Earlier specs | `- supersedes DEMO-1: <text>` or `- changes DEMO-1: <text>`; for a spec outside `specDir`, its path in backticks after the ID |
| Retrospective | prose |

The first three are strict, like the spec, and say `None` when nothing applies. Everything from
`## Generated by factory close` on belongs to the factory: the spec's hash, the approval, the build, the
earlier versions with their runs, results, cost and last report, the commits after the build, whether the
checks ran again, the cost and the tokens.

- **It finds the build** by the `Factory-Run` line of the commit that added the build report. After a
  squash merge that commit is gone, so close before the merge.
- **Commits that do not count** as coming after the build: those that only change the ID's specs,
  approvals, assets, ledger, build reports or close record, and those with the line
  `Factory-Close: DEMO-1 v1` in their message. A merge always counts.
- `close.py` never commits, and any other uncommitted file is a problem. The close session commits fixes,
  and rule and roadmap changes with the `Factory-Close:` line, but never the record: `factory close`
  commits it after the session, with the ticket's uncommitted design output such as the token ledger. A
  record that is complete but not committed makes `factory status` name `factory close DEMO-1`.

## Evals

Every step is (repo + input) → (verdict + output), so every step can be tested alone. A case is
a folder `evals/<step>/<name>/`:

```
case.json    step, input, graders
repo/        the repo the step starts from
change/      optional: files laid over it, committed or not
hidden/      optional: tests the worker never sees, used for grading
```

Graders are code, never an LLM: `verdict`, `output` (a value or list item in the answer),
`guardrails`, and `command`.

```bash
factory eval review --trials 5                              # one step
factory eval review --trials 5 --worker reviewer=sonnet \
    --baseline .factory/runs/evals/<earlier>/results.json       # compare with an earlier run
```

To improve a step: turn a build that went wrong into a case, run the cases for a baseline, change
the prompt or the worker, and compare. The prompts are [`prompts/implementer.md`](prompts/implementer.md)
and [`prompts/reviewer.md`](prompts/reviewer.md). The specs of the cases need no approval.

## Code

`engine.py` is the loop, with the whole policy in `decide()`. `steps.py` runs one step,
`workers.py` is the only file that knows a vendor, `workflow.py` reads the steps and config,
`report.py` writes the output, `evals.py` runs the evals. For the spec: `contract.py` reads it,
`against_repo.py` compares it with the repo, `approval.py` writes and verifies the approval,
`progress.py` reads the finished chunks from the commits, `status.py` says where a spec stands and how to go
on, and `close.py` checks and completes the close record. `design.py` starts the interactive design
session in the ticket's home, `close_session.py` runs the close around its session and commits the record,
and `session.py` runs an interactive session there, sharing the terminal. `workspace.py` handles a
workspace: the list of repos, `repo add`, `design` and `status` for several repos, and the choice of the repo for the
other commands. `viewer.py` opens a spec for
`view` and `approve`, with `FACTORY_VIEWER` or the system's program. `commands.py` prints the commands that
messages name so that they work in the folder where the command was started. `rules.py` finds the rule files
that apply to a set of paths, for the briefs of the builder and the reviewer and the facts of the close session. `copies.py` says which files under `.claude/` the factory writes for the builder,
makes their copies, checks their frontmatter and writes them back.

```bash
python3 factory/tests/run_parallel.py            # no LLM calls
```

### Build this repo with the factory

Use the installed factory. It is a copy, so a build does not change it, and the checkout's own code
refuses to build the repo it runs from. After the merge, update the install with
`uv tool upgrade phiwer-factory`.

```bash
cd "$(factory start WF-20)"
factory build WF-20
```
