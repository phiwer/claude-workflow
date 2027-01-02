---
title: Read the state of a ticket with one script
ticket: CW-5
status: built
superseded-by:
structure: legacy
tier: medium
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Read the state of a ticket with one script

## Problem
- **Who and what:** Each session has to find out where its ticket stands: which doc, which worktree, which chunks are done. The skills
  explain that in a page of prose, and the model follows it a little differently each time.
- **Why now:** CW-6 lets implementers commit, so the build needs a reliable answer to "is this chunk done?".
- **Outcome:** One command prints the state. The same repo always gives the same answer.

## Context
`/wf-build` Step 0 looks for the doc in the context file, two spec folders, the archive and the context files of all worktrees. It
compares the ticks with `git log` by the ticket's prefix. `/wf-design` Step 1 and `/wf-close` Step 0 do the same in their own words.
No commit has a `Workflow:` line yet: CW-6 makes the implementers write it. Until then the ticks alone show what is done.

Discovery: none. Earlier specs: `CW-4` (`docs/specs/archive/cw/cw-4-commit-gate.md`): still holds.

### Assumptions
- A1: A skill can run a script of its plugin when it loads and gets the output into its prompt. Verified by a trial on 2026-12-30
  with Claude Code 2.1.358.
- A2: The commits of a ticket keep their messages and are on the branch where its doc is. Accepted; if wrong, as after a squash or a
  rebase: ticks still count, and an old worktree with the original commits makes the state `unclear`.
- A3: A chunk number is never used again for other work, also when a design is reopened. Accepted; if wrong: an old commit makes the
  new chunk look done. CW-6 puts the rule in the skills.

## Architecture decision
- **Placement:** new script `phiwer/scripts/ticket.py`
- **Responsibility:** it says where a ticket stands, from its doc and its commits.
- **Because:** no script owns this today, and the answer must not depend on a model.
- **Rejected placement:** extend `phiwer/scripts/check-spec.py`: it reads the same doc, but it judges form, does not use git, and
  would get a second reason to change.
- **Expected sizes:** specs: tens to a few hundred files; worktrees: up to about 10; commits of a branch: up to some ten thousand,
  read with one `git log` per copy of the doc.
- **Decided by:** the user, 2026-12-31

## C4 diagrams

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: ticket state"
---
flowchart TB
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::unchanged
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git

  subgraph Legend
    direction LR
    L0[Unchanged]:::unchanged
  end
  Legend ~~~ Dev
```

### C2 Containers
One script more. No skill uses it before CW-6.

```mermaid
---
title: "C2 Containers: ticket state"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::unchanged
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::changed
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
It reads, and writes nothing.

```mermaid
---
title: "C3 Components: scripts"
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  S["<b>Skills</b><br/>[Container: Markdown prompts]<br/>Use it from CW-6 on"]:::unchanged
  D[("<b>Design docs</b><br/>[Store: Markdown files]<br/>Status, chunks")]:::unchanged
  G[("<b>Git history</b><br/>[Store: commits, worktrees]<br/>Workflow lines, branches")]:::unchanged
  subgraph Sys["Scripts [Container]"]
    T["<b>ticket.py</b><br/>[Component: script]<br/>Where a ticket stands"]:::new
    R["<b>run-guardrails.py</b><br/>[Component: script]<br/>Parser of the table"]:::unchanged
  end

  S -->|"ticket ID"| T
  T -->|"reads the table with"| R
  T -->|"reads"| D
  T -->|"reads"| G

  subgraph Legend
    direction LR
    L0[New]:::new
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ S
```

## Plan
**Find the doc.** A doc of the ticket is a Markdown file `<id in lower case>-*.md` in `<specDir>/<prefix>/` (`cw` for `CW-5`), or else in
`<specDir>/archive/<prefix>/`, whose frontmatter has that `ticket:`, in upper or lower case; other files are ignored. The script looks in every worktree of the repo that has a folder on
disk. Two docs in one folder of any worktree make the state `unclear`; other names in other worktrees are copies like any other.

**Choose the copy.** Several worktrees can hold the doc, for example approved on `main` and half built in another. The ticket commits of
a copy are the commits reachable from its `HEAD` that change a file `<id in lower case>-*.md` in either folder (`--full-history`), or have a line that starts with `Workflow: <ID> `. Merge commits never count. The copy
whose ticket commits include those of every other copy is the newest and counts. If several have the same ones, the current worktree
counts when it is among them, else the first in `git worktree list`. So the start folder matters only between copies with the same
ticket commits, and changes their state only when one has uncommitted edits of the doc. If no copy includes all others, they have diverged: `unclear`.

**Read the state.** Status, chunks and review come from that copy as it is on disk. A chunk is done when a ticket commit has the whole line
`Workflow: <ID> chunk <n>` anywhere in its message, or when the doc has it ticked.

### Alternatives
- A state file: lost because it can disagree with the commits; that is the problem with the context file.
- Only the ticks: lost because a commit and its tick can come apart when a session is interrupted.
- The copy in the current worktree first: lost because an old copy on `main` would hide a running build.
- `none` for two docs of one ticket: lost because its `next` would lead to a third doc.

## Interfaces
`python3 phiwer/scripts/ticket.py <ID>`; the ID may be in lower case. It prints `key: value` lines in this order:

```
ticket: CW-6
doc: docs/specs/archive/cw/cw-6-implementers-commit.md
worktree: /home/me/project
branch: cw-6
tier: large
state: building
chunk 1: done 5e6f7a8b Implementers commit their chunk
chunk 2: open The context file belongs to the ledger
review: none
guardrails: active
uncommitted: none
next: /wf-build CW-6
```

| `state` | When | `next` |
|---|---|---|
| `none` | no worktree has a doc | `/wf-design <ID>` |
| `draft` | status `draft` | `/wf-design <ID>` |
| `approved` | status `approved`, no chunk done | `/wf-build <ID>` |
| `building` | status `approved`, some chunks done | `/wf-build <ID>` |
| `built` | status `approved`, all chunks done | `/wf-close <ID>` when `review` is `clean`, else `/wf-build <ID>` |
| `built` | status `built`, not in the archive: the close was interrupted | `/wf-close <ID>` |
| `closed` | status `superseded`, or `built` in the archive | `nothing` |
| `unclear` | anything else | `ask the user` |

- A ticket ID matches `[A-Za-z][A-Za-z0-9]*-\d+` and is printed in upper case. A key without a value, such as a missing `tier`, is left out.
- For `none` the output is `ticket`, `state` and `next`; without a valid ID it is as in AC10. For `unclear` it is `ticket`, `state`, `reason: <one sentence>`, one line
  `copy: <absolute path of the doc> (<branch>)` for each doc found, and `next`. The other states print all keys.
- The chunks are the numbers in the Implementation table, in ascending order; their titles come from Chunk progress. A table that is
  missing, unreadable or without rows makes an `approved` doc `unclear`; for any other status the chunk lines are left out. A chunk is `done <commit> <title>`,
  with the first commit in the order of `git log`; `ticked, no commit line <title>`; or `open <title>`. A commit for a chunk that is not in the table gives
  `chunk 7: done <commit> (not in the doc)`, in its place in the order, and does not count for the state. Without a title in Chunk
  progress the line ends before it. Commits are shown with 8 characters.
- `review` is `clean`, `violations` or `none`, from the last line under `### Chunk progress` that starts with `- Build review: CLEAN` or
  `- Build review: VIOLATIONS`. As-built can have lines that start in a similar way.
- `guardrails` is `active` when `HEAD` of that worktree has `.claude/guardrails.json`, else `inactive`.
- `uncommitted` lists the changed files of that worktree, as `changed_files` gives them, sorted and separated by `, `, or `none`; at most 20, then
  `, and <n> more`. During a merge conflict it is `unmerged paths`, and the state is printed as usual.
- Reuse from `phiwer/scripts/run-guardrails.py`, loaded as `phiwer/scripts/check-spec.py` does: `git`, `free_paths` for `specDir`,
  `parse_implementation_table`, `changed_files`.

## Acceptance criteria
Each test builds a temporary repo. All are in `phiwer/scripts/tests/test_ticket.py`.

- AC1: For each row of the table of states the script shall print that `state` and `next`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC2: The script shall print a chunk with a commit line, one that is only ticked, one that is open, and one that only a commit names,
  each as under Interfaces. Test: `phiwer/scripts/tests/test_ticket.py`
- AC3: With the doc approved on `main` and one of two chunks committed in a second worktree, the script shall print `building` and
  that worktree, started from either one. Test: `phiwer/scripts/tests/test_ticket.py`
- AC4: When two worktrees have the same ticket commits, `worktree:` shall name the current one. Test: `phiwer/scripts/tests/test_ticket.py`
- AC5: When two worktrees each have a ticket commit that the other lacks, the script shall print `unclear` and both copies. Test:
  `phiwer/scripts/tests/test_ticket.py`
- AC6: Two docs of one ticket in the same folder: `unclear`, and both paths. Test: `phiwer/scripts/tests/test_ticket.py`
- AC7: With a tag that has the branch's name, `branch:` shall show the plain name (GIT-1); a detached `HEAD` gives
  `detached at <commit>`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC8: `CW-5` shall never match a file or a commit of `CW-55`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC9: With 23 uncommitted files, `uncommitted:` shall list the first 20 and end with `, and 3 more`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC10: Without an argument, or with one that is no ticket ID, the script shall print `ticket: none given`, `state: none` and
  `next: ask for the ticket ID`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC11: Outside a git repo, and for an approved doc whose Implementation table cannot be read or has no rows, the script shall print `unclear` with
  the reason. Test: `phiwer/scripts/tests/test_ticket.py`
- AC12: A line `- Build review: CLEAN` in As-built shall not count: `review: none`. Test: `phiwer/scripts/tests/test_ticket.py`
- AC13: A worktree whose folder was deleted without `git worktree remove` shall be skipped. Test: `phiwer/scripts/tests/test_ticket.py`
- AC14: With an unmerged file in the counting worktree, the script shall print the state as usual and `uncommitted: unmerged paths`.
  Test: `phiwer/scripts/tests/test_ticket.py`
- Default: exit 0 and `unclear` with the reason, because a skill needs the text and not an error.
- Unchanged: nothing is written, committed or switched; the working trees and `git status` are the same before and after a run.

## Boundaries
- **Impact:** none: nothing is removed, renamed or redefined.
- **Out of scope:** changes of the skills (CW-6); branches that no worktree has checked out; docs in `docs/design` from before 2.5; a
  doc path as the argument; a check that the review covers the last commit, which `/wf-close` does.
- **Stop if:** the state cannot be found without writing a file, or `run-guardrails.py` has to change.

## Implementation

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/ticket.py`, `phiwer/scripts/tests/test_ticket.py` | The script and its tests in temporary repos | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC11, AC12, AC13, AC14 |

Chunk notes: one chunk. No new version of the plugin.

### Chunk progress
- [x] Chunk 1: Print where a ticket stands
- Build review: CLEAN after 1 pass(es) on 3526926..ad56078; `python3 -m unittest` on each file of phiwer/scripts/tests (171 tests) and `claude plugin validate phiwer` green; main: up to date

## Open questions
None

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean: two rounds; the user accepted on 2026-12-31 that the last answers were not tested again
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: in a submodule, `git worktree list` names the git folder and not the working tree. The script asks git for the working tree
  there; without that it would print `none`. With `git init --separate-git-dir` git cannot tell it: `unclear` with git's message.
- Chunk 1: a worktree folder that is there but has no `.git` (deleted and made again) is skipped like a deleted one.
- Chunk 1: only the first argument is read as the ID; more arguments are ignored.
- Chunk 1: tests beyond the criteria: the whole output, a merged build, an archived copy, `specDir`, a branch without commits, names
  that are not ASCII, a submodule, nothing written.
- Chunk 1: a chunk that is ticked in Chunk progress but missing from the table is ignored; `check-spec.py` reports it.
- Chunk 1: a `draft` or `approved` doc in the archive gets the state of its status, as the table of states says.
- Chunk 1: the tests were first run against a stub that printed nothing. So each failed on missing output, which does not show that each
  special case fails on its own.
- Not fixed, from the review: Python may cache `run-guardrails.py` in `phiwer/scripts/__pycache__`, as `check-spec.py` does. Git ignores it.
- Changed by CW-37 (docs/specs/archive/cw/cw-37-find-ticket-anywhere.md): `ticket.py` also reads specs on local and fetched branches, and A2 about squash merges no longer holds.

## Retrospective
- **Gaps:** the doc did not say what happens in a submodule or with more than one argument. Both were found by the implementer, the
  submodule by a test that failed; two goldfish rounds had not asked. CW-6 has to pass the ID alone: a quoted string with more words is no ID.
- **Went well:** one chunk, no stop, review CLEAN in one pass. The table of states gave the test cases of AC1 directly.
- **To change:** nothing.
- Seen once: `git worktree list` taken as the list of working trees, although in a submodule it names the git folder.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 2 | 33,826 | 2,218,299 |
| wf-build | 2 | 35,068 | 1,338,842 |
| wf-close | 0 | 1,227 | 104,599 |
| **grand total** |  | **70,121** | **3,661,740** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
