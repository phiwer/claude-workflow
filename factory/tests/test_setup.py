"""Tests for the setup of a ticket's worktree: `factory start` and `factory design` run the config's
`setup` command in a home that is a worktree. Run with:
python3 -m unittest discover -s factory/tests
"""
import json
import os
import stat
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory.common import git, lock_path, read_json  # noqa: E402
from test_design import DesignCase  # noqa: E402
from test_ticket import TicketCase, norm  # noqa: E402

POSIX = os.name == "posix"
COUNT = "echo run >> runs.txt"


class SetupCase(TicketCase):
    def set_setup(self, command, path=None, commit=True):
        """Sets `setup` in the config of the main checkout, or of the checkout at `path`, and commits it."""
        path = path or self.root
        config = read_json(os.path.join(path, ".factory/config.json"))
        config["setup"] = command
        self.write_in(path, ".factory/config.json", json.dumps(config))
        if commit:
            git(path, "add", "-A")
            git(path, "commit", "-q", "-m", "setup")

    def runs(self, path=None):
        """How often the setup ran in the checkout at `path`, the worktree by default."""
        full = os.path.join(path or self.home, "runs.txt")
        if not os.path.exists(full):
            return 0
        with open(full, encoding="utf-8") as handle:
            return len(handle.read().split())

    def script(self, body, path=None, commit=True):
        """An executable script/setup with `body` in the checkout at `path`, the main checkout by default."""
        path = path or self.root
        self.write_in(path, "script/setup", "#!/bin/sh\n" + body)
        full = os.path.join(path, "script/setup")
        os.chmod(full, os.stat(full).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        if commit:
            git(path, "add", "-A")
            git(path, "commit", "-q", "-m", "script")


class StartTest(SetupCase):
    def test_runs_in_a_new_worktree(self):
        self.set_setup(COUNT)
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(self.home))
        self.assertEqual(self.runs(), 1)
        self.assertEqual(self.runs(self.root), 0)
        self.assertIn(f"Setting up {norm(self.home)}: {COUNT}", self.err)
        self.assertRegex(self.err, r"Setup done, \d+s")

    def test_runs_again_from_the_repo_and_from_the_worktree(self):
        self.set_setup(COUNT)
        self.assertEqual(self.start(), 0, self.err)
        for count, cwd in enumerate((self.root, self.home), start=2):
            with self.subTest(cwd):
                self.assertEqual(self.start(cwd), 0, self.err)
                self.assertIn("already started", self.err)
                self.assertEqual(self.runs(), count)
        self.assertEqual(self.runs(self.root), 0)

    def test_runs_in_a_worktree_made_before_the_key(self):
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.runs(), 0)
        self.assertNotIn("Setting up", self.err)
        self.set_setup(COUNT, path=self.home)
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.runs(), 1)

    def test_output_goes_to_standard_error(self):
        self.set_setup("echo to-the-out; echo to-the-err >&2")
        env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(HERE)))
        done = subprocess.run([sys.executable, "-m", "factory", "start", "DEMO-1"], cwd=self.root, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(norm(done.stdout.rstrip("\n")), norm(self.home))
        self.assertEqual(done.stdout.count("\n"), 1, done.stdout)
        self.assertIn("to-the-out", done.stderr)
        self.assertIn("to-the-err", done.stderr)

    def test_standard_input_is_empty(self):
        self.set_setup("cat > input.txt")
        self.assertEqual(self.start(), 0, self.err)
        with open(os.path.join(self.home, "input.txt"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "")

    @unittest.skipUnless(POSIX, "an executable script")
    def test_a_failure_stops_and_a_fix_in_the_worktree_is_used(self):
        self.script("exit 3\n")
        self.set_setup("script/setup")
        self.assertEqual(self.start(), 2)
        self.assertEqual(self.out, "")
        for text in ("exit code 3", "script/setup", norm(self.home), "factory start DEMO-1"):
            self.assertIn(text, self.err)
        self.assertNotIn("Setup done", self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())
        self.script("echo fixed > fixed.txt\n", path=self.home, commit=False)
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(self.home))
        self.assertTrue(os.path.exists(os.path.join(self.home, "fixed.txt")))

    def test_a_missing_script_is_a_failure(self):
        self.set_setup("script/missing")
        self.assertEqual(self.start(), 2)
        self.assertEqual(self.out, "")
        self.assertIn("exit code 127", self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())

    def test_never_in_the_main_checkout(self):
        self.set_setup(COUNT)
        self.assertEqual(self.start(options=("--no-worktree",)), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(self.root))
        self.assertEqual(self.start(), 0, self.err)
        self.assertIn("already started", self.err)
        self.assertEqual(self.runs(self.root), 0)
        self.assertNotIn("Setting up", self.err)
        self.write(".factory/config.json", json.dumps({"version": 1, "setup": ""}))
        self.assertEqual(self.start(), 0, self.err)       # not read in an existing main checkout
        git(self.root, "checkout", "-q", "--", ".factory/config.json")
        second = os.path.join(self.tmp, "repo.worktrees", "demo-2")
        self.assertEqual(self.start(spec_id="DEMO-2"), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(second))
        self.assertEqual(self.runs(second), 1)
        self.assertEqual(self.runs(self.root), 0)

    def test_skipped_while_a_build_runs(self):
        self.set_setup(COUNT)
        self.assertEqual(self.start(), 0, self.err)
        lock = lock_path(self.home)
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        with open(lock, "w", encoding="utf-8") as handle:
            handle.write("{}")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(self.home))
        self.assertEqual(self.runs(), 1)
        self.assertIn(lock, self.err)
        self.assertIn("the setup was not run", self.err)
        self.assertNotIn("Setting up", self.err)

    def test_an_invalid_setup_is_refused_before_a_worktree(self):
        for value in ("", "   ", 5, ["script/setup"]):
            with self.subTest(value):
                self.set_setup(value)
                self.assertEqual(self.start(), 2)
                self.assertIn("setup", self.err)
                self.assertEqual(self.out, "")
                self.assertFalse(os.path.lexists(self.home))
                self.assertEqual(len(self.worktrees()), 1)

    def test_an_invalid_config_in_an_existing_worktree_is_refused(self):
        self.assertEqual(self.start(), 0, self.err)
        self.set_setup(" ", path=self.home, commit=False)
        self.assertEqual(self.start(), 2)
        self.assertIn("setup", self.err)
        self.assertEqual(self.out, "")


class DesignTest(SetupCase, DesignCase):
    def test_runs_before_the_session(self):
        self.set_setup("echo made > made.txt")
        env = {"FAKE_SESSION_SEE": json.dumps(["made.txt"])}
        self.assertEqual(self.design("DEMO-1", env=env), 0, self.err)
        found = self.session()
        self.assertEqual(norm(found["cwd"]), norm(self.home))
        self.assertEqual(found["seen"], {"made.txt": True})
        self.assertIn("Setting up", self.err)

    def test_a_failure_stops_before_the_session(self):
        self.set_setup("exit 3")
        self.assertEqual(self.design("DEMO-1"), 2)
        self.assertIsNone(self.session())
        self.assertIn("exit code 3", self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())


if __name__ == "__main__":
    unittest.main()
