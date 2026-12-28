"""Tests for ticket.py: a ticket's branch, its worktree and where the commands work. Worktrees are
made with real git commands in the temporary folder. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import shlex
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import cli, ticket  # noqa: E402
from factory.common import git, read_json  # noqa: E402
from test_factory import APPROVAL, DOC, GUARDRAILS, SPEC, RepoCase, done, review  # noqa: E402

TITLE = "DEMO-1 Approve version 1: A thing: small"


def norm(path):
    return os.path.normcase(os.path.realpath(path))


class TicketCase(RepoCase):
    """A repo in <tmp>/repo on main, with the factory's config committed and no branch of DEMO-1. The
    config asks for worktrees; test_checkout.py tests the checkout mode."""
    def setUp(self):
        unittest.TestCase.setUp(self)
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="factory-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "repo")
        self.plan = os.path.join(self.tmp, "plan.json")
        self.home = os.path.join(self.tmp, "repo.worktrees", "demo-1")
        env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com", "FAKE_PLAN": self.plan}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.makedirs(self.root)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        git(self.root, "init", "-q", "-b", "main")
        fake = {"adapter": "command", "command": [sys.executable, os.path.join(HERE, "fake_worker.py")]}
        self.write(".factory/config.json", json.dumps(
            {"version": 1, "workers": {"fake": fake}, "roles": {"builder": "fake", "reviewer": "fake"},
             "worktrees": True}))
        self.write(".factory/guardrails.json", json.dumps(GUARDRAILS))
        self.commit("start")
        git(self.root, "config", "user.name", "t")

    def start(self, cwd=None, spec_id="DEMO-1", options=()):
        """`factory start`; sets self.out (standard output) and self.err."""
        os.chdir(cwd or self.root)
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["start", *options, spec_id])
        os.chdir(self.root)
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code

    def run_in(self, cwd, *args, calls=()):
        os.chdir(cwd)
        try:
            return self.factory(*args, calls=calls)
        finally:
            os.chdir(self.root)

    def at(self, path, rel):
        full = os.path.join(path, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def write_in(self, path, rel, text):
        with open(self.at(path, rel), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def worktrees(self):
        return [(norm(entry["path"]), entry["branch"]) for entry in ticket.checkouts(self.root)]

    def branches(self):
        return git(self.root, "for-each-ref", "--format=%(refname)", "refs/heads").stdout.split()

    def state(self, path):
        """Branch, HEAD and the uncommitted files of a checkout."""
        return [git(path, *args).stdout for args in (
            ("branch", "--show-current"), ("rev-parse", "HEAD"), ("status", "--porcelain", "--ignored"))]

    def assertSamePath(self, a, b):
        self.assertEqual(norm(a), norm(b))


class StartTest(TicketCase):
    def test_a_new_branch_at_head(self):
        before = self.state(self.root)
        short = git(self.root, "rev-parse", "--short", "HEAD").stdout.strip()
        self.assertEqual(self.start(), 0, self.err)
        self.assertTrue(self.out.endswith("\n") and self.out.count("\n") == 1, self.out)
        self.assertSamePath(self.out.strip(), self.home)
        self.assertTrue(os.path.isabs(self.out.strip()))
        self.assertEqual(self.worktrees(), [(norm(self.root), "main"), (norm(self.home), "demo-1")])
        self.assertEqual(git(self.home, "rev-parse", "HEAD").stdout, before[1])
        self.assertEqual(self.state(self.root), before)
        self.assertIn(f"on a new branch demo-1 at {short}", self.err)

    def test_again_from_the_repo_and_from_the_worktree(self):
        self.assertEqual(self.start(), 0, self.err)
        trees, branches = self.worktrees(), self.branches()
        for cwd in (self.root, self.home, os.path.join(self.home, ".factory")):
            with self.subTest(cwd):
                self.assertEqual(self.start(cwd), 0, self.err)
                self.assertSamePath(self.out.strip(), self.home)
                self.assertIn("already started", self.err)
                self.assertEqual((self.worktrees(), self.branches()), (trees, branches))

    def test_an_id_in_lower_case(self):
        self.assertEqual(self.start(spec_id="demo-1"), 0, self.err)
        self.assertSamePath(self.out.strip(), self.home)

    def test_the_highest_version_branch(self):
        for name in ("demo-1", "demo-1-v2", "demo-1-v1", "demo-1-v02", "demo-1-v0", "demo-10"):
            git(self.root, "branch", name)
        self.assertEqual(self.start(), 0, self.err)
        self.assertIn((norm(self.home), "demo-1-v2"), self.worktrees())
        self.assertIn("on the existing branch demo-1-v2", self.err)

    def test_a_branch_only_at_origin(self):
        bare = os.path.join(self.tmp, "origin.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        git(self.root, "remote", "add", "origin", bare)
        git(self.root, "push", "-q", "origin", "main:demo-1")
        git(self.root, "fetch", "-q", "origin")
        git(self.root, "update-ref", "refs/remotes/upstream/demo-1-v3", "HEAD")    # no other remote counts
        self.assertEqual(self.start(), 0, self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())
        self.assertEqual(git(self.root, "rev-parse", "--abbrev-ref", "demo-1@{upstream}").stdout.strip(),
                         "origin/demo-1")
        self.assertIn("from origin/demo-1", self.err)

    def test_a_local_branch_wins_over_origins(self):
        bare = os.path.join(self.tmp, "origin.git")
        git(self.tmp, "init", "-q", "--bare", bare)
        git(self.root, "remote", "add", "origin", bare)
        git(self.root, "push", "-q", "origin", "main:demo-1")
        git(self.root, "fetch", "-q", "origin")
        self.write("later.txt", "x")
        self.commit("later")
        git(self.root, "branch", "demo-1")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(git(self.home, "rev-parse", "HEAD").stdout, git(self.root, "rev-parse", "HEAD").stdout)

    def test_a_folder_in_the_way(self):
        self.write_in(self.home, "x.txt", "mine")
        trees, branches = self.worktrees(), self.branches()
        self.assertEqual(self.start(), 2)
        self.assertEqual(self.out, "")
        self.assertIn(self.home, self.err)
        self.assertIn("not a worktree", self.err)
        self.assertEqual((self.worktrees(), self.branches()), (trees, branches))

    def test_uncommitted_settings(self):
        trees, branches = self.worktrees(), self.branches()
        self.write(".factory/config.json", self.read(".factory/config.json") + "\n")
        self.assertEqual(self.start(), 2)
        self.assertIn(".factory/config.json", self.err)
        git(self.root, "checkout", "--", ".factory/config.json")
        git(self.root, "rm", "-q", "--cached", ".factory/guardrails.json")
        self.assertEqual(self.start(), 2)       # untracked counts too
        self.assertIn(".factory/guardrails.json", self.err)
        self.assertEqual((self.worktrees(), self.branches()), (trees, branches))
        self.assertFalse(os.path.lexists(self.home))

    def test_a_detached_head(self):
        self.write("later.txt", "x")
        self.commit("later")
        tip = git(self.root, "rev-parse", "HEAD").stdout
        git(self.root, "switch", "-q", "--detach", "HEAD~")
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(git(self.root, "rev-parse", "demo-1").stdout, tip)      # main's, not HEAD

    def test_a_worktree_deleted_by_hand(self):
        self.assertEqual(self.start(), 0, self.err)
        shutil.rmtree(self.home)
        self.assertEqual(self.start(), 0, self.err)
        self.assertIn("on the existing branch demo-1", self.err)
        self.assertTrue(os.path.isdir(os.path.join(self.home, ".factory")))

    def test_not_an_id(self):
        self.assertEqual(self.start(spec_id="nonsense"), 2)
        self.assertIn("nonsense", self.err)

    def test_version_of(self):
        for name, version in (("demo-1", 1), ("demo-1-v2", 2), ("demo-1-v10", 10), ("demo-1-v1", None),
                              ("demo-1-v0", None), ("demo-1-v02", None), ("DEMO-1", None), ("demo-10", None),
                              ("work", None), (None, None)):
            self.assertEqual(ticket.version_of(name, "DEMO-1"), version, name)


class ApproveTest(TicketCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)

    def subjects(self, path):
        return git(path, "log", "--format=%s", "main..HEAD").stdout.splitlines()

    def test_from_the_main_checkout(self):
        before = self.state(self.root)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(self.subjects(self.home), [TITLE])
        files = git(self.home, "show", "--name-only", "--format=", "HEAD").stdout.split()
        self.assertEqual(sorted(files), sorted([DOC, APPROVAL]))
        self.assertEqual(git(self.home, "status", "--porcelain").stdout, "")
        self.assertEqual(read_json(os.path.join(self.home, APPROVAL))["spec"]["id"], "DEMO-1")
        self.assertEqual(self.state(self.root), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, DOC)))

    def test_by_a_path_in_another_checkout(self):
        self.write(DOC, SPEC.replace("More files", "Other files"))      # not the ticket's copy
        self.assertEqual(self.factory("approve", DOC, "--yes"), 0, self.output)
        self.assertEqual(self.subjects(self.home), [TITLE])
        self.assertFalse(os.path.exists(os.path.join(self.root, APPROVAL)))

    def test_an_approval_that_was_not_committed(self):
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        git(self.home, "reset", "-q", "--soft", "HEAD~")
        with mock.patch("factory.against_repo.baseline", side_effect=AssertionError("a check ran")), \
                mock.patch.object(sys, "stdin", io.StringIO()):     # no terminal: it must not ask
            self.assertEqual(self.factory("approve", "DEMO-1"), 0, self.output)
        self.assertIn("already approved and unchanged", self.output)
        self.assertEqual(self.subjects(self.home), [TITLE])
        self.assertEqual(git(self.home, "status", "--porcelain").stdout, "")
        with mock.patch("factory.against_repo.baseline", side_effect=AssertionError("a check ran")):
            self.assertEqual(self.factory("approve", "DEMO-1"), 0, self.output)
        self.assertEqual(self.subjects(self.home), [TITLE])        # nothing to commit, no commit

    def test_other_files_are_not_committed(self):
        self.write_in(self.home, "notes.txt", "mine")
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(git(self.home, "status", "--porcelain").stdout, "?? notes.txt\n")

    def test_without_a_home(self):
        shutil.rmtree(os.path.join(self.tmp, "repo.worktrees"))
        git(self.root, "worktree", "prune")
        git(self.root, "branch", "-q", "-D", "demo-1")
        self.write(DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 2)
        self.assertIn("factory start DEMO-1", self.output)
        self.assertFalse(os.path.exists(os.path.join(self.root, APPROVAL)))

    def test_a_home_on_another_branch(self):
        git(self.home, "switch", "-q", "--detach")
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 2)
        self.assertIn("detached", self.output)
        git(self.home, "switch", "-q", "-c", "other")
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 2)
        self.assertIn("other", self.output)
        self.assertFalse(os.path.exists(os.path.join(self.home, APPROVAL)))

    def test_a_tag_with_the_branchs_name(self):
        git(self.home, "tag", "demo-1")        # makes `symbolic-ref --short` print heads/demo-1
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(self.subjects(self.home), [TITLE])

    def test_without_a_git_identity(self):
        settings = os.path.join(self.tmp, "gitconfig")
        with open(settings, "w", encoding="utf-8") as handle:
            handle.write("[user]\n\tuseConfigOnly = true\n")
        git(self.root, "config", "--unset", "user.name")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))
               and k != "EMAIL"}
        env["GIT_CONFIG_GLOBAL"] = settings
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch("factory.against_repo.baseline", side_effect=AssertionError("a check ran")):
            self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 2)
        self.assertIn("user.email", self.output)
        self.assertFalse(os.path.exists(os.path.join(self.home, APPROVAL)))


class HomeCase(TicketCase):
    """A ticket that is started and approved in its worktree; the commands run in the main checkout."""
    def setUp(self):
        super().setUp()
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)

    def report(self):
        name = git(self.home, "ls-files", "docs/builds").stdout.split()[-1]
        with open(os.path.join(self.home, name), encoding="utf-8") as handle:
            return handle.read()

    def park(self):
        """A build that parks chunk 1 with its work uncommitted in the home."""
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="BAD"), done(a="BAD"))), 1, self.output)
        self.assertEqual(git(self.home, "status", "--porcelain").stdout, "?? a.txt\n")


class BuildTest(HomeCase):
    def test_from_the_main_checkout(self):
        before = self.state(self.root)
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"), done(b="2"), review())), 0,
                         self.output)
        self.assertEqual(git(self.home, "log", "--format=%s", "-3").stdout.splitlines(),
                         ["DEMO-1 Record build result", "DEMO-1 Add b", "DEMO-1 Add a"])
        self.assertEqual(git(self.home, "branch", "--show-current").stdout.strip(), "demo-1")
        self.assertIn("\nresult: passed\n", self.report())
        self.assertEqual(self.state(self.root), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, "a.txt")))

    def test_the_removed_options(self):
        for option in (("--branch", "x"), ("--resume",), ("--allow-default-branch",)):
            with self.subTest(option), contextlib.redirect_stderr(io.StringIO()) as err, \
                    self.assertRaises(SystemExit) as caught:
                cli.main(["build", "DEMO-1", *option])
            self.assertEqual(caught.exception.code, 2)
            self.assertIn("unrecognized arguments", err.getvalue())

    def test_parked_work_is_checked_first(self):
        self.park()
        self.write_in(self.home, "a.txt", "fixed by hand")
        with mock.patch("factory.against_repo.baseline", side_effect=AssertionError("a baseline ran")):
            self.assertEqual(self.factory("build", "DEMO-1", calls=(done(b="2"), review())), 0, self.output)
        self.assertEqual(self.left, [])
        self.assertIn("| 1 | Add a | 1 resumed |", self.report())

    def test_parked_work_with_a_file_that_the_chunk_does_not_list(self):
        self.park()
        self.write_in(self.home, "notes.txt", "mine")
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"),)), 2, self.output)
        self.assertEqual(len(self.left), 1)     # no worker ran
        self.assertIn("  - notes.txt\n", self.output)
        self.assertIn("factory status DEMO-1", self.output)

    def test_without_a_home(self):
        shutil.rmtree(os.path.join(self.tmp, "repo.worktrees"))
        git(self.root, "worktree", "prune")
        self.assertEqual(self.factory("build", "DEMO-1"), 2)
        self.assertIn("factory start DEMO-1", self.output)

    def test_a_home_on_another_branch(self):
        git(self.home, "switch", "-q", "-c", "other")
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"),)), 2)
        self.assertIn("on branch other", self.output)
        self.assertEqual(len(self.left), 1)
        git(self.home, "switch", "-q", "--detach")
        self.assertEqual(self.factory("build", "DEMO-1"), 2)
        self.assertIn("detached", self.output)


class StatusTest(HomeCase):
    def home_line(self, text):
        line = next(l for l in text.splitlines() if l.startswith("Home: "))
        self.assertSamePath(line[len("Home: "):], self.home)

    def test_from_the_main_checkout(self):
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.home_line(self.output)
        self.assertIn("\nBranch: demo-1\nHome: ", self.output)
        self.assertIn("\n  factory build DEMO-1\n", self.output)

    def test_the_ways_on_name_the_home(self):
        self.park()
        home = self.out.strip()
        self.assertIn(f"\nThe files are in {home}.\nWays on.", self.output)       # as the build printed them
        self.assertIn(f"git -C {shlex.quote(home)} stash push", self.output)
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.home_line(self.output)
        self.assertIn(f"\nThe files are in {home}.\nWays on.", self.output)
        self.assertEqual(self.output.count("\nThe files are in "), 1)
        self.assertNotIn("\nIn ", self.output)
        self.assertIn(f"git -C {shlex.quote(home)} stash push", self.output)
        self.assertNotRegex(self.output, r"(?m)^\s*git stash")
        self.assertIn("\n     factory build DEMO-1\n", self.output)
        self.assertNotRegex(self.output, r"factory build DEMO-1 ")
        self.assertEqual(self.run_in(self.home, "status", "DEMO-1"), 0, self.output)
        self.home_line(self.output)
        self.assertNotIn("\nIn ", self.output)
        self.assertNotIn("The files are in", self.output)
        self.assertNotIn(" -C ", self.output)

    def test_without_a_home(self):
        shutil.rmtree(os.path.join(self.tmp, "repo.worktrees"))
        git(self.root, "worktree", "prune")
        git(self.root, "merge", "-q", "--ff-only", "demo-1")       # main has the approved spec
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertNotIn("Home:", self.output)
        self.assertIn("\n  factory start DEMO-1 && factory build DEMO-1\n", self.output)


class FindTest(TicketCase):
    def test_the_branch_in_the_main_checkout(self):
        git(self.root, "switch", "-q", "-c", "demo-1")
        self.write(DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(self.start(), 0, self.err)
        self.assertSamePath(self.out.strip(), self.root)
        self.assertEqual(self.factory("build", "DEMO-1", calls=(done(a="1"), done(b="2"), review())), 0,
                         self.output)
        self.assertEqual(git(self.root, "branch", "--show-current").stdout.strip(), "demo-1")
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn("\nBranch: demo-1\n", self.output)
        self.assertEqual(self.worktrees(), [(norm(self.root), "demo-1")])
        self.assertFalse(os.path.lexists(os.path.join(self.tmp, "repo.worktrees")))

    def test_a_moved_worktree(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        moved = os.path.join(self.tmp, "moved here")
        git(self.root, "worktree", "move", self.home, moved)
        self.assertEqual(self.factory("status", "DEMO-1"), 0, self.output)
        self.assertIn(f"{DOC}, approved by t at ", self.output)      # only the moved worktree has it
        self.assertIn("\nBranch: demo-1\nHome: ", self.output)
        line = next(l for l in self.output.splitlines() if l.startswith("Home: "))
        self.assertSamePath(line[len("Home: "):], moved)
        self.assertSamePath(ticket.home(self.root, "DEMO-1"), moved)
        self.assertEqual(self.start(), 0, self.err)
        self.assertSamePath(self.out.strip(), moved)
        self.assertFalse(os.path.lexists(self.home))

    def test_two_checkouts_on_the_tickets_branches(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        git(self.root, "switch", "-q", "-c", "demo-1-v2")
        trees = self.worktrees()
        for command in (("check",), ("approve", "--yes"), ("build",), ("status",), ("close", "--record-only")):
            for cwd in (self.root, self.home):
                with self.subTest(command=command, cwd=cwd):
                    self.assertEqual(self.run_in(cwd, command[0], "DEMO-1", *command[1:]), 2, self.output)
                    self.assertIn(self.root, self.output)
                    self.assertIn(self.home, self.output)
        self.assertEqual(self.start(), 2)
        self.assertIn(self.root, self.err)
        self.assertIn(self.home, self.err)
        self.assertEqual(self.worktrees(), trees)

    def test_a_path_gives_the_id(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(ticket.spec_id_of(os.path.join("x", "demo-1-thing.v1.md")), "DEMO-1")
        self.assertSamePath(ticket.home(self.root, DOC), self.home)
        self.assertSamePath(ticket.home(self.root, "demo-1"), self.home)
        self.assertSamePath(ticket.home(self.root, "DEMO-2"), self.root)


if __name__ == "__main__":
    unittest.main()
