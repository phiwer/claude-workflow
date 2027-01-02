---
name: wf-init
description: Set up the feature workflow for a project - asks at most six questions, plus Jira, about spec folder, template, worktrees and guardrails, and writes only the settings that differ from the defaults. Run it again to see every setting and change one.
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, AskUserQuestion, ToolSearch
---

# Set up the workflow for a project

Ask for the settings of this project and write them. Change nothing that the user did not choose, except for the two
things under "Without a question".

## Start

1. Run `git rev-parse --path-format=absolute --show-toplevel --git-dir --git-common-dir`.
   - It fails: this is no git repository. Say so and stop.
   - The last two differ: this is a linked worktree. Stop, and name the main checkout to run `/wf-init` in, the first
     line of `git worktree list`.
   - Else work from the first path, the root of the repo. All paths below are relative to it.
2. Look for `.claude/workflow/project-config.json`. There is none: a first run, also in a fresh clone of a project
   that others have set up. It exists: a later run. If it holds no valid JSON, show the error and stop.

## Settings

The keys of `project-config.json`:

| Key | Default | Set by |
|-----|---------|--------|
| `specDir` | `docs/specs` | question 1 |
| `designTemplate` | `default` | question 2 |
| `roadmapFile` | not set | question 3 |
| `worktreesEnabled` | `false` | question 4 |
| `agy` | not set | question 6 |
| `jira` | not set | question 7 |
| `discoveryDir` | `docs/discovery` | by hand; never asked |

- Write a key only when its value differs from the default, and remove it when the user sets it back to the default.
- Always write the file, as `{}` when no value differs: a later run is recognised by it.
- Nothing about the guardrails goes into this file.

## First run

Read what exists of the build files (`package.json`, `pom.xml`, `build.gradle*`, `pyproject.toml`, `requirements.txt`,
`go.mod`, `Cargo.toml`), `CLAUDE.md` and `AGENTS.md`. Then ask the questions below in this order. Each is an
AskUserQuestion call of its own, never batched with another, with the detected or recommended value first. Write
nothing before the last answer.

### 1. Spec folder
"Where should specs go?" `docs/specs`, or another path. Each spec goes into a folder per ticket prefix, such as
`docs/specs/tra/`. Specs and the token ledger in it are committed.

### 2. Template
"Which template should `/wf-design` use for a design doc?" Recommend one:
- `frontend`: the project is mainly a web frontend (Angular, React, Vue, Svelte in `package.json`), even with a small
  server that serves it. Adds UI states, components, data flow, routing and accessibility.
- `ddd-hexagonal`: only when the code shows DDD with ports and adapters: folders such as `domain`, `port`, `adapter` or
  `infrastructure`, aggregates or invariants in the rules, architecture tests. A plain layered backend (controller,
  service, repository) is not this. Adds domain language, aggregates, the transaction boundary and ports.
- `default`: everything else, and when unsure.
- A path to a template of the project, relative to the root. It must exist, and keep the frontmatter,
  Alternatives and the C4 headings in Decision, and Chunk progress in Chunks. Its sections are those of `SPEC_SECTIONS` in
  `${CLAUDE_PLUGIN_ROOT}/scripts/check-docs.py`, in that order: every one required from `approved`, and Gates
  for the draft. Open questions is optional, and no others are allowed. Other content goes under a `###` heading in one of them.

### 3. Roadmap
Only when `ROADMAP.md`, `BACKLOG.md` or `TODO.md` is in the root: "Use {file} as the roadmap? `/wf-design` reads a
ticket's entry from it, and `/wf-close` marks the ticket complete." Yes, or no: tickets live in an issue tracker.

### 4. Worktrees
"Give each ticket a git worktree of its own, in `.claude/worktrees/`, so that several can be in work at once?" Yes, or
no: one ticket at a time in the main checkout. Where worktrees go and what they start from is set in Claude Code
(`worktree.baseRef`, or a `WorktreeCreate` hook), not here.

### 5. Guardrails
Checks that every chunk of `/wf-build` has to pass before it is committed.

- **`.claude/guardrails.json` exists:** don't ask. An existing `.claude/guardrails.json` is only reported, never changed.
- **Otherwise,** where `{PLUGIN_ROOT}` is `${CLAUDE_PLUGIN_ROOT}`, read `${CLAUDE_PLUGIN_ROOT}/references/guardrails-setup.md`
  and prepare the proposal as it says. Ask one question that shows the proposed
  checks, the protected, grow-only and shrink-only paths, and `freePaths`, which Claude may commit without a pass, with the
  spec folder and the roadmap if there is one: "Use these", "Change them" or "No guardrails". After
  "Change them", take the changes and show the result.
- **No check command found:** the question says so and asks for one.
- **"No guardrails":** write nothing. The last message says that commits are not checked.

### 6. agy
Only when `command -v agy` succeeds: "Let Google's Antigravity CLI review next to Claude? It can only read, but it sends
your code and specs to Google, so your organization must allow that." No, or yes: alongside the code reviewer and the
critic. The first yes writes

```json
"agy": {"roles": {"code-reviewer": "alongside", "critic": "alongside"}}
```

An existing block keeps its `roles`, `model` and `effort` unless the user changes them. A no removes the key.

### 7. Jira
"Should the workflow move Jira tickets to In Progress and In Review, and post one closing comment?" Yes or no.

- **Yes:** follow `${CLAUDE_PLUGIN_ROOT}/references/jira-setup.md`. It has questions of its own and gives the `jira` block.
- **No:** leave the key out. With an existing `jira` block, ask the user to confirm before you remove it.

### Without a question
Do both in a first run, and name them in the last message:

- **Ignore rule.** Unless `git check-ignore -q .claude/workflow/project-config.json` succeeds, add the line
  `.claude/workflow/` to `.gitignore` in the root. Keep the file name in the command: a rule for the folder is missed
  while the folder does not exist.
- **Permission rules.** Add those that are missing to `permissions.allow` in `.claude/settings.local.json`, and create
  the file if there is none. Every entry that is there stays:
  - `Skill(phiwer:wf-init)`
  - `Skill(phiwer:wf-discover)`
  - `Skill(phiwer:wf-design)`
  - `Skill(phiwer:wf-build)`
  - `Skill(phiwer:wf-close)`
  - `mcp__<server>`, with `jira.mcpServer` as the server, only when `jira.enabled` is true

## Later run

1. List every setting with its value, the unset ones too, with their default: the seven keys above, any unknown key,
   the guardrails (how many checks, or none, and the line to edit when `freePaths` does not cover `specDir` or the
   `roadmapFile`, as in "Last message"), the ignore rule (does the command above succeed) and the permission rules
   (which are there).
2. Ask: "Keep everything" or "Change something". "Keep everything" writes nothing at all: no file, no rule. Say that
   nothing changed, and stop.
3. Otherwise ask what to change, unless the user has said it, and then only the questions above for what they name, with
   the present value first.
   - The roadmap: any file in the repo, also when none of the three is in the root.
   - `discoveryDir`: set by hand; show the line to add.
   - The guardrails, when `.claude/guardrails.json` exists: the user edits it by hand. The format is in
     `${CLAUDE_PLUGIN_ROOT}/references/guardrails.md`. When it does not exist, ask question 5.
   - `agy`, when it is not installed: say so. The user can still change or remove an existing block.
   - The ignore rule or the permission rules: add them only when they are named.
4. Change only the keys that were named. All others stay as they are, unknown ones too. When Jira gets enabled or its
   server changes, add the rule `mcp__<server>` as well.

## Last message

Keep it short:

- **Written:** each file, and what changed in it. The settings that keep their default in one line.
- **To commit:** those of `.gitignore`, `.claude/guardrails.json` and `.claude/checks/check-docs.py` that were written.
  If git ignores one of the last two (`git check-ignore -v <path>`), show the rule: it can't take effect. The files in
  `.claude/workflow/` and `.claude/settings.local.json` are for this clone only.
- **Guardrails:** they are active once `.claude/guardrails.json` is committed, and CI should run the same checks and
  protect the same paths. When the docs check was left out: why, and how to add it by hand (in `guardrails-setup.md`).
  In every run, when an existing `.claude/guardrails.json` has a `--spec-dir` that differs from the chosen `specDir`,
  name that line for the user to edit by hand. In every run, when its `freePaths` (default `docs/specs/**`) does not
  cover the chosen `specDir` or the `roadmapFile`, show the `freePaths` line with what it has now and what is missing, for the user
  to edit by hand and commit: until then, a commit of those files needs a pass.
- **Gaps**, only those that exist. Name them, and don't offer to write anything:
  - No `AGENTS.md` or `CLAUDE.md` that names the build and test commands. Every subagent reads these files.
  - No architecture test, although the stack has a tool for it, such as ArchUnit for Java.
- **Next:** `/wf-design <ticket>` in a new session, or `/wf-discover <idea>` when the idea is not clear yet.
