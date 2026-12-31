"""Tests for check-spec.py: a finished spec passes, and each defect is named."""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_spec", os.path.join(HERE, "..", "check-spec.py"))
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)
with open(os.path.join(HERE, "fixtures", "spec.md"), encoding="utf-8") as handle:
    GOOD = handle.read()


class CheckSpecTests(unittest.TestCase):

    def problems(self, old, new, count=1):
        self.assertIn(old, GOOD)
        return cs.check(GOOD.replace(old, new, count))[0]

    def test_finished_spec_passes(self):
        problems, warnings, counted = cs.check(GOOD)
        self.assertEqual((problems, warnings), ([], []))
        self.assertLess(counted, 1000)

    def test_defects(self):
        cases = [
            ("## Boundaries\n", "## Limits\n", "missing section: Boundaries"),
            ("tier: medium", "tier: large", "missing section: Rollout"),
            ("- **Because:** it has", "- it has", "Architecture decision: Because is missing"),
            ("### C2 Containers", "### Containers", "C4 diagrams: no C2 diagram"),
            (" Test: `RefundOutboxTest`", "", "AC3: no 'Test:' and not (manual)"),
            ("| AC4 |", "| button |", "AC4: no chunk covers it"),
            ("| AC4 |", "| AC4, AC9 |", "Implementation names AC9, which does not exist"),
            ("- AC2:", "- AC1:", "AC1 is defined twice"),
            ("- Default:", "- Otherwise:", "Acceptance criteria: no '- Default:' line"),
            ("- [ ] Chunk 3: Button\n", "", "Chunk progress does not list the same chunks as the table"),
            ("- **Stop if:**", "- Stop:", "Boundaries: Stop if is missing"),
            ("bounded-context: orders", "bounded-context: orders\nticket: <TICKET-ID>",
             "frontmatter: ticket is not filled in"),
            ("## Gates", "## Open questions\n- Who pays?\n\n## Gates",
             "Open questions: not empty; settle them or let the user accept them elsewhere"),
            ("two days on average", "two days <!-- check -->", "Problem: a comment from the template is left"),
        ]
        for old, new, expected in cases:
            self.assertIn(expected, self.problems(old, new), new)

    def test_placeholder_but_not_code(self):
        found = self.problems("two days on average", "<how long> and <why>")
        self.assertEqual(len(found), 1)
        self.assertIn("placeholder left: <how long> and 1 more", found[0])
        self.assertEqual(self.problems("two days on average", "`List<Refund>`, p < 5"), [])

    def test_missing_table(self):
        self.assertTrue(any("Implementation table" in p for p in self.problems("| Chunk | File |", "| A | B |")))

    def test_order(self):
        moved = GOOD.replace("## Plan\n", "## X\n").replace("## Gates\n", "## Plan\ntext\n\n## Gates\n")
        self.assertTrue(any("order" in p for p in cs.check(moved)[0]))

    def test_length_is_a_warning(self):
        problems, warnings, _ = cs.check(GOOD.replace("## Plan\n", "## Plan\n" + "word " * 1500))
        self.assertEqual(problems, [])
        self.assertIn("over the limit of 1500", warnings[0])

    def test_diagrams_tables_and_code_are_not_counted(self):
        extra = "```\n" + "word " * 2000 + "\n```\n| " + "word " * 2000 + "|\n"
        self.assertEqual(cs.check(GOOD.replace("## Plan\n", "## Plan\n" + extra))[2], cs.check(GOOD)[2])


if __name__ == "__main__":
    unittest.main()
