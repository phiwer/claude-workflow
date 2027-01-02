---
title: Report the facts of a close in one call
ticket: CW-19
status: built
superseded-by:
tier: medium
implementer: sonnet
implementer_effort: medium
unread: Outcome, Downside, AC7, Interfaces and details
---

# Report the facts of a close in one call

## Intent
- **Who and what:** Developers pay 2.3M to 3.1M tokens to close a ticket after a longer build (CW-8, CW-9, CW-13). The session works out
  turn by turn what a script could report at once, and each turn carries the whole build's context.
- **Why now:** the scripts it builds on are ready (CW-15, CW-16, CW-18).
- **Outcome:** after three or more chunks, the main session of the close takes under 1.3M tokens. In those three it took 1.6M to 2.6M. We
  see it in the ledger at the first such close with 7.5.0; if it misses, CW-23 cuts further.

## Decision
A new script prints what `ticket.py` prints and, when the ticket is `built`, the facts that `/wf-close` now collects with separate commands.
`/wf-close` runs it when it loads, and judges what it reports. After the close is committed, `--cleanup` deletes the ticket's temp files and
says which worktrees can go.

That saves about a fifth of the turns. Less context saves more: in CW-9 each turn carried 119k to 160k tokens, and a fresh session starts
at about 66k. So after a long build (in this session, more than two chunks or a review fix), `/wf-build` stops and names the command
for a new session.

- **Placement:** new script `phiwer/scripts/close-check.py`
- **Responsibility:** it reports the facts of a close, and removes the ticket's temp files.
- **Because:** no script owns these facts.
- **Downside:** after a long build, the developer starts the close, and can forget it. The new session did not see the build, so its
  retrospective rests on the doc, the commits and the review findings file.
- **Public interfaces:** the new command; `/wf-build` no longer closes every clean build.
- **Expected sizes:** changed files: 10 to 50, 20 shown per line; worktrees: about 10; specs: a few hundred.
- **Decided by:** Philip Werner, 2027-01-01

### Alternatives
- A `--close` mode in `ticket.py`: lost because that script writes nothing.
- Delete all of `{TICKET}-*`: lost because a user's own file would go too.
- Ask where to close: lost because the session waits when the user is away.
- Call every merged branch stale: lost because a new one counts as merged.

### Assumptions
- A1: Sonnet closes a ticket as well as Opus. If wrong: the guide names Opus.

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: close check"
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
The skills take the facts of a close from the scripts.

```mermaid
---
title: "C2 Containers: close check"
config:
  flowchart:
    wrappingWidth: 400
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Claude["<b>Claude Code</b><br/>[External system]"]:::unchanged
  subgraph WF["claude-workflow [System]&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    Skills["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase; the close reads its<br/>facts from one script, a long<br/>build ends before the close"]:::changed
    Agents["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Scripts["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps; now report<br/>the facts of a close and<br/>clean up after it"]:::changed
  end
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs, rules, token ledger"]:::unchanged
  Temp[("<b>Temp files</b><br/>[Files in .claude/workflow<br/>of each checkout]<br/>Findings, commit texts,<br/>diagrams of a ticket")]:::unchanged

  Claude -->|loads| Skills
  Skills -->|dispatches| Agents
  Skills -->|runs| Scripts
  Scripts -->|reads| Git
  Scripts -->|"lists, deletes after the close"| Temp

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Claude
```

### C3 Components
One new script, which uses the existing ones.

```mermaid
---
title: "C3 Components: close check"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  subgraph CW["claude-workflow [Containers: skills, scripts]"]
    Build["<b>wf-build</b><br/>[Component: skill]<br/>Closes after a short build; after a long<br/>one it names the command for a fresh session"]:::changed
    Close["<b>wf-close</b><br/>[Component: skill]<br/>Judges the facts, asks the user,<br/>completes the spec"]:::changed
    Check["<b>close-check.py</b><br/>[Component: script]<br/>Reports the facts of a close;<br/>deletes the ticket's temp files"]:::new
    Ticket["<b>ticket.py</b><br/>[Component: script]<br/>Where a ticket stands"]:::unchanged
    Guard["<b>run-guardrails.py</b><br/>[Component: script]<br/>Parser of the Chunks table,<br/>glob matching"]:::unchanged
    Cite["<b>check-rule-citations.py</b><br/>[Component: script]<br/>Which rules no later ticket cites"]:::changed
    Cover["<b>check-rule-coverage.py</b><br/>[Component: script]<br/>Which rules have a check"]:::unchanged
    Token["<b>record-token-usage.py</b><br/>[Component: script]<br/>Writes the ledger,<br/>deletes token context files"]:::unchanged
  end
  Repo[("<b>Git repository</b><br/>[Store]<br/>Commits, worktrees,<br/>specs, rules, ledger")]:::unchanged
  Temp[("<b>Temp files</b><br/>[Store: .claude/workflow/]")]:::unchanged

  Build -->|follows, after a short build| Close
  Close -->|runs when it loads, and to clean up| Check
  Close -->|records the tokens| Token
  Check -->|takes the state from| Ticket
  Check -->|reads the table with| Guard
  Check -->|asks| Cite
  Check -->|asks| Cover
  Check -->|runs its clean-up| Token
  Check -->|reads| Repo
  Check -->|lists, deletes| Temp

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ CW
```

## Acceptance criteria
- AC1: For a `built` ticket the script prints the lines of `ticket.py`, then the facts; in any other state only the former. Test: `test_close_check.py`
- AC2: `drift` names the files that changed after the last reviewed commit, except the ticket's spec, assets and ledger. Test: `test_close_check.py`
- AC3: Changed files missing from the Chunks table are listed, and unchanged files in it. Test: `test_close_check.py`
- AC4: `wf-design` or `wf-build` without a ledger row is named, and the next phase key: `wf-close`, then `wf-close-s2`. Test: `test_close_check.py`
- AC5: Rules that no other ticket cites are named; with guardrails also rules without a check, and stale mappings. Test: `test_close_check.py`
- AC6: `--cleanup` says whether the ticket's worktree is merged, and which others are stale: merged, with commits of their own, nothing uncommitted. Test: `test_close_check.py`
- AC7: A fact that fails says `not checked: <reason>`; the others are printed. For a `built` ticket, the start folder makes no difference while one copy of the spec is the newest. Test: `test_close_check.py`
- AC8: For a `closed` ticket, `--cleanup` deletes its known temp files in every checkout and names them. It keeps the pull request text
  without `--pr-open`, and names unknown `{TICKET}-*` files without deleting them. Test: `test_close_check.py`
- AC9: In another state `--cleanup` deletes nothing and exits 1. A file that cannot be deleted is named, and the exit code is 1. Test: `test_close_check.py`
- AC10: `/wf-close` takes these facts from the script alone. Test: `test_plugin.py`
- AC11: A clean long build ends with the command for a new session, unless the user says to close; a short one closes at once. Test: `test_plugin.py`
- Default: the report writes nothing and does not use the network.
- Unchanged: the output of existing scripts, and the questions of `/wf-close`.

## Scope
- **Out of scope:** slimming the rest of `/wf-close` (CW-23); removing worktrees; judging tests.
- **Stop if:** `ticket.py` or `record-token-usage.py` has to change.

## Interfaces and details
Discovery: none. Earlier specs: `CW-5` (`docs/specs/archive/cw/cw-5-ticket-state.md`): still holds. `CW-6`
(`docs/specs/archive/cw/cw-6-implementers-commit.md`): changed: a clean build closes the ticket by itself only when it was short.

### Interfaces
`python3 close-check.py <TICKET> [--cleanup [--pr-open]]`, from any checkout of the repo. The report always exits 0, since it runs in the `!` line of a skill.
An invalid or missing ID gives the lines of `ticket.py` for it. Fact lines, in this order, after those of `ticket.py`:

```
base: origin/main
drift: none
diff: 12 files, 340 insertions(+), 25 deletions(-)
not in the Chunks table: ROADMAP.md, phiwer/.claude-plugin/plugin.json
in the Chunks table, not changed: none
ledger: wf-design, wf-build, wf-build-s2; missing: none
phase-key: wf-close
rule never cited: WF-23 in AGENTS.md: [GIT-1] Read a branch name from its full ref
rule without a check: GIT-1 Read a branch name from its full ref
stale rule mapping: archunit: ARCH-9 (unknown id)
temp files: /home/me/project/.claude/workflow/CW-19-pr.md
```

- **Source of the state:** import `ticket.py` with `importlib`, as it imports `run-guardrails.py`, call `report([id])`, and read `state`, `doc` and `worktree` from
  its lines. As `main` of `ticket.py` does: set `GIT_OPTIONAL_LOCKS`, reconfigure stdout, and escape line breaks. Then change the working
  directory to that worktree, because `coverage` reads the current one.
- **Tests** are in `phiwer/scripts/tests/`.
- **`base`:** `origin/HEAD`, else the first that exists of `origin/main`, `main`, `master`.
- **`drift`:** files changed between the end of the last `- Build review:` range (`on <sha>..<sha>`) and `HEAD`. `progress_lines` of `ticket.py` gives the lines. Without such a line: `not reviewed`.
- **`diff` and the two table lines:** `merge-base(HEAD, base)..HEAD`, without renames. If `HEAD` is in `base` already: `not checked: already merged`. The table comes from `parse_implementation_table`, and its globs match with
  `glob_match`, both in `run-guardrails.py`. The files that AC2 leaves out are left out here too: the spec and its assets in both folders of `doc_folders` in `ticket.py`, since an interrupted
  close has moved them already, and the ledger. File lists show 20 names, then `and <n> more`, as in `ticket.py`. The counts of `diff` are singular for 1, as git writes them.
- **`ledger`, `phase-key`:** from the `phase` column of `{specDir}/token-ledger/{TICKET}.csv`. `wf-design-s2` counts as `wf-design`. `ledger` leaves out `ALL_PHASES_TOTAL`, which is not a phase.
- **Rules:** the files `CLAUDE.md`, `AGENTS.md` and `.claude/rules/*.md`, a linked file once. `check-rule-citations.py` gets a function `never_cited(rule_files, design_dir)`
  that returns `[(ticket, file, label)]`, with the label of its table; its own output does not change. The three rule lines have one line for each rule, its text cut at
  60 characters, or `none`. Coverage comes from `load_config` and `coverage` of `check-rule-coverage.py`. Without
  `.claude/guardrails.json`, `rule without a check` and `stale rule mapping` are left out.
- **`temp files`:** each `{TICKET}-*` in `.claude/workflow/` of every worktree, as an absolute path, cut after 20 like the other file lists.
  `stale worktrees` and the `stale rule mapping` lines are not cut.

`--cleanup` looks in `.claude/workflow/` of every worktree for `{TICKET}-c4/`, `-commit.txt`, `-findings.md`, `-guardrails*.json`, `-agy-*.md` and, with
`--pr-open`, `-pr.md`. It does not follow links: in a `.claude/workflow` folder that is a link it deletes nothing and lists the ticket's files as `kept:`, and a link to
another checkout's folder adds no line. For the context files it runs `record-token-usage.py --cleanup --ticket <TICKET>` (the exception for a linked folder is in As-built), which exits 0 even when it
fails: a `could not delete` in its stderr makes the exit code 1. In a state other than `closed` it prints the lines of `ticket.py` and nothing else. Otherwise each file gives a line with an absolute path; then follow the two lines about worktrees:

```
deleted: /home/me/project/.claude/workflow/CW-19-findings.md
kept: /home/me/project/.claude/workflow/CW-19-pr.md
unknown: /home/me/project/.claude/workflow/CW-19-notes.md
could not delete: /home/me/project/.claude/workflow/CW-19-commit.txt: Permission denied
worktree merged: no
stale worktrees: /home/me/project/.claude/worktrees/cw-16 (worktree-cw-16)
```

- **The ticket's worktree** is found whichever copy of the spec counts: the ID in the folder or branch name, else the branch whose newest own
  `Workflow:` line is the ticket's, else the worktree that the state comes from. Known limit: a fast-forwarded branch without the ID in its name,
  seen from another checkout, is not found.
- **`worktree merged`:** whether the tips of the ticket's worktrees are all in `base`; left out when it has none besides the main checkout.
- **`stale worktrees`:** the tip is an ancestor of `base` but not on its first-parent line, where the tip of a branch without commits of its own normally is, and
  `changed_files` of `run-guardrails.py` finds nothing in it.
  The main checkout, the ticket's worktree and detached ones are never listed. Known limits, accepted because nothing is removed: a fast-forwarded branch
  is missed, and a new worktree is listed when its start commit became the second parent of a merge.

`/wf-close` then uses: in Step 1 `drift`, `diff` and the table lines; in Step 4 the rule lines; in Step 6 `phase-key`; in Step 7 `--cleanup`, after the commit and the pull request and
before the worktree is removed. It runs the report again after a fix commit in Step 1 and after a rule change in Step 4. It runs this script, not `ticket.py`, in
the `!` line and when `/wf-build` started it. It shows the user the `kept:` and `unknown:` lines of `--cleanup`. When a file could not be deleted, it gives the user the `rm`
command, `rm -r` for a folder. When `phase-key` is `not checked`, Step 6 asks the user for the key. After the close-out the report has no `phase-key:`
line, and Step 6 takes the next number that the ledger does not have. `temp files` and
`ledger` are for the user to see; the check of the total in Step 6 stays. `drift: not checked` or `not reviewed` counts as drift over the whole branch, so the review of Step 1, item 4
runs. Any other `not checked` is shown to the user, and the close goes on. Before the retrospective, it reads `.claude/workflow/{TICKET}-findings.md` if that is there.

## Chunks
- **Impact:** `/wf-close` by itself after a clean build: named in `README.md`, `docs/guide/phases.md`, `docs/guide/quick-start.md` and the descriptions of both skills: chunk 3.
  The script behind rule coverage: named in `docs/guide/guardrails-reference.md` and `phiwer/references/guardrails.md`, which stay true, since it still runs.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/close-check.py`, `phiwer/scripts/tests/test_close_check.py` | The script and its tests | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9 |
| 1 | `phiwer/scripts/check-rule-citations.py`, `phiwer/scripts/tests/test_check_rule_citations.py` | Add `never_cited`; a test that it agrees with the printed report | AC5 |
| 1 | `phiwer/.claude-plugin/plugin.json` | Version 7.5.0 | AC1 |
| 2 | `phiwer/skills/wf-close/SKILL.md`, `phiwer/scripts/tests/test_plugin.py` | Replace the separate commands by the lines of the script; may change existing tests: those that expect `ticket.py` in the `!` line or after "Started by `/wf-build`", and the deletion of the context file as prose | AC10 |
| 3 | `phiwer/skills/wf-build/SKILL.md`, `phiwer/skills/wf-close/SKILL.md`, `phiwer/scripts/tests/test_plugin.py` | The end of a long build, and both descriptions. Shorten other text of `/wf-build` without changing a rule: a test keeps the file within 9,000 bytes, and it has exactly that | AC11 |
| 3 | `README.md`, `docs/guide/phases.md`, `docs/guide/quick-start.md` | Say when a build closes the ticket by itself | AC11 |

Chunk notes: 2 needs 1. 3 needs 2, because both change `/wf-close`.

### Chunk progress
- [x] Chunk 1: The script that reports and cleans up
- [x] Chunk 2: The close uses the script
- [x] Chunk 3: A long build ends with the command for a fresh session
- Build review: CLEAN after 2 pass(es) on 34aed2f..49ed8e8; `python3 -m unittest discover -s phiwer/scripts/tests` (379) and `python3 .github/check-version.py origin/main` green, on Python 3.14 and 3.10; main: merged 34aed2f (the fetch failed, so GitHub may be ahead)
- Build review: CLEAN after 1 pass(es) on e55b2fe..534d8aa; `python3 -m unittest discover -s phiwer/scripts/tests` (383) and `python3 .github/check-version.py origin/main` green, on Python 3.14 and 3.10

## As-built
- Version 7.5.0, not 7.4.0: CW-22 released 7.4.0 on `main` first.
- `ROADMAP.md` is not in the Chunks table: CW-26 was added to it on this branch.
- When a linked folder holds the context file, `close-check.py` loads `record-token-usage.py` and runs its clean-up without the linked
  folders, instead of running the command: the command has no option for that and deletes through the link.
- Not seen failing: the `worktree merged: yes` assertion in `test_ac6_merged_and_stale_worktrees`, since the behaviour was already there.
- The "Long builds" paragraph of `/wf-build` is now headed "Many chunks", so that "long" has one meaning in the file.
- Changed by CW-38 (`docs/specs/archive/cw/cw-38-ledger-whole-phase.md`): there are no context files; `--cleanup` leaves one of an earlier version and names it as `unknown:`.
- Changed by CW-37 (docs/specs/archive/cw/cw-37-find-ticket-anywhere.md): a squashed or rebased branch counts as merged, which changes `stale` too, and `--cleanup` also works without a spec.

### Accepted gaps
- `worktree merged:` prints no path and can speak of another worktree than `worktree:` does, when `--cleanup` runs from a worktree that is not the
  ticket's. `/wf-close` runs it in the ticket's, and asks before it removes one.
- From an unrelated worktree, when the ticket's is removed, or fast-forwarded without the ID in its name, `worktree merged:` speaks of the unrelated one.
- The ID is matched anywhere in a folder or branch name, so a name such as `cw-6-after-cw-5` counts for both.
- For a ledger with `wf-close-s2` and no `wf-close`, the skill's rule gives `s3` and the script `wf-close`.

### Retrospective
- **Gaps:** the doc did not say how the ticket's worktree is found, what the close does without a phase key, or how context files behave in a linked
  folder (chunk gaps and review). AC6's `yes` was not asserted (review). The version was chosen at design time and CW-22 took it (merge).
- **Went well:** three chunks without a stop, on Sonnet.
- **To change:** review pass 1 reproduced its findings in throwaway repos; fixing them brought two new Minors, since the fix changed what `worktree merged:`
  speaks of and no one checked the skill that reads it.
- Seen before (CW-4): a fix for a minor review finding that opens a new hole, because only the reported case was tested.
- Seen before (WF-2): a version number taken by another branch; `.github/check-version.py` catches it in CI, so no rule.
