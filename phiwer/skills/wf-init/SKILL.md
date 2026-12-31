---
name: wf-init
description: Initialize or upgrade the feature workflow for a project — detects tech stack, proposes review agents (asks user to confirm), creates agent files and project-config.json. Re-run after a plugin update to refresh generated agents to the current template without touching project-specific content.
allowed-tools: Read, Glob, Grep, Bash, Write, AskUserQuestion, ToolSearch
---

# Workflow Init: Bootstrap Project Workflow

Set up the feature workflow for this project by detecting the tech stack, proposing
appropriate project agents, and creating the necessary config files. The default flow is
`/wf-design` → `/wf-build` → `/wf-close` (design-first, Elephant-Goldfish); the plugin ships
its own researcher, goldfish, critic, implementer and code-reviewer agents, so the project
agents created here are domain specialists that `/wf-design` can call on for research and
review.

## Instructions

### Step 0: Check for Existing Setup

1. Check if `.claude/workflow/project-config.json` exists
2. Check if `.claude/agents/` directory has any `.md` files

**If `.claude/agents/` has files** — whether or not the config exists — the project has agents
worth protecting, so never fall through to a silent full setup. Ask first.

`.claude/workflow/` is git-ignored, so a fresh clone or a new git worktree has the agents but
no `project-config.json`. Gating on both would make the upgrade option unreachable exactly
where this plugin expects you to work, and would regenerate tuned agents without asking. The
upgrade path does not read `project-config.json`, except for the Jira offer in Step 0 (Step 4J), which
reads it and, on a verified setup, adds only the `jira` key.

- Use AskUserQuestion. If the config is missing, say so in the question text and note that
  "Re-run full setup" will recreate it:
  - header: "Already configured"
  - question: "This project already has agents{, but no project-config.json (normal in a fresh clone or worktree)}. What would you like to do?"
  - option1: label="Upgrade agents to current template", description="Refresh the generated boilerplate in existing agents to this plugin version. Project-specific content is never rewritten."
  - option2: label="Add missing agents only", description="Keep existing agents, generate any that are missing"
  - option3: label="Re-run full setup", description="Regenerate all agents and overwrite project-config.json"
  - option4: label="Cancel", description="Exit without changes"
- Exit if user selects "Cancel"
- If only `project-config.json` is missing and the user picks an option other than "Re-run full
  setup", carry on without it: Step 4 writes it if absent, and Step 3U does not need it.
- Set a flag `replaceAgents=true` if user selects "Re-run full setup"
- Set a flag `upgradeOnly=true` if user selects "Upgrade agents to current template". In that
  case **skip Steps 1, 2 and 3** (no stack detection, no agent proposal, no generation — the
  agent roster is whatever the project already has) and run Step 3U instead, then Step 4b,
  then continue from Step 5. Leave `project-config.json` untouched, with one exception: if it
  exists and has no `jira` block, offer Step 4J once (a first question "Use Jira?"; on no, change
  nothing) and, on a verified setup, add only the `jira` block to the config.

### Step 1: Detect Tech Stack

Read as many of these as exist (use Glob and Read in parallel):

- `package.json` — Node/TypeScript stack, frontend framework, scripts
- `pom.xml` — Java/Maven, Spring Boot version
- `build.gradle` or `build.gradle.kts` — Java/Gradle
- `requirements.txt` or `pyproject.toml` — Python stack
- `go.mod` — Go
- `Cargo.toml` — Rust
- `CLAUDE.md` and `AGENTS.md` — Project-specific conventions and patterns. Where this skill reads `CLAUDE.md`, it
  means both; when `CLAUDE.md` imports `AGENTS.md`, shared rules are written to `AGENTS.md`
- `README.md` — High-level project description

Also glob to confirm languages present:
- `find . -name "*.java" -not -path "*/target/*" | head -5`
- `find . -name "*.ts" -not -path "*/node_modules/*" | head -5`
- `find . -name "*.py" | head -5`
- `find . -name "*.go" | head -5`

Note frameworks detected (Spring Boot, React, FastAPI, Django, Express, Vue, etc.).
Note if this is a game project (look for: tick, game loop, mechanics, combat, etc. in CLAUDE.md or README).

### Step 2: Propose Agents to User

Based on the detected tech stack, build a candidate agent list. Show only agents that are
relevant — don't list all 9 for a simple single-language project.

**Candidate signals**:
- `backend-dev` — Java/Spring, Python/FastAPI, Node/Express, Go, Rust server code
- `frontend-dev` — React, Vue, Angular, `.tsx`/`.jsx` files, TypeScript frontend
- `database-dev` — SQL migration files (Flyway, Alembic, etc.), ORM config, schema files
- `api-designer` — REST controllers, OpenAPI/Swagger, HTTP endpoint definitions
- `game-engine-dev` — Game loop, tick system, game mechanics (in CLAUDE.md or README)
- `game-designer` — Game balance formulas, rule documentation, mechanics docs
- `devops` — `Dockerfile`, `docker-compose.yml`, CI/CD config (`.github/workflows/`, etc.)
- `ux-designer` — Frontend project + user-facing flows, forms, UI components
- `qa-engineer` — Always included automatically; always note this to the user

**`qa-engineer` is always auto-included** — do not ask about it; just note in the question
preamble that it will always be available.

For the remaining candidates (up to 8), use a single AskUserQuestion with batched multi-select
questions — up to 4 agents per question, up to 4 questions total. This ensures every agent
is explicitly listed, not hidden behind a vague "Other".

- Each question: `multiSelect: true`, up to 4 options
- Group by domain for the question label (e.g., "Backend/data agents", "Frontend/UX agents")
- AskUserQuestion cannot pre-select; instead put candidates that match detected signals first
  and mark them "(Recommended)"
- **Ask this agent batch in its own AskUserQuestion call, and nothing else in it.** Never add
  the spec directory, roadmap, template, worktree, guardrails or sharing questions to it: those
  are asked later (Step 4), one AskUserQuestion call each, only after this one returns. Merged
  calls leave the user with "you haven't answered all questions" for a question they never saw.
- Answers must not be required: a multi-select left empty means "none of these". If a
  question is reported as unanswered, treat it as none selected and carry on; never stall.

**Suggested groupings** (only include groups with ≥1 detected candidate):
- Group A ("Backend / data"): backend-dev, database-dev, api-designer, devops
- Group B ("Frontend / domain"): frontend-dev, ux-designer, game-engine-dev, game-designer

Example for a full-stack game project (8 candidates → 2 questions):
- Question 1 (multiSelect): "Backend/data agents" — options: [backend-dev, database-dev, api-designer, devops]
- Question 2 (multiSelect): "Frontend/domain agents" — options: [frontend-dev, ux-designer, game-engine-dev, game-designer]

Example for a simple API project (3 candidates → 1 question):
- Question 1 (multiSelect): "Review agents — select relevant" — options: [backend-dev, database-dev, api-designer]

Note in the preamble: "I detected [summarize stack in 1 line]. `qa-engineer` will always be
included. Select additional agents for this project:"

### Step 3: Generate Agent Files

For each confirmed agent, check if `.claude/agents/{name}.md` already exists.
- Skip if it exists AND `replaceAgents` is not set
- Otherwise generate it

To generate an agent file, write `.claude/agents/{name}.md` with this structure:

```markdown
---
name: {agent-name}
description: Research & review of {focus area} — {3-5 concrete topics}. {Optional routing hint: either "Use as the {security|data|api|concurrency} lens" if this agent covers one of the four lenses in wf-design/references/critic-lenses.md, or a boundary against the agent it is most often confused with, e.g. "Not domain modelling".}
tools: Read, Glob, Grep
model: sonnet
---

# {Agent Role} Review Agent

Answer research questions and review design docs for {focus area} in this project.

## Project Context

{Summarize the relevant tech stack for this agent — e.g. for backend-dev: "Spring Boot 3.x,
Java 25, NATS messaging, PostgreSQL" or for frontend-dev: "React 18, TypeScript, Vite".
Pull from what you detected in Step 1. If CLAUDE.md exists, pull the most relevant
conventions for this agent's domain.}

## Focus Areas

{List 4-6 specific things this agent should check, tailored to the detected stack.
Examples for backend-dev in a Spring Boot project:
- Service layer design and transaction boundaries
- REST API contract correctness
- Spring patterns (constructor injection, @Transactional, etc.)
- Error handling and HTTP status codes
- Security (JWT validation, input sanitization)}

## Key Patterns to Enforce

{List 3-5 project-specific patterns from CLAUDE.md that this agent should watch for,
or generic best practices for the stack if CLAUDE.md is absent.

Express each as a **concrete smell test the agent must actively flag** — a detectable
anti-pattern phrased so it can be spotted and called out (e.g. "X that does A then B"),
not an aspirational statement the reviewer can rationalize around. A principle the reviewer
can talk itself past is not a gate.}

## Review Process

1. Read the brief. A brief leading with `Question:` is research; one leading with `Doc:` is
   a review, possibly with a lens checklist.
2. Read the doc or the code in scope.
3. For a research question, answer it; use the focus areas and key patterns above only to
   interpret what you find, not to audit beyond the question. For a review, check against
   your focus areas and the key patterns above.
4. Report in the format the brief asks for.

## Output Format

Use the format the brief asks for. If it gives none:

- **Research question:** Answer (1-3 sentences), Evidence (`file:line` for each claim),
  Inferred, not seen (anything you concluded without direct evidence), Not found (what you
  looked for and could not locate). Never fill a gap with a plausible guess.
- **Review:** findings grouped by severity (Blocker / Major / Minor / Nit), each with what, a
  concrete failure scenario, and evidence (doc section or `file:line`). Report nothing for
  areas that are sound.

<!-- wf-init template: {plugin version from phiwer/.claude-plugin/plugin.json} -->
```

Everything from `## Review Process` to the trailing `<!-- wf-init template: ... -->` comment is
the **fixed zone**: verbatim boilerplate, identical in every project, written exactly as above
with no per-project wording. Everything before it — description, Project Context, Focus Areas,
Key Patterns — is the **custom zone**, which is project-specific from the moment it is written.
Step 3U relies on that split.

Generate content for each agent using what you know about the detected stack and any
conventions in CLAUDE.md. Make the agent content specific to this project's tech stack,
not generic boilerplate.

The descriptions are how `/wf-design` picks between these agents, so make them discriminating.
`references/critic-lenses.md` in `wf-design` defines four lenses — security, data, api and
concurrency — and a project agent may stand in for a lens critic when it covers the same risk.
Work out which agent covers each lens and say so in that agent's description; a lens with no
claimant silently falls back to the general critic, which carries no project context. Where a
lens does not apply to this project, leave it unclaimed rather than forcing a fit.

### Step 3U: Upgrade Existing Agents (upgradeOnly only)

Run this only when `upgradeOnly` is set. It refreshes generated boilerplate and **never
rewrites project-specific content** — the whole point is that an upgrade is safe to run on
agents someone has spent months tuning.

For each `.claude/agents/*.md` (every file, not just ones this plugin generated):

1. **Locate the fixed zone**: from the line `## Review Process` to end of file. If the file has
   no `## Review Process` heading, it was not generated from this template — leave it entirely
   alone and list it under "Skipped" in the report. Never guess at a boundary.
2. **Read the stamp**, if present: the trailing `<!-- wf-init template: X.Y.Z -->` comment. A
   file with no stamp predates stamping; treat its vintage as unknown and carry on.
3. **Compare** the file's fixed zone against the Step 3 template's fixed zone. If they already
   match byte for byte (stamp aside), record "already current" and change nothing.
4. **Replace** the fixed zone with the Step 3 template's version, stamped with this plugin's
   version. Preserve everything above `## Review Process` byte for byte — frontmatter,
   description, Project Context, Focus Areas, Key Patterns. Do not reflow, reword or reorder
   any of it, even if it looks stale or inconsistent with the current template's guidance.

Then **report, without editing**, on the custom zone. These are findings for the user to act on,
not changes to make:

- A `description` that does not start with `Research & review of` — it predates the dual-mode
  wording and may not route correctly.
- Any of the four lenses in `wf-design/references/critic-lenses.md` (security, data, api,
  concurrency) that no agent's description claims.
- An agent with no `.claude/context/{name}.md` companion, or a Project Context section with no
  "For compact project-convention reference" line, when `.claude/context/` exists.

Output a table: agent | fixed zone (upgraded from X / already current / skipped) | findings.
Then state plainly that custom-zone findings were reported only, and that fixing one is an
ordinary edit the user can ask for.

Continue with Step 5 (permissions) and Step 6 (context excerpts), both of which are already
idempotent. Skip Step 4 except the Jira offer (4J) described in Step 0 — `project-config.json` is the user's,
and an upgrade must not reset paths they chose, so only the `jira` key may be added.

### Step 4: Write Project Config

Ask the user to confirm the spec directory. **Every question in this step is its own
AskUserQuestion call, asked one after another, never batched with another question:**

Use AskUserQuestion:
- header: "Spec directory"
- question: "Where should specs go?"
- option1: label="docs/specs (Recommended)", description="Each spec goes in a folder per ticket prefix, e.g. docs/specs/tra/tra-1544-short-name.md, and the token ledger is one file per ticket in docs/specs/token-ledger/"
- option2: label="Custom path", description="Enter another directory"

Note whether `{specDir}` exists; if not, it will be created by the first `/wf-design`.

**Roadmap file (optional).** Projects that track tickets in an issue tracker (Jira, GitHub
Issues) have no roadmap file; projects without one may keep their board in the repo. Look for
one at the repo root: `ROADMAP.md`, `BACKLOG.md`, `TODO.md`.
- None found: don't ask, and leave `roadmapFile` out of the config.
- Found: use AskUserQuestion (header "Roadmap"): "Use {file} as the roadmap? /wf-design reads
  a ticket's entry from it and /wf-close marks the ticket complete in it." Options:
  "Yes, use {file} (Recommended)" and "No, tickets live in an issue tracker". Set
  `roadmapFile` only on yes.

Then ask whether specs are kept after a ticket closes:

Use AskUserQuestion:
- header: "Keep specs?"
- question: "Should /wf-close keep a ticket's spec in the repo, or delete it once the ticket is closed? Deleting suits repos that don't want specs at all; the retrospective and rule updates are still harvested first, and git history keeps the file."
- option1: label="Keep specs (Recommended)", description="The spec stays in {specDir} as history; later /wf-design sessions read it"
- option2: label="Delete on close", description="/wf-close deletes the spec (and its assets folder) after harvesting it; only the token ledger remains"

Set `deleteSpecOnClose` to `true` only for "Delete on close"; otherwise omit the key.

Then ask about the design doc template:

The plugin bundles three templates (in `/wf-design`'s `references/templates/`). Recommend one
from Step 1:
- `frontend` when the project is mainly a web frontend (Angular, React, Vue, Svelte… in
  `package.json`), even if it also has a small server for serving it.
- `ddd-hexagonal` only when the code shows DDD with ports and adapters: packages or folders
  named like `domain`, `application`/`port`, `adapter`/`infrastructure`; aggregates or
  invariants in `CLAUDE.md` or `.claude/rules/`; architecture tests such as ArchUnit. A plain
  layered backend (controller → service → repository) is **not** this; recommend `default`.
- `default` otherwise, or when unsure.

Use AskUserQuestion, putting the recommended option first with "(Recommended)" after its label:
- header: "Doc template"
- question: "Which design doc template should /wf-design use? (A project template must keep the frontmatter, Gates, Alternatives, Implementation with Chunk progress, and As-built. /wf-design adds Architecture decision and C4 diagrams if they are missing.)"
- option: label="Default", description="Generic template for any project: problem, context, plan, alternatives, chunks, verification"
- option: label="Frontend", description="Adds UI states, components, state and data flow, backend contract, routing and access, translations, accessibility"
- option: label="DDD / hexagonal backend", description="Only for backends built with DDD and ports and adapters. Adds domain language, aggregates and invariants, transaction boundary, ports, failure semantics"
- option: label="Project template", description="Give a path to your own template file in the repo"

Set `designTemplate` to `default`, `frontend` or `ddd-hexagonal`, or to the path the user gives.

Then ask about git worktrees:

Use AskUserQuestion:
- header: "Git worktrees?"
- question: "Isolate each feature in its own git worktree for parallel development? Uses Claude Code's native worktree mechanism (EnterWorktree) — creates each feature's worktree at .claude/worktrees/{feature-id}/ and blocks accidental edits to the main checkout while working in one. Location and base-branch behavior are configured at the Claude Code level (worktree.baseRef in settings.json, or a WorktreeCreate hook for a custom location), not by this plugin."
- option1: label="Yes — enable worktrees", description="Each feature gets an isolated native worktree from /wf-design onward"
- option2: label="No — skip", description="Work on one feature at a time in the main checkout"

Set `worktreesEnabled` to `true` or `false` accordingly.

Then ask about guardrails (full setup only; this step is skipped in `upgradeOnly` mode, and
existing projects add the file by hand from the README example). Guardrails are deterministic
checks that `/wf-build` runs on every chunk before it commits; the rules are in
`{SKILL_DIR}/../../references/guardrails.md` (read it first if the user says yes).

If `.claude/guardrails.json` already exists, do not ask: say it exists, leave it untouched and
count its `checks` for Step 7.
Otherwise use AskUserQuestion:
- header: "Guardrails?"
- question: "Run deterministic guardrails on every chunk in /wf-build? A committed .claude/guardrails.json lists check commands (compile, architecture tests, tests) and protected paths. /wf-build runs them after each implementer, retries a failing chunk up to maxAttempts times and does not commit it until they pass. Chunks are then built one at a time."
- option1: label="Yes — write .claude/guardrails.json", description="Shared with the team; active once committed"
- option2: label="No — skip", description="No guardrails; /wf-build reviews and commits as before"

On yes:
1. Propose the checks: from the test and static-analysis commands in `CLAUDE.md` and the build
   tool detected in Step 1, choose a short list ordered cheapest first (compile, then
   architecture or lint, then tests), each with an `id`, the `run` command and a `timeoutSec`.
   This is your judgment, not a fixed mapping. With no command found, propose `[]`.
2. Show the proposed `checks` to the user and let them confirm or edit the list
   (AskUserQuestion, header "Guardrail checks": "Use these checks?" with options "Use them" and
   "Edit them"; on edit, take the user's list).
3. Write `.claude/guardrails.json` (never overwrite an existing file):
   ```json
   {
     "version": 1,
     "maxAttempts": 3,
     "checks": [{"id": "{id}", "run": "{command}", "timeoutSec": {seconds}}],
     "protectedPaths": ["CLAUDE.md", "AGENTS.md", ".claude/rules/**", ".claude/checks/**"],
     "growOnlyPaths": ["{globs of the test files}"]
   }
   ```
   Add to `protectedPaths` what the project has of these: architecture tests and their config (such
   as `**/archunit.properties` and `**/archunit_ignore_patterns.txt`), the ADR folder, and the build files. Put a
   store of frozen violations in `shrinkOnlyPaths`. Show the user the paths before you write the file.
4. **Docs check.** Offer it with the checks of item 2, as `docs`, first in the list: it keeps `AGENTS.md` short and
   its links alive, checks the ADRs, and finds finished specs that were not archived. On yes, copy
   `{SKILL_DIR}/../../scripts/check-docs.py` to `.claude/checks/check-docs.py` (CI has no plugin) and use
   `python3 .claude/checks/check-docs.py`, with `--adr-dir <folder>` if the project has ADRs, and
   `--spec-dir {specDir}` unless specs are deleted on close or kept out of git. Run it once. If it finds
   problems, show them and let the user choose between fixing them now and leaving the check out for now:
   with an old problem in it, every build would fail. Finished specs outside the archive are fixed with
   `python3 "{SKILL_DIR}/../../scripts/archive-spec.py" --all --spec-dir "{specDir}"`. Tell the user to commit
   that as its own change, when no open branch still edits those specs.
5. Tell the user that guardrails become active once the file is committed, and that CI should
   run the same commands and protect the same paths.

Remember `guardrailChecks` (the number of checks written, or "not configured") for Step 7; in
`upgradeOnly` mode take it from an existing `.claude/guardrails.json`, if any. Do
not store anything about guardrails in `project-config.json`. In `localOnly` mode,
`.claude/guardrails.json` is not added to the exclude file: it only takes effect when committed.

Then ask whether the workflow files are shared with the team:

Use AskUserQuestion:
- header: "Share files?"
- question: "Should the workflow files be committed for your teammates, or stay local to your clone? Agents in `.claude/agents/` load in every Claude Code session in the repo, so committing them adds them for everyone."
- option1: label="Local only (Recommended when colleagues don't use this workflow)", description="Hide agents, context excerpts, config, specs and a project template via .git/info/exclude (per clone, no shared file touched). Nothing shows in git status."
- option2: label="Share with the team", description="Agents, context and specs can be committed; only .claude/workflow/ is added to .gitignore"

Set `localOnly` to `true` or `false`. Do not store it in `project-config.json`.

**agy (optional).** Only when `command -v agy` succeeds and the config has no `agy` block: AskUserQuestion,
header "agy", question "Let Google's Antigravity CLI review next to Claude? It sends your code and specs to
Google, so your organization must allow that. It can only read." Options: "No (Recommended to start
without)" and "Yes, alongside the code reviewer and the critic". On yes, write
`"agy": {"roles": {"code-reviewer": "alongside", "critic": "alongside"}}` into the config; on no, leave
the key out. Never ask when `agy` is not installed.

#### Step 4J: Jira (last question of Step 4)

Lets the workflow talk to Jira through an MCP server the project chooses. The shared rules, the
`jira` config schema and the seven operations are in `{SKILL_DIR}/../../references/jira.md`
(sections `Config schema`, `Operations`, `Tool loading`); read it first. Each question below is
its own AskUserQuestion call.

Re-runs: "Re-run full setup" and "Add missing agents only" run 4J, pre-filled from an existing
`jira` block (offer its values as the recommended options) and re-verified in step 5 below. In
`upgradeOnly` mode 4J runs only when `jira` is absent (see Step 0).

1. **Use Jira?** (header "Jira"): "Should the workflow move Jira tickets to In Progress and In
   Review, and post one closing comment?" Options: "Yes" and "No (Recommended when you don't use Jira)". No: omit the `jira`
   block (on a re-run, drop an existing one only after the user confirms) and skip the rest of 4J.
2. **Discover servers.** `ToolSearch` with keywords `jira issue transition comment`. Group the
   results by their `mcp__<server>__` prefix and offer the servers found plus "Other / not
   listed". If the chosen server exposes only `authenticate` / `complete_authentication` tools,
   run that flow, then search again; if the flow fails, tell the user to authenticate via `/mcp`
   and retry. `mcpServer` is the prefix taken from the discovered tool names, never what the user
   typed (a name with `.` or a space appears with `_` in tool names).
3. **Details.** Ask, one call each: site URL, board URL (optional, informational), project key,
   issue type (default `Task`). Status names default to `In Progress` and `In Review`; they are
   adjusted at run time when the Jira workflow differs (`Transition by name` in `jira.md`).
4. **Map operations to tools.** Five operations are required: `getProject`, `getIssue`, `listTransitions`,
   `transition` and `addComment`. Two are optional: `createIssue` and `updateIssue`. Ask one question about the
   optional two: "Should `/wf-design` offer to create a missing ticket, and to improve a ticket's title or
   description? Nothing changes without your yes." Options: "Yes" and "No". When they are mapped already in an
   existing `jira` block, "Yes" is the recommended option. On no, leave both out of `tools`, also when they were there.
   `ToolSearch` `select:` the shortlisted tool names to read their schemas, then map each operation that is wanted to
   exactly one tool, stored as the full `mcp__<server>__<tool>` name. Ask the user when several candidates fit. Record
   `cloudId` if the server has a discovery tool for it (call it) and needs it on calls. If a required operation has no
   tool, refuse to enable Jira: say which one is missing and go to step 5's failure options. If an optional one has no
   tool, say which one is missing and go on without it.
5. **Verify.** Call `getProject(projectKey)` (pass `cloudId` when set); on success also check that
   `issueType` exists if the server can list issue types. Success: `enabled: true`. Failure: show
   the error and ask: retry / change server / save with `enabled: false`.
6. The `mcp__<server>` allow rule is added in Step 5 and the Jira line printed in Step 7.

Write `.claude/workflow/project-config.json`:
```json
{
  "specDir": "{specDir}",
  "designTemplate": "{default | frontend | ddd-hexagonal | path}",
  "roadmapFile": "{path, only if the user chose one; otherwise omit the key}",
  "deleteSpecOnClose": {true, only if the user chose it; otherwise omit the key},
  "worktreesEnabled": {true or false},
  "agy": {the block, only if the user said yes; otherwise omit the key},
  "jira": {the block from Step 4J, in the schema of references/jira.md; omit the key if the user said no}
}
```

Then keep the right files out of git. `.claude/workflow/` holds machine-local config
(`project-config.json`) and transient per-feature state (`{FEATURE-ID}-context.json`), so it is
never shared. Run `git rev-parse --is-inside-work-tree 2>/dev/null` first; if it does not print
`true`, skip this.

**`localOnly` is false:**
1. Read `.gitignore` at the repo root (or start empty if absent).
2. If no existing line matches `.claude/workflow/` (or a broader `.claude/` ignore that already
   covers it), append `.claude/workflow/` on its own line. Do not duplicate an entry or remove
   or reorder existing lines.

**`localOnly` is true:** do not touch `.gitignore`. Append to the local exclude file
(`git rev-parse --git-path info/exclude`; it is per clone and never pushed), skipping lines
already present:
- `.claude/workflow/`, `.claude/agents/`, `.claude/context/`
- `{specDir}/` (and, if `{specDir}` is a path inside the repo, nothing else for specs)
- `{discoveryDir}/` (`discoveryDir` from the config, default `docs/discovery/`), where
  `/wf-discover` writes its docs and diagrams
- the project template's path, if `designTemplate` is a path inside the repo
Then run `git status --short` and tell the user what is still visible. Exclude rules do not
hide files that are already tracked, so report any workflow file git already tracks instead of
claiming it is hidden. Also tell the user the agents still load in their own sessions in this
repo; only teammates are unaffected.

### Step 4b: Move specs to the per-prefix layout

Before 2.5, specs went into a flat `designDir` (default `docs/design`). Now each lives in
`{specDir}/{prefix}/`, where `{prefix}` is the ticket ID's part before the first `-`,
lowercased (`TRA-1544` → `tra`). Runs in every mode, including the agent upgrade.

1. `{legacyDocDir}` = the config's `designDir` if set, else `docs/design`. If it does not
   exist, or is the same folder as `{specDir}`, skip this step.
2. Specs are the `{legacyDocDir}/*.md` files whose frontmatter has a `ticket:`. Leave every
   other file (templates, notes) where it is, and list them for the user.
3. Leave specs of tickets still in flight: those with a context file in (`{GIT_MAIN_ROOT}` =
   `git worktree list 2>/dev/null | head -1 | awk '{print $1}'`)
   `{GIT_MAIN_ROOT}/.claude/workflow/` or `{GIT_MAIN_ROOT}/.claude/worktrees/*/.claude/workflow/`.
   `/wf-close` moves each one when its ticket closes.
4. If any specs remain to move, use AskUserQuestion:
   - header: "Move specs"
   - question: "Found {n} specs in {legacyDocDir}. Move them to {specDir}/<ticket prefix>/, e.g.
     {specDir}/tra/tra-1544-short-name.md? ({m} in-flight tickets stay until /wf-close.)"
   - option1: label="Move them (Recommended)", description="git mv for tracked files, mv for untracked ones, including each ticket's -assets folder. Nothing is committed."
   - option2: label="Leave them", description="They are still found where they are; /wf-init asks again next time"
5. On "Move them": move each spec and its `{ticket-lower}-assets/` folder to
   `{specDir}/{prefix}/`, with `git mv` if tracked, else `mv`. Then find links to the old
   paths in Markdown files (`CLAUDE.md`, `.claude/rules/`, other specs; relative links too,
   searching by file name) and update them. Do not commit; list what moved and which links
   changed, and tell the user to commit it as its own change.

### Step 5: Write Skill Permissions

Update `.claude/settings.local.json` to allow all `wf-*` skills to run without permission
prompts. If the file does not exist, create it.

Read the file (or start with `{"permissions": {"allow": [], "deny": []}}` if absent). Add
each of these entries to the `allow` array if not already present:

```
"Skill(wf-init)"
"Skill(wf-discover)"
"Skill(wf-design)"
"Skill(wf-build)"
"Skill(wf-close)"
"Skill(wf-clear-context)"
```

If a `jira` block with `enabled: true` was saved in Step 4J, also add `"mcp__{server}"` (matches every tool of that
server; `{server}` is `jira.mcpServer`, the prefix from the discovered tool names) to `allow`, even
in local-only mode (this file is already local). A user who skips this step gets ordinary
permission prompts for the Jira tools.

Write the updated file. Do not remove any existing entries.

### Step 5b: Working Agreement in CLAUDE.md

Check whether `CLAUDE.md` already has a "Working agreement" section. If not, use
AskUserQuestion (header: "Working rules") to offer appending this block (append only; never
overwrite or reorder existing content):

```markdown
## Working agreement
- Design before implementation. For anything beyond a small, obvious, reversible change,
  use /wf-design; don't write or edit code until the user approves the design.
- Your value is finding what I've missed. Before agreeing with a claim or proposal, state the
  strongest objection to it. If there is none worth raising, say so briefly and move on.
- When unsure how the system works, say so, then read the code or dispatch a researcher.
  Never guess about existing behaviour.
- Before editing, name the files you intend to change and why.
- The design doc is the source of truth and the recovery point. Keep it current as decisions
  are made; if this session is lost, a fresh one must be able to resume from the doc alone.
```

### Step 6: Create Context Excerpts

Read `CLAUDE.md` **and** every file matching `.claude/rules/*.md` — a project may have split
path-scoped rule content out of CLAUDE.md (see its own Overview table, if present, for whether
it does this), and excerpts must draw from wherever the substantive rules actually live, not
just the root file. If neither source has more than 100 lines combined, skip this step — the
agent files already inline sufficient context.

Otherwise:

1. For each agent file in `.claude/agents/` (not just agents created in this run), create
   or overwrite `.claude/context/{agent-name}.md` with only the sections most relevant to
   that agent's domain, drawn from CLAUDE.md and `.claude/rules/*.md` combined. Always
   regenerate — even for existing agents that were not replaced — so excerpts stay current as
   the rule content accumulates conventions over time.

   - `backend-dev.md` — API patterns, service layer conventions, async pipelines, DB patterns, Spring patterns
   - `frontend-dev.md` — React/TypeScript conventions, component patterns, test patterns, UI conventions
   - `database-dev.md` — Schema conventions, migration patterns, JSONB usage, index patterns
   - `api-designer.md` — HTTP semantics, endpoint naming, auth patterns, error handling
   - `game-engine-dev.md` — Game loop, tick system, action/system patterns, lazy evaluation
   - `game-designer.md` — Game mechanics formulas, balance constants, rule references
   - `devops.md` — Deployment patterns, CI/CD, health checks, config management
   - `ux-designer.md` — UI/UX patterns, accessibility, responsive design, user flows
   - `qa-engineer.md` — Test patterns, integration test setup, test isolation, coverage targets

   Extract verbatim relevant sections — including a worked example's content if the rule file
   only links to one under `docs/architecture/examples/`, since the excerpt should be
   self-contained for the agent reading it. Keep each excerpt under 200 lines.

2. For each agent file **newly created** in Step 3, append this line to its
   "## Project Context" section:
   > For compact project-convention reference, read `.claude/context/{name}.md`.
   Skip this for existing agents — they already have the line.

### Step 7: Output Summary

In `upgradeOnly` mode, display the Step 3U table instead of the block below, followed by the
Config and Available commands sections, and note that `project-config.json` was left as it was.

Otherwise display:

```
## Workflow initialized for {project name or directory}

### Agents created
{list each .claude/agents/{name}.md created or skipped}

### Config
- Sharing: {local only (via .git/info/exclude) | shared via git}
- Spec directory: {specDir} (specs in {specDir}/<ticket prefix>/)
- Discovery directory: {discoveryDir, default docs/discovery}
- Design doc template: {designTemplate}
- Roadmap file: {roadmapFile, or "none"}
- Specs on close: {deleted by /wf-close | kept}
- Jira: {enabled via {mcpServer}, project {projectKey} | disabled | not used}
- Guardrails: {configured (.claude/guardrails.json, {N} checks; active once committed) | not configured}
- Token ledger: {specDir}/token-ledger/{TICKET}.csv (created on the first /wf-design — commit it like
  any other file; it's the only durable, structured, cross-feature record of what each phase
  cost and who ran it, unlike the per-feature context.json which is gitignored and deleted by
  /wf-close)

### Available commands
- /wf-discover          Explore and communicate an idea with diagrams, ending in tasks (optional, before /wf-design)
- /wf-design            Plan a ticket (default) — design doc, goldfish test, critic, your approval
- /wf-build             Implement the approved doc chunk by chunk (fresh session)
- /wf-close             Verify against the doc, as-built, retrospective, rule updates, token totals
- /wf-clear-context     Clear workflow context to start fresh
```

If neither `CLAUDE.md` nor `AGENTS.md` exists, or they name no build and test commands, also display:

```
⚠️  No project instructions for agents

Agents were created with inferred tech-stack content rather than project-specific
conventions. To get the most out of research and review, create an AGENTS.md (under 200 lines, only what
an agent can't see from the code) and a CLAUDE.md whose first line is @AGENTS.md, with at minimum:

  - Build and test commands
  - One sentence on what the project is, and where its ADRs are
  - Conventions that no linter or test enforces

Then re-run /wf-init and select "Re-run full setup" to regenerate agents with
project-specific context and refresh the .claude/context/ excerpts.
```
