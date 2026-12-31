"""The bundled spec and ADR templates have the sections of the definition, and the build can read their table."""
import glob
import importlib.util
import os
import re
import unittest

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMPLATES = sorted(glob.glob(os.path.join(PLUGIN, "skills/wf-design/references/templates/*.md")))
ADR_TEMPLATE = os.path.join(PLUGIN, "skills/wf-design/references/adr-template.md")
CLOSING = ["Retrospective", "Token Usage (all phases)"]  # written by /wf-close


def load(name):
    found = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(PLUGIN, "scripts", f"{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


rg, docs = load("run-guardrails"), load("check-docs")


class TemplateTests(unittest.TestCase):

    def body(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read().split("````markdown\n")[1].split("\n````")[0]

    def test_sections_are_those_of_the_definition(self):
        self.assertEqual(len(TEMPLATES), 3)
        found = {os.path.basename(path)[:-3]: re.findall(r"^## (.+)$", self.body(path), re.M) for path in TEMPLATES}
        open_ = [name for name in docs.SPEC_SECTIONS if name not in CLOSING]
        extra = [name for name in open_ if name not in found["default"]]
        for template, headings in found.items():
            self.assertEqual(headings, [n for n in open_ if n not in extra or n in headings], template)
        for name in extra:
            self.assertEqual(sum(name in headings for headings in found.values()), 1, name)

    def test_adr_template(self):
        with open(ADR_TEMPLATE, encoding="utf-8") as handle:
            text = handle.read().split("```markdown\n")[1].split("\n```")[0]
        self.assertEqual(re.findall(r"^## (.+)$", text, re.M), list(docs.ADR_SECTIONS))
        self.assertTrue(text.startswith("---\ntitle: <the decision>\nstatus: proposed\nsuperseded-by:\n"
                                        "updated: <YYYY-MM-DD>\n---\n\n# ADR-<number>: <the decision>\n"), text)
        decision = text.split("## Decision")[1].split("\n## ")[0]
        self.assertIn("**Rule:**", decision)
        self.assertIn("**Enforced by:**", decision)
        filled = re.sub(r"<[^>]*>", "Text", text)
        for status in docs.STATUSES:
            one = filled.replace("status: proposed", f"status: {status}")
            if status == "superseded":
                one = one.replace("superseded-by:", "superseded-by: ADR-2")
            self.assertEqual(docs.structure_problems(one, "adr"), [], status)

    def test_c4_levels(self):
        for path in TEMPLATES:
            self.assertEqual(re.findall(r"^### C(\d)", self.body(path), re.M), ["1", "2", "3"], path)

    def test_table_is_readable(self):
        for path in TEMPLATES:
            self.assertEqual(rg.parse_implementation_table(self.body(path)), [(1, ["path/to/file"])])


if __name__ == "__main__":
    unittest.main()
