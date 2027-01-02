"""Tests for check-rule-citations.py: which rules count as tagged, and which files can cite them."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "check-rule-citations.py"))
_spec = importlib.util.spec_from_file_location("check_rule_citations", SCRIPT)
citations = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(citations)


class RuleCitationsTests(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="citations-test-")
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.write("CLAUDE.md", "# Rules\n\n- Keep it small. (TRA-1)\n- Lock the order. (see ORD-5)\n")

    def write(self, path, text):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def report(self, *args):
        """({ticket: (rule, cited by, times)}, stderr)"""
        result = subprocess.run([sys.executable, SCRIPT, *args], cwd=self.root, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [line.strip("| ").split(" | ") for line in result.stdout.decode().splitlines()
                if line.startswith("| ") and not line.startswith("| Origin")]
        return {row[0]: tuple(row[1:]) for row in rows}, result.stderr.decode()

    def test_each_ticket_prefix_counts_unless_it_is_excluded(self):
        self.assertEqual(self.report()[0], {"TRA-1": ("CLAUDE.md: Keep it small.", "-- none --", "0"),
                                            "ORD-5": ("CLAUDE.md: Lock the order.", "-- none --", "0")})
        self.assertEqual(list(self.report("--exclude-prefix", "ord")[0]), ["TRA-1"])

    def test_a_design_doc_cites_the_tickets_of_others(self):
        self.write("specs/tra/tra-2-x.md", "---\nticket: TRA-2\n---\nAs TRA-1 and TRA-2 say.\n")
        self.write("specs/archive/tra/tra-3-x.md", "---\nticket: TRA-3\n---\nTRA-1\n")
        self.write("specs/tra/tra-1-x.md", "---\nticket: TRA-1\n---\nTRA-1\n")
        self.write("specs/README.md", "TRA-1\n")
        self.assertEqual(self.report("--design-dir", "specs")[0]["TRA-1"][1:], ("TRA-2, TRA-3", "2"))

    def test_the_default_archive_is_read_only_without_a_design_dir(self):
        self.write("docs/specs/archive/TRA-4/TRA-4_PHASE1.md", "TRA-1\n")
        self.write("specs/tra/tra-2-x.md", "---\nticket: TRA-2\n---\nTRA-1\n")
        cited = lambda *args: self.report(*args)[0]["TRA-1"][1:]
        self.assertEqual(cited(), ("TRA-4", "1"))
        self.assertEqual(cited("--design-dir", "specs"), ("TRA-2", "1"))
        self.assertEqual(cited("--design-dir", "specs", "--archive-dir", "docs/specs/archive"), ("TRA-2, TRA-4", "2"))
        self.assertEqual(cited("--design-dir", "docs/specs"), ("TRA-4", "1"))

    def test_never_cited_agrees_with_the_printed_report(self):
        self.write("AGENTS.md", "- [GIT-1] Read the full ref. (TRA-9)\n- Lock it. (TRA-1)\n- Both. (TRA-9)\n")
        self.write("specs/tra/tra-2-x.md", "---\nticket: TRA-2\n---\nTRA-1\n")
        files = [os.path.join(self.root, name) for name in ("CLAUDE.md", "AGENTS.md")]
        found = citations.never_cited(files, os.path.join(self.root, "specs"), set())
        self.assertEqual([("ORD-5", files[0], "CLAUDE.md: Lock the order."),
                          ("TRA-9", files[1], "AGENTS.md: [GIT-1] Read the full ref."),
                          ("TRA-9", files[1], "AGENTS.md: Both.")], found)
        result = subprocess.run([sys.executable, SCRIPT, "--rules", *files, "--design-dir", "specs"], cwd=self.root,
                                stdout=subprocess.PIPE, check=True)
        rows = [line.strip("| ").split(" | ") for line in result.stdout.decode().splitlines()
                if line.startswith("| ") and not line.startswith("| Origin")]
        self.assertEqual([(ticket, label) for ticket, _, label in found],
                         [(row[0], row[1]) for row in rows if row[3] == "0"])

    def test_nothing_to_report(self):
        self.write("CLAUDE.md", "- No tag.\n")
        rows, err = self.report()
        self.assertEqual(rows, {})
        self.assertIn("no ticket-tagged rules", err)
        self.assertIn("no rule files", self.report("--rules", "none.md")[1])


if __name__ == "__main__":
    unittest.main()
