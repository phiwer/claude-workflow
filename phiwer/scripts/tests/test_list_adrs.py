"""Tests for list-adrs.py."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "list-adrs.py"))
TEMPLATE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "skills", "wf-design", "references",
                                        "adr-template.md"))
ADRS = {
    "0001-ids.md": "# Refer to aggregates by id\n\n## Status\n\nAccepted\n\n## Context\nSECRET TEXT about orders\n",
    "0002-outbox.md": "---\nstatus: accepted\n---\n# Use an outbox for messages\norders and refund\n",
    "0003-old.md": "# Call the provider directly\n\n* Status: superseded by 0002\n",
    "0004-refund.md": "# Refund is its own context\n\n- **Status:** Proposed\n- **Rule:** Refund code stays in `refund`.\n",
    "0005-bare.md": "# No status here\n",
    "README.md": "# About these\n",
    "template.md": "# Title\n",
}


class ListAdrsTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.tmp.name, "adr"))
        for name, text in ADRS.items():
            with open(os.path.join(self.tmp.name, "adr", name), "w", encoding="utf-8") as handle:
                handle.write(text)

    def run_script(self, *args):
        result = subprocess.run([sys.executable, SCRIPT] + list(args), cwd=self.tmp.name,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.returncode, result.stdout.decode().splitlines()

    def test_lists_those_in_force_without_their_text(self):
        code, lines = self.run_script("adr")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "adr/0001-ids.md | Accepted | Refer to aggregates by id",
            "adr/0002-outbox.md | accepted | Use an outbox for messages",
            "adr/0004-refund.md | Proposed | Refund is its own context | Refund code stays in `refund`.",
            "adr/0005-bare.md | no status | No status here",
            "adrs: 4 in force, 1 not in force"])

    def test_match_ranks(self):
        _, lines = self.run_script("adr", "--match", "Refund", "--match", "orders")
        self.assertEqual([line.split(" ")[0] for line in lines[:-1]],
                         ["adr/0002-outbox.md", "adr/0004-refund.md", "adr/0001-ids.md"])

    def test_limit(self):
        _, lines = self.run_script("adr", "--limit", "1")
        self.assertEqual(len(lines), 2)
        self.assertIn("3 not shown", lines[-1])

    def test_the_new_template(self):
        with open(TEMPLATE, encoding="utf-8") as handle:
            text = handle.read().split("```markdown\n")[1].split("\n```")[0]
        for old, new in (("<number>", "6"), ("<the decision>", "Keep amounts in cents")):
            text = text.replace(old, new)
        text = re.sub(r"(\*\*Rule:\*\*) <.*>", r"\1 An amount is a `long`: cents.", text)
        with open(os.path.join(self.tmp.name, "adr", "0006-cents.md"), "w", encoding="utf-8") as handle:
            handle.write(text)
        _, lines = self.run_script("adr", "--match", "cents")
        self.assertEqual(lines[0], "adr/0006-cents.md | proposed | ADR-6: Keep amounts in cents"
                                   " | An amount is a `long`: cents.")

    def test_no_folder(self):
        self.assertEqual(self.run_script("nope")[0], 2)


if __name__ == "__main__":
    unittest.main()
