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

    def test_prints_the_section_as_it_is_in_the_spec(self):
        code, out, _ = self.run_script(SPEC)
        self.assertEqual(0, code)
        section = re.search(r"^## C4 diagrams\n.*?(?=^## Plan$)", self.spec, re.S | re.M).group(0)
        self.assertEqual(section.strip(), out.strip())
        for level in ("### C1", "### C2", "### C3"):
            self.assertIn(level, out)
        self.assertGreaterEqual(out.count("```mermaid"), 3)

    def test_a_heading_inside_a_diagram_does_not_end_the_section(self):
        code, out, _ = self.run_on("## C4 diagrams\n\n```mermaid\n## not a heading\nA --> B\n```\n\n## Plan\nSecret\n")
        self.assertEqual(0, code)
        self.assertIn("A --> B", out)
        self.assertNotIn("Secret", out)

    def test_without_a_diagram_it_prints_nothing(self):
        for text in ("## Plan\nText\n", "## C4 diagrams\n\n### C1 System context\n\n## Plan\nText\n"):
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
