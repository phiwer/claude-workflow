"""Tests for contract.py: reading, finding and identifying a spec. Run with:
python3 -m unittest discover -s phiwer/factory/tests
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PLUGIN)

from factory import contract  # noqa: E402
from factory.common import FactoryError, read_json, schema_errors  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "complete")
DOC = "docs/specs/demo/demo-2-slugs.v1.md"
with open(os.path.join(FIXTURE, DOC), "rb") as handle:
    RAW = handle.read()
TEXT = RAW.decode("utf-8")


class ContractCase(unittest.TestCase):
    def edit(self, *changes, text=TEXT):
        for old, new in changes:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        return text

    def problems(self, *changes, name=DOC):
        data, problems = contract.parse(self.edit(*changes), name)
        self.assertEqual(data is None, bool(problems))
        return problems

    def line(self, start, text=TEXT):
        return next(i for i, l in enumerate(text.split("\n"), 1) if l.startswith(start))

    def one(self, expected, *changes, at=None, name=DOC):
        """Exactly one problem, holding `expected`, on the line that starts with `at`."""
        problems = self.problems(*changes, name=name)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(expected, problems[0][1])
        if at is not None:
            self.assertEqual(problems[0][0], self.line(at, self.edit(*changes)))

    def accepted(self, *changes, name=DOC):
        data, problems = contract.parse(self.edit(*changes), name)
        self.assertEqual(problems, [])
        return data


class FixtureTest(ContractCase):
    def test_reads_the_complete_example(self):
        data, problems = contract.parse(RAW, DOC)
        self.assertEqual(problems, [])
        data.update(doc=DOC, sha256=contract.spec_hash(RAW))
        schema = read_json(os.path.join(PLUGIN, "factory", "schemas", "spec.schema.json"))
        self.assertEqual(schema_errors(data, schema), [])
        self.assertEqual((data["id"], data["version"], data["title"], data["notRead"]),
                         ("DEMO-2", 1, "Rename shorten and add slugs", []))
        self.assertEqual([len(data[k]) for k in ("chunks", "criteria", "checks", "impact")], [2, 5, 2, 3])
        self.assertEqual(sum(len(entry["keep"]) for entry in data["impact"]), 2)
        self.assertEqual(data["assumptions"][0], {
            "id": "A1", "kind": "verified", "source": "`report.py`, `legacy.py`",
            "text": "These are the only callers of `shorten`."})
        self.assertEqual(data["assumptions"][1]["source"], None)
        self.assertIn("do not add transliteration.", data["assumptions"][1]["text"])
        self.assertEqual([c["timeoutSec"] for c in data["checks"]], [600, 60])
        self.assertEqual(data["criteria"][4]["check"], None)
        self.assertEqual(data["chunks"][1]["covers"], ["AC1", "AC2", "AC5"])
        self.assertEqual(data["chunks"][0]["files"][2],
                         {"op": "delete", "path": "legacy.py", "text": "nothing calls it"})
        self.assertEqual(len(data["chunks"][1]["notes"]), 1)

    def test_optional_parts(self):
        data = self.accepted(
            ("- removed `legacy`", "- removed `legacy` in `src/**`"),
            ("## Stop if", "## Stop If"),
            ("covers: AC3", "covers: None"), ("covers: AC1, ", "covers: AC3, AC1, "))
        self.assertEqual(data["impact"][1]["in"], "src/**")
        self.assertEqual(data["notRead"], ["Stop If"])
        self.assertEqual(data["chunks"][0]["covers"], [])


class LineTest(ContractCase):
    def test_every_pattern_names_the_line_the_section_and_the_form(self):
        cases = [
            ("- A1 [verified: ", "- A1 [verified] ", "Assumptions", "- A1 [verified: `path`]: claim"),
            ("If wrong: other", "Otherwise: other", "Assumptions",
             "- A1 [accepted]: claim. If wrong: what then", "- A2"),
            ("- D1: ", "- D1 ", "Decisions", "- D1: choice over alternative, because reason"),
            ("- removed `legacy`", "- removed legacy", "Impact",
             "- removed `name` or - changed `name` in `glob`"),
            ("  - keep `CHANGELOG.md`: ", "  - keep `CHANGELOG.md` ", "Impact", "  - keep `glob`: reason"),
            ("- slug-tests: ", "- slug tests: ", "Checks",
             "- name: `command` or - name: `command`, timeout 900"),
            ("- AC1 [new: slug-tests]: ", "- AC1 [new]: ", "Acceptance criteria",
             "- AC1 [new: check]: behaviour"),
            ("- AC5 [manual]: ", "- AC5 [manual] ", "Acceptance criteria",
             "- AC1 [manual]: what a person looks at"),
            ("### Chunk 1: ", "### Chunk one: ", "Chunks", "### Chunk 1: title"),
            ("- covers: AC3", "- covers: AC3 and AC4", "Chunks", "- covers: AC1, AC2"),
            ("- change `report.py`: ", "- change report.py: ", "Chunks",
             "- change `path`: what changes"),
            ("- note: ", "- note ", "Chunks", "- note: text for the builder"),
        ]
        for old, new, section, form, *at in cases:
            with self.subTest(new):
                text = self.edit((old, new))
                found = self.problems((old, new))
                self.assertEqual(len(found), 1, found)
                self.assertEqual(found[0][0], self.line(at[0] if at else new, text))
                self.assertRegex(found[0][1], rf'^{section}: cannot read "')
                self.assertTrue(found[0][1].endswith("; expected " + form), found[0][1])

    def test_two_broken_lines_give_two_problems_in_order(self):
        found = self.problems(("- note: ", "- nota: "), ("- D1: ", "- D: "))
        self.assertEqual([line for line, _ in found],
                         [self.line("- D1: "), self.line("- note: ")])
        self.assertRegex(contract.format_problems(DOC, found), rf"(?m)^{DOC}:\d+: Decisions: ")

    def test_prose_and_quotes(self):
        long = "Some prose that is not an item. " * 4
        self.one(f'Decisions: cannot read "{long[:60]}";', ("## Decisions\n", f"## Decisions\n{long}\n"))
        self.one("Chunks: cannot read", ("## Chunks\n", "## Chunks\nFirst some prose.\n"), at="First some")

    def test_none(self):
        for text in ("None", "None.", "None: nobody asked", "None: it\ngoes on"):
            with self.subTest(text):
                self.accepted(("None\n", text + "\n"))
        block = TEXT[TEXT.index("- D1:"):TEXT.index("## Interfaces")]
        self.assertEqual(self.accepted((block, "None: all is easy to undo\n\n"))["decisions"], [])
        self.one("nothing beside None", (block, "None\n" + block), at="- D1:")
        self.one("Decisions: cannot read", (block, "Nonesuch\n\n"), at="Nonesuch")
        self.one("Decisions: the section is empty", (block, "\n"), at="## Decisions")


class StructureTest(ContractCase):
    def test_characters(self):
        for char, code in (("\u202e", "U+202E"), ("\u2066", "U+2066"), ("\x1b", "U+001B"), ("\r", "U+000D")):
            with self.subTest(code):
                self.one(code, ("- slug-tests: `", f"- slug-tests: `{char}"), at="- slug-tests")
        self.accepted(("Article addresses", "Article\taddresses"))
        self.assertEqual(contract.parse(b"---\n\xff\n", DOC), (None, [(2, "the file is not UTF-8")]))

    def test_frontmatter(self):
        self.one("the old format", ("spec_format: 1\n", ""))
        self.one(contract.OLD_FORMAT, ("spec_format: 1\n", ""), ("- D1: ", "- D "), ("type: Spec\n", ""))
        self.one("spec_format", ("spec_format: 1", "spec_format: 2"), at="spec_format")
        self.one("type is", ("type: Spec", "type: Note"), at="type")
        self.one("id is", ("id: DEMO-2", "id: demo-2"), at="id")
        self.one("version is missing", ("version: 1\n", ""))
        self.one("version is", ("version: 1", "version: 0"), at="version")
        self.one("no frontmatter", ("---\ntype", "type"))
        self.accepted(("version: 1\n", "version: 1\nowner: me   # ignored\n"))

    def test_file_name(self):
        for name in ("demo-3-slugs.v1.md", "demo-2-slugs.v2.md", "demo-2.v1.md", "demo-2-slugs.md"):
            with self.subTest(name):
                self.one("expected demo-2-<short name>.v1.md", name="docs/specs/demo/" + name)

    def test_comments(self):
        data = self.accepted(("- D1: ", "<!-- - D9: no\n\n## Plan\n-->\n- D1: "))
        self.assertEqual([d["id"] for d in data["decisions"]], ["D1"])
        # line numbers stay
        self.one("Decisions: cannot read", ("- D1: ", "  <!-- one\ntwo -->\n- D "), at="- D Raise")
        self.one("never closed", ("None\n", "None\n\n"), ("## Out of scope\n", "## Out of scope\n<!-- x\n"),
                 at="<!-- x")

    def test_headings(self):
        self.one("no title", ("# Rename shorten and add slugs\n", ""))
        self.one("a second title", ("## Plan\n", "# Another\n## Plan\n"), at="# Another")
        self.one("## Plan is there twice", ("## Stop if\n", "## Plan\n"))
        self.one("## Impact is missing", ("## Impact\n", "## Extra\n"))
        self.one("Problem: the section is empty", ("## Plan\n", "## Plan\nText\n## More\n"),
                 ("## Problem\n", "## Problem\n## Story\n"), at="## Problem")
        fenced = "```\n## Plan\n# Title\n```\n### Detail\n"
        self.accepted(("## Interfaces\n", "## Interfaces\n" + fenced))
        self.assertIn("fenced block is never closed",
                      str(self.problems(("## Open questions\n", "```\n## Open questions\n"))))

    def test_introduction_of_a_later_version(self):
        name = DOC.replace(".v1.", ".v2.")
        version = ("version: 1", "version: 2")
        title = "# Rename shorten and add slugs\n"
        self.one("Changed from version 1:", version, name=name, at="# Rename")
        self.one("Changed from version 1:", version, (title, title + "\nChanged: all\n"), name=name,
                 at="Changed: all")
        self.accepted(version, (title, title + "\nChanged from version 1: the limit.\n"), name=name)

    def test_edge_cases_need_a_default(self):
        self.one("- default:", ("- default: ", "- otherwise: "), at="## Edge cases")


class RuleTest(ContractCase):
    """Step 6: rules across lines."""

    def test_numbers(self):
        self.one("A1 is there twice", ("- A2 [", "- A1 ["), at="- A1 [accepted")
        self.one("D1 is there twice", ("- D1: ", "- D1: a\n- D1: "), at="- D1: Raise")
        self.one("AC1 is there twice", ("- AC4 [", "- AC1 ["), at="- AC1 [unchanged")
        self.one("rename-tests is there twice", ("- slug-tests: ", "- rename-tests: `true`\n- slug-tests: "),
                 at="- rename-tests: `python3")
        self.one("expected chunk 2", ("### Chunk 2", "### Chunk 3"), at="### Chunk 3")

    def test_a_chunk_is_complete(self):
        self.one("another", ("- covers: AC3\n", "- covers: AC3\n- covers: AC4\n"), at="- covers: AC4")
        self.one("no covers line", ("- covers: AC3\n", ""), ("covers: AC1,", "covers: AC3, AC1,"),
                 at="### Chunk 1")
        self.one("no file line", ("### Chunk 2", "### Chunk 2: Wait\n- covers: None\n\n### Chunk 3"),
                 at="### Chunk 2")

    def test_paths_in_a_chunk(self):
        new = "- change `textkit.py`: rename"
        self.one("there twice", (new, "- delete `report.py`: x\n" + new), at="- change `report.py`")
        self.one("there twice", (new, "- change `a/*`: x\n- change `a/*`: y\n" + new), at="- change `a/*`: y")
        self.accepted((new, "- change `a/*`: x\n- create `a/*`: y\n" + new))
        for path in ("/etc/x", "a\\b", "a b", "../x", ".claude/guardrails.json", DOC,
                     DOC[:-3] + ".approval.json"):
            with self.subTest(path):
                self.one(path, (new, f"- change `{path}`: x\n" + new), at=f"- change `{path}`")

    def test_a_path_in_another_form_is_refused(self):
        for path in ("./new.py", "src//new.py", "src/./new.py", "src/"):
            found = self.problems(("create `tests/test_slugify.py`", f"create `{path}`"))
            self.assertEqual(len(found), 1, path)
            self.assertIn(f"the path `{path}` is not allowed: write it as", found[0][1])

    def test_commit_subject(self):
        for length, good in ((65, True), (66, False)):     # "DEMO-2 " is 7 characters
            change = ("Chunk 2: Add slugify", "Chunk 2: " + "x" * length)
            if good:
                self.accepted(change)
            else:
                self.one("commit subject", change, at="### Chunk 2")

    def test_covers(self):
        self.one("AC9 is not under", ("- covers: AC3", "- covers: AC3, AC9"), at="- covers: AC3, AC9")
        self.one("no chunk covers AC3", ("- covers: AC3", "- covers: None"), at="- AC3")
        self.one("no chunk covers AC5", (", AC5", ""), at="- AC5")

    def test_one_kind_per_check(self):
        self.one("for the same check slug-tests", ("AC2 [new:", "AC2 [unchanged:"), at="- AC2")

    def test_deleting_needs_impact(self):
        block = TEXT[TEXT.index("- removed `shorten`"):TEXT.index("## Out of scope")]
        found = self.problems((block, "None\n\n"))
        self.assertEqual(len(found), 2)     # one per deleted file
        self.assertIn("deletes `legacy.py`, but Impact says None", found[0][1])

    def test_open_questions(self):
        self.one("Open questions: cannot read", ("None\n", "- Which limit?\n"), at="- Which")
        self.one("Open questions: the section is empty", ("None\n", "\n"), at="## Open")
        self.accepted(("## Open questions\nNone\n", ""))

    def test_timeout_is_positive(self):
        self.one("at least 1 second", ("timeout 60", "timeout 0"), at="- rename-tests")


class HashTest(unittest.TestCase):
    def test_only_line_endings_do_not_count(self):
        crlf = RAW.replace(b"\n", b"\r\n")
        self.assertEqual(contract.spec_hash(RAW), contract.spec_hash(crlf))
        self.assertEqual(contract.parse(crlf, DOC), contract.parse(RAW, DOC))
        for other in (RAW + b"\n", RAW.replace(b"default: ", b"default:  "), RAW.replace(b"\n", b"\r")):
            self.assertNotEqual(contract.spec_hash(RAW), contract.spec_hash(other))


class FindTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = os.path.realpath(temp.name)

    def add(self, name, text="", folder="docs/specs/demo"):
        os.makedirs(os.path.join(self.root, folder), exist_ok=True)
        with open(os.path.join(self.root, folder, name), "w", encoding="utf-8") as handle:
            handle.write(text)
        return f"{folder}/{name}"

    def find(self, target):
        return contract.find(self.root, "docs/specs", target)

    def test_an_id_means_the_highest_version(self):
        first = self.add("demo-2-slugs.v2.md")
        last = self.add("demo-2-other-name.v10.md")
        self.add("demo-2-slugs.v2.approval.json")
        self.add("demo-20-slugs.v11.md")
        self.assertEqual(self.find("DEMO-2"), last)
        self.assertEqual(self.find("demo-2"), last)
        self.assertEqual(self.find(os.path.join(self.root, first)), first)
        self.assertEqual(contract.versions(self.root, "docs/specs", "DEMO-2"), {2: first, 10: last})

    def test_errors(self):
        path = self.add("demo-2-a.v1.md")
        self.add("demo-2-b.v1.md")
        stray = self.add("demo-5-a.v1.md", folder="docs")
        self.add("demo-3-old.md", "---\nstatus: approved\n---\n")
        self.add("demo-4-new.md", "---\nspec_format: 1\n---\n")
        for target, message in (
                ("DEMO-2", "version 1 is there twice"), (os.path.join(self.root, path), "twice"),
                ("DEMO-3", contract.OLD_FORMAT), ("DEMO-4", r"demo-4-<short name>\.v<version>\.md"),
                ("DEMO-9", "no spec found"), ("nonsense", "neither"), ("OTHER-1", "no spec found"),
                (os.path.join(self.root, stray), "wrong folder"),
                (os.path.join(self.root, "x.md"), "is not a file")):
            with self.subTest(target), self.assertRaisesRegex(FactoryError, message):
                self.find(target)

    def test_a_path_to_an_old_format_spec_is_left_to_parse(self):
        old = self.add("demo-3-old.md", "---\nstatus: approved\n---\n")
        self.assertEqual(self.find(os.path.join(self.root, old)), old)


if __name__ == "__main__":
    unittest.main()
