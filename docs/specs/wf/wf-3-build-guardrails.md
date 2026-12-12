---
title: Deterministic guardrails in the build loop
ticket: WF-3
status: draft        # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: large          # medium | large. Proposed, not yet confirmed by the user (see Open questions).
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-12
---

# Deterministic guardrails in the build loop

> Drafted outside `/wf-design`, in a claude.ai chat with the user on 2026-12-11 and 2026-12-12,
> from the repo at commit `f596bf1`. No gate has been argued in a design session yet: the Plan
> below is a first proposal to argue, the ticket ID and tier are assumed, and every item under
> Open questions is undecided. `/wf-design WF-3` resumes from this file.

## Gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria
- [ ] 6. Goldfish clean (large: critic clean too)

## Problem
Everything that judges an implementer's work in `/wf-build` today is a language model: the
orchestrating session reads the diff, and the code-reviewer checks rules that exist only as
prose in `CLAUDE.md` and `.claude/rules/`. Those judgments are probabilistic, so the same
violation can pass one run and fail the next, and "change only the files listed for your
chunk" is a sentence in a prompt, not a check. The maintainer wants the project's architecture
rules (today written as ADRs that "a human has to know") enforced deterministically: a chunk
that breaks one may be retried a bounded number of times, but must never be committed. The
plugin has no place to declare such checks, no step that runs them, no bound on retries after
a failed check, and no way to see which prose rules have an executable check behind them.
(Wording from the chat, not yet agreed in a design session.)

## Context
The plugin lives in `phiwer/` (manifest `phiwer/.claude-plugin/plugin.json`, version 2.12.1).
Skills are Markdown prompts; the only executable code is two stdlib-only Python scripts in
`phiwer/scripts/`. The plugin ships no hooks and no tests.

- `/wf-build` (`phiwer/skills/wf-build/SKILL.md`): Step 1 (line 55) is the chunk loop. It
  dispatches one fresh `phiwer:implementer` per chunk with a two-line brief, `Doc:` and
  `Chunk:` (line 59), then the orchestrating session reviews the report and `git diff` by
  reading them (line 71) and commits on `DONE` (line 74). `STOPPED` and `BLOCKED` go to the
  user (lines 80, 88). Chunks may be dispatched in parallel when the doc says they are
  independent. Step 2 (line 100) is the capped LLM rule-compliance review; its item 6
  (line 117) runs "the project's full test and static-analysis commands (see CLAUDE.md)" once,
  after all chunks are committed, and item 7 records a `Build review:` line in the doc
  (line 123).
- The implementer (`phiwer/agents/implementer.md`) is told to change only the files listed for
  its chunk (line 24), to write the chunk's tests in the same chunk (line 27), not to commit
  (line 31) and to log small deviations in the doc's As-built section (line 36). So after a
  dispatch the chunk's whole change is in the working tree, uncommitted, and includes test
  files and possibly the spec itself.
- The code-reviewer (`phiwer/agents/code-reviewer.md`) builds its rubric from `CLAUDE.md`,
  `.claude/rules/*.md` and agent files (line 17) and judges the diff against it (line 29).
- `/wf-close` Step 4 (`phiwer/skills/wf-close/SKILL.md:81`) updates project rules with the
  user and runs `phiwer/scripts/check-rule-citations.py` (line 89), which reports rules whose
  origin ticket is never cited again. It reads ticket tags written in parentheses, for example
  `(TRA-1475)`, and excludes an `ORD-NN` rule-numbering prefix by default.
- `/wf-init` Step 4 (`phiwer/skills/wf-init/SKILL.md:248`) asks the setup questions and writes
  `.claude/workflow/project-config.json` (line 356). Step 5 (line 418) writes permissions,
  Step 7 (line 496) prints the summary. In `upgradeOnly` mode the Jira question runs only when
  the `jira` block is absent (line 331).
- `.claude/workflow/` is machine-local and gitignored by the plugin's own advice
  (`README.md:64`): `project-config.json` is regenerated per checkout and is not shared.
- Planning gate 5 (`phiwer/skills/wf-design/references/gates.md:41`) requires the
  Implementation table to list every file created or changed. The templates
  (`phiwer/skills/wf-design/references/templates/default.md:58`, `frontend.md:137`,
  `ddd-hexagonal.md:121`) give the table as `| Chunk | File | Change | Why |` with the path in
  backticks.
- `docs/experiments/implementer-model.md` holds the only outcome data: 20 implementer
  dispatches, all `DONE` (line 24); 8 review passes, all `CLEAN` (line 25); the orchestrating
  session cost about $7 per build session against about $0.53 for the implementers (line 35).
  Nothing deterministic was checking in that sample.
- Round caps exist "because uncapped review loops were the largest avoidable cost in this
  plugin's history" (`phiwer/skills/wf-design/references/tiers.md:42`).

Direction this ticket belongs to: the maintainer is moving the plugin from an interactive,
prompt-driven workflow toward a "software factory", where planning stays interactive and the
build runs headless against deterministic checks. This ticket is the first slice. The later
slices are listed under Out of scope.

Discovery this comes from: `docs/discovery/software-factory/2026-12-12-discovery.md`

Earlier specs this builds on, with what each still says that matters here:
- `WF-1` (`docs/specs/wf/wf-1-jira-integration.md`): the pattern for an optional feature.
  Absent config means every skill behaves exactly as before; shared rules live in one file
  under `phiwer/references/`. Still holds, and this design copies it.
- `WF-2` (`docs/specs/wf/wf-2-discovery.md`): unrelated in behaviour. Its Implementation table
  (line 419) has a File cell that abbreviates paths (`.../default.md`, `frontend.md`,
  `ddd-hexagonal.md`), which matters for the scope check below.

## Assumptions
- After an implementer dispatch the chunk's change is uncommitted in the working tree, so
  `git status --porcelain` against `HEAD` yields exactly the chunk's files: verified in
  `phiwer/agents/implementer.md:31` (the agent is told not to commit; a prompt, not a
  guarantee, so the script must also cope with an unexpected commit, see Open questions).
- Existing specs do not always give one full path per file in the File cell: verified in
  `docs/specs/wf/wf-2-discovery.md:419`. A deterministic scope check therefore needs a stricter
  rule for that cell.
- `project-config.json` is not shared between checkouts: verified in `README.md:64`. Guardrail
  config must therefore live elsewhere.
- Guardrail failures will be rare at first, so bounded retries add little cost: unverified.
  The baseline has zero failures, but it also had no deterministic checks. Accepted risk; the
  cap bounds the cost.
- Check commands such as `./gradlew …` need a POSIX shell. On Windows, Python's
  `subprocess` with `shell=True` uses `cmd.exe`, not the Git Bash that Claude Code runs
  commands in: unverified on the maintainer's Windows machine. See Open questions.
- `python3` resolves on every machine that runs the skills: unverified, but the two existing
  scripts are already invoked that way, so this ticket adds no new dependency.
- Claude Code hooks are not a safe place for the authoritative check: Anthropic's headless-mode
  documentation (read 2026-12-11) says `--bare` skips hooks and is to become the default for
  `claude -p`. Relevant only to the Alternatives; not verified in this repo.

## Plan

### Language
- **Guardrail**: a deterministic check with a pass or fail result, run by a script. The word
  "gate" stays reserved for the six planning gates in `gates.md`.
- **Check**: one configured shell command (compile, architecture tests, unit tests). Passes on
  exit code 0.
- **Protected path**: a file the implementer may never change (the guardrail config, rule
  files, architecture tests, build and linter config).
- **Shrink-only path**: a file from which lines may be removed but to which none may be added
  (a baseline of tolerated legacy violations, such as ArchUnit's freeze store).
- **Scope check**: the changed files must be a subset of the files the doc lists for the chunk.
- **Attempt**: one implementer dispatch for a chunk followed by one guardrail run.
- **Parked**: a chunk whose last allowed attempt failed. It is not committed and waits for the
  user.

### What becomes deterministic, and what does not yet
After this ticket the verdict on a chunk is deterministic: the same working tree always gets
the same pass or fail. What stays prompt-driven is the invocation: the orchestrating session,
a language model, is instructed to run the script before every commit, and could skip it.
Closing that gap needs a process that owns the commit, which is the headless runner in the
follow-up ticket. Until then the project's CI, running the same check commands, is the
authority for merged code. This limit must be stated in the README, not hidden.

### 1. A committed config file: `.claude/guardrails.json`
Committed, shared with the team, and itself always protected. No file means no guardrails and
every skill behaves exactly as before this ticket.

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [
    {"id": "compile", "run": "./gradlew -q compileJava compileTestJava", "timeoutSec": 300},
    {"id": "architecture", "run": "./gradlew -q :architecture-tests:test", "timeoutSec": 600,
     "rules": ["ADR-012", "ADR-014"]},
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200}
  ],
  "protectedPaths": ["CLAUDE.md", ".claude/rules/**", "architecture-tests/**", "build.gradle.kts"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"]
}
```

- `checks` run in the listed order, cheapest first, from the repo (or worktree) root. The first
  failing check ends the run.
- `rules` is optional: the ids of the project rules this check enforces (see part 4).
- Path patterns use gitignore-style globs on `/`-separated repo-relative paths: `*` does not
  cross a `/`, `**` does. A path matching `shrinkOnlyPaths` is exempt from `protectedPaths`.
  `.claude/guardrails.json` is protected whether listed or not. `.claude/workflow/**` is always
  ignored.
- `maxAttempts` counts attempts per chunk, the first dispatch included. Default 3.

### 2. One script: `phiwer/scripts/run-guardrails.py`
Stdlib only, like the existing scripts. It never edits, reverts or stages anything.

```
python3 run-guardrails.py --config .claude/guardrails.json --doc <doc> --chunk <n[,n]> \
    --attempt <k> --report <path>
python3 run-guardrails.py --config .claude/guardrails.json --all --report <path>
```

Chunk mode, in this fixed order:
1. Changed files = tracked changes against `HEAD` plus untracked, non-ignored files
   (`git status --porcelain=v1 -z --untracked-files=all`). Renames and deletions count.
2. Protected paths: any changed file matching `protectedPaths` is a failure.
3. Shrink-only paths: any added line in a changed file matching `shrinkOnlyPaths` is a failure
   (`git diff --numstat`; a new file there is all added lines).
4. Scope: every changed file must be listed in the doc's Implementation table for the given
   chunk or chunks, or be the doc itself. The File cell is parsed as: every backticked token
   is one repo-relative path, `*` allowed. A cell with no backticked token, or a token that is
   not a repo-relative path, is a usage error (exit 2), so the doc gets fixed instead of the
   check guessing.
5. If steps 2–4 found nothing, run the checks. Steps 2–4 report all their findings together;
   checks stop at the first failure.

`--all` mode runs only the checks, for the end of the build.

Exit codes: `0` pass, `1` a guardrail failed, `2` the script could not run (missing or invalid
config, not a git repository, unparseable table, a check command that cannot be started: shell
exit 126 or 127, or a timeout of the script's own git calls). A check that exceeds its
`timeoutSec` is a failure (exit 1).

The report is JSON at `--report`, and a summary of at most 30 lines goes to stdout so the
orchestrating context stays small:

```json
{"version": 1, "mode": "chunk", "doc": "docs/specs/…", "chunks": [2], "attempt": 1,
 "result": "fail",
 "changedFiles": ["…"],
 "failures": [
   {"kind": "protected", "path": ".claude/rules/architecture-rules.md"},
   {"kind": "shrink-only", "path": "architecture-tests/archunit_store/x.txt", "addedLines": 3},
   {"kind": "scope", "path": "src/main/java/…/Foo.java"},
   {"kind": "check", "id": "architecture", "exit": 1, "outputTail": "…"}],
 "checksRun": [{"id": "compile", "exit": 0, "seconds": 12.3}]}
```

`outputTail` is the last 150 lines of the check's combined stdout and stderr, cut to 12 000
characters. Apart from `seconds`, the report for a given working tree and config is always the
same.

### 3. `/wf-build` runs it before every commit
Only when `.claude/guardrails.json` exists (checked in Step 0, in the worktree when there is
one). The shared rules live in a new `phiwer/references/guardrails.md`, read once, as with
`jira.md`.

Per chunk, after the implementer reports `DONE` and before the orchestrating session's own
review:

```
implementer DONE ──> run-guardrails (attempt k)
                        │ exit 0 ──> review, commit, tick (as today)
                        │ exit 1, k < maxAttempts ──> new implementer, brief adds
                        │                             "Guardrails: <report path>", k+1
                        │ exit 1, k = maxAttempts ──> PARKED: no commit, escalate to the user
                        │ exit 2 ──> BLOCKED (as today's BLOCKED outcome)
implementer STOPPED / BLOCKED ──> as today, never retried automatically
```

- The report path is `.claude/workflow/{TICKET}-guardrails-chunk-{n}.json` (machine-local).
- A retry keeps the working tree: the new implementer fixes forward from the report. The brief
  gains exactly one line, `Guardrails: <report path>`; nothing else is passed.
- A guardrail pass is valid only for the tree it ran on. If the orchestrating session changes
  any non-doc file after a pass (a small fix after its review), it runs the script again before
  committing. The same holds for review-fix dispatches in Step 2.
- Parked: the session posts the existing `escalation-{n}-{k}` Jira comment if Jira is active,
  shows the user the report summary, and stops work on that chunk. The user decides: fix by
  hand, change the doc, or change the guardrail (a protected path, so a human edit).
- When guardrails are configured, chunks dispatched in parallel are checked together:
  `--chunk 2,3` with the union of their rows, after both implementers report.
- Step 2 item 6 runs `run-guardrails.py --all` instead of "the commands in CLAUDE.md", and the
  `Build review:` line records `guardrails: PASS` or the failing check, plus the attempts used
  per chunk.

The implementer agent learns the third brief line: read the report first, fix only what it
names, revert its own edits to protected paths, and never change a check, a baseline or the
config to get a pass. If the guardrail itself looks wrong, that is `STOPPED`.

### 4. Rule coverage: which prose rules have a check behind them
A rule in `CLAUDE.md` or `.claude/rules/*.md` that is meant to be enforced gets an id in square
brackets at the start of its list item, for example `- [ADR-012] Aggregates reference other
aggregates by id only.` Ticket tags stay in parentheses, so the two never collide. A check in
`guardrails.json` names the ids it enforces in `rules`.

A new `phiwer/scripts/check-rule-coverage.py` joins the two and prints a table: rule id, rule
text, enforcing check or `prose only`. It exits 1 when the config names an id that no rule file
defines (a stale mapping), otherwise 0. `/wf-close` Step 4 runs it next to the citation check
and shows the prose-only rules as candidates to convert. The code-reviewer is told that rules
enforced by a check are already decided and that its judgment is needed on the prose-only ones.

### 5. Setup and docs
`/wf-init` gains one question, "Guardrails?", in full setup only. On yes it writes a
`.claude/guardrails.json` skeleton: `maxAttempts: 3`, the test and static-analysis commands it
can read from `CLAUDE.md` or the detected build tool as `checks` (shown to the user for
confirmation), and `CLAUDE.md` and `.claude/rules/**` as `protectedPaths`. The README documents
the file, the retry and park behaviour, the limit stated above, and that CI should run the same
commands and protect the same paths (for example with CODEOWNERS).

Planning gate 5 and the three templates gain one sentence: each File cell holds full
repo-relative paths in backticks, test files included.

## Alternatives

### A `guardrails` block in `project-config.json`
The natural place by the Jira precedent. Lost because that file is machine-local and gitignored
(`README.md:64`): colleagues and CI would not share the rules, and an agent's edit to it would
not show in any diff.

### Strengthen the code-reviewer instead
Add the architecture rules to its rubric with stricter wording. Lost because it stays a
language model judging: the ticket exists to remove probability from these rules.

### Claude Code hooks as the enforcement point
A `PreToolUse` hook that denies edits to protected paths and a `PostToolUse` hook that compiles
after each edit. Gives the fastest feedback, but hooks do not run in bare headless mode, a
shell command can bypass an edit hook, and compiling on every edit is slow. Not chosen as the
authority. May return later as fast feedback on top of the script.

### Write-lock `tests/**` and `docs/specs/**` wholesale
Simple to state. Lost because the implementer must write the chunk's tests and log deviations
in the doc (`phiwer/agents/implementer.md:27`, `:36`). A per-chunk allowlist from the doc keeps
both contracts.

### The script silently reverts forbidden edits
Lost: it hides the signal. A protected-path edit means the implementer tried to change a rule
to get through, which the next attempt and the user should see.

### Retry until green
Lost to the lesson in `tiers.md:42`: uncapped loops were this plugin's largest avoidable cost.

### Retry automatically on `STOPPED`
Lost: `STOPPED` means the doc is wrong or incomplete. Retrying teaches the implementer to work
around the plan. Only a failed guardrail is retried.

### Reset the working tree before each retry
Gives every attempt a clean start. Not chosen for the first version because fixing forward is
cheaper when the failure is small. Revisit if retries thrash (see Open questions).

### Run guardrails once, at the end of the build
Cheapest. Lost because the chunk commits would already contain the violations, and feedback
would arrive after later chunks were built on them.

### Disable ArchUnit's baseline updates instead of a shrink-only path
ArchUnit can be told not to update its freeze store. Lost because it then also throws when a
tolerated violation is fixed (seen in a public Apache Flink issue, FLINK-33655, found by web
search on 2026-12-12; not reproduced). Shrink-only is tool-independent and allows fixes.

### Build the headless runner first
A script that owns the chunk loop and the commits would make the invocation deterministic too
and removes most of the orchestrating session's cost. Deferred, not rejected: it is a larger
change to how a build runs, and it needs this ticket's script as its gate anyway.

### A pre-commit hook that requires a pass stamp
The script would write a stamp for the tree it passed, and a git hook would refuse commits
without a matching stamp. Makes the invocation deterministic before the runner exists, but adds
a hook to every clone, needs an escape for human commits, and can be bypassed with
`--no-verify`. Left as an open question.

## Out of scope
Follow-up tickets, in the order discussed. None is designed yet.
- Headless build runner: an external script that picks the next chunk, runs one `claude -p`
  per implementer, calls `run-guardrails.py`, commits and ticks progress, with one state file
  outside the worktree.
- Spec-declared architecture delta: the spec lists new ports, modules, module dependencies and
  aggregates in a machine-readable block, and the guardrail run fails on any undeclared one.
- Java starter for architecture rules. Decided in chat for the maintainer's Java projects, to
  be carried into that ticket: mark DDD building blocks with annotations
  (`@AggregateRoot`, `@Entity`, `@ValueObject`, for example from jMolecules); one aggregate and
  one root per package; a completeness rule that every class in a domain package carries
  exactly one marker; value objects are records, checked for deep immutability at compile time;
  aggregate roots return only immutable types; legacy violations go in a shrink-only baseline.
  Each ADR becomes a test named after it, with a deliberately violating fixture that proves the
  test fails.
- A structural validator for the planning gates, scripts for the mechanical parts of
  `/wf-close` and Jira, and Claude Code hooks for per-edit feedback.
- Recording guardrail outcomes in the token ledger.

## Implementation
Paths are relative to the repo root. The repo has no tests today; chunks 1 and 2 add the first
ones, run with `python3 -m unittest discover -s phiwer/scripts/tests`.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/references/guardrails.md` | New. Shared reference in the style of `phiwer/references/jira.md`: when guardrails are active (the config file exists), the config schema and glob semantics from Plan part 1, the script's modes, fixed order, exit codes and report format from part 2, the attempt, retry and park policy from part 3, the rule-id convention from part 4, and the stated limit that invocation is prompt-driven until a runner exists. | One source for `/wf-init`, `/wf-build` and `/wf-close`. |
| 1 | `phiwer/scripts/run-guardrails.py` | New, stdlib only. Implements Plan part 2 exactly: argument parsing for chunk and `--all` mode, config loading and validation, changed-file detection, protected, shrink-only and scope checks, Implementation-table parsing, sequential check execution with timeouts, JSON report, stdout summary of at most 30 lines, exit codes 0, 1 and 2. | The deterministic verdict. |
| 1 | `phiwer/scripts/tests/test_run_guardrails.py` | New, `unittest`, each test in a temporary git repository: the cases listed under Verification for chunk 1. | A deterministic tool needs its own proof. |
| 2 | `phiwer/scripts/check-rule-coverage.py` | New, stdlib only. Arguments `--rules <files or globs…>` and `--config <guardrails.json>`. Finds `[ID]` at the start of list items (`ID` = `[A-Z][A-Z0-9]*-\d+`), joins with each check's `rules`, prints the Markdown table from Plan part 4, exits 1 on an id in the config that no rule file defines, else 0. Missing config: prints every rule as `prose only`, exits 0. | Shows the backlog of unenforced rules. |
| 2 | `phiwer/scripts/tests/test_check_rule_coverage.py` | New, `unittest`: the cases listed under Verification for chunk 2. | As above. |
| 2 | `phiwer/skills/wf-close/SKILL.md` | Step 4: after the citation check block, add a block that runs `check-rule-coverage.py` when `.claude/guardrails.json` exists (same `{SKILL_DIR}/../../scripts/` lookup and best-effort wording as the block above it), shows prose-only rules as candidates to convert, and treats exit 1 as something to fix with the user before committing rule changes. | Keeps the mapping honest at the point where rules change. |
| 2 | `phiwer/agents/code-reviewer.md` | In "Build the rule rubric first": if `.claude/guardrails.json` exists, read it; rules whose id appears in a check's `rules` are enforced by that check and are not re-judged, unless the change touches the check itself. | Focuses the reviewer on what only judgment can cover. |
| 3 | `phiwer/skills/wf-build/SKILL.md` | Step 0: add an item that detects `.claude/guardrails.json` and, when present, reads `{SKILL_DIR}/../../references/guardrails.md` once. Step 1: insert the guardrail run between the implementer's `DONE` and the review, with the retry, park and `BLOCKED` branches, the one-line brief addition, the re-run rule after any non-doc edit and the parallel-chunk rule, all from Plan part 3. Step 2: item 3 re-runs chunk mode after a fix dispatch; item 6 runs `--all` when guardrails are configured; item 7's line gains the guardrail result and attempts per chunk. No behaviour change when the config file is absent. | The loop that uses the verdict. |
| 3 | `phiwer/agents/implementer.md` | Description and "Before you start": an optional third brief line `Guardrails: <report path>`. New short section "When a guardrail report is given" with the four rules at the end of Plan part 3. | The implementer must know what a retry is. |
| 3 | `phiwer/skills/wf-design/references/gates.md` | Gate 5 pass test: add that each File cell holds full repo-relative paths in backticks, test files included. | Makes the scope check possible. |
| 3 | `phiwer/skills/wf-design/references/templates/default.md` | Implementation section: add the same sentence under the first paragraph. | Same. |
| 3 | `phiwer/skills/wf-design/references/templates/frontend.md` | Same sentence. | Same. |
| 3 | `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md` | Same sentence. | Same. |
| 4 | `phiwer/skills/wf-init/SKILL.md` | Step 4: a "Guardrails?" AskUserQuestion after the worktree question, full setup only; on yes, write the skeleton from Plan part 5 after showing the proposed checks; never overwrite an existing file. Step 7 summary: one line saying whether guardrails are configured. | Setup. |
| 4 | `README.md` | New "### Guardrails" section after "### Config": purpose, the config file with the example, retry and park behaviour, the rule-id convention and coverage report, the stated limit, and the CI advice. Flow table: note the guardrail run in the `/wf-build` row. | Users learn it exists and what it does not guarantee. |
| 4 | `phiwer/.claude-plugin/plugin.json` | `version` → `2.13.0`. | Release. |

Chunk notes: 2 and 3 each depend on 1 (config schema and reference file). 2 and 3 touch
different files and can run in parallel. 4 depends on 1–3.

### Chunk progress
Ticked by /wf-build after each chunk is reviewed and committed; this is how a new session
knows where to resume.
- [ ] Chunk 1: guardrails reference, run-guardrails script and its tests
- [ ] Chunk 2: rule coverage script, wf-close and code-reviewer integration
- [ ] Chunk 3: wf-build loop, implementer brief, File-cell rule in gate 5 and templates
- [ ] Chunk 4: wf-init question, README and version bump

## Verification
- Chunk 1, as unit tests in temporary git repositories:
  1. Clean pass: listed files changed, all checks exit 0 → exit 0, `result: pass`.
  2. A failing check → exit 1; the report names the check id and holds the output tail; later
     checks did not run.
  3. A changed protected file → exit 1, `kind: protected`; no check ran.
  4. `.claude/guardrails.json` changed while not listed in `protectedPaths` → exit 1.
  5. Shrink-only file: a removed line passes; an added line fails; a new file fails.
  6. A changed file not listed for the chunk → exit 1, `kind: scope`. The doc itself changed →
     pass. An untracked new file that is listed → pass. A deleted listed file → pass.
  7. `--chunk 2,3` accepts the union of both chunks' rows.
  8. A File cell without a backticked path → exit 2. Missing config → exit 2. A check command
     that does not exist → exit 2.
  9. A check that exceeds `timeoutSec` → exit 1.
  10. Glob semantics: `*` does not cross `/`, `**` does; Windows-style separators in git output
      are normalised.
  11. Two runs on the same tree produce identical reports apart from `seconds`.
  12. `--all` runs the checks and ignores protected, shrink-only and scope.
- Chunk 2, as unit tests: a rule with an id named by a check shows that check; a rule with an
  id named by none shows `prose only`; a config id no rule defines → exit 1; a parenthesised
  ticket tag is not read as a rule id; no config → all `prose only`, exit 0.
  `grep -n "check-rule-coverage" phiwer/skills/wf-close/SKILL.md` and
  `grep -n "guardrails.json" phiwer/agents/code-reviewer.md` both hit.
- Chunk 3: `grep -n "run-guardrails" phiwer/skills/wf-build/SKILL.md` hits in Steps 1 and 2;
  `grep -n "Guardrails:" phiwer/agents/implementer.md phiwer/skills/wf-build/SKILL.md` hits
  both; `grep -c "repo-relative" phiwer/skills/wf-design/references/templates/*.md` is at least
  1 per template; the frontmatter of the changed skill and agent still parses as YAML.
- Chunk 4: `python3 -m json.tool phiwer/.claude-plugin/plugin.json` succeeds and shows 2.13.0;
  `grep -n "guardrails" README.md phiwer/skills/wf-init/SKILL.md` hits both.
- End to end (after chunk 4, manual, fresh sessions with the plugin loaded from the working
  tree, in a scratch repo with one trivial check and one protected file): a normal chunk
  passes and is committed; a chunk whose doc makes the check fail is retried and parked after
  `maxAttempts` with no commit made; a chunk that edits the protected file fails with
  `kind: protected`; with `.claude/guardrails.json` removed, `/wf-build` behaves exactly as
  version 2.12.1.
- Must not change: `/wf-design`, `/wf-build` and `/wf-close` for projects without
  `.claude/guardrails.json`; existing `project-config.json` files; the two existing scripts;
  the token ledger format.

## Open questions
- Is this the right first slice? The alternative is the headless runner first. This draft puts
  guardrails first because the maintainer named architecture control as the priority.
- Ticket ID `WF-3` and tier `large` are assumed. Large because it changes the contract of the
  build loop for every project that opts in; medium is arguable because it is opt-in.
- `maxAttempts` default 3, and fix-forward rather than a clean tree per retry: both are guesses
  until there is failure data.
- Should a pre-commit pass stamp close the invocation gap before the runner exists?
- How are rule ids written in the maintainer's own projects' rule files today (the `ORD-NN`
  convention the citation script excludes)? The `[ID]` pattern must match them or they need a
  one-off edit.
- Which shell runs check commands on Windows: call `bash -c` when `bash` is on `PATH` and fall
  back to the platform shell, or add a `shell` key to the config?
- If an implementer commits despite its instructions, chunk mode sees an empty diff and passes
  vacuously. Should chunk mode take a `--base <sha>` recorded before the dispatch and diff
  against that instead of `HEAD`?
- Requiring test files in the Implementation table is stricter than today's practice. Accept,
  or let the scope check allow a configured test-path pattern?
- Should `run-guardrails.py` be copied into the project so CI can call it, or is "CI runs the
  same commands" enough?
- Should guardrail attempts and outcomes go into the token ledger, so the implementer-model
  experiment can count them?

## As-built
Filled in after implementation: deviations from the plan and why, and anything a future
reader would otherwise be misled by.
