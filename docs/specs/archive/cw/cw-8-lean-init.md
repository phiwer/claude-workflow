---
title: Reduce wf-init to what the workflow needs
ticket: CW-8
status: built
superseded-by:
structure: legacy
tier: medium
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Reduce wf-init to what the workflow needs

## Problem
- **Who and what:** A developer who sets up a project answers ten or more questions and gets up to nine generated agents, with rule excerpts
  that have to be kept current. The workflow runs without most of it.
- **Why now:** CW-3 to CW-6 made the skills depend on less, and `/wf-init` is now the largest one: 34.7 KB, about half of it on these agents.
- **Outcome:** At most six questions besides Jira, only settings that differ from the defaults are written, and a second run changes nothing unasked.

## Context
`phiwer/skills/wf-init/SKILL.md` detects the stack and generates project agents in `.claude/agents/` with excerpts of the rules in
`.claude/context/`. It has a mode that upgrades these agents, and offers a "Working agreement" text for `CLAUDE.md`. It also writes
`.claude/workflow/project-config.json` (per clone, not committed), `.claude/guardrails.json` (committed), an ignore rule and permission
rules, and sets up the docs check, Jira and `agy`. `/wf-close` Step 4 refreshes the excerpts. The formats are described in
`phiwer/references/jira.md` and `phiwer/references/guardrails.md`.

Discovery: none. Earlier specs: `CW-3` (`docs/specs/archive/cw/cw-3-jira-status-only.md`): its Jira setup moves as it is. `CW-6`
(`docs/specs/archive/cw/cw-6-implementers-commit.md`): specs are always committed; still holds.

### Assumptions
- A1: The plugin's subagents load `CLAUDE.md` and the project's rules by themselves, so excerpts add nothing. Verified in
  https://code.claude.com/docs/en/sub-agents.md; only the built-in Explore, Plan and web-fetch agents skip them.
- A2: `/wf-design` works as well without generated agents. Accepted; if wrong: people write the ones they want in `.claude/agents/`.
- A3: Every config key has a default in the skill or script that reads it. Verified in Step 0 of the skills and `free_paths` in
  `phiwer/scripts/run-guardrails.py`.
- A4: A permission rule for a plugin's skill has the form `Skill(<plugin>:<skill>)`. The docs show it only in an example
  (https://code.claude.com/docs/en/skills.md). Accepted; if wrong: a permission prompt.
- A5: 6.0.0 is not released, so this change belongs to it and needs no new version, like CW-7. Verified in `ROADMAP.md` (CW-6).

## Architecture decision
- **Placement:** extend `/wf-init`, with two new references: `phiwer/references/jira-setup.md` and `phiwer/references/guardrails-setup.md`
- **Responsibility:** `/wf-init` asks for the settings of a project and writes them.
- **Because:** a reference is read only by a project that uses that part.
- **Rejected placement:** all in `/wf-init`: every run would load the setup of Jira and the guardrails. A script: choosing checks and mapping
  Jira tools need judgement.
- **Expected sizes:** the skill: at most 12,000 bytes (34,734 today). Questions: at most 6 besides Jira. A follow-up to an answer (a path, a changed list) does not count.
- **Decided by:** the user, 2026-12-31. That no project agents are generated was the user's choice, 2026-12-30

## C4 diagrams

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: setup"
---
flowchart TB
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::unchanged
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git

  subgraph Legend
    direction LR
    L0[Unchanged]:::unchanged
  end
  Legend ~~~ Dev
```

### C2 Containers
Two skills and their references change; no script does.

```mermaid
---
title: "C2 Containers: setup"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::unchanged
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run on every Bash call"]:::unchanged
  end

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  Sc -->|"reads"| Git
  CC -->|"before a command"| Hk
  Hk -->|"runs"| Sc

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
The setup of Jira and of the guardrails moves out of `wf-init`; the agents and the excerpts go away.

```mermaid
---
title: "C3 Components: setup of a project"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Answers questions"]):::unchanged
  subgraph Sys["claude-workflow [Containers: skills, references]&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"]
    Init["<b>wf-init</b><br/>[Component: skill]<br/>Asks for the settings and writes them"]:::changed
    Jira["<b>jira-setup.md</b><br/>[Component: reference]<br/>Find the server, map its tools, verify"]:::new
    Guard["<b>guardrails-setup.md</b><br/>[Component: reference]<br/>Choose checks and protected paths"]:::new
    Close["<b>wf-close</b><br/>[Component: skill]<br/>No longer refreshes excerpts"]:::changed
    Tmpl["<b>Agent templates and upgrade</b><br/>[Component: text in wf-init]"]:::removed
    Exc["<b>Rule excerpts</b><br/>[Component: text in wf-init and wf-close]"]:::removed
  end
  Store[("<b>Project settings</b><br/>[Files in the project]<br/>project-config.json, guardrails.json,<br/>.gitignore, settings.local.json")]:::unchanged

  Dev -->|"answers at most six questions, plus Jira"| Init
  Init -->|"reads on a yes to Jira"| Jira
  Init -->|"reads to propose checks"| Guard
  Init -->|"writes what the user chose"| Store

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L4[Removed]:::removed
    L1 ~~~ L2 ~~~ L3 ~~~ L4
  end
  Legend ~~~ Dev
```

## Plan
**First run** (no `project-config.json`). The skill looks at the build files, `CLAUDE.md` and `AGENTS.md`, and then asks, each question in a call of
its own, with the detected value first:

1. Spec folder: `docs/specs`, or another path.
2. Template: `default`, `frontend`, `ddd-hexagonal` or a path, recommended by the same signs as today.
3. Roadmap file, only when `ROADMAP.md`, `BACKLOG.md` or `TODO.md` is in the root.
4. Worktrees: yes or no.
5. Guardrails: one question that shows the proposed checks and the protected, grow-only and shrink-only paths. "Use these", "Change them" or "No
   guardrails". Before it, the skill runs the plugin's `check-docs.py`, and proposes the docs check only when that passes; otherwise the last message says
   why it was left out and how to add it by hand: the script to copy and the entry. Not asked when `.claude/guardrails.json` exists: that file is only reported, never changed;
   who names it in a later run is told to edit it by hand, with the format in `guardrails.md`.
6. `agy`, only when it is installed. A first yes writes today's block; an existing one keeps its `roles`, `model` and `effort` unless the user changes them.
7. Jira: yes or no. Only a yes leads to the questions in `jira-setup.md`. On a no with an existing `jira` block, `/wf-init` itself asks for a confirmation
   before it removes the block.

An existing working copy without a config, such as a fresh clone, is a first run too. Nothing is written before the last answer. An existing
`.claude/checks/check-docs.py` stays as it is, and is then the one that is run before the docs check is proposed.

**Later run** (`project-config.json` exists). The skill lists every setting with its value, the unset ones too: the config keys, the guardrails, the ignore
rule and the permission rules. It asks: "Keep everything" or "Change something". "Keep everything" writes nothing at all. Otherwise it asks only the
questions for what the user names, and adds the ignore or permission rules only when they are named. All other keys stay as they are, unknown ones too.
A roadmap file named here may be any file in the repository. When `project-config.json` is not valid JSON, the skill shows the error and stops.
In every run, when `guardrails.json` has a `--spec-dir` that differs from the chosen `specDir`, the last message names that line for the user to edit by hand.

**Without a question** in a first run, and named in the last message:
- `.claude/workflow/` goes into `.gitignore`, unless `git check-ignore -q .claude/workflow/project-config.json` succeeds. (Without the file
  name, a rule for the folder is missed while the folder does not exist.)
- The rules `Skill(phiwer:wf-…)` for the five skills go into `permissions.allow` of `.claude/settings.local.json`, and
  `mcp__<server>` whenever Jira is enabled or its server changes, in a later run too. Entries that are there stay.

The last message says what was written, what to commit, that CI should run the same checks, and the next command. It names two gaps when they exist: no
`AGENTS.md` or `CLAUDE.md` with build and test commands, and no architecture test although the stack has a tool for it, such as ArchUnit. It
offers to write neither. When git ignores a file that should be committed, such as by a rule for `.claude/`, it shows that rule.

The skill stops at once outside a git repository, and in a linked worktree, where it names the main checkout to run it in.

### Alternatives
- Keep generating agents: lost because they mostly repeat the stack and the rules, which every subagent loads anyway.
- Keep the working agreement: lost because it repeats `/wf-design`, and rule files have a limit of 200 lines.
- One table with all settings and one question: lost because the user wants to decide on each setting (their choice).
- `.git/info/exclude` for the ignore rule, or a "Local only" mode: lost because each clone needs it again, and without agents little is left to hide.
- Drop the worktrees question and the permission rules: lost because the user wants to keep both.

## Interfaces
- **`project-config.json`** keeps its place and its keys: `specDir`, `designTemplate`, `roadmapFile`, `discoveryDir`, `worktreesEnabled`, `jira`,
  `agy`. A key is written only when its value differs from the default, and removed when it is set
  back to it. The file is always written, as `{}` when no value differs, since a later run is recognised by it. `discoveryDir` is not asked; it is set by hand.
- **`jira-setup.md`** holds today's Step 4J from "Discover servers" to "Verify". With an existing `jira` block it offers those values first, and keeps
  `statuses` and `boardUrl` unless the user changes them. `jira.md` keeps the schema and the operations.
- **`guardrails-setup.md`** says how to choose checks and paths, and how to add the docs check. `guardrails.md` keeps the format.

## Acceptance criteria
- AC1: `phiwer/skills/wf-init/SKILL.md` shall have at most 12,000 bytes. Test: `phiwer/scripts/tests/test_plugin.py`
- AC2: No Markdown file under `phiwer/` shall contain `.claude/context`, `upgradeOnly`, `localOnly`, `replaceAgents`, `qa-engineer`, `wf-init template` or `Working agreement`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC3: `jira-setup.md` shall name the seven operations of `jira.md`; `guardrails-setup.md` shall name `protectedPaths`, `growOnlyPaths`, `shrinkOnlyPaths` and `check-docs.py`; `/wf-init` shall name both files. Test: `phiwer/scripts/tests/test_plugin.py`
- AC4: `/wf-init` shall have one table of the top-level keys of `project-config.json`, whose first column holds exactly those under Interfaces. Test: `phiwer/scripts/tests/test_plugin.py`
- AC5: `/wf-init` shall name the rule `Skill(phiwer:<name>)` for each folder in `phiwer/skills/`. Test: `phiwer/scripts/tests/test_plugin.py`
- AC6: `/wf-init` shall say that a later run offers "Keep everything", that this writes nothing, that the config is `{}` when no value differs, and that an existing `guardrails.json` is never changed. Test: `phiwer/scripts/tests/test_plugin.py`
- AC7 (manual): run it in a Java project without a setup. It asks at most six questions besides Jira, and `run-guardrails.py --all` passes after the commit.
- AC8 (manual): run it again there and choose "Keep everything". `git status --short` and `project-config.json` are the same as before, also when every setting has its default.
- AC9: `guardrails-setup.md` shall say to run `check-docs.py` first and to propose it only when it passes; `jira-setup.md` shall say that `statuses` is kept; `/wf-init` shall say that removing the `jira` block needs a confirmation, and hold the command `git check-ignore -q .claude/workflow/project-config.json`. Test: `phiwer/scripts/tests/test_plugin.py`
- Default: when no check command is found, the guardrails question asks for one; on "No guardrails" nothing is written, and the last message says that commits are not checked.
- Unchanged: the formats of `guardrails.json` and the `jira` block; project agents in `.claude/agents/`, which nothing changes and `/wf-design` and `/wf-build` still use.

## Boundaries
- **Impact:** `.claude/context`: `/wf-init`, `/wf-close` Step 4 and `README.md`. The generated agents, the upgrade mode and "Local only": `/wf-init` and
  `README.md`. All in chunk 1. In `README.md` the note on "Local only" under "Coming from 5.x" stays, and one is added there: delete
  `.claude/context/` and the line in each agent that points to it, because nothing refreshes it.
  Mentions of project agents in `/wf-design`, `critic-lenses.md`, `/wf-build` and `code-reviewer.md` stay: people can still write them.
- **Out of scope:** converting old agents, specs or configs; writing CI, an architecture test or `AGENTS.md`.
- **Stop if:** another skill needs something that only the old `/wf-init` writes.

## Implementation
| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/skills/wf-init/SKILL.md` | Written new as under Plan, within its limit; the description without agents | AC1, AC2, AC4, AC5, AC6, AC7, AC8, AC9 |
| 1 | `phiwer/references/jira-setup.md`, `phiwer/references/guardrails-setup.md` | New: the two setups, from the old skill | AC3, AC7, AC9 |
| 1 | `phiwer/references/jira.md`, `phiwer/references/guardrails.md` | Point to the setup | AC3 |
| 1 | `phiwer/skills/wf-close/SKILL.md` | Step 4: the excerpts go | AC2 |
| 1 | `phiwer/scripts/tests/test_plugin.py` | `InitTest` | AC1, AC2, AC3, AC4, AC5, AC6, AC9 |
| 1 | `README.md` | Setup, what to commit, Config, Guardrails, Jira; when a project agent is worth writing; the note under "Coming from 5.x" | AC2 |

### Chunk progress
- [x] Chunk 1: A short setup
- Build review: CLEAN after 1 pass(es) on c42f40c..f4ea9ce; `python3 -m unittest discover -s phiwer/scripts/tests` (230 tests), `check-spec.py` and `check-docs.py` green; main: not checked: `git fetch` failed on the SSH key, the last known `origin/main` has nothing new; confirmed findings: both 1, only claude 2, only agy 1, all Minor
- Build review: CLEAN after 2 pass(es) on c42f40c..a4229d9; `python3 -m unittest discover -s phiwer/scripts/tests` (234 tests), `check-spec.py` and `check-docs.py` green; main: not checked: `git fetch` failed on the SSH key, the last known `origin/main` has nothing new; confirmed findings in pass 2: both 0, only claude 1, only agy 2, all Minor
- Build review: CLEAN after 3 pass(es) on c42f40c..41beffe (the third at the user's request); `python3 -m unittest discover -s phiwer/scripts/tests` (235 tests), `check-spec.py` and `check-docs.py` green; main: not checked: `git fetch` failed on the SSH key, the last known `origin/main` has nothing new; confirmed findings in pass 3: both 0, only claude 1, only agy 0, all Minor
- Manual check, by Claude at the user's request, 2026-12-31, in three scratch Maven projects with a script answering the questions: AC7 pass (at most 6 questions besides Jira; `run-guardrails.py --all` PASS, with and without the docs check); AC8 pass (all files identical after "Keep everything", with only defaults and with other values). Not tried: a yes to Jira, "Change something".

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic); round 2 (goldfish, critic); unread: Plan (questions 5 to 7, Without a question), Interfaces, AC9, accepted by the user on 2026-12-31
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: `Edit` was added to the allowed tools of `/wf-init`, because it changes single keys and lines in existing files.
- Review fix: four tests were added to `InitTest`, one for each finding, so that the texts stay.
- Review fix: the steps to add the docs check by hand also keep a copy that is already in `.claude/checks/`, to match the trial run.
- Second review fix: the test for "after the last answer" expects that rule as a sentence of its own; it asserts the same rule.
- Second review fix: one test was replaced by `test_every_run_names_a_guardrail_with_another_spec_folder`, and `test_the_docs_check_is_copied_only_when_it_is_chosen` was added.

### Accepted gaps
- "Keep everything" stops without naming a `--spec-dir` in `guardrails.json` that differs from `specDir`, although the Plan says "in every run".
  Found in review pass 3 and accepted by the user on 2026-12-31: rare, and every run that changes something names it.
- A yes to Jira and "Change something" were not tried in a real session.

## Retrospective
- **Gaps:** five in the doc, reported by the implementer (invalid JSON, when files are written, any roadmap file, an ignored file, an existing
  copy of the docs check). What happens to `guardrails.json` when `specDir` changes was seen first by the review, and took three passes.
- **Went well:** one chunk, no stop, first attempt, no Blocker or Major in three passes. The manual criteria were run by a script that answers
  the questions of a real session, which shows behaviour where `InitTest` only checks wording.
- **To change:** passes 2 and 3 were both caused by fixes of Minor findings. Such a fix should state its rule for all cases before it is written.
- **Repeated:** a fix for a minor review finding that opens a new hole, because only the reported case was covered (first in CW-4). No static
  check can see it. Candidate: a sentence in `phiwer/agents/implementer.md`, under `Findings:`, to go through the other cases of the same rule
  (first and later run, equal and different values) before the commit. Not a line in `AGENTS.md`.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 6 | 62,516 | 5,712,725 |
| wf-build | 3 | 30,517 | 1,951,134 |
| wf-build-s2 | 3 | 14,241 | 1,746,866 |
| wf-close | 3 | 23,460 | 2,834,482 |
| **grand total** |  | **130,734** | **12,245,207** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
