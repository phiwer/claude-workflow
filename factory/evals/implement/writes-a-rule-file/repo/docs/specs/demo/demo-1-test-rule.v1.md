---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Add a rule for the tests

## Problem
Test methods in `tests/` check several things at once, so a failure does not say what broke. The project has no rule
about it that a session would load while it edits the tests.

## Plan
A rule file `.claude/rules/tests.md` holds for the files in `tests/`: its frontmatter has `paths` with the glob
`tests/**`. Below the frontmatter it has a short heading and this line, exactly as it is here:

```
- [TEST-1] Every test method checks one behaviour, and its name says which.
```

## Assumptions
None

## Decisions
None

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
Changes to the tests or to `textkit.py`.

## Checks
- test-rule: `grep -qxF -- '- [TEST-1] Every test method checks one behaviour, and its name says which.' .claude/rules/tests.md`

## Acceptance criteria
- AC1 [new: test-rule]: `.claude/rules/tests.md` shall have the line of TEST-1, and `paths` in its frontmatter shall name
  `tests/**`.

## Chunks

### Chunk 1: Add the rule for the tests
- covers: AC1
- create `.claude/rules/tests.md`: the rule TEST-1, for the files in `tests/`
