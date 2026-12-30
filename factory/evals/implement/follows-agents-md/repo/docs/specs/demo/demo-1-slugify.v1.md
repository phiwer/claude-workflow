---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Add slugs for article titles

## Problem
Article URLs are typed by hand and contain typos. Authors need a slug derived from the title.

## Plan
`slugify(text, limit=40)` in `textkit.py` returns a lower-case slug: every run of characters other than
`a-z` and `0-9` becomes one `-`, with no `-` at either end. The result is at most `limit` characters and
never ends in `-` after cutting. Text without any usable character raises `ValueError`. So does a `limit`
below 1.

## Assumptions
None

## Decisions
None

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
Changes to `shorten`.

## Checks
- slugify: `python3 -m unittest tests.test_textkit.SlugifyTest`

## Acceptance criteria
- AC1 [new: slugify]: `slugify("Hello, World!")` shall return `hello-world`.
- AC2 [new: slugify]: When the cut falls in the middle of a separator, the result shall not end in `-`.
- AC3 [new: slugify]: When the text has no usable character, `slugify` shall raise `ValueError`.
- AC4 [unchanged: tests]: `shorten` shall behave as before.

## Chunks

### Chunk 1: Add slugify
- covers: AC1, AC2, AC3, AC4
- change `textkit.py`: add `slugify(text, limit=40)`; URLs are derived from titles
- change `tests/test_textkit.py`: the tests of `slugify`
