"""Tests for commands.py: the commands that messages print work in the folder where the command was started.
The ways on and the clean-up after a close are printed with real git repos in the temporary folder. Run with:
python3 -m unittest discover -s factory/tests
"""
import os
import re
import shlex
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import close_session, commands, progress  # noqa: E402
from factory.common import git  # noqa: E402
from test_ticket import HomeCase, TicketCase  # noqa: E402

SPEC = {"id": "DEMO-1", "version": 1, "sha256": "0" * 64, "chunks": [{"number": 1, "title": "Add a"}]}


def git_commands(text):
    """Every git command in the text that a person would paste: a line, or a part between &&, that starts
    with git."""
    found = []
    for line in text.splitlines():
        for part in line.strip().split(" && "):
            if part.startswith("git "):
                found.append(part)
    return found


class FunctionsTest(unittest.TestCase):
    def setUp(self):
        self.one, self.other = (os.path.realpath(os.path.join(HERE, name)) for name in (".", ".."))

    def test_without_a_place_nothing_is_elsewhere(self):
        self.assertFalse(commands.elsewhere(self.one))
        self.assertEqual(commands.git(self.one, ["git", "status"]), ["git", "status"])
        self.assertEqual(commands.factory("build", "OPS-15"), "factory build OPS-15")

    def test_a_place_and_another_folder(self):
        with commands.started_in(self.one):
            self.assertFalse(commands.elsewhere(self.one))
            self.assertFalse(commands.elsewhere(os.path.join(self.one, ".")))
            self.assertTrue(commands.elsewhere(self.other))
            self.assertEqual(commands.git(self.one, ["git", "commit", "-m", "x"]), ["git", "commit", "-m", "x"])
            self.assertEqual(commands.git(self.other, ["git", "commit", "-m", "x"]),
                             ["git", "-C", self.other, "commit", "-m", "x"])
        self.assertFalse(commands.elsewhere(self.other))

    def test_the_place_before_is_restored(self):
        with commands.started_in(self.one):
            with commands.started_in(self.one, "five-forks"):
                self.assertEqual(commands.factory("build", "OPS-15"), "factory build --repo five-forks OPS-15")
            self.assertEqual(commands.factory("build", "OPS-15"), "factory build OPS-15")
            self.assertTrue(commands.elsewhere(self.other))
        with self.assertRaises(KeyError), commands.started_in(self.other, "x"):
            raise KeyError("left by an error")
        self.assertEqual(commands.factory("build", "OPS-15"), "factory build OPS-15")
        self.assertFalse(commands.elsewhere(self.one))

    def test_the_repo_and_the_options(self):
        self.assertEqual(commands.factory("check", "DEMO-1", "--details", repo="alpha"),
                         "factory check --repo alpha --details DEMO-1")
        with commands.started_in(self.one, "beta"):
            self.assertEqual(commands.factory("check", "DEMO-1", repo="alpha"), "factory check --repo alpha DEMO-1")
        self.assertEqual(commands.factory("design", "OPS-15", "a b", repo="my repo"),
                         "factory design --repo 'my repo' 'a b' OPS-15")

    def test_the_record_command(self):
        plain = progress.record_command(SPEC, 1)
        self.assertTrue(plain.startswith("git commit --allow-empty -m 'DEMO-1 Add a' -m "), plain)
        self.assertEqual(progress.record_command(SPEC, 1, self.one), plain)
        with commands.started_in(self.one):
            self.assertEqual(progress.record_command(SPEC, 1, self.one), plain)
            self.assertEqual(progress.record_command(SPEC, 1, self.other),
                             f"git -C {shlex.quote(self.other)} {plain[len('git '):]}")


class WaysOnTest(HomeCase):
    """A build that parked chunk 1 in the home, a worktree; status runs in the main checkout or the home."""
    def setUp(self):
        super().setUp()
        self.park()
        self.home = os.path.realpath(self.home)

    def test_from_the_main_checkout(self):
        git(self.home, "add", "a.txt")      # so that the index has to be emptied first
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn(f"\nThe files are in {self.home}.\nWays on.", self.output)
        self.assertNotIn("\nIn ", self.output)
        found = git_commands(self.output)
        self.assertGreaterEqual(len(found), 4, self.output)     # reset and stash, in 1. and in 3.
        prefix = f"git -C {shlex.quote(self.home)} "
        for command in found:
            self.assertTrue(command.startswith(prefix), command)
        self.assertIn(f"{prefix}reset -q", found)

    def test_the_stash_from_the_main_checkout_empties_the_home(self):
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        put_away = next(line.strip() for line in self.output.splitlines() if " stash push " in line)
        before = git(self.root, "status", "--porcelain").stdout
        for part in put_away.split(" && "):
            if part.startswith("git "):
                subprocess.run(shlex.split(part), cwd=self.root, check=True, capture_output=True)
        self.assertEqual(git(self.home, "status", "--porcelain").stdout, "")
        self.assertIn("DEMO-1 v1, unfinished", git(self.home, "stash", "list").stdout)
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, before)

    def test_in_the_home(self):
        self.assertEqual(self.run_in(self.home, "status", "DEMO-1"), 0, self.output)
        self.assertIn("\nWays on.", self.output)
        self.assertNotIn(" -C ", self.output)
        self.assertNotIn("The files are in", self.output)
        self.assertIn("\n     git stash push -u -m 'DEMO-1 v1, unfinished' -- a.txt && factory build DEMO-1\n",
                      self.output)


class CleanupTest(TicketCase):
    def after_merge(self, here):
        with commands.started_in(here):
            return close_session.after_merge(self.home, {"id": "DEMO-1", "version": 1})

    def test_a_worktree_from_the_home(self):
        self.assertEqual(self.start(), 0, self.err)
        self.home = os.path.realpath(self.home)
        self.assertEqual(self.after_merge(self.home), f"""\
DEMO-1 version 1 is closed on demo-1, ready to merge. A commit made after this needs another
factory close DEMO-1 before the merge.

After the merge:
  git -C {shlex.quote(self.root)} worktree remove {shlex.quote(self.home)}
  git -C {shlex.quote(self.root)} branch -d demo-1""")

    def test_a_worktree_from_the_main_checkout(self):
        self.assertEqual(self.start(), 0, self.err)
        self.home = os.path.realpath(self.home)
        self.assertEqual(self.after_merge(self.root), f"""\
DEMO-1 version 1 is closed on demo-1, ready to merge. A commit made after this needs another
factory close DEMO-1 before the merge.

After the merge, in {self.root}:
  git worktree remove {shlex.quote(self.home)}
  git branch -d demo-1""")

    def test_the_main_checkout_from_elsewhere(self):
        git(self.root, "switch", "-q", "-c", "demo-1")
        self.home = self.root
        text = self.after_merge(self.tmp)
        self.assertIn(f"\nAfter the merge:\n  git -C {shlex.quote(self.root)} switch main\n"
                      f"  git -C {shlex.quote(self.root)} branch -d demo-1", text)
        git(self.root, "branch", "-m", "main", "trunk")
        text = self.after_merge(self.tmp)
        self.assertIn(f"\nAfter the merge:\n  (first switch {self.root} to the branch that the ticket was merged "
                      f"into)\n  git -C {shlex.quote(self.root)} branch -d demo-1", text)
        self.assertNotRegex(text, re.compile(r"^  git (?!-C )", re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
