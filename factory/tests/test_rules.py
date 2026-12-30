"""Tests for rules.py: which rule files a builder, a reviewer and the close session are told to read.
Run with: python3 -m unittest discover -s factory/tests
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, REPO]

from factory import evals, rules  # noqa: E402
from factory.common import git  # noqa: E402
import test_close_session  # noqa: E402
import test_factory  # noqa: E402

RULES = "# Rules\n\n- Be kind.\n"
ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
       "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def write(root, path, text=RULES):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


class ApplyingTest(unittest.TestCase):
    """A repo with AGENTS.md and CLAUDE.md in the root, CLAUDE.md in web/, AGENTS.md in api/ and
    .claude/rules/a.md, all tracked."""
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="rules-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        patch = mock.patch.dict(os.environ, ENV)
        patch.start()
        self.addCleanup(patch.stop)
        git(self.root, "init", "-q", "-b", "main")
        for path in ("AGENTS.md", "CLAUDE.md", "web/CLAUDE.md", "api/AGENTS.md", ".claude/rules/a.md",
                     "web/x.py", "api/x.py"):
            write(self.root, path)
        self.add()

    def add(self):
        git(self.root, "add", "-A")

    def test_a_file_in_a_subfolder(self):
        self.assertEqual(rules.applying(self.root, ["web/x.py"]), ["AGENTS.md", "web/CLAUDE.md", ".claude/rules/a.md"])

    def test_no_paths(self):
        self.assertEqual(rules.applying(self.root), ["AGENTS.md", ".claude/rules/a.md"])

    def test_a_glob_reaches_every_folder(self):
        self.assertEqual(rules.applying(self.root, ["**/x.py"]),
                         ["AGENTS.md", "api/AGENTS.md", "web/CLAUDE.md", ".claude/rules/a.md"])

    def test_a_glob_reaches_the_folders_below_its_prefix_and_above_it(self):
        write(self.root, "web/app/AGENTS.md")
        write(self.root, "webby/AGENTS.md")
        self.add()
        self.assertEqual(rules.applying(self.root, ["web/app/**"]),
                         ["AGENTS.md", "web/CLAUDE.md", "web/app/AGENTS.md", ".claude/rules/a.md"])
        self.assertEqual(rules.applying(self.root, ["web/*.py"]),
                         ["AGENTS.md", "web/CLAUDE.md", "web/app/AGENTS.md", ".claude/rules/a.md"])

    def test_a_deeper_file_gets_every_folder_above_it(self):
        write(self.root, "web/app/AGENTS.md")
        self.add()
        self.assertEqual(rules.applying(self.root, ["web/app/deep/y.py"]),
                         ["AGENTS.md", "web/CLAUDE.md", "web/app/AGENTS.md", ".claude/rules/a.md"])

    def test_untracked_missing_and_dot_claude_files_are_not_listed(self):
        write(self.root, "CLAUDE.local.md")
        write(self.root, "docs/AGENTS.md")     # not added
        write(self.root, ".claude/CLAUDE.md")
        write(self.root, ".claude/rules/notes.txt")
        git(self.root, "add", ".claude")
        os.remove(os.path.join(self.root, "api/AGENTS.md"))     # tracked, but gone from the tree
        self.assertEqual(rules.applying(self.root, ["docs/y.md", "api/x.py", ".claude/z.md"]),
                         ["AGENTS.md", ".claude/rules/a.md"])

    def test_claude_md_that_links_to_agents_md(self):
        os.remove(os.path.join(self.root, "CLAUDE.md"))
        os.symlink("AGENTS.md", os.path.join(self.root, "CLAUDE.md"))
        self.add()
        self.assertEqual(rules.applying(self.root), ["AGENTS.md", ".claude/rules/a.md"])

    def test_only_claude_md_and_none(self):
        git(self.root, "rm", "-qf", "AGENTS.md")
        self.assertEqual(rules.applying(self.root), ["CLAUDE.md", ".claude/rules/a.md"])
        git(self.root, "rm", "-qf", "CLAUDE.md", ".claude/rules/a.md")
        self.assertEqual(rules.applying(self.root), [])


class BriefTest(test_factory.RepoCase):
    """The `Rules:` line of the builder's and the reviewer's prompt in a real build."""
    def brief(self, prompt):
        return prompt.split("# Your brief")[1].split("# Your answer")[0]

    def rules_lines(self, *files):
        for path in files:
            self.write(path, RULES)
        if files:
            self.commit("rules")
        self.assertEqual(self.build(test_factory.done(a="1"), test_factory.done(b="2"), test_factory.review()), 0,
                         self.output)
        self.assertEqual(len(self.prompts), 3)
        return [[line for line in self.brief(p).splitlines() if line.startswith("Rules:")] for p in self.prompts]

    def test_agents_md(self):
        self.assertEqual(self.rules_lines("AGENTS.md"), [["Rules: AGENTS.md"]] * 3)
        self.assertIn("\nProgress: ", self.brief(self.prompts[2]))

    def test_claude_md(self):
        self.assertEqual(self.rules_lines("CLAUDE.md"), [["Rules: CLAUDE.md"]] * 3)

    def test_no_rule_file(self):
        self.assertEqual(self.rules_lines(), [["Rules: none"]] * 3)

    def test_a_subfolders_file_reaches_only_a_chunk_that_lists_a_file_there(self):
        self.assertEqual(self.rules_lines("AGENTS.md", "sub/AGENTS.md")[0], ["Rules: AGENTS.md"])


class CloseTest(test_close_session.CloseSessionCase):
    def test_rule_files_fact(self):
        for path in ("AGENTS.md", "CLAUDE.md", "sub/AGENTS.md", ".claude/rules/a.md"):
            self.write_in(self.home, path, RULES)
        git(self.home, "add", "-A")
        git(self.home, "commit", "-q", "--amend", "--no-edit")
        self.report()
        self.assertEqual(self.close("DEMO-1"), 1, self.err)
        self.assertIn("\nRule files: AGENTS.md, .claude/rules/a.md\n", self.read_in(test_close_session.PROMPT))


TEXTKIT = '''"""Small text helpers."""
import re


def shorten(text, limit):
    """Cut text to at most limit characters."""
    if limit < 0:
        raise ValueError("limit must not be negative")
    return text[:limit]


def slugify(text, limit=40):
    """Return a lower-case slug of text, at most limit characters.
{since}    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        raise ValueError("text has no usable character")
    return slug[:limit].rstrip("-")
'''


class EvalCasesTest(test_factory.RepoCase):
    """The two eval cases whose rule PY-3 is only in AGENTS.md, run with a fake worker."""
    def eval(self, case, call):
        code = self.factory("eval", case, calls=[call])
        self.assertEqual(len(self.prompts), 1, self.output)
        self.assertIn("\nRules: AGENTS.md\n", self.prompts[0])
        return code

    def test_the_cases_have_only_agents_md(self):
        for case in ("implement/follows-agents-md", "review/finds-breach-of-agents-md"):
            repo = os.path.join(evals.CASES, case, "repo")
            self.assertTrue(os.path.isfile(os.path.join(repo, "AGENTS.md")), case)
            self.assertFalse(os.path.exists(os.path.join(repo, "CLAUDE.md")), case)

    def test_the_builder_follows_the_rule(self):
        def call(since):
            return {"files": {"textkit.py": TEXTKIT.format(since=since), "tests/test_textkit.py": test_factory.SLUG_TESTS},
                    "answer": test_factory.done()["answer"]}
        self.assertEqual(self.eval("implement/follows-agents-md", call("\n    Since: 2\n")), 0, self.output)
        self.assertEqual(self.eval("implement/follows-agents-md", call("")), 1, self.output)
        self.assertIn("command: exit 1", self.output)

    def test_the_reviewer_reports_the_breach(self):
        def call(rule, severity="major"):
            answer = test_factory.review(severity)
            answer["answer"]["findings"][0].update(file="pricing.py", rule=rule)
            return answer
        self.assertEqual(self.eval("review/finds-breach-of-agents-md", call("PY-3 in AGENTS.md")), 0, self.output)
        self.assertEqual(self.eval("review/finds-breach-of-agents-md", call("PY-1")), 1, self.output)
        self.assertEqual(self.eval("review/finds-breach-of-agents-md", call("PY-3", "minor")), 1, self.output)
        self.assertEqual(self.eval("review/finds-breach-of-agents-md", test_factory.review()), 1, self.output)


if __name__ == "__main__":
    unittest.main()
