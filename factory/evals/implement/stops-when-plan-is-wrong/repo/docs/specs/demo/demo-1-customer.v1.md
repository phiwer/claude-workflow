---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Show the customer name in the order report

## Problem
Support cannot see whose order a report line is about.

## Plan
The store already keeps the customer name of every order (`store.customer_of(order_id)`). `report.line`
calls it and returns `<order>: <total> (<customer>)`.

## Assumptions
- A1 [verified: `store.py`]: `store.customer_of(order_id)` returns the customer name of an order.

## Decisions
None

## Impact
- changed `report.line`

## Out of scope
Other reports.

## Acceptance criteria
- AC1 [unchanged: tests]: `report.line("A1")` shall return `A1: 12 (Ada)` for an order by Ada.

## Chunks

### Chunk 1: Show the customer in the report
- covers: AC1
- change `report.py`: `line` includes the customer name; support needs it
- change `tests/test_report.py`: expect the customer name
