"""Tests for check-spec.py: a finished spec passes, and each defect is named."""
import contextlib
import importlib.util
import io
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_spec", os.path.join(HERE, "..", "check-spec.py"))
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)
with open(os.path.join(HERE, "fixtures", "spec.md"), encoding="utf-8") as handle:
    GOOD = handle.read()
GATES = GOOD[GOOD.index("## Gates\n"):GOOD.index("## As-built\n")]
APPROVED = GOOD.replace("status: draft", "status: approved").replace(GATES, "")
ROLLOUT = "### Rollout\n- **Way back:** hide the button.\n\n"


class CheckSpecTests(unittest.TestCase):

    def problems(self, old, new, count=1):
        self.assertIn(old, GOOD)
        return cs.check(GOOD.replace(old, new, count))[0]

    def test_finished_spec_passes(self):
        problems, warnings, (part1, details) = cs.check(GOOD)
        self.assertEqual((problems, warnings), ([], []))
        self.assertLess(part1, 600)
        self.assertLess(part1, details)
        self.assertLess(details, 1000)

    def test_defects(self):
        cases = [
            ("## Scope\n", "## Limits\n", "missing section: Scope"),
            ("- **Out of scope:**", "- Not:", "Scope: Out of scope is missing"),
            ("- **Stop if:**", "- Stop:", "Scope: Stop if is missing"),
            ("- **Impact:**", "- Impact:", "Chunks: Impact is missing"),
            ("### C2 Containers", "### Containers", "Decision: no C2 diagram"),
            (" Test: `RefundOutboxTest`", "", "AC3: no 'Test:' and not (manual)"),
            ("| AC4 |", "| button |", "AC4: no chunk covers it"),
            ("| AC4 |", "| AC4, AC9 |", "Chunks names AC9, which does not exist"),
            ("- AC2:", "- AC1:", "AC1 is defined twice"),
            ("- Default:", "- Otherwise:", "Acceptance criteria: no '- Default:' line"),
            ("- [ ] Chunk 3: Button\n", "", "Chunk progress does not list the same chunks as the table"),
            ("### Chunk progress\n", "### Progress\n", "Chunk progress does not list the same chunks as the table"),
            ("bounded-context: orders", "bounded-context: orders\nticket: <TICKET-ID>",
             "frontmatter: ticket is not filled in"),
            ("## Gates", "## Open questions\n- Who pays?\n\n## Gates",
             "Open questions: not empty; settle them or let the user accept them elsewhere"),
            ("## Gates", "## Limits\ntext\n\n## Gates", "unknown section: Limits"),
            ("## Gates", "## Gates\ntext\n\n## Gates", "section appears twice: Gates"),
            ("status: draft", "status: Draft", "status is 'Draft', not one of draft, approved, built, superseded"),
            ("two days on average", "two days <!-- check -->", "Intent: a comment from the template is left"),
        ]
        for old, new, expected in cases:
            self.assertIn(expected, self.problems(old, new), new)

    def test_labels_of_the_decision(self):
        for label in ("Placement", "Responsibility", "Because", "Downside", "Public interfaces", "Expected sizes",
                      "Decided by"):
            self.assertEqual(self.problems(f"- **{label}:**", "-"), [f"Decision: {label} is missing"])
            self.assertEqual(self.problems(f"- **{label}:** ", f"- **{label}:**\n- "),
                             [f"Decision: {label} is missing"])
            for code in (f"- `**{label}:** x` ", f"```\n- **{label}:** x\n```\n- "):
                self.assertEqual(self.problems(f"- **{label}:** ", code), [f"Decision: {label} is missing"], code)
            self.assertEqual(self.problems(f"- **{label}:** ", f"- **{label}:** `Order` "), [])

    def test_diagrams_of_the_decision(self):
        for level, heading in (("C1", "System context"), ("C2", "Containers"), ("C3", "Components")):
            expected = [f"Decision: no {level} diagram"]
            self.assertEqual(self.problems(f"### {level} {heading}", f"### {heading}"), expected)
            start = GOOD.index(f"### {level} ")
            fence = GOOD.index("```mermaid", start)
            self.assertEqual(cs.check(GOOD[:fence] + "```text" + GOOD[fence + len("```mermaid"):])[0], expected)

    def test_alternatives(self):
        start, end = GOOD.index("### Alternatives\n"), GOOD.index("### Assumptions\n")
        for text in ("", "### Alternatives\n\n", "### Alternatives\nNone.\n\n", "### Alternatives\n```\n- x\n```\n\n"):
            self.assertEqual(cs.check(GOOD[:start] + text + GOOD[end:])[0],
                             ["Decision: ### Alternatives has no item"], text)

    def test_an_empty_label_does_not_take_the_next_thing_as_its_text(self):
        start, end = GOOD.index("- **Impact:**"), GOOD.index("| Chunk | File")
        self.assertEqual(cs.check(GOOD[:start] + "- **Impact:**\n\n" + GOOD[end:])[0], ["Chunks: Impact is missing"])
        self.assertEqual(cs.check(GOOD[:start] + "- **Impact:**\n  - `A`: chunk 1\n\n" + GOOD[end:])[0], [])
        self.assertEqual(cs.check(GOOD[:start] + "- **Impact:**\n  - **Port:** chunk 1\n\n" + GOOD[end:])[0], [])
        start, end = GOOD.index("- **Out of scope:**"), GOOD.index("- **Stop if:**")
        self.assertEqual(cs.check(GOOD[:start] + "- **Out of scope:**\n" + GOOD[end:])[0],
                         ["Scope: Out of scope is missing"])
        for bullet in ("", "- ", "* ", "+ ", "-   ", "2. "):
            scope = f"{bullet}**Out of scope:**{{}}\n{bullet}**Stop if:**{{}}\n\n"
            for texts, expected in (((" refunds.", " `Order` changes."), []),
                                    (("", " `Order` changes."), ["Scope: Out of scope is missing"]),
                                    ((" refunds.", ""), ["Scope: Stop if is missing"])):
                self.assertEqual(self.with_scope(scope.format(*texts)), expected, (bullet, texts))

    def with_scope(self, text):
        start, end = GOOD.index("- **Out of scope:**"), GOOD.index("## Interfaces and details\n")
        return cs.check(GOOD[:start] + text + GOOD[end:])[0]

    def test_a_label_stands_at_the_start_of_a_line(self):
        missing = ["Scope: Stop if is missing"]
        indented = ["Scope: Stop if is missing: its label is indented, start it at the margin"]
        for text, expected in (
                ("- **Out of scope:** what `**Stop if:**` says.\n", missing),
                ("- **Out of scope:** refunds.\n- `**Stop if:** x` is a label.\n", missing),
                ("- **Out of scope:** refunds, and **Stop if:** is no label here.\n", missing),
                ("- **Out of scope:**\n  - **Stop if:** `Order` changes.\n", indented),
                ("- **Out of scope:**\n  **Stop if:** `Order` changes.\n", indented),
                ("- **Out of scope:** not `**Stop if:**`.\n- **Stop if:**\n", missing),
                ("- **Out of scope:** not `**Stop if:**`.\n- **Stop if:** `Order` changes.\n", []),
                ("- **Out of scope:**\n**Partial** refunds.\n- **Stop if:** `Order` changes.\n", []),
                ("- **Out of scope:**\n`**Port:**` in a text.\n- **Stop if:** `Order` changes.\n", [])):
            self.assertEqual(self.with_scope(f"{text}\n"), expected, text)

    def test_the_hint_about_an_indented_label(self):
        hint = "its label is indented, start it at the margin"
        self.assertEqual(self.problems("- **Impact:**", "  - **Impact:**"), [f"Chunks: Impact is missing: {hint}"])
        self.assertEqual(self.problems("- **Out of scope:**", "\t**Out of scope:**"),
                         [f"Scope: Out of scope is missing: {hint}"])
        for text in ("```\n  - **Stop if:** x\n```\n", "- **Stop if:**\n- **Other:**\n  - **Stop if:** x\n"):
            self.assertEqual(self.with_scope(f"- **Out of scope:** refunds.\n{text}\n"),
                             ["Scope: Stop if is missing"], text)

    def test_impact_ends_at_the_next_label(self):
        start, end = GOOD.index("- **Impact:**"), GOOD.index("| Chunk | File")
        def details(more):
            problems, _, counted = cs.check(GOOD[:start] + f"- **Impact:** none.\n{more}\n\n" + GOOD[end:])
            self.assertEqual(problems, [], more)
            return counted[1]
        for more in ("- **Order:** one two", "**Order:** one two", "* **Order:** one two"):
            self.assertEqual(details(more), details(""), more)
        for more in ("  - **Order:** one two", "  **Order:** one two", "**Order** one two", "`**Order:**` one two",
                     "and **Order:** one"):
            self.assertEqual(details(more), details("") + 3, more)

    def test_large_needs_a_rollout(self):
        large = GOOD.replace("tier: medium", "tier: large")
        expected = ["Interfaces and details: ### Rollout is missing or empty"]
        self.assertEqual(cs.check(large)[0], expected)
        self.assertEqual(cs.check(large.replace("## Chunks\n", "### Rollout\n\n## Chunks\n"))[0], expected)
        self.assertEqual(cs.check(large.replace("## Scope\n", ROLLOUT + "## Scope\n"))[0], expected)
        self.assertEqual(cs.check(large.replace("## Chunks\n", ROLLOUT + "## Chunks\n"))[0], [])

    def test_gates_and_open_questions_in_a_draft(self):
        self.assertEqual(self.problems("## Gates", "## Open questions\nNone\n\n## Gates"), [])
        self.assertEqual(cs.check(GOOD.replace(GATES, ""))[0], ["missing section: Gates"])
        comment = ["Open questions: a comment from the template is left"]
        open_question = "Open questions: not empty; settle them or let the user accept them elsewhere"
        for text, expected in (
                ("<!-- This section and Gates go at the approval. -->\nNone", comment),
                ("None\n<!-- two\nlines -->", comment),
                ("<!-- x -->", ["empty section: Open questions"] + comment),
                ("<!-- x -->\n- Who pays?", [open_question] + comment),
                ("<!-- x -->\nNone\n- Who pays?", [open_question] + comment),
                ("```\n<!-- x -->\n```\nNone", [open_question])):
            self.assertEqual(self.problems("## Gates", f"## Open questions\n{text}\n\n## Gates"), expected, text)
        self.assertEqual(cs.check(GOOD.replace(GATES, "## Gates\n\n"))[0], ["empty section: Gates"])

    def test_an_approved_spec_has_no_gates(self):
        self.assertEqual(cs.check(APPROVED)[0], [])
        self.assertEqual(cs.check(GOOD.replace("status: draft", "status: approved"))[0], ["Gates: only in a draft"])

    def test_placeholder_but_not_code(self):
        found = self.problems("two days on average", "<how long> and <why>")
        self.assertEqual(len(found), 1)
        self.assertIn("placeholder left: <how long> and 1 more", found[0])
        self.assertEqual(self.problems("two days on average", "`List<Refund>`, p < 5"), [])

    def test_code_blocks_as_in_markdown(self):
        block = "```\nx\n```\n"
        for text, left in ((f"```a``` is code\n<how long>\n{block}", True), (f"~~~ a `b`\n<how long>\n~~~~\n{block}", False),
                           ("```\n```a``` is code\n<how long>\n```\n", False)):
            self.assertEqual(any("placeholder left: <how long>" in problem for problem in self.problems(
                "## Decision\n", f"## Decision\n{text}")), left, text)

    def test_missing_table(self):
        self.assertTrue(any("no table with 'Chunk' and 'File' columns under '## Chunks'" in p
                            for p in self.problems("| Chunk | File |", "| A | B |")))

    def test_order(self):
        start, rest = GOOD.split("## Scope\n")
        scope, rest = rest.split("## Interfaces and details\n")
        moved = f"{start}## Interfaces and details\n{rest}".replace("## Gates\n", f"## Scope\n{scope}## Gates\n")
        problems = cs.check(moved)[0]
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("sections are not in order: Intent, Decision, "), problems)

    def test_judged_as_approved_whatever_the_status(self):
        for text in (GOOD, APPROVED, GOOD.replace("status: draft", "status: superseded"),
                     APPROVED.replace("status: approved", "status: superseded")):
            self.assertEqual(cs.check(text)[0], [])
            start, end = text.index("## Interfaces and details\n"), text.index("## Chunks\n")
            self.assertEqual(cs.check(text[:start] + "## Interfaces and details\n\n" + text[end:])[0],
                             ["empty section: Interfaces and details"])
            self.assertEqual(cs.check(text[:start] + "## Interfaces and details\nNone.\n\n" + text[end:])[0], [])
        self.assertIn("frontmatter: structure is legacy, which only a built or superseded one may be",
                      cs.check(GOOD.replace("status: draft", "status: built\nstructure: legacy"))[0])

    def test_as_built_is_not_searched_or_counted(self):
        text = GOOD + "Built <!-- x -->\n\n### Retrospective\n" + "word " * 2000 + "<why> <!-- x -->\n"
        self.assertEqual(cs.check(text), ([], [], cs.check(GOOD)[2]))

    def padded(self, heading, words, text=GOOD):
        return text.replace(f"{heading}\n", f"{heading}\n" + "word " * words + "\n\n", 1)

    def test_length_of_part_1(self):
        part1, details = cs.check(GOOD)[2]
        for heading in ("## Intent", "## Decision", "## Acceptance criteria", "## Scope"):
            self.assertEqual(cs.check(self.padded(heading, 600 - part1)), ([], [], (600, details + 600 - part1)))
            self.assertEqual(cs.check(self.padded(heading, 601 - part1))[:2], (
                [], ["601 words to approve, over the limit of 600 for medium: cut, or split the ticket"]))

    def test_length_with_the_details(self):
        part1, details = cs.check(GOOD)[2]
        warning = ["1501 words with the details, over the limit of 1500 for medium: cut, or split the ticket"]
        for place in ("`OrderController` serves", "`PaymentPort` is implemented", "| Chunk | File"):
            for more, expected in ((1500, []), (1501, warning)):
                text = GOOD.replace(place, "word " * (more - details) + "\n\n" + place, 1)
                self.assertEqual(cs.check(text), ([], expected, (part1, more)), place)

    def test_limits_of_large(self):
        large = GOOD.replace("tier: medium", "tier: large").replace("## Chunks\n", ROLLOUT + "## Chunks\n")
        part1, details = cs.check(large)[2]
        self.assertEqual(cs.check(self.padded("## Intent", 1000 - part1, large))[1], [])
        self.assertEqual(cs.check(self.padded("## Intent", 1001 - part1, large))[1],
                         ["1001 words to approve, over the limit of 1000 for large: cut, or split the ticket"])
        self.assertEqual(cs.check(self.padded("## Interfaces and details", 3001 - details, large))[1],
                         ["3001 words with the details, over the limit of 3000 for large: cut, or split the ticket"])

    def test_the_rest_is_not_counted(self):
        extra = "```\n" + "word " * 2000 + "\n```\n| " + "word " * 2000 + "|\n"
        for heading in ("## Decision", "## Interfaces and details"):
            self.assertEqual(cs.check(GOOD.replace(f"{heading}\n", f"{heading}\n{extra}"))[2], cs.check(GOOD)[2])
        self.assertEqual(self.problems("Chunk notes: ", "Chunk notes: " + "word " * 2000), [])
        self.assertEqual(cs.check(GOOD.replace("Chunk notes: ", "Chunk notes: " + "word " * 2000))[2],
                         cs.check(GOOD)[2])

    def test_the_output(self):
        def run(text):
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "spec.md")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = cs.main([path])
            return code, out.getvalue()
        part1, details = cs.check(GOOD)[2]
        self.assertEqual(run(GOOD), (0, f"spec: OK ({part1} words to approve, {details} with the details)\n"))
        more = 1501 - details
        self.assertEqual(run(self.padded("## Scope", more)), (0, (
            f"spec: OK ({part1 + more} words to approve, 1501 with the details)\n"
            f"warning: {part1 + more} words to approve, over the limit of 600 for medium: cut, or split the ticket\n"
            "warning: 1501 words with the details, over the limit of 1500 for medium: cut, or split the ticket\n")))


if __name__ == "__main__":
    unittest.main()
