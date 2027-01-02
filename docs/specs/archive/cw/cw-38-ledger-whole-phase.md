---
title: The ledger counts the whole phase
ticket: CW-38
status: built
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: medium         # medium | large
implementer: opus    # sonnet | opus. opus for a large or subtle ticket; see /wf-design Step 7.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
unread: Decision (Downside, Public interfaces), AC6, AC7, AC10, Default, Interfaces and details (Boundary, Tails), chunks 1 to 3
---

# The ledger counts the whole phase

## Intent
- **Who and what:** whoever improves this workflow reads in the token ledger what each phase cost. The numbers are too
  low: a phase writes its row before its last steps, and 26% of the tokens of 27 sessions are in no row, most of them of
  closes. Some responses are counted twice, and so is a closed ticket in a sum.
- **Why now:** the target for a cheaper close cannot be judged, and CW-39 reads only the ledger.
- **Outcome:** the rows of a session add up to its transcript, each response once.

## Decision
A phase still records just before its commit, which has to hold the row. What comes after is added by the **next
record**, of any ticket, as a row `<phase>-tail`: a build adds the end of the design, and the next ticket adds the end of
a close and commits it with its own files.

Each row names its session and the time of its last response. The next record of that session starts there, so the
context JSON and the `token-session-*.json` files go away. The total is the sum of the phase rows, and no longer a row.

- **Placement:** extend `phiwer/scripts/record-token-usage.py` and the ledger's CSV
- **Responsibility:** the script counts each response of a session once, in the ledger of the ticket that used it.
- **Because:** one committed source cannot disagree with another, and nothing has to be deleted. In the 27 sessions all
  timestamps were in order, and no response was in two files.
- **Downside:** a pull request can hold ledger rows of another ticket. If a closed session is used again between two
  records, two branches can add different tails to one ledger: a merge conflict, solved by keeping both sides. The end of
  a close stays uncounted until someone records on the same machine, on a branch that has the merged ledger, while
  Claude Code still has the transcript. A tail on a branch that is then abandoned is lost. Without `/clear`,
  work near the border of two tickets in one session can count for the wrong one. A session that recorded before the
  update and goes on after it counts twice.
- **Public interfaces:** the ledger gets the columns `session` and `counted_until` (session ids are then in git) and
  `-tail` rows, and no new `ALL_PHASES_TOTAL` rows. `record-token-usage.py` loses `--context` and
  `--cleanup`, and gets `--no-tails`.
- **Expected sizes:** 16 ledgers, 64 KB today; some hundreds later. A record reads all of them,
  and walks the transcript folder once.
- **Decided by:** Philip Werner, 2027-01-02

### Alternatives
- Keep `token-session-*.json`: lost because local files can disagree with the ledger and have to be deleted.
- A hook at the end of a session: lost because it runs after the commit, often after the worktree is gone.
- Record as the very last step: lost because 10 to 55 responses of a close follow the commit.
- Tails only for the same ticket: lost because the end of a close stays uncounted.
- A second ledger commit in the close: lost because it needs another push.
- A total row with `scope=total`: lost because a later tail makes it wrong.

### Assumptions
- A1: later versions of Claude Code keep responses in the order of their timestamps. If wrong: one is missed or counted
  twice at a boundary.
- A2: nobody forks a session between two phases. If wrong: the copied responses count again, as today.

### C1 System context
The plugin also reads earlier sessions, and commits the last steps of an earlier ticket.

```mermaid
---
title: "C1 System context: counting what a ticket costs in tokens"
config:
  flowchart:
    wrappingWidth: 420
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Runs /wf-design, /wf-build, /wf-close<br/>Reads what a ticket cost"]):::unchanged
  Plugin["<b>phiwer plugin</b><br/>[System]<br/>Runs the workflow's phases<br/>Writes down token cost per ticket"]:::changed
  Claude["<b>Claude Code</b><br/>[External system]<br/>Runs the sessions<br/>Keeps transcripts on local disk"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Keeps each ticket's cost ledger<br/>next to its spec"]:::unchanged

  Dev -->|starts a phase| Plugin
  Plugin -->|"reads transcripts of this<br/>session, and of earlier ones<br/>with uncounted last steps"| Claude
  Plugin -->|"commits ledger rows,<br/>also the last steps<br/>of an earlier ticket"| Git
  Dev -->|reads the ledger| Git

  linkStyle 1,2 stroke:#b26a00,stroke-width:2.5px
```

Amber: changed · Grey: unchanged

### C2 Containers
The ledger holds what the two side files held, and those go away.

```mermaid
---
title: "C2 Containers: token ledger counting (CW-38)"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  subgraph Plugin["phiwer plugin [System]"]
    Skills["<b>Skills</b><br/>[Container: Markdown prompts]<br/>wf-design, wf-build, wf-close,<br/>wf-discover, small ticket<br/>Commit every ledger file named"]:::changed
    Record["<b>record-token-usage.py</b><br/>[Container: Python script]<br/>Counts responses after each<br/>session's last counted time"]:::changed
    Close["<b>close-check.py</b><br/>[Container: Python script]<br/>Reports the facts of a close,<br/>keeps context files"]:::changed
    Ledger[("<b>Token ledger</b><br/>[Store: CSV per ticket, in git]<br/>New columns: session,<br/>counted_until")]:::changed
    Context[("<b>Context JSON</b><br/>[Store: TICKET-context.json]<br/>Totals per phase")]:::removed
    Session[("<b>Session files</b><br/>[Store: token-session-ID.json]<br/>Ids of counted responses")]:::removed
  end
  Transcripts["<b>Session transcripts</b><br/>[External: Claude Code JSONL]<br/>Main session and subagents"]:::unchanged

  Skills -->|"run --mode record<br/>and --mode total"| Record
  Skills -->|"run the report<br/>and --cleanup"| Close
  Record -->|"reads each file once"| Transcripts
  Record -->|"reads counted_until,<br/>appends phase and tail rows,<br/>sums the total"| Ledger
  Close -->|"reads the phases"| Ledger
  Record -.->|"removed"| Context
  Record -.->|"removed"| Session

  linkStyle 0,2,3 stroke:#b26a00,stroke-width:2px
  linkStyle 5,6 stroke:#c62828
```

Amber: changed · Grey: unchanged · Dashed red: removed

### C3 Components
A record asks the ledger for the boundary, and then settles earlier sessions.

```mermaid
---
title: "C3 Components: record-token-usage.py"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  subgraph Script["record-token-usage.py [Container: Python]"]
    Record["<b>Record</b><br/>[Component: mode record]<br/>Phase rows, then tails"]:::changed
    Total["<b>Total</b><br/>[Component: mode total]<br/>Sums phase rows, writes nothing"]:::changed
    Tail["<b>Tail finder</b><br/>[Component]<br/>Settles other sessions"]:::new
    Boundary["<b>Boundary lookup</b><br/>[Component]<br/>Latest counted_until per session,<br/>ledgers of every worktree"]:::new
    Reader["<b>Transcript reader</b><br/>[Component]<br/>One pass: responses after boundary,<br/>tokens, model, effort, agent, outcome"]:::changed
    Writer["<b>Ledger writer</b><br/>[Component]<br/>Rows with session, counted_until"]:::changed
    Context["<b>Context store</b><br/>[Component]<br/>Context JSON, session files,<br/>flags --context and --cleanup,<br/>stray merge"]:::removed
  end

  Transcripts[("<b>Session transcripts</b><br/>[Store: JSONL]")]:::unchanged
  Ledger[("<b>Token ledger</b><br/>[Store: CSV per ticket]")]:::changed

  Record -->|"asks where this session<br/>was counted to"| Boundary
  Record -->|reads the current session| Reader
  Record -->|then settles earlier sessions| Tail
  Tail -->|"asks where each session<br/>was counted to"| Boundary
  Tail -->|reads each earlier session| Reader
  Record -->|phase rows| Writer
  Tail -->|tail rows| Writer
  Boundary -->|reads| Ledger
  Writer -->|appends| Ledger
  Reader -->|reads once| Transcripts
  Total -->|reads| Ledger
  Record -->|removed| Context
  Total -->|removed| Context

  linkStyle 0,2,3,4,6,7 stroke:#2e7d32,stroke-width:2px
  linkStyle 1,5,8,9,10 stroke:#b26a00,stroke-width:2px
  linkStyle 11,12 stroke:#c62828,stroke-width:2px,stroke-dasharray:5 5
```

Green: new · Amber: changed · Grey: unchanged · Dashed red: removed

## Acceptance criteria
- AC1: When one session records twice (two phases, two tickets or one key twice), each response shall be in exactly one
  of the records: the earlier one up to its `counted_until`, the later one after it. Test: `test_record_token_usage.py`
- AC2: When an earlier session of the ticket has responses after its `counted_until`, a record shall add `wf-design-tail`
  with exactly those. Test: `test_record_token_usage.py`
- AC3: When that session belongs to another ticket in the same ledger folder, the tail shall go into that ticket's file,
  and the script shall print the path. Test: `test_record_token_usage.py`
- AC4: After the next record, the rows of a session shall equal a recount of its main and subagent transcripts, also when
  they grew while the script ran. Test: `test_record_token_usage.py`
- AC5: When a later `counted_until` of a session stands only in another worktree, or in a commit of another local or
  remote-tracking branch, that one shall count: after a switch of branch nothing is counted again, and two branches
  don't add the same tail. Test: `test_record_token_usage.py`
- AC6: With `--no-tails` no tail is added. A session without a transcript, or with nothing new, or whose last row is of a ticket without a ledger in this
  checkout, gets no tail. Test: `test_record_token_usage.py`
- AC7: `--mode total` shall print one line for each distinct `phase` value and the sum from the CSV, without old `ALL_PHASES_TOTAL` rows, and write
  nothing. Test: `test_record_token_usage.py`
- AC8: No mode shall write a context JSON or session file. Test: `test_record_token_usage.py`
- AC9: `close-check.py` shall not report a ledger of another ticket as drift, nor take a `-tail` row for a phase. Its
  `--cleanup` still deletes the other temp files. Test: `test_close_check.py`
- AC10: Every skill that commits the ledger shall commit the other ledgers that the record named too; `/wf-discover`,
  which commits nothing, shall add no tails. Test: `test_plugin.py`
- Default: when a tail or the lookup in the branches fails, a line on stderr says so, and the phase is still recorded, with
  exit code 0. After a failed lookup no tails are added.
- Unchanged: existing rows, the other columns, `--mode split`, the phase keys (`-s2`), and when each skill records.

## Scope
- **Out of scope:** correcting old ledgers; tails of sessions recorded before this version; CW-39; CW-41; deleting side
  files of earlier versions, which the upgrade page names.
- **Stop if:** a real transcript has responses out of order, or one response in two files.

## Interfaces and details
Discovery: `docs/discovery/workflow-analysis/2027-01-01-discovery.md` (section 7, bugs 10 to 12). Earlier specs: `CW-6`
(`docs/specs/archive/cw/cw-6-implementers-commit.md`) still holds: phase keys come from the ledger. `CW-13`
(`docs/specs/archive/cw/cw-13-four-sections-to-approve.md`) changed: no total row. `CW-19`
(`docs/specs/archive/cw/cw-19-close-check.md`) changed: no context files to delete. `CW-23`
(`docs/specs/archive/cw/cw-23-slim-skills.md`) changed: `--context` is gone altogether.

### Interfaces
**Columns.** `session` and `counted_until` come last in `LEDGER_HEADER`. All rows of one record (`phase`, `main`,
`subagent`) have both. `_migrate_ledger` widens older files. `--mode detail` leaves both blank, so that it moves no boundary.

**Boundary.** The time of a response is the `timestamp` of its first line, or that of the line before when it has none. The *last row* of a session is the one with the
largest `counted_until`, over the ledger folder in the files of every worktree and in the commits of all local and
remote-tracking branches (one `git grep` over the refs). That time is the boundary. Of two rows with the same
`counted_until` (a record with nothing new), the last is the one with the later `timestamp`. No row
means: count from the start. Rows without a session, or too short to have one, are ignored. When the folder is not in a git repository, only its
own files count. Exit code 1 of `git grep` is no match, not a failure.

**What a record counts.** Responses after the boundary, up to `counted_until`:

| Record | `counted_until` |
|---|---|
| current session | time of the last response in the main transcript, which is read before the subagents' |
| tail | time of the last response in any file of that session, leaving out those after the script started |

With no response to count, the current session's row has zeros and keeps the boundary. Later lines go to the next record. A subagent that runs across a boundary counts as a dispatch where its first response is, and has its outcome
where that line is. A verdict in a later line of a response that an earlier record counted gets a `subagent` row with
0 dispatches and 0 tokens.

**Tails.** After the current phase, for each other session in the files of `--ledger-dir`. The tail goes to the ticket and
phase of the session's last row, and only if that ticket has a file in `--ledger-dir`; `-tail` is added once. Its `timestamp` is its
`counted_until`, and `user` and `plugin_version` come from that row, so that two branches write the same text. In a merge conflict of a ledger both sides stay, and a row
that stands in both stays once. A transcript not
changed after the boundary is not read. A tail has
`main` and `subagent` rows like any record. For each tail the script prints, after the table:

```
token-usage: added wf-close-tail of CW-33 to docs/specs/token-ledger/CW-33.csv
```

**Command line.** `--mode record` needs `--phase` and `--ticket`, and `--mode total` needs `--ticket` and `--ledger-dir`.
The table of the total keeps its columns; the output tokens are summed from the `main` and `subagent` rows.
Without `--ledger-dir`, a record prints the whole session, with no upper limit (also subagent responses after the
last main response), and writes nothing. A missing `--phase`, `--ticket` or `--ledger-dir` that a mode needs is a
usage error, exit code 2 (a missing `--phase` was exit code 0 before).

**Old context files.** `close-check.py --cleanup` leaves a `<TICKET>-context.json` of an earlier version where it is and
names it as `unknown:`, like any other unlisted file.

**Skills.** The commit of the ledger takes every path that the record printed. `/wf-close` shows the total with the remark that the
next record adds its last steps, and no longer compares the table with the ledger. The byte limits in `test_plugin.py` stay.

## Chunks
- **Impact:** `--context`: `wf-discover/SKILL.md`, `implementer-model.md`, `test_plugin.py` (chunk 3). `--cleanup` of the
  token script: `close-check.py` (chunk 1), `small-ticket.md` (chunk 3). `_context_dirs`, `_cleanup`: `close-check.py`
  (chunk 1). `ALL_PHASES_TOTAL`: `close-check.py` keeps leaving it out for old ledgers; `wf-close/SKILL.md`,
  `configuration.md` (chunk 3). `token-session-*.json`, context JSON: `configuration.md` (chunk 3). "Parallel branches never edit the same
  ledger" is no longer true: docstring of the script (chunk 2), `wf-design/SKILL.md`, `configuration.md` (chunk 3). Mentions in
  `ROADMAP.md`, `docs/discovery/` and archived specs stay: they are history.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/close-check.py` | `is_own()` takes the ledger folder; remove `run_token_cleanup`, `run_token_cleanup_without`, `delete_contexts` and the exception for context files in `delete_files()` | AC9 |
| 1 | `phiwer/scripts/tests/test_close_check.py` | new tests; may change existing tests: those of context files go, and `test_ac2_drift` no longer lists `CW-6.csv` | AC9 |
| 2 | `phiwer/scripts/record-token-usage.py` | the two columns, boundary, one read per file, tails, total from the CSV; remove the context and session files, `--context`, `--cleanup`; docstring | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8 |
| 2 | `phiwer/scripts/tests/test_record_token_usage.py` | new tests; may change existing tests: those of context files, `--cleanup` and the total row; the helper `respond()` writes timestamps | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8 |
| 3 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-design/references/small-ticket.md`, `phiwer/skills/wf-build/SKILL.md`, `phiwer/skills/wf-close/SKILL.md`, `phiwer/skills/wf-discover/SKILL.md` | commit the printed ledgers, `--no-tails` in `wf-discover`; drop `--context`, `--cleanup` and the text on the total row | AC10 |
| 3 | `phiwer/scripts/tests/test_plugin.py` | new test; may change existing tests: those that expect `--context`, `--cleanup` or the total row, and `test_the_close_names_a_phase_that_the_total_lacks` goes | AC10 |
| 3 | `docs/guide/configuration.md`, `docs/guide/upgrading.md`, `docs/experiments/implementer-model.md` | how the ledger counts, tails; which old files to delete by hand (`token-session-*.json` and `*context.json` in `.claude/workflow/` and `.git/phiwer-workflow/`); finish or `/clear` open sessions before the update, or they count twice; how to solve a conflict in a ledger; the command without `--context` | AC8, AC10 |
| 3 | `phiwer/.claude-plugin/plugin.json` | the next minor version after the one on `main` | AC10 |

Chunk notes: chunk 2 needs chunk 1, since `close-check.py` calls what chunk 2 removes. Chunk 3 needs chunk 2.

### Chunk progress
- [x] Chunk 1: close-check without context files
- [x] Chunk 2: the script counts from the ledger
- [x] Chunk 3: skills, guide and version
- Build review: CLEAN after 1 pass(es) on 91b9180..3de9320; `python3 .github/run-tests.py` (506 tests), `python3 phiwer/scripts/check-docs.py --spec-dir docs/specs` green; main: merged 3de9320; guardrails: PASS

## As-built

- Deviation: test_rows_from_before_have_no_version cuts three columns instead of one to make an old ledger, because session and counted_until now come after plugin_version; its assertions are the same
- Deviation: _breakdown keeps its name and the outcome as second value, because OutcomeTests calls it and may not change
- Not seen failing: BranchTests.test_a_repository_without_a_commit_or_a_ledger_folder: the old script did this too, the test keeps it
- Not seen failing: SharedSessionTests.test_a_total_without_a_ledger_says_so: the old script did this too, the test keeps it
- Deviation: wf-build says "also for a second recording" without "in one session", to stay under the byte limit of test_plugin.py
- Deviation: test_the_tokens_are_recorded_before_the_commit_and_leave_no_context_file is now called test_the_tokens_are_recorded_before_the_commit, and test_no_skill_passes_the_context_file_for_a_ticket is now test_no_text_has_a_context_file_or_a_total_row, which also covers wf-discover
- The release is 7.15.0. Chunk 3's commit says 7.13.0, but `main` released 7.13.0 and 7.14.0 while the ticket was built.
- What the implementers found unsaid is now under Interfaces and details: which of two rows with the same `counted_until`
  is the last, a verdict in a later line of a counted response, a missing argument (exit code 2), and how far a record
  without `--ledger-dir` counts. A conflict between two branches that added the same tail is covered by "a row that stands
  in both stays once". The diagrams are unchanged.

### Retrospective
- **Gaps:** no chunk stopped and the review was clean in one pass. The doc left four behaviours at the edges of the script
  unsaid (see above); the implementer of chunk 2 filled them in and reported each.
- **Went well:** three chunks, each checked and committed by its implementer. The new reader was compared with the old one
  on the 816 transcripts of this machine, with the same totals, models and outcomes.
- **To change:** the byte limit of `test_plugin.py` made chunk 3 shorten a phrase of `/wf-build` that said more.
