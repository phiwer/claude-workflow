---
title: "Software factory: unattended builds behind fixed checks"
slug: software-factory
status: exploring    # exploring | concluded
date: 2026-12-12     # the date of this snapshot
previous:            # file name of the previous snapshot, or empty
---

# Software factory: unattended builds behind fixed checks

> Drafted outside `/wf-discover`, in a claude.ai chat with the maintainer on 2026-12-11 and
> 2026-12-12, from the repo at commit `f596bf1`. No researcher was dispatched and no outsider
> test has run. Statements marked "proposed" came from the assistant and have not been
> confirmed; statements marked "maintainer" are the maintainer's own. `/wf-discover
> software-factory` resumes from this file.

## 1. Summary
Today a developer plans a change together with an AI assistant, approves the plan, and then
stays with the assistant while it builds, reviews and closes the work. The proposal keeps the
planning and the approval with people, and turns everything after approval into a factory
line: the change is built part by part without anyone watching, and every part must pass
fixed, automatic checks before it is kept. A part that fails is retried a small number of
times and then handed back to a person; nothing that breaks a rule is kept. The aim is that
the team's architecture rules are enforced by checks that always give the same answer, that
developers get their time back during builds, and that a build costs less. The work splits
into eight tasks; the first is drafted.

## 2. Problem and opportunity
The people affected are developers who build changes with the workflow, and the engineer who
is responsible for the architecture of the code it produces.

- **Rules depend on judgment.** The team's architecture rules live in decision records and in
  people's heads. During a build they are applied by an AI reviewer reading written rules. Its
  verdict can differ from one run to the next, so a rule can be broken without anyone
  noticing, and over many changes the structure of the code erodes.
- **A developer has to stay present.** Building is the longest stage, and a developer has to
  keep a session open and answer it, even when every part goes through without a problem. In
  the only measured sample, every one of 20 parts did.
- **Supervision is the largest cost.** In that sample the AI session that coordinates a build
  cost about 7 dollars per build session, against about half a dollar for the AI workers that
  wrote the code.
- **Routine steps are done by an AI following prose.** Committing, opening a pull request and
  updating the ticket are mechanical, yet they are carried out by a language model reading
  instructions, which is slower and less predictable than a script.

Why now: the workflow is stable enough to automate, AI coding tools can now run without a
person attached, and the more code the AI writes, the more the rules have to hold without
depending on someone remembering them.

## 3. Actors and systems
- **Developer**: plans the change, approves the plan, and takes over any part the factory
  hands back.
- **Planning assistant**: the AI the developer talks to while planning. Unchanged.
- **The factory**: a plain program with no AI in it. It decides what happens next, starts the
  AI workers, runs the checks and keeps the record.
- **AI workers**: short-lived AI runs that each do one job (write one part, review, draft a
  text) and then end. They start with no memory of earlier runs.
- **Automatic checks**: the compiler, the architecture tests and the ordinary tests. They
  answer pass or fail, always the same way for the same code.
- **Code hosting, build server, issue tracker and package registry**: where the finished
  change, its ticket updates and its packaged build end up.

## 4. Today and proposed
![Building a change, today and proposed](2026-12-12-workflow.svg)
[PNG](2026-12-12-workflow.png) · [source](2026-12-12-workflow.mmd)

For a developer, planning and approving stay as they are. After approval they no longer
supervise the build. They are called back only when a part has failed its checks more times
than allowed, or when the AI worker reports that the plan itself is wrong. The AI reviewer
stays, but only advises on what the automatic checks cannot cover. Closing a ticket becomes
automatic apart from the retrospective, which still needs a person.

## 5. Scope
In scope:
- Automatic checks on every part of a build, with a bounded number of retries.
- Building an approved plan without a person watching, on the developer's own machine first.
- An automatic completeness check of a plan before a person approves it.
- Scripted closing steps: pull request, ticket updates, clean-up.
- A clean rebuild and packaging of the finished change.
- A starting set of architecture rules for Java projects.
- Later: running the factory on a build server.

Out of scope:
- Automating the planning conversation or the approval. People keep both.
- Deploying to production.
- Changing which AI models the workflow uses.
- Supporting AI tools from other vendors (see Open questions).

## 6. How it works
Each step runs in one of three kinds of process. The split is the core of the design: only the
factory runner decides what happens next and only it changes shared state, and it contains no
language model.

| Step | Process | Notes |
|------|---------|-------|
| Discover and design | Interactive Claude session | As today (`/wf-discover`, `/wf-design`). |
| Spec structure check | Script | Deterministic. Fails back to design. |
| Goldfish and critic | Headless Claude, one call each | Fresh context, as today, but started by a script. |
| Approval | Interactive session | Only the user sets `status: approved`. |
| Pick next chunk | Runner script | Reads the spec's Implementation table and Chunk progress. |
| Implement a chunk | Headless Claude | Returns a structured report. Does not commit. |
| Guardrails | Script | Protected paths, scope, then the project's checks. |
| Commit, tick, As-built, ledger | Runner script | Only after a guardrail pass. |
| Retry or park | Runner script | Retry on a failed check, up to the cap. Park otherwise. |
| Final review | Headless Claude | Code-reviewer and goldfish, after the last chunk. Advisory. |
| Verify and package | Script on a clean checkout | Not the build worktree. |
| Draft PR and ticket text | Headless Claude | Text only. |
| Push, PR, ticket, clean-up | Script | No language model. |
| Parked chunk, retrospective, rule changes | Interactive session | A person decides. |

The life of one chunk:

![Life of one chunk in the factory build](2026-12-12-state-chunk.svg)
Grey: exists today · Amber: changed · Green: new
[PNG](2026-12-12-state-chunk.png) · [source](2026-12-12-state-chunk.mmd)

A chunk is committed only from the Checking state, so a chunk that breaks a rule is never
committed, whatever the retry cap is. The cap bounds cost, not correctness. An implementer
that stops because the plan is wrong is never retried automatically.

## 7. What changes in the system
![Plugin parts involved in the software factory](2026-12-12-system-map.svg)
Green: new · Amber: changed · Grey: unchanged · Dashed red: removed. The two arrows that leave
the Building box are the runner calling the close scripts and the guardrail script reading the
project's config.
[PNG](2026-12-12-system-map.png) · [source](2026-12-12-system-map.mmd)

Findings from reading the repo (no researcher was dispatched):

- The chunk loop that the runner takes over is prose in `phiwer/skills/wf-build/SKILL.md:55`.
  The session dispatches the implementer as a subagent with a two-line brief (line 59),
  reviews by reading the diff (line 71), and commits (line 74).
- The implementer reports status in free text (`phiwer/agents/implementer.md`, "Report
  format"). The ledger script recovers outcomes from transcripts with a regular expression
  (`phiwer/scripts/record-token-usage.py:62`) and finds the transcript through
  `$CLAUDE_CODE_SESSION_ID` (line 4). A runner that starts each agent itself gets status, usage
  and cost from each call's own output instead.
- Per-ticket state is a context file that can exist in two places, the main checkout and the
  worktree, because a session inside a worktree cannot write outside it. Every skill carries
  rules for reading both and preferring one (`phiwer/skills/wf-build/SKILL.md:31`,
  `phiwer/skills/wf-clear-context/SKILL.md`). A runner outside the worktree can own one file.
- Jira is reached through MCP tools discovered at setup (`phiwer/references/jira.md:11`,
  `:83`). A script cannot call MCP tools directly: it needs either the Jira REST API with its
  own credentials, or a headless Claude call that is given the MCP server.
- `/wf-close` mixes mechanical steps (verify the recorded review, token totals, commit, Jira
  transition, delete context, remove worktree: Steps 1, 6 and 7) with steps that need a person
  (retrospective and rule changes: Steps 3 and 4) in one prompt
  (`phiwer/skills/wf-close/SKILL.md`).
- Diagram rendering is already checked mechanically: the diagrammer renders with the Mermaid
  CLI and inspects the result (`phiwer/agents/diagrammer.md`). Nothing to add there.
- Cost baseline: `docs/experiments/implementer-model.md:24`, `:25` and `:35`.

Facts about headless Claude Code, from Anthropic's documentation and support pages read on
2026-12-11 (to be re-checked when the runner is designed):

- `claude -p --output-format json` returns the result with a session id, usage and
  `total_cost_usd`. `--json-schema` returns a validated `structured_output` field.
- `--bare` skips the automatic loading of `CLAUDE.md`, hooks, skills, subagents and MCP
  servers, does not use the subscription login, and is announced as the future default for
  `-p`. The implementer depends on `CLAUDE.md` and
  `.claude/rules/`, so the runner must choose the mode explicitly and pass what the agent
  needs.
- `--max-budget-usd` bounds what a call may spend (the maintainer also plans to use
  `--max-turns`; not re-checked). `--permission-mode` and `--allowedTools` decide what runs
  without a prompt.
- On a subscription plan, `claude -p` draws from the plan's normal usage limits (a planned
  separate credit was paused on 2026-06-15; support page dated 2026-10-30).

## 8. Decisions and alternatives
Decisions:
- **"Hard" means deterministic** (maintainer). A rule counts as enforced only when a compiler,
  test or script decides it. AI reviewers advise.
- **Retries are expected, survival is not** (maintainer). A failing chunk may be retried up to
  a cap; it must not be kept after that.
- **Planning and approval stay with people** (maintainer).
- **Local first, build server later** (maintainer).
- **The runner is a script, not an AI session** (maintainer's plan, argued for by the
  assistant from the cost baseline).
- **Guardrails before the runner** (proposed). The maintainer named architecture control as
  the priority, and the runner needs the guardrail script as its gate.
- **Only a failed check is retried; a stopped implementer is parked** (proposed).
- **Per-chunk file allowlist from the spec instead of locking test and spec folders**
  (proposed). The implementer has to write tests and log deviations in the spec.

Alternatives that lost:
- **One long headless session running `/wf-build`.** The smallest change, but it keeps the
  coordinating session, which is the largest cost, and leaves the decision to run the checks
  with a language model.
- **Stronger wording in the reviewer's rules.** Still a judgment.
- **Claude Code hooks as the enforcement point.** Fast feedback, but hooks do not run in bare
  headless mode and a shell command can go around an edit hook. Possible later as feedback on
  top of the checks.
- **Retry until green.** Uncapped loops were the plugin's largest avoidable cost
  (`phiwer/skills/wf-design/references/tiers.md:42`).
- **A script that replaces `/wf-init`.** Setup runs once per project and is mostly questions to
  the user. Not worth a task now.

## 9. Open questions
- Is guardrails-first the right order, or should the runner come first for the cost saving?
- How does the runner start a plugin agent as the main headless session, and with which flags,
  so that it gets `CLAUDE.md` and the rules but nothing it should not have?
- Authentication for unattended runs: the maintainer's subscription locally; for a team build
  server, an API key or the subscription token? Which build server?
- Jira from a script: REST API with a token, or a headless call with the MCP server?
- Where does the runner's state file live, and does `/wf-clear-context` go away or become a
  thin command over it?
- Does `/wf-build` stay as the interactive way to finish a parked chunk, or does the runner get
  a resume command?
- Should the runner call other vendors' tools through a generic "worker command"? The
  maintainer mentioned Google's CLI for interactive use.
- How should DDD building blocks be marked in the maintainer's Java projects? Proposed:
  annotations plus one aggregate per package. Not decided.
- Is "verify and package" a plugin task at all, or does it belong to each project's own build
  pipeline, with the plugin only handing over a branch?
- Python or shell for the runner? The existing scripts are Python, and the maintainer works on
  Windows.

## 10. Proposed tasks
Each description can be passed to `/wf-design` as is. IDs are not confirmed; `WF-3` is assumed
because a draft spec with that ID exists.

![Software factory, proposed tasks](2026-12-12-task-plan.svg)
[PNG](2026-12-12-task-plan.png) · [source](2026-12-12-task-plan.mmd)

| ID | Title | Description | Depends on | Suggested tier | Diagrams |
|----|-------|-------------|------------|----------------|----------|
| WF-3 | Build guardrails | A committed `.claude/guardrails.json` and a script that gives a deterministic pass or fail on a chunk: protected paths, a per-chunk file allowlist from the spec, then the project's check commands. `/wf-build` runs it before every commit, retries with the report up to a cap, then parks the chunk. A coverage report shows which prose rules have a check. Draft spec: `docs/specs/archive/wf/wf-3-build-guardrails.md`. | none | large | workflow, state-chunk, system-map |
|    | Headless build runner | A script that builds one approved spec without a coordinating Claude session. Per chunk it starts one headless implementer in the ticket's worktree, reads its structured report, runs the guardrail script, and commits, ticks progress and writes As-built itself; it retries or parks as in the guardrails task and runs the code-reviewer and goldfish headless after the last chunk. It keeps one state file outside the worktree, writes the token ledger from each call's output, and stops on a turn or budget limit. `/wf-build` stays for interactive use. | Build guardrails | large | state-chunk, system-map |
|    | Spec structure check | A script that checks a spec's structure before approval: frontmatter, required sections, the gates checklist, a parseable Implementation table with full paths and stated chunk dependencies, and a Verification entry per chunk. It judges form only; the six planning gates stay human. `/wf-design` runs it before the goldfish, and the goldfish and critic can be started headless from a script. | Build guardrails | medium | workflow, system-map |
|    | Scripted close | Move the mechanical parts of `/wf-close` into scripts: check the recorded build result, push, open the pull request, post the ticket comment and transition, write token totals, delete state and remove the worktree. A headless call only drafts the pull request text and ticket comment. The retrospective and rule changes stay interactive and still need the user's approval. | Headless build runner | medium | workflow, system-map |
|    | Architecture delta in specs | A machine-readable block in the spec that lists the structural changes the design intends: new ports, modules, module dependencies and aggregates. The guardrail run compares the actual structural change with it and fails on anything undeclared, so structure changes only when the approved spec says so. Needs a project-side way to list the current structure. | Build guardrails, Spec structure check | medium | system-map |
|    | Verify and package | After the last chunk, rerun all checks on a clean checkout of the branch instead of the build worktree, then run a configured package command (for example a container image build) and record what was produced. Pushing to a registry and deploying stay with the project's pipeline. | Headless build runner | medium | workflow |
|    | Factory in CI | Run the runner on a build server: credentials for headless Claude, secrets, one run per ticket branch, and how a parked chunk reaches a person. Decide what stays local. | Scripted close, Verify and package | large | workflow |
|    | Java architecture starter | A reference and `/wf-init` scaffolding for Java projects: markers for DDD building blocks, a completeness rule that every domain class carries one, ArchUnit rules for the dependency direction and for aggregates, compile-time immutability for value objects, a shrink-only baseline for legacy violations, and the convention that each rule is a test named after its decision record with a fixture that proves it fails. | Build guardrails | medium | none |

## 11. Revision log
- 2026-12-12: first snapshot, drafted in a claude.ai chat from the conversation of 2026-12-11
  and 2026-12-12. Four diagrams rendered. No researcher or outsider run. Tasks proposed, IDs
  not confirmed.
