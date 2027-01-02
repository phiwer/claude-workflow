---
title: Let implementers commit their own chunk
ticket: CW-6
status: built
superseded-by:
structure: legacy
tier: large
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Let implementers commit their own chunk

## Problem
- **Who and what:** A developer pays for a build session that writes no code but reads everything: every report, diff and failed check stays
  in its context and is read again at each step. It used 53 to 60 % of the build's tokens for CW-3 to CW-5 (one or two chunks), and 77 to
  97 % in larger builds of another project. It also keeps a context file that can be in two places and disagree with git.
- **Why now:** CW-4 and CW-5 supply what was missing: code that refuses a bad commit, and code that finds a good one again.
- **Outcome:** The build session holds no diffs of chunks and no output of their checks. The token ledger shows it: its share of a build falls.

## Context
Today an implementer reports DONE without committing. `/wf-build` then runs the guardrails, dispatches a new implementer after a failure, reads the
diff, writes deviations into the doc, ticks the chunk and commits. `phiwer/scripts/commit_gate.py`, a hook, refuses a commit in a guarded repo
unless the files are exactly those of the last pass that `phiwer/scripts/run-guardrails.py` recorded. `phiwer/scripts/ticket.py` prints where a ticket
stands: a chunk is done when a commit has the line `Workflow: <ID> chunk <n>` or the doc has it ticked. No skill uses it yet.

Each skill finds the doc and the worktree in its own words, with the context file `{TICKET}-context.json`. The token script keeps its numbers in the same file.

Discovery: none. Earlier specs: `CW-4` (`docs/specs/archive/cw/cw-4-commit-gate.md`): changed: the gate also compares the chunk, and the move of docs
from before 2.5 goes. `CW-5` (`docs/specs/archive/cw/cw-5-ticket-state.md`): still holds. `WF-3`
(`docs/specs/archive/wf/wf-3-build-guardrails.md`): changed: the implementer runs the guardrails and commits.

### Assumptions
- A1: `record-token-usage.py` creates the context file when it is missing, and needs only its own keys. Verified in `phiwer/scripts/record-token-usage.py`.
- A2: An implementer can repair a failed check in its own context as well as a fresh one can. Accepted by the user, 2026-12-31; if wrong: AC15 shows it.
- A3: Mistakes that pass the checks can wait for the review at the end. Accepted by the user, 2026-12-31; if wrong: later chunks build on them, and AC15 shows it.
- A4: A line `` !`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"` `` in a skill runs when the skill loads and puts the output in its place. `$0` is the
  first argument. Without one it becomes the shell's name, which `ticket.py` answers with `none given`; text after the ID, quotes included, does no harm.
  Verified by a trial on 2026-12-31 with Claude Code 2.1.358. It does not run when a file is only read. `awk '{print $1}'` in a skill's text stays as it is.
- A5: A question of the hook in a subagent reaches the user and names the subagent. Verified in https://code.claude.com/docs/en/sub-agents.md.

## Architecture decision
- **Placement:** extend the agent `implementer`, which takes over the guardrail run and the commit from `/wf-build`; extend `run-guardrails.py` and
  `commit_gate.py`, which make sure that the pass was for that chunk
- **Responsibility:** the implementer delivers one chunk as one checked commit. `/wf-build` decides what is built next and what the user is asked.
- **Because:** the output of checks then stays with the one who needs it, and code still guarantees what the session guaranteed before.
- **Rejected placement:** a new agent that checks and commits: it reads the doc and the code again, and needs another dispatch for each repair.
- **Expected sizes:** an implementer's answer: at most 15 lines. Chunks per ticket: 1 to about 8.
- **Decided by:** the user, 2026-12-31

## C4 diagrams

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: implementers commit"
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
The skills give more work to the agents, and the scripts check which chunk a pass was for.

```mermaid
---
title: "C2 Containers: implementers commit"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::changed
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::changed
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run on every Bash call"]:::unchanged
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git
  CC -->|"before a command"| Hk
  Hk -->|"runs"| Sc

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
The guardrail run and the commit move from the skill to the agent.

```mermaid
---
title: "C3 Components: a build"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  Git["<b>Git repository</b><br/>[External system]"]:::unchanged
  subgraph Sys["claude-workflow [Containers: skills, agents, scripts]"]
    B["<b>wf-build</b><br/>[Component: skill]<br/>Directs, asks, keeps the doc"]:::changed
    I["<b>implementer</b><br/>[Component: agent]<br/>Builds, checks and commits a chunk"]:::changed
    R["<b>code-reviewer</b><br/>[Component: agent]<br/>Reads the whole change"]:::unchanged
    T["<b>ticket.py</b><br/>[Component: script]<br/>Is the chunk committed?"]:::unchanged
    G["<b>run-guardrails.py</b><br/>[Component: script]<br/>Judges the files, records the chunk"]:::changed
    H["<b>commit_gate.py</b><br/>[Component: script]<br/>Refuses without a pass for the chunk"]:::changed
    X["<b>wf-clear-context</b><br/>[Component: skill]<br/>Goes away"]:::removed
  end

  B -->|"doc, chunk"| I
  I -->|"runs"| G
  I -->|"commits"| Git
  H -->|"guards"| Git
  T -->|"reads"| Git
  B -->|"asks"| T
  B -->|"at the end"| R

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L2[Removed]:::removed
    L0 ~~~ L1 ~~~ L2
  end
  Legend ~~~ B
```

## Plan
**Per chunk,** `/wf-build` dispatches a fresh implementer, one at a time. That one sees its new tests fail, writes the code, runs the guardrails in chunk mode,
repairs what they find and commits with a `Workflow:` line. Without guardrails it runs the project's tests instead, with the same limit of 3 attempts. `/wf-build` then
runs `ticket.py`, and goes on only when three things hold, whatever the answer says: the chunk is `done`, `uncommitted` is `none`, and exactly one commit was added since the dispatch, the one that `ticket.py` names. Otherwise it shows the user what differs. From the commit message, not the diff, it writes deviations and unseen
tests into As-built and gaps where they belong in the doc, and it ticks the chunk with its attempts (`(attempts: 2)`), in a commit of the doc alone. A chunk that is committed but not ticked, after an interruption, gets the same.

**The gate** keeps an implementer from passing with a weaker mode. A pass records its ticket and chunk, and a commit whose message names a chunk needs the pass of that chunk.
A commit without the line goes on as today, but its chunk does not count as done, and the line cannot be added later without a new pass.

**After the review,** all fixes of a pass go to one fresh implementer, which gets the findings as a file. Fixes are follow-up commits, never folded into the chunk's commit. `/wf-build` goes on only when `uncommitted` is `none` and exactly one commit was added, with the `fix` line. Its `Deviation:` and other lines go into the doc like those of a chunk. A test or check that fails at the end of the build is a finding too; its fix counts as a review pass, so the limit of two passes holds. `/wf-close` does the same for small gaps it
finds; a larger one still becomes a new chunk. So no session edits code, except for a small ticket, and for a merge conflict with `main` when the user asks the session to solve it.

**The skills start from `ticket.py`.** `/wf-build`, `/wf-design` and `/wf-close` run it when they load, and their pages on finding the doc and the worktree go. The context
file becomes the token script's own: no skill reads or writes it, and `/wf-close` only deletes it. With it go `/wf-clear-context`, the options to delete specs or keep
them out of git, because the state is in the commits, and the search in folders from before 2.5.

### Alternatives
- The session writes all code itself: lost because the user measured that both the result and the cost get worse.
- A fresh implementer for each retry, as today: lost because each one reads the doc and the code again to repair one line.
- Only the prompt and the final review keep the implementer to chunk mode: lost because nothing would enforce the scope of a chunk.
- The gate reads the doc and checks the scope itself: lost in CW-4; comparing with the record needs no doc.
- Chunks in parallel without guardrails, as today: lost because two implementers would commit in one working tree.
- Small review fixes by the session itself: lost because the diff and the output of checks would come back into it.
- `/code-review` in place of the code reviewer: lost for now because that one also judges the architecture decision and unseen tests.
- A review halfway through builds of five chunks or more: lost for now because it costs a review each time; the trial shows whether it is needed.
- No retrospective: lost because earlier retrospectives are where repeated mistakes are found.

## Interfaces
**Brief of the implementer**, nothing else in it:
```
Doc: docs/specs/tra/tra-1544-refund.md
Chunk: 2
Guardrails: python3 /…/run-guardrails.py --doc docs/specs/tra/tra-1544-refund.md --chunk 2 --report .claude/workflow/TRA-1544-guardrails.json
Attempts: 3
```
- `Guardrails` only when they are active. `Attempts` is their `maxAttempts`, else 3. The implementer adds `--base`, the `HEAD` at its start, and `--attempt`, from 1, also after an earlier implementer stopped.
- For review fixes: `Chunk: all`, and a line `Findings: .claude/workflow/<ID>-findings.md`, a file that `/wf-build` writes with the Blocker and Major findings, or `/wf-close` with the gaps.
- A run can last longer than a Bash call may. Then the implementer removes the old report, starts the run in the background, and waits in the foreground until the report is there or the run has ended, before it answers. No report means `STOPPED`, at once, like exit code 2 and `unexpected-commit`, since a repair cannot change them.
- Uncommitted files at its start are the unfinished work of the same chunk: it goes on from them. So before the first dispatch, `/wf-build` shows the user what
  `ticket.py` lists as `uncommitted`, also without guardrails, and settles what does not belong to the next chunk.
- It never edits the doc, with or without guardrails, never pushes, and never uses `--change`.
- It answers `STOPPED` when a finding is wrong, and without guardrails `BLOCKED` when tests fail that have nothing to do with its chunk, unless the doc accepts them.

**Commit**, in a command of its own, with `-F .claude/workflow/<ID>-commit.txt`, a folder that the guardrails ignore. `/wf-close` deletes that file and the one with the findings:
```
TRA-1544 Refund an order in parts

<what and why, by the project's rules>

Deviation: the amount is checked in Order, because Refund does not know the total
Not seen failing: RefundTest.rejectsZero: the type already forbids it
Gap: the doc does not say who may refund; built for every signed-in user
Attempts: 2
Workflow: TRA-1544 chunk 2
```
`Deviation:`, `Not seen failing:` and `Gap:` (what the doc left open) once for each case, `Attempts:` only when more than 1. A review fix ends with `Workflow: TRA-1544 fix`. Trailers that the project or Claude Code asks for may follow.

**Answer**, at most 15 lines: `**Status:** DONE`, `STOPPED` or `BLOCKED` (the token script reads that line), and the commit. The last two leave the work uncommitted and
give the failed check or the question, the options and its own choice.

**The record of a pass** in chunk mode gets two keys more: `"ticket": "TRA-1544"`, from the doc's frontmatter at `--base`, in upper case, or `null` without one, and `"chunk": "2"` or `"all"`. A pass of change mode has neither. `version` stays 1.

**The gate** looks for the lines `Workflow: <ID> chunk <n>` and `Workflow: <ID> fix`, read as `ticket.py` reads them: `chunk 02` and trailing spaces count.
- **Where:** the values of `-m` and `--message` without their quotes, the lines of the command as typed (for `-m "$(cat <<'EOF' … )"`), and the file of `-F` or `--file`, taken from the commit's folder. In a command that cannot be split into words only the typed lines are looked at.
- **When:** after the exceptions for a merge and for free paths after `--`, but before the one for a tree without changes that need a pass. In such a tree a line is refused, so `--amend` and `--allow-empty` cannot add one. A chunk that
  changes only free files is committed by naming them. The implementer looks at its commit before it answers, and repairs a missing line with `git reset --soft HEAD~1`, a new run and a new commit. The session never resets.
- **Amend:** for `--amend` without a new message, when changed files need a pass, the lines of the message of `HEAD` count. So a chunk's commit cannot take in files after a weaker run.
- **Fits:** a `chunk` line needs a record of that ticket and that chunk; a `fix` line one of that ticket with chunk `all`. Each line found must fit.
- **Unreadable:** when the command has the text `Workflow: <ID> chunk <n>` or `Workflow: <ID> fix`, but not as a whole line in one of these places, as with `--trailer` or `$'…'`, it is refused with the request to use `-F <file>`. So is a file of `-F` that cannot be read, and `-F -`, also without a line, since the gate cannot know.
- **Built message:** a value of `-m` or `--message` in which the shell puts something, `$(…)`, a backtick or a variable, is refused with the same request, also without a line and after any pass, since the
  gate cannot know the text. A `$` or backtick that stays literal, in `'…'` or after `\`, is no such thing. `$(cat <<'EOF' … )` goes on, since its text is typed; with `<<EOF` only when its text has no expansion.
- **Reused message:** `-C`, `-c`, `--reuse-message` and `--reedit-message` are refused with the same request, also without a line and after any pass, since git would copy the
  lines of another commit. So are `--fixup=amend:…` and `--fixup=reword:…`. Only `--amend` with `-C HEAD` or `-c HEAD` goes on to the rule under Amend. The exceptions for a merge and for free paths come first, as for every message.
- **Order:** without a valid pass, the refusal of today comes before all of these. **Limits:** in a command that cannot be split into words, a built or reused message is not seen. A commit without a message option can take its text, and a
  line in it, from `.git/MERGE_MSG`, for example after `git cherry-pick -n`. Nor is a variable seen in `--trailer`, in `--fixup` or in place of whole options, nor a line spelled with escapes in `$'…'`, completed by a heredoc's text or split by a backslash at the end of a line.

Otherwise it refuses:
```
Commit refused: the message says "Workflow: TRA-1544 chunk 2", but the last pass was for chunk 1 of TRA-1544.
Run chunk mode for what the message says, never --change.
```
The other endings are `was for all chunks of TRA-1544`, `was for one without a ticket` and `was in change mode`; without changes that need a pass it says `but no changed file needs a pass`, and names the repair.
Without any record the refusal of today comes. A chunk record from 5.9.0, without `ticket`, counts as one without a ticket.

**`/wf-build`** acts on the state that `ticket.py` prints:

| State | Action |
|---|---|
| `approved`, `building` | build the next open chunk |
| `built`, `review: none` | review |
| `built`, `review: clean` | close |
| `built`, `review: violations` | show what is open and ask the user: fix it, with one more review pass over the fixes and a new review line, or stop |
| `none`, `draft`, `closed`, `unclear` | build nothing; show the lines and `next` |

`/wf-close` goes on with every `built` state; when `review` is not `clean`, it runs the review first, as today. `/wf-design` goes on with `none` and `draft`, and offers to reopen
`approved`, `building`, `built` and `closed`. In all remaining cases both show the lines and `next`.

The review line says `CLEAN` only when the tests and guardrails passed too, since `ticket.py` reads only that word. The implementer accepts only a doc with
`status: approved`, so `/wf-close` dispatches the fixes of small gaps before it sets `built`.

When `worktree:` is not the current one, a skill enters it (`EnterWorktree` with its path); if that is refused, it asks the user to start the session there. `/wf-close` offers to remove it when it is not the main checkout. The argument is a ticket ID; a doc path is no longer accepted.

- `phiwer/skills/wf-build/SKILL.md` has at most 9,000 bytes (now 11,034).
- In every skill the phase key of the token script (`wf-build`, `wf-build-s2`) follows from the `phase` column of the ticket's ledger in the current worktree, not from the context file: the plain key when no row has it, else the next number, also for a second recording in one session. The path after `--context` stays as it is.
  `/wf-close` deletes that file, and the one in the ticket's worktree if there is one.
- `/wf-design`, `/wf-build` and `/wf-close` commit the ledger by name after they have written it, also without guardrails. `/wf-discover` still commits nothing. It
  resumes from the latest snapshot in its folder, and keeps its `--context` path.
- `/wf-design` checks before it creates a doc whether git ignores it. If so it stops, says that specs have to be committed, and names the ignore rule (`git check-ignore -v`), which the user removes.
- New work on a ticket gets new chunk numbers, never one that has a commit. Whoever adds a chunk after a review also changes the start of the old line to `- Earlier build review:`, so that `ticket.py` prints `review: none` and
  the build reviews again. That is `/wf-design` when it reopens a ticket, and `/wf-close` for a larger gap.

## Rollout
- **Order and migration:** close open tickets first. 6.0.0 does not find docs in `docs/design`, and ignores the removed options in an old `project-config.json`.
- **Switch:** none; the version is 6.0.0. It stays on the branch `cw-6` until AC15 is judged; the trial runs it with `claude --plugin-dir`.
- **Way back:** install 5.9.0. It reads the ticks, so a half-built ticket can go on there.
- **Watch:** the main session's share of `wf-build` in the token ledger, against the numbers under Problem.

## Acceptance criteria
- AC1: After a pass for chunk 1 of `T-1`, a commit with the line `Workflow: T-1 chunk 1` shall go on, given with `-m "…"`, with `-m "$(cat <<'EOF' … )"` or with `-F <file>`. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC2: After a pass of change mode, of another chunk, of `all` or of another ticket, that commit shall be refused with the message under Interfaces, also when only one of two `Workflow:` lines does not fit. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC3: A `fix` line shall go on after a pass with `--chunk all` and be refused after a pass for one chunk. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC4: With `-F -`, a file that does not exist, `--trailer "Workflow: T-1 chunk 1"` or the line inside `$'…'`, the commit shall be refused, also after the right pass; with `chunk 01` it shall be judged as `chunk 1`. With `-C <commit>`, `-c <commit>`, their long forms, `--fixup=amend:<commit>` or `--fixup=reword:<commit>` it shall be refused too, but `--amend -C HEAD` shall be judged as under AC17. With `-m "$(cat <file>)"`, `-m "$(git log -1 --format=%B)"`, `-m "$MSG"`, a backtick or `chunk $N` it shall be refused, but with a literal `$` in `'…'` it shall go on. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC17: After a pass of change mode, `--amend --no-edit` on a commit with a `chunk` line shall be refused, and on one without shall go on. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC5: A commit without a `Workflow:` line whose message the gate can read, a merge, and a commit that names only free paths shall be judged as before. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC16: In a tree without changes, `--amend` or `--allow-empty` with a `chunk` line shall be refused. Test: `phiwer/scripts/tests/test_commit_gate.py`
- AC6: The record shall have `ticket` and `chunk` as under Interfaces, also for a doc without `ticket:`. Test: `phiwer/scripts/tests/test_run_guardrails.py`
- AC7: `implementer.md` shall name the lines `Workflow:`, `Deviation:`, `Not seen failing:`, `Gap:` and `Attempts:` and the brief's lines, and no longer say that it must not commit. Test: `phiwer/scripts/tests/test_plugin.py`
- AC8: `/wf-build` shall run `ticket.py` when it loads and after each implementer, not mention `git diff` in its chunk loop, and have at most 9,000 bytes. Test: `phiwer/scripts/tests/test_plugin.py`
- AC9: The implementer's instructions shall say: after `Attempts` failed runs, `STOPPED` with the failed check, and commit nothing. Test: `phiwer/scripts/tests/test_plugin.py`
- AC10: `/wf-build` shall name the three conditions after each implementer, and say that it otherwise shows the user what differs and does not commit in the implementer's place. Test: `phiwer/scripts/tests/test_plugin.py`
- AC11: The skill `wf-clear-context` and the names `deleteSpecOnClose`, `designDir`, `legacyDocDir`, `archiveDir`, `worktreePath` and `docPath` shall be gone from the Markdown files of `phiwer/`, and
  `-context.json` shall be there only in calls of the token script and where `/wf-close` deletes the file. Test: `phiwer/scripts/tests/test_plugin.py`
- AC12: `/wf-design` and `/wf-close` shall run `ticket.py` when they load. Test: `phiwer/scripts/tests/test_plugin.py`
- AC13: Every script and reference that a skill names with `{SKILL_DIR}` or `${CLAUDE_PLUGIN_ROOT}`, and every skill or agent it names as `phiwer:<name>`, shall exist. Test: `phiwer/scripts/tests/test_plugin.py`
- AC14 (manual): in a throwaway repo with guardrails, build a chunk whose first try breaks a test. The implementer repairs and commits it, and the build session's
  transcript has neither the diff nor the output of the test. A second chunk that changes a protected file leads to a question to the user.
- AC15 (manual): build two or three real tickets, one with five chunks or more, before 6.0.0 is released. The user compares findings, later
  fixes and the main session's share with earlier tickets.
- Default: whatever the doc does not cover is `STOPPED`, and the user decides.
- Unchanged: a build without guardrails needs no config and no pass; the review at the end with its two passes; `/wf-close` after a clean build; small tickets.

## Boundaries
- **Impact:** `wf-clear-context`, `deleteSpecOnClose`, `designDir`, `legacyDocDir`, `archiveDir`, `worktreePath`, `docPath`, `lastPhase`: chunks 2 and 3. `lastPhase` stays in `record-token-usage.py`, which
  ignores it in old files. Chunks in parallel: also in the templates, chunk 2; `--design-dir` and `--archive-dir` stay options of `check-rule-citations.py`. The mode "local only" of `/wf-init` hides the
  workflow's own files, but no longer `specDir`, so the ledger is visible too. Archived specs and `docs/discovery/` keep the old names: they are history.
- **Out of scope:** the option `worktreesEnabled`; a shorter `/wf-design` (CW-7) and `/wf-init` (CW-8); changes of `ticket.py`; tickets that were started before.
- **Stop if:** the gate refuses a commit of an implementer after a pass for its chunk, or `ticket.py` has to change.

## Implementation

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/run-guardrails.py`, `phiwer/scripts/tests/test_run_guardrails.py` | `ticket` and `chunk` in the record; may change existing tests: one compares the whole record | AC6 |
| 1 | `phiwer/scripts/commit_gate.py`, `phiwer/scripts/tests/test_commit_gate.py` | Compare the message with the record | AC1, AC2, AC3, AC4, AC5, AC16, AC17 |
| 1 | `phiwer/references/guardrails.md` | The gate and the record: which chunk a pass was for | AC2 |
| 2 | `phiwer/agents/implementer.md` | Runs the guardrails, repairs, commits; brief, commit and answer as under Interfaces; review fixes from a findings file | AC7, AC9, AC14 |
| 2 | `phiwer/skills/wf-build/SKILL.md` | Directs only; starts from `ticket.py`; the table of states; no parallel chunks; fixes as follow-up commits by an implementer; no context file, no removed options, the phase key from the ledger | AC8, AC10, AC14, AC15 |
| 2 | `phiwer/references/guardrails-build.md` | Who runs what. Kept: "Every commit", "The doc is committed" and the preflight. Gone: the step for docs outside `specDir`, "Clean tree" (now for every build, in the skill), and all that the implementer does now | AC7, AC14 |
| 2 | `phiwer/references/guardrails.md` | `maxAttempts` counts the runs of one implementer; the implementer runs the script | AC9 |
| 2 | `phiwer/skills/wf-design/references/templates/default.md`, `phiwer/skills/wf-design/references/templates/frontend.md`, `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md` | Chunk notes no longer ask what can run in parallel | AC8 |
| 2 | `phiwer/scripts/tests/test_plugin.py` | `BuildTest` | AC7, AC8, AC9, AC10 |
| 3 | `phiwer/skills/wf-clear-context/SKILL.md` | Delete | AC11 |
| 3 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-close/SKILL.md` | Start from `ticket.py`; no context file, no removed options, no search in old folders. Design: new chunk numbers after a reopening; stop when git ignores the doc. Close: fixes by an implementer; when it is read by `/wf-build`, run `ticket.py` itself | AC11, AC12, AC13 |
| 3 | `phiwer/skills/wf-discover/SKILL.md`, `phiwer/skills/wf-init/SKILL.md` | Discover: no step that writes a context file. Init: no questions or steps for the removed options, no hidden specs in "local only", and the guardrails question says that the implementer checks and commits | AC11 |
| 3 | `phiwer/references/pull-request.md` | The spec is always there | AC11 |
| 3 | `phiwer/scripts/tests/test_plugin.py` | `RemovedPartsTest`; may change existing tests: those that quote `/wf-close` Step 0 | AC11, AC12, AC13 |
| 3 | `README.md`, `phiwer/.claude-plugin/plugin.json` | The flow, guardrails in a build, config, worktrees, an upgrade note; version 6.0.0 | AC15 |

Chunk notes: 2 needs 1, and 3 needs 2. Between 2 and 3, `/wf-close` still points at parts of `/wf-build` that are gone; the branch is not used for other tickets before 3 is built.

### Chunk progress
- [x] Chunk 1: The gate knows which chunk a pass was for
- [x] Chunk 2: Implementers commit their chunk
- [x] Chunk 3: The context file belongs to the token script
- Build review: CLEAN after 2 pass(es) on 0363b0972abdc2b5ddc1de1e7d936235e2e7d235..1c6300d0034fcb02c6568023f10049cc02798f6e; unittest (202 tests), check-docs.py, check-spec.py green; main: not checked: git fetch was refused by the remote, not behind the local origin/main

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): round caps reached; the user accepted on 2026-12-31 that nobody reviewed the last fixes
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: "Reused message" under Interfaces (part of AC4) was added by the user's decision on 2026-12-31, after the first implementer reported the gap; a second implementer built it.
  With `--amend`, only the literal `HEAD` is accepted, not `@` or its hash. In a command that cannot be split into words these options are not seen.
- Chunk 1: a `--trailer` whose value starts with `Workflow:` or `Workflow=` is refused in any spelling, because git makes a whole line of each.
- Chunk 1: `-F` with something that is not a regular file (`/dev/stdin`, a folder) counts as unreadable.
- Chunk 1: not seen failing: `test_goes_on_after_the_pass_of_the_chunk` (AC1), `test_other_commits_are_judged_as_before` and `test_a_merge_with_a_line_goes_on` (AC5): these commits already
  went on before the change. Each failed against a copy of the gate with a deliberate mistake.
- Chunk 2: an extra test checks that neither the templates nor `/wf-build` mention parallel chunks.
- Chunk 2: `/wf-build` checks "exactly one commit" by requiring that the only parent of `HEAD` is the commit noted before the dispatch.
- Chunk 2: the guardrails run `--all` at the end goes to the subagent that runs the project's tests, so that its output stays out of the session.
- Chunk 2: when something stays open, `/wf-build` ends with `/wf-build {TICKET}` instead of `/wf-close`, to match the table of states.
- Chunk 3: when `/wf-close` reviews, a subagent runs the tests and the result is written as a new `- Build review:` line, as in `/wf-build`, so that an interrupted close does not review again.
- Chunk 3: after an implementer fixed small gaps, `/wf-close` reviews and tests that one commit once; what is still open is the user's decision.
- Chunk 3: when `/wf-close` offers to remove the worktree, it says first whether the branch is merged, and advises to keep the worktree while it is not.
- Chunk 3: `/wf-close` also ticks a chunk that is committed but not ticked, and takes over the lines of its commit message.
- Chunk 3: the later steps of `/wf-discover` have a number one lower, because its Step 2 (the context file) is gone.
- Chunk 3: not seen failing: `test_what_a_skill_names_exists` (AC13): every name existed before too. It failed against a `/wf-close` with a wrong script name, and with a wrong agent name.
- Chunk 3: `/wf-build` (chunk 2) read `project-config.json` only in the current worktree, which usually lacks that ignored file. It now falls back to the main checkout, like the other skills.
- Known limit: when `/wf-close` is interrupted after it archived the spec and before it committed, `ticket.py` prints `closed`, so it does not resume. A repair needs a change of `ticket.py`, which is out of scope.
- Chunk 1, review pass 1, Major: a message that the shell builds in `-m` (`"$(cat <file>)"`, `"$(git log -1 --format=%B)"`, `"$MSG"`) went on without being read, so a chunk could count as done after a pass
  of change mode. Fixed in a follow-up commit: "Built message" and "Limits" under Interfaces.
- Chunk 1, "Built message": the gate now reads the words after an unquoted `$(…)` too. Before, `--date $(date -I) -m "$MSG"` hid the `-m`. Arithmetic (`$((…))`) counts as something that the shell puts in.
- Chunk 1, "Built message": a heredoc counts as typed only as a plain `cat` with that one redirection, so `cat - <<'EOF'` or a pipe after it is refused.
- Chunk 1, "Built message": not seen failing: `test_a_literal_dollar_or_backtick_goes_on` (AC4), since these commits went on before. It failed against a copy of the gate that takes no heredoc as typed.
- Chunk 1, review pass 2 (CLEAN), Minor, left as limits: a `Workflow:` line completed by the text of a heredoc, and a line or variable split by a backslash at the end of a line. Each needs an unnatural spelling.
- Close: AC1 to AC13, AC16 and AC17 have passing tests. Those of AC7 to AC13 check the text of the prompts, not that an agent follows it. No live build with this version was made.
- Close: `git fetch` was refused, but GitHub's API showed that `origin/main` was up to date and the branch not behind it. The local `main` was merged after the review; it brought only the CW-10 entry in `ROADMAP.md`.
- Close: also changed, not in the Implementation table: `ROADMAP.md` (CW-6 ticked) and the token ledger.
- Changed by CW-19 (`docs/specs/archive/cw/cw-19-close-check.md`): a clean build closes the ticket by itself only when it was short.
- Changed by CW-24 (`docs/specs/archive/cw/cw-24-commit-gate-allowlist.md`): a message is read only from a literal `-m`, `-F <file>` or `-F - <<'EOF'`; every other way to give one is refused. The match of the `Workflow:` line and the pass holds.
- Changed by CW-33 (`docs/specs/archive/cw/cw-33-free-paths-from-a-commit.md`): with a `Workflow:` line no file is free, so a chunk of only free files needs its pass too.
- Changed by CW-37 (docs/specs/archive/cw/cw-37-find-ticket-anywhere.md): its known gap of an interrupted close is closed, since `/wf-close` goes on from `closed`.

### Accepted gaps
- AC14 and AC15 are not done. The user accepted on 2026-12-31 to close the ticket without them and to do both later. Until AC15 is judged, 6.0.0 is not released (Rollout).

## Retrospective
- **Gaps:** the doc listed where the gate looks for a message, but not every way in which git gets one. The first implementer found `-C`, the build review `-m "$(cat <file>)"`, and
  the fix and its review seven rarer forms, now limits. Two goldfish and two critic rounds had missed them.
- **Went well:** no chunk stopped, and the second review pass was CLEAN. Implementers reported gaps instead of settling them silently.
- **To change:** the session had half of the build's tokens, since it still read every diff. That is what this ticket changes; AC15 has to show the effect.
- Rule candidate, seen in CW-4 too: ways around the commit gate are found only when it is run, not when its design is read. Proposed as a test, not as text: one that goes through the options of
  `git commit -h` and fails for an option that the gate does not know. The user agreed: CW-11.
- Seen once: a doc edit and the dispatch that depends on it were sent together. The edit was refused, so the implementer started from the old doc and had to be stopped.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 6 | 118,029 | 8,798,852 |
| wf-build | 8 | 139,208 | 8,678,151 |
| wf-close | 0 | 6,091 | 921,992 |
| **grand total** |  | **263,328** | **18,398,995** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
