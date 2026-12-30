---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Add a volume discount

## Problem
Large orders pay the full unit price, so sales grants discounts by hand.

## Plan
`discounted(cents, quantity)` in `pricing.py` returns the total for `quantity` units at `cents` each. From
10 units on, 10 units included, the total is reduced by 10 percent, rounded down to whole cents. A
negative price or a quantity below 1 raises `ValueError`.

## Assumptions
None

## Decisions
None

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
Changes to `with_vat`.

## Acceptance criteria
- AC1 [unchanged: tests]: 9 units at 100 shall cost 900, 10 units at 100 shall cost 900, and 11 units at
  100 shall cost 990.
- AC2 [unchanged: tests]: When the quantity is 0, `discounted` shall raise `ValueError`.

## Chunks

### Chunk 1: Add volume discount
- covers: AC1, AC2
- change `pricing.py`: add `discounted(cents, quantity)`; discounts are no longer manual
- change `tests/test_pricing.py`: the tests of `discounted`
