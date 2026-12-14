---
title: "Software factory: unattended builds behind fixed checks"
slug: software-factory
status: concluded    # exploring | concluded
date: 2026-12-14     # the date of this snapshot
previous: 2026-12-12-discovery.md # file name of the previous snapshot, or empty
---

# Software factory: unattended builds behind fixed checks

> The first snapshot (2026-12-12) was drafted outside `/wf-discover`, in a claude.ai chat. This
> snapshot is the first `/wf-discover` session. It folds in a second claude.ai design discussion,
> kept next to this file as [2026-12-14-design-input.md](2026-12-14-design-input.md), and two
> researcher reports on the repo as it stands after WF-3. Statements marked "maintainer" are the
> maintainer's own decisions; "proposed" means suggested by the assistant and not yet confirmed.

## 1. Summary
Today a developer plans a change together with an AI assistant, approves the plan, and then
stays with the assistant while it builds, reviews and closes the work. The proposal keeps
planning and approval with people and turns everything after approval into a factory line: the
change is built part by part without anyone watching, and every part must pass fixed,
automatic checks before it is kept.

The core principle: **only a person creates structure**. New public types, packages and
dependencies between them are declared in the approved plan, by the developer. The AI fills in the code inside that structure. Fixed
checks sit between the two and fail any part that adds structure the plan did not declare. A
part that fails is retried a few times and then handed back to a person. Nothing that breaks a
rule is kept.

Two more things travel with the code:
- **The business need** behind every new entry point into the application, so the code is
  never a solution to an unknown problem.
- **Code metrics** recorded on every merge, so the team can see whether the factory is slowly
  degrading the codebase.

The work splits into ten open tasks plus one that is built: the guardrail checks (WF-3). The
headless build runner comes next.

**Not yet proven:** the guardrail checks exist and are tested on their own, but the full loop
of build, check, retry and hand-back has never run end to end. The runner task includes that
first full run.

**What good looks like:**
- A developer approves a plan and is not needed again until the pull request, unless a part is
  handed back.
- No change reaches a pull request with structure that nobody approved.
- A build costs clearly less than today's supervised build.
- The code metrics stay flat or improve over months of factory use.

## 2. Problem and opportunity
The people affected are:
- developers who build changes with the workflow;
- the engineer responsible for the architecture of the code it produces.

- **Agent-written code erodes.** When AI agents repeatedly extend their own code, its structure
  degrades. One benchmark saw structural erosion rise in 77% of runs while human repositories
  stayed flat, and prompting for quality did not stop the decline (SlopCodeBench,
  arxiv.org/abs/2603.24755). Published factories that cope with this prevent the dependency
  web from forming in the first place, rather than cleaning it up afterwards. The full source
  list is in the design input, section "Evidence and sources". Most sources were read as
  excerpts, not in full.
- **Rules depend on judgment.** The team's architecture rules live in decision records and in
  people's heads. During a build an AI reviewer applies them by reading written rules. Its
  verdict can differ from run to run, so a rule can be broken unnoticed.
- **Nobody decides structure explicitly.** Today the AI may add any class, package or
  dependency that compiles. Structure decisions happen inside the build, where nobody sees them
  until the pull request.
- **A developer has to stay present.** Building is the longest stage, and a developer must
  keep a session open even when every part goes through. In the only measured sample, every one
  of 20 parts did.
- **Supervision is the largest cost.** In that sample, the AI session that coordinates
  a build cost about 7 dollars per build session. The AI workers that wrote the code cost
  about half a dollar in the same session. The figures are from
  `docs/experiments/implementer-model.md`.
- **The guardrail checks can be skipped.** WF-3 built them, but the build session runs them
  because its instructions say so. Nothing stops a model from committing without them.

Why now:
- The workflow is stable enough to automate.
- AI coding tools can run without a person attached.
- The more code the AI writes, the more the rules have to hold without someone remembering
  them.

## 3. Actors and systems
- **Developer**:
  - states the business need;
  - plans the change and declares the structure it needs;
  - approves the plan, including the structure it declares;
  - decides when a build asks for more structure than was approved;
  - takes over any part the factory hands back.
- **Planning assistant**: the AI the developer talks to while planning. Unchanged.
- **The factory**: a plain program with no AI in it. It decides what happens next, starts the
  AI workers, runs the checks and keeps the record.
- **AI workers**: short-lived AI runs that each do one job and then end, with no memory of
  earlier runs. Each runs under a named role (builder, reviewer, discovery, maintenance). Which
  model fills each role is set in configuration, so the reviewer can come from a different
  vendor than the builder.
- **Automatic checks**: the compiler, the architecture tests, the ordinary tests and the
  plugin's own scripts. They answer pass or fail, always the same way for the same code.
- **No separate architect.** The developer is the architect. The design input names an
  architect as a second approver; that role is folded into the developer.
- **External systems**: code hosting, the build server, the issue tracker and the package
  registry, where the finished change, its ticket updates and its packaged build end up.

**Terms.** Sections 1 to 5 say "plan" and "part". The engineering sections, the task table
and some diagrams say "spec" and "chunk" for the same things.
- **Spec**: the written plan for one change, approved by the developer. Also called the plan.
- **Chunk**: one part of the build, as listed in the spec. Also called a part.
- **Headless**: an AI run started by a script, with no person in the conversation.
- **Runner**: the factory's script that drives a build.
- **Implementer**: the AI worker that writes one chunk. It runs in the builder role.
- **Goldfish** and **critic**: AI reviewers of a spec. The goldfish tests whether the spec can
  be understood on its own. The critic looks for technical faults.
- **Gates**: the six conditions a spec must meet before approval, such as "problem stated" and
  "alternatives recorded".
- **Tier**: how much planning a change gets (small, medium or large), chosen by risk.
- **Guardrails**: the fixed checks run on every chunk, built in WF-3.
- **Parked**: a chunk that was handed back to a person and is not committed.
- **Public surface**: everything in the code that other code can use, such as public types and
  the dependencies between packages. The **surface diff** is what a chunk added to it.
- **Skeleton**: code with the structure in place and the behaviour left empty.
- **Shrink-only path**: a file that may get shorter but never longer. It holds the list of
  known old rule violations, so the list can only shrink.
- **Ledger**: the record of what each AI run cost.
- **As-built**: the section of a spec that records what was actually built.
- **ArchUnit** and **jMolecules**: Java libraries. ArchUnit tests architecture rules.
  jMolecules provides annotations that mark what role a class plays.

## 4. Today and proposed
![Building a change, today and proposed](2026-12-14-workflow.svg)
[PNG](2026-12-14-workflow.png) · [source](2026-12-14-workflow.mmd)

**Who is responsible for each step.** The proposed process as swimlanes, in two parts. Step 9
continues at step 13 after the last part is built.

![Who does what: plan and build](2026-12-14-workflow-responsibilities-plan-and-build.svg)
[PNG](2026-12-14-workflow-responsibilities-plan-and-build.png) · [source](2026-12-14-workflow-responsibilities-plan-and-build.mmd)

![Who does what: review and close](2026-12-14-workflow-responsibilities-review-and-close.svg)
[PNG](2026-12-14-workflow-responsibilities-review-and-close.png) · [source](2026-12-14-workflow-responsibilities-review-and-close.mmd)

**What changes for the developer:**
- Planning gains two things: the developer states the business need and declares any new
  structure.
- Approving the plan also approves the structure it declares. There is no second approval.
- When the developer amends the declared structure after a hand-back, that amendment is the
  approval.
- The business need is required only when the change adds a new entry point into the
  application.
- After approval the developer no longer supervises the build. They are called back only when:
  - a part has failed its checks more often than allowed;
  - the AI worker reports that the plan itself is wrong;
  - the work needs structure the plan did not declare.

In the diagram, the AI reviewer runs once, after the last part, not after every part. "Decides
and amends the plan" also covers a person fixing the code of a handed-back part directly.

**What changes elsewhere:**
- The AI reviewer only advises on what the checks cannot cover.
- Closing a ticket becomes automatic apart from the retrospective, which still needs a person.
- Every merge records code metrics. A worsening trend alerts the developer but does not block
  the merge.

## 5. Scope
In scope:
- Automatic checks on every part of a build, with a bounded number of retries. Built in WF-3.
- Building an approved plan without a person watching, on the developer's own machine first.
- Configurable model roles, including models from other vendors through a generic worker
  command. The run records which setup was used.
- An automatic completeness check of a plan before a person approves it.
- A structural contract: the plan declares new structure, and the build is checked against
  it.
- The business need on new entry points into the application, with checks that it is present
  and links to the plan.
- A code metrics snapshot on every merge, with trends and alerts.
- Scripted closing steps: pull request, ticket updates, clean-up.
- A clean rebuild and packaging of the finished change.
- A Java starter with the concrete rules, annotations and checks for Java projects.
- Running the factory on a build server, as the last task. The factory is already useful
  before that: after task 1, a developer can start an unattended build on their own machine.

Later, in their own discovery:
- **A refactoring contract.** For changes that alter structure but not behaviour, the contract
  inverts: behaviour and the public surface are held constant. It covers locked
  application-level tests, a coverage precondition, a target structure owned by the developer,
  schema migration, and the expected metric movement as the acceptance criterion.
- **Background agent jobs.**
  - A rule ratchet that proposes new architecture rules with a frozen baseline.
  - Drift, dead-code and duplication sweeps.
  - CI failure triage and repair of broken dependency bumps.
  - Spec-versus-code drift.
  - Docs sync.
  - Factory self-improvement.

  Every job opens a pull request or an issue and never changes anything directly.

Out of scope:
- Automating the planning conversation or the approval. People keep both.
- Deploying to production.
- A second tier scheme by structural impact (tiers 0, 1 and 2 in the design input). See
  Decisions.

## 6. How it works
Each step runs in one of three kinds of process: an interactive Claude session, a headless AI
worker, or a script. The split is the core of the design:
- only the factory runner decides what happens next;
- only the runner changes shared state;
- the runner contains no language model.

| Step | Process | Notes |
|------|---------|-------|
| Discover and design | Interactive Claude session | As today (`/wf-discover`, `/wf-design`), plus the business need and the declared structure. |
| Spec structure check | Script | Deterministic. Fails back to design with structured repair orders. |
| Goldfish and critic | Headless worker (reviewer role), one call each | Fresh context, as today, but started by a script. A contract lens attacks the declared structure. |
| Approval | Interactive session | Only the user sets `status: approved`. The approval covers the declared structure. |
| Pick next chunk | Runner script | Reads the spec's Implementation table and Chunk progress. |
| Implement a chunk | Headless worker (builder role) | Returns a structured report. Does not commit. |
| Guardrails | Script | Protected paths, scope, structure diff, need links, then the project's checks. |
| Commit, tick, As-built, ledger | Runner script | Only after a guardrail pass. |
| Retry or park | Runner script | Retry on a failed check, up to the cap. Park otherwise. |
| Final review | Headless worker (reviewer role) | Code-reviewer and goldfish, after the last chunk. Advisory. |
| Verify and package | Script on a clean checkout | Not the build worktree. |
| Draft PR and ticket text | Headless worker | Text only. |
| Push, PR, ticket, clean-up | Script | No language model. |
| Metrics snapshot | Script, on merge | Writes the metrics file. Alerts on a worsening trend. |
| Parked chunk, structure request, retrospective, rule changes | Interactive session | A person decides. |

The life of one chunk:

![Life of one chunk in the factory build](2026-12-12-state-chunk.svg)
Grey: exists today · Amber: changed · Green: new
[PNG](2026-12-12-state-chunk.png) · [source](2026-12-12-state-chunk.mmd)

Implementing is amber because the runner, not a Claude session, now starts the implementer.
The arrow "implementer stops, the plan is wrong" also covers the case where the implementer
needs structure the plan did not declare.

A chunk is committed only from the Checking state, so a chunk that breaks a rule is never
committed, whatever the retry cap is. The cap bounds cost, not correctness. An implementer that
stops because the plan is wrong, or because it needs structure the plan lacks, is never retried
automatically. It returns a change request instead, stating:
- the blocking rule;
- what it tried;
- two options for the person to choose from.

**The structural contract.** Structure is declared at two levels.

- **Plugin level, any language.** A machine-readable block in the spec lists the intended new
  public types, packages and dependencies between packages. After each chunk, a script compares
  the actual public surface with that block and fails on anything undeclared. A change with
  nothing declared must have an empty diff. That covers the small tier, which has no spec. A
  non-empty block is approved with the spec.
- **Java level, in the starter.** The block is expressed as a compiling skeleton: packages,
  public types, signatures and building-block annotations, with empty method bodies. The
  compiler checks it. The AI may fill in bodies and add private members, nothing else.
- **What signatures cannot say.** Sizes, volumes and performance limits go into a constraints
  file: a short list such as "at most 50 recipients per subscription" or "pausing a
  subscription uses at most 3 database queries". Each line must map to a named check or be
  flagged as unenforced. A size limit becomes a rule plus a test that runs on data of that
  size. A query limit becomes a test that counts the database queries.

**The business need.** Any change that adds a method to an application interface states:
- who has the need;
- what they cannot do today;
- why it matters now;
- how to tell it worked;
- what is deliberately not solved.

The new method carries a short annotation that links to that section of the spec. A check fails
when the annotation is missing or the link does not resolve. The plugin defines the spec
section and the link check. The Java starter supplies the annotation (proposed:
`@UseCase(actor, spec)`).

**Model roles.** The runner reads a role-to-model mapping and never hard-codes a vendor.
- **Ideal:** the reviewer comes from a different vendor than the builder.
- **Allowed:** the same model. It still runs in a fresh context, with an adversarial prompt and
  without the builder's transcript.
- **Recorded:** the run states which setup was used, so a same-model review is not mistaken for
  an independent one in the pull request.

**Metrics.** A gate shows that one change is acceptable. Only a trend shows whether the factory
is slowly degrading the codebase.
- **Baseline:** taken before the factory starts.
- **On every merge:** a snapshot goes into a file in the repo, reported per package rather than
  as global averages. Agent-written commits are tagged so they can be compared with
  human-written ones.
- **What is measured:**
  - dependency edges and cycles;
  - class size and cohesion;
  - complexity concentration;
  - duplication;
  - which packages change together;
  - iterations to green, tokens and escalations per build.
- **Gate versus trend:** "no new cycles, no undeclared edges" is a gate, enforced through the
  structural contract. The rest are proposed as trends with alerts, because an AI games any
  metric it is gated on. Whether size and complexity limits should also be gates is open
  (section 9).

## 7. What changes in the system
![Plugin parts involved in the software factory](2026-12-14-system-map.svg)
[PNG](2026-12-14-system-map.png) · [source](2026-12-14-system-map.dot)

An arrow means "calls or reads". The dashed "replaced by" arrow from `wf-clear-context` is the
proposal, and it is still open (section 9). The rest of this section is reference material for
engineers. What matters for other readers is in "Not yet proven" in section 1.

**What WF-3 built**, from the spec's As-built section and the code:
- **Config.** A committed `.claude/guardrails.json` (`checks`, `maxAttempts` default 3,
  `protectedPaths`, `shrinkOnlyPaths`, `ruleFiles`), read from a git commit and never from the
  working tree (`docs/specs/wf/wf-3-build-guardrails.md:169-244`).
- **Chunk checks.** `phiwer/scripts/run-guardrails.py` runs, in a fixed order:
  1. unexpected commit;
  2. doc edited;
  3. protected paths;
  4. shrink-only paths;
  5. scope;
  6. the configured checks;
  7. a test that no check changed the tree.

  Exit 0 is pass, 1 is fail, 2 is could not judge (`run-guardrails.py:385-490`).
- **Scope.** The scope allowlist is the backticked paths in the chunk's File cells, read from
  the committed base so an implementer cannot add a row.
- **Shrink-only paths.** A shrink-only path may lose lines but not gain them. This is the hook
  for a frozen ArchUnit baseline (`run-guardrails.py:401-455`).
- **Retry and park.** The retry-and-park loop lives in `/wf-build` as instructions. It retries a
  failed check up to `maxAttempts`, parks after that, and never retries a stopped or blocked
  implementer.
- **Coverage report.** `phiwer/scripts/check-rule-coverage.py` reports which rules have a check
  and which are `prose only`.
- **Not yet proven.** The `/wf-build` loop has never run end to end. The scratch-repo
  verification was not run, and the last critic round's fixes were not reviewed. Both were
  accepted at close on 2026-12-13 (`wf-3-build-guardrails.md:974-987`).

**Tiers and gates today:**
- **Small** has no spec: the session states the files and implements directly
  (`phiwer/skills/wf-design/references/tiers.md:7-16`,
  `phiwer/skills/wf-design/SKILL.md:112-119`).
- **Medium** requires gates 1, 3, 4 and 5 and at most 2 goldfish rounds. **Large** requires all
  six gates, 3 goldfish rounds and 2 critic rounds (`tiers.md:18-38`).
- **Judged by risk.** The tier is chosen by risk and blast radius, not by structural impact
  (`tiers.md:3-5`, `tiers.md:47-54`).
- **No gate script.** No script checks gates, tiers, round caps or `status`. The only parser of
  a spec is `parse_implementation_table` (`run-guardrails.py:258-304`), and it runs at build
  time. `/wf-build` checks `status: approved` by reading the file
  (`phiwer/skills/wf-build/SKILL.md:36`).

**From the first snapshot, still true:**
- The implementer reports in free text (`phiwer/agents/implementer.md`, "Report format"). The
  ledger script recovers outcomes from transcripts with a regular expression
  (`phiwer/scripts/record-token-usage.py:62`). A runner that starts each worker gets status,
  usage and cost from the call's own output.
- Per-ticket state can exist in two places, the main checkout and the worktree
  (`phiwer/skills/wf-build/SKILL.md:31`, `phiwer/skills/wf-clear-context/SKILL.md`). A runner
  outside the worktree can own one file.
- Jira is reached through MCP tools (`phiwer/references/jira.md:11`, `:83`). A script needs
  either the REST API or a headless call given the MCP server.
- `/wf-close` mixes mechanical steps (1, 6, 7) with steps that need a person (3, 4)
  (`phiwer/skills/wf-close/SKILL.md`).
- Cost baseline: `docs/experiments/implementer-model.md:24`, `:25` and `:35`.

Facts about headless Claude Code, from Anthropic's documentation read on 2026-12-11. Re-check
them when the runner is designed.
- `claude -p --output-format json` returns the session id, usage and `total_cost_usd`.
  `--json-schema` returns a validated `structured_output` field.
- `--bare` skips `CLAUDE.md`, hooks, skills, subagents and MCP servers, and does not use the
  subscription login. The implementer depends on `CLAUDE.md` and `.claude/rules/`, so the runner
  must choose the mode explicitly.
- `--max-budget-usd`, `--permission-mode` and `--allowedTools` bound what a call may do.
- On a subscription plan, `claude -p` draws from the plan's normal usage limits.

## 8. Decisions and alternatives
Decisions:
- **"Hard" means deterministic** (maintainer). A rule counts as enforced only when a compiler,
  test or script decides it. AI reviewers advise.
- **Retries are expected, survival is not** (maintainer). A failing chunk may be retried up to
  a cap and must not be kept after that. Built in WF-3 with a default cap of 3, which settles
  the design input's open "iteration limit X".
- **Planning and approval stay with people** (maintainer).
- **Only a person creates structure** (maintainer, from the design input). The AI may propose a
  structural change through a change request. It never decides one.
- **Local first, build server later** (maintainer).
- **The runner is a script, not an AI session** (maintainer).
- **The headless runner is the next task** (maintainer, 2026-12-14). It owns the commit, so the
  guardrails can no longer be skipped. Its first runs exercise the retry loop that WF-3 never
  ran end to end.
- **Model roles are configurable, in the runner** (maintainer, 2026-12-14). Other vendors come
  in through a generic worker command. The run records the setup used.
- **Structure is locked at two levels** (maintainer, 2026-12-14). The plugin gets a
  language-neutral declared block and a surface diff. The Java starter adds the compiling
  skeleton as the Java form of that block.
- **The plugin core stays language-neutral** (maintainer, 2026-12-14). Building-block
  annotations, the use-case annotation, the constraint checks, ArchUnit rules and metric tools
  belong to the Java starter.
- **Structural impact is a check, not a tier** (maintainer, 2026-12-14). Small, medium and large
  stay, chosen by risk. Structural impact is enforced after the build:
  - nothing declared means the surface diff must be empty;
  - a non-empty declaration is approved with the spec.
- **Developer and architect are one role** (maintainer, 2026-12-14). There is no separate
  architect approval step. Approving the spec approves its declared structure.
- **Business need and metrics are in scope now** (maintainer, 2026-12-14). The refactoring
  contract and background jobs are later and get their own discovery.
- **Business need on new application methods; metrics required; stale needs a known gap**
  (maintainer, from the design input).
- **Only a failed check is retried; a stopped implementer is parked** (built in WF-3).
- **A per-chunk file allowlist from the spec, not locked folders** (built in WF-3).

Alternatives that lost:
- **Routing tiers 0, 1 and 2 next to small, medium and large.** The tier would have to be
  assigned from declared intent before any code exists, so it needs the same after-build check
  anyway. A second axis is also harder to explain. The check alone does the job.
- **Skeleton only.** It is the strongest lock, but in practice Java-specific, and it adds a
  drafting stage for every change.
- **Declared block only.** It is language-neutral, but loses the compiler check on signatures
  that Java projects can have for free.
- **Java-first plugin core.** The plugin is used beyond Java, so the concrete rules belong in a
  starter.
- **Build the structural contract before the runner.** It is the higher priority, but under
  the prompt-driven `/wf-build` it could still be skipped. The runner makes it binding.
- **Write-lock tests and specs wholesale.** Rejected in WF-3: the implementer has to write tests
  and log deviations.
- **One long headless session running `/wf-build`.** It keeps the coordinating session, which
  is the largest cost.
- **Stronger wording in the reviewer's rules.** It would still be a judgment.
- **Claude Code hooks as the enforcement point.** Hooks do not run in bare headless mode, and a
  shell command can go around an edit hook.
- **Retry until green.** Uncapped loops were the plugin's largest avoidable cost
  (`phiwer/skills/wf-design/references/tiers.md:42`).

Known limits, accepted:
- **Stale needs.** A change that alters what an existing application method does for the
  business, without changing its signature, passes every check. Only pull-request review
  catches it.
- **Checks prove form, not truth.** They show that an annotation exists and links somewhere,
  and that a spec is well-formed. They cannot show that the need is real or the design good.
- **Skeleton gaming.** A locked structure pushes the AI to stuff logic into the allowed
  classes. Size trends and a cheap change-request path are the counterweight.
- **The developer is a bottleneck.** Per-feature structural approval is more hands-on than
  public factories. That is the price of code people can still read and own.
- **Cross-vendor review is unproven.** The claim that another vendor catches more is mostly
  anecdotal. A fresh context with an adversarial prompt may matter more.

## 9. Open questions
- How does the runner start a plugin agent as the main headless session, and with which flags,
  so that it gets `CLAUDE.md` and the rules but nothing it should not have?
- What does the generic worker command look like for another vendor's CLI? Which tool goes
  first?
- Authentication for unattended runs:
  - Locally, the maintainer's subscription.
  - For a team build server, an API key or the subscription token?
  - Which build server?
- Jira from a script: the REST API with a token, or a headless call with the MCP server?
- Where does the runner's state file live? Does `/wf-clear-context` go away, or become a thin
  command over that file?
- Does `/wf-build` stay as the interactive way to finish a parked chunk, or does the runner get
  a resume command?
- Python or shell for the runner? The existing scripts are Python, and the maintainer works on
  Windows.
- The format of the declared structure block, and how a project supplies its current public
  surface to the diff script.
- The format of the constraints file.
- Who writes the acceptance tests from the need's outcome, and when? The design input
  write-locks them, while WF-3 rejected locking test folders. One option: they are written and
  approved during design, and listed as protected paths.
- How DDD building blocks are marked in Java code. jMolecules annotations are proposed.
- The name and fields of the need annotation. `@UseCase(actor, spec)` is proposed.
- Are size and complexity limits build gates, or trends only? The original brief lists them as
  gates. Trends only is proposed, because an AI gated on a size limit splits one method into
  five meaningless ones. Decide in the metrics task.
- Alert thresholds for the trend metrics.
- Numeric targets for "what good looks like" in section 1: what build cost and which metric
  movement count as success?
- Is "verify and package" a plugin task, or does it belong to each project's own build
  pipeline?
- Should the design input's "attack the draft" review be a new critic lens, a standard step for
  every spec with declared structure, or both?

## 10. Proposed tasks
Each description can be passed to `/wf-design` as is. The IDs are confirmed and listed in
`ROADMAP.md` at the repo root.

![Software factory, proposed tasks](2026-12-14-task-plan.svg)
[PNG](2026-12-14-task-plan.png) · [source](2026-12-14-task-plan.mmd)

The numbers in the diagram match the numbers in the Title column. An arrow means "must be done
before". The phases are a suggested order, not a rule: the arrows alone decide what can start. Task 3,
for example, depends only on WF-3 and could start at once. The grey "Later" box lists work that gets its own discovery.

The two Java tasks differ in what they depend on. The starter (3) needs only WF-3: it is the
standing rules that apply to every change. The adapters (9) connect Java projects to the
structural contract, the need and the metrics, so they wait for those tasks.

| ID | Title | Description | Depends on | Suggested tier | Diagrams |
|----|-------|-------------|------------|----------------|----------|
| WF-3 | Build guardrails | **Built** (2026-12-13). A committed `.claude/guardrails.json` and `run-guardrails.py`, which give a deterministic pass or fail on a chunk: protected paths, a per-chunk allowlist, shrink-only paths, then the project's checks. `/wf-build` retries up to `maxAttempts`, then parks the chunk. `check-rule-coverage.py` reports which rules have a check. Spec: `docs/specs/wf/wf-3-build-guardrails.md`. | none | large | state-chunk, system-map |
| WF-4 | 1. Headless build runner | A script that builds one approved spec without a coordinating Claude session. It reads a role-to-model config (builder, reviewer), starts workers through a generic worker command, and records the setup used. Per chunk it starts one headless implementer in the ticket's worktree, reads its structured report, runs `run-guardrails.py`, and then commits, ticks progress and writes As-built itself. It retries or parks as WF-3 defines, and runs the code-reviewer and goldfish after the last chunk. It keeps one state file outside the worktree, writes the token ledger from each call's output, and stops on a turn or budget limit. Its verification includes the end-to-end run that WF-3 skipped. | WF-3 | large | state-chunk, system-map |
| WF-5 | 2. Spec structure check | A script that checks a spec's form before approval, returning JSON repair orders. Checks: frontmatter; tier and required gates ticked for that tier; round caps; `status: approved` rejected while a required gate is unticked; the Problem section and assumption statuses with cited paths that exist; Alternatives each with a reason it lost; and gate 5 (full real paths, no vague entries, a Verification entry and a test file per chunk, valid chunk dependencies). It judges form only, and the judgment half of each gate stays with the goldfish, critic and user. `/wf-design` runs it before the goldfish. | none | medium | workflow, system-map |
| WF-6 | 3. Java architecture starter | A reference and `/wf-init` scaffolding for Java projects:<br>• building-block annotations (jMolecules proposed), plus a completeness rule that every domain class carries one;<br>• standing ArchUnit rules from the decision records (dependency direction, references between aggregates by id, access through repositories, unbounded collections as their own aggregate);<br>• records for value objects;<br>• a frozen baseline for legacy violations on a WF-3 shrink-only path;<br>• each rule as a test named after its decision record, with a fixture that proves it fails. | WF-3 | medium | system-map |
| WF-7 | 4. Structural contract | A machine-readable block in the spec lists the intended new public types, packages and dependencies. A new guardrail check compares the actual public surface after each chunk against it and fails on anything undeclared. Nothing declared, including small-tier work, means an empty diff. A non-empty block is approved with the spec. Includes a constraints-file hook (each line maps to a named check or is flagged unenforced), a contract critic lens (fidelity, fit with the repo, vacuous checks, unanswered cases, need), and the change-request format an implementer returns when it needs more structure. The project supplies the surface through a configured command. | WF-3, Spec structure check | large | workflow, system-map |
| WF-8 | 5. Business need on the code | The spec gains a Need section (actor, need, why, outcome, non-goals). A new method on an application interface must carry a reference to that section. A guardrail check fails when the reference is missing or does not resolve to a real section. The surface diff from the structural contract provides the list of new methods, and the project supplies how a reference is found. Changes inside existing use cases are exempt. Stale needs stay a known gap. | Structural contract, Spec structure check | medium | system-map |
| WF-9 | 6. Code metrics snapshot | A script, run on every merge, that writes a metrics file into the repo, per package. It collects the project's configured metric commands, change coupling from `git log`, and the factory's own numbers from the token ledger: iterations to green, tokens, escalations. It tags agent-written commits, takes a baseline on first run, and alerts on a worsening trend. Only "no new cycles or undeclared edges" is a gate, through the structural contract. Thresholds are decided here. | Headless build runner | medium | workflow, system-map |
| WF-10 | 7. Scripted close | Move the mechanical parts of `/wf-close` into scripts: check the recorded build result, push, open the pull request, post the ticket comment and transition, write token totals, delete state and remove the worktree. A headless call only drafts the pull request text and ticket comment. The retrospective and rule changes stay interactive and still need the user's approval. | Headless build runner | medium | workflow, system-map |
| WF-11 | 8. Verify and package | After the last chunk, rerun all checks on a clean checkout of the branch instead of the build worktree. Then run a configured package command (for example a container image build) and record what was produced. Pushing to a registry and deploying stay with the project's pipeline. | Headless build runner | medium | workflow |
| WF-12 | 9. Java contract adapters | The Java side of the structural contract, the need and the metrics:<br>• a public-surface extractor for the surface diff;<br>• the compiling skeleton as the Java form of the declared block;<br>• the use-case annotation and its detector;<br>• constraint checks (collection bounds with seeded data, query budgets through Hibernate statistics);<br>• metric commands (ArchUnit slices, PMD, jPeek, the copy-paste detector). | Java architecture starter, Structural contract, Business need on the code, Code metrics snapshot | large | system-map |
| WF-13 | 10. Factory in CI | Run the runner on a build server: credentials for headless workers, secrets, one run per ticket branch, how a parked chunk or a change request reaches a person, and where the metrics snapshot runs. Decide what stays local. | Scripted close, Verify and package | large | workflow |

## 11. Revision log
- 2026-12-12: first snapshot, drafted in a claude.ai chat from the conversation of 2026-12-11
  and 2026-12-12. Four diagrams rendered. No researcher or outsider run. Tasks proposed, IDs
  not confirmed.
- 2026-12-14: first `/wf-discover` session. Folded in the claude.ai design input (copied to
  `2026-12-14-design-input.md`) and two researcher reports (WF-3 as built; tiers and gates).
  Decided with the maintainer:
  - the runner goes next;
  - model roles live in the runner;
  - structure is locked at two levels;
  - the Java specifics go into the starter;
  - structural impact is a check, not a tier;
  - need and metrics are in scope now, the refactoring contract and background jobs later.

  Tasks changed:
  - WF-3 is marked built.
  - "Architecture delta" became "Structural contract".
  - New: Business need, Code metrics, Java contract adapters.

  Workflow, system-map and task-plan diagrams redrawn. The state-chunk diagram is unchanged.

  After the outsider rounds, the maintainer decided that developer and architect are one role.
  The Architect actor and the separate approval step were removed, and the workflow diagram
  was redrawn.

  Added a swimlane diagram of who is responsible for each step, in two parts.

  Tasks got the IDs WF-4 to WF-13 and were added to a new `ROADMAP.md`.

  Outsider round 1: GAPS. Fixed: terms list in section 6, task numbers, "not yet proven" and
  "what good looks like" in section 1, sources in section 2, diagram captions.

  Outsider round 2 (the cap): GAPS, on a smaller list. Fixed: terms moved to section 3, the
  status of size limits made consistent, phases explained. Left as is: engineering jargon in
  sections 7, 9 and 10, and the state-chunk diagram, which has no legend inside the image.
  Numeric success targets went to Open questions.
