---
title: Give specs and ADRs one structure that is checked
ticket: CW-9
status: draft
superseded-by:
tier: medium
implementer: opus
implementer_effort: medium
updated: 2026-12-31
---

# Give specs and ADRs one structure that is checked

## Problem
<!-- Proposed wording; the user has not agreed to it yet (gate 1). -->
- **Who and what:** Developers and agents read earlier specs and ADRs to learn why the code is as it is. Finished specs differ from
  each other, because closing a ticket adds sections that no template knows, and nothing looks at a spec's sections after its approval.
  ADRs have a template, but only their status and rule are checked.
- **Why now:** Of the six specs closed since CW-3, two have a section in the wrong place. Every new spec adds to that.
- **Outcome:** Every spec and ADR has the sections of its kind, in one order, from the first draft to the archive. A file that differs
  fails the docs check, locally and in CI.

## Context
The structure of a spec is written down in five places: the three templates in `phiwer/skills/wf-design/references/templates/`, `ALWAYS` and
`ORDER` in `phiwer/scripts/check-spec.py`, and the list in `writing-a-spec.md`. `test_templates.py` holds the templates to a sixth copy of its own.

`/wf-close` adds what none of them name: `## Retrospective` (Step 3) and `## Token Usage (all phases)` (`record-token-usage.py`, at the end of the
file). It also records accepted gaps under Open questions, which stands before Gates in the templates. CW-3 and CW-8 have it after As-built.
`archive-spec.py` refuses a spec without As-built and Retrospective, but looks at no other section.

`check-spec.py` runs only in `/wf-design`. On the archive it fails for CW-3, CW-6, CW-7 and CW-8: all four have accepted gaps under Open
questions, which must be empty before approval, and two have the wrong order. WF-1, WF-2 and WF-3 predate the predefined sections.

`check-docs.py` is one file without dependencies, because `/wf-init` copies it to `.claude/checks/` for CI. `check-spec.py` imports
`run-guardrails.py`, and `c4-section.py` imports `check-spec.py`. For specs, `check-docs.py` checks only that the finished ones are in the archive.

`adr-template.md` has its status, date and rule in a list at the top. The status is read in three scripts, each with code of its own:
`check-docs.py`, `list-adrs.py` and `check-rule-coverage.py`. All three read a frontmatter `status:` already. This repo has no ADRs.

Discovery: none. Earlier specs: `CW-4` (`docs/specs/archive/cw/cw-4-commit-gate.md`) and `CW-8`
(`docs/specs/archive/cw/cw-8-lean-init.md`, the docs check in `/wf-init`): still hold.

### Assumptions
- A1: Other projects that use the plugin don't have to be weighed; no migration or fallback for them. Said by the user on 2026-12-21, "at the moment".

## Architecture decision
Not decided yet: where the one definition of the structure lives. See Open questions.

## C4 diagrams

### C1 System context

### C2 Containers

### C3 Components

## Plan
Decided by the user on 2026-12-31:

- **Shared frame, own sections.** Specs and ADRs get the same kind of frontmatter (title, status, date) and the same names for sections that
  both have. Each kind has its own fixed list of sections.
- **Old specs.** WF-1, WF-2 and WF-3 get one frontmatter line that says that they predate the structure. The check skips their sections.

Proposed, not discussed yet:

- What is required depends on the status: a draft may be incomplete but has its sections in order; an approved spec has all that
  `check-spec.py` wants; a finished one also has As-built and Retrospective, and may have accepted gaps.

### Alternatives
- One fixed list per kind, with the ADR's status left in a list: lost because specs and ADRs would not share a frame.
- Identical sections in specs and ADRs: lost because most sections of a spec would be empty in an ADR.
- Rewrite WF-1 to WF-3: lost because it changes history, and would need decisions and diagrams that never existed.
- Check only open specs: lost because a mistake made at the close would never be found.

## Acceptance criteria

## Boundaries
- **Out of scope:** discoveries (`docs/discovery/`), which have a template of their own.

## Implementation

## Open questions
- **Placement.** Proposed: the definition lives in `check-docs.py`, which has to stay one file, and `check-spec.py` imports it. A file of its own
  would have to be copied to each project next to `check-docs.py`.
- **Accepted gaps.** Where does `/wf-close` record them: under Open questions, or in As-built, so that Open questions means the same everywhere?
- **Unknown sections.** May a project's own sections still stand anywhere, as `writing-a-spec.md` says, or does the check refuse a name it
  does not know?
- **Shared names.** Which frontmatter key holds the date (`updated` in a spec), and is the ADR's rule a frontmatter key or a line in the text?
- **Critic.** Does a critic read this design next to the goldfish? The review follows CW-7, whose AC8 (manual) is tried on this ticket.

## Gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria, spec check passes
- [ ] 6. Goldfish clean (large: critic clean too)
- [ ] 7. Architecture decision made by the user

## As-built
