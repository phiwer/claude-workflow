# Spec template

The proposed contract between design and build (WF-14). **The factory does not read this format
yet**; until it does, use the templates in `skills/wf-design/references/templates/`.

A spec is final once it is approved. It holds only what is true at that moment: no status, no
progress, no results. A correction is a new file with the next version. It is written for a reader
who knows the code base but was not in the conversation.

## Questions to settle before approval

In order of how often leaving them open caused rework, from 36 retrospectives of built specs in one
project. The last column says what a script can check; the rest is for the reader.

| # | Question | Section | A script can check |
|---|----------|---------|--------------------|
| 1 | What else mentions what we remove, rename or redefine: callers, tests, scripts, docs, comments? | Impact | every search hit is in a chunk or has a reason to stay |
| 2 | Which claims about today's system does the plan rest on, and who looked? | Assumptions | each is verified, with a source that exists, or accepted, with what happens if it is wrong |
| 3 | How will we see that each promise is kept, and could that check fail? | Acceptance criteria | each names a check that exists, or is manual; which checks already pass before the build |
| 4 | Which choices would be expensive to reopen, and has the person who owns them made them? Who else uses what we take away? | Decisions | nothing is left under Open questions |
| 5 | Where does new code live, what is it called, and what existing code must it reuse? | Interfaces | |
| 6 | What happens on empty, missing, unknown or failing input? | Edge cases | a default is given |
| 7 | When should the builder stop instead of improvising? | Stop if | |

**How to write it**
- Name functions, classes and headings, not line numbers: those move with every chunk.
- State what must hold, not a number that changes by itself ("no failures", not "417 tests").
- Leave out what the builder can decide as well as you. Detail about a mechanical change costs
  more than it saves.
- Write "None" where a required section does not apply, so it is clear that someone asked. Delete
  optional sections that do not apply. Add any other section you need; scripts ignore those.

## Template

File name: `<id in lower case>-<short-name>.v<version>.md`. Delete the comments.

````markdown
---
type: Spec
spec_format: 1
id: <TICKET-1>
version: 1
title: <what changes, as a short imperative; used in commits>
---

# <title>

<!-- Version 2 and later only: "Changed from version 1: ..." and why. -->

## Problem
<!-- Required. 3 to 5 sentences: what goes wrong today, for whom, why now. Not the solution. -->

## Plan
<!-- Required. The approach, and how the parts fit together. A diagram if it crosses a boundary. -->

## Assumptions
<!-- Required, or "None". Everything the plan needs to be true about the code, libraries, data and
     environment. "Verified" means someone looked at the running path, not at a comment, an old
     spec or code that nothing calls. An unverified claim is either checked now or accepted by a
     person. -->
- A1 [verified: `path/to/file`]: <claim>
- A2 [accepted]: <claim>. If wrong: <what the builder does>

## Decisions
<!-- Required, or "None". Choices that are expensive to reverse: who owns a state or a rule, a new
     dependency, a stored format, a capability that goes away. Name the option that lost, so
     nobody proposes it again. -->
- D1: <choice> over <alternative>, because <reason>.

## Interfaces
<!-- Optional, but the most useful section for a builder. Signatures and where they live. Existing
     helpers to reuse. Names that must not be introduced. -->

## Edge cases
<!-- Optional. The default covers everything that is not listed. -->
- default: <for example: reject with a clear error, change nothing>
- <input or failure>: <what happens, and whether it is retried>

## Impact
<!-- Required, or "None: nothing is removed, renamed or redefined". The script searches the repo for
     the exact text. Every file it finds must be in a chunk or be listed under keep. It finds
     mentions only: a test that relies on the old behaviour without naming it still has to be found
     by reading. A deleted test needs a criterion that covers what it protected. -->
- search `<name or text>`
  - keep `<path or glob>`: <why it stays as it is>

## Out of scope
<!-- Required, or "None". What a helpful builder might add and should not. -->

## Stop if
<!-- Optional. What would show that the plan is wrong. The builder stops and reports. -->
- <for example: a test outside the chunk fails>

## Checks
<!-- Commands that prove criteria. Exit code 0 passes. Names from .claude/guardrails.json can be used
     below without repeating them here. -->
- <name>: `<command>`

## Acceptance criteria
<!-- Required. One observable behaviour each, with concrete values. Include what must not change, the
     edge cases above, and the tests your project rules demand. "Not in the output" proves
     something only if it would have been there otherwise: say how. -->
- AC1 [check: <name>]: When <situation>, <what> shall <result>.
- AC2 [manual]: <what a person looks at, and what good looks like>

## Chunks
<!-- Required. Each is one commit that passes all checks on its own, in this order. The files are a
     permission: the builder can change nothing else. Include tests, docs and shared files. -->

### Chunk 1: <imperative title, short enough for a commit subject>
- covers: AC1, AC2
- create `<path>`: <what it holds>
- change `<path>`: <what changes>
- delete `<path>`: <why it can go>

## Open questions
<!-- Optional while designing. Empty or "None" at approval. -->
````

## Why each part is there

| Choice | Reason |
|--------|--------|
| No status, progress or As-built | They change after approval. They go in the approval record, the commits and the build report. |
| No model name | It ties the spec to a vendor. It belongs in the factory's config. |
| Criteria name checks | Otherwise whether the build did what was asked is only an LLM's opinion. |
| A rejected option in each decision | A builder or reviewer without the conversation proposes it again. |
| Versions, not edits | Plans revised in place left old and new text side by side, and readers followed the wrong one. |
