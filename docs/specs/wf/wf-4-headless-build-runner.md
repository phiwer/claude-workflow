---
type: Spec
title: Headless build runner
ticket: WF-4
status: built        # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: large          # medium | large. Confirmed by the user 2026-12-14.
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-20
---

# Headless build runner

> **Built before it was designed.** On 2026-12-20 the user asked for the application directly,
> from a conversation, while this spec was an empty draft. It was then filled in from the code. The
> gates below were not worked through and stay unticked; no goldfish, critic or code-reviewer has
> seen this spec or the code.

## Gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria
- [ ] 6. Goldfish clean (large: critic clean too)

## Problem
Building an approved spec needed a coordinating Claude session
(`/wf-build`) that a developer kept open for the whole build, even when every chunk went
through on the first try. That session is the largest cost of a build: about 7 dollars per
build session, against about half a dollar for the implementers that write the code
(`docs/experiments/implementer-model.md:24-35`). It is also a language model deciding whether to
run the WF-3 guardrails before each commit, so a rule can still be skipped. And the WF-3
retry-and-park loop has never run end to end. Developers need a way to start a build of an
approved spec and walk away, with the guardrails binding on every commit.

## Context

Discovery this comes from: `docs/discovery/software-factory/2026-12-14-discovery.md` (task WF-4,
section 10; process split in section 6; headless facts in section 7; open questions in
section 9). The design input it folds in is
`docs/discovery/software-factory/2026-12-14-design-input.md`. The chunk life cycle is
`docs/discovery/software-factory/2026-12-12-state-chunk.mmd`.

Earlier specs this builds on:
- `WF-3` (`docs/specs/wf/wf-3-build-guardrails.md`): `run-guardrails.py`, the committed
  `.claude/guardrails.json`, and the `/wf-build` retry, park, resume and "who edits the doc"
  rules, summarised in `phiwer/references/guardrails.md`. Still holds; this ticket runs the same
  policy from a script. WF-3's "Build the headless runner first" alternative (deferred, not
  rejected) and its accepted residue (the `/wf-build` loop never ran end to end,
  `wf-3-build-guardrails.md:974-987`) are what this ticket picks up.

### How a build ran before this ticket
- `/wf-build` (`phiwer/skills/wf-build/SKILL.md`) is a Sonnet-model skill session that finds the
  doc, enters the worktree, checks `status: approved`, and loops over chunks: dispatch a fresh
  `phiwer:implementer` subagent with the brief `Doc: <path>` / `Chunk: <n>` (plus
  `Guardrails: <report>` on a retry), run `run-guardrails.py`, review the diff, edit the doc
  (As-built, tick), commit. After the last chunk it dispatches `phiwer:code-reviewer`, fixes
  blockers and majors (capped at 2 passes), runs the tests and writes a `- Build review:` line
  under `### Chunk progress` (`SKILL.md:259-270`), then records token usage.
- With guardrails active (`.claude/guardrails.json` in `HEAD`), the policy is fixed in
  `phiwer/references/guardrails.md` "Build policy": sequential chunks, base recorded before
  every dispatch, attempt numbering, `doc-edited` handling, retry with the `Guardrails:` line,
  park at `maxAttempts` or on `unexpected-commit`, exit 2 handled like BLOCKED, resume rules,
  tick format `- [x] Chunk n: … (attempts: k)`, and the `Build review:` suffix
  `; guardrails: PASS; attempts: 1=1, 2=3`.
- `run-guardrails.py` (stdlib Python) has three modes (chunk, `--all`, `--preflight`), exit
  codes 0 / 1 / 2 and a JSON report; it never edits, stages or commits. It reads the config and
  the Implementation table from a commit, never from the working tree.
  `parse_implementation_table` (`phiwer/scripts/run-guardrails.py:258-304`) is the only spec
  parser in the plugin.
- The implementer (`phiwer/agents/implementer.md`) reports in free text: Status (DONE, STOPPED,
  BLOCKED), files changed, tests, deviations, escalations, doc gaps. It does not commit, and
  with guardrails it never edits the doc.

### What reads a finished build
- `/wf-close` needs the doc `approved` with every chunk ticked and reads the `- Build review:`
  line (`phiwer/skills/wf-close/SKILL.md:24-25`, `:39-44`). If the line says CLEAN and green and
  nothing but the doc changed since `{head-sha}`, it skips its own review and tests. It never
  parses `(attempts: k)`.
- `/wf-close` reads the context file's `docPath`, `worktreePath`, `jira` and, through
  `record-token-usage.py --mode total`, `tokenUsage` (`wf-close/SKILL.md:133-144`). It checks
  that the ledger has a row for each phase (`wf-design*`, `wf-build*`, `wf-close`).
- Commit subjects in the skills are `{TICKET} <imperative sentence>`. `/wf-build` detects drift
  with `git log` on the ticket prefix, so every chunk commit subject starts with the ticket ID.

### Per-ticket state
- `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json`, with an optional copy in the
  worktree (a Claude session inside a worktree cannot write the main root). Keys: `featureId`,
  `docPath`, `specDir`, `tier`, `lastPhase` (written, never read), `worktreePath`,
  `branchName` (informational), `jira`, `tokenUsage`, `tokenUsageTotal`.
- Only `/wf-design` creates a worktree, through Claude Code's `EnterWorktree`, and only when
  `worktreesEnabled`. Nothing in the plugin runs `git worktree add`.
- `/wf-clear-context` deletes only the context files (`phiwer/skills/wf-clear-context/SKILL.md:58`).

### Token ledger
- `phiwer/scripts/record-token-usage.py` reads the session transcript (found by
  `$CLAUDE_CODE_SESSION_ID`) and its subagent transcripts, and appends rows to
  `{specDir}/token-ledger/{TICKET}.csv` (18 columns, `:57-61`): one `phase` row (totals) and
  detail rows `scope=main` per model and effort, `scope=subagent` per agent type, model and
  effort, with `dispatches` and `outcomes` (`DONE:2;STOPPED:1`). Outcomes are recovered from
  transcript text with a regular expression (`:62`). There is no cost column.
- It writes `tokenUsage[phase] = {main, subagents, subagentCount, total}` into the context file
  (`:459-464`). `_ledger_file` (`:318-322`) and `_append_ledger` (`:297-315`) are a reusable
  boundary; the file name has hyphens, so another script imports it with `importlib`.
- Without a session id or transcript it skips silently (`:443-447`), so a script-started build
  would leave no `wf-build` row unless the runner writes one itself.

### Headless Claude Code (checked 2026-12-14 against Claude Code 2.1.346)
- `claude -p --output-format json` returns one JSON object with `session_id`, `is_error`,
  `subtype` (`success` or an error kind), `num_turns`, `total_cost_usd`, `usage`, `modelUsage`
  (per model: input, output, cache read and cache creation tokens, `costUSD`),
  `permission_denials`, `terminal_reason`, `result`, and with `--json-schema` a validated
  `structured_output` object. Seen in a test call on 2026-12-14.
- `claude -p --agent phiwer:goldfish` runs the plugin agent's prompt as the main session's
  prompt (test call on 2026-12-14). `--model` and `--effort` set model and effort.
- `--max-turns` is accepted but not listed in `--help`. `--max-budget-usd`, `--permission-mode`
  (`acceptEdits`, `auto`, `bypassPermissions`, `manual`, `dontAsk`, `plan`),
  `--permission-prompts none` (anything that would prompt is denied), `--allowedTools`,
  `--disallowedTools`, `--strict-mcp-config`, `--plugin-dir`, `--no-session-persistence` exist.
- `--bare` skips `CLAUDE.md` discovery, hooks, plugin sync and the subscription login
  (`ANTHROPIC_API_KEY` only). The implementer needs `CLAUDE.md` and `.claude/rules/`.
- On a subscription plan `claude -p` draws from the plan's usage limits; `total_cost_usd` is
  still reported at list price.

## Assumptions
- Headless Claude Code returns a schema-checked answer, usage and cost: verified in real runs on
  2026-12-20 with Claude Code 2.1.353 and Sonnet.
- `--setting-sources project` still loads the project's `CLAUDE.md`: not checked on its own.
- Another vendor's CLI fits the `command` contract (prompt on stdin, JSON answer): accepted risk,
  only tried with a fake worker.

## Plan
The factory is a Python application in `phiwer/factory/`, standard library only, started from a
terminal: `check`, `build` and `eval`. Code decides every step; an LLM answers only inside one.
The user guide and the formats are in `phiwer/factory/README.md`; this section says why it is
shaped this way.

```
spec (approved) -> preflight -> per chunk: implement* -> guardrails -> commit
                                    ^______ retry ______|
                -> verify -> review* -> report                        * = LLM
```

- **One shape for every step.** A step takes the repo and an input, and returns a verdict (`pass`,
  `fail`, `stopped`, `error`) and an output. LLM, shell and built-in steps share it, so each can be
  run alone by `eval`.
- **The policy is one pure function**, `decide()` in `engine.py`: verdict, `onFail`, attempt and cap
  give next, retry, park, failed or error. It is tested for every combination.
- **Verdicts are computed, not claimed.** An LLM returns facts (a status, a list of findings); the
  step's `verdict` rule turns them into a verdict.
- **The commit is the progress.** A chunk's tick and As-built lines are in the chunk's own commit,
  so a build resumes from the spec alone. There is no separate state file to drift.
- **The steps are data** (`defaults/build.json`, or the project's `.factory/build.json`). The loader
  refuses any workflow that could commit work the guardrails did not just pass.
- **The vendor is in one file**, `workers.py`. The prompt text is the same for every vendor.
- **Policy from WF-3 is kept:** `maxAttempts`, park on an unexpected commit, no retry of a stopped
  worker, the worker's spec edits dropped.

## Alternatives
### A flow file checked by the skills
`.claude/flow.json` with design, build and close, and a script that each skill runs before Claude
sees it. Lost: a Claude session still ran the build loop. The user wants the LLM called by the
application, not the other way round.

### YAML or TOML for the steps
YAML is easier to write, but needs a dependency. Python's standard library reads TOML only from
3.11. JSON matches `guardrails.json` and can be checked with a JSON Schema.

### The Open Knowledge Format for everything
It has no notion of steps or schemas. It is used for the documents only: the spec and the report.

### Separate prompts for the factory
Lost: two copies of the implementer and reviewer prompts would drift. The factory adds its own
brief and answer format to `phiwer/agents/*.md`.

### An LLM as eval grader
Lost: the graders are there to judge an LLM, so they have to give the same answer every time.

## Implementation
One chunk, since it was built in one session.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/factory/**` | New: the application, its schemas, defaults, five eval cases, tests and README | The runner |
| 1 | `phiwer/skills/wf-design/SKILL.md` | The hand-off prints the factory command | Decision of 2026-12-14 |
| 1 | `phiwer/skills/wf-design/references/templates/default.md`, `phiwer/skills/wf-design/references/templates/frontend.md`, `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md` | `type: Spec` in the frontmatter | Open Knowledge Format |
| 1 | `phiwer/skills/wf-close/SKILL.md` | The check for later changes accepts the ledger and the build report | The factory commits both after the review |
| 1 | `phiwer/references/guardrails.md`, `README.md` | Describe the factory; the limit that guardrails can be skipped now applies to `/wf-build` only | Docs |

### Chunk progress
- [x] Chunk 1: Factory application, formats and evals
- Build review: NOT REVIEWED; 31 factory tests and 52 script tests green

## Verification
- `python3 -m unittest discover -s phiwer/factory/tests`: the real engine, git and
  `run-guardrails.py` with a fake LLM. Covers retry, cap, park, resume, stopped, unexpected commit,
  scope, protected files, spec edits, unusable answers, a reviewer that writes, and the ledger.
- Real builds on 2026-12-20, Sonnet in both roles, two chunks, scratch repo: one clean build, and
  one resumed from broken work, where the guardrails failed attempt 1, the worker repaired it from
  the report, and attempt 2 was committed. About $0.20 each. This is the end-to-end run that
  WF-3 skipped, for the factory; the loop inside `/wf-build` has still not run.
- Evals with Sonnet: all five cases pass; the two review cases three times each after the last
  change to the reviewer's input, the other LLM cases once.

## Decisions log
- 2026-12-14, user: tier large.
- 2026-12-14, user: the final reviewer is advisory. Its findings are recorded (Build review line
  and a findings file) and are not fixed by the runner; a person handles them before
  `/wf-close`. Reason: anything a guardrail check enforces (for example ArchUnit) already failed
  the chunk and was never committed, so reviewer findings are by construction judgment calls.
  Published factories (OpenAI harness, Stripe Minions, StrongDM, archfit; sources in the design
  input, "Evidence and sources") likewise never let an AI review decide; recurring findings
  become deterministic checks (the "rule ratchet", deferred to its own discovery).
- 2026-12-14, user: no goldfish after the build; reviewer only.
- 2026-12-14, user: the runner is started as a terminal command; `/wf-design`'s hand-off and the
  README print the exact command line. No skill wraps it.
- 2026-12-14, user: the generic `command` worker ships with a documented contract and is tested
  only with a fake worker; no other vendor's CLI is wired up or verified in this ticket.

- 2026-12-20, user: the software calls the LLM, ideally any vendor's; the LLM never controls the
  software. Design and discovery stay skills for now; the build phase becomes a Python script.
- 2026-12-20, user: every step of the build must be evaluable on its own, with a defined format for
  the steps and for the build's input.
- 2026-12-20, user: commit on main.

## Open questions
- Sandbox: the builder has an unrestricted shell. The guardrails see only the repo.
- This repo has no `.claude/guardrails.json`, so the factory cannot build it yet.
- No second vendor and no Opus run has been tried. Opus is the default worker.
- Jira: the factory posts nothing; `/wf-build` still does.
- When does `/wf-build` go away? Until then the retry policy exists twice, as code and as prose.
- The eval cases are small. They prove that the evals work, not how good a prompt or model is.

## As-built
The Plan was written after the code, so it describes what exists. Differences from what the
discovery and the earlier decisions here expected:

- State is not in one file outside the worktree. Progress is in the spec's ticks; run records are in
  `.factory/runs/` in the worktree, which git ignores.
- The reviewer's findings go into the build report (`docs/builds/<ticket>-build.md`), not into a
  separate findings file.
- The reviewer has no shell. In the first real runs its git commands were denied and it judged
  without the full diff; the runner now writes the diff to a file and names it in the brief.
- The runner stops on a cost limit per call and per run and on a time limit. There is no turn limit.
- The context file's `tokenUsage` is not written, only the ledger, so `/wf-close` has to take the
  build's row in its totals table from there.
- Changed by WF-14 (`docs/specs/wf/wf-14-immutable-spec.md`): the factory builds only approved specs in
  the new format and never edits them. Progress is a line in each chunk's commit message instead of a
  tick, every run leaves its own build report, `report` is no longer a step, and the prompts are in
  `phiwer/factory/prompts/` instead of shared with `/wf-build`.
- Changed by WF-15 (`docs/specs/wf/wf-15-standalone-install.md`): the code moved from `phiwer/factory/` to `factory/` and is installed as a
  package; `python3 <plugin>/factory` works only in a checkout and `build` refuses there.
