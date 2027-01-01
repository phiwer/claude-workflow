"""Tests for c4-section.py."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "c4-section.py")
SPEC = os.path.join(HERE, "fixtures", "spec.md")


class C4SectionTests(unittest.TestCase):

    def setUp(self):
        with open(SPEC, encoding="utf-8") as handle:
            self.spec = handle.read()

    def run_script(self, *args):
        result = subprocess.run([sys.executable, SCRIPT] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.returncode, result.stdout.decode("utf-8"), result.stderr.decode("utf-8")

    def run_on(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec.md")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            return self.run_script(path)

    def test_prints_the_diagrams_as_they_are_in_the_spec(self):
        code, out, _ = self.run_script(SPEC)
        self.assertEqual(0, code)
        section = re.search(r"^### C1 .*?(?=^## Acceptance criteria$)", self.spec, re.S | re.M).group(0)
        self.assertEqual("## C4 diagrams\n\n" + section.strip() + "\n", out)
        self.assertIn("The web app and the orders service change.", out)
        for level in ("### C1", "### C2", "### C3"):
            self.assertIn(level, out)
        self.assertGreaterEqual(out.count("```mermaid"), 3)

    def test_prints_nothing_else_of_the_decision(self):
        diagram = "### C2 Containers\nOne.\n\n```mermaid\n### not a heading\n## nor this\nA --> B\n```"
        code, out, _ = self.run_on(
            f"## Decision\nSecret\n\n### Alternatives\n- Secret\n\n{diagram}\n\n### Assumptions\n- Secret\n\n"
            "### C3 Components\nTwo.\n\n## Scope\n### C1 Secret\nSecret\n")
        self.assertEqual((0, f"## C4 diagrams\n\n{diagram}\n\n### C3 Components\nTwo.\n"), (code, out))

    def test_without_a_diagram_it_prints_nothing(self):
        sequence = "```mermaid\nsequenceDiagram\n```\n"
        for text in ("## Scope\nText\n", "## Decision\n\n### C1 System context\n\n## Scope\nText\n",
                     f"## Decision\n{sequence}\n### C1 System context\n\n## Scope\n{sequence}"):
            with self.subTest(text):
                code, out, err = self.run_on(text)
                self.assertEqual((1, ""), (code, out))
                self.assertIn("no C4 diagrams", err)

    def test_a_missing_doc_or_argument_is_an_error(self):
        for args in ((), ("/no/such/spec.md",)):
            with self.subTest(args):
                code, out, err = self.run_script(*args)
                self.assertEqual((2, ""), (code, out))
                self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
