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

from factory import cli, commands, status, workflow, workspace  # noqa: E402
from factory.common import FactoryError, git, read_json  # noqa: E402
from test_factory import DOC, GUARDRAILS, SPEC, done, review  # noqa: E402

LIST = ".factory/repos.json"
SESSION = [sys.executable, os.path.join(HERE, "fake_session.py"), "{folders}", "/x {ticket} {description}"]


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


class TicketCase(WorkspaceCase):
    """WorkspaceCase with alpha and beta cloned beside the workspace and in its list, and a design command
    that runs fake_session.py."""
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "session.json")
        patch = mock.patch.dict(os.environ, {"FAKE_SESSION_LOG": self.log})
        patch.start()
        self.addCleanup(patch.stop)
        repos = {}
        for name in ("alpha", "beta"):
            git(self.tmp, "clone", "-q", self.url(name), self.folder(name))
            repos[name] = {"url": self.url(name), "for": f"the {name} thing"}
        self.write(self.root, LIST, json.dumps({"version": 1, "repos": repos}))
        self.configure(SESSION)

    def configure(self, argv, folder="--add-dir={folder}"):
        design = {"command": argv, **({"folder": folder} if folder else {})}
        self.write(self.root, ".factory/config.json", json.dumps({"version": 1, "design": design}))
        self.commit(self.root, "repos and config")

    def worktrees(self, name):
        return os.path.join(self.tmp, f"{name}.worktrees")

    def home_in(self, name, spec=None):
        """A worktree of the ticket in the repo; with `spec`, an uncommitted spec in it."""
        home = os.path.join(self.worktrees(name), "demo-1")
        git(self.folder(name), "worktree", "add", "-q", "-b", "demo-1", home)
        if spec:
            self.write(home, DOC, spec)
        return home

    def design(self, *args, answer=None, env=None, interactive=True):
        with mock.patch.dict(os.environ, env or {}), \
                mock.patch("factory.design.interactive", return_value=interactive):
            return self.factory("design", *args, answer=answer)

    def session(self):
        """What the session was started with, or None when it did not run."""
        if not os.path.exists(self.log):
            return None
        found = read_json(self.log)
        os.remove(self.log)
        return found

    def repos_state(self):
        """Branch, HEAD, uncommitted files, checkouts and refs of each repo."""
        return {name: (self.state(self.folder(name)),
                       git(self.folder(name), "worktree", "list", "--porcelain").stdout,
                       git(self.folder(name), "for-each-ref", "--format=%(refname)").stdout)
                for name in ("alpha", "beta")}

    def add_dirs(self, *names):
        found = []
        for name in names:
            found += [f"--add-dir={norm(self.folder(name))}", f"--add-dir={norm(self.worktrees(name))}"]
        return found

    def argv(self, found=None):
        """The session's arguments, with the folders normalised."""
        found = found or self.session()
        self.assertIsNotNone(found, self.err)
        prefix = "--add-dir="
        return [prefix + norm(arg[len(prefix):]) if arg.startswith(prefix) else arg for arg in found["argv"]]


class DesignTest(TicketCase):
    def test_runs_in_the_workspace_with_a_folder_per_repo(self):
        before = self.repos_state()
        see = json.dumps([self.folder("alpha"), self.worktrees("alpha"), self.folder("beta"), self.worktrees("beta")])
        self.assertEqual(self.design("DEMO-1", "fix", "it", env={"FAKE_SESSION_SEE": see}), 0, self.err)
        found = self.session()
        self.assertEqual(norm(found["cwd"]), norm(self.root))
        self.assertTrue(all(found["seen"].values()), found["seen"])
        self.assertEqual(self.argv(found), self.add_dirs("alpha", "beta") + ["/x DEMO-1 fix it"])
        self.assertFalse(os.path.exists(self.worktrees("alpha")))
        self.assertFalse(os.path.exists(self.worktrees("beta")))
        self.assertEqual(self.repos_state(), before)
        self.assertIn("alpha: main, no uncommitted files", self.err)
        self.assertNotIn("warning", self.err)

    def test_keeps_a_worktrees_folder_that_was_there_or_is_used(self):
        os.makedirs(self.worktrees("alpha"))
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertTrue(os.path.isdir(self.worktrees("alpha")))
        write = json.dumps({os.path.join(self.worktrees("beta"), "x", "file.txt"): "x\n"})
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_WRITE": write}), 0, self.err)
        self.assertTrue(os.path.isdir(self.worktrees("beta")))

    def test_removes_the_folders_when_the_command_cannot_start(self):
        self.configure(["no-such-program-of-the-factory", "{folders}"])
        self.assertEqual(self.design("DEMO-1"), 2)
        self.assertIn("cannot start no-such-program-of-the-factory", self.err)
        self.assertFalse(os.path.exists(self.worktrees("alpha")))
        self.assertFalse(os.path.exists(self.worktrees("beta")))

    def test_warns_when_the_session_writes_in_a_main_checkout(self):
        write = json.dumps({os.path.join(self.folder("beta"), "new.txt"): "x\n"})
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_WRITE": write}), 0, self.err)
        warnings = [line for line in self.err.splitlines() if "warning" in line]
        self.assertEqual(len(warnings), 1, self.err)
        self.assertIn("beta", warnings[0])
        self.assertNotIn("alpha", warnings[0])

    def test_gives_access_to_a_home_elsewhere(self):
        home = os.path.join(self.tmp, "elsewhere", "demo-1")
        git(self.folder("alpha"), "worktree", "add", "-q", "-b", "demo-1", home)
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertIn(f"--add-dir={norm(home)}", self.argv())

    def test_commits_only_the_tickets_folder(self):
        write = json.dumps({"demo/demo-1/notes.md": "# Problem\n", "other.txt": "x\n"})
        before = self.subjects()
        env = {"FAKE_SESSION_WRITE": write, "FAKE_SESSION_EXIT": "3"}
        self.assertEqual(self.design("DEMO-1", env=env), 3, self.err)
        self.assertEqual(self.subjects(), ["DEMO-1 Update the ticket's folder", *before])
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").stdout.split(),
                         ["demo/demo-1/notes.md"])
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, "?? other.txt\n")

    def test_commits_nothing_when_the_folder_is_unchanged(self):
        before = self.subjects()
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_EXIT": "4"}), 4, self.err)
        self.assertEqual(self.subjects(), before)

    def test_a_commit_that_fails_keeps_the_sessions_code(self):
        if os.name != "posix":
            self.skipTest("the hook needs a shell")
        hook = os.path.join(".git", "hooks", "pre-commit")
        self.write(self.root, hook, "#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(self.root, hook), 0o755)
        env = {"FAKE_SESSION_WRITE": json.dumps({"demo/demo-1/notes.md": "x\n"}), "FAKE_SESSION_EXIT": "5"}
        self.assertEqual(self.design("DEMO-1", env=env), 5)
        self.assertIn("the commit of demo/demo-1", self.err)

    def test_asks_once_and_clones_missing_repos(self):
        shutil.rmtree(self.folder("alpha"))
        shutil.rmtree(self.folder("beta"))
        self.assertEqual(self.design("DEMO-1", answer="y\n"), 0, self.err)
        self.assertEqual(self.out.count("Clone them now? [y/N]"), 1, self.out)
        self.assertTrue(os.path.isfile(os.path.join(self.folder("alpha"), "README.md")))
        self.assertEqual(self.argv(), self.add_dirs("alpha", "beta") + ["/x DEMO-1"])

    def test_goes_on_without_missing_repos_after_no(self):
        shutil.rmtree(self.folder("alpha"))
        self.write(self.folder("beta"), "README.md", "changed\n")
        for answer in ("n\n", "\n", "maybe\n"):
            with self.subTest(answer):
                self.assertEqual(self.design("DEMO-1", answer=answer), 0, self.err)
                self.assertFalse(os.path.exists(self.folder("alpha")))
                self.assertIn("Without alpha", self.err)
                self.assertIn("beta: main, 1 uncommitted file\n", self.err)
                self.assertEqual(self.argv(), self.add_dirs("beta") + ["/x DEMO-1"])

    def test_without_any_repo_to_read(self):
        shutil.rmtree(self.folder("alpha"))
        shutil.rmtree(self.folder("beta"))
        self.assertEqual(self.design("DEMO-1", answer="n\n"), 0, self.err)
        self.assertEqual(self.argv(), ["/x DEMO-1"])
        self.assertIn("no repo to read", self.err)

    def test_a_clone_that_fails_refuses(self):
        shutil.rmtree(self.folder("alpha"))
        shutil.rmtree(self.url("alpha"))
        self.assertEqual(self.design("DEMO-1", answer="y\n"), 2)
        self.assertIn("git clone failed", self.err)
        self.assertIsNone(self.session())

    def refused(self, *args, interactive=True):
        before = self.repos_state(), self.state(self.root)
        self.assertEqual(self.design(*args, interactive=interactive), 2, self.out + self.err)
        self.assertIsNone(self.session())
        self.assertEqual((self.repos_state(), self.state(self.root)), before)
        self.assertFalse(os.path.exists(self.worktrees("alpha")))
        return self.err

    def test_refuses_without_repos_a_detached_head_and_a_worktree_option(self):
        for option in ("--worktree", "--no-worktree"):
            with self.subTest(option):
                self.assertIn("--worktree", self.refused(option, "DEMO-1"))
        git(self.root, "switch", "-q", "--detach")
        self.assertIn("detached HEAD", self.refused("DEMO-1"))
        git(self.root, "switch", "-q", "main")
        self.write(self.root, LIST, '{"version": 1, "repos": {}}\n')
        self.commit(self.root, "no repos")
        self.assertIn("factory repo add", self.refused("DEMO-1"))

    def test_refuses_without_a_terminal_without_advice_to_start(self):
        err = self.refused("DEMO-1", interactive=False)
        self.assertIn("needs a terminal", err)
        self.assertNotIn("factory start", err)

    def test_leaves_out_a_folder_that_is_another_repo(self):
        git(self.folder("beta"), "remote", "set-url", "origin", self.url("alpha"))
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        warning = next(line for line in self.err.splitlines() if "has the origin" in line)
        self.assertIn(LIST, warning)
        self.assertIn("beta", warning)
        self.assertEqual(self.argv(), self.add_dirs("alpha") + ["/x DEMO-1"])

    def test_says_that_a_command_without_folders_gets_no_access(self):
        for argv, folder in ((SESSION[:2] + SESSION[3:], "--add-dir={folder}"), (SESSION, None)):
            with self.subTest(argv=argv, folder=folder):
                self.configure(argv, folder)
                self.assertEqual(self.design("DEMO-1"), 0, self.err)
                self.assertEqual(self.argv(), ["/x DEMO-1"])
                self.assertIn("no access", self.err)

    def test_validates_the_spec_of_each_home(self):
        self.home_in("alpha", SPEC)
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertIn(f"== alpha: {self.worktrees('alpha')}", self.out)
        self.assertIn("\n== alpha\n", self.out)
        self.assertNotIn("== beta", self.out)


class StatusTest(TicketCase):
    def status(self, target="DEMO-1"):
        return self.factory("status", target)

    def test_shows_each_home_as_its_own_status_does(self):
        home = self.home_in("alpha", SPEC)
        with commands.started_in(self.root, "alpha"):
            text = status.describe(home, workflow.load_config(home), "DEMO-1")
        self.assertEqual(self.status(), 0, self.err)
        self.assertEqual(self.out, f"== alpha: {home}\n{text}\n")
        self.assertIn("factory approve --repo alpha DEMO-1", text)

    def test_shows_the_branch_and_files_of_a_home_without_a_spec(self):
        alpha = self.home_in("alpha", SPEC)
        beta = self.home_in("beta")
        self.write(beta, "small.txt", "a small change\n")
        self.assertEqual(self.status(), 0, self.err)
        blocks = self.out.rstrip("\n").split("\n\n== ")
        self.assertEqual(len(blocks), 2, self.out)
        self.assertTrue(blocks[0].startswith(f"== alpha: {alpha}\n"), self.out)
        self.assertTrue(blocks[1].startswith(f"beta: {beta}\n"), self.out)
        self.assertIn("Branch: demo-1", blocks[1])
        self.assertIn("small.txt", blocks[1])
        self.assertNotIn("factory: ", self.out + self.err)

    def test_shows_a_message_when_the_home_cannot_be_found(self):
        self.home_in("alpha")
        git(self.folder("alpha"), "worktree", "add", "-q", "-b", "demo-1-v2", os.path.join(self.tmp, "second"))
        self.assertEqual(self.status(), 0, self.err)
        self.assertTrue(self.out.startswith("== alpha\n"), self.out)
        self.assertIn("more than one place", self.out)

    def test_without_any_home(self):
        shutil.rmtree(self.folder("beta"))
        self.assertEqual(self.status(), 0, self.err)
        self.assertEqual(self.out, "No repo of this workspace has a home for DEMO-1 yet\n")

    def test_refuses_a_path(self):
        self.assertEqual(self.status(DOC), 2)
        self.assertIn("ticket ID", self.err)


class OneRepoCase(TicketCase):
    """TicketCase where alpha and beta have the factory's config, with fake_worker.py as the worker and
    fake_session.py as the design command, committed on main."""
    def setUp(self):
        super().setUp()
        self.plan = os.path.join(self.tmp, "plan.json")
        patch = mock.patch.dict(os.environ, {"FAKE_PLAN": self.plan})
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("alpha", "beta"):
            self.settings(name)
            git(self.folder(name), "config", "user.name", "t")     # approve records it
        self.calls()

    def settings(self, name, **more):
        fake = {"adapter": "command", "command": [sys.executable, os.path.join(HERE, "fake_worker.py")]}
        folder = self.folder(name)
        self.write(folder, ".factory/config.json", json.dumps(
            {"version": 1, "workers": {"fake": fake}, "roles": {"builder": "fake", "reviewer": "fake"},
             "design": {"command": SESSION, "folder": "--add-dir={folder}"}, **more}))
        self.write(folder, ".factory/guardrails.json", json.dumps(GUARDRAILS))
        self.commit(folder, "the factory's settings")

    def calls(self, *calls):
        with open(self.plan, "w", encoding="utf-8") as handle:
            json.dump({"calls": list(calls)}, handle)

    def ask(self, *args, calls=(), cwd=None):
        """Runs factory with these calls of the fake worker; the viewer is not started."""
        self.calls(*calls)
        with mock.patch("factory.viewer.show", return_value="(not opened)"):
            return self.factory(*args, cwd=cwd)

    def mains(self):
        """The state of both main checkouts, with every branch of the repos."""
        return {name: (self.state(self.folder(name)),
                       git(self.folder(name), "for-each-ref", "--format=%(refname) %(objectname)",
                           "refs/heads/main").stdout)
                for name in ("alpha", "beta")}


class OneRepoTest(OneRepoCase):
    def assertChose(self, name):
        self.assertTrue(self.err.startswith(f"DEMO-1: {name}\n"), self.err)

    def test_runs_each_command_in_the_only_repo_with_a_spec(self):
        home = self.home_in("beta", SPEC)
        before = self.everything(), self.mains(), git(self.folder("alpha"), "for-each-ref").stdout
        self.assertEqual(self.ask("check", "DEMO-1"), 0, self.out + self.err)
        self.assertChose("beta")
        self.assertIn(DOC, self.out)
        self.assertEqual(self.ask("approve", "--yes", "DEMO-1"), 0, self.out + self.err)
        self.assertChose("beta")
        self.assertEqual(git(self.folder("beta"), "log", "-1", "--format=%s", "refs/heads/demo-1").stdout.strip(),
                         "DEMO-1 Approve version 1: A thing: small")
        self.assertEqual(self.ask("build", "DEMO-1", calls=(done(a="1"), done(b="2"), review())), 0,
                         self.out + self.err)
        self.assertChose("beta")
        self.assertEqual(git(home, "log", "--format=%s", "-3").stdout.splitlines(),
                         ["DEMO-1 Record build result", "DEMO-1 Add b", "DEMO-1 Add a"])
        self.assertIn("Next: factory close --repo beta DEMO-1", self.out)
        self.assertEqual(self.ask("view", "DEMO-1"), 0, self.out + self.err)
        self.assertChose("beta")
        self.assertEqual(norm(self.out.strip()), norm(os.path.join(home, DOC)))
        code = self.ask("close", "--record-only", "DEMO-1")
        self.assertIn(code, (0, 1), self.out + self.err)
        self.assertChose("beta")
        self.assertTrue(os.path.isfile(os.path.join(home, "docs/specs/demo/demo-1-thing.v1.close.md")))
        self.assertEqual((self.everything(), self.mains(), git(self.folder("alpha"), "for-each-ref").stdout),
                         before)

    def test_several_repos_with_a_spec_refuse_with_a_line_each(self):
        self.home_in("alpha", SPEC)
        beta = self.home_in("beta", SPEC)
        before = self.everything(), self.repos_state()
        self.assertEqual(self.ask("check", "--details", "DEMO-1"), 2, self.out + self.err)
        self.assertIn("\n  factory check --repo alpha --details DEMO-1\n", self.err)
        self.assertIn("\n  factory check --repo beta --details DEMO-1\n", self.err)
        self.assertEqual((self.everything(), self.repos_state()), before)
        self.assertEqual(self.ask("view", "--repo", "beta", "DEMO-1"), 0, self.err)
        self.assertChose("beta")
        self.assertEqual(norm(self.out.strip()), norm(os.path.join(beta, DOC)))

    def test_only_a_home_with_a_spec_counts(self):
        self.write(self.folder("alpha"), DOC, SPEC)
        self.commit(self.folder("alpha"), "a spec on main, which is no home of DEMO-1")
        self.assertEqual(self.ask("view", "DEMO-1"), 2, self.out)
        self.assertIn("--repo", self.err)
        self.assertIn("factory status DEMO-1", self.err)
        beta = self.home_in("beta", SPEC)
        self.assertEqual(self.ask("view", "DEMO-1"), 0, self.err)
        self.assertEqual(norm(self.out.strip()), norm(os.path.join(beta, DOC)))

    def test_status_names_the_repo_in_every_command(self):
        home = self.home_in("beta", SPEC)
        self.home_in("alpha")
        self.assertEqual(self.ask("status", "DEMO-1"), 0, self.err)
        block = next(b for b in self.out.rstrip("\n").split("\n\n== ") if "beta:" in b.split("\n")[0])
        self.assertTrue(block.lstrip("= ").startswith(f"beta: {home}\n"), self.out)
        self.assertIn("factory approve --repo beta DEMO-1", block)
        self.assertEqual(self.ask("approve", "--repo", "beta", "--yes", "DEMO-1"), 0, self.err)
        self.assertEqual(self.ask("status", "DEMO-1"), 0, self.err)
        self.assertIn(f"== beta: {home}\n", self.out)
        self.assertIn("factory build --repo beta DEMO-1", self.out)
        whole = self.out
        self.assertEqual(self.ask("status", "--repo", "beta", "DEMO-1"), 0, self.err)
        self.assertNotIn("DEMO-1: beta", self.err)
        text = whole.split(f"== beta: {home}\n", 1)[1].split("\n\n== ", 1)[0].rstrip("\n")
        self.assertEqual(self.out, text + "\n")
        self.assertEqual(self.ask("status", "--repo", "alpha", "DEMO-1"), 2, self.out)

    def test_refuses_a_repo_option_that_cannot_be_used(self):
        before = self.everything(), self.repos_state()
        self.assertEqual(self.ask("view", "--repo", "alpha", "DEMO-1", cwd=self.folder("alpha")), 2)
        self.assertIn("workspace", self.err)
        nowhere = os.path.join(self.tmp, "nowhere")
        os.makedirs(nowhere)
        self.assertEqual(self.ask("check", "--repo", "alpha", "DEMO-1", cwd=nowhere), 2)
        self.assertIn("is for a workspace", self.err)
        os.rmdir(nowhere)
        self.assertEqual(self.ask("view", "--repo", "gamma", "DEMO-1"), 2)
        self.assertIn("alpha, beta", self.err)
        self.assertEqual(self.ask("view", "DEMO-1", "--repo", "beta"), 2)    # no home, no spec: as in beta
        self.assertEqual(self.ask("check", DOC), 2)
        self.assertIn("ticket ID", self.err)
        self.assertEqual(self.ask("view", "--repo", "beta", DOC), 2)
        self.assertIn("ticket ID", self.err)
        self.assertEqual((self.everything(), self.repos_state()), before)

    def test_refuses_another_name_and_a_missing_folder(self):
        listed = self.listed()
        listed["beta"]["alsoCalled"] = ["b"]
        self.write(self.root, LIST, json.dumps({"version": 1, "repos": listed}))
        self.commit(self.root, "another name")
        self.assertEqual(self.ask("view", "--repo", "b", "DEMO-1"), 2)
        self.assertIn("alpha, beta", self.err)
        shutil.rmtree(self.folder("beta"))
        self.assertEqual(self.ask("view", "--repo", "beta", "DEMO-1"), 2)
        self.assertIn(f"factory repo add {self.url('beta')}", self.err)
        self.assertFalse(os.path.exists(self.folder("beta")))

    def test_a_repo_that_cannot_be_read_refuses(self):
        alpha = self.home_in("alpha", SPEC)
        self.write(alpha, ".factory/config.json", "{")
        self.home_in("beta", SPEC)
        self.assertEqual(self.ask("view", "DEMO-1"), 2, self.out)
        self.assertEqual(self.out, "")
        self.assertTrue(self.err.startswith("factory: alpha: "), self.err)
        self.assertIn("--repo", self.err)
        self.assertEqual(self.ask("view", "--repo", "beta", "DEMO-1"), 0, self.err)

    def test_no_home_with_repo_works_as_in_the_main_checkout(self):
        self.assertEqual(self.ask("approve", "--repo", "beta", "--yes", "DEMO-1"), 2)
        self.assertIn("factory start --repo beta DEMO-1", self.err)
        self.assertEqual(self.ask("build", "--repo", "beta", "DEMO-1"), 2)
        self.assertIn("factory start --repo beta DEMO-1", self.err)


class StartRepoTest(OneRepoCase):
    def test_creates_a_worktree_and_leaves_the_main_checkout(self):
        self.settings("beta", worktrees=False)
        before = self.mains(), self.state(self.root)
        self.assertEqual(self.ask("start", "--repo", "beta", "DEMO-1"), 0, self.err)
        home = os.path.join(self.worktrees("beta"), "demo-1")
        self.assertEqual(norm(self.out.strip()), norm(home))
        self.assertEqual(git(home, "symbolic-ref", "HEAD").stdout.strip(), "refs/heads/demo-1")
        self.assertEqual((self.mains(), self.state(self.root)), before)
        self.assertFalse(os.path.exists(self.worktrees("alpha")))
        self.assertEqual(self.ask("start", "--repo", "beta", "--worktree", "DEMO-1"), 0, self.err)
        self.assertIn("already started", self.err)

    def test_refuses_without_the_repo_and_with_no_worktree(self):
        before = self.repos_state(), self.everything()
        self.assertEqual(self.ask("start", "DEMO-1"), 2)
        self.assertIn("factory start --repo <name> DEMO-1", self.err)
        self.assertIn("alpha, beta", self.err)
        self.assertEqual(self.ask("start", "--repo", "beta", "--no-worktree", "DEMO-1"), 2)
        self.assertIn("--no-worktree", self.err)
        self.assertEqual((self.repos_state(), self.everything()), before)
        self.assertFalse(os.path.exists(self.worktrees("beta")))

    def test_designs_in_one_repo(self):
        before = self.subjects(), self.state(self.root), self.mains()
        code = self.design("--repo", "beta", "DEMO-1", "fix", "it", env={"FAKE_SESSION_EXIT": "3"})
        self.assertEqual(code, 3, self.err)
        found = self.session()
        home = os.path.join(self.worktrees("beta"), "demo-1")
        self.assertEqual(norm(found["cwd"]), norm(home))
        self.assertEqual(found["argv"], ["/x DEMO-1 fix it"])
        self.assertEqual((self.subjects(), self.state(self.root), self.mains()), before)
        self.assertFalse(os.path.exists(self.worktrees("alpha")))

    def test_design_refuses_no_worktree_and_names_start_with_the_repo(self):
        self.assertEqual(self.design("--repo", "beta", "--no-worktree", "DEMO-1"), 2)
        self.assertIsNone(self.session())
        self.assertEqual(self.design("--worktree", "DEMO-1"), 2)
        self.assertIn("factory start --repo <name> DEMO-1", self.err)
        self.assertIsNone(self.session())


if __name__ == "__main__":
    unittest.main()
