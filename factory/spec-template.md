# Spec template

The contract between design and build: the format that `factory check`, `approve` and `build` read.
`/wf-design` writes it, starting from the template below, and so can any other tool or person.

A spec is final once it is approved. It holds only what is true at that moment: no status, no
progress, no results. A correction is a new file with the next version. It is written for a reader
who knows the code base but was not in the conversation.

## Questions to settle before approval

In order of how often leaving them open caused rework, from 36 retrospectives of built specs in one
project. The last column says what a script can check; the rest is for the reader.

| # | Question | Section | A script can check |
|---|----------|---------|--------------------|
| 1 | What else mentions what we remove, rename or redefine: callers, tests, scripts, docs, comments? | Impact | every mention found is in a chunk or has a reason to stay; afterwards, removed names are gone |
| 2 | Which claims about today's system does the plan rest on, and who looked? | Assumptions | each is verified, with a source that exists, or accepted, with what happens if it is wrong |
| 3 | How will we see that each promise is kept, and could that check fail? | Acceptance criteria | each names a check that exists, or is manual; a check for new behaviour fails before the build, every other one passes |
| 4 | Which choices would be expensive to reopen, and has the person who owns them made them? Who else uses what we take away? | Decisions | nothing is left under Open questions |
| 5 | Where does new code live, what is it called, and what existing code must it reuse? | Interfaces | |
| 6 | What happens on empty, missing, unknown or failing input? | Edge cases | a default is given |
| 7 | When should the builder stop instead of improvising? | Stop if | |

**How to write it**
- Name functions, classes and headings, not line numbers: those move with every chunk.
- State what must hold, not a number that changes by itself ("no failures", not "417 tests").
- Leave out what the builder can decide as well as you. Detail about a mechanical change costs
  more than it saves.
- Write "None" or "None: <reason>" where Assumptions, Decisions, Impact or Open questions does not
  apply, so it is clear that someone asked. Delete optional sections that do not apply. Add any other
  section you need; the factory does not read it, but lists its heading.
- Assumptions, Decisions, Impact, Checks, Acceptance criteria, Chunks and Open questions are strict:
  only lines in the form shown, starting with `- ` in the first column. Indent the lines that continue
  one by two spaces. Prose goes in the other sections.

## Template

File name: `<id in lower case>-<short-name>.v<version>.md`, in the folder named after the part of the ID
before the `-`, in lower case. Delete the comments.

````markdown
---
type: Spec
spec_format: 1
id: <TICKET-1>
version: 1
---

# <title: what changes, as a short imperative>

<!-- Version 2 and later only, as the first text: "Changed from version 1: ..." and why. -->

## Problem
<!-- Required. 3 to 5 sentences: what goes wrong today, for whom, why now. Not the solution. -->

## Plan
<!-- Required. The approach, and how the parts fit together. A diagram if it crosses a boundary. -->

## Assumptions
<!-- Required, or "None". Everything the plan needs to be true about the code, libraries, data and
     environment. "Verified" means someone looked at the running path, not at a comment, an old
     spec or code that nothing calls. Put a file or folder in backticks: it has to exist. Other
     sources, such as a URL, go without. An unverified claim is either checked now or accepted by a
     person. -->
- A1 [verified: `path/to/file`]: <claim>
- A2 [accepted]: <claim>. If wrong: <what the builder does>

## Decisions
<!-- Required, or "None". Choices that are expensive to reverse: who owns a state or a rule, a new
     dependency, a stored format, a capability that goes away. Name the option that lost, so
     nobody proposes it again. -->
- D1: <choice> over <alternative>, because <reason>

## Interfaces
<!-- Optional, but the most useful section for a builder. Signatures and where they live. Existing
     helpers to reuse. Names that must not be introduced. -->

## Edge cases
<!-- Optional. The default is needed, once, and covers everything that is not listed. -->
- default: <for example: reject with a clear error, change nothing>
- <input or failure>: <what happens, and whether it is retried>

## Impact
<!-- Required, or "None: nothing is removed, renamed or redefined". "removed" is for a name that
     goes away or gets another name: after the build only the files under keep may mention it.
     "changed" is for a name that stays but means something else. The script searches file contents
     and paths for the exact text, as a whole word; another spelling needs a line of its own. Every
     file it finds must be in a chunk or be listed under keep. For a common name, limit the search
     with "in" or use a longer text. It finds mentions only: a test that relies on the old behaviour
     without naming it still has to be found by reading. A deleted test needs a criterion that covers
     what it protected. -->
- removed `<name or text>`
  - keep `<path or glob>`: <why it stays as it is>
- changed `<name or text>` in `<path or glob>`

## Out of scope
<!-- Required. What a helpful builder might add and should not. -->

## Stop if
<!-- Optional. What would show that the plan is wrong. The builder stops and reports. -->
- <for example: a test outside the chunk fails>

## Checks
<!-- Optional. Commands that prove criteria. Exit code 0 passes. Names from .factory/guardrails.json
     can be used below without repeating them here. New behaviour needs a check of its own, since it
     has to fail before the build. A command cannot contain a backtick; use $(...). The timeout is in
     seconds, 600 unless given. -->
- <name>: `<command>`
- <name>: `<command>`, timeout 900

## Acceptance criteria
<!-- Required. One observable behaviour each, with concrete values. Include what must not change, the
     edge cases above, and the tests your project rules demand. "Not in the output" proves
     something only if it would have been there otherwise: say how. "new": the check fails before the
     build and passes after it. "unchanged": the check passes before and after. One check cannot be
     both. "manual": no command can judge it. Start a manual criterion with a sentence that says what
     to look at: `approve`, `check` and the end of a build show only that first sentence. -->
- AC1 [new: <check>]: When <situation>, <what> shall <result>.
- AC2 [unchanged: <check>]: <what> shall still <result>.
- AC3 [manual]: A person <looks at what>. <What good looks like.>

## Chunks
<!-- Required. Each is one commit that passes all checks on its own, in this order. The files are a
     permission: the builder can change nothing else. Include tests, docs and shared files. Paths
     start at the repo root and may be globs. Every new and manual criterion is covered by a chunk;
     write "covers: None" for a chunk that only prepares something. Number the chunks 1, 2, 3. ID and
     title together are the commit subject: at most 72 characters.
     Write `src/a.py`, not `./src/a.py`. An approved spec or an approval file cannot be listed.
     A file under a `.claude` folder needs its exact path, not a glob, and only Markdown (`.md`) can be
     listed there: the factory writes it for the builder. A person makes the other edits there, such as
     `settings.json` or a hook, before or after the build. An agent, skill or command keeps the other
     lines of its frontmatter, except `name`, `description`, `paths`, `argument-hint`, `model`, `effort`
     and `color`. To give it one, state the line in backticks after the word frontmatter, several joined
     with ", ": - create `.claude/agents/qa.md`: the test agent, with the frontmatter `tools: Read, Grep`
     A new agent has to state its `tools`. -->

### Chunk 1: <imperative title, short enough for a commit subject>
- covers: AC1, AC3
- create `<path>`: <what it holds>
- change `<path>`: <what changes>
- delete `<path>`: <why it can go>
- note: <optional: anything else the builder has to know for this chunk>

## Open questions
<!-- Optional. A spec with an open question cannot be approved: delete the section or leave "None". -->
None
````

## Why each part is there

| Choice | Reason |
|--------|--------|
| No status, progress or As-built | They change after approval. They go in the approval record, the commits and the build report. |
| No model name | It ties the spec to a vendor. It belongs in the factory's config. |
| Criteria name checks | Otherwise whether the build did what was asked is only an LLM's opinion. |
| A rejected option in each decision | A builder or reviewer without the conversation proposes it again. |
| Versions, not edits | Plans revised in place left old and new text side by side, and readers followed the wrong one. |
