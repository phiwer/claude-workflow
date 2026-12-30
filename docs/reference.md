# Reference

The skills of the plugin and what surrounds them. The factory has its own reference in
[factory/README.md](../factory/README.md), and the guardrails in
[phiwer/references/guardrails.md](../phiwer/references/guardrails.md). Upgrading is in
[upgrading.md](upgrading.md).

- [The skills](#the-skills)
- [Setting up a project](#setting-up-a-project)
- [What to commit](#what-to-commit)
- [Tiers](#tiers)
- [Critic lenses](#critic-lenses)
- [Project config](#project-config)
- [Specs](#specs)
- [Discovery](#discovery)
- [Jira](#jira)
- [Token usage](#token-usage)
- [Session cost](#session-cost)

## The skills

Skills are namespaced as `/phiwer:wf-init`, `/phiwer:wf-design`, etc. A skill names a model in its
`SKILL.md`, but Claude Code uses it only for the turn in which you run the skill by its name; the later
turns of the session run on your own default model.

| Skill | What it does |
|---|---|
| `/phiwer:wf-discover` | Optional, before design. Explores a fuzzy idea with you and turns it into dated, shareable artifacts: a discovery doc readable by product people and engineers, diagrams drawn by a **diagrammer** (Mermaid or Graphviz, rendered to SVG and PNG), a comprehension test by an **outsider** (a fresh subagent playing a product manager), and proposed tasks for `/wf-design`. Its first turn runs on Opus. See [Discovery](#discovery). |
| `/phiwer:wf-design` | The **Elephant**: proposes a tier (small / medium / large), creates the spec early and keeps it current while you plan, argues the design with you toward six gates, dispatches **researchers**, tests the spec with a **goldfish** (fresh subagent given only its path), runs a **critic** for large tier (optional for medium), plus opt-in [lens critics](#critic-lenses) when the design has such risks. It checks the spec with `factory check --run-checks`, asks whether you agree, and prints the next two commands. It never runs them. After a [stopped build](../factory/README.md#after-a-stopped-build) it helps you choose how to go on, and writes version 2 if the plan was wrong. |
| `/phiwer:wf-init` | Sets up a project, see [Setting up a project](#setting-up-a-project). |
| `/phiwer:wf-clear-context` | Clears saved workflow context for a ticket. Specs are untouched. |

**The model of the design session.** `factory design` starts the session that runs `/wf-design`, and
starts `claude` without a model. So the first turn runs on Opus, the model that `/wf-design` asks for, and
the later ones on your own default model. The `design` key of `.factory/config.json` can set one for the
whole session, see [Workers](../factory/README.md#3-workers). How `/wf-design` and the `factory` commands
work together is in [factory/README.md](../factory/README.md#from-spec-to-build).

**A ticket in several repos.** When a ticket changes more than one repo, design it in a workspace: a git
repo beside the code repos with `.factory/repos.json`, the list of repos, which `factory repo add` fills.
`factory design <ID>` there starts one session with access to every repo of the list. `/wf-design` keeps the
shared decisions, the contracts and the order of the work in `notes.md` of the ticket's folder in the
workspace, writes a spec only in the repos that need one, each in a worktree of its own, and never writes in
your own checkouts. `factory status <ID>` in the workspace shows each repo's home. See
[A ticket in several repos](../factory/README.md#a-ticket-in-several-repos).

The six agents ship with the plugin (`phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic`,
`phiwer:code-reviewer`, `phiwer:diagrammer`, `phiwer:outsider`). Project agents from `/wf-init` are domain
specialists that `/wf-design` can use for research or as a lens critic.

Small-tier tickets have no spec and no build: `/wf-design` makes the change itself.

## Setting up a project

Run once per project to detect the tech stack, create project-specific domain agents, and write `project-config.json`:

```
/phiwer:wf-init
```

This creates `.claude/agents/` (e.g. `qa-engineer.md`, `backend-dev.md`) and `.claude/context/` (excerpts
per agent of the rule files: `AGENTS.md`, or `CLAUDE.md` where there is no `AGENTS.md`, and `.claude/rules/`).
The close session of `factory close` refreshes the excerpts when it updates the project's rules. It also offers to write `.factory/guardrails.json`, see
[the guardrails reference](../phiwer/references/guardrails.md).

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

The upgrade never resets paths you chose in `project-config.json`. It may remove retired keys and add
`lensFile` or `jira`, each only with your consent. It also offers to write `.factory/guardrails.json`
and `.factory/config.json` when a build would need them, and stops at the start if the factory is
missing or too old. The context excerpts are regenerated, as they are on any run.

## What to commit

- **Commit** `.claude/agents/` and `.claude/context/` — the domain agents are project-shared, so the whole team gets the same specialists.
- **Commit** `.factory/guardrails.json`, which a build needs, and `.factory/config.json` and the [lens file](#critic-lenses) if the project has them.
- **Ignore** `.claude/workflow/` — it holds machine-local config (`project-config.json`) and transient per-feature state (`{FEATURE-ID}-context.json`) that should not be shared. Add this to your project's `.gitignore`:

  ```gitignore
  .claude/workflow/
  ```

  Because `project-config.json` is ignored, each fresh checkout regenerates it by running `/phiwer:wf-init` once (or recreate the small JSON by hand — see [Project config](#project-config)).

## Tiers

| Tier | Typical | Ceremony |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No spec; state the files and proceed |
| Medium | A feature within one module, an internal interface change | Spec, goldfish (≤ 2 rounds), critic and lens critics optional |
| Large | Public/cross-team APIs, migrations, security or money paths | Spec, goldfish (≤ 3 rounds), critic plus optional lens critics (≤ 2 rounds) |

Size by risk and blast radius, not lines of code. Review loops are capped; when a cap is hit,
the residue goes to you instead of looping again.

## Critic lenses

A lens critic checks a design for one kind of risk, from a checklist. The plugin bundles six:

| Lens | For designs with |
|------|------------------|
| `security` | authentication, authorization, secrets, personal data, money, untrusted input |
| `data` | schema changes, migrations, deletes, backfills |
| `api` | a public, cross-team or externally consumed interface |
| `concurrency` | shared state, parallel workers, retries, scheduled jobs |
| `ddd-hexagonal` | a domain model, aggregates, ports or messaging, in a backend with DDD and ports and adapters |
| `frontend` | screens, components or client state |

`/wf-design` proposes up to two of them, for medium and large tickets, and adds only those you confirm.

A project can add lenses of its own: name a file in `lensFile` (see [Project config](#project-config)), with
one `## <name>` heading per lens, a "Use when:" line and a checklist, like the bundled
[critic-lenses.md](../phiwer/skills/wf-design/references/critic-lenses.md). These do not count against the
limit of two. Commit the file, so that a ticket's worktree has it too. Project conventions belong in `AGENTS.md`,
or `CLAUDE.md` where that folder has no `AGENTS.md`, and in `.claude/rules/`, which every phase already follows.

## Project config

`.claude/workflow/project-config.json`:

```json
{
  "specDir": "docs/specs"
}
```

`roadmapFile` is optional and unset by default. Set it (e.g. `"roadmapFile": "ROADMAP.md"`)
only if the project keeps its tickets in a file rather than an issue tracker: `/wf-design` then
reads a ticket's entry from it, and the close session of `factory close` marks the ticket complete. `/wf-init` offers it
when it finds a `ROADMAP.md`, `BACKLOG.md` or `TODO.md`.

`discoveryDir` is optional and defaults to `docs/discovery`: the folder where `/wf-discover`
keeps its discoveries, one subfolder per feature slug. `/wf-design` reads a discovery from there
when a ticket's description or roadmap entry references it. `/wf-init` does not ask about it;
set it by hand (`"discoveryDir": "docs/ideas"`) to use another folder.

`lensFile` is optional and unset by default: a path from the repo root to the project's own
[critic lenses](#critic-lenses), for example `"lensFile": ".claude/critic-lenses.md"`. If the file is
missing, `/wf-design` says so and uses the bundled lenses.

`jira` is optional, see [Jira](#jira).

The factory has a config of its own, `.factory/config.json`, which is committed; see
[Config keys](../factory/README.md#config-keys). If the project's `specDir` is not `docs/specs`, it has to
be in both files.

## Specs

A spec is what `/wf-design` writes and `factory build` builds. Specs are grouped by ticket prefix, so
each team's specs share a folder, and the files that belong to a spec are beside it:

```
docs/specs/
  token-ledger/
    TRA-1544.csv
  tra/
    tra-1544-schedule-without-file-proxy.v1.md               the spec
    tra-1544-schedule-without-file-proxy.v1.approval.json    who approved which text, from factory approve
    tra-1544-schedule-without-file-proxy.v1.close.md         the close record, from factory close
    tra-1544-assets/                                         only when the ticket had images
docs/builds/
  tra-1544-v1-<run>.md                                       one build report per run
```

All of these are committed, so developers can review them and later sessions can read why the code is
the way it is: a commit's ticket prefix leads straight to its spec. `/wf-design` reads earlier
specs for the area it is changing and lists them under Earlier specs in Context. The format is in
[factory/spec-template.md](../factory/spec-template.md), and `factory template` prints it.

**A spec has no status and is never edited once it is approved**, not by the build, not by the close and
not by a later ticket. What happened is in the other files:

- It is approved when its approval file exists. The approval holds the hash of the text, and the build
  refuses a text that differs.
- It is built when a build report says `result: passed`.
- **A correction is a new version**, a file of its own ending in `.v2.md`, which says under its title what
  changed from version 1 and is approved again. The highest version counts, and the earlier ones stay beside it.
- Its **close record** holds what people judged afterwards: the manual criteria, what was done with
  review findings and later commits, the retrospective, and which earlier specs this ticket `supersedes`
  or `changes`. `factory close` checks those parts and adds the facts: hashes, commits, cost, tokens.

So whether an earlier spec still holds is in the close records of later tickets, and the code wins when
they disagree. Specs are never moved to an archive, because moving them breaks every link to them.

**Docs from before 3.0.0** have another format, with a `status` and an As-built section. They stay as
history, and `/wf-design` reads them. They can no longer be built or closed; see
[Upgrading to 3.0.0](upgrading.md#upgrading-to-300). Before 2.5, they went into a flat `designDir` (default
`docs/design`). They are still found there, and `/wf-init` offers to move the finished ones.
`docs/specs/archive` from the pre-2.0 pipeline stays where it is and is still scanned for rule
citations.

## Discovery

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
wrote and prints one `factory design` command per task. A discovery may also conclude without
tasks when the idea is dropped. Its token usage goes to
`{specDir}/token-ledger/discovery-<slug>.csv`.

## Jira

Optional. `/wf-init` asks "Use Jira?" and, on yes, finds the Jira MCP server your project uses,
asks for the site URL, project key and issue type, maps each operation to one of the server's
tools and verifies the project with a read-only lookup. Nothing is enabled until that check
passes. The result is a `jira` block in `project-config.json`, described in
[phiwer/references/jira.md](../phiwer/references/jira.md#config-schema).

`statuses` maps the two workflow states to your Jira status names (for example
`"inReview": "Code Review"`); on a mismatch the skill asks once and remembers the answer. `/wf-init` also
adds an `mcp__<server>` allow rule to `.claude/settings.local.json` so the Jira tools do not prompt on
every call. With `jira` absent or `enabled: false`, every skill behaves as before.

The flow, with the Jira key as the ticket ID:

| Phase | In Jira |
|---|---|
| `/wf-design` | Fetches the ticket, or offers to create one when you give no ID. Offers a before/after refresh of a vague title or description (updated only on your confirmation). Moves it to In Progress and comments at the milestones: started, design chosen, review rounds that changed the design, and the design agreed in the session, with `factory approve` and the build to follow. |
| `factory approve`, `factory build` | Nothing: the factory does not know about Jira. |
| `factory close` | The close session posts a comment on the build (who approved the spec and when, the result, chunks and attempts, the review), then a closing comment (what was delivered, whether every criterion holds, any skipped updates). Moves the ticket to In Review. |

Comments are kept short for people watching the ticket: a headline and two or three short lines on the problem, the decision or what was delivered, and the outcome. No file lists, shas or process narration.

Small-tier tickets get a files-to-touch comment and a summary, and move to In Review after the
implementation, since no `factory close` runs for them.

Only the orchestrating session calls Jira; subagents never do. The failure policy is stop and
ask: when a call fails, the skill shows the error and asks whether to retry, skip that update
(it is listed by the close session) or stop using Jira for the ticket. Comments already posted are recorded in the ticket's context file, so a resumed
session does not repost them. The shared rules live in `phiwer/references/jira.md`.

## Token usage

Each session (design, close, and any resumed `-s2`, `-s3` sessions) records its token
usage — main session **plus every subagent it spawned** — into the context file and a row in
`{specDir}/token-ledger/{TICKET}.csv`. Every `factory build` run adds its own row, under the phase
`wf-build`. Next to that `scope=phase` row, the ledger gets one
`main` row per model and effort the session ran on and one `subagent` row per agent type,
model and effort (dispatch count, outcomes, tokens by type), so models can be compared per
role. `factory close` sums the ledger per phase in the close record; ledgers from before 3.0.0 end with
an `ALL_PHASES_TOTAL` row instead. The ledger is one file per ticket so that branches working on different tickets
never edit the same file; read it all by globbing the directory. Versions before 2.10 kept a
single `{specDir}/TOKEN_LEDGER.csv`, which is no longer written; convert it with
`record-token-usage.py --mode split --ledger {specDir}/TOKEN_LEDGER.csv --ledger-dir
{specDir}/token-ledger` and delete it. Commit the ledger: it is the only durable, cross-feature record
of what each ticket cost and who ran it. Best-effort: if the helper
(`scripts/record-token-usage.py`) is missing, the session proceeds without recording.

## Session cost

The build runs outside the design session, with a fresh builder per chunk, so the design's context
never pays for diffs and test output. A build has cost limits, per LLM call and per run, in
`.factory/config.json`. Two habits handle the rest, because **cache-read on a large accumulated context
is the dominant cost driver** (far more than generation):

- **Close with `factory close TRA-1`** in a terminal: it starts a fresh session, not the one that made the
  design, which has all it needs in the spec, the build report and git. A long design can also go on in a fresh session, started with
  `factory design TRA-1`: `/wf-design` resumes from the spec.
- **`/clear` between unrelated ad-hoc tasks**, so you're not re-reading the previous task's
  transcript.

Run `/usage` to see this directly.
