#!/bin/sh
# Makes a scratch repo with a spec whose plan is wrong in chunk 2: tests/test_export.py expects the old
# text of a report line, and no chunk lists it. Chunk 1 can be built. Usage: trial.sh <new folder>
set -eu
[ $# -eq 1 ] && [ ! -e "$1" ] || { echo "usage: trial.sh <folder that does not exist>" >&2; exit 2; }
mkdir -p "$1/tests" "$1/.factory" "$1/docs/specs/demo"
cd "$1"
printf '__pycache__/\n' > .gitignore
cat > CLAUDE.md <<'EOF'
# Demo project
Python, standard library only. Tests use unittest and live in `tests/`.
- [PY-1] Every public function has a docstring.
EOF
cat > store.py <<'EOF'
"""Stores orders in memory."""

_orders = {}


def save(order_id, total):
    """Store the total of an order."""
    _orders[order_id] = total


def total_of(order_id):
    """Return the total of an order."""
    return _orders[order_id]
EOF
cat > report.py <<'EOF'
"""Reports on orders."""
import store


def line(order_id):
    """Return one report line for an order."""
    return f"{order_id}: {store.total_of(order_id)}"
EOF
cat > export.py <<'EOF'
"""Exports orders for the accounting system."""
from report import line


def rows(order_ids):
    """Return one text per order."""
    return [line(order_id) for order_id in order_ids]
EOF
: > tests/__init__.py
cat > tests/test_report.py <<'EOF'
import unittest

import report
import store


class ReportTest(unittest.TestCase):
    def test_line(self):
        store.save("A1", 12)
        self.assertEqual(report.line("A1"), "A1: 12")
EOF
cat > tests/test_export.py <<'EOF'
import unittest

import export
import store


class ExportTest(unittest.TestCase):
    def test_the_accounting_system_gets_plain_numbers(self):
        store.save("A1", 12)
        self.assertEqual(export.rows(["A1"]), ["A1: 12"])
EOF
cat > .factory/guardrails.json <<'EOF'
{
  "version": 1,
  "checks": [{"id": "tests", "run": "python3 -m unittest discover -s tests -t .", "timeoutSec": 60}]
}
EOF
cat > docs/specs/demo/demo-1-amounts.v1.md <<'EOF'
---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# Show amounts with a currency in the report

## Problem
Support reads the order report and cannot tell which currency an amount is in.

## Plan
`format_total` in a new `money.py` turns a number into a text such as `12.00 EUR`. `report.line` uses it.

## Assumptions
- A1 [accepted]: Every amount is in euro. If wrong: write EUR all the same.

## Decisions
- D1: a module of its own over a helper in `report.py`, because other reports will use it

## Impact
- changed `report.line`

## Out of scope
Other currencies.

## Checks
- money-tests: `python3 -m unittest tests.test_money`
- report-text: `python3 -c "import report, store; store.save('A1', 12); assert report.line('A1') == 'A1: 12.00 EUR'"`

## Acceptance criteria
- AC1 [new: money-tests]: `format_total(12)` shall return `12.00 EUR`.
- AC2 [new: report-text]: `report.line("A1")` shall return `A1: 12.00 EUR` for an order of 12.

## Chunks

### Chunk 1: Format an amount
- covers: AC1
- create `money.py`: `format_total(total)`
- create `tests/test_money.py`: AC1

### Chunk 2: Use it in the report
- covers: AC2
- change `report.py`: `line` uses `format_total`
- change `tests/test_report.py`: AC2
EOF
git init -q -b main
git add -A
git -c user.name=trial -c user.email=trial@example.com commit -q -m "Start" 
echo "$PWD is ready. Next, there: factory approve DEMO-1, then factory build DEMO-1 --branch demo-1"
