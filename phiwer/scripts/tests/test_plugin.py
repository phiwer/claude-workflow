"""The frontmatter of the plugin's skills and agents."""
import glob
import os
import re
import unittest

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKILLS = sorted(glob.glob(os.path.join(PLUGIN, "skills/*/SKILL.md")))
AGENTS = sorted(glob.glob(os.path.join(PLUGIN, "agents/*.md")))


def frontmatter(path):
    """The top-level keys between the first two `---` lines, with their values as text."""
    with open(path, encoding="utf-8") as handle:
        block = re.match(r"---\n(.*?)\n---\n", handle.read(), re.S)
    if not block:
        raise AssertionError(f"no frontmatter: {path}")
    return dict(re.findall(r"^([\w-]+):[ \t]*(.*)$", block.group(1), re.M))


class PluginTests(unittest.TestCase):

    def test_finds_skills_and_agents(self):
        self.assertTrue(SKILLS)
        self.assertTrue(AGENTS)

    def test_no_skill_sets_a_model(self):
        # In a skill it holds for one turn only; the session's model decides.
        for path in SKILLS:
            with self.subTest(path):
                self.assertNotIn("model", frontmatter(path))

    def test_every_agent_sets_a_model(self):
        for path in AGENTS:
            with self.subTest(path):
                self.assertTrue(frontmatter(path).get("model"))

    def test_no_skill_lists_task(self):
        # The tool is called Agent today.
        for path in SKILLS:
            with self.subTest(path):
                tools = re.split(r"[,\s]+", frontmatter(path).get("allowed-tools", ""))
                self.assertNotIn("Task", tools)


if __name__ == "__main__":
    unittest.main()
