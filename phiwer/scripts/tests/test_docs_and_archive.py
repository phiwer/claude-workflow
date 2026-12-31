"""Tests for archive-spec.py and check-docs.py in a throwaway repo."""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SPEC = """---
ticket: TRA-1
status: {status}
---
# One

[code](../../../src/a.java) and [other](tra-2-two.md#plan) and [site](https://e.com/docs/specs/tra/tra-1-one.md)
![image](tra-1-assets/x.png) and `[text](file)`

## As-built
{built}
## Retrospective
Fine.
"""


class RepoCase(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")

    def write(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, name):
        with open(os.path.join(self.repo, name), encoding="utf-8") as handle:
            return handle.read()

    def exists(self, name):
        return os.path.exists(os.path.join(self.repo, name))

    def git(self, *args):
        return subprocess.run(("git",) + args, cwd=self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE).stdout.decode()

    def script(self, name, *args):
        result = subprocess.run([sys.executable, os.path.join(SCRIPTS, name)] + list(args), cwd=self.repo,
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode()


class ArchiveTests(RepoCase):

    OLD, NEW = "docs/specs/tra/tra-1-one.md", "docs/specs/archive/tra/tra-1-one.md"

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.write(self.OLD, SPEC.format(status="built", built="As planned.\n"))
        self.write("docs/specs/tra/tra-1-assets/x.png", "x")
        self.write("docs/specs/tra/tra-2-two.md", "---\nticket: TRA-2\nstatus: approved\n---\n"
                   "Earlier: `docs/specs/tra/tra-1-one.md`, [it](tra-1-one.md), [ref]\n\n[ref]: ./tra-1-one.md#plan\n")
        self.write("AGENTS.md", "[spec](docs/specs/tra/tra-1-one.md) [no](docs/specs/tra/tra-1-one.mdx)\n")
        self.write("src/a.java", "")
        self.git("add", "-A")
        self.git("commit", "-qm", "c")

    def test_moves_and_keeps_links(self):
        code, out = self.script("archive-spec.py", self.OLD)
        self.assertEqual(code, 0, out)
        self.assertFalse(self.exists(self.OLD))
        self.assertTrue(self.exists("docs/specs/archive/tra/tra-1-assets/x.png"))
        text = self.read(self.NEW)
        self.assertIn("[code](../../../../src/a.java)", text)
        self.assertIn("[other](../../tra/tra-2-two.md#plan)", text)
        self.assertIn("https://e.com/docs/specs/tra/tra-1-one.md", text)
        self.assertIn("![image](tra-1-assets/x.png) and `[text](file)`", text)
        self.assertIn("`docs/specs/archive/tra/tra-1-one.md`, [it](../archive/tra/tra-1-one.md)",
                      self.read("docs/specs/tra/tra-2-two.md"))
        self.assertIn("[ref]: ../archive/tra/tra-1-one.md#plan", self.read("docs/specs/tra/tra-2-two.md"))
        self.assertEqual(self.read("AGENTS.md"),
                         "[spec](docs/specs/archive/tra/tra-1-one.md) [no](docs/specs/tra/tra-1-one.mdx)\n")
        self.assertIn("links updated: AGENTS.md", out)
        self.assertEqual(self.script("archive-spec.py", self.NEW), (0, "archive: nothing to move\n"))

    def test_restore_undoes_it(self):
        self.script("archive-spec.py", self.OLD)
        self.assertEqual(self.script("archive-spec.py", self.NEW, "--restore")[0], 0)
        self.git("add", "-A")
        self.assertEqual(self.git("diff", "--cached", "--", self.OLD, "AGENTS.md"), "")

    def test_refuses_an_unfinished_spec(self):
        for status, built, reason in (("approved", "x\n", "status is approved"), ("built", "", "As-built not")):
            self.write(self.OLD, SPEC.format(status=status, built=built))
            code, out = self.script("archive-spec.py", self.OLD)
            self.assertEqual(code, 2)
            self.assertIn(reason, out)
            self.assertTrue(self.exists(self.OLD))

    def test_all(self):
        code, out = self.script("archive-spec.py", "--all")
        self.assertEqual((code, out.count("moved:")), (0, 2))
        self.assertTrue(self.exists("docs/specs/tra/tra-2-two.md"))

    def test_untracked_spec(self):
        self.write("docs/specs/tra/tra-3-x.md", SPEC.format(status="built", built="x\n").replace("TRA-1", "TRA-3"))
        self.assertEqual(self.script("archive-spec.py", "docs/specs/tra/tra-3-x.md")[0], 0)
        self.assertIn("../../../../src/a.java", self.read("docs/specs/archive/tra/tra-3-x.md"))


class CheckDocsTests(RepoCase):

    def setUp(self):
        super().setUp()
        self.write("AGENTS.md", "See [adr](docs/adr/) and `docs/adr/1.md`.\n```\n[x](gone.md)\n```\n")
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("docs/adr/1.md", "# A\n\n- **Status:** Accepted\n- **Rule:** Do it.\n")
        self.write("docs/adr/2.md", "# B\n\n- **Status:** Superseded by ADR-1\n")
        self.write("docs/specs/tra/a.md", "---\nticket: TRA-1\nstatus: approved\n---\n")
        self.write("docs/specs/archive/tra/b.md", "---\nticket: TRA-2\nstatus: built\n---\n")

    def check(self, *extra):
        return self.script("check-docs.py", "--adr-dir", "docs/adr", "--spec-dir", "docs/specs", *extra)

    def test_good(self):
        self.assertEqual(self.check("--require-rule"), (0, "docs: OK\n"))

    def test_problems(self):
        cases = [
            ("CLAUDE.md", "Rules.\n", "CLAUDE.md does not import AGENTS.md"),
            ("AGENTS.md", "x\n" * 201, "AGENTS.md: 201 lines, at most 200"),
            ("AGENTS.md", "[a](docs/no.md)\n", "AGENTS.md: docs/no.md does not exist"),
            ("docs/adr/1.md", "# A\n", "docs/adr/1.md: status is 'missing'"),
            ("docs/adr/1.md", "# A\n- **Status:** Proposed | Accepted\n", "status is 'Proposed | Accepted'"),
            ("docs/specs/tra/a.md", "---\nticket: T-1\nstatus: built\n---\n", "is built but not archived"),
            ("docs/specs/archive/tra/b.md", "---\nticket: T-1\nstatus: draft\n---\n", "is in the archive but draft"),
        ]
        for name, text, expected in cases:
            before = self.read(name)
            self.write(name, text)
            code, out = self.check()
            self.assertEqual(code, 1, expected)
            self.assertIn(expected, out)
            self.write(name, before)

    def test_missing_rule_warns(self):
        self.write("docs/adr/1.md", "# A\n- **Status:** Accepted\n- **Rule:** <what>\n")
        code, out = self.check()
        self.assertEqual(code, 0)
        self.assertIn("warning: docs/adr/1.md: no '**Rule:**' line", out)
        self.assertEqual(self.check("--require-rule")[0], 1)

    def test_only_claude_md(self):
        os.remove(os.path.join(self.repo, "AGENTS.md"))
        self.write("CLAUDE.md", "Rules.\n")
        self.assertEqual(self.check()[0], 0)


if __name__ == "__main__":
    unittest.main()
