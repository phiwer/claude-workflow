"""The bundled spec templates share their predefined sections, and the build can read their table."""
import glob
import importlib.util
import os
import re
import unittest

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEMPLATES = sorted(glob.glob(os.path.join(PLUGIN, "skills/wf-design/references/templates/*.md")))
SHARED = ["Problem", "Context", "Architecture decision", "C4 diagrams", "Plan", "Interfaces", "Rollout",
          "Acceptance criteria", "Boundaries", "Implementation", "Open questions", "Gates", "As-built"]
OWN = {"default": [], "ddd-hexagonal": ["Domain model"],
       "frontend": ["Screens and states", "State and data flow", "Access and texts"]}
_spec = importlib.util.spec_from_file_location(
    "run_guardrails", os.path.join(PLUGIN, "scripts", "run-guardrails.py"))
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)


class TemplateTests(unittest.TestCase):

    def body(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read().split("````markdown\n")[1].split("\n````")[0]

    def test_shared_sections_in_order(self):
        self.assertEqual(len(TEMPLATES), 3)
        for path in TEMPLATES:
            headings = re.findall(r"^## (.+)$", self.body(path), re.M)
            own = OWN[os.path.basename(path)[:-3]]
            self.assertEqual([h for h in headings if h not in own], SHARED, path)
            self.assertEqual([h for h in headings if h in own], own, path)

    def test_c4_levels(self):
        for path in TEMPLATES:
            self.assertEqual(re.findall(r"^### C(\d)", self.body(path), re.M), ["1", "2", "3"], path)

    def test_table_is_readable(self):
        for path in TEMPLATES:
            self.assertEqual(rg.parse_implementation_table(self.body(path)), [(1, ["path/to/file"])])


if __name__ == "__main__":
    unittest.main()
