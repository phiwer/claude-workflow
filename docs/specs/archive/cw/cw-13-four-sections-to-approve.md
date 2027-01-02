---
title: Seven sections in a spec, four to approve
ticket: CW-13
status: built
superseded-by:
tier: medium
structure: legacy
implementer: opus
implementer_effort: medium
updated: 2027-01-01
---

# Seven sections in a spec, four to approve

## Problem
- **Who and what:** The developer who approves a spec reads too much. It has up to 15 sections, and what they decide on is spread among text that
  only the builder needs.
- **Why now:** Since CW-9 one definition names the sections, so they can change in one place.
- **Outcome:** The developer approves from the first four of seven sections, about half of today's words. We see it on the next two or three
  tickets, where builders should not stop more often than before.

## Context
The discovery has the seven sections, the questions each answers and what each replaces (its section 4), and the places that know the names (its
section 7). This spec says only what the discovery leaves open.

Discovery: `docs/discovery/spec-sections/2027-01-01-discovery.md`. Earlier specs: `CW-9` (`docs/specs/archive/cw/cw-9-one-structure.md`): changed: the
list of spec sections. `CW-7` (`docs/specs/archive/cw/cw-7-one-review-round.md`): changed: `unread:`
moves at the approval.

### Assumptions
- A1: This ticket is built and closed with the installed plugin 6.1.0, which reads this spec's old sections. Verified: the skills run from the plugin cache.
- A2: `ticket.py` needs no old names for finished specs. Verified: it still gives their state, only without chunks.
- A3: Other projects with open specs or templates in the old structure don't have to be weighed. Said by the user on 2026-12-21.

## Architecture decision
- **Placement:** extend `SPEC_SECTIONS` in `phiwer/scripts/check-docs.py`
- **Responsibility:** `check-docs.py` says what form the documents that agents depend on must have, and checks it.
- **Because:** `check-spec.py` and `archive-spec.py` import it already, and it stays one file that a project can copy.
- **Rejected placement:** a separate file with the names for all scripts: a project would have to copy two files that match.
- **Expected sizes:** 9 names instead of 19; about 10 specs today, some hundreds at most, each read once per run.
- **Decided by:** the user, 2027-01-01

## C4 diagrams

### C1 System context
The workflow writes specs in another form; the systems around it stay as they are.

```mermaid
---
title: "C1 System context: four sections to approve"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Approves a spec from its<br/>first four sections"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets;<br/>now writes specs with<br/>seven sections in two parts"]:::changed
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and<br/>architecture decisions (ADRs)"]:::unchanged
  CI["<b>CI</b><br/>[External system]<br/>Runs the project's checks<br/>on every push"]:::unchanged

  Dev -->|"approves part 1 of a spec, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git
  Git -->|"push starts it"| CI
  CI -->|"runs the docs check"| WF

  subgraph Legend
    direction LR
    L1[Changed]:::changed
    L2[Unchanged]:::unchanged
    L1 ~~~ L2
  end
  Legend ~~~ Dev
```

### C2 Containers
Skills, agents and scripts all name the sections, so they change together.

```mermaid
---
title: "C2 Containers: four sections to approve"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  CC["<b>Claude Code</b><br/>[External system]"]:::unchanged
  CI["<b>CI</b><br/>[External system]<br/>Runs the project's checks"]:::unchanged
  subgraph Sys["claude-workflow [System]"]
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase, with the spec<br/>templates; write and read<br/>the seven sections"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles;<br/>name the new sections"]:::changed
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run on every Bash call"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Hold the one definition of the<br/>sections, and read specs by it"]:::changed
  end
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and ADRs"]:::unchanged

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  CC -->|"before a command"| Hk
  Hk -->|"runs"| Sc
  CI -->|"runs the docs check"| Sc
  Sc -->|"read specs,<br/>move finished specs"| Git

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
`check-docs.py` holds the definition; the others follow it.

```mermaid
---
title: "C3 Components: four sections to approve"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  subgraph Sys["claude-workflow [Containers: scripts, skills, agents]"]
    Design["<b>wf-design</b><br/>[Component: skill, with three templates]<br/>Writes the seven sections;<br/>the approval removes Gates"]:::changed
    Skills["<b>wf-build, wf-close</b><br/>[Component: skills]<br/>Fill in As-built with<br/>the Retrospective"]:::changed
    Agents["<b>Agents</b><br/>[Component: critic, goldfish, implementer,<br/>code-reviewer, researcher]<br/>Name the new sections"]:::changed
    Ticket["<b>ticket.py</b><br/>[Component: script]<br/>Reads Chunk progress,<br/>says where a ticket stands"]:::changed
    C4["<b>c4-section.py</b><br/>[Component: script]<br/>Prints the diagrams from<br/>Decision for a pull request"]:::changed
    Rec["<b>record-token-usage.py</b><br/>[Component: script]<br/>Writes the token ledger"]:::changed
    Check["<b>check-spec.py</b><br/>[Component: script]<br/>Checks the content and the length<br/>of a spec before approval"]:::changed
    Arch["<b>archive-spec.py</b><br/>[Component: script]<br/>Moves a finished spec<br/>to the archive"]:::unchanged
    Guard["<b>run-guardrails.py</b><br/>[Component: script]<br/>Reads the table under Chunks"]:::changed
    Docs["<b>check-docs.py</b><br/>[Component: script]<br/>SPEC_SECTIONS: the one definition<br/>of the seven sections"]:::changed
    Table["<b>Token table in the spec</b><br/>[Component: section]"]:::removed
  end
  Store[("<b>Specs</b><br/>[Files in the project]")]:::unchanged

  Design -->|"runs before review and approval"| Check
  Design -->|"dispatches"| Agents
  Design -->|"writes"| Store
  Skills -->|"runs at the close"| Arch
  Skills -->|"runs"| Rec
  Rec -.-|"no longer writes"| Table
  C4 -->|"splits the sections with"| Check
  Ticket -->|"reads the table with"| Guard
  Check -->|"reads the table with"| Guard
  Check -->|"imports the definition"| Docs
  Arch -->|"imports the definition"| Docs
  Docs -->|"checks"| Store

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L4[Removed]:::removed
    L2 ~~~ L3 ~~~ L4
  end
  Legend ~~~ Sys
```

## Plan
**The definition** gets the seven sections, and Open questions and Gates with the new value `draft`: allowed only while the spec is a draft.

**The approval** removes both. Parts that no reviewer read go from the line of gate 6 to `unread:` in the frontmatter, which is absent when
everything was read. Reopening puts Gates back with all ticked except gate 6, and moves the `unread:` parts out of the frontmatter into `next:` on that line, so that the first round reads them.
A reopened `legacy` spec first gets the new sections, because it is no longer finished, and its `unread:` comes from its old gate 6 line; then `ticket.py` runs again, since only now it shows which chunk
numbers are used. Its text goes where `SPEC_SECTIONS` and the default template say, without the token table and `updated`.
No readers are chosen yet in a reopened design, so the line of gate 6 says `next: first round on <parts>`, and has no `next:` when nothing was unread.
After the approval changed the spec, `/wf-design` runs `check-spec.py` once more.

**Content checks** move with their content: the labels and diagrams to Decision, Impact to Chunks, Rollout (large only) under Interfaces and details,
Retrospective under As-built.

**Length** has two warnings: for part 1 (Intent, Decision, Acceptance criteria, Scope), and for part 1 with Interfaces and details and Impact.

**An interrupted close** fills in what is missing and always records the tokens again. The token script's context file normally has every phase then,
and the last total row of the ledger counts. On another machine phases can be missing: `/wf-close` compares the printed table with the ledger, as today, and
tells the user which are not in the total.

**Old specs.** CW-3 to CW-9 get `structure: legacy`, and this spec gets it when it is archived. Until then the test that runs the docs check on this repo
ignores problems of files under `docs/specs/cw/cw-13-`.

### Alternatives
- C4 only for the levels that change, as the roadmap says: lost because the user wants all three in every spec.
- `unread:` in Decision or in the commit message: lost because it adds bookkeeping to part 1, or has to be searched for.
- An interrupted close that looks for `ALL_PHASES_TOTAL` in the ledger: lost because it is one more condition, and the resumed session's tokens go missing.
- A limit for part 1 alone: lost because text would move to part 2 unseen.
- Accept `structure: legacy` on any `approved` spec: lost because it loosens the check for good, for one ticket.
- Convert this spec in its last chunk: lost because the installed plugin that closes it refuses the new names.

## Interfaces
Sections, in this order:

| Section | Value | `check-spec.py` also requires |
|---|---|---|
| Intent | `approved` | |
| Decision | `approved` | the labels below; `### Alternatives` with an item; `### C1`, `### C2` and `### C3`, each with a Mermaid block |
| Acceptance criteria | `approved` | as today |
| Scope | `approved` | **Out of scope:**, **Stop if:** |
| Interfaces and details | `approved` | `### Rollout` with text when `tier` is `large` |
| Chunks | `approved` | **Impact:**, the table, `### Chunk progress`, as today |
| Open questions, Gates | `draft` | Gates is there when the spec's own status is `draft`; Open questions is absent or `None` |
| As-built | `approved`, empty until `built` | |

- **Labels of Decision:** Placement, Responsibility, Because, Downside, Public interfaces, Expected sizes, Decided by; ADRs is optional. Above them stands the approach in prose, below
  them Alternatives (the rejected placement first), `### Assumptions` (only what is not proven; optional) and the diagrams.
  The prose is not checked, but the placeholder that the templates have there is refused when it is left.
- **Interfaces and details** starts with the line `Discovery: … Earlier specs: …`. The extra sections of the domain and frontend templates
  become `###` headings in it. With nothing to say it holds `None.`
- **As-built** of a `built` spec has text above its first `###` heading, then `### Accepted gaps` if there are any, then `### Retrospective` with
  text. Later lines go above the first `###` heading. `check-docs.py` checks the text and the Retrospective,
  not the order of the two headings.
- **Frontmatter:** `updated` goes from specs and stays required in ADRs. `unread: AC4, chunk 2` is optional.
- **A draft section in an `approved` or `built` spec:** `Gates: only in a draft`. A `superseded` one may have it.
- **Length:** medium 600 and 1,500 words, large 1,000 and 3,000. Counted as today, without diagrams, tables and code.
  Impact ends at a table, a heading, "Chunk notes:" or the next label that is not indented. A label starts its line, without a bullet or after `-`, `*`, `+` or a number.

```
spec: OK (540 words to approve, 900 with the details)
warning: 712 words to approve, over the limit of 600 for medium: cut, or split the ticket
warning: 1612 words with the details, over the limit of 1500 for medium: cut, or split the ticket
```

`c4-section.py` prints the C4 subsections of Decision whole, with their headings and the text above each diagram, under the heading `## C4 diagrams`, which `pull-request.md` looks for. `record-token-usage.py` loses
`--artifact`; `--mode total` still prints the table and writes the ledger row.

## Acceptance criteria
- AC1: A spec with the seven sections passes at `approved`, and each missing, empty, unknown or misplaced one is named. `## Plan` is unknown. Test: `test_docs_and_archive.py`
- AC2: Gates or Open questions in an `approved` or `built` spec gives `only in a draft`; in a `superseded` one it passes. `check-spec.py` accepts both in a draft. Test: `test_docs_and_archive.py`, `test_check_spec.py`
- AC3: A `built` spec fails without text above the first `###` of As-built, and without `### Retrospective` or its text. Test: `test_docs_and_archive.py`
- AC4: `check-spec.py` names a missing Gates in a draft, and passes an `approved` spec without it. Test: `test_check_spec.py`
- AC5: A spec without `updated` passes; an ADR without it fails. Test: `test_docs_and_archive.py`
- AC6: `check-spec.py` names each missing label, diagram, Alternatives item, Impact and (large) Rollout. Test: `test_check_spec.py`
- AC7: 601 words in part 1 of a medium spec warn and 600 don't; long details or a long Impact warn only for the second limit; exit code 0. Test: `test_check_spec.py`
- AC8: `run-guardrails.py` and `ticket.py` read the table and Chunk progress under `## Chunks`; without that heading `run-guardrails.py` says so. Test: `test_run_guardrails.py`, `test_ticket.py`, `test_commit_gate.py`
- AC9: `c4-section.py` prints the C4 subsections and nothing else of Decision; without diagrams it exits with 1. Test: `test_c4_section.py`
- AC10: The three templates have the sections of the definition, and none has `updated`. Test: `test_templates.py`
- AC11: The docs check passes on this repo, but for this spec while it is open. Test: `test_docs_and_archive.py`
- AC12: `/wf-close` passes no `--artifact`, always goes on from the token step when it was interrupted, names a phase that the total lacks, and writes one `### Retrospective` in As-built. Test: `test_plugin.py`
- AC13: `/wf-design` removes Gates and Open questions at the approval and writes `unread:`; a reopened design moves it to gate 6, in a `legacy` spec from the old gate 6 line, and converts such a spec before it numbers chunks. Test: `test_plugin.py`
- AC14: No skill, agent or reference names a section that is gone. Test: `test_plugin.py`. It searches for Architecture decision, Boundaries, Implementation and Token Usage
  as written here, for C4 diagrams in quotes or before "section", and for Problem, Context, Plan, Interfaces and Rollout in quotes, before "section", or after "the doc's", "in" or "under". Allowed are "Interfaces and details", a file's own headings, `### Interfaces`
  and `### Rollout`, the name of gate 7, and the heading "C4 diagrams" of a pull request.
- Default: a spec that cannot be judged is a problem.
- Unchanged: ADR sections, the ledger's format, exit codes, `### Chunk progress`, and the lines of commit messages.

## Boundaries
- **Impact:** the old names stand in the places the discovery lists, and also in `phiwer/references/guardrails.md`, `architecture-decision.md`, `tiers.md`, `adr-template.md`
  and `phiwer/agents/researcher.md`: chunks 1 to 3. Without quotes they stand in `wf-design` (Steps 1, 3 and 4), `wf-build` (Step 1), `implementer.md` and `researcher.md`. `--artifact` is used only by `/wf-close`: chunk 2. `wf-discover` has sections of its own and stays. "Verification in
  older docs" in two agents and `/wf-close` goes, since no open spec has it.
- **Out of scope:** ADRs, discoveries, how a spec is reviewed, the text of finished specs, renaming Python functions.
- **Stop if:** an archived spec other than CW-3 to CW-9 fails the docs check.

## Implementation
| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/check-docs.py`, `phiwer/scripts/check-spec.py` | The definition, `draft` sections, As-built, content checks, two limits | AC1, AC2, AC3, AC4, AC5, AC6, AC7 |
| 1 | `phiwer/scripts/run-guardrails.py`, `phiwer/scripts/ticket.py`, `phiwer/scripts/c4-section.py` | The new headings, also in the messages | AC8, AC9 |
| 1 | `phiwer/skills/wf-design/references/templates/default.md`, `phiwer/skills/wf-design/references/templates/frontend.md`, `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md` | The seven sections, Open questions and Gates; the comments ask the questions of the discovery | AC10 |
| 1 | `phiwer/scripts/tests/fixtures/spec.md`, `phiwer/scripts/tests/test_docs_and_archive.py`, `phiwer/scripts/tests/test_check_spec.py`, `phiwer/scripts/tests/test_run_guardrails.py`, `phiwer/scripts/tests/test_ticket.py`, `phiwer/scripts/tests/test_commit_gate.py`, `phiwer/scripts/tests/test_c4_section.py`, `phiwer/scripts/tests/test_templates.py` | New cases; may change existing tests: their sample specs have the old sections | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10 |
| 1 | `docs/specs/archive/cw/cw-3-jira-status-only.md`, `docs/specs/archive/cw/cw-4-commit-gate.md`, `docs/specs/archive/cw/cw-5-ticket-state.md`, `docs/specs/archive/cw/cw-6-implementers-commit.md`, `docs/specs/archive/cw/cw-7-one-review-round.md`, `docs/specs/archive/cw/cw-8-lean-init.md`, `docs/specs/archive/cw/cw-9-one-structure.md` | The line `structure: legacy`, nothing else | AC11 |
| 2 | `phiwer/scripts/record-token-usage.py`, `phiwer/skills/wf-close/SKILL.md`, `phiwer/skills/wf-build/SKILL.md` | No token table or `updated`; resuming; As-built with the Retrospective; the new names | AC12 |
| 2 | `phiwer/scripts/tests/test_record_token_usage.py`, `phiwer/scripts/tests/test_plugin.py` | New cases; may change existing tests: they quote the old sentences | AC12 |
| 3 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-init/SKILL.md`, `phiwer/skills/wf-design/references/writing-a-spec.md`, `phiwer/skills/wf-design/references/gates.md`, `phiwer/skills/wf-design/references/c4.md`, `phiwer/skills/wf-design/references/architecture-decision.md`, `phiwer/skills/wf-design/references/tiers.md`, `phiwer/skills/wf-design/references/adr-template.md` | The approval from part 1, `unread:`, reopening, the two rules of the discovery's section 4, the limits, the new names | AC13, AC14 |
| 3 | `phiwer/agents/critic.md`, `phiwer/agents/goldfish.md`, `phiwer/agents/implementer.md`, `phiwer/agents/code-reviewer.md`, `phiwer/agents/researcher.md` | The new names; the critic also reports what the developer could object to but stands only in part 2 | AC14 |
| 3 | `phiwer/references/pull-request.md`, `phiwer/references/guardrails.md`, `README.md` | The new names, limits and frontmatter | AC14 |
| 3 | `phiwer/.claude-plugin/plugin.json`, `phiwer/scripts/tests/test_plugin.py` | Version 7.0.0, since project templates with the old sections stop working; new cases; may change existing tests: they quote the old sentences | AC13, AC14 |

Chunk notes: 2 and 3 need 1; 3 needs 2. This spec keeps its old sections, also if it is reopened before the close. At the close, add `structure: legacy` after the archive step, and run the
script tests before the push.

### Chunk progress
- [x] Chunk 1: The definition, the scripts that read it, and the templates
- [x] Chunk 2: The close without the token table
- [x] Chunk 3: Design skill, agents, references and version
- Build review: CLEAN after 1 pass(es) on a413051a..e4729327; `python -m unittest discover -s phiwer/scripts/tests` (300 tests), `.github/check-version.py origin/main` green; main: not checked: `git fetch` was refused (SSH key), not behind the local `origin/main`; confirmed findings: both 1, only claude 1, only agy 2
- Build review: CLEAN after 2 pass(es) on a413051a..c9dd11e9, the second over the fix b7ca73e6 only; `python -m unittest discover -s phiwer/scripts/tests` (303 tests), `.github/check-version.py origin/main` green; main: up to date; confirmed findings: both 0, only claude 1 (nit), only agy 0

## Open questions
None

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic); round 2 (goldfish, critic); unread: Plan (the approval), AC13, AC14, chunk notes, accepted by the user on 2027-01-01
- [x] 7. Architecture decision made by the user

## As-built

- Chunk 1: `run-guardrails.py` and `ticket.py` call the table "Chunks table" in their messages; `parse_implementation_table` keeps its name, since
  renaming functions is out of scope.
- Chunk 1: `check-spec.py` reads the chunk ticks only under `### Chunk progress`, the one place where `ticket.py` reads them; before, ticks anywhere in
  the section counted.
- Chunk 1: an empty Impact, Out of scope or Stop if no longer passes because a table or another label follows it.
- Chunk 1, not seen failing: `CheckSpecTests`, the cases about Alternatives, labels, Rollout, Gates and word limits: first they failed only because every
  section name was unknown; each was seen failing afterwards with its check taken out.
- Chunk 1, not seen failing: `C4SectionTests.test_without_a_diagram_it_prints_nothing`: the exit code was 1 before too.
- Chunk 2: `/wf-close` says to write in As-built that nothing differs when that is so, because `check-docs.py` wants text there in a `built` spec.
- Chunk 2, not seen failing: `SharedSessionTests.test_the_total_is_printed_and_goes_into_the_ledger` and
  `SharedSessionTests.test_a_close_that_goes_on_adds_a_total_with_every_phase`: the script did this before, the tests keep it.
- Chunk 3: README has a part "Coming from 6.x", which the spec did not ask for: open tickets, finished specs, project templates and copies of
  `check-docs.py` need a step by hand.
- Chunk 3: the search for old section names (AC14) also covers `README.md`, and "Verification in older docs".
- Chunk 3: a new test compares the word limits in `writing-a-spec.md` and `README.md` with those in `check-spec.py`.
- Chunk 3, not seen failing: `SectionNamesTest.test_the_search_finds_the_old_names_and_lets_the_new_ones_pass`: it tests the search of the test itself.
- Review fixes: an indented Out of scope, Stop if or Impact label is now reported as missing, since an indented label does not end the text before it.
- Review fixes: the labels of Decision have a check of their own in `check-spec.py`, which still accepts a label that is only mentioned in inline code.
- Review fixes, not seen failing: `CheckSpecTests`, the cases in loops: each test was seen failing at its first wrong case, the later cases in the same
  loop were not seen one by one.
- Review fixes: `/wf-close` names a reopened ticket as a second cause of a phase missing from the total; Plan names only another machine.
- Also on this branch, outside the file plan: CW-13 in `ROADMAP.md`, the token ledger of this ticket, and a line in As-built of CW-7 and CW-9.
- Known limit: an indented label is reported as "missing", without a hint that the indent is the cause.
- Changed by CW-38 (`docs/specs/archive/cw/cw-38-ledger-whole-phase.md`): no `ALL_PHASES_TOTAL` row is added; `--mode total` sums the phase rows and writes nothing.

## Retrospective
- **Gaps:** eight in the doc, reported by the implementers: where a text ends that is counted, what is not checked, and the details of reopening.
  None stopped a chunk.
- **Went well:** three chunks and the fix, each on the first attempt. The findings file named the lesson of CW-4 (a fix for a minor finding opens a new
  hole when only the reported case is tested) and the neighbouring cases to test; the second review found no new hole.
- **Went well:** `agy` gave a report in both runs. In the first it found two minor things that Claude's reviewer did not.
- **To change:** `git fetch` and `git push` need the user's security key, so a session cannot do them alone. The first review ran without knowing
  whether `main` had moved.
- Seen once: a check and the template it judges disagreed (the comment above `None` in Open questions), because no test ran that check on the section
  as the template has it.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 7 | 104,464 | 7,322,161 |
| wf-build | 5 | 87,119 | 5,644,773 |
| wf-close | 3 | 24,247 | 2,261,702 |
| **grand total** |  | **215,830** | **15,228,636** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
