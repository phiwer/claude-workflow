"""Tests for copies.py: files under .claude/ in a spec, and the builder's copies of them. Run with:
python3 -m unittest discover -s factory/tests
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import approval, copies, progress  # noqa: E402
from factory.common import git  # noqa: E402
from test_factory import DOC, SPEC, RepoCase  # noqa: E402

CHUNK_1 = "- create `a.txt`: need\n"
FOR_THE_BUILDER = "The factory writes these for the builder: .claude/agents/qa.md, .claude/rules/a.md"


def with_line(line):
    """The spec whose chunk 1 also has this file line."""
    return SPEC.replace(CHUNK_1, CHUNK_1 + line + "\n")


class CheckTest(RepoCase):
    def check(self, text):
        self.write(DOC, text)
        return self.factory("check", "DEMO-1")

    def assert_refused(self, line, why):
        self.assertEqual(self.check(with_line(line)), 2, self.output)
        path = line.split("`")[1]
        self.assertIn(f"chunk 1 says {line[2:].split(':')[0]}, but {why}", self.output)
        self.assertIn(f"`{path}`", self.output)

    def test_files_that_a_person_edits(self):
        self.write(".claude/settings.json", "{}\n")
        self.write(".claude/hooks/x.sh", "true\n")
        self.write("web/.claude/settings.json", "{}\n")
        self.write(".Claude/settings.json", "{}\n")
        self.write(".claude/workflow/x.md", "x\n")
        self.commit("files under .claude")
        person = "no build changes that file: take it out of the chunk and edit it yourself"
        for path in (".claude/settings.json", ".claude/hooks/x.sh", "web/.claude/settings.json",
                     ".Claude/settings.json", ".claude/workflow/x.md"):
            with self.subTest(path):
                self.assert_refused(f"- change `{path}`: more", person)
        self.assert_refused("- change `.claude/rules/*.md`: more",
                            "a glob cannot name files under .claude/: list each file")

    def test_symbolic_links(self):
        self.write("rules/a.md", "a\n")
        self.write("other/b.md", "b\n")
        os.makedirs(os.path.join(self.root, ".claude", "rules"))
        try:
            os.symlink(os.path.join("..", "..", "rules", "a.md"), os.path.join(self.root, ".claude", "rules", "a.md"))
            os.symlink(os.path.join("..", "other"), os.path.join(self.root, ".claude", "agents"))
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"no symbolic links here: {exc}")
        self.commit("links")
        link = "that path is or goes through a symbolic link: take it out of the chunk and edit it yourself"
        self.assert_refused("- change `.claude/rules/a.md`: more", link)
        self.assert_refused("- change `.claude/agents/b.md`: more", link)
        # A glob goes before a link.
        self.assert_refused("- change `.claude/agents/*.md`: more", "a glob cannot name files")

    def test_a_new_agent_states_its_tools(self):
        tools = "its text does not state its tools: add, for example, frontmatter `tools: Read, Grep`"
        for path in (".claude/agents/qa.md", "web/.claude/agents/qa.md", ".claude/agents/team/qa.md"):
            with self.subTest(path):
                self.assert_refused(f"- create `{path}`: the test agent", tools)
                self.assert_refused(f"- create `{path}`: the agent, with the frontmatter `model: opus`", tools)
                self.assertEqual(self.check(with_line(
                    f"- create `{path}`: the agent, with the frontmatter `tools: Read, Grep`")), 0, self.output)
        # Rules, skills and changed agents need no tools.
        self.assertEqual(self.check(with_line("- create `.claude/rules/a.md`: a rule")), 0, self.output)
        self.write(".claude/agents/old.md", "---\nname: old\n---\n")
        self.commit("an agent")
        self.assertEqual(self.check(with_line("- change `.claude/agents/old.md`: more")), 0, self.output)

    def test_one_problem_per_file_line(self):
        text = with_line("- change `.claude/settings.json`: more\n- create `.claude/agents/qa.md`: the agent")
        self.write(".claude/settings.json", "{}\n")
        self.commit("settings")
        self.assertEqual(self.check(text), 2)
        problems = copies.problems(self.root, approval.load(self.root, DOC), {})
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("`.claude/settings.json`", problems[0])
        self.assertIn("`.claude/agents/qa.md`", problems[1])

    def test_a_finished_chunk_is_left_out(self):
        self.write(".claude/settings.json", "{}\n")
        self.commit("settings")
        text = with_line("- change `.claude/settings.json`: more")
        self.write(DOC, text)
        self.commit("spec")
        self.assertEqual(self.factory("check", "DEMO-1"), 2)
        git(self.root, "commit", "-q", "--allow-empty", "-m",
            progress.message(approval.load(self.root, DOC), 1, "run", ["fake (none)"]))
        self.assertEqual(self.factory("check", "DEMO-1"), 0, self.output)
        self.assertEqual(copies.problems(self.root, approval.load(self.root, DOC), {1: "x"}), [])

    def test_the_summary_names_the_files_for_the_builder(self):
        text = SPEC.replace(CHUNK_1, CHUNK_1 + "- create `.claude/rules/a.md`: a rule\n").replace(
            "- create `b.txt`: need\n",
            "- create `b.txt`: need\n- create `.claude/agents/qa.md`: the test agent, with the frontmatter "
            "`tools: Read, Grep`\n")
        stated = "  .claude/agents/qa.md gets the frontmatter `tools: Read, Grep`"
        self.assertEqual(self.check(text), 0, self.output)
        lines = self.output.splitlines()
        self.assertIn(FOR_THE_BUILDER, lines)
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) - 1][:len("Protected files")], "Protected files")
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) + 1], stated)
        self.approved(text)
        lines = self.output.splitlines()
        self.assertIn(FOR_THE_BUILDER, lines)
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) + 1], stated)
        # Without the stated line there is no line under it.
        self.assertEqual(self.check(text.replace(", with the frontmatter `tools: Read, Grep`", "").replace(
            "- create `.claude/agents/qa.md`", "- create `.claude/rules/b.md`")), 0, self.output)
        self.assertIn("The factory writes these for the builder: .claude/rules/a.md, .claude/rules/b.md",
                      self.output)
        self.assertNotIn("gets the frontmatter", self.output)

    def test_without_such_files_the_summary_says_nothing_about_them(self):
        self.assertEqual(self.check(SPEC), 0, self.output)
        self.assertNotIn("for the builder", self.output)
        self.approved(SPEC)
        self.assertNotIn("for the builder", self.output)

    def test_stated(self):
        self.assertEqual(copies.stated("the agent, with the frontmatter `tools: Read, Grep`, `permissionMode: plan`"),
                         {"tools": "tools: Read, Grep", "permissionMode": "permissionMode: plan"})
        self.assertEqual(copies.stated("the frontmatter `paths`, and the rule `a: b`"), {})
        self.assertEqual(copies.stated("with the frontmatter `model: opus` and `tools: Bash`"), {"model": "model: opus"})
        self.assertEqual(copies.stated("no frontmatter"), {})


if __name__ == "__main__":
    unittest.main()
