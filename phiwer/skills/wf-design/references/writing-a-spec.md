# Writing a spec, and keeping it short

A spec has two parts. The user approves from part 1: Intent, Decision, Acceptance criteria and Scope. Part 2, Interfaces and
details and Chunks, is for the implementer of each chunk. The reviewers read both, and As-built comes afterwards. Every
extra line costs all of them. Specs grow because each review round adds text and nothing removes any.

## Limits

| Tier | Words to approve | Words with the details |
|---|---|---|
| Medium | 600 | 1,500 |
| Large | 1,000 | 3,000 |

The first limit is for part 1, the second for part 1 with Interfaces and details and Impact. Diagrams, code blocks and
tables don't count. Over a limit, first cut; moving text to part 2 only to get under the first one hides it from the user. If it is still over, the ticket is probably two: propose the split to the user. The
user may accept a longer spec, but you never decide that alone.

## Rules

- **Fold, don't append.** An answer to a finding or a guess goes into the sentence that was unclear and
  replaces it. No "Clarifications", no "Round 2", no history of the discussion.
- **Each fact has one home.** Behaviour stands only in Acceptance criteria, reasons only in Decision, exact formats
  only in Interfaces and details. Refer to it (`AC3`, `A1`) elsewhere.
- **Nothing to object to is hidden.** Anything the user might disagree with stands in part 1. A public interface that
  changes is named in Decision; its format stands in part 2.
- **Leave out what the code or the rules already say.** Name the class or the rule; don't describe it.
- **Leave out what the implementer can decide as well as you**: private names, helpers, the wording of
  log lines. A guess about one of these in a goldfish report is trivial and needs no text.
- **One line per alternative**, with the reason it lost.
- **Delete, don't fill.** Optional sections and lines that don't apply go away completely.

After each review round, read the whole spec once and cut before you dispatch the next one.

## Sections

The names, their order, and from which status each section is required are defined in one place:
`SPEC_SECTIONS` in `{PLUGIN_ROOT}/scripts/check-docs.py`. The template already has the ones for its
kind of project.

- Keep the names and the order. A section that is not in the definition is refused, at any status.
- Content of your own, or of the project, goes under a `###` heading in the section where it fits best.
- An optional `###` heading that doesn't apply goes away; one that stays holds text. Interfaces and details with nothing
  to say holds `None.`
- Open questions and Gates are there only while the spec is a draft: the approval removes them.
- `unread:` in the frontmatter names the parts that no reviewer read before the approval, and those that only the goldfish
  of the last read saw, marked `(goldfish only)`. It is absent when all was read.

## Check

```bash
python3 "{PLUGIN_ROOT}/scripts/check-spec.py" "{doc path}"
```

Run it before the first goldfish and again before approval. It finds missing sections, placeholders and
comments that were left, criteria without a test or a chunk, a broken Chunks table, missing
labels and diagrams, and open questions. Exit 1: fix what it lists. A warning about length goes to the user with
your proposal: what to cut, or how to split.

An example of a finished medium spec, about 400 words to approve, is `{PLUGIN_ROOT}/scripts/tests/fixtures/spec.md`.
Open it only when you are unsure about the form.
