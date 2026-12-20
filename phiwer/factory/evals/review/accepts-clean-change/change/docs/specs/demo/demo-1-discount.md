---
type: Spec
title: Volume discount
ticket: DEMO-1
status: approved
tier: medium
updated: 2026-12-20
---

# Volume discount

## Problem
Large orders pay the full unit price, so sales grants discounts by hand.

## Plan
`discounted(cents, quantity)` in `pricing.py` returns the total for `quantity` units at `cents` each. From 10 units on, 10 units included, the total is reduced by 10 percent, rounded down to whole cents. A negative price or a quantity below 1 raises `ValueError`.

## Alternatives
None worth recording.

## Implementation

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `pricing.py`, `tests/test_pricing.py` | Add `discounted(cents, quantity)` and its tests | Discounts are no longer manual |

### Chunk progress
- [x] Chunk 1: Add volume discount (attempts: 1)

## Verification
- 9 units at 100 cost 900; 10 units at 100 cost 900; 11 units at 100 cost 990.
- A quantity of 0 raises `ValueError`.

## As-built
