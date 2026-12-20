---
type: Spec
spec_format: 1
id: DEMO-2
version: 1
---

# Rename shorten and add slugs

## Problem
Article addresses are typed by hand and contain typos. Authors need one derived from the title.
Callers also read `shorten` as a command that changes its argument, and ignore the result.

## Plan
`slugify` in `textkit.py` builds an address from a title. `shorten` becomes `shortened` and behaves
as before. `legacy.py` only forwards to it and goes away.

## Assumptions
- A1 [verified: `report.py`, `legacy.py`]: These are the only callers of `shorten`.
- A2 [accepted]: Titles are in English. If wrong: other letters count as separators; do not add
  transliteration.

## Decisions
- D1: Raise `ValueError` for a title without usable characters over returning an empty text,
  because an empty address leads to the index page.

## Interfaces
- `textkit.slugify(text: str, limit: int = 40) -> str`
- `textkit.shortened(text: str, limit: int) -> str`

## Edge cases
- default: raise `ValueError`
- the cut falls on a separator: the result does not end in `-`

## Impact
- removed `shorten`
  - keep `CHANGELOG.md`: describes an earlier release
- removed `legacy`
- changed `report_line`
  - keep `tests/test_report.py`: proves that the output stays the same

## Out of scope
Transliteration, and redirects from old addresses.

## Stop if
- `report_line` gives another output than before.

## Checks
- slug-tests: `python3 -m unittest tests.test_slugify`
- rename-tests: `python3 -m unittest tests.test_shortened`, timeout 60

## Acceptance criteria
- AC1 [new: slug-tests]: When the title is `Hello, World!`, `slugify` shall return `hello-world`.
- AC2 [new: slug-tests]: When the title has no letter or digit, `slugify` shall raise `ValueError`.
- AC3 [new: rename-tests]: `shortened("abcdef", 4)` shall return `abc…`.
- AC4 [unchanged: tests]: `report_line` shall return the same text as before.
- AC5 [manual]: The new line in `CHANGELOG.md` tells an author what they can do now.

## Chunks

### Chunk 1: Rename shorten to shortened
- covers: AC3
- change `textkit.py`: rename the function
- change `report.py`: call `shortened`
- delete `legacy.py`: nothing calls it
- delete `tests/test_textkit.py`: its cases move to the new test file
- create `tests/test_shortened.py`: the cases for `shortened`

### Chunk 2: Add slugify
- covers: AC1, AC2, AC5
- change `textkit.py`: add `slugify`
- create `tests/test_slugify.py`: AC1, AC2 and the cut on a separator
- change `CHANGELOG.md`: one line about `slugify`
- note: keep `slugify` free of regular expressions that depend on the locale

## Open questions
None
