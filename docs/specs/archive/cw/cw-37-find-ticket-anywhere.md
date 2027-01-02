---
title: Find a ticket that is not checked out
ticket: CW-37
status: built
superseded-by:
tier: medium
implementer: opus
implementer_effort: medium
unread: Decision, AC3, AC9, AC12, AC13, Interfaces and details, chunk 3
---

# Find a ticket that is not checked out

## Intent
- **Who and what:** Developers start each step of a ticket with a command that says where the ticket stands. It is wrong when
  the work is on a branch that is not checked out, was merged as one commit, or when one worktree is damaged. Then a second
  design starts, finished work is built again, or the tool gives up.
- **Why now:** Working without worktrees is the default, squash merges are common, and the analysis of 2027-01-01 replayed each failure.
- **Outcome:** The command names the branch that has the work. A squashed ticket reads as finished, and an interrupted
  close can be completed.

## Decision
`ticket.py` also reads the spec from local and already fetched remote branches. It never fetches or writes. A
branch whose copy includes every checked-out copy, and is included by none, counts: the state is then `elsewhere`, and `next:` is
the git command that leads there. All three skills stop and ask: go to the branch, or go on here. A branch that diverged only
gives a `hint:`, and a closed ticket stays `closed` when the newer copy is closed too.

A copy includes another when it has all its ticket commits. New: when neither has all of the other's, also when it once held
exactly that spec and has all its finished chunks. That is how a squash or rebase looks.

`close-check.py` counts a worktree as merged also when merging it into the base, or into an earlier commit there, would
change nothing. It still removes no worktree. `/wf-close` accepts `closed` and does what is left. Code blocks in a spec are ignored.

- **Placement:** extend `ticket.py` (find and compare copies) and `close-check.py` (merge test, clean-up)
- **Responsibility:** `ticket.py` says where a ticket stands, from its spec and commits, wherever in the repo they are.
- **Because:** it already finds and chooses the copy, and `close-check.py` imports it.
- **Downside:** `ticket.py` grows from 264 to about 400 lines, and a remote branch may be out of date or abandoned, which costs a question.
- **Public interfaces:** `ticket.py`: state `elsewhere`, lines `branch state:`, `here:`, `hint:`, `commits:`, option `--here`. Used by the three skills and `close-check.py`.
- **Expected sizes:** branches: tens, at most about 2,000 (measured with 22,000 commits: under 1 s, and 0.1 s when no branch has
  anything new); worktrees: about 10.
- **Decided by:** Philip Werner, 2027-01-02

### Alternatives
- New module `ticket_copies.py`: lost because existing code moves and one more script is loaded, for about 90 lines.
- Real state with `worktree: none`: lost because one missed sentence in a skill builds on `main`.
- Only a hint: lost because `state: none` still starts a second design.
- State `closing`: lost because each ticket that waits for its merge looks unfinished.
- `next: /wf-close` for a closed ticket with uncommitted files: lost because they may belong to other work.
- Compare patch ids: lost because it needs the diff of every commit on the base.

### Assumptions
- A1: nobody edits the spec while squashing. If wrong: two checked-out copies are `unclear`, as today.

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: find a ticket anywhere"
config:
  flowchart:
    wrappingWidth: 400
---
flowchart TB
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::unchanged
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs, rules and branches"]:::unchanged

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
The scripts also read branches; the skills stop when the work is there.

```mermaid
---
title: "C2 Containers: find a ticket anywhere"
config:
  flowchart:
    wrappingWidth: 400
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Claude["<b>Claude Code</b><br/>[External system]"]:::unchanged
  subgraph WF["claude-workflow [System]&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    Skills["<b>Skills</b><br/>[Container: Markdown prompts]<br/>Stop when the work is on<br/>another branch; an<br/>interrupted close goes on"]:::changed
    Agents["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Scripts["<b>Scripts</b><br/>[Container: Python]<br/>Find a ticket on branches too,<br/>recognise squash merges"]:::changed
  end
  Git["<b>Git repository</b><br/>[External system]<br/>Worktrees, local branches,<br/>fetched remote branches"]:::unchanged
  Temp[("<b>Temp files</b><br/>[Files in .claude/workflow<br/>of each checkout]")]:::unchanged

  Claude -->|loads| Skills
  Skills -->|dispatches| Agents
  Skills -->|runs| Scripts
  Scripts -->|"reads worktrees, and now branches"| Git
  Scripts -->|"deletes after the close, now also without a spec"| Temp

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Claude
```

### C3 Components
`ticket.py` and `close-check.py` keep their roles; two scripts now read sections with `check-docs.py`.

```mermaid
---
title: "C3 Components: find a ticket anywhere"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  subgraph CW["claude-workflow [Containers: skills, scripts]"]
    Design["<b>wf-design</b><br/>[Component: skill]<br/>Stops on 'elsewhere'"]:::changed
    Build["<b>wf-build</b><br/>[Component: skill]<br/>Stops on 'elsewhere'"]:::changed
    Close["<b>wf-close</b><br/>[Component: skill]<br/>Goes on from 'closed'"]:::changed
    Check["<b>close-check.py</b><br/>[Component: script]<br/>Counts a squash as merged;<br/>cleans up without a spec"]:::changed
    Ticket["<b>ticket.py</b><br/>[Component: script]<br/>Finds and compares the copies<br/>of a spec, on branches too"]:::changed
    Spec["<b>check-spec.py</b><br/>[Component: script]<br/>Checks the form of a spec"]:::unchanged
    Guard["<b>run-guardrails.py</b><br/>[Component: script]<br/>Reads the Chunks table,<br/>not in code blocks"]:::changed
    Docs["<b>check-docs.py</b><br/>[Component: script]<br/>Cuts a spec into sections"]:::unchanged
  end
  Repo[("<b>Git repository</b><br/>[Store]<br/>Worktrees, branches, commits")]:::unchanged
  Temp[("<b>Temp files</b><br/>[Store: .claude/workflow/]")]:::unchanged

  Design -->|runs| Ticket
  Build -->|runs| Ticket
  Close -->|runs| Check
  Check -->|takes the state from| Ticket
  Ticket -->|reads the table with| Guard
  Guard e1@-->|"NEW: reads sections with"| Docs
  Ticket e2@-->|"NEW: reads sections with"| Docs
  Spec -->|reads the table with| Guard
  Ticket -->|reads| Repo
  Check -->|tests merges| Repo
  Check -->|deletes| Temp

  classDef newEdge stroke:#2e7d32,stroke-width:3px
  class e1,e2 newEdge

  subgraph Legend
    direction LR
    L1[New dependency: green arrow]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ CW
```

## Acceptance criteria
- AC1: When `main` is checked out and the `approved` spec is only on branch `cw-5`, `ticket.py` shall print `state: elsewhere`,
  `branch: cw-5`, `branch state: approved` and `next: git switch cw-5`. Test: `test_ticket.py`
- AC2: When `main` has that spec and `cw-5` also chunk 1: `elsewhere`, `branch state: building`, `here: approved in <worktree>`. With
  `--here`: `approved`, as if the branch were not there. Test: `test_ticket.py`
- AC3: When only `origin/cw-5` is newest: as AC1; when `cw-5` is checked out behind it, `next:` is
  `git -C <worktree> merge --ff-only origin/cw-5`; when git cannot fast-forward, as AC4. Test: `test_ticket.py`
- AC4: When a branch and the checked-out copy diverged: the checked-out state, and `hint: another copy is on <branch>`. Test: `test_ticket.py`
- AC5: When the checked-out copy and a newer one on a branch are both closed: `closed`. Test: `test_ticket.py`
- AC6: When a closed ticket was squashed or rebased into `main`, its rule commit too, and its worktree remains: `closed`, and `--cleanup`
  exits 0 with `worktree merged: yes`, also after `main` changed the same lines; another ticket's clean-up lists it as stale. Test: `test_ticket.py`, `test_close_check.py`
- AC7: When the branch got a commit after the squash: `worktree merged: no`. Test: `test_close_check.py`
- AC8: When only the design was squashed and the worktree has chunk 1: `building`, from the worktree. Test: `test_ticket.py`
- AC9: When `/wf-close` starts with `closed`, it asks about uncommitted files, records the tokens, commits, then does the pull request, Jira
  and clean-up, each only if not done. `close-check.py` prints `spec in base: yes` when the base has the archived spec: then it only asks
  about the files and cleans up. Test: `test_close_check.py`; (manual) stop a close after its first commit and run it again.
- AC10: When several branches hold equal copies, `next:` leads to the base branch, else to one with the ticket's ID in its name, else
  to a local one. Test: `test_ticket.py`
- AC11: When a code block holds a sample of `## Chunks`, before or in the real section, it counts neither for the state nor for
  the guardrails. Test: `test_ticket.py`, `test_run_guardrails.py`
- AC12: When one worktree's `.git` link is broken, other tickets keep their state, with `hint: cannot read worktree <path>`; its own
  ticket is `elsewhere`, `next: git worktree repair <path>`. When its folder is gone, the hint is
  `hint: worktree <path> is missing: deleted, moved or not mounted?`, and `next:` starts with `git worktree remove <path> && `; when it
  is locked too, `next: ask the user`. Each printed command works when the test runs it. Test: `test_ticket.py`
- AC13: When CW-5 has no spec and two commits on any branch name it in their subject (`fix: CW-5 x`, not `CW-55`): `state: none`, `commits: 2`,
  and `--cleanup` deletes its temp files, exit 0. Without commits: no such line, nothing deleted, exit 1. Test: `test_ticket.py`, `test_close_check.py`
- Default: any other failure is `unclear` with its reason; a worktree that cannot be judged is not merged.
- Unchanged: `ticket.py` writes nothing. Checked-out copies that truly diverged, and two specs in one folder, are `unclear`,
  unless a branch includes them all, such as one that merged both. A closed ticket has `next: nothing`.

## Scope
- **Out of scope:** fetching, switching branches or removing worktrees by script; tags and stashes; bug 23 of the discovery.
- **Stop if:** CW-38 is not merged yet: start no chunk, since it changes `close-check.py` and the skills.

## Interfaces and details
Discovery: `docs/discovery/workflow-analysis/2027-01-01-discovery.md` (bugs 6, 7, 8, 9, 25). Earlier specs: `CW-5`
(`docs/specs/archive/cw/cw-5-ticket-state.md`) changed: branches without a worktree are read, and its A2 about squash merges no longer
holds; `CW-19` (`docs/specs/archive/cw/cw-19-close-check.md`) changed: what `merged` and `stale` mean, and clean-up without a spec;
`CW-6` (`docs/specs/archive/cw/cw-6-implementers-commit.md`) changed: its known gap of an interrupted close is closed.

### Interfaces
```
ticket: CW-5
doc: docs/specs/cw/cw-5-x.md
branch: cw-5
state: elsewhere
branch state: building
here: approved in /repo
hint: cannot read worktree /repo/.claude/worktrees/cw-9
next: git switch cw-5
```

- `elsewhere` prints no `worktree:`, chunk, `review:`, `guardrails:` or `uncommitted:` line. `here:` is there only when a checked-out
  copy counts without the branches, so not when they diverged. `hint:` may repeat, stands right before `next:`, and can come with every state. `commits:` follows `state: none`. With
  `elsewhere`, a checked-out copy with uncommitted changes gives `hint: uncommitted changes in <path of the spec>`.
- `next:` for `elsewhere`, the first that fits. The branch belongs to a broken worktree: `git worktree repair <path>`. A worktree has
  the local branch of a remote copy: the merge of AC3. `worktreesEnabled`: `git worktree add .claude/worktrees/<ticket in lower case> <branch>`.
  Else `git switch <branch>`. The last two run in the main checkout: with `git -C <main checkout>` when the current folder is not in it, also
  for the `worktree remove` before them. For a remote copy, `<branch>` is the name without the remote; when two remotes have it,
  `git switch --track <remote>/<branch>` or `git worktree add --track -b <branch> <path> <remote>/<branch>`. Paths and names are
  shell-quoted. Nothing ever runs `git worktree prune` or `unlock`: they would also hit worktrees that are only out of reach.
- `--here` reads no branches. It may stand before or after the ID; `close-check.py` passes it on.
- Branches are the refs under `refs/heads/` and `refs/remotes/`, without symbolic ones and without those that a readable worktree has
  checked out. `specDir` is that of the main checkout.
- Git calls don't grow with the number of branches. Find the ticket's commits with the two queries of `ticket_commits()`, over all refs. When
  one checked-out copy counts and the worktrees reach them all, stop. Else go once through `git rev-list --all --parents --topo-order
  --reverse` and hand each commit's set of ticket commits on to its children: the set at a tip is what that branch has. Read the specs of
  the remaining branches with `git cat-file --batch`, their folders (tree objects) first.
- The version of a copy is the blob of its spec at its HEAD; the versions in a history are the blobs of the ticket's spec in both
  folders (`git log --raw --no-abbrev`), so the move to the archive does not matter. Finished chunks: as in `read_chunks()`.
- Several branches that each include the checked-out copies but not each other: `unclear`, with `copy: <branch>:<path>` for each, when no
  copy is checked out; else as in AC4.
- Merge test: `git merge-tree --write-tree <S> <HEAD>` exits 0 and prints the tree of `S`. `S` is the tip of the base, then, oldest first and at
  most 50, each commit on its first-parent line since the fork that changes a file of the newest commit of the branch that is no merge. Git
  before 2.38 lacks the option: not merged. An own worktree that is broken: not merged.
- `--cleanup` without a spec prints the same lines as with one; `Ticket.root` is then the main checkout.
- `/wf-close` from `closed`: a `superseded` spec stops. `spec in base: yes`: Step 0 item 4, then Step 7 items 5 to 7, without a token
  record. Else Step 0 item 4, then from Step 6, without archiving again; a Jira ticket that is `inReview` already gets no second comment.
  `close-check.py` prints that line only for `closed`, after the lines of `ticket.py`; the base is that of `base_ref()`.
- `elsewhere.md`: show the lines and ask, "Go to the branch" (name the checkout that changes; run `next:` on the yes, enter the worktree that it made, run the
  script again) or, with a `here:` line, "Go on here" (run the script again with `--here`, and use it in every later call of this session).
- `run-guardrails.py` loads `check-docs.py` by path. That one imports no neighbour, since `/wf-init` copies it.
- As `check-docs.py` does: an indented `## Chunks` heading, or one after a code block that is never closed, does not count,
  and a code block inside the section that is never closed is still read as text.

Settled in chunk 2:
- `git worktree repair <path>` repairs a broken link but exits 1 in git 2.56, since it first reports the link as broken; whoever runs `next:` has to run the script again and not trust the exit code.
- For a remote copy, `branch:`, `hint:` and `copy:` show the name with the remote (`origin/cw-5`); only `next:` uses the name without it.
- `elsewhere` prints no `tier:` line, as in the sample under Interfaces.
- `hint: uncommitted changes in` gives the absolute path, since several worktrees can have the same spec.
- When no copy is checked out and the worktree with the local branch cannot be fast-forwarded to the remote copy, the state is `unclear` with the copy, since there is no checked-out state to show.
- A branch that counts but whose doc cannot be judged, or that has two docs in one folder, gives `unclear` with its reason and copies; `--here` leads past it.
- When a tag has the name of a remote branch, or the ref belongs to no configured remote, `next:` names the start point in full, since git would take the tag or find nothing.
- `git worktree add` also gets `-C <main checkout>` in a subfolder of it, since its path is relative, and the folder gets `-2` when it is taken.
- With `--here` and no spec, `commits:` counts only what the checked-out HEADs reach.
- In a partial clone, a spec on a branch whose content was not fetched gives `unclear`, since reading it would fetch.
- Measured with 2,000 branches and 22,000 commits: 0.6 to 0.7 s when no branch has anything new (the doc says 0.1 s), 0.8 s when one has; 2,000 branches that each have their own commits of the same ticket take 36 s.

Settled in chunk 3:
- `spec in base: yes` needs this version of the archived spec, or a later one, in the base: the archived spec of an earlier close, before the ticket was reopened, gives `no`.
- `spec in base:` says `not checked: <reason>` when there is no base, as the other facts do.
- The newest commit of the branch for the merge test is the newest one that changes a file, so that an empty last commit does not hide the squash.
- An own worktree whose folder is missing counts as broken too, so `worktree merged: no`; a broken one is found by its name or by the `Workflow:` lines of its branch.
- When the squash itself resolved a conflict with the base, the merge test conflicts too, and the worktree counts as not merged.

Settled in chunk 4:
- The version is 7.17.0 and not 7.16.0, since main already has 7.16.0; merge main before the version check runs. After that merge it is 7.18.0.
- `elsewhere.md` also offers "Stop", since without a `here:` line there would be only one option to choose.
- With `next: ask the user` the skill does not offer to go to the branch, and stops when there is no `here:` line.
- When `elsewhere` comes back with the same `next:` after the command ran, the skill shows the lines and stops, so that it does not loop.
- With `spec in base: yes`, what an interrupted close left uncommitted cannot just stay, since no commit follows; the user chooses for it too.
- `spec in base: not checked` counts as no, so the close goes on from Step 6.
- `--pr-open` in /wf-close is also given when the pull request is merged, since its text is not needed any more.
- The manual part of AC9, to stop a close after its first commit and run it again, was not done here.

## Chunks
- **Impact:** `_table_rows()`: used by `check-spec.py` and both parsers in `run-guardrails.py`, chunk 1. `progress_lines()`: also in
  `close-check.py`, same signature, chunk 1. `worktrees()`: used three times in `close-check.py`, which needs the main checkout first and only
  readable folders, so the broken ones are returned separately, chunk 2. State list: `wf-design`, `wf-build` and `wf-close`, chunk 4, through one new reference; `reopen.md`
  stays, since it runs after the state is known. `closed` in `wf-close` Step 6 and 7, chunk 4.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/run-guardrails.py` | `_table_rows()` reads the Chunks section with `parts()`, without code blocks | AC11 |
| 1 | `phiwer/scripts/ticket.py` | `progress_lines()` likewise | AC11 |
| 1 | `phiwer/scripts/tests/test_run_guardrails.py`, `phiwer/scripts/tests/test_ticket.py` | tests with a fenced sample before and inside the section | AC11 |
| 2 | `phiwer/scripts/ticket.py` | copies on branches, inclusion by version, `elsewhere`, hints, broken worktrees, `commits:`, `--here`; docstring | AC1, AC2, AC3, AC4, AC5, AC6, AC8, AC10, AC12, AC13 |
| 2 | `phiwer/scripts/tests/test_ticket.py` | tests; may change existing tests: the one with a deleted worktree expects `approved` although its branch has chunk 1, and is `elsewhere` now | AC1, AC2, AC3, AC4, AC5, AC6, AC8, AC10, AC12, AC13 |
| 3 | `phiwer/scripts/close-check.py` | merge test in `merged()` and `stale_worktrees()`; `--cleanup` for `none` with commits; `--here`; `spec in base:` | AC2, AC6, AC7, AC9, AC13 |
| 3 | `phiwer/scripts/tests/test_close_check.py` | tests for squash, rebase, later edits, one more commit, no spec, `closed`; may change existing tests that expect only the lines of `ticket.py` for `closed` | AC2, AC6, AC7, AC9, AC13 |
| 4 | `phiwer/references/elsewhere.md` | new: what a skill does with `elsewhere` | AC1, AC2 |
| 4 | `phiwer/skills/wf-close/SKILL.md` | Step 0 accepts `closed`, points to `elsewhere.md`; Step 7 skips what is done | AC2, AC9 |
| 4 | `phiwer/skills/wf-build/SKILL.md`, `phiwer/skills/wf-design/SKILL.md` | point to `elsewhere.md`; show `hint:`; design names `commits:` before the tier | AC2, AC13 |
| 4 | `phiwer/scripts/tests/test_plugin.py` | tests of the new texts; may change existing tests that quote a sentence that changes | AC2, AC9 |
| 4 | `phiwer/skills/wf-design/references/small-ticket.md` | after the pull request, run `close-check.py {TICKET} --cleanup`, with `--pr-open` when it is open | AC13 |
| 4 | `docs/guide/team-adoption.md` | squash merges and handing over: what works now, and that a branch has to be fetched | AC3, AC6 |
| 4 | `phiwer/.claude-plugin/plugin.json`, `ROADMAP.md` | next minor version; CW-37 done | AC9 |

Chunk notes: chunk 2 needs 1, chunk 3 needs 2, chunk 4 needs 2 and 3. `test_plugin.py` caps `wf-close/SKILL.md` at 17,000
bytes and `wf-build/SKILL.md` at 9,000, and both are full: shorten other sentences there, and keep the caps.

### Chunk progress
- [x] Chunk 1: Sections without code blocks
- [x] Chunk 2: Copies on branches (attempts: 2)
- [x] Chunk 3: Merged by squash, clean-up without a spec
- [x] Chunk 4: Skills and guide (attempts: 2)
- Build review: CLEAN after 2 pass(es) on 130df32a299e1942d0c4d0364b801e88eb2bd11c..afdd09c; `python3 .github/run-tests.py`, `python3 phiwer/scripts/check-docs.py --spec-dir docs/specs` green; main: merged 130df32; guardrails: PASS

## As-built

- Deviation: a shared helper `chunks_section()` in `run-guardrails.py`, which `ticket.py` uses too, so that both read the same section.
- Deviation: a Chunks table that only stands in a later section is no longer found, since `parts()` ends the section at the next `##` heading; before, the search went on to the end of the doc (test added).
- Deviation: ticket.py is 608 lines and not about 400: the commands of `next:`, reading git objects in one call and grouping equal branches took more than estimated.
- Deviation: all_worktrees() returns the readable and the broken worktrees, and worktrees() keeps its signature, because close-check.py uses it and is in chunk 3.
- Deviation: ticket.py picks the base branch itself by the rule of base_ref(), because that function is in close-check.py, which imports ticket.py.
- Deviation: test_ticket.py has a new base class TicketCase with the helpers, so that the new test class does not run the old tests again.
- Not seen failing: BranchTests.test_cw37_a_branch_that_is_behind_or_equal_does_not_matter: behaviour that stays; it fails when the inclusion check is taken out.
- Not seen failing: BranchTests.test_cw37_an_old_branch_of_a_squashed_ticket_gives_no_hint: behaviour that stays; it fails when copies that others include are not left out.
- Not seen failing: BranchTests.test_cw37_a_doc_of_another_ticket_on_a_branch: behaviour that stays; it fails without the check of the frontmatter.
- Not seen failing: BranchTests.test_cw37_git_calls_do_not_grow_with_the_branches: the old code read no branches; it fails with one git call for each branch.
- Deviation: the usage line that an unknown option prints does not name `--here`, because an existing test quotes the line and the doc does not let it change; the docstring names it.
- Deviation: `--cleanup` sets GIT_NO_LAZY_FETCH, since the merge test would fetch missing content in a partial clone; such a worktree then counts as not merged.
- Deviation: sentences in other steps of wf-close/SKILL.md are shorter, such as the reasons in the intro and in Steps 2, 5 and 7, to stay under its cap of 17,000 bytes.
- Deviation: the rule that `spec in base: yes` skips the token record and items 1 to 4 of Step 7 stands at the top of Step 6 and not in Step 0, because an existing test forbids Step 7 in Step 0.
- Deviation: read_objects() also returns the ID of each object, since that gives the size without one more git call.
- What the implementers settled where the doc was silent stands under Interfaces and details (Settled in chunk 2 to 4).
  The C4 diagrams match what was built.

### Accepted gaps
- AC9, manual part: a close was never stopped after its first commit and run again end to end. The user accepted it at the
  close. `spec in base:` and the text of `/wf-close` have tests.

### Retrospective
- **Gaps:** no chunk stopped. The implementers filled many points that the design had not settled, mostly in the commands of
  `next:` and in broken or partial repos, and the size estimate of `ticket.py` was far off (400 lines, 611 built).
  The build review found one Major: `spec in base:` depended on the length of the base's name.
- **Went well:** each test that was not seen failing says what would make it fail.
- **To change:** the manual part of AC9 did not say how to run it, and the installed plugin lacked the change, so it was
  skipped, as AC8 of CW-23 was. New rule SPEC-1 in `AGENTS.md` (CW-37).
