---
title: "Software factory: unattended builds behind fixed checks"
slug: software-factory
status: exploring    # exploring | concluded
date: 2026-12-13     # the date of this snapshot
previous: 2026-12-12-discovery.md   # file name of the previous snapshot, or empty
---

# Software factory: unattended builds behind fixed checks

> Second iteration, run in `/wf-discover` on 2026-12-13 against the repo at commit `6519b8b`
> (plugin 2.13.0). It brings the doc up to date with the first task, which is now built, and
> works out the second task, the unattended builder. Who decided what is marked like this:
> **maintainer** is the maintainer's own decision; **WF-3** was decided in the design of the
> first task and is built; **iteration 2** was argued by the assistant in this session from
> the research in section 7 and has not yet been confirmed by the maintainer.
>
> Later the same day the maintainer added three constraints: weigh a fork of the repository;
> the workflow stays opt-in, enforcing a type of workflow while how each step is done is
> configurable; and the factory must run equally on a developer's machine and in the cloud.
> Sections 6.3, 6.4, 8.5 and 8.6 answer them, and the earlier sections are adjusted.

## 1. Summary
Today a developer plans a change together with an AI assistant, approves the plan, and then
stays with the assistant while it builds, reviews and closes the work. The proposal keeps the
planning and the approval with people, and turns everything after approval into a factory
line: the change is built part by part without anyone watching, and every part must pass
fixed, automatic checks before it is kept. A part that fails is retried a small number of
times and then handed back to a person; nothing that breaks a rule is kept. The aim is that
the team's architecture rules are enforced by checks that always give the same answer, that
developers get their time back during builds, and that a build costs less. The cost saving is
an expectation from one small measured sample, not an established figure.

Where it stands:
- **Built:** the first task (WF-3), the automatic checks on every part. The checking program
  has passed its own tests. The rules around it, retrying a failed part and handing it back
  after too many tries, are written but have never run, and none of it has been used on a
  real change yet.
- **Next:** the unattended builder (WF-4), which this snapshot works out in detail. Before
  it is designed, one trial run of the released checks in a throwaway project is required.
- **After that:** eight more tasks, WF-5 to WF-12. That makes nine open tasks and one
  preparatory trial run (section 10).
- **Usable today:** a project that switches the checks on (by adding a small settings file
  that lists its own check commands) gets them run on every part of a supervised build.
  Unattended building is not available yet.
- **Not yet confirmed:** the direction and the first task are decided. The detailed choices
  for the unattended builder (section 8.3), the trial run, and the task order and numbers
  were worked out by the assistant in this iteration and wait for the maintainer's
  confirmation.

Decisions waiting for the maintainer, in plain words (details in sections 8.3 and 9):
The first three are first settings, not fixed choices: each becomes a configuration option
(section 6.3).
1. **Whose account pays for unattended builds.** The proposal is the developer's own
   subscription on their own machine, and a separately billed company key on a shared build
   server. The subscription's terms speak of ordinary individual use; the maintainer has to
   accept that reading. If it is not accepted, local builds are billed per use from the
   start and the cost case has to be recalculated.
2. **How much freedom the AI worker gets.** The proposal lets it edit files and run any
   command inside the ticket's working copy, and relies on the checks afterwards to reject
   what it should not have done.
3. **How ticket updates are sent.** The proposal is a direct connection from the scripts to
   the issue tracker with its own access token, built in a later task; until then the
   updates are held back and sent when the ticket is closed.
4. **A known limit of "nobody watching".** When the AI account's usage allowance runs out
   mid-build, the factory stops and waits; it does not keep trying. On a subscription this
   is expected to be the most common reason an unattended build pauses.
5. **The trial run, the task order and the task numbers** in section 10.
6. **No fork.** The recommendation is to keep one repository and one product, because the
   factory is added next to the existing way of working and nothing existing is taken away
   (section 8.6).

Answered by the maintainer on 2026-12-13: "cloud" means that pushing changes to a remote
repository triggers an event, and the build then runs on a remote machine, which may be a
machine the maintainer owns (a home server). The local build is still built first.

## 2. Problem and opportunity
The people affected are developers who build changes with the workflow, and the engineer who
is responsible for the architecture of the code it produces.

- **Rules depended on judgment.** The team's architecture rules live in decision records and
  in people's heads. During a build they were applied only by an AI reviewer reading written
  rules, and its verdict can differ from one run to the next. The first task changed this for
  projects that switch the checks on: a rule that has an automatic check behind it now gets
  the same verdict every time. Whether the checks are run at all is still up to an AI
  assistant following written instructions, which is the gap the unattended builder closes.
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
  hands back. A *part* is one separately built and checked piece of a change; engineers call
  it a chunk.
- **Planning assistant**: the AI the developer talks to while planning. Unchanged.
- **The factory**: a plain program with no AI in it. It decides what happens next, starts the
  AI workers, runs the checks and keeps the record. Engineers call it the build runner.
- **AI workers**: short-lived AI runs that each do one job (write one part, review, draft a
  text) and then end. They start with no memory of earlier runs.
- **Automatic checks**: the compiler, the architecture tests and the ordinary tests. They
  answer pass or fail, always the same way for the same code. Built in the first task.
- **Code hosting, build server, issue tracker and package registry**: where the finished
  change, its ticket updates and its packaged build end up.

## 4. Today and proposed
![Building a change, today and proposed](2026-12-13-workflow.svg)
[PNG](2026-12-13-workflow.png) · [source](2026-12-13-workflow.mmd)

For a developer, planning and approving stay as they are. Today they then supervise the
build; since the first task, each part can already be put through the automatic checks, but a
developer still has to be there. In the proposal they no longer supervise. They are called
back only when a part has failed its checks more times than allowed, when the AI worker
reports that the plan itself is wrong, or when a worker ran out of its time or money
allowance. The AI reviewer stays and still reads the whole change once, after the last part,
but only advises on what the automatic checks cannot cover. Closing a ticket becomes
automatic apart from the retrospective, which still needs a person. Whether packaging belongs
in this product or in each project's own pipeline is still open.

## 5. Scope
In scope:
- Automatic checks on every part of a build, with a bounded number of retries. **Built.**
- Building an approved plan without a person watching, in the same way on a developer's own
  machine and on a machine in the cloud.
- Opt-in at every level: a project chooses to use the factory, and a developer chooses per
  change. The steps and their order are fixed; how each step is carried out is a setting.
- An automatic completeness check of a plan before a person approves it.
- Scripted closing steps: pull request, ticket updates, clean-up.
- A clean rebuild and packaging of the finished change.
- A starting set of architecture rules for Java projects.

Out of scope:
- Automating the planning conversation or the approval. People keep both.
- Deploying to production.
- Changing which AI models the workflow uses.
- Building support for AI tools from other vendors. The factory keeps a seam where another
  tool could be plugged in (section 6.3), but only one is built.

## 6. How it works
Sections 6 to 9 are written for engineers; a product reader can go on to section 10. In
plain words they say: the factory is one small program; for each part it starts an AI worker,
runs the checks on what the worker wrote, and either saves the part, lets a new worker try
again, or stops and waits for a person; it keeps a record of what it did and what it cost.

Terms used below:
- *Plugin*: the product this discovery is about, an add-on for the AI coding tool Claude
  Code that provides the workflow commands (`/wf-design`, `/wf-build`, `/wf-close`).
- *Spec*: the approved plan, a document written in `/wf-design`.
- *Chunk*: what the sections above call a part, one group of rows in the spec's
  Implementation table, built and committed on its own.
- *Runner*: the factory program.
- *Headless*: an AI run started by a program, with no chat window and nobody typing.
- *Implementer*: the AI worker that writes one chunk. *Code-reviewer*, *goldfish* and
  *critic* are other AI workers of the plugin: the first reviews finished code, the other
  two test and criticise a spec during design.
- *Guardrails*: the automatic checks of WF-3, run by the script `run-guardrails.py` and
  configured in the project's `.claude/guardrails.json`.
- *Worktree*: a separate working copy of the code for one ticket.
- *Base*: the last saved state of the code before a chunk is started.
- *Parked*: handed back to a person; nothing of the chunk has been saved.
- *Token ledger*: the plugin's record of how much AI usage each ticket consumed.

Each step runs in one of three kinds of process. The split is the core of the design: only
the runner decides what happens next and only it changes shared state, and it contains no
language model.

| Step | Process | State on 2026-12-13 |
|------|---------|---------------------|
| Discover and design | Interactive Claude session | Exists (`/wf-discover`, `/wf-design`). Stays. |
| Spec structure check | Script | Proposed (WF-7). |
| Goldfish and critic | Subagents of the design session | Exist. Starting them from a script is proposed (WF-7). |
| Approval | Interactive session | Exists. Only the user sets `status: approved`. |
| Pick next chunk | Runner script | Proposed (WF-4). Today the `/wf-build` session does it. |
| Implement a chunk | Headless Claude | Proposed (WF-4). Today a subagent of the `/wf-build` session. |
| Guardrails | Script, `run-guardrails.py` | **Built (WF-3).** Called by `/wf-build` today, by the runner in WF-4. |
| Commit, tick, As-built, ledger | Runner script | Proposed (WF-4). Today the `/wf-build` session does it. |
| Retry or park | Runner script | Rules built as `/wf-build` prose (WF-3), never executed. Code in WF-4. |
| Final review | Headless Claude | Proposed (WF-6). Until then `/wf-build` Step 2, interactive. |
| Verify and package | Script on a clean checkout | Proposed (WF-10). |
| Draft PR and ticket text | Headless Claude | Proposed (WF-8). |
| Push, PR, ticket, clean-up | Script | Proposed (WF-8). |
| Parked chunk, retrospective, rule changes | Interactive session or by hand | A person decides. |

### 6.1 The life of one chunk

![Life of one chunk in the factory build](2026-12-13-state-chunk.svg)
Amber: changed (Implementing: the worker is started by a program instead of by an AI session) · Grey: exists today · "(new)" in a transition label: new transition. A parked chunk that a person has fixed goes back to Checking and is saved only if the checks pass.
[PNG](2026-12-13-state-chunk.png) · [source](2026-12-13-state-chunk.mmd)

A chunk is committed only from the Checking state, so a chunk that breaks a rule is never
committed, whatever the retry cap is. The cap bounds cost, not correctness. The states and
the rules between them were decided and built in WF-3; what the runner changes is who moves
a chunk from state to state (a program, not an AI session), and it adds one reason to park:
a worker that hit its turn, budget or time limit.

### 6.2 The runner, concretely (iteration 2)

One Python script, `phiwer/scripts/run-build.py`, started by the developer in a terminal
after approval: `run-build.py <TICKET>`. The same command resumes a build; there is no
separate resume command. It refuses to start unless the spec has `status: approved` and
`.claude/guardrails.json` is committed, because without the guardrails it has no gate. It
runs the preflight mode of the guardrail script once and stops if the working tree is dirty.

All it needs is a checkout of the code and the path of the spec. Locally it finds both
through the ticket's context file; anywhere else they are given as arguments. It finds the
plugin from its own location and passes that to every worker with `--plugin-dir`, so the
worker always uses the implementer of the same version as the runner, whether the plugin is
installed or merely checked out. The flags and limits below are the first worker profile,
not constants (section 6.3).

For each chunk, in the order of the Implementation table:

![One chunk built by the runner](2026-12-13-sequence-runner-chunk.svg)
Green block: new (the whole runner flow). An example run in which the first attempt fails the checks and the second passes.
[PNG](2026-12-13-sequence-runner-chunk.png) · [source](2026-12-13-sequence-runner-chunk.mmd)

1. Record `git rev-parse HEAD` as the base.
2. Start one headless implementer in the ticket's worktree. In words, the command below
   says: run the implementer once, with the model the spec names, return a report in a fixed
   form, allow file edits and shell commands but no commit or push, load no external tool
   servers, and stop at a turn or money limit. It runs in the worktree (the process working directory;
   there is no `--cwd` flag), with the two-line brief `Doc:` / `Chunk:` on stdin, and on a
   retry the third line `Guardrails: <report path>`:

   ```
   claude -p --agent phiwer:implementer
     --model <spec frontmatter: implementer>  --effort <implementer_effort>
     --output-format json  --json-schema <implementer report schema>
     --permission-mode acceptEdits  --allowedTools "Bash"
     --disallowedTools "Bash(git commit *)" "Bash(git push *)"
     --strict-mcp-config  --plugin-dir <the runner's own plugin root>
     --max-turns <N>  --max-budget-usd <X>  --session-id <uuid from the runner>
   ```

   Not `--bare`: the implementer needs `CLAUDE.md`, `.claude/rules/` and the installed
   plugin, and bare mode loads none of them and does not accept the subscription login.
   The runner also enforces a wall-clock timeout and kills the process when it passes.
3. Read the result. The implementer's report is the `structured_output` object: status
   (`DONE`, `STOPPED`, `BLOCKED`), files changed, tests run, deviations, doc gaps, a proposed
   commit message, and for `STOPPED` the escalation. Usage and `total_cost_usd` come from the
   same result object.
4. On `DONE`, run `run-guardrails.py --doc … --chunk n --base <base> --attempt k --report …`.
5. Act on the outcome:

   | Outcome | The runner does |
   |---------|-----------------|
   | Guardrails exit 0 | Writes the deviations and doc gaps into As-built, ticks the chunk with `(attempts: k)`, makes one commit with the implementer's proposed message (a template if it is missing or malformed), appends to the ledger. Next chunk. |
   | Exit 1, only `doc-edited` | Restores the spec from `HEAD`, runs the script again with the same attempt. |
   | Exit 1, `k` below `maxAttempts` | Starts a new implementer (fresh session, same tree) with the `Guardrails:` line. |
   | Exit 1 at `maxAttempts`, or `unexpected-commit` | Parks the chunk. |
   | Exit 2, or no report | Parks the chunk with reason `guardrail-error`. No retry. |
   | Implementer `STOPPED` or `BLOCKED` | Parks the chunk with the escalation text. No retry, no attempt counted. |
   | Turn, budget or time limit; no valid structured output; a run error | Parks the chunk with reason `worker-error`. No automatic retry. |

A parked chunk commits nothing and ticks nothing. The runner writes the reason into its run
file, prints it, and exits with a distinct exit code; it does not go on to later chunks. A
person then fixes the code by hand, or changes the spec or a guardrail (in `/wf-build` or
`/wf-design` when that needs a conversation), and runs `run-build.py <TICKET>` again. That
run follows WF-3's rule for a resolved parked chunk: delete the report, record a new base,
run the guardrail script once as attempt 1, and commit only on a pass, ticked
`(attempts: parked)`.

What the runner keeps:
- **The spec stays the source of truth** for progress: ticks under Chunk progress, As-built.
- **One run file**, `{TICKET}-run.json` in the runner's state directory (by default
  `{main checkout}/.claude/workflow/`; on a cloud machine, a directory that is exported
  when the run ends): per chunk the base,
  attempts, session ids, outcomes, usage and cost of every call, and the park reason. It is
  disposable and holds no absolute paths. If it is deleted, the runner resumes from the spec and the
  guardrail reports, as `/wf-build` does today.
- **Guardrail reports** stay where WF-3 put them, in the worktree's `.claude/workflow/`,
  because the retrying implementer has to read them and the guardrail script ignores that
  directory.
- **The token ledger** gets rows in today's CSV format, written from the numbers each call
  returned, through a new input mode of `record-token-usage.py`.

When the last chunk is committed the runner stops and says so. Until WF-6 exists, the
developer runs `/wf-build <TICKET>`, which finds every chunk ticked and goes straight to its
final review.

### 6.3 What is fixed and what is configurable (maintainer's constraint 2)
The plugin has always been opt-in: guardrails, Jira, worktrees, the critic and discovery are
each switched on per project. The factory keeps that. Nothing existing is removed, and a
project that never starts the runner sees no change.

Fixed, because it is the workflow the factory exists to enforce:
- A person approves the spec, and the runner builds only an approved spec.
- The spec is the source of truth; chunks are built one at a time, in order.
- A chunk is committed only after the guardrail script has passed on it, and only the
  runner commits.
- Retries are capped. After the cap a person decides.
- The runner contains no language model. AI review advises and never gates.

Configurable, with a concrete first setting based on the maintainer's subscriptions:

| How | First iteration (WF-4) | End state (WF-12) |
|-----|------------------------|-------------------|
| Using the factory at all | Per project: commit a guardrails file. Per ticket: start the runner, or use `/wf-build` as before. | Same. |
| Checks, protected paths, retry cap | `.claude/guardrails.json` (built). | Same. |
| The AI worker | Claude Code, agent `phiwer:implementer`, model and effort from the spec. | Named worker profiles. A worker is anything that honours one contract: given a working directory, a brief and limits, return a status, a report, usage and cost. Claude Code is the first implementation of it. |
| Credentials | The subscription login, or a `claude setup-token` token in the environment. | Subscription, API key or a cloud provider, chosen by the profile. Secrets only ever come from the environment. |
| Worker permissions | Edits and any shell command; commit and push denied. | A profile: a narrow allowlist, or everything inside a sandbox. |
| Turn, budget and time limits | Built-in defaults, overridable by command-line flags. | Config. |
| Ticket tracker | None: updates are recorded for `/wf-close` to post. | None, Jira over REST, or another tracker behind the same small interface. |
| Final review | `/wf-build`, interactive. | Headless, on or off, and which reviewer. |
| Pushing | Never; the developer pushes at close. | Never, after every chunk, or at the end. |
| Telling a person about a parked chunk | Terminal output and the exit code. | Also a ticket or pull request comment, and the saved work (section 6.4). |

Where the settings live: `.claude/workflow/project-config.json` cannot hold them, because it
is machine-local and git-ignored (`README.md:64-70`) and so does not exist on a fresh cloud
checkout. The committed precedent is `.claude/guardrails.json` (`README.md:157`). The
proposal is a second committed file, `.claude/factory.json`, with the team's choices,
overridden in this order by the machine-local config, environment variables and
command-line flags. WF-4 does not read that file yet. It keeps every setting in one settings
object with built-in defaults and flags, so that WF-12 adds the file and the profiles
without touching the chunk loop.

### 6.4 Local and cloud (maintainer's constraint 3)
What "cloud" means here (maintainer, 2026-12-13): changes are pushed to a remote
repository, the push triggers an event, and the build runs on a remote machine. That machine
may be rented, or one the maintainer owns, such as a home server registered as a build
agent. A hosted AI session is not meant. The table assumes the harder case, a machine that
starts empty and disappears afterwards; a machine that persists only makes the right-hand
column easier. The runner is the same program with the same arguments in both places. What
differs is the environment around it:

| Need | On the developer's machine | On a cloud machine |
|------|----------------------------|--------------------|
| The code | The ticket's worktree under the main checkout. | A fresh clone of the ticket's branch. No worktree and no context file. |
| The spec | Found through the context file. | Given as an argument. |
| The plugin | Installed. | A checkout of the plugin repository. The runner passes its own location to the worker in both cases. |
| Credentials | The developer's login. | Environment variables. |
| Settings | The committed file plus local overrides. | The committed file plus environment variables. |
| Progress | Ticks in the spec, committed locally. | The same ticks, so every committed chunk must also be pushed, or the progress dies with the machine. |
| The run file | Stays on disk. | Exported when the run ends (for example as a build artifact). |
| A parked chunk | The half-finished working copy waits for the developer. | The machine goes away, so the unfinished changes and the guardrail report must be saved elsewhere: pushed to a side reference that is not the ticket's branch, so that the rule "nothing that failed is kept on the branch" still holds. The person is told through the ticket or the pull request and fetches that work to take over. |
| Steps that need a person | Parked chunks, the retrospective, rule changes. | The same. They happen in an interactive session wherever the person is. |

The local build comes first (maintainer, 2026-12-13). WF-4 is built and tested on the
developer's machine only. It keeps three rules that cost little now and would be expensive
to retrofit:
- The runner depends on a checkout and a spec path only, never on the context file, a
  worktree or an installed plugin.
- No absolute paths in the run file, and a configurable state directory.
- Credentials and settings can always come from the environment.

Everything else on the right-hand side is WF-11: the trigger on a push, a first run on a
remote machine, pushing per chunk, saving a parked chunk's unfinished work, and telling a
person. Until WF-11 the remote side is designed for but not proven.

## 7. What changes in the system
![Plugin parts involved in the software factory](2026-12-13-system-map.svg)
[PNG](2026-12-13-system-map.png) · [source](2026-12-13-system-map.mmd)

How to read the map: the `wf-build` skill is today's way to build, an AI session that
coordinates the work. The build runner is the new program that does the same coordination
without an AI session. Both use the same implementer, guardrail script and code-reviewer,
which is why both point at them. `wf-build` stays for interactive use; the runner becomes
the normal path. Sections 7.1 to 7.3 describe what exists today, with file and line
references for the engineers who will design WF-4.

### 7.1 The `/wf-build` chunk loop as it is now (researcher, plugin 2.13.0)
All line numbers are in `phiwer/skills/wf-build/SKILL.md` unless another file is named.
Guardrails are active only when `.claude/guardrails.json` exists in `HEAD` (:55-62).

- **Start**: config and main checkout (:22-25); the spec is found from the argument, the
  context file or a glob over both context locations, and the worktree copy wins (:26-32);
  the spec must be `approved` (:35-36).
- **Next chunk**: the first unticked chunk whose dependencies are ticked, cross-checked
  against `git log` (:37-42).
- **Before the first dispatch** (guardrails): commit design output on a fresh build
  (:63-68), run `--preflight` (:70-77), ask the user about a dirty tree (:78-81).
- **Dispatch**: the brief is exactly `Doc:` and `Chunk:` (:121-127); model and effort come
  from the spec's frontmatter (:128-132); the base is recorded immediately before (:133-136);
  a retry adds the one line `Guardrails: {report path}` and never the previous implementer's
  report (:136-138).
- **Guardrail run**: only after `DONE`, in chunk mode (:139-147); `doc-edited` alone is
  restored and re-run (:148-150); exit 1 below the cap retries (:152-153); exit 1 at the cap
  or `unexpected-commit` parks (:154-157); exit 2, a missing report or `interrupted` is
  handled like `BLOCKED` (:157-160).
- **Review by the session**: it reads the implementer's report and the diff (:161-167). This
  is the only step in the loop that reads the diff for meaning.
- **Commit**: one commit per chunk with the tick and As-built in it, the tick carrying
  `(attempts: k)` (:169-176).
- **Stopped, blocked, parked**: :180-191, :192-194, :195-201. Parked commits and ticks
  nothing, leaves the report in place, and stops this chunk and all later ones.
- **Sequential**: guardrails force one chunk at a time (:204-208).
- **Final review** (Step 2): code-reviewer on `merge-base..HEAD`, fixes, a second pass, cap
  of two (:219-248); `--all` plus the project's test commands (:249-258); one `Build review:`
  line committed alone (:259-270).
- **Token usage**: `record-token-usage.py --phase wf-build` (:278-292).
- **With guardrails, only the session edits the spec** (:96-103). The implementer may not
  touch it, not even As-built (`phiwer/agents/implementer.md:36-38`, `:44-46`), and reports
  deviations for the session to log. Its report format is free text with a `Status:` line
  (`phiwer/agents/implementer.md:73-91`); its scope rule is "only the files listed for the
  chunk" (`:28-29`), and it neither commits nor pushes (`:35`).

Mechanical today, done by a language model reading prose: finding the spec and worktree,
picking the chunk, recording the base, building the brief, running the script, counting
attempts, branching on exit codes, parking, resuming, the tick, the commit, the ledger call.
Judgment today: the implementer's work, the session's reading of the diff, the wording of
As-built and of the commit message, the handling of `STOPPED`, and the review passes. The
runner takes the first list. From the second it drops the session's diff reading: the
`scope` check covers "only the chunk's files" deterministically, and the rest falls to the
final review.

### 7.2 State and the token ledger (researcher)
- Per-ticket state is `{TICKET}-context.json`, a disposable cache; the spec is the source of
  truth. It can exist in the main checkout and in the worktree, because a session that has
  entered a worktree cannot write outside it (`phiwer/skills/wf-design/SKILL.md:80-84`);
  readers prefer the worktree copy (`phiwer/skills/wf-build/SKILL.md:31-32`). It holds
  `docPath`, `worktreePath`, `branchName`, `tier`, `lastPhase`, the `jira` bookkeeping object
  (`phiwer/references/jira.md:37-54`) and `tokenUsage`.
- `/wf-clear-context` deletes every copy of that file for a ticket and nothing else
  (`phiwer/skills/wf-clear-context/SKILL.md:36-58`).
- "Parked" has no marker in the spec. It exists as the guardrail report left in
  `.claude/workflow/` and, once resolved, as the tick suffix `(attempts: parked)`.
- `record-token-usage.py` reads only Claude Code session transcripts, found through
  `--session` or `$CLAUDE_CODE_SESSION_ID` (`phiwer/scripts/record-token-usage.py:547-548`,
  `:65-71`). It recovers subagent outcomes with a regular expression (`:62`). It has no
  argument that takes token or cost numbers, and no cost field anywhere. The ledger is
  `{specDir}/token-ledger/{TICKET}.csv` with the header at `:57-61`; rows have a `scope` of
  `phase`, `main` or `subagent`.

### 7.3 What `run-guardrails.py` gives a runner (researcher)
- **Modes** (`phiwer/scripts/run-guardrails.py:659-685`): `--chunk <n|all>` with `--doc`,
  `--base` and `--attempt`; `--all`; `--preflight` with `--doc`. `--report` is always
  required.
- **Exit codes** (`:728-735`): 0 pass; 1 at least one guardrail failed; 2 no verdict (bad
  config or table, git problem, a check that could not start or that changed the tree,
  interrupted).
- **Order in chunk mode** (`:594-608`, `:459-486`): `HEAD` must equal the base
  (`unexpected-commit`); then `doc-edited`, `protected`, `shrink-only`, `scope`; the
  project's checks run only if those found nothing, and stop at the first failure.
- **Scope source**: the Implementation table is read from the spec *as committed at the
  base* (`:581-587`), never from the working tree. The scope check is strict: every changed
  file, tests included, must be listed.
- **Report**: JSON, written on every exit code, with `result`, `failures[]` (kinds
  `unexpected-commit`, `doc-edited`, `protected`, `scope`, `shrink-only`, `check` with an
  output tail) and `checksRun[]` (`:496-505`). Stdout is at most 30 lines, first line
  `guardrails: PASS|FAIL|ERROR`.
- **It judges uncommitted changes against `HEAD`**, so nothing may be committed between
  recording the base and running it. It never stages, commits or reverts.
- **No dependence on a Claude session.** The only environment variable it reads is the
  optional `CLAUDE_CODE_GIT_BASH_PATH` (`:317`). On Windows it runs checks under Git Bash
  when found (`:316-362`).
- **What it does not do**: `maxAttempts` is validated but never used by the script. The cap,
  attempt counting, `doc-edited` restoring, parking and resuming exist only as prose in
  `/wf-build` and `phiwer/references/guardrails.md:184-243`. The runner has to implement
  them.
- **Unproven** (`docs/specs/wf/wf-3-build-guardrails.md:984-987`, `:1087-1088`): the
  `/wf-build` guardrail loop has never executed; the Windows kill path is untested; 52 unit
  tests cover the script itself.

### 7.4 Other findings, unchanged from the first snapshot
- Jira is reached through MCP tools discovered at setup (`phiwer/references/jira.md`). A
  script cannot call MCP tools.
- `/wf-close` mixes mechanical steps with steps that need a person in one prompt
  (`phiwer/skills/wf-close/SKILL.md`).
- Cost baseline: `docs/experiments/implementer-model.md:24`, `:25` and `:35`. The 7 dollars
  is an upper bound, since some sessions continued with other work.

### 7.5 Headless Claude Code, re-checked on 2026-12-13
Checked against the documentation at `code.claude.com/docs` (headless, CLI reference,
sub-agents, permission modes, authentication, MCP, legal and compliance), the support
article "Use the Claude Agent SDK with your plan", and `claude --help` of version 2.1.346.

Confirmed:
- `claude -p --output-format json` returns a result with the session id, usage and
  `total_cost_usd`. `--json-schema` puts the validated object in `structured_output`.
- Result subtypes: `success`, `error_max_turns`, `error_max_budget_usd`,
  `error_during_execution`, `error_max_structured_output_retries`. A failed run exits
  non-zero.
- `--max-turns` and `--max-budget-usd` exist, in print mode only. The budget is a
  client-side estimate and can overshoot by one response.
- `--agent <name>` starts the main session as that agent, and a plugin agent is named
  `plugin:agent`, so `--agent phiwer:implementer` is valid. The agent's `tools` and `model`
  apply, its body replaces the default system prompt, and `CLAUDE.md` and project memory
  still load.
- `--bare` skips `CLAUDE.md`, hooks, plugins, skills, subagents, MCP servers and memory,
  accepts only an API key, and is still announced as the future default for `-p`.
- `--permission-mode`, `--allowedTools`, `--disallowedTools`, `--session-id`,
  `--strict-mcp-config`, `--model` and `--effort` exist.
- On a subscription plan `claude -p` draws from the plan's normal usage limits. The separate
  credit announced earlier remains paused (article dated 2026-10-30).

Changed or new since the first snapshot:
- Since version 2.1.302, `-p` without a permission mode denies every tool call that would
  need approval. A denial is not an error: the run continues without the tool. The runner
  therefore has to grant what the implementer needs explicitly.
- There is no `--cwd` flag. The caller sets the working directory of the process.
- `claude setup-token` creates a one-year token for scripts and build servers
  (`CLAUDE_CODE_OAUTH_TOKEN`). With it, claude.ai connectors are not available. If
  `ANTHROPIC_API_KEY` is set, `-p` always uses it and bills the API account.
- A `-p` run cannot do an MCP server's browser sign-in; the server must have been signed in
  interactively before.
- The terms describe the subscription login as meant for "ordinary use of Claude Code" by
  the subscriber, and point products and services to API keys.

Not documented, to be found by trying (see the precondition in section 10):
- The exact field list of the command-line JSON result (it is documented for the SDK), and
  the numeric exit code when a limit is hit.
- That a `-p` run started inside a git worktree loads that worktree's `CLAUDE.md` and
  `.claude/rules/` (documented for the desktop app only).
- `--json-schema` combined with `--agent`; `--strict-mcp-config` without `--mcp-config`.
- How to start `claude` from a Python subprocess on Windows (`claude.exe` or `claude.cmd`).

## 8. Decisions and alternatives

### 8.1 Direction (maintainer)
- **"Hard" means deterministic.** A rule counts as enforced only when a compiler, test or
  script decides it. AI reviewers advise.
- **Retries are expected, survival is not.** A failing chunk may be retried up to a cap; it
  must not be kept after that.
- **Planning and approval stay with people.**
- **Runnable equally on a developer's machine and in the cloud** (added 2026-12-13).
  "Cloud" is a push to a remote that triggers a build on a remote machine, possibly the
  maintainer's own. The local build is built first; the design must not rule out the
  remote one.
- **Opt-in, and configurable in how** (added 2026-12-13). The workflow's steps are enforced;
  how each is done is a setting. The first iteration may be concrete, built on the
  maintainer's subscriptions.
- **The runner is a script, not an AI session.**

### 8.2 Decided and built in WF-3
These were "proposed" in the first snapshot. They are now in plugin 2.13.0
(`docs/specs/wf/wf-3-build-guardrails.md`, Decisions log). The script is covered by unit
tests; the rules marked † live in `/wf-build` prose that has never executed.
- **Guardrails before the runner.** Done; the order question is closed.
- **Strict per-chunk scope from the committed spec.** Every changed file, tests included,
  must be listed for the chunk with a full path, and the list is read from the spec as
  committed at the base, not from the working tree.
- **The implementer does not edit the spec.** A touched spec is the failure `doc-edited`;
  only the coordinating session (later: the runner) writes As-built and ticks.
- **Retry and park** †. Only a failed check is retried, forward in the same tree, by a new
  implementer that gets the report path. The cap is `maxAttempts`, default 3. `STOPPED` and
  `BLOCKED` are never retried automatically and do not count as attempts.
  `unexpected-commit` is never retried. A parked chunk commits and ticks nothing and stops
  all later chunks.
- **`run-guardrails.py`**: modes `--preflight`, `--chunk n|all`, `--all`; exit codes 0, 1, 2;
  a JSON report on every run (section 7.3).
- **Sequential chunks** † when guardrails are active.

### 8.3 The runner (iteration 2, to be confirmed by the maintainer)
Each decision names the strongest objection and why it lost.

1. **Start the implementer with `claude -p --agent phiwer:implementer`, not bare, with the
   flags in section 6.2.** Objection: bare mode is the announced future default and gives a
   reproducible run, while a normal run also loads the developer's own hooks, memory and
   other plugins. It lost because bare accepts no subscription login and would make the
   runner rebuild by hand what the implementer needs (`CLAUDE.md`, rules, the plugin). The
   launch is kept in one function so that a bare mode can be added for the build server.
   `--strict-mcp-config` keeps MCP servers out of the worker.
2. **Permissions: `acceptEdits` plus an allowed `Bash`, with commit and push denied.**
   Objection: an allowed `Bash` can run anything, and the two deny rules are easy to go
   around. Accepted for a local run: the implementer has to run the project's build and
   tests, and a narrow allowlist per project would fail silently, since a denied command
   does not stop the run. The boundary that holds is the guardrail run on the resulting tree
   (protected paths, scope, `unexpected-commit`), not the permission flags. A sandbox is a
   question for the build-server task.
3. **The implementer reports through `--json-schema`.** The status no longer comes from a
   regular expression over a transcript. Objection: the agent file then serves two callers,
   `/wf-build` (free text) and the runner (schema). Accepted: the fields are the same six,
   and the schema only fixes their form.
4. **The runner requires guardrails.** Without `.claude/guardrails.json` it refuses to
   start. Objection: projects without checks get no unattended builds. That is intended: an
   unattended build without a gate is the thing this discovery exists to prevent.
5. **The session's diff reading is dropped, and As-built is written from the report.** The
   runner copies the implementer's deviations and doc gaps into As-built unedited and uses
   its proposed commit message. Objection: nobody judges the quality of a deviation before
   it is committed. Accepted: the scope check covers the mechanical half, and the final
   review reads the whole change.
6. **A worker that hits a limit is parked, not retried.** Objection: a usage limit on a
   subscription will be the commonest stop of an unattended run, and parking wastes the
   night. It lost because retrying into a limit spends more of the same allowance, and the
   cap exists to bound cost. Running the same command later resumes.
7. **Authentication: the runner passes the environment through and manages no credentials.**
   Locally it uses the maintainer's existing subscription login, or a `claude setup-token`
   token for long runs. It prints which kind of credential is in effect before the first
   call, and removes `ANTHROPIC_API_KEY` from the worker's environment unless the runner's
   config says API billing is wanted, so that a stray key cannot silently move a build to
   API billing. For a team build server the direction is an API key, which is also what
   bare mode needs; that is decided in WF-11. Objection: the terms describe the subscription
   login as meant for ordinary, individual use of Claude Code and point products and
   services to API keys. The reading taken here is that one developer running a script on
   their own machine against their own plan is within that, and that a shared build server
   is not. This is the assistant's reading, not legal advice, and the maintainer has to
   accept it (section 9).
8. **Jira from a script: the REST API with a token, not a headless call with MCP.**
   Objection: REST needs a second set of credentials and duplicates what the MCP tools
   already do. It lost on three facts: connectors are not available with the script token or
   in bare mode, an MCP sign-in cannot happen in a headless run, and posting a fixed comment
   through a language model costs tokens and can vary. The REST client is built in WF-8.
   Until then the runner posts nothing and records the comments it would have posted in the
   run file, and `/wf-close` posts them.
9. **State: one run file in the main checkout; the context file stays as it is.** The first
   snapshot hoped the runner's file would replace the two-location context file. It cannot
   yet: the interactive skills still write the context file from inside the worktree. So the
   runner reads the context file (to find the spec and worktree) and never writes it, and
   keeps its own `{TICKET}-run.json` in one place. The name does not match the
   `*-context.json` glob, so no existing skill sees it.
10. **`/wf-clear-context` stays and also deletes the run file.** It is not removed. Folding
    it into a runner subcommand can be revisited when the context file itself goes.
11. **A parked chunk is finished by running the runner again; `/wf-build` stays for
    conversations.** No separate resume command: `run-build.py <TICKET>` is idempotent and
    picks up from the spec and the reports. `/wf-build` stays for what needs a person and an
    assistant talking (a `STOPPED` chunk whose plan is wrong) and as the path for projects
    without guardrails. The two can alternate at chunk boundaries because they share the
    spec's ticks and the report paths. Objection: the retry and park rules then exist twice,
    as prose and as code, and will drift. Mitigation: the rules get one normative text
    (`phiwer/references/guardrails.md`), and the outcome of the precondition in section 10
    decides whether `/wf-build` keeps its own guardrail loop at all.
12. **Python, standard library only.** Objection: shell is closer to the commands being
    run. It lost on Windows: the maintainer works there, the existing scripts are Python and
    already handle Git Bash and process groups, and the runner parses JSON and keeps state.
    `claude` is located with `shutil.which` and gets its prompt on stdin, with no shell in
    between.
13. **Chunks run strictly in table order.** `/wf-build` picks "the first unticked chunk whose
    dependencies are ticked", but dependencies are written as prose. The runner takes the
    first unticked chunk. A machine-readable dependency column is part of WF-7.
14. **The runner task ends at the last chunk.** The headless final review is its own task
    (WF-6), because `/wf-build` can already do the final review on a build whose chunks are
    all ticked. This keeps the first runner ticket to the loop that carries the cost.

### 8.4 Alternatives that lost earlier
- **One long headless session running `/wf-build`.** The smallest change, but it keeps the
  coordinating session, which is the largest cost, and leaves the decision to run the checks
  with a language model.
- **Stronger wording in the reviewer's rules.** Still a judgment.
- **Claude Code hooks as the enforcement point.** Hooks do not run in bare mode and a shell
  command can go around an edit hook. Possible later as feedback on top of the checks.
- **Retry until green.** Uncapped loops were the plugin's largest avoidable cost
  (`phiwer/skills/wf-design/references/tiers.md:42`).
- **A script that replaces `/wf-init`.** Setup runs once per project and is mostly questions
  to the user.
- **Extending the context file with the runner's state** (iteration 2). The worktree copy
  wins when both exist, so an interactive session could shadow the runner's state.
- **Reading each headless call's transcript with the existing ledger script** (iteration 2).
  Possible, since the runner sets the session id, but it would record every call as a
  "main" session and still take outcomes from a regular expression.

### 8.5 What the three constraints change in section 8.3 (iteration 2)
- **Decisions 2, 7 and 8** (permissions, authentication, Jira) stop being the design and
  become the first profile: the defaults of settings that WF-12 makes configurable
  (section 6.3). They still need the maintainer's confirmation as defaults.
- **Decision 1** gains `--plugin-dir`, so the worker does not depend on an installed plugin.
- **Decision 9** changes from "a file in the main checkout" to "a file in a configurable
  state directory", and the runner stops depending on the context file (section 6.4).
- **Decision 8** is strengthened: REST works identically on any machine, while the
  connector route does not work with a script token at all.
- **The open question about other vendors' tools is answered in direction**: the worker
  contract of section 6.3 is the seam. Only the Claude Code worker is built.
- **Decision 4 stands** (the runner requires guardrails). Objection: it looks like an
  exception to opt-in. It is not: starting the runner is the opt-in, and the gate is the
  part of the workflow that is enforced. A project that wants unattended builds with no
  project checks can commit a guardrails file with an empty check list and still gets the
  scope and protected-path checks.
- **New risk: configuration as a second product.** Every setting is a branch to test and
  document. The limit proposed: a setting is added only when a second real value for it
  exists (a second credential type, a second tracker), not in anticipation.

### 8.6 Fork or not (maintainer's constraint 1, iteration 2)
The question: the factory changes how people work so much that it might deserve its own
repository, leaving the existing workflow untouched.

What the repository is today: one marketplace with one plugin, `phiwer`, installed from the
`phiwer/` folder of `main` (`.claude-plugin/marketplace.json`). The git history has a second
contributor besides the maintainer, so at least one other person is affected by what lands
on `main`.

How drastic the change is, measured in files: WF-4 adds one script. It changes the
implementer agent (a fixed report form, additive), the ledger script (a new input mode) and
`/wf-clear-context` (one more file to delete). `/wf-build`, `/wf-design` and `/wf-close`
are not touched by WF-4, and every later task is additive or opt-in too. The change is
drastic in how a developer spends their time, not in what happens to the existing code.

| Option | For | Against |
|--------|-----|---------|
| **A. One repository, one plugin, everything opt-in** | The runner and `/wf-build` share the implementer, the guardrail script, the code-reviewer, the spec format and the ledger, and decision 11 relies on a build moving between the two at chunk boundaries. One version number covers runner and worker. A cloud job checks out one repository. | Experimental code ships to every user of `main`. The README and the plugin grow. A mistake in a shared file reaches people who never start the runner. |
| **B. A fork: a second repository** | Freedom to break the spec format, delete the interactive skills and move fast. Existing users see nothing. | Everything shared is duplicated and drifts: a fix to `run-guardrails.py` or the implementer has to be made twice. A project installs one or the other and cannot switch mid-ticket. Two products to document and release for, at present, two people. It also works against constraint 2: a fork replaces a choice inside one workflow with a choice between two products. |
| **C. A second plugin in the same marketplace** | One repository, separate install. | Plugins are installed as separate folders and cannot share files, so the shared scripts and agents are duplicated exactly as in a fork. |
| **D. A preview channel: the same plugin installed from a branch** | Risky work lands on a branch that only those who choose it install; it is merged, not ported. | Only useful while a change cannot be made opt-in. A long-lived branch drifts too. |

Recommendation: **A, with D held in reserve.** The strongest argument for a fork is
protecting existing users, and opt-in already does that as long as two rules hold, which
are proposed as conditions on every factory task:
1. A project without `.claude/guardrails.json`, and a developer who never starts the
   runner, must see behaviour identical to the release before. WF-3 already had this as a
   verification case.
2. Changes to shared files (the implementer, the spec template, the ledger format) are
   additive.

Revisit the decision when one of these happens:
- A factory task needs a change to the spec format or the implementer that cannot be
  additive. Then use the preview channel (D) for that change, and a major version when it
  merges.
- The interactive path is to be removed. That is a major version of the same plugin, not a
  fork.
- The runner grows into something used without the plugin (for example with another
  vendor's tool as the worker). Then the runner, not the workflow, is extracted into its
  own package, and the plugin depends on it.
- People other than the maintainer need the old workflow frozen for a long time. Only that
  case justifies B.

## 9. Open questions
For the maintainer:
- Confirm or change the iteration 2 decisions in section 8.3, above all permissions (2),
  authentication (7) and Jira (8). First in line, because WF-4 cannot be designed without
  them.
- Is running the runner on the maintainer's own subscription login acceptable under the
  plan's terms (decision 7)? If not, local runs need an API key from the start, and the cost
  comparison in section 2 has to be redone at API prices.
- Which turn, budget and wall-clock limits per implementer call? There is one data point:
  about 0.21 dollars per call in the measured sample.
- How is the runner started? Its path inside the plugin cache is long. Options: the
  `/wf-design` hand-off prints the exact command; a small launcher on `PATH`.
- Should the ledger get a cost column, or does cost stay in the run file?

For the design of WF-4:
- After a `worker-error`, the tree may hold half a chunk. WF-3's resume rule would run the
  checks on it as attempt 1; the alternative is a fresh implementer that continues from it.
- Does the runner commit the spec, ledger and design assets on a fresh build, as `/wf-build`
  Step 0 does, or refuse to start on a dirty tree?
- The facts listed as "not documented" in section 7.5. The trial run settles them. If one
  turns out badly, the fallbacks are known: without `--agent` for plugin agents, the runner
  passes the agent file as the system prompt; without `CLAUDE.md` loading in a worktree, it
  passes the files explicitly; without a usable `--json-schema`, the implementer writes its
  report to a file. None of them stops WF-4; each adds work to it.

Residue of the outsider test (two rounds, the cap; verdict GAPS both times, the idea and
the task list were understood correctly both times). Left open for the maintainer to accept
or send back:
- Sections 6 to 9 stay engineering text with file and line references. They are meant as
  input to `/wf-design`; a product reader is sent from section 5 to section 10.
- The system map and the task plan have crossing arrows. The state and sequence diagrams
  carry their legends in the caption under the image, not inside it.
- No success measure is set: how much developer time or cost should be saved, and how the
  team would know the factory works.
- The cost figures come from one sample (20 implementer calls, about 2.5 per build session;
  about 7 dollars per session for the coordinating session as an upper bound, about 0.21
  dollars per implementer call). A second sample would firm up the case.

Raised by the constraints of 2026-12-13:
- For WF-11: what exactly triggers a remote build? A candidate is a push to a ticket branch
  whose spec has `status: approved`, so that approving and pushing is the start signal.
  Which event system receives the push (the git host's own build service with a
  self-hosted agent on the home server, or a plain webhook)?
- Confirm "no fork" and its two conditions (section 8.6).
- Is `.claude/factory.json` the right home and name for the committed settings, or should
  they extend `.claude/guardrails.json`?
- Where is a parked chunk's unfinished work pushed in the cloud (a side reference, a
  separate branch, an artifact)?

Carried over:
- Is "verify and package" a plugin task at all, or does it belong to each project's own
  build pipeline, with the plugin only handing over a branch?

Closed in this iteration: guardrails-first or runner-first (WF-3 is built); how to start a
plugin agent headless; where the state file lives; the future of `/wf-clear-context`;
`/wf-build` or a resume command; Python or shell; how DDD building blocks are marked in the
maintainer's Java projects (decided in the WF-3 chat and recorded in that spec's Out of
scope: annotations, one aggregate per package).

## 10. Proposed tasks
![Software factory, tasks and order](2026-12-13-task-plan.svg)
[PNG](2026-12-13-task-plan.png) · [source](2026-12-13-task-plan.mmd)

### Precondition for WF-4: the trial run (decided in iteration 2)
The end-to-end check that WF-3 planned and skipped runs **before** the runner is designed.
It is a precondition, not a ticket: it changes no code and needs no spec.

The objection is that it tests the prose-driven `/wf-build` loop, which the runner replaces.
It still comes first, for three reasons. The runner turns the same retry and park rules into
code, and they have never met a real implementer: whether it leaves the spec alone, whether
it fixes forward from a report, whether a real project's checks leave the tree unchanged.
WF-3's own fallback says that if the `/wf-build` loop proves unworkable, the per-chunk
integration moves to the runner ticket, so the result changes the runner's scope and
decision 11. And it is cheap now and expensive after a design is approved.

It has two parts, both in one scratch repository with one trivial check and one protected
file:
- **A. The WF-3 cases**, as listed in `docs/specs/wf/wf-3-build-guardrails.md:914-923`, with
  `/wf-build` in fresh sessions: a normal chunk; a chunk that fails and is parked at the
  cap; a protected-file edit; an authorized protected file; a spec edit by the implementer;
  the Step 0 commits; and unchanged behaviour without the config file.
- **B. A headless probe**: one or two `claude -p --agent phiwer:implementer` calls with the
  flags of section 6.2, to settle the "not documented" list in section 7.5, on Windows and
  under WSL (the Linux environment inside Windows that the maintainer also uses). One of
  the calls passes the plugin with `--plugin-dir` and the credential through the
  environment, which is what a remote machine will do.

Who and how long: the maintainer, in about half a day. Part A needs a person, because
`/wf-build` is interactive; part B is a handful of commands. What counts as a result: for
each case in part A, whether the outcome was the one the WF-3 spec lists; for part B, the
answer to each "not documented" item. A case that fails is not a reason to stop. It is
either a small fix to `/wf-build`, or, if the prose-driven loop proves unworkable, the
reason to make the runner the only guarded way to build.

The results go into the Assumptions section of the WF-4 spec and one line of the next
snapshot here. The scratch repository is kept as the runner's own test fixture.

### Tasks
The diagram groups the tasks into phases by recommended order, not by dependency alone:
"Next" is what to start now, and "Then" and "Later" follow as the runner grows. WF-5 and WF-7 depend only on WF-3 and can be pulled forward at any time;
WF-7 is placed in "Then" only because the runner and the Java rules come first in priority.

Each description can be passed to `/wf-design` as is. The IDs from WF-4 on are proposals:
there is no roadmap file, the highest spec is WF-3, and the numbers follow the recommended
order. A task designed out of order takes the next free number.

| ID | Title | Description | Depends on | Suggested tier | Diagrams |
|----|-------|-------------|------------|----------------|----------|
| WF-3 | Build guardrails | **Built**, plugin 2.13.0. Spec: `docs/specs/wf/wf-3-build-guardrails.md`. | none | large | state-chunk, system-map |
| WF-4 | Headless build runner: chunk loop | A Python script, `run-build.py <TICKET>`, that builds the chunks of one approved spec without a coordinating Claude session and requires committed guardrails. Per chunk it starts one headless implementer (`claude -p --agent phiwer:implementer` with a JSON-schema report and turn, budget and time limits) in the ticket's worktree, runs `run-guardrails.py`, and on a pass writes As-built, ticks progress and commits itself; it retries and parks by WF-3's rules and parks on a worker limit. Running it again resumes. It needs only a checkout and a spec path (locally found through the context file), passes its own plugin root to the worker, and holds every setting in one settings object with defaults and flags, so that a remote run needs no redesign; it is built and tested locally. It keeps one run file in a configurable state directory and writes the token ledger from each call's own numbers through a new input mode of `record-token-usage.py`; `/wf-clear-context` also deletes the run file. Final review stays with `/wf-build`. | WF-3, the trial run | large | sequence-runner-chunk, state-chunk, system-map |
| WF-5 | Java architecture starter | A reference and `/wf-init` scaffolding for Java projects: markers for DDD building blocks, a completeness rule that every domain class carries one, ArchUnit rules for the dependency direction and for aggregates, compile-time immutability for value objects, a shrink-only baseline for legacy violations, and the convention that each rule is a test named after its decision record with a fixture that proves it fails. Independent of the runner; it gives the gate its first real rules. | WF-3 | medium | none |
| WF-6 | Headless final review | After the last chunk the runner runs `run-guardrails.py --all` and the project's test commands, starts the code-reviewer headless once, and commits the `Build review:` line. The review advises: on findings the runner stops in a "review findings" state for a person, and does not fix them itself. | WF-4 | medium | workflow, system-map |
| WF-7 | Spec structure check | A script that checks a spec's structure before approval: frontmatter, required sections, the gates checklist, a parseable Implementation table with full paths, a machine-readable chunk dependency column, and a Verification entry per chunk. It judges form only; the six planning gates stay human. `/wf-design` runs it before the goldfish, and the goldfish and critic can be started headless from a script. | WF-3 | medium | workflow, system-map |
| WF-8 | Scripted close | Move the mechanical parts of `/wf-close` into scripts: check the recorded build result, push, open the pull request, post the ticket comment and transition through the Jira REST API with a token, write token totals, delete state and remove the worktree. The same REST client posts the comments the runner recorded during the build. A headless call only drafts the pull request text and ticket comment. The retrospective and rule changes stay interactive. | WF-6 | medium | workflow, system-map |
| WF-9 | Architecture delta in specs | A machine-readable block in the spec that lists the structural changes the design intends: new ports, modules, module dependencies and aggregates. The guardrail run compares the actual structural change with it and fails on anything undeclared, so structure changes only when the approved spec says so. Needs a project-side way to list the current structure. | WF-5, WF-7 | medium | system-map |
| WF-10 | Verify and package | After the last chunk, rerun all checks on a clean checkout of the branch instead of the build worktree, then run a configured package command (for example a container image build) and record what was produced. Pushing to a registry and deploying stay with the project's pipeline. Open: whether this belongs in the plugin at all. | WF-6 | medium | workflow |
| WF-11 | Factory in the cloud | Run the factory on a remote machine when changes are pushed: the trigger on a push, a first proven run on a remote machine (which may be the maintainer's own server), then the hand-back on a machine that may disappear: push after every committed chunk, save a parked chunk's unfinished work and report to a side reference outside the ticket branch, export the run file, and tell a person through the ticket or pull request. Add the job definition for one build server, with secrets and a sandbox for the implementer's shell. | WF-4, WF-12 | large | workflow |
| WF-12 | Factory settings and profiles | A committed `.claude/factory.json` with the team's choices, overridden by machine-local config, environment variables and flags: worker profile (command, permissions, limits, bare or not), credential type, ticket tracker, push policy, final review on or off. The worker contract is written down so that another tool can implement it. `/wf-init` offers to create the file. Settings are added only where a second real value exists. | WF-4 | medium | system-map |

Changes to the list since the first snapshot: the runner is split into the chunk loop (WF-4)
and the final review (WF-6); the goldfish is no longer run after the last chunk (the build
loop never ran it; it belongs to design); the Jira REST client moved into Scripted close;
the architecture delta now depends on the Java starter, which supplies the way to list a
project's structure; the Java starter moved up, because it is independent of the runner and
is what the maintainer named as the priority. After the maintainer's constraints of
2026-12-13: WF-12 (settings and profiles) is new; WF-11 is renamed from "Factory in CI",
redefined around a push-triggered run on a remote machine, and no longer waits for the
close and packaging tasks.

## 11. Revision log
- 2026-12-12: first snapshot, drafted in a claude.ai chat from the conversation of 2026-12-11
  and 2026-12-12. Four diagrams rendered. No researcher or outsider run. Tasks proposed, IDs
  not confirmed.
- 2026-12-13: second iteration in `/wf-discover`. WF-3 recorded as built and its decisions
  moved from proposed to decided. Three researchers on the build loop, state and ledger, and
  the guardrail script; headless Claude Code facts re-checked against the documentation.
  Runner design made concrete (sections 6.2, 8.3). The WF-3 trial run made a precondition of
  WF-4. Task list reordered, runner split in two, IDs WF-4 to WF-11 proposed. Four diagrams
  redrawn and a sequence diagram added. Outsider test run twice (GAPS, GAPS): text gaps fixed,
  workflow and sequence diagrams redrawn once more, residue recorded under Open questions.
  Status stays `exploring` until the maintainer has confirmed the iteration 2 decisions.
- 2026-12-13, later: three constraints from the maintainer worked in. Fixed versus
  configurable (6.3), local and cloud (6.4), their effect on the runner decisions (8.5), and
  the fork analysis with the recommendation not to fork (8.6). WF-12 added, WF-11 redefined,
  WF-4 and the trial run extended. Task plan redrawn. No further outsider round (cap
  reached). The maintainer then defined "cloud" (a push triggers a build on a remote
  machine, possibly their own) and kept the local build first: the container acceptance
  test moved from WF-4 to WF-11.
