# A ticket in several repos

Read this only when Step 0 of the skill sends you here: `ROOT` has the file `.factory/repos.json`, so it is
a **workspace**. From here on this file leads, and it wins over `SKILL.md` where they differ.

**The rule.** This session never writes, commits or switches a branch in a main checkout of a code repo.
It reads there. It writes only in the workspace and in a ticket's home, which is a worktree.

## The folders

- **The workspace**: `ROOT`. A git repo beside the code repos. `factory design` started this session here,
  and the session stays here: it never ends to move to another folder.
- **The list**: `{ROOT}/.factory/repos.json`. Name to `url`, `for` and `alsoCalled`. The name is also the
  folder: `five-forks` is `<parent of ROOT>/five-forks`, the repo's **main checkout**, the developer's own.
- **The ticket's folder**: `{ROOT}/<prefix>/<id>`, with `<prefix>` the ID's part before the first `-` and
  `<id>` the ID, both lower case (`OPS-15` → `ops/ops-15`). It holds `notes.md`.
- **A home**: the checkout of a repo that is on the ticket's branch, usually
  `<main checkout>.worktrees/<id>`. A repo's spec, its context file and its draft commits are there.

`factory design` gave this session access to each main checkout and to its `.worktrees` folder. Read a
repo's files with absolute paths, and run git there with `git -C <folder>`.

## What of `SKILL.md` applies

| Part of `SKILL.md` | In a workspace |
|---|---|
| Step 0, the factory's version | checked first, once, before anything else |
| Step 0, config | read per repo with a spec, from its main checkout; when the two `specDir` differ, the person changes and commits it on the repo's default branch, and the session waits |
| Step 0, the ticket's home; Step 1; Step 2 | replaced by the numbered steps below |
| Step 2b and every other Jira part | not done |
| Step 3, the check of the factory's files in `HEAD` | done in the home, with `git -C "<home>"`; a missing file is written in the home, and the person commits it with the `git -C "<home>" commit` command that the session gives |
| Steps 3 to 7 | done per repo with a spec, with its home as `ROOT`, in the order of `notes.md`; the approval is asked per spec, and the rounds of goldfish and critic count per spec |
| Step 8 | the draft commit and the look for other uncommitted files are done in each home, with `git -C "<home>"`; the tokens and the hand-over once, as in step 7 below |

Every `factory` command of Steps 3 to 8 runs in the workspace, with `--repo <name>` as the first argument
after the command, for example `factory check --repo five-forks <ID>`. Git runs as `git -C "<home>" ...`,
for example `git -C "<home>" status --porcelain`. The token script runs once for the workspace (step 7
below). The goldfish and the critic get the absolute path of the spec, and nothing else.

What this session gives the person to run, in Order and in the hand-over, can be pasted in the workspace:
never a line that says to go to another folder. The session's own other commands may still use `cd`.

## `notes.md`

`{ROOT}/<prefix>/<id>/notes.md` holds what no single repo owns. It is plain markdown with these headings, in
this order:

```markdown
# <ID> <title>

## Problem
## Decisions
## Contracts
## Repos
## Order
## Considered and not chosen
## Facts
## Open
```

Write every decision into it when it is made, not at the end: a decision that lives only in the
conversation is lost at compaction. A new start of `factory design <ID>` goes on from this file. The session
does not commit it; the factory commits the ticket's folder when the session ends.

## Steps

### 1. Find out where things stand

In the workspace, read `.factory/repos.json`, `<prefix>/<id>/notes.md` if it exists, and the discovery that
the description or the notes name, at the path given there. Then:

- Run `factory status <ID>` in the workspace. It shows each repo that has a home for the ticket, under
  `== <name>: <home>`. Run `factory status --repo <name> <ID>` in the workspace for each repo that it shows,
  because only then the exit code tells something. For a repo with a spec, go by Step 1 of `SKILL.md` from
  its case "A spec exists" on, with the home as `ROOT`; `references/stopped-build.md` applies there too.
- Find the ticket's roadmap entry by its exact ID. Search a `ROADMAP.md` at the root of the workspace, if
  there is one, and the roadmap of each repo of the list: the `roadmapFile` in
  `<main checkout>/.claude/workflow/project-config.json`, a path from the repo's root, else a `ROADMAP.md`
  at the root of the main checkout. Only a heading with the whole ID is the entry: OPS-1 does not find
  OPS-15. Read a repo's roadmap as step 2 says: from the default branch when the main checkout is on
  another one, for example
  ```bash
  git -C <main checkout> show <default branch>:<roadmap file> | grep -nE '^#+ (.*[^A-Za-z0-9-])?OPS-15([^A-Za-z0-9-]|$)'
  ```
  With no entry, the user's description is enough, for example for a ticket in Jira. With several, ask the
  user which one is meant.
- Look for the ticket without a home, in each repo that the notes name or, without notes, in every repo of
  the list, from the workspace:
  ```bash
  git -C <main checkout> for-each-ref --format='%(refname)' 'refs/heads/<id>' 'refs/heads/<id>-v*' 'refs/remotes/origin/<id>' 'refs/remotes/origin/<id>-v*'
  ```
  A branch that it finds is where that repo goes on, with step 5.

### 2. Name the repos

Say which repos the ticket touches, and why, and let the user correct it. When one is missing from the
list, tell the user to run `factory repo add <git URL>` in a terminal, in the workspace, and then to start
`factory design <ID>` again, also in the workspace; the new session goes on from the notes. Write what is settled into
`notes.md` first.

Before reading in a repo:
- Look at its branch, commit and uncommitted files, with `git -C <main checkout> status` and
  `git -C <main checkout> log -1`. When the checkout is not on the default branch, or a file that matters has
  changed, say so, and read the default branch with `git -C <main checkout> show <branch>:<file>` and
  `git -C <main checkout> grep <text> <branch>`, because a home starts there. Give a researcher that ref
  too. The roadmap of step 1 is read the same way. Once the repo has a home, read there.
- Read its `AGENTS.md`, or `CLAUDE.md`, and its `.claude/rules/`: they do not load by themselves.

### 3. Design together

The advice of Step 4 of `SKILL.md` on planning, and Step 5's researcher, apply here: one researcher per repo
and question, with the repo's folder, and the ref to read, as its scope. Gates, `factory check`, goldfish
and critic come later, for each spec.

Write every decision into `notes.md` when it is made. When a spec is written, its gates 1 to 4 pass with
what the notes settled.

### 4. Agree on a tier per repo

Agree on a tier for each repo with the user, and record it under Repos with the commit that was read.
- Medium and large get a spec.
- A small change is not made in this session; it goes under Order (step 6).
- A repo that belongs to someone else, or that has no `.factory/guardrails.json` and shall not get one, is
  only read. What it needs is a line under Order for its owner.

When every repo is small, no spec is written: go on with step 6.

### 5. Write the specs

First run `factory start --repo <name> <ID>` in the workspace for every repo with a spec, before any spec
is written, for example `factory start --repo five-forks OPS-15`. The path that it prints on standard
output is the home. For a ticket without a home it always creates a worktree, whatever the repo's config
says, and changes nothing in the main checkout. In a worktree it also runs the repo's setup, the key `setup`
of its `.factory/config.json`, which can install packages for a minute or more: run each command with the
longest timeout that the tool allows. Its exit 2 can also be a failed setup; the worktree then stays, and the
message says how to run it again. Then, per repo:

- **The home is the main checkout**, because the developer started the ticket there: stop for this repo.
  Ask the person to switch it back to the default branch, then run the command again. It then makes a
  worktree on the branch. Never work in the main checkout.
- **The command is refused, or the home is not on a branch of the ticket**: show the message and go on with
  the other repos. Write what is open as a line in `notes.md`, under Open.
- Look for a spec of the ticket in the home before writing one (the glob of Step 1 of `SKILL.md`). When there
  is one, go by Step 1 of `SKILL.md`.
- Then write it by Steps 3 to 7 of `SKILL.md`, with the home as `ROOT`.

A spec stands alone: it names `notes.md` and the other repos, but repeats what its builder needs.
- A contract between two repos has the same words in both specs, copied from `notes.md`.
- A claim about another repo has as its source the repo, the commit and the file, without backticks, because
  the factory looks for a path in backticks in the spec's own repo. For example: five-forks at dd9105f,
  docker/compose.yml.

### 6. Write the order

Order in `notes.md` is a numbered checklist of everything that is left: approvals, builds, merges, small
changes, and steps by hand such as applying a change on a host, checking it, or waiting some days. Each
line names the repo, what has to be finished first, and a command that can be pasted in the workspace:
a `factory` command with `--repo <name>` first after the command, and a git command with the folder inside
`git -C <folder> ...`. No line says to go to a folder. A step that no command does, such as applying a
change on a host, stays prose. For example:

```markdown
1. [ ] server-provisioning: `factory approve --repo server-provisioning OPS-15`
2. [ ] server-provisioning, after 1: `factory build --repo server-provisioning OPS-15`
7. [ ] five-forks, after 6: `factory design --repo five-forks OPS-15 "Delete deploy/ and docker-compose.yaml"`
8. [ ] five-forks, after 7: `git -C ~/sources/five-forks.worktrees/ops-15 commit -a -m "OPS-15 Delete the deploy files"`
```

A small change has a line each for:
1. the command `factory design --repo <name> <ID> "<what to change>"`, which runs in a worktree when the
   ticket has no home in that repo;
2. the commit in its home, `git -C <home> commit ...`;
3. the merge, `git -C <main checkout> merge <branch>`;
4. removing the worktree and the branch, `git -C <main checkout> worktree remove <home>` and
   `git -C <main checkout> branch -d <branch>`.

When one repo's build passes and another's parks, Order says whether the first may be merged alone. The
factory does not check it.

The person ticks the lines off and commits the ticks in the workspace.

### 7. Finish

1. **The context files.** Write `{ROOT}/.claude/workflow/{TICKET}-context.json` in the workspace with
   `featureId`, `tier` (the highest tier of the repos) and `lastPhase` (`wf-design`), keeping its other keys.
   Each home gets its own context file, `<home>/.claude/workflow/{TICKET}-context.json`, as in Step 3 of
   `SKILL.md`, without tokens, because `factory close` reads it there.
2. **The drafts.** In each home, commit the draft and look for other uncommitted files, as in Step 8 of
   `SKILL.md`, items 2 and 3, with the home as `ROOT` and git as `git -C "<home>" ...`.
3. **The tokens.** Run the token script once, in the workspace, with the phase key as in Step 8 of
   `SKILL.md`:
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{ROOT}/<prefix>/<id>" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   The session does not commit in the workspace: the factory commits the ticket's folder when the session
   ends.
4. **The hand-over**, once: show Order from `notes.md`, and say that the person runs its commands in a
   terminal, in the workspace, as they stand, and ticks the lines off there.

Do not start implementation in this session, not even of a small change.
