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
| Step 3, the check of the factory's files in `HEAD` | done in the home; a missing file is written and committed there by the person |
| Steps 3 to 7 | done per repo with a spec, with its home as `ROOT`, in the order of `notes.md`; the approval is asked per spec, and the rounds of goldfish and critic count per spec |
| Step 8 | the draft commit and the look for other uncommitted files are done in each home; the tokens and the hand-over once, as in step 7 below |

Every command of Steps 3 to 8 runs in the home, as `cd "<home>" && <command>`, for example
`cd "<home>" && factory check <ID>`. The one exception is the token script, which runs once for the workspace
(step 7 below). The goldfish and the critic get the absolute path of the spec, and nothing else.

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
  `== <name>: run its commands in <home>`. Run `cd "<home>" && factory status <ID>` again in each home that
  it shows, because only there the exit code tells something. For a repo with a spec, go by Step 1 of
  `SKILL.md` from its case "A spec exists" on, with the home as `ROOT`; `references/stopped-build.md` applies
  there too.
- Look for the ticket without a home, in each repo that the notes name or, without notes, in every repo of
  the list, from the workspace:
  ```bash
  git -C <main checkout> for-each-ref --format='%(refname)' 'refs/heads/<id>' 'refs/heads/<id>-v*' 'refs/remotes/origin/<id>' 'refs/remotes/origin/<id>-v*'
  ```
  A branch that it finds is where that repo goes on, with step 5.

### 2. Name the repos

Say which repos the ticket touches, and why, and let the user correct it. When one is missing from the
list, tell the user to run `factory repo add <git URL>` in a terminal, in the workspace, and then to start
`factory design <ID>` again there; the new session goes on from the notes. Write what is settled into
`notes.md` first.

Before reading in a repo:
- Look at its branch, commit and uncommitted files, with `git -C <main checkout> status` and
  `git -C <main checkout> log -1`. When the checkout is not on the default branch, or a file that matters has
  changed, say so, and read the default branch with `git -C <main checkout> show <branch>:<file>` and
  `git -C <main checkout> grep <text> <branch>`, because a home starts there. Give a researcher that ref
  too. Once the repo has a home, read there.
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

First run `factory start --worktree <ID>` in the main checkout of every repo with a spec, before any spec
is written: `cd "<main checkout>" && factory start --worktree <ID>`. The path that it prints on standard
output is the home. It creates only a worktree and changes nothing in the main checkout. Then, per repo:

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
line names the repo and the folder to run it in, and what has to be finished first. For example:

```markdown
1. [ ] server-provisioning, in ~/sources/server-provisioning.worktrees/ops-15: `factory approve OPS-15`
2. [ ] server-provisioning, same folder, after 1: `factory build OPS-15`
```

A small change has a line each for:
1. the command `factory design --worktree <ID> "<what to change>"`, in the repo's main checkout;
2. the commit in its home;
3. the merge;
4. removing the worktree and the branch.

When one repo's build passes and another's parks, Order says whether the first may be merged alone. The
factory does not check it.

The person ticks the lines off and commits the ticks in the workspace.

### 7. Finish

1. **The context files.** Write `{ROOT}/.claude/workflow/{TICKET}-context.json` in the workspace with
   `featureId`, `tier` (the highest tier of the repos) and `lastPhase` (`wf-design`), keeping its other keys.
   Each home gets its own context file, `<home>/.claude/workflow/{TICKET}-context.json`, as in Step 3 of
   `SKILL.md`, without tokens, because `factory close` reads it there.
2. **The drafts.** In each home, commit the draft and look for other uncommitted files, as in Step 8 of
   `SKILL.md`, items 2 and 3, with the home as `ROOT`.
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
4. **The hand-over**, once: show Order from `notes.md`, with the folder of each command, and say that the
   person runs the commands in a terminal, in those folders, and ticks the lines off in the workspace.

Do not start implementation in this session, not even of a small change.
