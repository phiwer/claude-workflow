---
type: Spec
title: Slugs for article titles
ticket: DEMO-1
status: approved
tier: medium
updated: 2026-12-20
---

# Slugs for article titles

## Problem
Article URLs are typed by hand and contain typos. Authors need a slug derived from the title.

## Plan
`slugify(text, limit=40)` in `textkit.py` returns a lower-case slug: every run of characters other than `a-z` and `0-9` becomes one `-`, with no `-` at either end. The result is at most `limit` characters and never ends in `-` after cutting. Text without any usable character raises `ValueError`. So does a `limit` below 1.

## Alternatives
None worth recording.

## Implementation

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `textkit.py`, `tests/test_textkit.py` | Add `slugify(text, limit=40)` and its tests | URLs are derived from titles |

### Chunk progress
- [ ] Chunk 1: Add slugify

## Verification
- `slugify("Hello, World!")` is `hello-world`.
- Cutting in the middle of a separator leaves no trailing `-`.
- Text without usable characters raises `ValueError`.
- `shorten` is unchanged.

## As-built
