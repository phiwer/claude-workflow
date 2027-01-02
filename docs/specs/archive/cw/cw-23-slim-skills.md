---
title: Slim the design and close skills
ticket: CW-23
status: built
superseded-by:
tier: medium
implementer: sonnet
implementer_effort: medium
unread: Decision, AC5, AC8
---

# Slim the design and close skills

## Intent
- **Who and what:** a developer pays, on every response, for skill text that most runs never use, and the implementer
  brief is written out twice.
- **Why now:** `/wf-design` is 28.5 KB and uncapped.
- **Outcome:** rarely used instructions load only when needed, the brief has one home, and tests cap the larger skills. The token
  saving is small.

## Decision
Two paths of `/wf-design` that most runs skip, the small ticket and reopening a design, move into references that are
read only then. The implementer brief, and the model and effort for a spec that names none, move into one shared
reference; `/wf-design` still proposes them. No rule changes.

Instead of `{SKILL_DIR}`: `${CLAUDE_PLUGIN_ROOT}` in a `SKILL.md`, and `{PLUGIN_ROOT}` in a file that is read, where
nothing expands. The skills also stop passing `--context` to the token script, so its temporary
files move into git's folder.

- **Placement:** new shared reference `phiwer/references/dispatch-implementer.md`; `small-ticket.md` and `reopen.md` in
  `phiwer/skills/wf-design/references/`.
- **Responsibility:** the shared reference says how an implementer is briefed, and its fallback model.
- **Because:** both use it.
- **Downside:** the build's most important brief is no longer in its `SKILL.md`. The build reads it with the doc, so
  no turn is added.
- **Public interfaces:** none.
- **Expected sizes:** `/wf-design` about 23.8 KB (cap 24,500 bytes), `/wf-close` about 16.7 KB (cap 17,000),
  `/wf-build` under its cap of 9,000.
- **Decided by:** Philip Werner, 2027-01-01

### Alternatives
- The brief stays in `/wf-build`: lost, a close with a gap would read 9 KB.
- The roadmap's 12 KB and 10 KB: lost, at most about 2.5% of tokens saved (estimate).
- Moving the close's gap fixing out: lost, 5 of 9 closes used it.
- Moving the design review out: lost, every medium and large design reads it.

### C1 System context
No change at this level.

```mermaid
---
title: "C1 System context: slimmer skills"
config:
  flowchart:
    wrappingWidth: 400
---
flowchart TB
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets"]:::unchanged
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and rules"]:::unchanged

  Dev -->|starts skills, answers questions| WF
  WF -->|prompts, scripts| CC
  WF -->|reads, commits| Git

  subgraph Legend
    direction LR
    L3[Unchanged]:::unchanged
  end
  Legend ~~~ Dev
```

### C2 Containers
The skills move rarely needed instructions and the shared brief into references.

```mermaid
---
title: "C2 Containers: slimmer skills"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  subgraph CW["claude-workflow [System]#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;#nbsp;"]
    Skills["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase"]:::changed
    Refs["<b>References</b><br/>[Container: Markdown files]<br/>Instructions a skill reads<br/>when it needs them"]:::changed
    Agents["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Scripts["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps"]:::unchanged
  end
  Git["<b>Git repository</b><br/>[External system]"]:::unchanged

  CC -->|loads| Skills
  Skills -->|"reads when needed<br/>(more moved there)"| Refs
  Skills -->|dispatches| Agents
  Skills -->|runs| Scripts
  Scripts -->|reads| Git

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ CC
```

### C3 Components
Three new references; the three skills that read them change.

```mermaid
---
title: "C3 Components: slimmer skills"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  subgraph Plugin["claude-workflow plugin"]
    subgraph Skills["Skills [Container]"]
      Design["<b>wf-design</b><br/>[Component: skill]<br/>Co-designs; reads a rare<br/>path only when taken"]:::changed
      Build["<b>wf-build</b><br/>[Component: skill]<br/>Builds chunk by chunk"]:::changed
      Close["<b>wf-close</b><br/>[Component: skill]<br/>Verifies and closes"]:::changed
    end
    subgraph Refs["References [Container]"]
      Small["<b>small-ticket.md</b><br/>[Component: reference]<br/>Implements a small ticket"]:::new
      Reopen["<b>reopen.md</b><br/>[Component: reference]<br/>Reopens a design"]:::new
      Dispatch["<b>dispatch-implementer.md</b><br/>[Component: reference]<br/>Brief, model and effort<br/>of an implementer"]:::new
    end
  end
  Impl["<b>implementer</b><br/>[Component: agent]<br/>Builds one chunk<br/>or fixes findings"]:::unchanged

  Design -->|reads for a small ticket| Small
  Design -->|reads to reopen| Reopen
  Build -->|reads before the first dispatch| Dispatch
  Close -->|reads before fixing a gap| Dispatch
  Build -->|dispatches| Impl
  Close -->|dispatches| Impl
  Build -->|reads after a short build| Close

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ Plugin
```

## Acceptance criteria
- AC1: When the user confirms the small tier, `/wf-design` shall read `references/small-ticket.md`; `SKILL.md` holds none
  of its numbered items. Test: `phiwer/scripts/tests/test_plugin.py`
- AC2: When the user agrees to reopen a design, `/wf-design` shall read `references/reopen.md`; `SKILL.md` holds none of
  its steps. Test: `phiwer/scripts/tests/test_plugin.py`
- AC3: The brief and the model and effort defaults shall stand in `dispatch-implementer.md` and in neither skill.
  `/wf-build` reads it before the first dispatch, `/wf-close` before it fixes a gap, and either again when it is no longer
  in context. Test: `phiwer/scripts/tests/test_plugin.py`
- AC4: No Markdown file of the plugin shall contain `{SKILL_DIR}`; each file that a skill or reference names exists; a
  skill that reads a file with `{PLUGIN_ROOT}` says what it stands for. Test: `phiwer/scripts/tests/test_plugin.py`
- AC5: When `/wf-build` reads `wf-close/SKILL.md`, both skills shall say that the plugin's path replaces the unexpanded
  variable in every path there. Test: `phiwer/scripts/tests/test_plugin.py`
- AC6: No skill shall pass `--context` for a ticket. A ticket whose earlier phases were recorded with it still gets
  all phases in its total, also when the new context folder does not exist yet. Test: `phiwer/scripts/tests/test_plugin.py`, `phiwer/scripts/tests/test_record_token_usage.py`
- AC7: `/wf-design`, `/wf-close` and `/wf-build` shall stay within 24,500, 17,000 and 9,000 bytes. Test:
  `phiwer/scripts/tests/test_plugin.py`
- AC8 (manual): with `--plugin-dir phiwer` in a scratch repo, with guardrails, a small ticket, a reopened design, a short
  build that closes at once and a later close that fixes a gap use no wrong path, and each close records tokens.
- Default: a moved or repathed instruction says what it said before.
- Unchanged: what each command asks and writes, bar the temporary token files; `/wf-discover` keeps `--context`.

## Scope
- **Out of scope:** trimming rules, moving other steps, other script changes.
- **Stop if:** a cap can only be met by removing or weakening a rule.

## Interfaces and details
Discovery: none. Earlier specs: `CW-7` (`docs/specs/archive/cw/cw-7-one-review-round.md`): still holds, the review stays
in `SKILL.md`.

### Interfaces
- `dispatch-implementer.md` holds: the brief (`Doc:`, `Chunk:`, `Guardrails:`, `Attempts:`, `Findings:`), when the
  `Guardrails:` and `Findings:` lines are left out, and the `model` and `effort` defaults. What each skill checks after
  the dispatch stays in that skill. It says to write the real path in a brief, never `{PLUGIN_ROOT}`; `c4.md` says the
  same for the diagrammer's `Catalogue:` line.
- Only paths written with `{SKILL_DIR}` change. Relative names such as `references/tiers.md` stay and mean the skill's
  folder, also in a reference.
- `small-ticket.md` and `reopen.md` each start with a line that says their step numbers and quoted headings are those
  of `/wf-design`.
- The skill that reads a file defines `{PLUGIN_ROOT}` in one line, before its first such read.
- `/wf-build` has two definitions: one in Step 1 for `dispatch-implementer.md`, one in Step 0 for the other files it
  reads.
- `/wf-build` cannot write the variable's name with `${}`, which would expand. It names it `CLAUDE_PLUGIN_ROOT` and
  writes the expanded value beside it.
- Claude Code 2.1.358 expands `${CLAUDE_PLUGIN_ROOT}` in a `SKILL.md` body and not in a file read with Read (tried with
  a throwaway plugin, 2027-01-01).
- Without `--context`, `record-token-usage.py` also reads `.claude/workflow/` of every checkout (`_context_dirs`).
  `_total` must create the context file's folder before it writes, as `_record` does.
- Tests in `test_plugin.py` search sections of `SKILL.md` for sentences: they follow the moved text.

## Chunks
- **Impact:** `{SKILL_DIR}`: every use, chunk 3. `--context` for a ticket: `wf-design`, `wf-build`, `wf-close`, chunk 3.
  The moved sections: their tests, chunks 1 and 2. `docs/guide/configuration.md` says where the
  token files are: chunk 3. `README.md` names none of these.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-design/references/small-ticket.md`, `phiwer/skills/wf-design/references/reopen.md`, `phiwer/scripts/tests/test_plugin.py` | Move the two paths; may change existing tests: those that read them in `SKILL.md` | AC1, AC2 |
| 2 | `phiwer/references/dispatch-implementer.md`, `phiwer/skills/wf-build/SKILL.md`, `phiwer/skills/wf-close/SKILL.md`, `phiwer/scripts/tests/test_plugin.py` | One home for the brief and the model; may change existing tests: the model defaults | AC3 |
| 3 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-build/SKILL.md`, `phiwer/skills/wf-close/SKILL.md`, `phiwer/skills/wf-init/SKILL.md`, `phiwer/skills/wf-discover/SKILL.md`, `phiwer/skills/wf-design/references/small-ticket.md`, `phiwer/skills/wf-design/references/reopen.md`, `phiwer/skills/wf-design/references/c4.md`, `phiwer/skills/wf-design/references/writing-a-spec.md`, `phiwer/skills/wf-design/references/architecture-decision.md`, `phiwer/references/dispatch-implementer.md`, `phiwer/references/agy.md`, `phiwer/references/guardrails-build.md`, `phiwer/references/guardrails-setup.md`, `phiwer/references/pull-request.md`, `phiwer/scripts/tests/test_plugin.py`, `phiwer/scripts/tests/test_record_token_usage.py`, `phiwer/scripts/record-token-usage.py`, `docs/guide/configuration.md` | One way to write paths; no `--context`; may change existing tests: those on `{SKILL_DIR}` and `-context.json` | AC4, AC5, AC6 |
| 4 | `phiwer/scripts/tests/test_plugin.py`, `phiwer/.claude-plugin/plugin.json`, `ROADMAP.md` | Size caps; version 7.8.0; the roadmap line says the smaller scope | AC7, AC8 |

Chunk notes: 2 after 1, 3 after 2, 4 after 3.
AC8 is checked at the close.

### Chunk progress
- [x] Chunk 1: Move the rare paths of the design into references
- [x] Chunk 2: Share the implementer dispatch
- [x] Chunk 3: Write paths one way and drop `--context` (attempts: 4)
- [x] Chunk 4: Cap the sizes and release
- Build review: CLEAN after 1 pass(es) on 8117150..f2e9eb8; `python3 -m unittest discover -s phiwer/scripts/tests` green (406 tests); main: merged 8117150
- Build review: CLEAN after 1 pass(es) on f2e9eb8..b4071f3; `python3 -m unittest discover -s phiwer/scripts/tests` green (407 tests), `claude plugin test phiwer` green (13 tests); main: merged b88b1ed

## As-built
- The release is 7.8.0. Chunk 4's commit says 7.6.0, but `main` released 7.6.1 and 7.7.0 while the ticket was built.
- Changed by CW-38 (`docs/specs/archive/cw/cw-38-ledger-whole-phase.md`): `record-token-usage.py` has no `--context`.

### Accepted gaps
- AC8 was not run. Philip Werner chose on 2027-01-01 to merge without the manual check and to keep track of bugs. No live
  session has shown that the skills follow the moved instructions and paths; the likeliest place for a wrong path is a
  short build that reads `wf-close/SKILL.md` and closes at once.

### Retrospective
- **Gaps:** no chunk stopped. The doc did not say how a moved step refers back to `SKILL.md`, or how `{PLUGIN_ROOT}` is
  defined between chunks 2 and 3; the implementers filled both in and said so. Chunk 3, the widest one (20 files in the
  plan), reported 4 attempts against a limit of 3.
- **Went well:** four chunks and one review pass with no Blocker or Major. The caps hold after both merges of `main`.
- **To change:** the version clashed with tickets built at the same time, as before. No rule: `check-version.py` in the
  CI catches it. AC8 needed four live runs by hand and was skipped; CW-24 ran its manual check headless, so the user only
  had to judge the result. A manual criterion should say how it is run in that way.
- Seen once: a manual criterion that was too much work to run as written.
