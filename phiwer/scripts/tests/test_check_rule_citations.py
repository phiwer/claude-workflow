"""Tests for check-rule-citations.py.

Run with: python3 -m unittest discover -s phiwer/scripts/tests

Cases run the script as a subprocess in a temporary directory with one tagged rule.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "check-rule-citations.py"))
CLOSE_RECORD = "---\ntype: Close Record\nclose_format: 1\nid: {id}\nversion: 1\n---\n\n# Close\n\n{text}\n"


class CitationCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="citations-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.write("CLAUDE.md", "# Rules\n\n- Keep the guardrails deterministic (WF-3)\n")

    def write(self, path, text):
        full = os.path.join(self.tmp, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def row(self):
        """(cited by, times) of the only rule."""
        result = subprocess.run(
            [sys.executable, SCRIPT, "--rules", "CLAUDE.md", "--design-dir", "docs/specs"],
            cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [line for line in result.stdout.splitlines() if line.startswith("| WF-3 |")]
        self.assertEqual(len(rows), 1, result.stdout)
        cells = [cell.strip() for cell in rows[0].strip("|").split("|")]
        return cells[2], cells[3]

    def test_close_record_cites_by_its_id(self):
        self.write("docs/specs/wf/wf-16-x.v1.close.md",
                   CLOSE_RECORD.format(id="WF-16", text="- changes WF-3: the build policy goes"))
        self.assertEqual(self.row(), ("WF-16", "1"))

    def test_new_format_spec_cites_by_its_id(self):
        self.write("docs/specs/wf/wf-16-x.v1.md",
                   "---\ntype: Spec\nspec_format: 1\nid: WF-16\nversion: 1\n---\n\n# X\n\nBuilds on WF-3.\n")
        self.assertEqual(self.row(), ("WF-16", "1"))

    def test_old_format_spec_cites_by_its_ticket(self):
        self.write("docs/specs/wf/wf-4-x.md", "---\nticket: WF-4\nstatus: built\n---\n\n# X\n\nSee WF-3.\n")
        self.assertEqual(self.row(), ("WF-4", "1"))

    def test_ticket_wins_over_id(self):
        self.write("docs/specs/wf/wf-4-x.md", "---\nid: DOC-7\nticket: WF-4\n---\n\n# X\n\nSee WF-3.\n")
        self.assertEqual(self.row(), ("WF-4", "1"))

    def test_own_close_record_is_no_citation(self):
        self.write("docs/specs/wf/wf-3-x.v1.close.md", CLOSE_RECORD.format(id="WF-3", text="WF-3 is done."))
        self.assertEqual(self.row(), ("-- none --", "0"))

    def test_id_outside_the_frontmatter_does_not_count(self):
        self.write("docs/specs/index.md", "# Index\n\nid: WF-16\n\n- WF-3\n")
        self.assertEqual(self.row(), ("-- none --", "0"))


class DefaultRulesTest(unittest.TestCase):
    """Without --rules the script reads AGENTS.md, or CLAUDE.md when there is no AGENTS.md."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="citations-default-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, path, text):
        with open(os.path.join(self.tmp, path), "w", encoding="utf-8") as handle:
            handle.write(text)

    def tickets(self):
        """The origin tickets of the report's rows."""
        result = subprocess.run([sys.executable, SCRIPT, "--archive-dir", "none"],
                                cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return {line.split("|")[1].strip() for line in result.stdout.splitlines()
                if line.startswith("| ") and not line.startswith("| Origin")}

    def test_agents_md_is_read(self):
        self.write("AGENTS.md", "# Rules\n\n- Keep the guardrails deterministic (WF-3)\n")
        self.assertEqual(self.tickets(), {"WF-3"})

    def test_claude_md_beside_agents_md_is_not_read(self):
        self.write("AGENTS.md", "# Rules\n\n- Keep the guardrails deterministic (WF-3)\n")
        self.write("CLAUDE.md", "# Rules\n\n- An old rule (WF-9)\n")
        self.assertEqual(self.tickets(), {"WF-3"})

    def test_claude_md_without_agents_md_is_read(self):
        self.write("CLAUDE.md", "# Rules\n\n- An old rule (WF-9)\n")
        self.assertEqual(self.tickets(), {"WF-9"})


if __name__ == "__main__":
    unittest.main()
