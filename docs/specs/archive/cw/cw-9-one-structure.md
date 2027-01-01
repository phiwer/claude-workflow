---
title: Give specs and ADRs one structure that is checked
ticket: CW-9
status: built
superseded-by:
structure: legacy
tier: medium
implementer: opus
implementer_effort: medium
updated: 2027-01-01
---

# Give specs and ADRs one structure that is checked

## Problem
- **Who and what:** Developers and agents read earlier specs and ADRs to learn why the code is as it is. Finished specs differ from
  each other, because closing a ticket adds sections that no template knows, and nothing looks at a spec's sections after its approval.
  ADRs have a template, but only their status and rule are checked.
- **Why now:** Of the six specs closed since CW-3, two have a section in the wrong place.
- **Outcome:** Every spec and ADR has the sections of its kind, in one order, from the first draft to the archive. A file that differs
  fails the docs check, locally and in CI.

## Context
The structure of a spec is written down in five places: the three templates in `phiwer/skills/wf-design/references/templates/`, `ALWAYS` and
`ORDER` in `phiwer/scripts/check-spec.py`, and the list in `writing-a-spec.md`. `test_templates.py` has a sixth copy.

`/wf-close` adds what none of them name: `## Retrospective` (Step 3) and `## Token Usage (all phases)` (`record-token-usage.py`, at the end of the
file). It records accepted gaps under Open questions, which stands before Gates in the templates. CW-3 and CW-8 have it after As-built. Closing a reopened ticket
appends a second Retrospective.

`check-spec.py` runs only in `/wf-design`. `archive-spec.py`, which `/wf-close` runs after the token table is written, refuses a single spec
without As-built or Retrospective and looks at no other section.

`check-docs.py` is one file without dependencies, because `/wf-init` copies it to `.claude/checks/` for CI. For specs it checks only that the
finished ones are in the archive, and it skips a file without `ticket` or `status`. It accepts an ADR's status in a list, a section or
the frontmatter. So do `list-adrs.py` and `check-rule-coverage.py`. This repo has no ADRs, and runs the docs
check nowhere: its CI runs only the script tests.

Discovery: none. Earlier specs: `CW-4` (`docs/specs/archive/cw/cw-4-commit-gate.md`) and `CW-8`
(`docs/specs/archive/cw/cw-8-lean-init.md`, the docs check in `/wf-init`): still hold.

### Assumptions
- A1: Other projects that use the plugin don't have to be weighed. Said by the user on 2026-12-21. So an older copy of `check-docs.py` may refuse a newer template, and ADRs in another format fail.
- A2: With the four archived specs repaired and WF-1 to WF-3 marked, every archived spec here passes. Verified with a trial script.

## Architecture decision
- **Placement:** extend `phiwer/scripts/check-docs.py`; `check-spec.py` and `archive-spec.py` import the structure from it.
- **Responsibility:** `check-docs.py` says what form the documents that agents depend on must have, and checks it.
- **Because:** it already checks specs and ADRs, and it has to stay one file that can be copied.
- **Rejected placement:** a new `structure.py` that the checks import: each project would need two copied files that match.
- **Expected sizes:** 19 spec sections and 4 ADR sections; about 10 specs today, some hundreds at most, each read once per run.
- **Decided by:** the user, 2026-12-31

## C4 diagrams

### C1 System context
The plugin checks the structure of every spec and ADR; the systems around it stay as they are.

```mermaid
---
title: "C1 System context: one structure for specs and ADRs"
config:
  flowchart:
    wrappingWidth: 360
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Dev(["<b>Developer</b><br/>[Person]<br/>Decides and approves"]):::unchanged
  WF["<b>claude-workflow</b><br/>[System: Claude Code plugin]<br/>Designs, builds and closes tickets;<br/>now checks the structure of<br/>every spec and ADR"]:::changed
  CC["<b>Claude Code</b><br/>[External system]<br/>Runs skills, subagents and hooks"]:::unchanged
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and<br/>architecture decisions (ADRs)"]:::unchanged
  CI["<b>CI</b><br/>[External system]<br/>Runs the project's checks<br/>on every push"]:::unchanged

  Dev -->|"starts skills, answers questions"| WF
  WF -->|"prompts, scripts"| CC
  WF -->|"reads, commits"| Git
  Git -->|"push starts it"| CI
  CI -->|"runs the docs check, which fails on<br/>a spec or ADR that differs"| WF

  subgraph Legend
    direction LR
    L1[Changed]:::changed
    L2[Unchanged]:::unchanged
    L1 ~~~ L2
  end
  Legend ~~~ Dev
```

### C2 Containers
The definition is in the scripts; the skills write what it asks for.

```mermaid
---
title: "C2 Containers: one structure for specs and ADRs"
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
    Sk["<b>Skills</b><br/>[Container: Markdown prompts]<br/>One per phase, with the<br/>spec and ADR templates"]:::changed
    Ag["<b>Agents</b><br/>[Container: Markdown prompts]<br/>Fresh-context roles"]:::unchanged
    Hk["<b>Hooks</b><br/>[Container: hooks.json]<br/>Run on every Bash call"]:::unchanged
    Sc["<b>Scripts</b><br/>[Container: Python]<br/>Deterministic steps; hold the<br/>one definition of the structure"]:::changed
  end
  Git["<b>Git repository</b><br/>[External system]<br/>Code, specs and ADRs"]:::unchanged

  CC -->|"loads"| Sk
  Sk -->|"dispatches"| Ag
  Sk -->|"runs"| Sc
  CC -->|"before a command"| Hk
  Hk -->|"runs"| Sc
  CI -->|"runs the docs check"| Sc
  Sc -->|"read specs and ADRs,<br/>move finished specs"| Git

  subgraph Legend
    direction LR
    L0[Changed]:::changed
    L1[Unchanged]:::unchanged
    L0 ~~~ L1
  end
  Legend ~~~ CC
```

### C3 Components
`check-docs.py` holds the one definition, and two scripts import it.

```mermaid
---
title: "C3 Components: one structure for specs and ADRs"
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  CI["<b>CI</b><br/>[External system]<br/>Runs the project's checks"]:::unchanged
  subgraph Sys["claude-workflow [Containers: scripts, skills]"]
    Design["<b>wf-design</b><br/>[Component: skill, with spec and ADR templates]<br/>Creates specs and ADRs"]:::changed
    Close["<b>wf-close</b><br/>[Component: skill]<br/>Records accepted gaps in As-built,<br/>writes the retrospective"]:::changed
    Other["<b>wf-build, wf-init</b><br/>[Component: skills]<br/>Write above the accepted gaps,<br/>say what a template may contain"]:::changed
    Spec["<b>check-spec.py</b><br/>[Component: script]<br/>Checks the content of a spec<br/>before approval"]:::changed
    Arch["<b>archive-spec.py</b><br/>[Component: script]<br/>Moves a finished spec to the archive,<br/>refuses one that differs"]:::changed
    Lists["<b>Section lists in check-spec.py</b><br/>[Component: constants ALWAYS and ORDER]"]:::removed
    Docs["<b>check-docs.py</b><br/>[Component: script]<br/>Holds the one definition of the structure<br/>and checks every spec and ADR against it"]:::changed
  end
  Store[("<b>Specs and ADRs</b><br/>[Files in the project]")]:::unchanged

  Design -->|"runs before review and approval"| Spec
  Close -->|"runs at the close"| Arch
  Spec -.- Lists
  Spec -->|"imports the structure"| Docs
  Arch -->|"imports the structure"| Docs
  CI -->|"runs on every push"| Docs
  Docs -->|reads| Store
  Arch -->|moves| Store
  Other -->|"wf-build writes As-built"| Store

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L4[Removed]:::removed
    L2 ~~~ L3 ~~~ L4
  end
  Legend ~~~ CI
```

## Plan
**One definition.** `check-docs.py` holds the tables under Interfaces. A
section may be there earlier, so a reopened spec keeps its Retrospective. One function returns the structure
problems, sections and frontmatter, of a text for a kind and a status. It replaces those checks in `check-spec.py`, and the test for As-built and Retrospective in `archive-spec.py`.

**Who asks for which status.** `check-docs.py` uses the status in the file. `check-spec.py` always asks for `approved`. `archive-spec.py` asks for the file's own status, for a single spec that is not restored.

**Shared frame.** Both kinds have the frontmatter keys `title`, `status`, `updated` and `superseded-by`.
The rule of an ADR is a line in its text, because a sentence with colons or backticks can make YAML invalid.

**Unknown sections are refused.** The extra sections of the bundled templates are in the list. A project's own content goes under a `###`
heading in a known section, also in a project template. `/wf-design` moves the content of an unknown section in a project template under a
`###` heading in the section where it fits best, and tells the user.

**Accepted gaps** go under `### Accepted gaps`, the last heading in As-built; lines added to As-built later go above it.

**Old specs.** WF-1, WF-2 and WF-3 get the frontmatter line `structure: legacy`, and their sections are not checked.
`archive-spec.py` refuses that line in a single `built` spec that it would move, so no new spec closes with it. In CW-3, CW-6, CW-7 and CW-8 the
text under Open questions moves to Accepted gaps, word for word, and the section goes away; the reference to it in CW-3's Retrospective follows.

**This repo.** A script test runs the docs check on the repo's own files, so CI needs no new step.

### Alternatives
- Identical sections in specs and ADRs: lost because most would be empty in an ADR.
- Read the structure from the templates: lost because CI has no plugin.
- Accepted gaps under Open questions: lost because that section means undecided.
- Unknown sections allowed, or allowed when declared: lost because a misspelled one passes, or needs one more setting.
- `date` as the key, as in MADR: lost because every spec and script that reads `updated` would change.
- Rewrite WF-1 to WF-3: lost because it would need decisions that never existed.
- Check only open specs: lost because mistakes at the close stay.

## Interfaces
Sections of a spec, in this order. "Large" means required from `approved` when `tier` is `large`.

| Section | Required from |
|---|---|
| Problem, Context, Architecture decision, C4 diagrams, Plan | `approved` |
| Domain model, Screens and states, State and data flow, Access and texts, Interfaces | never |
| Rollout | large |
| Acceptance criteria, Boundaries, Implementation | `approved` |
| Open questions | never; from `approved` on it is empty of questions: absent or `None` |
| Gates, As-built | `approved`; As-built may be empty until `built` |
| Retrospective | `built` |
| Token Usage (all phases) | never |

Sections of an ADR: Context, Decision, Alternatives, Consequences; required from every status but `proposed`. A `superseded` spec requires none, like a `draft`.
Where sections are required, optional ones that are there hold text too. A comment is not text.

| Key | Spec | ADR |
|---|---|---|
| `title`, `updated` | filled in | filled in |
| `status`, exactly as written here | `draft`, `approved`, `built`, `superseded` | `proposed`, `accepted`, `rejected`, `deprecated`, `superseded` |
| `superseded-by` | filled in when `superseded` | same |
| `ticket`, `tier` | filled in; `tier` is `medium` or `large` | not used |
| `structure` | `legacy`, only when `built` or `superseded` | `legacy` |

A comment after a value is not part of it. A placeholder is text in angle brackets that starts with a letter, such as `<the decision>`; a lone `<`, type parameters
(`List<String>`) and inline code are not. A lone HTML tag is one, unless it is in backticks. With `legacy`, only `status`, the `**Rule:**` line of an ADR, and the `ticket` and place of a spec are checked.

A spec is a Markdown file under the spec folder named `<ticket ID>-*.md`, with the ID pattern of `ticket.py`, or with a `ticket` or a `status` in its frontmatter.

Output:

```
docs: PROBLEMS
- docs/specs/archive/cw/cw-9-one-structure.md: unknown section: Limits
- docs/specs/archive/cw/cw-9-one-structure.md: missing section: Boundaries
- docs/adr/0001-ids.md: sections are not in order: Context, Decision, Alternatives, Consequences
```

The message about order shows the full list of the definition. A wrong status gives `status is 'Draft', not one of ...`, for both kinds, and a wrong
`structure` gives `frontmatter: structure is ...`. Other texts: as in `check-spec.py`.

For section headings, what opens and closes a code block follows CommonMark.

For structure problems `archive-spec.py` prints `archive: <doc> has problems:` with one `- <problem>` line each, and exits with 2.

A spec with a missing or unknown status has that as a problem, and its sections are judged as in a draft; those of such an ADR as in a
`proposed` one.

The new ADR template starts like this; the text around it names the allowed values, because `list-adrs.py` shows a comment as status, and says to quote a title with a colon.
`**Rule:**` and `**Enforced by:**` stand under Decision:

```
---
title: <the decision>
status: proposed
superseded-by:
updated: <YYYY-MM-DD>
---

# ADR-<number>: <the decision>
```

## Acceptance criteria
- AC1: A `## Limits` in a spec or ADR of any status gives `unknown section: Limits`; inside a code block it does not. Test: `test_docs_and_archive.py`
- AC2: A section in the wrong place or there twice is named, at any status. Test: `test_docs_and_archive.py`
- AC3: A `draft` spec with missing and empty sections passes. With `approved` each required one is named, and an empty optional one; with `built` also a missing Retrospective
  and an empty As-built. A `superseded` spec passes like a `draft`. A `large` spec without Rollout fails from `approved` on. Test: `test_docs_and_archive.py`
- AC4: A `built` spec with a gap under Open questions fails; under `### Accepted gaps` it passes. Test: `test_docs_and_archive.py`
- AC5: A `built` spec with `structure: legacy` and other sections passes, and still fails outside the archive. An `approved` one with that line fails. Test: `test_docs_and_archive.py`
- AC6: `b2b-1-one.md` without `ticket` or `status` fails, and so does `notes.md` with only one of them; `notes.md` with neither is ignored. Test: `test_docs_and_archive.py`
- AC7: `check-spec.py` names the structure problems of an `approved` spec, also when the status is `draft`. Retrospective and Token Usage are, like As-built, not
  searched for placeholders and not counted. Test: `test_check_spec.py`
- AC8: `archive-spec.py` refuses a single `built` spec with a structure problem, names the problem and moves nothing, also one with `structure: legacy`; `--all` and `--restore` work as before. CRLF files are judged alike. Test: `test_docs_and_archive.py`
- AC9: An ADR with its status only in a list or a `## Status` section fails; one as in the new template passes; `Accepted` fails; `superseded` with only a comment after `superseded-by:` fails.
  An accepted `legacy` one without a rule still warns. Test: `test_docs_and_archive.py`
- AC10: `list-adrs.py` shows the title, status and rule of an ADR written from the new template. Test: `test_list_adrs.py`
- AC11: The sections of each bundled template are those of the list, in order, without Retrospective, Token Usage and the extra sections of the other templates. The
  template in `adr-template.md` has the four of an ADR. Test: `test_templates.py`
- AC12: `/wf-close` writes accepted gaps under `### Accepted gaps` in As-built, and later lines above it, as `/wf-build` does; and one Retrospective, directly after As-built, that it extends when there is one. Test: `test_plugin.py`
- AC13: The docs check passes on this repo. Test: `test_docs_and_archive.py`
- Default: a spec or ADR that cannot be judged is a problem.
- Unchanged: the checks of `AGENTS.md` and `CLAUDE.md`, the options and exit codes of the three scripts, the warning for a missing `**Rule:**`, and the content checks of `check-spec.py`.

## Boundaries
- **Impact:** `ALWAYS` and `ORDER`: only `check-spec.py`, chunk 1. `check_spec.split` is used by `c4-section.py` and stays available there. The section lists in
  `writing-a-spec.md` and `README.md`, and what a project template must keep (`README.md`, `wf-init`, `wf-design`): chunks 1 to 3. `list-adrs.py` and
  `check-rule-coverage.py` still read other ADR formats, for projects without the docs check.
- **Out of scope:** another list of sections (CW-13); discoveries; ADRs in AsciiDoc; repairing files; the version number.
- **Stop if:** an archived spec other than the seven named fails the check.

## Implementation
| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/check-docs.py` | The definition, the structure function, the check of every spec | AC1, AC2, AC3, AC4, AC5, AC6 |
| 1 | `phiwer/scripts/check-spec.py` | Uses it; `ALWAYS`, `ORDER` and its own section checks go | AC7 |
| 1 | `phiwer/scripts/tests/test_docs_and_archive.py`, `phiwer/scripts/tests/test_check_spec.py`, `phiwer/scripts/tests/test_templates.py` | New cases; may change existing tests: the sample specs have too few sections, `SHARED` and `OWN` go, `## X` and `## Limits` are now unknown | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC11 |
| 1 | `phiwer/skills/wf-design/references/writing-a-spec.md` | "Sections": points to the definition, says that own content goes under `###` | AC7 |
| 2 | `phiwer/scripts/archive-spec.py` | Uses the structure function | AC8 |
| 2 | `phiwer/skills/wf-close/SKILL.md`, `phiwer/skills/wf-build/SKILL.md` | Accepted gaps, where later lines go, Retrospective, what the archive step refuses | AC12 |
| 2 | `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-init/SKILL.md` | What a project template may contain | AC1 |
| 2 | `phiwer/scripts/tests/test_docs_and_archive.py`, `phiwer/scripts/tests/test_plugin.py` | New cases; may change existing tests: the sample spec of the archive tests has too few sections | AC8, AC12 |
| 3 | `phiwer/scripts/check-docs.py` | ADRs: frontmatter and sections | AC1, AC2, AC9 |
| 3 | `phiwer/skills/wf-design/references/adr-template.md`, `phiwer/skills/wf-design/references/architecture-decision.md` | The new template; replacing an ADR changes `status`, `superseded-by` and `updated` in the old one; a project's own template needs these sections | AC9, AC11 |
| 3 | `phiwer/references/guardrails-setup.md`, `README.md` | What the docs check finds, the sections, `structure: legacy`, project templates | AC5, AC9 |
| 3 | `phiwer/scripts/tests/test_docs_and_archive.py`, `phiwer/scripts/tests/test_list_adrs.py`, `phiwer/scripts/tests/test_templates.py` | New cases; may change existing tests: the sample ADRs have their status in a list | AC1, AC2, AC9, AC10, AC11 |
| 4 | `docs/specs/archive/cw/cw-3-jira-status-only.md`, `docs/specs/archive/cw/cw-6-implementers-commit.md`, `docs/specs/archive/cw/cw-7-one-review-round.md`, `docs/specs/archive/cw/cw-8-lean-init.md` | Open questions to Accepted gaps, and the reference in CW-3's Retrospective | AC4, AC13 |
| 4 | `docs/specs/archive/wf/wf-1-jira-integration.md`, `docs/specs/archive/wf/wf-2-discovery.md`, `docs/specs/archive/wf/wf-3-build-guardrails.md` | `structure: legacy` | AC5, AC13 |
| 4 | `phiwer/scripts/tests/test_docs_and_archive.py` | The check on this repo | AC13 |

Chunk notes: 2 and 3 need 1; 4 needs all. The close of this ticket may run with the installed, older plugin: put accepted gaps under `### Accepted gaps`
by hand, and run the script tests after the archive step, before the push.

### Chunk progress
- [x] Chunk 1: One definition of a spec's sections
- [x] Chunk 2: The close keeps the structure
- [x] Chunk 3: ADRs in the same frame
- [x] Chunk 4: The specs of this repo pass
- Build review: CLEAN after 2 pass(es) on f5612a7..d4637f3; `python3 -m unittest discover -s phiwer/scripts/tests` (263 tests) and `check-docs.py --spec-dir docs/specs` green; main: merged f5612a7; confirmed findings: both 0, only claude 1, only agy 0 (agy timed out in pass 1)
- Build review: CLEAN after 1 pass(es) on ea3de20..583c148 (the fixes of the close); `python3 -m unittest discover -s phiwer/scripts/tests` (268 tests) and `check-docs.py --spec-dir docs/specs` green; main: up to date; confirmed findings: both 0, only claude 0, only agy not known (agy timed out)

## Open questions
None

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic); round 2 (goldfish, critic); unread: C3, Interfaces (superseded, file names, template), AC3, AC6, AC8, chunk 4, accepted by the user on 2026-12-31
- [x] 7. Architecture decision made by the user

## As-built
- Chunk 1: a heading inside an HTML comment that starts its line is not a heading, so a section that was commented out does not count as present.
  This also holds for `check_spec.split`.
- Chunk 1: the rule for Open questions is stricter than it was in `check-spec.py`: only `None` passes, not a text that starts with it.
- Chunk 2: `/wf-close` says to set `superseded-by` in an earlier spec instead of to add it, because the templates already have the key and a second,
  empty one would fail the check.
- Chunk 2: an extra test in `test_plugin.py` checks what `/wf-design` and `/wf-init` say about project templates.
- Chunk 2, not seen failing: `ArchiveTests.test_windows_line_ends` (a good CRLF spec was already archived with its line ends kept) and
  `ArchiveTests.test_all_and_restore_do_not_judge_the_structure` (guards behaviour that stays as it was).
- Chunk 3, not seen failing: `CheckDocsTests.test_adr_legacy` and the legacy case of `CheckDocsTests.test_missing_rule_warns` (no ADR sections were
  checked before); both fail when the legacy branch for ADRs is taken out.
- Review: chunk 3 let a `superseded` ADR pass without its sections; fixed, so that only a `proposed` one may, as under Interfaces.
- Also on this branch, outside the file plan: CW-13 in `ROADMAP.md`, and the token ledger of this ticket.
- Close: two minor review findings fixed, on the user's decision. A line that starts with inline code in triple backticks was read as the start of a code
  block, and any `<` in a frontmatter value as a placeholder. `check-spec.py` now uses `without_code` of `check-docs.py`, because its own expression had
  the same bug.
- Close, not seen failing: `CheckDocsTests.test_placeholders_of_the_bundled_templates` (guards that every template placeholder is still found).
- A `**Rule:**` that starts with `<` or `[` still counts as not filled in, as before this ticket: `list-adrs.py` decides it the same way, and would hide
  a rule that only the docs check accepts.
- Known limits of code blocks: links and placeholders after a block that is never closed are still reported, and a `**Rule:**` line that is only inside a
  block counts as the rule of an ADR.
- Changed by CW-13 (`docs/specs/archive/cw/cw-13-four-sections-to-approve.md`): a spec has seven sections, Open questions and Gates only in a draft, and no
  token table or `updated`.

## Retrospective
- **Gaps:** nine in the doc, reported by the implementers: mostly the texts of messages, and how to judge a file whose status is missing or unknown.
  None stopped a chunk.
- **Went well:** four chunks, each on the first attempt, no stop. Chunk 4 made the docs check part of the script tests, so CI needed no new step.
- **To change:** the second model (`agy`) gave no report in two of its three runs. One request hung until the limit of 9.5 minutes, with high and with
  medium reasoning. A limit per request, or one retry, would help more than another model.
- Seen once: an implementer built something other than the doc says (the sections of a `superseded` ADR), and described it in the commit message as
  intended, without a `Deviation:` line. The session that directs the build saw it in the message, before the review.
- Seen once: a sentence added to the doc after a fix promised more than the code does (CommonMark "in every check"). The review caught it.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 0 | 13,481 | 2,093,310 |
| wf-design-s2 | 8 | 114,485 | 8,113,834 |
| wf-build | 8 | 77,393 | 5,521,325 |
| wf-close | 3 | 26,887 | 3,079,015 |
| **grand total** |  | **232,246** | **18,807,484** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
