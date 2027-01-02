"""Tests for .github/check-version.py, which CI runs on this repo."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "check-version.py"))
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")


@unittest.skipUnless(os.path.isfile(SCRIPT), "only in the repo of the plugin")
class CheckVersionTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.git("init", "-q", "-b", "main")
        self.commit("1.9.0", "code")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                        "-c", "core.hooksPath=/dev/null", *args],
                       cwd=self.tmp.name, env=dict(os.environ, GIT_CONFIG_GLOBAL=GITCONFIG), check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def commit(self, version, code=None, **files):
        """Commits plugin.json with the version, and the code and docs (path with __ for /) that are given."""
        texts = {"phiwer/.claude-plugin/plugin.json": json.dumps({"version": version})}
        if code is not None:
            texts["phiwer/code.py"] = code
        texts.update({name.replace("__", "/") + ".md": text for name, text in files.items()})
        for path, text in texts.items():
            path = os.path.join(self.tmp.name, path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")

    def branch(self, old, new, code="new code", **files):
        self.commit(old)
        self.git("checkout", "-q", "-b", "ticket")
        self.commit(new, code, **files)

    def check(self, *args):
        result = subprocess.run([sys.executable, SCRIPT, *args, "main"], cwd=self.tmp.name,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode("utf-8")

    def test_one_step_is_fine(self):
        for new in ("1.9.1", "1.10.0", "2.0.0", "1.10.0-beta.1"):
            with self.subTest(new):
                self.setUp()
                self.branch("1.9.0", new)
                code, out = self.check()
                self.assertEqual(0, code, out)

    def test_no_step_or_more_than_one_fails_and_names_the_choices(self):
        for new in ("1.9.0", "1.8.9", "1.9.2", "1.10.1", "1.11.0", "3.0.0", "1.9.0-rc.1"):
            with self.subTest(new):
                self.setUp()
                self.branch("1.9.0", new)
                code, out = self.check()
                self.assertEqual(1, code, out)
                self.assertIn("1.9.1, 1.10.0 or 2.0.0", out)

    def test_a_push_of_more_than_one_merge_may_take_more_steps(self):
        self.branch("1.9.0", "1.11.0")
        self.assertEqual(0, self.check("--any-step")[0])
        self.setUp()
        self.branch("1.9.0", "1.9.0")
        self.assertEqual(1, self.check("--any-step")[0])

    def test_a_suffix_is_ordered(self):
        for old, new, want in (("1.10.0-beta.2", "1.10.0-beta.10", 0), ("1.10.0-beta.1", "1.10.0", 0),
                               ("1.10.0-beta.1", "1.10.0-beta.1", 1), ("1.10.0-beta.10", "1.10.0-beta.9", 1),
                               ("1.10.0-1", "1.10.0-alpha", 0), ("1.10.0", "1.10.0+build", 1)):
            with self.subTest(old=old, new=new):
                self.setUp()
                self.branch(old, new)
                code, out = self.check()
                self.assertEqual(want, code, out)

    def test_a_version_that_is_none_cannot_be_judged(self):
        self.branch("1.9.0", "next")
        self.assertEqual(2, self.check()[0])

    def test_nothing_of_the_plugin_changed(self):
        self.branch("1.9.0", "1.9.0", code=None, README="text")
        self.assertEqual(0, self.check()[0])

    def test_the_second_of_two_branches_with_one_version_fails_once_merged(self):
        self.branch("1.9.0", "1.10.0")
        self.assertEqual(0, self.check()[0])
        self.git("checkout", "-q", "main")
        self.commit("1.10.0", docs__other="merged first")
        self.git("checkout", "-q", "ticket")
        self.git("merge", "-q", "main", "-m", "merge")  # what a pull request run checks out
        code, out = self.check()
        self.assertEqual(1, code, out)
        self.assertIn("1.10.1, 1.11.0 or 2.0.0", out)

    def test_an_open_spec_names_no_version_to_come(self):
        for text in ("Release as 1.10.0.", "set `1.9.1`", "v2.0.0"):
            with self.subTest(text):
                self.setUp()
                self.branch("1.9.0", "1.9.0", code=None, docs__specs__cw__cw_1="# Title\n\n" + text)
                code, out = self.check()
                self.assertEqual(1, code, out)
                self.assertIn("docs/specs/cw/cw_1.md:3", out)

    def test_other_versions_in_specs_are_fine(self):
        self.branch("1.9.0", "1.9.0", code=None,
                    docs__specs__cw__cw_1="since 1.9.0 and 1.2.3, Claude Code 2.1.295, 1.10.0.1, Python 3.10",
                    docs__specs__archive__cw__cw_2="released as 1.10.0")
        code, out = self.check()
        self.assertEqual(0, code, out)


if __name__ == "__main__":
    unittest.main()
