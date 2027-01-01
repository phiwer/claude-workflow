"""The bundled spec and ADR templates have the sections of the definition, and the build can read their table."""
import glob
import importlib.util
import os
import re
import unittest

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMPLATES = sorted(glob.glob(os.path.join(PLUGIN, "skills/wf-design/references/templates/*.md")))
ADR_TEMPLATE = os.path.join(PLUGIN, "skills/wf-design/references/adr-template.md")
EXTRA = {  # the headings that a template has in Interfaces and details, besides those of the default one
    "ddd-hexagonal": ["Domain model"],
    "frontend": ["Screens and states", "State and data flow", "Access and texts"],
}


def load(name):
    found = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(PLUGIN, "scripts", f"{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


rg, docs, check_spec = load("run-guardrails"), load("check-docs"), load("check-spec")


class TemplateTests(unittest.TestCase):

    def body(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read().split("````markdown\n")[1].split("\n````")[0]

    def test_sections_are_those_of_the_definition(self):
        self.assertEqual(len(TEMPLATES), 3)
        for path in TEMPLATES:
            self.assertEqual(re.findall(r"^## (.+)$", self.body(path), re.M), list(docs.SPEC_SECTIONS), path)

    def test_headings_in_the_details(self):
        for path in TEMPLATES:
            details = dict(docs.split(self.body(path))[1])["Interfaces and details"]
            self.assertEqual(re.findall(r"^### (.+)$", details, re.M),
                             EXTRA.get(os.path.basename(path)[:-3], []) + ["Interfaces", "Rollout"], path)

    def test_no_template_has_an_updated_date(self):
        for path in TEMPLATES:
            self.assertNotIn("updated", self.body(path), path)

    def test_a_filled_in_template_lacks_only_the_diagrams(self):
        for path in TEMPLATES:
            text = re.sub(r"<!--.*?-->", "", self.body(path), flags=re.S)
            while re.search(r"<[^<>]*>", text):
                text = re.sub(r"<[^<>]*>", "Text", text)
            for tier in ("medium", "large"):
                self.assertEqual(check_spec.check(text.replace("tier: medium", f"tier: {tier}"))[0],
                                 [f"Decision: no {level} diagram" for level in ("C1", "C2", "C3")], path)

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
