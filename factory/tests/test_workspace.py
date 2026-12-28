"""Tests for workspace.py: a workspace with .factory/repos.json, and the repos beside it. The repos are cloned
from local bare repos in the temporary folder; nothing uses the network. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import cli, workspace  # noqa: E402
from factory.common import FactoryError, git, read_json  # noqa: E402

LIST = ".factory/repos.json"


def norm(path):
    return os.path.normcase(os.path.realpath(path))


class WorkspaceCase(unittest.TestCase):
    """<tmp>/workspace on main with an empty list committed, and bare repos in <tmp>/remotes/<name>.git, each
    with one commit. Nothing is cloned yet."""
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="factory-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.root = os.path.join(self.tmp, "workspace")
        os.makedirs(self.root)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        git(self.root, "init", "-q", "-b", "main")
        self.write(self.root, LIST, '{"version": 1, "repos": {}}\n')
        self.write(self.root, "AGENTS.md", "The repos are in .factory/repos.json.\n")
        self.commit(self.root, "start")
        for name in ("alpha", "beta"):
            self.remote(name)

    def remote(self, name):
        """A bare repo with one commit; returns its path, the URL to add."""
        source = os.path.join(self.tmp, "sources", name)
        os.makedirs(source)
        git(source, "init", "-q", "-b", "main")
        self.write(source, "README.md", f"{name}\n")
        self.commit(source, "first")
        bare = os.path.join(self.tmp, "remotes", f"{name}.git")
        git(self.tmp, "clone", "-q", "--bare", source, bare)
        return bare

    def url(self, name):
        return os.path.join(self.tmp, "remotes", f"{name}.git")

    def folder(self, name):
        return os.path.join(self.tmp, name)

    def write(self, root, rel, text):
        full = os.path.join(root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def commit(self, root, message):
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", message)

    def listed(self):
        return read_json(os.path.join(self.root, LIST))["repos"]

    def subjects(self):
        return git(self.root, "log", "--format=%s").stdout.splitlines()

    def state(self, path):
        """Branch, HEAD and the uncommitted files of a checkout."""
        return [git(path, *args, check=False).stdout for args in (
            ("symbolic-ref", "-q", "HEAD"), ("rev-parse", "HEAD"), ("status", "--porcelain", "--ignored"))]

    def everything(self):
        """The workspace's state, its list and the folders beside it."""
        return self.state(self.root), self.listed(), sorted(os.listdir(self.tmp))

    def factory(self, *args, cwd=None, answer=None):
        """Runs factory; sets self.out and self.err. `answer` is what standard input holds; None means no
        terminal."""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        stdin = io.StringIO(answer) if answer is not None else None
        os.chdir(cwd or self.root)
        try:
            with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = cli.main(list(args))
        finally:
            os.chdir(self.root)
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code


class RepoAddTest(WorkspaceCase):
    def test_clones_a_missing_folder_and_commits_only_the_list(self):
        self.write(self.root, "AGENTS.md", "changed by a person\n")
        self.write(self.root, "other.txt", "new\n")
        before = self.subjects()
        code = self.factory("repo", "add", self.url("alpha"), "--for", "a thing", "--also", "x")
        self.assertEqual(code, 0, self.err)
        self.assertEqual(norm(git(self.folder("alpha"), "rev-parse", "--show-toplevel").stdout.strip()),
                         norm(self.folder("alpha")))
        self.assertTrue(os.path.isfile(os.path.join(self.folder("alpha"), "README.md")))
        self.assertEqual(self.listed(), {"alpha": {"url": self.url("alpha"), "for": "a thing",
                                                   "alsoCalled": ["x"]}})
        self.assertEqual(self.subjects(), ["Add alpha to the repos", *before])
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").stdout.split(), [LIST])
        status = git(self.root, "status", "--porcelain").stdout
        self.assertIn(" M AGENTS.md", status)
        self.assertIn("?? other.txt", status)
        short = git(self.root, "rev-parse", "--short", "HEAD").stdout.strip()
        self.assertEqual(self.out, f"Added alpha: {self.folder('alpha')}, committed as {short}\n")
        self.assertIn("Cloning", self.err)
        loaded = workspace.load(self.root)
        self.assertEqual(loaded["alpha"], {"path": self.folder("alpha"), "url": self.url("alpha"),
                                           "for": "a thing", "alsoCalled": ["x"]})

    def test_asks_what_it_is_for_without_the_option(self):
        code = self.factory("repo", "add", self.url("alpha"), answer="the  recipe site\n")
        self.assertEqual(code, 0, self.err)
        self.assertIn("What is alpha for? One line: ", self.out)
        self.assertEqual(self.listed(), {"alpha": {"url": self.url("alpha"), "for": "the recipe site"}})
        self.assertEqual(workspace.load(self.root)["alpha"]["alsoCalled"], [])

    def test_uses_an_existing_checkout_as_it_is(self):
        folder = self.folder("alpha")
        git(self.tmp, "clone", "-q", self.url("alpha"), folder)
        git(folder, "switch", "-q", "-c", "work")
        self.write(folder, "README.md", "changed\n")
        self.write(folder, "new.txt", "new\n")
        before = self.state(folder)
        self.assertEqual(self.factory("repo", "add", self.url("alpha") + "/", "--for", "a thing"), 0, self.err)
        self.assertEqual(self.state(folder), before)
        self.assertIn("alpha", self.listed())
        self.assertEqual(self.subjects()[0], "Add alpha to the repos")

    def test_again_commits_nothing_and_asks_nothing(self):
        self.assertEqual(self.factory("repo", "add", self.url("alpha"), "--for", "a thing"), 0, self.err)
        subjects, listed = self.subjects(), self.listed()
        code = self.factory("repo", "add", self.url("alpha"), "--for", "other", "--also", "y")
        self.assertEqual(code, 0, self.err)
        self.assertEqual((self.subjects(), self.listed()), (subjects, listed))
        self.assertEqual(self.out, f"alpha is in the list: {self.folder('alpha')}\n")
        self.assertEqual(self.factory("repo", "add", self.url("alpha")), 0, self.err)     # no terminal: asks nothing
        self.assertNotIn("What is", self.out)

    def test_again_clones_a_folder_that_is_gone(self):
        self.assertEqual(self.factory("repo", "add", self.url("alpha"), "--for", "a thing"), 0, self.err)
        shutil.rmtree(self.folder("alpha"))
        subjects = self.subjects()
        self.assertEqual(self.factory("repo", "add", self.url("alpha")), 0, self.err)
        self.assertTrue(os.path.isfile(os.path.join(self.folder("alpha"), "README.md")))
        self.assertEqual(self.subjects(), subjects)

    def test_again_commits_a_list_that_differs_from_head(self):
        self.write(self.root, LIST, json.dumps(
            {"version": 1, "repos": {"alpha": {"url": self.url("alpha"), "for": "by hand"}}}))
        self.assertEqual(self.factory("repo", "add", self.url("alpha")), 0, self.err)
        self.assertEqual(self.subjects()[0], "Add alpha to the repos")
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, "")

    def refused(self, *args, cwd=None, answer=None):
        """Runs repo add, which has to exit with 2 and change nothing; returns its standard error."""
        before = self.everything()
        code = self.factory("repo", "add", *args, cwd=cwd, answer=answer)
        self.assertEqual(code, 2, self.out + self.err)
        self.assertEqual(self.everything(), before)
        return self.err

    def test_refuses_outside_a_workspace(self):
        other = os.path.join(self.tmp, "plain")
        os.makedirs(other)
        git(other, "init", "-q", "-b", "main")
        self.assertIn('{"version": 1, "repos": {}}', self.refused(self.url("alpha"), "--for", "x", cwd=other))
        nowhere = os.path.join(self.tmp, "nowhere")
        os.makedirs(nowhere)
        err = self.refused(self.url("alpha"), "--for", "x", cwd=nowhere)
        self.assertIn("is not a workspace", err)
        self.assertIn(LIST, err)

    def test_refuses_a_folder_that_is_no_repo_or_another(self):
        os.makedirs(self.folder("alpha"))
        self.assertIn("is no git repo", self.refused(self.url("alpha"), "--for", "x"))
        git(self.tmp, "clone", "-q", self.url("beta"), self.folder("beta"))
        git(self.folder("beta"), "remote", "set-url", "origin", self.url("alpha"))
        self.assertIn("has the origin", self.refused(self.url("beta"), "--for", "x"))
        git(self.folder("beta"), "remote", "remove", "origin")
        self.assertIn("has no origin", self.refused(self.url("beta"), "--for", "x"))

    def test_refuses_a_folder_inside_another_repo(self):
        git(self.tmp, "init", "-q")     # the folder beside the workspace is then inside this repo
        os.makedirs(self.folder("alpha"))
        self.assertIn("inside another git repo", self.refused(self.url("alpha"), "--for", "x"))

    def test_refuses_a_name_of_the_list_with_another_url(self):
        self.assertEqual(self.factory("repo", "add", self.url("alpha"), "--for", "a thing"), 0, self.err)
        other = os.path.join(self.tmp, "elsewhere", "alpha.git")
        git(self.tmp, "clone", "-q", "--bare", self.url("beta"), other)
        err = self.refused(other, "--for", "x")
        self.assertIn(self.url("alpha"), err)

    def test_refuses_a_url_with_a_password_without_printing_it(self):
        err = self.refused("https://user:secret@host/a.git", "--for", "x")
        self.assertNotIn("secret", err + self.out)
        self.assertIn("user or password", err)
        self.assertNotIn("secret", self.refused("https://secret@host/a.git", "--for", "x"))

    def test_refuses_a_relative_path(self):
        os.chdir(self.tmp)
        for url in (os.path.join("remotes", "alpha.git"), "alpha", "C:alpha"):
            with self.subTest(url):
                self.assertIn("relative path", self.refused(url, "--for", "x"))

    def test_refuses_an_empty_purpose_before_it_clones(self):
        self.assertIn("what it is for", self.refused(self.url("alpha"), answer="  \n"))
        self.assertIn("what it is for", self.refused(self.url("alpha"), "--for", " "))
        self.assertIn("--for", self.refused(self.url("alpha")))     # no terminal

    def test_refuses_a_detached_head(self):
        git(self.root, "switch", "-q", "--detach")
        self.assertIn("detached HEAD", self.refused(self.url("alpha"), "--for", "x"))

    def test_refuses_a_clone_that_fails(self):
        missing = os.path.join(self.tmp, "remotes", "gamma.git")
        err = self.refused(missing, "--for", "x")
        self.assertIn("git clone failed", err)

    def test_refuses_a_bad_name(self):
        self.assertIn("name of a repo", self.refused("git@host:a/..", "--for", "x"))

    def test_a_commit_that_fails_keeps_the_clone_and_the_file(self):
        hook = os.path.join(self.root, ".git", "hooks", "pre-commit")
        self.write(self.root, os.path.join(".git", "hooks", "pre-commit"), "#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        if os.name != "posix":
            self.skipTest("the hook needs a shell")
        self.assertEqual(self.factory("repo", "add", self.url("alpha"), "--for", "a thing"), 2)
        self.assertIn("the commit failed", self.err)
        self.assertTrue(os.path.isdir(self.folder("alpha")))
        self.assertIn("alpha", self.listed())
        os.remove(hook)
        self.assertEqual(self.factory("repo", "add", self.url("alpha")), 0, self.err)
        self.assertEqual(self.subjects()[0], "Add alpha to the repos")

    def test_load_refuses_an_unknown_key_and_a_bad_name(self):
        for repos in ({"a": {"url": "u", "for": "f", "other": 1}}, {"..": {"url": "u", "for": "f"}},
                      {"a": {"url": "u"}}):
            with self.subTest(repos):
                self.write(self.root, LIST, json.dumps({"version": 1, "repos": repos}))
                with self.assertRaises(FactoryError):
                    workspace.load(self.root)

    def test_same_repo(self):
        forms = ["git@host:a/b.git", "ssh://git@host/a/b", "https://host/a/b.git"]
        for first in forms:
            for second in forms:
                with self.subTest((first, second)):
                    self.assertTrue(workspace.same_repo(first, second))
        same = [("git@GitHub.com:a/b.git", "https://github.com/a/b"), ("ssh://git@host:2222/a/b/", "git@host:a/b"),
                ("https://me@host/a/b.git/", "https://host/a/b")]
        for first, second in same:
            with self.subTest((first, second)):
                self.assertTrue(workspace.same_repo(first, second))
        other = [("git@host:a/b.git", "git@host:c/b.git"), ("git@host:a/b.git", "git@host:a/c.git"),
                 ("git@host:a/b.git", "git@other:a/b.git"), ("https://host/a/b", "/host/a/b"),
                 ("C:\\a", "C:/b")]
        for first, second in other:
            with self.subTest((first, second)):
                self.assertFalse(workspace.same_repo(first, second))

    def test_same_repo_of_local_paths(self):
        self.assertTrue(workspace.same_repo(self.url("alpha"), self.url("alpha") + os.sep))
        self.assertTrue(workspace.same_repo(self.url("alpha"), "file://" + self.url("alpha").replace(os.sep, "/")
                                            if os.name == "posix" else self.url("alpha")))
        self.assertFalse(workspace.same_repo(self.url("alpha"), self.url("beta")))
        self.assertEqual(workspace._parse("C:\\a")[0], "local")
        self.assertEqual(workspace._parse("C:a")[0], "relative")
