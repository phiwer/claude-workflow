"""Tests for the two modes of `factory start` and `factory design`: the checkout they run in is switched
to the ticket's branch, or a worktree is created on it. Real git commands in a temporary folder. Run with:
python3 -m unittest discover -s factory/tests
"""
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

import test_design  # noqa: E402     the module, so that its classes do not run here a second time
from factory.common import git, read_json  # noqa: E402
from test_factory import DOC, SPEC, done, review  # noqa: E402
from test_ticket import norm  # noqa: E402

WAYS_OUT = ("Commit them", "move them away", ".gitignore", ".git/info/exclude")


class CheckoutCase(test_design.DesignCase):
    """TicketCase, with the design command of DesignCase, and without "worktrees" in the config."""
    def setUp(self):
        super().setUp()
        self.key(None)

    def key(self, value, commit=True):
        """Sets "worktrees" in the config; None takes it out."""
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        config.pop("worktrees", None)
        if value is not None:
            config["worktrees"] = value
        self.write(".factory/config.json", json.dumps(config))
        if commit and self.status():
            self.commit("worktrees")

    def branch(self, path=None):
        return git(path or self.root, "symbolic-ref", "-q", "HEAD", check=False).stdout.strip()

    def commit_of(self, ref, path=None):
        return git(path or self.root, "rev-parse", f"{ref}^{{commit}}").stdout.strip()

    def short(self, ref):
        return git(self.root, "rev-parse", "--short", f"{ref}^{{commit}}").stdout.strip()

    def everything(self, path=None):
        """Branch, HEAD, index and files of a checkout, ignored ones included."""
        path = path or self.root
        return self.state(path) + [git(path, "diff", "--cached").stdout, git(path, "diff").stdout]


class StartTest(CheckoutCase):
    def test_a_new_branch_in_the_checkout(self):
        commit = self.commit_of("main")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.out, self.out.strip() + "\n")
        self.assertSamePath(self.out.strip(), self.root)
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertEqual(self.commit_of("HEAD"), commit)
        self.assertEqual(self.worktrees(), [(norm(self.root), "demo-1")])
        self.assertIn(f"Switched {self.root} from main to a new branch demo-1 at {self.short('main')}", self.err)
        self.assertEqual(git(self.root, "config", "--get", "branch.demo-1.merge", check=False).stdout, "")
        self.assertFalse(os.path.lexists(os.path.join(self.tmp, "repo.worktrees")))

    def test_the_highest_version_branch(self):
        for name in ("demo-1", "demo-1-v2"):
            git(self.root, "branch", name)
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.branch(), "refs/heads/demo-1-v2")
        self.assertIn("from main to the existing branch demo-1-v2", self.err)

    def test_a_branch_only_at_origin(self):
        bare = os.path.join(self.tmp, "origin.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        git(self.root, "remote", "add", "origin", bare)
        git(self.root, "push", "-q", "origin", "main:demo-1")
        git(self.root, "fetch", "-q", "origin")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertEqual(git(self.root, "config", "branch.demo-1.merge").stdout.strip(), "refs/heads/demo-1")
        self.assertEqual(git(self.root, "config", "branch.demo-1.remote").stdout.strip(), "origin")
        self.assertIn("from main to demo-1 from origin/demo-1", self.err)

    def test_a_worktree_deleted_by_hand(self):
        self.assertEqual(self.start(options=("--worktree",)), 0, self.err)
        shutil.rmtree(self.home)
        self.assertEqual(self.start(), 0, self.err)
        self.assertSamePath(self.out.strip(), self.root)
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertEqual(self.worktrees(), [(norm(self.root), "demo-1")])

    def test_the_commands_work_in_the_checkout(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write(DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn("\nBranch: demo-1\n", self.output)
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"), done(b="2"), review())), 0,
                         self.output)
        self.assertEqual(git(self.root, "log", "--format=%s", "-3").stdout.splitlines(),
                         ["DEMO-1 Record build result", "DEMO-1 Add b", "DEMO-1 Add a"])
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertSamePath(self.session()["cwd"], self.root)
        self.assertIn("already started", self.err)
        self.assertEqual(self.worktrees(), [(norm(self.root), "demo-1")])

    def test_a_second_ticket_and_back(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write("one.txt", "DEMO-1's")
        self.commit("one")
        self.assertEqual(self.start(spec_id="DEMO-2"), 0, self.err)
        self.assertEqual(self.branch(), "refs/heads/demo-2")
        self.assertFalse(os.path.exists(os.path.join(self.root, "one.txt")))     # demo-2 starts at main
        self.assertIn("from demo-1 to a new branch demo-2", self.err)
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertIn("from demo-2 to the existing branch demo-1", self.err)
        self.assertEqual(self.read("one.txt"), "DEMO-1's")
        self.assertEqual(self.status(), "")


class RefuseTest(CheckoutCase):
    def assertRefused(self, *names, spec_id="DEMO-1", cwd=None):
        before = self.everything(cwd)
        trees, branches = self.worktrees(), self.branches()
        self.assertEqual(self.start(cwd, spec_id=spec_id), 2, self.err)
        self.assertEqual(self.out, "")
        for name in names:
            self.assertIn(name, self.err)
        self.assertEqual(self.everything(cwd), before)
        self.assertEqual((self.worktrees(), self.branches()), (trees, branches))

    def test_a_changed_a_staged_and_an_untracked_file(self):
        self.write("changed.txt", "1")
        self.write("staged.txt", "1")
        self.commit("files")
        self.write("changed.txt", "2")
        self.write("staged.txt", "2")
        git(self.root, "add", "staged.txt")
        self.write("new.txt", "x")
        self.assertRefused("changed.txt", "staged.txt", "new.txt", *WAYS_OUT)

    def test_each_kind_of_file_alone(self):
        self.write("changed.txt", "1")
        self.commit("files")
        for name, make in (("changed.txt", lambda: self.write("changed.txt", "2")),
                           ("staged.txt", lambda: (self.write("staged.txt", "1"),
                                                   git(self.root, "add", "staged.txt"))),
                           ("new.txt", lambda: self.write("new.txt", "x"))):
            with self.subTest(name):
                make()
                self.assertRefused(name, *WAYS_OUT)
                git(self.root, "reset", "-q", "--hard")
                git(self.root, "clean", "-q", "-f")

    def test_uncommitted_settings_are_listed(self):
        self.key(False, commit=False)
        self.assertRefused(".factory/config.json", *WAYS_OUT)

    def test_context_files_and_ignored_files_do_not_stop_it(self):
        self.write(".claude/workflow/DEMO-1-context.json", "{}")
        self.write("local.env", "secret")
        self.write_in(self.root, ".git/info/exclude", "local.env\n")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertEqual(self.read("local.env"), "secret")
        self.assertTrue(os.path.exists(os.path.join(self.root, ".claude/workflow/DEMO-1-context.json")))

    def test_a_running_build(self):
        self.write(".factory/runs/.gitignore", "*\n")
        self.write(".factory/runs/lock", "123")
        self.assertEqual(self.status(), "")
        self.assertRefused(os.path.join(self.root, ".factory", "runs", "lock"), spec_id="DEMO-2")
        self.assertEqual(self.branch(), "refs/heads/main")

    def test_an_ignored_file_that_the_branch_tracks(self):
        git(self.root, "switch", "-q", "-c", "demo-1")
        self.write(".env", "the branch's")
        self.commit("env")
        git(self.root, "switch", "-q", "main")
        self.write_in(self.root, ".git/info/exclude", ".env\n")
        self.write(".env", "mine")
        self.assertRefused(".env")
        self.assertEqual(self.read(".env"), "mine")
        self.assertEqual(self.branch(), "refs/heads/main")

    def test_in_a_tickets_worktree(self):
        self.assertEqual(self.start(options=("--worktree",)), 0, self.err)
        self.assertRefused(self.root, "--worktree", spec_id="DEMO-2", cwd=self.home)
        self.assertEqual(self.branch(self.home), "refs/heads/demo-1")
        self.assertNotIn("refs/heads/demo-2", self.branches())


class ModeTest(CheckoutCase):
    def started(self, how, *options):
        """Starts DEMO-1 with `start` or `design`; tells whether it made a worktree or switched."""
        code = self.start(options=options) if how == "start" else self.design(*options, "DEMO-1")
        self.assertEqual(code, 0, self.err)
        if os.path.lexists(self.home):
            self.assertIn((norm(self.home), "demo-1"), self.worktrees())
            self.assertEqual(self.branch(), "refs/heads/main")
            return "worktree"
        self.assertEqual(self.branch(), "refs/heads/demo-1")
        self.assertEqual(len(self.worktrees()), 1)
        return "checkout"

    def reset(self):
        if os.path.lexists(self.home):
            git(self.root, "worktree", "remove", "--force", self.home)
        git(self.root, "switch", "-q", "main")
        git(self.root, "branch", "-q", "-D", "demo-1")

    def test_the_option_wins_over_the_key(self):
        for how in ("start", "design"):
            for value, options, mode in ((None, (), "checkout"), (False, (), "checkout"), (True, (), "worktree"),
                                         (None, ("--worktree",), "worktree"), (False, ("--worktree",), "worktree"),
                                         (True, ("--no-worktree",), "checkout"),
                                         (False, ("--no-worktree",), "checkout")):
                with self.subTest(how=how, key=value, options=options):
                    self.key(value)
                    self.assertEqual(self.started(how, *options), mode)
                    self.reset()

    def test_a_key_that_is_not_a_boolean(self):
        for options in ((), ("--worktree",), ("--no-worktree",)):
            with self.subTest(options):
                self.key("yes")
                before = (self.worktrees(), self.branches())
                self.assertEqual(self.start(options=options), 2)
                self.assertIn("worktrees", self.err)
                self.assertEqual((self.worktrees(), self.branches()), before)
                self.assertEqual(self.design(*options, "DEMO-1"), 2)
                self.assertIsNone(self.session())
                self.assertEqual((self.worktrees(), self.branches()), before)

    def test_a_home_is_kept_whatever_is_asked(self):
        for first, other in (("--worktree", "--no-worktree"), ("--no-worktree", "--worktree")):
            with self.subTest(first):
                self.assertEqual(self.start(options=(first,)), 0, self.err)
                home = self.out.strip()
                trees, branches, state = self.worktrees(), self.branches(), self.everything()
                for options in ((first,), (other,), ()):
                    self.assertEqual(self.start(options=options), 0, self.err)
                    self.assertSamePath(self.out.strip(), home)
                    self.assertIn("already started", self.err)
                    self.assertEqual((self.worktrees(), self.branches(), self.everything()),
                                     (trees, branches, state))
                self.reset()

    def test_an_invalid_config_is_not_read_with_a_home(self):
        self.assertEqual(self.start(), 0, self.err)
        self.key("yes", commit=False)
        self.assertEqual(self.start(options=("--worktree",)), 0, self.err)
        self.assertSamePath(self.out.strip(), self.root)


class StartPointTest(CheckoutCase):
    MODES = ("--no-worktree", "--worktree")

    def start_in(self, mode):
        """Starts DEMO-1 in a mode, then removes what it made; returns the commit of demo-1 and its
        upstream (empty for none)."""
        before = self.branch() or self.commit_of("HEAD")
        self.assertEqual(self.start(options=(mode,)), 0, self.err)
        if mode == "--no-worktree":
            self.start_err = self.err
        commit = self.commit_of("demo-1")
        upstream = git(self.root, "config", "--get", "branch.demo-1.merge", check=False).stdout.strip()
        if os.path.lexists(self.home):
            git(self.root, "worktree", "remove", "--force", self.home)
        if before.startswith("refs/heads/"):
            git(self.root, "switch", "-q", before[len("refs/heads/"):])
        else:
            git(self.root, "switch", "-q", "--detach", before)
        git(self.root, "branch", "-q", "-D", "demo-1")
        return commit, upstream

    def test_another_branch_with_a_commit_that_main_lacks(self):
        main = self.commit_of("main")
        git(self.root, "switch", "-q", "-c", "other")
        self.write("other.txt", "x")
        self.commit("other")
        for mode in self.MODES:
            with self.subTest(mode):
                self.assertEqual(self.start_in(mode), (main, ""))
                self.assertIn(f"at {self.short('main')}", self.err)

    def test_a_detached_head(self):
        git(self.root, "switch", "-q", "--detach", "HEAD")
        self.write("later.txt", "x")
        self.commit("later")
        detached = self.short("HEAD")
        for mode in self.MODES:
            with self.subTest(mode):
                self.assertEqual(self.start_in(mode), (self.commit_of("main"), ""))
                self.assertEqual(self.branch(), "")
        self.assertIn(f"Switched {self.root} from {detached} to a new branch demo-1 at {self.short('main')}",
                      self.start_err)

    def test_no_default_branch(self):
        git(self.root, "branch", "-q", "-m", "main", "trunk")
        self.write("later.txt", "x")
        self.commit("later")
        for mode in self.MODES:
            with self.subTest(mode):
                self.assertEqual(self.start_in(mode), (self.commit_of("trunk"), ""))

    def test_the_default_branch_only_at_origin(self):
        bare = os.path.join(self.tmp, "origin.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        git(self.root, "remote", "add", "origin", bare)
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "fetch", "-q", "origin")
        git(self.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        git(self.root, "branch", "-q", "-m", "main", "work")
        self.write("later.txt", "x")
        self.commit("later")
        for mode in self.MODES:
            with self.subTest(mode):
                self.assertEqual(self.start_in(mode), (self.commit_of("refs/remotes/origin/main"), ""))

    def test_a_tag_with_the_default_branchs_name(self):
        main = self.commit_of("main")
        git(self.root, "switch", "-q", "-c", "other")
        self.write("other.txt", "x")
        self.commit("other")
        git(self.root, "tag", "main")       # at other's commit: the branch must win
        for mode in self.MODES:
            with self.subTest(mode):
                self.assertEqual(self.start_in(mode), (main, ""))


class BuildTest(CheckoutCase):
    """A build in a checkout that was started in checkout mode, and whose branch is switched while it runs."""
    def setUp(self):
        super().setUp()
        self.assertEqual(self.start(), 0, self.err)
        self.write(DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        git(self.root, "branch", "other")       # at the same commit
        self.tips = {ref: self.commit_of(ref) for ref in ("demo-1", "other")}

    def switching(self, shell, **files):
        """A builder call that does its work and then runs a shell command in the checkout."""
        call = done(**files)
        call["shell"] = shell
        return call

    def kept_report(self):
        """The report that the warning names; it is in the run's folder and nowhere else."""
        self.assertIn("the build report could not be committed: the checkout was switched", self.output)
        kept = self.output.split("\nIt is in ")[1].split("\n")[0]
        self.assertTrue(kept.startswith(".factory/runs/DEMO-1/"), kept)
        self.assertTrue(os.path.isfile(os.path.join(self.root, kept)))
        self.assertFalse(os.path.exists(os.path.join(self.root, "docs/builds")))
        return self.read(kept)

    def test_the_warning_before_the_first_step(self):
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"), done(b="2"), review())), 0,
                         self.output)
        warning = f"Until it ends, do not edit files in {self.root} or switch its branch.\n"
        self.assertIn(warning, self.output)
        self.assertLess(self.output.index(warning), self.output.index("[1/5] Checking the starting point"))
        self.assertGreater(self.output.index(warning), self.output.index("Building DEMO-1"))

    def test_a_switched_branch_parks_and_touches_nothing(self):
        shell = "git switch -q other && echo x > staged.txt && git add staged.txt"
        self.assertEqual(self.factory("build", "DEMO-1", calls=(self.switching(shell, a="1"),)), 1, self.output)
        self.assertIn("Parked, a person has to decide", self.output)
        self.assertIn("the checkout was switched from demo-1 to other during the build", self.output)
        self.assertIn("Switch back to demo-1 and run `factory build DEMO-1` again", self.output)
        self.assertNotIn("Ways on", self.output)
        self.assertEqual(len(self.prompts), 1)      # nothing ran after the switch
        self.assertEqual({ref: self.commit_of(ref) for ref in self.tips}, self.tips)
        self.assertEqual(self.branch(), "refs/heads/other")
        self.assertEqual(self.read("a.txt"), "1")
        self.assertEqual(git(self.root, "diff", "--cached", "--name-only").stdout, "staged.txt\n")
        self.assertIn("result: parked", self.kept_report())

        git(self.root, "rm", "-q", "--cached", "staged.txt")
        os.remove(os.path.join(self.root, "staged.txt"))
        git(self.root, "switch", "-q", "demo-1")
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(b="2"), review())), 0, self.output)
        self.assertEqual(len(self.prompts), 2)      # chunk 1's work was checked, without a builder
        self.assertEqual(git(self.root, "log", "--format=%s", "-3").stdout.splitlines(),
                         ["DEMO-1 Record build result", "DEMO-1 Add b", "DEMO-1 Add a"])
        self.assertEqual(self.commit_of("other"), self.tips["other"])
        self.assertEqual(self.status(), "")

    def test_a_detached_head(self):
        shell = "git switch -q --detach"
        self.assertEqual(self.factory("build", "DEMO-1", calls=(self.switching(shell, a="1"),)), 1, self.output)
        self.assertIn("the checkout was switched from demo-1 to a detached HEAD during the build", self.output)
        self.assertEqual(self.branch(), "")
        self.assertEqual(self.commit_of("demo-1"), self.tips["demo-1"])
        self.kept_report()


class StatusTest(CheckoutCase):
    """`factory status` of a ticket that is not checked out here, because the checkout moved on."""
    def setUp(self):
        super().setUp()
        self.assertEqual(self.start(), 0, self.err)
        self.write(DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        if self.status():
            self.commit("approved")

    def test_no_home_names_the_start(self):
        git(self.root, "switch", "-q", "main")
        before = self.everything()
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn("Version 1 of DEMO-1 is on another branch: demo-1\nGo on there: factory start DEMO-1\n",
                      self.output)
        self.assertEqual(self.everything(), before)
        self.assertEqual(self.worktrees(), [(norm(self.root), "main")])

    def test_a_home_keeps_the_plain_line(self):
        git(self.root, "switch", "-q", "-c", "demo-1-v2")
        self.write("docs/builds/demo-1-v1-20261221T100000000000Z.md", "a newer build\n")
        self.commit("a newer build")
        git(self.root, "switch", "-q", "demo-1")
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn("A newer build of DEMO-1 version 1 is on another branch: demo-1-v2\nGo on there.\n",
                      self.output)
        self.assertNotIn("factory start", self.output)

    def test_full_refs_are_compared(self):
        """start would choose the local demo-1, which lacks the newer state that origin's has."""
        bare = os.path.join(self.tmp, "origin.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        git(self.root, "remote", "add", "origin", bare)
        git(self.root, "push", "-q", "origin", "demo-1")
        git(self.root, "fetch", "-q", "origin")
        git(self.root, "switch", "-q", "main")
        git(self.root, "branch", "-f", "demo-1", "main")
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn("Version 1 of DEMO-1 is on another branch: origin/demo-1\nGo on there.\n", self.output)
        self.assertNotIn("factory start", self.output)


if __name__ == "__main__":
    unittest.main()
