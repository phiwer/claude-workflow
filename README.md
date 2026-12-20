# claude-workflow

A design-first feature workflow for Claude Code, based on Dave Rensin's
[Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874).
One live session co-designs a change with you and keeps a design doc as the source of truth;
fresh-context subagents research the codebase, test that the doc stands on its own, critique
it, and later implement it chunk by chunk from the doc alone.

## Install

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

Skills are namespaced as `/phiwer:wf-init`, `/phiwer:wf-design`, etc.

**Updating** after the repo changes:

```
/plugin marketplace update phiwer
/plugin update phiwer
/reload-plugins
```

The old six-phase pipeline (`wf-plan`, `wf-phase1-spec` … `wf-phase6-retrospective`) was
removed in 2.0.0. It is still available at the git tag `v1-final`.

---

## Setup

Run once per project to detect the tech stack, create project-specific domain agents, and write `project-config.json`:

```
/phiwer:wf-init
```

This creates `.claude/agents/` (e.g. `qa-engineer.md`, `backend-dev.md`) and `.claude/context/` (CLAUDE.md excerpts per agent). `/wf-close` refreshes the excerpts when it updates the project's rules.

### Upgrading after a plugin update

Agent files are part generated boilerplate, part project-specific content you tune over time.
When a plugin release changes the generated part, re-run `/phiwer:wf-init` and choose
**"Upgrade agents to current template"**:

```
/phiwer:wf-init
```

It replaces the boilerplate — everything from `## Review Process` down, carrying a
`<!-- wf-init template: X.Y.Z -->` stamp — and leaves the description, Project Context, Focus
Areas and Key Patterns exactly as they are. Anything it notices about the project-specific
half (a description predating a format change, a critic lens no agent claims) is **reported,
never edited**. Files that were not generated from the template are skipped untouched.

`project-config.json` is left alone, so the upgrade can't reset paths you chose. The context
excerpts are regenerated, as they are on any run.

### What to commit vs. ignore

- **Commit** `.claude/agents/` and `.claude/context/` — the domain agents are project-shared, so the whole team gets the same specialists.
- **Ignore** `.claude/workflow/` — it holds machine-local config (`project-config.json`) and transient per-feature state (`{FEATURE-ID}-context.json`) that should not be shared. Add this to your project's `.gitignore`:

  ```gitignore
  .claude/workflow/
  ```

  Because `project-config.json` is ignored, each fresh checkout regenerates it by running `/phiwer:wf-init` once (or recreate the small JSON by hand — see Config below).

---

## The flow

| Skill | Model | What it does |
|---|---|---|
| `/phiwer:wf-discover` | Opus | Optional, before design. Explores a fuzzy idea with you and turns it into dated, shareable artifacts: a discovery doc readable by product people and engineers, diagrams drawn by a **diagrammer** (Mermaid or Graphviz, rendered to SVG and PNG), a comprehension test by an **outsider** (a fresh subagent playing a product manager), and proposed tasks for `/wf-design`. See [Discovery](#discovery). |
| `/phiwer:wf-design` | Opus | The **Elephant**: proposes a tier (small / medium / large), creates the spec (design doc) early and keeps it current, argues the design with you toward six gates, dispatches **researchers**, tests the doc with a **goldfish** (fresh subagent given only the doc path), runs a **critic** for large tier (plus up to two opt-in lens critics, e.g. security or data, when the design has those risks), and gets your approval. |
| `/phiwer:wf-build` | Sonnet | New session. Resumes from the doc, dispatches one fresh **implementer** per chunk (Opus at medium effort by default; the doc's `implementer` and `implementer_effort` keys override it), reviews and commits each chunk (when [guardrails](#guardrails) are configured, only after its deterministic checks pass, with bounded retries), handles STOPPED escalations with you, then runs a capped rule-compliance review (**code-reviewer**). |
| `/phiwer:wf-close` | Sonnet | Verifies against the doc, fills in As-built, sets `status: built`, writes a short retrospective into the doc, feeds lessons into CLAUDE.md / `.claude/rules`, records token totals. |

```
/phiwer:wf-discover <description of the idea>    # optional; ends in proposed tasks
# new session
/phiwer:wf-design TRA-1 [description + attach images]
# new session
/phiwer:wf-build TRA-1
# new session
/phiwer:wf-close TRA-1
```

The seven agents ship with the plugin (`phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic`,
`phiwer:implementer`, `phiwer:code-reviewer`, `phiwer:diagrammer`, `phiwer:outsider`). Project agents from `/wf-init` are domain
specialists that `/wf-design` can use for research or as a lens critic.

### Factory

A second way to build, from the command line and without a Claude Code session:

The factory is not part of the plugin. It is a separate install, with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/phiwer/claude-workflow
factory approve TRA-1                 # compares the spec with the repo, then asks you
factory build TRA-1 --branch tra-1
```

Python code runs the steps, the guardrails and the commits, and calls an LLM only to implement a
chunk and to review the result. An approved spec never changes: progress is in the commit messages,
and every run that gets as far as the first chunk leaves a build report, with the state of each
acceptance criterion. The steps are defined in a file you can change, the LLM can be any vendor's, and
every step can be tested on its own with evals. It needs a committed `.claude/guardrails.json`, and
does not post to Jira. See [factory/README.md](factory/README.md).

**The factory has its own spec format**, described in
[factory/spec-template.md](factory/spec-template.md). The skills do not use it yet: build a
doc from `/phiwer:wf-design` with `/phiwer:wf-build`, and write a spec for the factory by hand.

### Tiers

| Tier | Typical | Ceremony |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No doc; state the files and proceed |
| Medium | A feature within one module, an internal interface change | Doc, goldfish (≤ 2 rounds), critic optional |
| Large | Public/cross-team APIs, migrations, security or money paths | Doc, goldfish (≤ 3 rounds), critic plus optional lens critics (≤ 2 rounds), higher implementer effort optional |

Size by risk and blast radius, not lines of code. Review loops are capped; when a cap is hit,
the residue goes to you instead of looping again.

### Config

`.claude/workflow/project-config.json`:

```json
{
  "specDir": "docs/specs",
  "designTemplate": "default",
  "worktreesEnabled": false
}
```

`roadmapFile` is optional and unset by default. Set it (e.g. `"roadmapFile": "ROADMAP.md"`)
only if the project keeps its tickets in a file rather than an issue tracker: `/wf-design` then
reads a ticket's entry from it, and `/wf-close` marks the ticket complete. `/wf-init` offers it
when it finds a `ROADMAP.md`, `BACKLOG.md` or `TODO.md`.

`discoveryDir` is optional and defaults to `docs/discovery`: the folder where `/wf-discover`
keeps its discoveries, one subfolder per feature slug. `/wf-design` reads a discovery from there
when a ticket's description or roadmap entry references it. `/wf-init` does not ask about it;
set it by hand (`"discoveryDir": "docs/ideas"`) to use another folder.

`deleteSpecOnClose` is optional and `false` by default. Set it to `true` (`"deleteSpecOnClose": true`)
for repos that don't want specs kept: `/wf-close` still verifies, writes As-built and the
retrospective and updates the rules, then deletes the ticket's spec and its assets folder in the
close-out commit and prints As-built and Retrospective in the chat. Only the token ledger
remains (the all-phases total is not written into the deleted doc). Rule citations tagged with
the ticket then point at a spec that only git history holds. `/wf-init` asks about it.

`designTemplate` picks the design doc template. Three are bundled:

| Name | For |
|------|-----|
| `default` | Any project. Problem, context, plan, alternatives, chunks, verification. |
| `frontend` | Web frontends. Adds UI states, components, state and data flow, backend contract, routing and access, translations and accessibility. |
| `ddd-hexagonal` | **Only backends built with DDD and ports and adapters.** Adds domain language, aggregates and invariants, the transaction boundary, ports and failure semantics. For a plain layered backend, use `default`. |

Any other value is a path to a project template, relative to the repo root. It is read from the
main checkout, so an untracked template also works from a worktree. A project template must
keep the frontmatter, Gates, Alternatives, Implementation (with Chunk progress) and As-built.
The bundled templates give structure only; project conventions belong in `CLAUDE.md` and
`.claude/rules/`, which every phase already follows. `/wf-init` recommends a template from the
detected stack.

### Guardrails

Optional. Guardrails are deterministic checks (compile, architecture tests, unit tests) that
`/wf-build` runs on every chunk before it commits, so the same code always gets the same pass
or fail instead of a language model's judgment. They live in `.claude/guardrails.json`, which,
unlike `project-config.json`, is **committed** and shared with the team. Without that file in
`HEAD`, every skill behaves exactly as before. `/wf-init` offers to write a skeleton in full
setup (it proposes checks from `CLAUDE.md` and never overwrites an existing file); in an
existing project, create it by hand from this example. It takes effect once it is committed.

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [
    {"id": "compile", "run": "./gradlew -q compileJava compileTestJava", "timeoutSec": 300},
    {"id": "architecture", "run": "./gradlew -q :architecture-tests:test", "timeoutSec": 600,
     "rules": ["docs/adr/0012-aggregate-references.md", "docs/adr/0014-module-boundaries.md"]},
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200}
  ],
  "ruleFiles": ["docs/adr/*.md"],
  "protectedPaths": ["CLAUDE.md", ".claude/rules/**", "docs/adr/**", "architecture-tests/**",
                     "build.gradle.kts"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"]
}
```

**Config keys.** An invalid config stops the run with an error (exit 2). Unknown keys are
ignored.

| Key | Required | Type and rule | Default |
|-----|----------|---------------|---------|
| `version` | yes | the integer `1` | |
| `checks` | yes | list of objects, may be empty; run in the listed order, so put the cheapest first; the first failure ends the run | |
| `checks[].id` | yes | non-empty string, unique within the file | |
| `checks[].run` | yes | non-empty string: the command, run from the repo (or worktree) root | |
| `checks[].timeoutSec` | no | number > 0; when it passes, the check is killed and fails | `600` |
| `checks[].rules` | no | list of strings: the rules this check enforces (see Rule coverage) | `[]` |
| `maxAttempts` | no | integer ≥ 1: attempts per chunk, the first dispatch included | `3` |
| `protectedPaths` | no | list of globs: files the implementer may not change | `[]` |
| `shrinkOnlyPaths` | no | list of globs: baselines of tolerated violations (such as ArchUnit's freeze store); lines may be removed, never added | `[]` |
| `ruleFiles` | no | list of globs: files that are each one rule, such as ADRs (see Rule coverage) | `[]` |

- **Shell.** Each `run` string is executed as `<bash> -c "<run>"`, with the bash named by the
  environment variable `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` from `PATH`, else the
  platform shell. There is no config key for it. Under bash, exit 126 or 127 counts as "could
  not start" (an error, not a failure).
- **Globs** are matched against the whole repo-relative path, case-sensitively. `*` and `?` do
  not cross `/`; `**/` is zero or more whole directories; any other `**` matches anything.
  There is no negation and there are no character classes, and a pattern without `/` matches
  only a file in the repo root. `src/*.java` matches `src/A.java` but not `src/a/B.java`;
  `**/pom.xml` matches `pom.xml` and `a/b/pom.xml`.
- **Protected paths.** `.claude/guardrails.json` is always protected, listed or not. Any other
  protected file is allowed only when the approved design doc lists that exact path (not a
  glob) for the chunk; `/wf-build` shows every such authorization before the first dispatch.
  A path that also matches `shrinkOnlyPaths` is exempt from `protectedPaths`.
- **Scope.** Every changed file must be listed for the chunk in the doc's Implementation table
  (full repo-relative paths in backticks, test files included), or the run fails with a scope
  failure. Shrink-only files are exempt. Files under `.claude/workflow/` and
  `.claude/worktrees/` are never judged.

**The script** is `phiwer/scripts/run-guardrails.py` (stdlib Python). `/wf-build` runs it for
you; you can also run it by hand from the repo root. It never edits, reverts, stages or commits
anything, and it reads the config and the design doc from commits, never from the working tree,
so an implementer cannot change its own verdict. The config path is fixed; there is no
`--config` option.

```
python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --all --report <path>
python3 run-guardrails.py --preflight --doc <doc> --report <path>
```

The [factory](#factory) calls the same script with `--scope <file>` instead of `--doc` and `--chunk`; see
`phiwer/references/guardrails.md`.

| Option | Used in | Meaning |
|--------|---------|---------|
| `--chunk <n\|all>` | chunk mode | Judge the uncommitted change against chunk `n`'s rows, or every chunk's rows for `all` (review fixes), then run the checks. |
| `--all` | `--all` mode | Run only the checks, for the end of the build. Config read from `HEAD`. |
| `--preflight` | preflight mode | Judge nothing and run no check: validate the config and the Implementation table, list the protected paths the doc authorizes, bare file names that look like abbreviated paths, and files already changed. |
| `--doc <path>` | chunk, preflight | The design doc. Required in both; not allowed with `--all`. |
| `--base <sha>` | chunk | `HEAD` as recorded before the implementer was dispatched. The config and doc are read from this commit, and a `HEAD` that has moved since fails as an unexpected commit. |
| `--attempt <k>` | chunk | Integer ≥ 1, copied into the report. |
| `--report <path>` | all modes | Where the JSON report is written. Always required; an existing file there is deleted at start. |

Exit codes: `0` pass, `1` at least one guardrail failed (a check timeout included), `2` no
verdict (missing or invalid config, bad Implementation table, git error, a check that could not
start or that changed the tree, interrupted). Stdout is a summary of at most 30 lines; the
details are in the report. The full rules are in `phiwer/references/guardrails.md`.

**In `/wf-build`.** With guardrails active, chunks are built one at a time. Before the first
dispatch a preflight run validates the config and the doc's Implementation table and asks you
about any uncommitted files. After each implementer reports DONE the checks run:

- **Pass:** the chunk is reviewed and committed as usual; its progress tick records the
  attempts it took, e.g. `(attempts: 2)`.
- **Fail:** a new implementer fixes forward from the report, up to `maxAttempts` attempts per
  chunk (default 3). After the last one the chunk is **parked**: nothing is committed and the
  build stops for you to fix it by hand, change the doc or change the guardrail. A commit made
  by an implementer parks the chunk at once.
- **Error** (bad config, unreadable table, a check that cannot start or that writes into the
  tree): handled like BLOCKED, with no retry.

The implementer does not edit the design doc while guardrails are active; it reports deviations
and the build session records them. At the end of the build the checks run once more, next to
the test commands in `CLAUDE.md`.

**Rule coverage.** A check names the rules it enforces in `rules`: ADR paths matched by
`ruleFiles`, or ids of prose rules in `CLAUDE.md` and `.claude/rules/*.md`, written as a
bracketed id at the start of a list item (`- [ARCH-3] Aggregates reference other aggregates by
id only.`; ticket tags stay in parentheses). `/wf-close` runs
`phiwer/scripts/check-rule-coverage.py` and shows which rules are still prose only, as
candidates for a check. The code-reviewer still judges every rule.

```
python3 check-rule-coverage.py --rules CLAUDE.md '.claude/rules/*.md' --config .claude/guardrails.json
```

| Option | Meaning |
|--------|---------|
| `--rules <path or glob>…` | The prose rule files. The script expands globs itself; paths that do not exist are skipped. |
| `--config <path>` | The guardrails config, read from the working tree. Required, but the file may be absent: then every rule is `prose only`. |

It prints a table `| Rule | Text | Enforced by |` and exits `1` on a stale mapping (a check
names an unknown id, a missing file, a path not matched by `ruleFiles` or an ADR whose status
is superseded, deprecated or rejected, or an id is defined twice), `2` on an unreadable config,
else `0`.

**Limits.**
- The verdict is deterministic; asking for it is not. With `/wf-build` a language model is
  instructed to run the script before every commit and could skip it. The [factory](#factory)
  cannot: there a script owns the commit.
- The script sees only what `git status` shows. A file hidden from it (`git update-index
  --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`) is not judged.
- Growing a shrink-only baseline is a human edit.

So your **CI** stays the authority for merged code: have it run the same check commands, and
protect the same paths there (for example with CODEOWNERS).

### Jira

Optional. `/wf-init` asks "Use Jira?" and, on yes, finds the Jira MCP server your project uses,
asks for the site URL, project key and issue type, maps each operation to one of the server's
tools and verifies the project with a read-only lookup. Nothing is enabled until that check
passes. The result is a `jira` block in `project-config.json`:

```json
"jira": {
  "enabled": true,
  "mcpServer": "atlassian",
  "siteUrl": "https://example.atlassian.net",
  "projectKey": "TRA",
  "issueType": "Task",
  "statuses": { "inProgress": "In Progress", "inReview": "In Review" },
  "tools": { "getProject": "mcp__atlassian__...", "getIssue": "...", "listTransitions": "...",
             "transition": "...", "addComment": "...", "createIssue": "...", "updateIssue": "..." }
}
```

`cloudId` and `boardUrl` are optional. `statuses` maps the two workflow states to your Jira
status names (for example `"inReview": "Code Review"`); on a mismatch the skill asks once and
remembers the answer. `/wf-init` also adds an `mcp__<server>` allow rule to
`.claude/settings.local.json` so the Jira tools do not prompt on every call. With `jira` absent
or `enabled: false`, every skill behaves as before.

The flow, with the Jira key as the ticket ID:

| Phase | In Jira |
|---|---|
| `/wf-design` | Fetches the ticket, or offers to create one when you give no ID. Offers a before/after refresh of a vague title or description (updated only on your confirmation). Moves it to In Progress and comments at the milestones: started, design chosen, review rounds that changed the design, approved. |
| `/wf-build` | One comment per committed chunk, one per STOPPED or BLOCKED escalation, and one with the final review and test result. |
| `/wf-close` | A closing comment (what was delivered, verification, any skipped updates), then moves the ticket to In Review. |

Comments are kept short for people watching the ticket: a headline and two or three short lines on the problem, the decision or what a chunk delivered, and the outcome. No file lists, shas or process narration.

Small-tier tickets get a files-to-touch comment and a summary, and move to In Review after the
implementation, since no `/wf-close` runs for them.

Only the orchestrating session calls Jira; subagents never do. The failure policy is stop and
ask: when a call fails, the skill shows the error and asks whether to retry, skip that update
(it is listed by `/wf-close`) or stop using Jira for the ticket. A long `/wf-build` can pause
on this. Comments already posted are recorded in the ticket's context file, so a resumed
session does not repost them. The shared rules live in `phiwer/references/jira.md`.

### Specs

A spec is the design doc `/wf-design` writes. Specs are grouped by ticket prefix, so each
team's specs share a folder, and the token ledger is one file per ticket:

```
docs/specs/
  token-ledger/
    TRA-1544.csv
  tra/
    tra-1544-schedule-without-file-proxy.md
    tra-1544-assets/          (only when the ticket had images)
  been/
    been-7192-retrigger-order-events.md
```

Specs are committed, so developers can review them and later sessions can read why the code is
the way it is: a commit's ticket prefix leads straight to its spec. `/wf-design` reads earlier
specs for the area it is changing and lists them under Earlier specs in Context.

Specs are never moved to an archive, because moving them breaks every link to them. Their
`status` says whether they still hold: `built` specs are history (As-built overrides Plan, and
the code wins when they disagree), and when a later ticket replaces one, `/wf-close` of that
ticket sets it to `superseded` with `superseded-by: <TICKET>`. A ticket that changes part of
an earlier spec adds a "Changed by" line to its As-built instead.

Before 2.5, specs went into a flat `designDir` (default `docs/design`). They are still found
there; `/wf-init` offers to move the finished ones, and `/wf-close` moves an in-flight ticket's
spec when it closes. `docs/specs/archive` from the pre-2.0 pipeline stays where it is and is
still scanned for rule citations.

### Discovery

`/phiwer:wf-discover` is for the step before a ticket exists: an idea that has to be understood
and explained, to engineers and product people alike, before it can be split into tickets. It
is keyed by a feature **slug** rather than a ticket. `/phiwer:wf-discover <description>` starts
one (Claude proposes the slug, you confirm it); `/phiwer:wf-discover <slug>` resumes it.

```
docs/discovery/<slug>/
  2026-12-07-discovery.md                 the discovery doc
  2026-12-07-workflow.mmd .svg .png       today vs proposed workflow (required)
  2026-12-07-system-map.mmd .svg .png     systems and modules, new / changed / unchanged (required)
  2026-12-07-sequence-<topic>.mmd ...     optional diagrams from the catalogue
  2026-12-09-discovery.md                 a later iteration; `previous:` links back
  2026-12-09-workflow.mmd .svg .png       only diagrams revised that day get a new date
```

Revisions are new dated snapshots: a doc or diagram changed on a later day is written under that
day's date and the old file stays, so links never break and the evolution of the idea stays
visible. A change on the same day overwrites that day's file. The doc's top half (summary,
problem, actors, today and proposed, scope) is written for product people; the bottom half
(system changes with `file:line` references, decisions, open questions, proposed tasks) for
engineers.

Diagrams come from a catalogue layered by audience (product, interaction, engineering) with one
shared colour code for new, changed, unchanged and removed parts. `workflow` and `system-map` are
always drawn; `task-plan` is drawn when there are three or more tasks. The **diagrammer** writes
the source, renders it, looks at the PNG and fixes what it sees, so the session never handles
render errors or images itself. Before the tasks are final, an **outsider** reads only the doc
and the PNGs and reports what it understood (at most two rounds).

Rendering needs the Mermaid CLI (`npm install -g @mermaid-js/mermaid-cli`, provides `mmdc`) and
optionally Graphviz (`dot`, used for large system maps). Without a renderer the diagram source
is still written and embedded in the doc as a `mermaid` block, which GitHub and most IDEs
render; a later run renders it once a renderer is installed. Expect roughly 200 KB per Mermaid
SVG.

A discovery ends in proposed tasks, each with a description you can pass to `/wf-design` as
is. If `roadmapFile` is set, the tasks are also appended there after you confirm them, with the
next free ticket IDs when the roadmap uses IDs. The skill does not commit; it lists the files it
wrote and prints one `/phiwer:wf-design` line per task. A discovery may also conclude without
tasks when the idea is dropped. Its token usage goes to
`{specDir}/token-ledger/discovery-<slug>.csv`.

### Worktrees

With `worktreesEnabled: true`, `/wf-design` enters a native worktree (`EnterWorktree`) for the
ticket before creating the doc, so the doc is born on the feature branch; `/wf-build` and
`/wf-close` re-enter it from the path recorded in the context file. The context file always
lives in the main checkout (`git worktree list` locates it), so several tickets can be in
flight at once without overwriting each other.

---

## Token usage

Each session (design, build, close, and any resumed `-s2`, `-s3` sessions) records its token
usage — main session **plus every subagent it spawned** — into the context file and a row in
`{specDir}/token-ledger/{TICKET}.csv`. Next to that `scope=phase` row, the ledger gets one
`main` row per model and effort the session ran on and one `subagent` row per agent type,
model and effort (dispatch count, outcomes, tokens by type), so models can be compared per
role. `/wf-close` writes an all-phases total into the doc and a final `ALL_PHASES_TOTAL`
ledger row. The ledger is one file per ticket so that branches working on different tickets
never edit the same file; read it all by globbing the directory. Versions before 2.10 kept a
single `{specDir}/TOKEN_LEDGER.csv`, which is no longer written; convert it with
`record-token-usage.py --mode split --ledger {specDir}/TOKEN_LEDGER.csv --ledger-dir
{specDir}/token-ledger` and delete it. Commit the ledger: it is the only durable, cross-feature record
of what each ticket cost and who ran it. Best-effort: if the helper
(`scripts/record-token-usage.py`) is missing, the session proceeds without recording.

## Session cost & hygiene

Design and build run in separate sessions so the Opus context never pays for diffs and test
output. Two habits handle the rest, because **cache-read on a large accumulated context is the
dominant cost driver** (far more than generation):

- **Start a fresh session when a build gets long.** `/wf-build` suggests this every 3–4
  chunks; it resumes from the doc and git history.
- **`/clear` between unrelated ad-hoc tasks**, so you're not re-reading the previous task's
  transcript.

Run `/usage` to see this directly.

---

**`/phiwer:wf-clear-context`** — clears saved workflow context for a ticket. Design docs are untouched.
