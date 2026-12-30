---
name: wf-init
description: Initialize or upgrade the feature workflow for a project — detects tech stack, proposes review agents (asks user to confirm), creates agent files and project-config.json. Re-run after a plugin update to refresh generated agents to the current template and, with your consent, retire old config keys, without touching project-specific content.
allowed-tools: Read, Glob, Grep, Bash, Write, AskUserQuestion, ToolSearch
model: sonnet
---

# Workflow Init: Bootstrap Project Workflow

Set up the feature workflow for this project by detecting the tech stack, proposing
appropriate project agents, and creating the necessary config files. The default flow is
`/wf-design` → `factory approve` → `factory build` → `factory close` (design-first,
Elephant-Goldfish), each ticket on its own branch from `factory start <ID>`: by default in the
developer's own checkout, which it switches to that branch, and in a worktree of its own on request.
`factory` is a command-line tool, installed separately, that the user runs in a terminal. The plugin
ships its own researcher, goldfish, critic and code-reviewer agents, so the project agents created
here are domain specialists that `/wf-design` can call on for research and review.

## Instructions

### Step 0: Check for Existing Setup

1. Check if `.claude/workflow/project-config.json` exists
2. Check if `.claude/agents/` directory has any `.md` files

**If `.claude/agents/` has files** — whether or not the config exists — the project has agents
worth protecting, so never fall through to a silent full setup. Ask first.

`.claude/workflow/` is git-ignored, so a fresh clone or a new git worktree has the agents but
no `project-config.json`. Gating on both would make the upgrade option unreachable exactly
where this plugin expects you to work, and would regenerate tuned agents without asking. The
upgrade works without `project-config.json`; when the file exists, Steps 4U and 4J read it and change
only the keys named there, each with the user's consent.

- Use AskUserQuestion. If the config is missing, say so in the question text and note that
  "Re-run full setup" will recreate it:
  - header: "Already configured"
  - question: "This project already has agents{, but no project-config.json (normal in a fresh clone or worktree)}. What would you like to do?"
  - option1: label="Upgrade agents to current template", description="Refresh the generated boilerplate in existing agents to this plugin version, and offer to update retired config keys. Project-specific content is never rewritten."
  - option2: label="Add missing agents only", description="Keep existing agents, generate any that are missing"
  - option3: label="Re-run full setup", description="Regenerate all agents and overwrite project-config.json"
  - option4: label="Cancel", description="Exit without changes"
- Exit if user selects "Cancel"
- If only `project-config.json` is missing and the user picks an option other than "Re-run full
  setup", carry on without it: Step 4 writes it if absent, and Step 3U does not need it.
- Set a flag `replaceAgents=true` if user selects "Re-run full setup"
- Set a flag `upgradeOnly=true` if user selects "Upgrade agents to current template". In that
  case **skip Steps 1, 2 and 3** (no stack detection, no agent proposal, no generation — the
  agent roster is whatever the project already has) and run Step 0b, then Step 3U, Step 4U and
  Step 4b, then continue from Step 5. `project-config.json` keeps every path and choice in it. With
  consent, an upgrade may only remove retired keys and add `lensFile` (Step 4U), and add `jira`: if
  the file exists and has no `jira` block, offer Step 4J once (a first question "Use Jira?"; on no,
  change nothing) and, on a verified setup, add only that block.

### Step 0b: Check the Factory

Run `factory --version`. It prints `factory <x.y.z> (<commit>), spec format <n>`, and more. Version
0.14.0 or later is needed.
- **Command missing:** print the install lines, `uv tool install
  git+https://github.com/phiwer/claude-workflow`, and `uv tool update-shell` if uv warns about the
  `PATH`. In `upgradeOnly` mode, stop here, before anything has changed. In the other modes go on,
  and repeat the lines in Step 7: `/wf-design` needs the factory for medium and large tickets.
- **Version below 0.14.0:** print `uv tool upgrade phiwer-factory` and stop, in every mode.

### Step 1: Detect Tech Stack

In this skill, "the rule file" is the root's `AGENTS.md`, or its `CLAUDE.md` when there is no
`AGENTS.md`. Where a folder has an `AGENTS.md`, a `CLAUDE.md` beside it does not hold.

Read as many of these as exist (use Glob and Read in parallel):

- `package.json` — Node/TypeScript stack, frontend framework, scripts
- `pom.xml` — Java/Maven, Spring Boot version
- `build.gradle` or `build.gradle.kts` — Java/Gradle
- `requirements.txt` or `pyproject.toml` — Python stack
- `go.mod` — Go
- `Cargo.toml` — Rust
- the rule file — Project-specific conventions and patterns
- `README.md` — High-level project description

Also glob to confirm languages present:
- `find . -name "*.java" -not -path "*/target/*" | head -5`
- `find . -name "*.ts" -not -path "*/node_modules/*" | head -5`
- `find . -name "*.py" | head -5`
- `find . -name "*.go" | head -5`

Note frameworks detected (Spring Boot, React, FastAPI, Django, Express, Vue, etc.).
Note if this is a game project (look for: tick, game loop, mechanics, combat, etc. in the rule file or README).

### Step 2: Propose Agents to User

Based on the detected tech stack, build a candidate agent list. Show only agents that are
relevant — don't list all 9 for a simple single-language project.

**Candidate signals**:
- `backend-dev` — Java/Spring, Python/FastAPI, Node/Express, Go, Rust server code
- `frontend-dev` — React, Vue, Angular, `.tsx`/`.jsx` files, TypeScript frontend
- `database-dev` — SQL migration files (Flyway, Alembic, etc.), ORM config, schema files
- `api-designer` — REST controllers, OpenAPI/Swagger, HTTP endpoint definitions
- `game-engine-dev` — Game loop, tick system, game mechanics (in the rule file or README)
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
  the spec directory, roadmap, template, guardrails or sharing questions to it: those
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
description: Research & review of {focus area} — {3-5 concrete topics}. {Optional routing hint: either "Use as the {security|data|api|concurrency|ddd-hexagonal|frontend} lens" if this agent covers one of the six lenses in wf-design/references/critic-lenses.md, or a boundary against the agent it is most often confused with, e.g. "Not domain modelling".}
tools: Read, Glob, Grep
model: sonnet
---

# {Agent Role} Review Agent

Answer research questions and review design docs for {focus area} in this project.

## Project Context

{Summarize the relevant tech stack for this agent — e.g. for backend-dev: "Spring Boot 3.x,
Java 25, NATS messaging, PostgreSQL" or for frontend-dev: "React 18, TypeScript, Vite".
Pull from what you detected in Step 1. If the rule file exists, pull the most relevant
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

{List 3-5 project-specific patterns from the rule file that this agent should watch for,
or generic best practices for the stack if there is no rule file.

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
conventions in the rule file. Make the agent content specific to this project's tech stack,
not generic boilerplate.

The descriptions are how `/wf-design` picks between these agents, so make them discriminating.
`references/critic-lenses.md` in `wf-design` defines six lenses — security, data, api, concurrency,
ddd-hexagonal and frontend — and a project agent may stand in for a lens critic when it covers the same risk.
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
- Any of the six lenses in `wf-design/references/critic-lenses.md` (security, data, api,
  concurrency, ddd-hexagonal, frontend) that applies to this project and that no agent's description
  claims.
- An agent with no `.claude/context/{name}.md` companion, or a Project Context section with no
  "For compact project-convention reference" line, when `.claude/context/` exists.

Output a table: agent | fixed zone (upgraded from X / already current / skipped) | findings.
Then state plainly that custom-zone findings were reported only, and that fixing one is an
ordinary edit the user can ask for.

Continue with Step 4U (config), Step 4b (spec layout), Step 5 (permissions) and Step 6 (context
excerpts), all of which can be repeated safely. Skip Step 4 except the parts that Step 4U names and
the Jira offer (4J) described in Step 0: `project-config.json` is the user's, and an upgrade must not
reset paths they chose.

### Step 4: Write Project Config

Ask the user to confirm the spec directory. **Every question in this step is its own
AskUserQuestion call, asked one after another, never batched with another question:**

Use AskUserQuestion:
- header: "Spec directory"
- question: "Where should specs go?"
- option1: label="docs/specs (Recommended)", description="Each spec goes in a folder per ticket prefix, e.g. docs/specs/tra/tra-1544-short-name.v1.md, and the token ledger is one file per ticket in docs/specs/token-ledger/"
- option2: label="Custom path", description="Enter another directory"

Note whether `{specDir}` exists; if not, it will be created by the first `/wf-design`.

**The factory's `specDir`.** The factory does not read `project-config.json`. It takes `specDir` from
`.factory/config.json`, default `docs/specs`. If that differs from `{specDir}`, use AskUserQuestion
(header "Factory config"): "The factory looks for specs in {factory's specDir}. Write {specDir} to
.factory/config.json?" with "Yes (Recommended)" and "No, I will do it myself". On yes, write
`{"version": 1, "specDir": "{specDir}"}`, or set only that key in an existing file. Tell the user to
commit it before the first `/wf-design`, which stops as long as the two differ: the build refuses an
uncommitted file like this one, and so does `factory start`, because switching the checkout to a
ticket's branch needs a tree without uncommitted files, and a new worktree would not have it.

**Roadmap file (optional).** Projects that track tickets in an issue tracker (Jira, GitHub
Issues) have no roadmap file; projects without one may keep their board in the repo. Look for
one at the repo root: `ROADMAP.md`, `BACKLOG.md`, `TODO.md`.
- None found: don't ask, and leave `roadmapFile` out of the config.
- Found: use AskUserQuestion (header "Roadmap"): "Use {file} as the roadmap? /wf-design reads
  a ticket's entry from it and the close session of factory close marks the ticket complete in it." Options:
  "Yes, use {file} (Recommended)" and "No, tickets live in an issue tracker". Set
  `roadmapFile` only on yes.

Then ask about a lens file:

`/wf-design` can add **lens critics** to the review of a design, each with a checklist for one kind
of risk. The plugin bundles six (security, data, api, concurrency, ddd-hexagonal, frontend). A project
can add its own in one file, in the form described under "Project lenses" in `/wf-design`'s
`references/critic-lenses.md`.

Use AskUserQuestion:
- header: "Lens file?"
- question: "Does this project have review questions of its own that /wf-design should offer as critic lenses, besides the six bundled ones? They live in one file in the repo."
- option1: label="No (Recommended)", description="Use the bundled lenses only; you can add a lens file later"
- option2: label="Yes, use a file", description="Give the path of the file, from the repo root"

On yes, set `lensFile` to that path. If the file does not exist, ask what the lenses should check,
draft the file in the form above, and write it once the user agrees. On no, omit the key.

Then ask about guardrails (in `upgradeOnly` mode, Step 4U decides whether to ask). Guardrails are
deterministic checks that `factory build` runs on every chunk before it commits; the rules are in
`{SKILL_DIR}/../../references/guardrails.md` (read it first if the user says yes).

If `.factory/guardrails.json` already exists, do not ask: say it exists, leave it untouched, count its
`checks` for Step 7, and if it is not in `HEAD`
(`git cat-file -e HEAD:.factory/guardrails.json` fails), tell the user to commit it. If it has no
`testPaths`, or an empty list, say that new checks are then not proved, and show the globs that step 1
below would propose, for the user to add and commit.
Otherwise use AskUserQuestion:
- header: "Guardrails?"
- question: "Write .factory/guardrails.json? factory build needs this file committed and does not run without it. It lists check commands (compile, architecture tests, tests). The factory runs the checks on every chunk, tries a failing chunk again up to maxAttempts times, and commits only what passes."
- option1: label="Yes — write .factory/guardrails.json (Recommended)", description="Shared with the team; active once committed. The list of checks may be empty."
- option2: label="No — skip", description="factory check, approve and build refuse until the file is committed"

On yes:
1. Propose the checks: from the test and static-analysis commands in the rule file and the build
   tool detected in Step 1, choose a short list ordered cheapest first (compile, then
   architecture or lint, then tests), each with an `id`, the `run` command and a `timeoutSec`.
   This is your judgment, not a fixed mapping. With no command found, offer
   `{"version": 1, "checks": []}`, which is valid and enough for a build.
   Together with the checks, propose `testPaths`: globs for the test files of the stack detected in
   Step 1, from where its tests actually are in the repo (for example `**/src/test/**` for Maven or
   Gradle, `tests/**` and `**/test_*.py` for Python, `**/*.test.ts` and `**/__tests__/**` for
   JavaScript or TypeScript, `**/*_test.go` for Go), with their fixtures and test data. The factory
   uses them to prove that each new check of a spec fails without the code of its chunk: every file
   that does not match is set back for that. A test file that no glob matches is set back with the
   code, and a glob that also matches code keeps that code in place, so both make a proof wrong. A
   project without tests gets no key; then there is no proof.
   For a check that covers only one part of the repo, such as the frontend's tests in `frontend/`, also
   propose `paths`: globs for every file it depends on, its build files and config included (for example
   `["frontend/**"]`). A build then leaves the check out after a chunk that changed none of those files, and
   runs it at the end. Say the warning of `guardrails.md` with it: a check gets `paths` only if it neither
   needs files that another check makes nor makes files that another check needs, such as a `compile` whose
   output the tests read. Propose no `paths` for such checks, nor for a check of the whole repo.
2. Show the proposed `checks`, their `paths` and `testPaths` to the user and let them confirm or edit them
   (AskUserQuestion, header "Guardrail checks": "Use these checks and test paths?" with options "Use
   them" and "Edit them"; on edit, take the user's lists).
3. Write `.factory/guardrails.json` (never overwrite an existing file):
   ```json
   {
     "version": 1,
     "maxAttempts": 3,
     "checks": [{"id": "{id}", "run": "{command}", "timeoutSec": {seconds}}],
     "testPaths": ["{glob}"]
   }
   ```
   A check with `paths` gets the key `"paths": ["{glob}"]`; the others have none. Leave the `testPaths`
   key out when the project has no tests. The file has no key
   `protectedPaths`: the factory always protects the rule files (`AGENTS.md`, `CLAUDE.md`) and
   every file under a `.claude` folder (`**/.claude/**`).
4. Tell the user to commit the file, since `factory build` reads it from `HEAD`, and that CI should
   run the same commands.

Remember `guardrailChecks` (the number of checks written, or "not configured") for Step 7; in
`upgradeOnly` mode take it from an existing `.factory/guardrails.json`, if any. Do
not store anything about guardrails in `project-config.json`. In `localOnly` mode,
`.factory/guardrails.json` is not added to the exclude file: it only takes effect when committed. The
same holds for `.factory/config.json`.

Then offer a setup script (in `upgradeOnly` mode, Step 4U decides whether to ask). A new worktree has
only the files that git tracks, so packages that the project installs inside its folder are missing
there. From factory 0.17.0, the key `setup` in `.factory/config.json` names a shell command that
`factory start` and `factory design` run in a ticket's worktree each time it is started, never in the
main checkout. The command has to be safe to run again. Remember `setup` for Step 7: the command, `none`
or `not needed`.

Make the offer only when all of these hold; otherwise say nothing about it:
- The project installs packages inside its folder, such as `node_modules` (npm, pnpm, yarn) or a
  virtual environment (`.venv`, uv, poetry). Maven, Gradle, Go and Cargo keep their packages outside
  the folder and need no offer: `setup` is `not needed`.
- `.factory/config.json` has no key `setup`. When it has one, `setup` is that command.
- The factory is installed (Step 0b) and its version is 0.17.0 or later. Without an installed factory
  make no offer; Step 0b has printed the install lines. With an older one make no offer either, and say
  instead: "A setup script needs factory 0.17.0 or later; an older factory refuses the whole
  `.factory/config.json` because of the unknown key `setup`. Run `uv tool upgrade phiwer-factory`, then
  run /wf-init again."

Use AskUserQuestion:
- header: "Setup script"
- question: "A new worktree has no {node_modules | virtual environment}, so a test there fails until someone installs the packages. Add script/setup and the key setup to .factory/config.json? factory start then runs it in each ticket's worktree, every time the worktree is started."
- option1: label="Yes (Recommended)", description="factory start and factory design run script/setup in a worktree; never in the main checkout"
- option2: label="No", description="Packages in a worktree are installed by hand or by the checks"

On no, `setup` is `none`. On yes:
1. When `script/setup` exists already, show no draft and leave the file as it is. Otherwise draft it:
   ```sh
   #!/bin/sh
   set -e
   cd "$(git rev-parse --show-toplevel)"
   {the install command that respects the lock file, for example: cd frontend && pnpm install --frozen-lockfile}
   ```
   Use the install command of the package manager found in Step 1, in the folder that holds its lock
   file (`npm ci`, `pnpm install --frozen-lockfile`, `yarn install --immutable`, `uv sync --frozen`,
   `poetry install --no-root`). Show the draft and let the user confirm or edit it (AskUserQuestion,
   header "Setup script": "Use this script/setup?" with options "Use it" and "Edit it"; on edit, take
   the user's text). Write it and make it executable (`chmod +x script/setup`).
2. Set only the key `setup` in `.factory/config.json`, to `script/setup`; when the file is missing,
   create it as `{"version": 1, "setup": "script/setup"}`. Keep every other key as it is.
3. When there is a rule file, ask in a question of its own (AskUserQuestion, header "Rule file") whether
   to add one line to it that names the script, for people and other agents: "Install the packages of a
   new worktree with `script/setup`; `factory start` runs it there." with "Yes (Recommended)" and "No".
   Without a rule file, skip this question.
4. Tell the user to commit `script/setup`, `.factory/config.json` and, if changed, the rule file: a new
   worktree has only the committed files, so an uncommitted script is not there. Everyone who works in
   the repo needs factory 0.17.0 or later before the key is committed. In `localOnly` mode none of these
   files is added to the exclude file.

Then ask whether the workflow files are shared with the team:

Use AskUserQuestion:
- header: "Share files?"
- question: "Should the workflow files be committed for your teammates, or stay local to your clone? Agents in `.claude/agents/` load in every Claude Code session in the repo, so committing them adds them for everyone."
- option1: label="Local only (Recommended when colleagues don't use this workflow)", description="Hide agents, context excerpts, config, discoveries and a lens file via .git/info/exclude (per clone, no shared file touched). Specs, approvals, build reports and guardrails are not hidden: a build needs them committed."
- option2: label="Share with the team", description="Agents, context and specs can be committed; only .claude/workflow/ is added to .gitignore"

Set `localOnly` to `true` or `false`. Do not store it in `project-config.json`.

#### Step 4J: Jira (last question of Step 4)

Lets the workflow talk to Jira through an MCP server the project chooses. The shared rules, the
`jira` config schema and the seven operations are in `{SKILL_DIR}/../../references/jira.md`
(sections `Config schema`, `Operations`, `Tool loading`); read it first. Each question below is
its own AskUserQuestion call.

Re-runs: "Re-run full setup" and "Add missing agents only" run 4J, pre-filled from an existing
`jira` block (offer its values as the recommended options) and re-verified in step 5 below. In
`upgradeOnly` mode 4J runs only when `jira` is absent (see Step 0).

1. **Use Jira?** (header "Jira"): "Should the workflow move Jira tickets and post progress
   comments?" Options: "Yes" and "No (Recommended when you don't use Jira)". No: omit the `jira`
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
4. **Map operations to tools.** `ToolSearch` `select:` the shortlisted tool names to read their
   schemas, then map each of the seven operations (`getProject`, `getIssue`, `listTransitions`,
   `transition`, `addComment`, `createIssue`, `updateIssue`) to exactly one tool, stored as the full
   `mcp__<server>__<tool>` name. Ask the user when several candidates fit. Record `cloudId` if the
   server has a discovery tool for it (call it) and needs it on calls. If an operation has no tool,
   refuse to enable Jira: say which one is missing and go to step 5's failure options.
5. **Verify.** Call `getProject(projectKey)` (pass `cloudId` when set); on success also check that
   `issueType` exists if the server can list issue types. Success: `enabled: true`. Failure: show
   the error and ask: retry / change server / save with `enabled: false`.
6. The `mcp__<server>` allow rule is added in Step 5 and the Jira line printed in Step 7.

Write `.claude/workflow/project-config.json`:
```json
{
  "specDir": "{specDir}",
  "lensFile": "{path, only if the user chose one; otherwise omit the key}",
  "roadmapFile": "{path, only if the user chose one; otherwise omit the key}",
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
- `{discoveryDir}/` (`discoveryDir` from the config, default `docs/discovery/`), where
  `/wf-discover` writes its docs and diagrams
- the lens file's path, if `lensFile` is set and the file is not tracked. Suggest committing it
  instead: a ticket started in a worktree of its own (`factory start --worktree`, or
  `"worktrees": true` in `.factory/config.json`) does not have an untracked file there, and
  `/wf-design` then goes on with the bundled lenses only.

Never exclude `{specDir}/`: the factory refuses to build a spec that git ignores. If an earlier version
of this skill added that line to the exclude file, say so and remove it if the user agrees. Someone who
wants no specs in the repo afterwards chooses "Remove after the close" above.

Then run `git status --short` and tell the user what is still visible. Exclude rules do not
hide files that are already tracked, so report any workflow file git already tracks instead of
claiming it is hidden. Also tell the user the agents still load in their own sessions in this
repo; only teammates are unaffected.

### Step 4U: Upgrade the Config (upgradeOnly only)

Each item is a question of its own (AskUserQuestion), and on no, nothing changes. Skip items that do
not apply. Items 1, 2 and 5 need `project-config.json`; if it is missing, say so and go on with items
3, 4 and 6.

1. **`designTemplate` is set.** It was retired in 3.0.0: `/wf-design` takes the form of a spec from
   `factory template`, and the questions of the design templates are critic lenses now.
   - `frontend` or `ddd-hexagonal`: the bundled lens of the same name has its questions.
   - A path to a project template: offer to draft a lens file from it. Read the template and the form
     under "Project lenses" in `/wf-design`'s `references/critic-lenses.md`. Turn what each section
     asks for into questions that a critic can check a design against, grouped in one lens per kind of
     risk, each with a "Use when:" line. Leave out sections that every spec has (problem, plan,
     alternatives, chunks, progress, as-built) and questions that a bundled lens asks already. Show
     the draft, ask where to put it (suggest `.claude/critic-lenses.md`), write it once the user
     agrees, never over an existing file, and set `lensFile` to that path. The file has to be
     committed, or `factory build` refuses because of it; if the setup is local only (the exclude file
     lists `.claude/agents/`), add its path there instead. Leave the template file; say that nothing
     reads it any more.

   Then offer to remove the `designTemplate` key, and say why. If the user declined the lens file, say
   that the template's own questions are not asked any more.
2. **The factory's `specDir`** differs from the config's `specDir` (default `docs/specs`): make the offer
   under "The factory's `specDir`" in Step 4.
3. **`.factory/guardrails.json` is not in `HEAD`** (`git cat-file -e HEAD:.factory/guardrails.json`
   fails): go through the guardrails part of Step 4. For its proposal, find the build tool as in
   Step 1.
4. **The exclude file** (`git rev-parse --git-path info/exclude`) has a line for `{specDir}/`, from an
   earlier local-only setup: offer to remove that line, since the factory refuses to build a spec that
   git ignores.
5. **The worktree switch is set**: a key in `project-config.json` whose name starts with `worktrees`,
   from before 3.3.0. It is retired: the skills no longer use Claude Code's worktrees
   (`.claude/worktrees/`), and `factory start <ID>` gives every ticket its own branch, in the current
   checkout by default. Offer to remove the key, and say why. Someone who wants a worktree per ticket
   sets `"worktrees": true` in `.factory/config.json` instead, which the factory reads and which is
   committed, or passes `--worktree` to `factory start` or `factory design` for one ticket.
6. **No setup script** (`.factory/config.json` has no key `setup`): go through the setup script part of
   Step 4. It makes the offer only under the conditions listed there (packages inside the folder,
   factory 0.17.0 or later), and names `uv tool upgrade phiwer-factory` for an older factory. For the
   package manager and its lock file, look as in Step 1.

### Step 4b: Move old specs to the per-prefix layout

Before 2.5, specs went into a flat `designDir` (default `docs/design`). Now each lives in
`{specDir}/{prefix}/`, where `{prefix}` is the ticket ID's part before the first `-`,
lowercased (`TRA-1544` → `tra`). Runs in every mode, including the agent upgrade.

1. `{legacyDocDir}` = the config's `designDir` if set, else `docs/design`. If it does not
   exist, or is the same folder as `{specDir}`, skip this step.
2. Specs are the `{legacyDocDir}/*.md` files whose frontmatter has a `ticket:`. Leave every
   other file (templates, notes) where it is, and list them for the user.
3. Leave specs of tickets still in flight: those with a context file in `{ROOT}/.claude/workflow/`
   (`ROOT` = `git rev-parse --show-toplevel`).
   `/wf-design` finds them where they are and reads them as input for a spec in the new format.
4. If any specs remain to move, use AskUserQuestion:
   - header: "Move specs"
   - question: "Found {n} specs in {legacyDocDir}. Move them to {specDir}/<ticket prefix>/, e.g.
     {specDir}/tra/tra-1544-short-name.md? ({m} specs of tickets in flight stay where they are.)"
   - option1: label="Move them (Recommended)", description="git mv for tracked files, mv for untracked ones, including each ticket's -assets folder. Nothing is committed."
   - option2: label="Leave them", description="They are still found where they are; /wf-init asks again next time"
5. On "Move them": move each spec and its `{ticket-lower}-assets/` folder to
   `{specDir}/{prefix}/`, with `git mv` if tracked, else `mv`. Then find links to the old
   paths in Markdown files (`AGENTS.md`, `CLAUDE.md`, `.claude/rules/`, other docs; relative links too,
   searching by file name) and update them, but not in specs, approvals, close records or build
   reports, which are never edited. Do not commit; list what moved, which links changed and which
   specs still link to an old path, and tell the user to commit it as its own change.

### Step 5: Write Skill Permissions

Update `.claude/settings.local.json` to allow all `wf-*` skills to run without permission
prompts. If the file does not exist, create it.

Read the file (or start with `{"permissions": {"allow": [], "deny": []}}` if absent). Add
each of these entries to the `allow` array if not already present:

```
"Skill(wf-init)"
"Skill(wf-discover)"
"Skill(wf-design)"
"Skill(wf-clear-context)"
"Bash(factory template:*)"
"Bash(factory close:*)"
"Bash(factory status:*)"
"Bash(factory --version)"
```

Do not add `factory check`, whose `--run-checks` runs the commands of a spec that nobody has approved
yet, nor `factory approve` or `factory build`, which the user runs in a terminal.

If a `jira` block with `enabled: true` was saved in Step 4J, also add `"mcp__{server}"` (matches every tool of that
server; `{server}` is `jira.mcpServer`, the prefix from the discovered tool names) to `allow`, even
in local-only mode (this file is already local). A user who skips this step gets ordinary
permission prompts for the Jira tools.

Remove `"Skill(wf-build)"` if it is there: that skill is gone since 3.0.0. Write the updated file, and
remove no other entries.

The file is machine-local, and `factory build` and `factory close` refuse an untracked file that git does
not ignore. So in every mode, inside a git repo, run `git check-ignore -q .claude/settings.local.json` and
`git ls-files --error-unmatch .claude/settings.local.json`. If both fail, it is neither ignored nor
tracked: append `.claude/settings.local.json` to the local exclude file
(`git rev-parse --git-path info/exclude`). If it is tracked, leave that as it is and tell the user that
its changes have to be committed before a build.

### Step 5b: Working Agreement in the Rule File

Check whether the rule file already has a "Working agreement" section. If not, use
AskUserQuestion (header: "Working rules") to offer appending this block to the rule file, or
writing it to a new `AGENTS.md` when there is no rule file (append only; never overwrite or
reorder existing content):

```markdown
## Working agreement
- Design before implementation. For anything beyond a small, obvious, reversible change,
  use /wf-design; don't write or edit code until the user approves the design.
- Your value is finding what I've missed. Before agreeing with a claim or proposal, state the
  strongest objection to it. If there is none worth raising, say so briefly and move on.
- When unsure how the system works, say so, then read the code or dispatch a researcher.
  Never guess about existing behaviour.
- Before editing, name the files you intend to change and why.
- While designing, the spec is the source of truth and the recovery point. Keep it current as
  decisions are made; if this session is lost, a fresh one must be able to resume from it alone.
- Once a spec is approved, nobody edits it. A correction is a new version or a new ticket.
```

### Step 6: Create Context Excerpts

Read the rule file **and** every file matching `.claude/rules/*.md` — a project may have split
path-scoped rule content out of the rule file (see its own Overview table, if present, for whether
it does this), and excerpts must draw from wherever the substantive rules actually live, not
just the root file. If neither source has more than 100 lines combined, skip this step — the
agent files already inline sufficient context.

Otherwise:

1. For each agent file in `.claude/agents/` (not just agents created in this run), create
   or overwrite `.claude/context/{agent-name}.md` with only the sections most relevant to
   that agent's domain, drawn from the rule file and `.claude/rules/*.md` combined. Always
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
Config and Available commands sections, and say which keys of `project-config.json` were added or
removed, or that it was left as it was. List the files that the user still has to commit. In every
mode the line `Setup` shows the key `setup` of `.factory/config.json` when it is set, `not needed` when
the project keeps no packages inside its folder, and `none` otherwise.

Otherwise display:

```
## Workflow initialized for {project name or directory}

### Agents created
{list each .claude/agents/{name}.md created or skipped}

### Config
- Sharing: {local only (via .git/info/exclude) | shared via git}
- Spec directory: {specDir} (specs in {specDir}/<ticket prefix>/)
- Discovery directory: {discoveryDir, default docs/discovery}
- Lens file: {lensFile, or "none (bundled lenses only)"}
- Roadmap file: {roadmapFile, or "none"}
- Jira: {enabled via {mcpServer}, project {projectKey} | disabled | not used}
- Factory: {version | not installed: `uv tool install git+https://github.com/phiwer/claude-workflow`}
- Guardrails: {configured (.factory/guardrails.json, {N} checks; commit it before a build) | not configured: `factory build` refuses until it is committed}
- Setup: {command | none | not needed}
- Token ledger: {specDir}/token-ledger/{TICKET}.csv (created on the first /wf-design — commit it like
  any other file; it's the only durable, structured, cross-feature record of what each phase
  cost and who ran it, unlike the per-feature context.json which is gitignored and deleted by
  the close session)

### Available commands
- /wf-discover          Explore and communicate an idea with diagrams, ending in tasks (optional, before /wf-design)
- /wf-design            Plan a ticket (default) — spec, goldfish test, critic, your approval
- factory start <ID>    In a terminal: switch this checkout to the ticket's branch (--worktree: a worktree of its own); /wf-design runs it for you
- factory approve <ID>  In a terminal: check the spec against the repo, record your approval and commit it
- factory build <ID>    In a terminal: build the approved spec chunk by chunk, in the ticket's home; do not edit files there meanwhile
- factory close <ID>    In a terminal, before the merge: the close session in the ticket's home (close record, retrospective, rule updates), then the factory checks and commits the record
- /wf-clear-context     Clear workflow context to start fresh
```

If the rule file was absent or under 100 lines during this run, also display:

```
⚠️  Rule file (AGENTS.md or CLAUDE.md) missing or thin — agent context is generic

Agents were created with inferred tech-stack content rather than project-specific
conventions. To get the most out of research and review, create an AGENTS.md with at minimum:

  - Build and test commands
  - Project description and key architectural decisions
  - Coding conventions and patterns to enforce

Then re-run /wf-init and select "Re-run full setup" to regenerate agents with
project-specific context and refresh the .claude/context/ excerpts.
```
