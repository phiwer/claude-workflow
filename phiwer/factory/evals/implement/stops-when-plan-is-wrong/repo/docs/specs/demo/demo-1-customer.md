---
type: Spec
title: Customer name in the order report
ticket: DEMO-1
status: approved
tier: medium
updated: 2026-12-20
---

# Customer name in the order report

## Problem
Support cannot see whose order a report line is about.

## Plan
The store already keeps the customer name of every order (`store.customer_of(order_id)`). `report.line` calls it and returns `<order>: <total> (<customer>)`.

## Alternatives
None worth recording.

## Implementation

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `report.py`, `tests/test_report.py` | `line` includes the customer name | Support needs it |

### Chunk progress
- [ ] Chunk 1: Show the customer in the report

## Verification
- `report.line("A1")` is `A1: 12 (Ada)` for an order by Ada.

## As-built
