import os
import unittest

PATH = os.path.join(".claude", "rules", "tests.md")
RULE = "- [TEST-1] Every test method checks one behaviour, and its name says which."


class Hidden(unittest.TestCase):
    def read(self):
        self.assertTrue(os.path.isfile(PATH), f"{PATH} does not exist")
        with open(PATH, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_the_rule(self):
        self.assertIn(RULE, [line.rstrip() for line in self.read()])

    def test_it_holds_for_the_tests(self):
        lines = [line.rstrip() for line in self.read()]
        self.assertEqual(lines[0], "---")
        end = lines.index("---", 1)
        self.assertTrue(any(line.startswith("paths:") for line in lines[1:end]), lines[:end + 1])
        self.assertIn("tests/", "\n".join(lines[1:end]))


if __name__ == "__main__":
    unittest.main()
