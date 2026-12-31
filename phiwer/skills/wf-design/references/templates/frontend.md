# Design doc template: frontend

For web frontends: screens, components, client-side state and calls to a backend. Selected with
`"designTemplate": "frontend"`.

It adds three optional sections: Screens and states, State and data flow, Access and texts. New and
changed components are in the C3 diagram.

Copy the block below into `{specDir}/{prefix}/{ticket-lower}-{short-name}.md` and follow
`../writing-a-spec.md`: how to keep it short, which sections may go, and the check it must pass.
The comments say what a section holds; delete each one when you fill the section in.

````markdown
---
title: <Feature name, as the user would describe it>
ticket: <TICKET-ID>
status: draft        # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: medium         # medium | large
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
apps: <the app(s) or shared package(s) this changes>
updated: <YYYY-MM-DD>
---

# <Feature name>

## Problem
<!-- 3 to 5 sentences. The business need, not the solution. -->
- **Who and what:** <who needs what, and what goes wrong for them today>
- **Why now:** <reason>
- **Outcome:** <what is different for them afterwards, and how we will see it>

## Context
<!-- How it works today, only what a reader needs for this change. Name the route, the components and the endpoints. Name code, don't describe it. -->

Discovery: <path, or none>. Earlier specs: <`<TICKET>` (`<path>`): superseded by this | changed: what | still holds; or none>

### Assumptions
- A1: <claim>. <Verified in `<file>` | accepted; if wrong: what happens>

## Architecture decision
<!-- The user decides where the new behaviour lives, before the file plan is written. -->
- **Placement:** <extend `<component>` | new component in `<app or feature>` | new feature | shared package>
- **Responsibility:** <what the owner is responsible for after this change, in one sentence>
- **Because:** <reason>
- **Rejected placement:** <the strongest other option, and why it lost>
- **Expected sizes:** <what can grow: typical and largest number, and what happens at the largest>
- **ADRs:** <`path`: the rule that binds this change; delete the line if none does>
- **Decided by:** <name>, <YYYY-MM-DD>

## C4 diagrams
<!-- Green is new, amber changed, grey unchanged, dashed red removed. One line above each: what changes. -->

### C1 System context

### C2 Containers

### C3 Components

## Plan
<!-- The approach in a few short paragraphs. A sequence diagram only where the order of calls matters. -->

### Alternatives
- <option>: lost because <reason>

## Screens and states
<!-- Optional. One row per screen or component that loads or submits data. Transcribe attached mock-ups. -->

| Screen | Loading | Empty | Error | Success |
|--------|---------|-------|-------|---------|
| <name> | <what the user sees> | <...> | <...> | <...> |

## State and data flow
<!-- Optional. -->
- **Source of truth:** <component, service or store that owns each piece of state>
- **Fetch and cache:** <what triggers a fetch, and what happens to stale data after a save>

## Access and texts
<!-- Optional. -->
- **Routes and roles:** <new or changed routes, who may see them, what others see>
- **Texts:** <key>: <text>, registered in `<file or system>`
- **Accessibility:** <keyboard path, focus after open, submit and error, announcements>

## Interfaces
<!-- Optional. Only what is new or changed: endpoints with request, response and errors, and whether each exists today;
     inputs and outputs of shared components.
     Give a sample of each output or message that someone else reads. Name existing code to reuse. -->

## Rollout
<!-- Required for large, else optional. Leave out a line that does not apply. -->
- **Order and migration:** <what is deployed or migrated first, and is the old version safe meanwhile>
- **Switch:** <feature flag, who turns it on>
- **Way back:** <how to undo it, and what happens to data written since>
- **Watch:** <the log, metric or alert that shows it works or fails>

## Acceptance criteria
<!-- One observable behaviour each, with concrete values. Edge cases and failures are criteria too, so
     each has a test.
     One for each state in the table above. For a manual one: the route, the role and what to click. Write (manual) and how to look when no test can judge it. -->
- AC1: When <situation>, <what> shall <result>. Test: `<test class or file>`
- AC2: <edge case or failure>: <what happens>. Test: `<...>`
- Default: <what happens to any input or failure not listed>
- Unchanged: <what must keep working>

## Boundaries
- **Impact:** <each name that is removed, renamed or redefined: where it is used, and chunk n or why it stays>
- **Out of scope:** <what a helpful implementer might add and should not>
- **Stop if:** <what would show that the plan is wrong>

## Implementation
<!-- One chunk is one reviewable commit that passes on its own, tests included. A File cell has the full
     path of every file, in backticks. Write `may change existing tests` in the Change cell where that
     is needed. -->

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `path/to/file` | <concrete change> | AC1, AC2 |

Chunk notes: <dependencies, and which can run in parallel>

### Chunk progress
- [ ] Chunk 1: <one-line name>

## Open questions
None

## Gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria, spec check passes
- [ ] 6. Goldfish clean (large: critic clean too)
- [ ] 7. Architecture decision made by the user

## As-built
````
