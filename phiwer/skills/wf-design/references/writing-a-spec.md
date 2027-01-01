# Writing a spec, and keeping it short

A spec is read by the user who approves it, the implementer of each chunk, and the reviewer. Every
extra line costs all of them. Specs grow because each review round adds text and nothing removes any.

## Limits

| Tier | Words |
|---|---|
| Medium | 1,500 |
| Large | 3,000 |

Counted are the words from Problem to Boundaries, without diagrams, code blocks and tables. Over the
limit, first cut. If it is still over, the ticket is probably two: propose the split to the user. The
user may accept a longer spec, but you never decide that alone.

## Rules

- **Fold, don't append.** An answer to a finding or a guess goes into the sentence that was unclear and
  replaces it. No "Clarifications", no "Round 2", no history of the discussion.
- **Say it once.** Each fact has one home. Refer to it (`AC3`, `A1`) elsewhere.
- **Leave out what the code or the rules already say.** Name the class or the rule; don't describe it.
- **Leave out what the implementer can decide as well as you**: private names, helpers, the wording of
  log lines. A guess about one of these in a goldfish report is trivial and needs no text.
- **One line per alternative**, with the reason it lost.
- **Delete, don't fill.** Optional sections and lines that don't apply go away completely.

After each review round, read the whole spec once and cut before you dispatch the next one.

## Sections

The names, their order, and from which status each section is required are defined in one place:
`SPEC_SECTIONS` in `{SKILL_DIR}/../../scripts/check-docs.py`. The template already has the ones for its
kind of project.

- Keep the names and the order. A section that is not in the definition is refused, at any status.
- Content of your own, or of the project, goes under a `###` heading in the section where it fits best.
- An optional section that doesn't apply goes away; one that stays holds text.

## Check

```bash
python3 "{SKILL_DIR}/../../scripts/check-spec.py" "{doc path}"
```

Run it before the first goldfish and again before approval. It finds missing sections, placeholders and
comments that were left, criteria without a test or a chunk, a broken Implementation table, missing
diagrams and open questions. Exit 1: fix what it lists. A warning about length goes to the user with
your proposal: what to cut, or how to split.

An example of a finished medium spec, about 500 words, is `{SKILL_DIR}/../../scripts/tests/fixtures/spec.md`.
Open it only when you are unsure about the form.
