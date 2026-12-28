"""Tests for viewer.py and `factory view`: the spec opens in the person's viewer. No test starts a real
viewer or depends on the desktop of the machine: each sets FACTORY_VIEWER, DISPLAY, WAYLAND_DISPLAY and
SSH_CONNECTION itself, and the viewer is fake_session.py, a short `sys.executable -c` program or a mock.
Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import against_repo, cli, viewer  # noqa: E402
from factory.common import FactoryError, git, read_json  # noqa: E402
from test_approval import APPROVAL, DOC as FIXTURE_DOC, FixtureCase, Terminal  # noqa: E402
from test_factory import DOC, SPEC  # noqa: E402
from test_ticket import TicketCase, norm  # noqa: E402

FAKE = os.path.join(HERE, "fake_session.py")
DOC_2 = "docs/specs/demo/demo-1-thing.v2.md"
DESKTOP = ("DISPLAY", "WAYLAND_DISPLAY", "SSH_CONNECTION")
QUESTION = "Approve this spec? Nothing can change it afterwards."


def quoted(*argv):
    """A setting that runs these arguments, on any system."""
    return " ".join(f'"{arg}"' for arg in argv)


def program(name):
    """The program as viewer.show starts it."""
    return shutil.which(name) or name


class EnvCase(unittest.TestCase):
    """Without FACTORY_VIEWER and without a desktop, until a test sets them."""
    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        for name in (viewer.SETTING, *DESKTOP):
            os.environ.pop(name, None)

    def platform(self, name):
        patch = mock.patch("factory.viewer._platform", return_value=name)
        patch.start()
        self.addCleanup(patch.stop)

    def terminal(self, yes):
        patch = mock.patch("factory.session.interactive", return_value=yes)
        patch.start()
        self.addCleanup(patch.stop)


class FakePopen:
    """Records how a program was started, and ends with `code` at once."""
    started = []
    code = 0

    def __init__(self, argv, **options):
        FakePopen.started.append((argv, options))

    def wait(self, timeout=None):
        return FakePopen.code


class ViewerTest(EnvCase):
    def setUp(self):
        super().setUp()
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="factory-test-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.path = os.path.join(self.home, "a spec.v1.md")
        self.log = os.path.join(self.home, "viewer.json")
        os.environ["FAKE_SESSION_LOG"] = self.log
        FakePopen.started, FakePopen.code = [], 0

    def fake_popen(self):
        patch = mock.patch("factory.viewer.subprocess.Popen", FakePopen)
        patch.start()
        self.addCleanup(patch.stop)

    def raises(self, message, start=False):
        with self.assertRaises(FactoryError) as caught:
            viewer.show(self.path, self.home)
        if start:
            self.assertTrue(str(caught.exception).startswith(message), caught.exception)
        else:
            self.assertEqual(str(caught.exception), message)

    # --- command ---------------------------------------------------------------------------

    def test_command_splits_and_places_the_path(self):
        path = "/a b/c.md"
        for windows in (False, True):
            with self.subTest(windows=windows):
                self.assertEqual(viewer.command("code", path, windows), ["code", path])
                self.assertEqual(viewer.command("open -a Obsidian {path}", path, windows),
                                 ["open", "-a", "Obsidian", path])
                self.assertEqual(viewer.command('"my viewer" --file={path}', path, windows),
                                 ["my viewer", f"--file={path}"])
                self.assertEqual(viewer.command("v {path} --again={path}", path, windows),
                                 ["v", path, f"--again={path}"])
                self.assertEqual(viewer.command("less # not a comment", path, windows),
                                 ["less", "#", "not", "a", "comment", path])
                self.assertEqual(viewer.command("~/v $HOME", path, windows), ["~/v", "$HOME", path])

    def test_command_keeps_backslashes_on_windows(self):
        path = "C:\\a b\\c.md"
        self.assertEqual(viewer.command('"C:\\Program Files\\x.exe" {path}', path, True),
                         ["C:\\Program Files\\x.exe", path])
        self.assertEqual(viewer.command("C:\\x\\v.exe", path, True), ["C:\\x\\v.exe", path])

    def test_command_refuses_an_open_quote(self):
        for windows in (False, True):
            with self.subTest(windows=windows), self.assertRaises(FactoryError) as caught:
                viewer.command('less "x', "/p.md", windows)
            self.assertEqual(str(caught.exception), "FACTORY_VIEWER is not a usable command: No closing quotation")

    # --- has_desktop -----------------------------------------------------------------------

    def test_has_desktop(self):
        self.assertFalse(viewer.has_desktop("linux", {}))
        self.assertFalse(viewer.has_desktop("linux", {"DISPLAY": "", "WAYLAND_DISPLAY": "", "SSH_CONNECTION": "x"}))
        self.assertTrue(viewer.has_desktop("linux", {"DISPLAY": ":0"}))
        self.assertTrue(viewer.has_desktop("linux", {"WAYLAND_DISPLAY": "wayland-0", "SSH_CONNECTION": "x"}))
        self.assertFalse(viewer.has_desktop("freebsd", {}))
        self.assertTrue(viewer.has_desktop("freebsd", {"DISPLAY": ":0"}))
        for platform in ("darwin", "win32"):
            with self.subTest(platform):
                self.assertFalse(viewer.has_desktop(platform, {"SSH_CONNECTION": "1.2.3.4 5 6.7.8.9 22"}))
                self.assertTrue(viewer.has_desktop(platform, {}))
                self.assertTrue(viewer.has_desktop(platform, {"SSH_CONNECTION": ""}))

    # --- the system's program --------------------------------------------------------------

    def test_system_program_on_linux_and_macos(self):
        self.fake_popen()
        self.terminal(True)     # the system's program never takes the terminal
        for setting in (None, "  \t"):
            for platform, name, env in (("linux", "xdg-open", {"WAYLAND_DISPLAY": "w"}), ("darwin", "open", {})):
                with self.subTest(setting=setting, platform=platform), mock.patch.dict(os.environ, env):
                    if setting is not None:
                        os.environ[viewer.SETTING] = setting
                    self.platform(platform)
                    FakePopen.started = []
                    with mock.patch("factory.viewer.shutil.which", return_value=None):
                        self.assertEqual(viewer.show(self.path, self.home), viewer.SYSTEM)
                    (argv, options), = FakePopen.started
                    self.assertEqual(argv, [name, self.path])
                    self.assertEqual(options, {"cwd": self.home, "stdin": subprocess.DEVNULL,
                                               "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                                               "start_new_session": True})

    def test_system_program_on_windows(self):
        self.fake_popen()
        self.platform("win32")
        with mock.patch("factory.viewer.os.startfile", create=True) as startfile:
            self.assertEqual(viewer.show(self.path, self.home), viewer.SYSTEM)
            startfile.assert_called_once_with(self.path)
            startfile.side_effect = OSError("no program for .md")
            self.raises(f"cannot open {self.path}: no program for .md")
        self.assertEqual(FakePopen.started, [])

    def test_system_program_that_fails(self):
        self.fake_popen()
        self.platform("linux")
        os.environ["DISPLAY"] = ":0"
        FakePopen.code = 4
        with mock.patch("factory.viewer.shutil.which", return_value="/usr/bin/xdg-open"):
            self.raises("/usr/bin/xdg-open ended with exit code 4")

    def test_no_desktop_starts_nothing(self):
        self.fake_popen()
        for platform, env in (("linux", {"SSH_CONNECTION": ""}), ("darwin", {"SSH_CONNECTION": "x"}),
                              ("win32", {"SSH_CONNECTION": "x", "DISPLAY": ":0"})):
            with self.subTest(platform), mock.patch.dict(os.environ, env), \
                    mock.patch("factory.viewer.os.startfile", create=True) as startfile:
                self.platform(platform)
                self.assertEqual(viewer.show(self.path, self.home), viewer.NO_DESKTOP)
                startfile.assert_not_called()
        self.assertEqual(FakePopen.started, [])

    # --- the setting -----------------------------------------------------------------------

    def test_setting_in_a_terminal_waits_in_the_home(self):
        self.terminal(True)
        os.environ[viewer.SETTING] = quoted(sys.executable, FAKE) + " --file={path}"
        os.environ["FAKE_SESSION_WRITE"] = json.dumps({"wrote": "x"})
        self.assertEqual(viewer.show(self.path, self.home), viewer.OPENED)     # also without a desktop
        found = read_json(self.log)
        self.assertEqual(found["argv"], [f"--file={self.path}"])
        self.assertEqual(norm(found["cwd"]), norm(self.home))
        self.assertTrue(os.path.exists(os.path.join(self.home, "wrote")))     # it waited

    def test_setting_without_a_terminal(self):
        self.terminal(False)
        os.environ[viewer.SETTING] = quoted(sys.executable, FAKE)
        self.assertEqual(viewer.show(self.path, self.home), viewer.OPENED)
        deadline = time.time() + 10
        while not os.path.exists(self.log) and time.time() < deadline:
            time.sleep(0.05)
        found = read_json(self.log)
        self.assertEqual(found["argv"], [self.path])
        self.assertEqual(norm(found["cwd"]), norm(self.home))

    def test_setting_without_a_terminal_does_not_wait_for_a_viewer_that_stays(self):
        self.terminal(False)
        os.environ[viewer.SETTING] = quoted(sys.executable, "-c", "import time; time.sleep(60)")
        started = []
        real = subprocess.Popen

        def popen(*args, **options):
            started.append(real(*args, **options))
            return started[-1]

        with mock.patch("factory.viewer.WAIT", 0.3), mock.patch("factory.viewer.subprocess.Popen", popen):
            began = time.time()
            self.assertEqual(viewer.show(self.path, self.home), viewer.OPENED)
        child, = started
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.assertLess(time.time() - began, 30)
        self.assertIsNone(child.poll())

    def test_setting_that_ends_with_an_error(self):
        os.environ[viewer.SETTING] = quoted(sys.executable, FAKE)
        os.environ["FAKE_SESSION_EXIT"] = "3"
        for terminal in (True, False):
            with self.subTest(terminal=terminal):
                self.terminal(terminal)
                self.raises(f"{program(sys.executable)} ended with exit code 3")

    def test_setting_that_cannot_start(self):
        os.environ[viewer.SETTING] = "no-such-viewer-for-the-factory {path}"
        for terminal in (True, False):
            with self.subTest(terminal=terminal):
                self.terminal(terminal)
                self.raises("cannot start no-such-viewer-for-the-factory: ", start=True)

    def test_setting_with_an_open_quote(self):
        self.fake_popen()
        os.environ[viewer.SETTING] = 'less "x'
        self.raises("FACTORY_VIEWER is not a usable command: No closing quotation")
        self.assertEqual(FakePopen.started, [])


class ViewTest(EnvCase, TicketCase):
    """`factory view` in a repo with worktrees. The viewer is fake_session.py, in a terminal."""
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "viewer.json")
        os.environ["FAKE_SESSION_LOG"] = self.log
        os.environ[viewer.SETTING] = quoted(sys.executable, FAKE)
        self.terminal(True)

    def view(self, *args, cwd=None):
        """`factory view`; sets self.out (standard output) and self.err."""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        os.chdir(cwd or self.root)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(["view", *args])
        finally:
            os.chdir(self.root)
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code

    def opened(self):
        """The file that the viewer was started with, or None."""
        if not os.path.exists(self.log):
            return None
        found = read_json(self.log)
        os.remove(self.log)
        return found["argv"]

    def assertOpens(self, path, *args, cwd=None):
        self.assertEqual(self.view(*args, cwd=cwd), 0, self.err)
        self.assertEqual(self.out, path + "\n")
        self.assertTrue(os.path.isabs(self.out.strip()))
        self.assertEqual(self.opened(), [path])
        self.assertEqual(self.err, viewer.OPENED + "\n")

    def assertRefuses(self, *lines):
        self.assertEqual(self.view("DEMO-1"), 2)
        self.assertEqual(self.out, "")
        self.assertEqual(self.err, "factory: " + "\n".join(lines) + "\n")
        self.assertIsNone(self.opened())

    def on_branch(self, branch, start, files):
        """Commits files on a branch, without a checkout of it."""
        git(self.root, "switch", "-q", "-c", branch, start)
        for path, text in files.items():
            self.write(path, text)
        self.commit(branch)
        git(self.root, "switch", "-q", "main")

    def test_the_highest_version_in_the_worktree_from_the_main_checkout(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        self.write_in(self.home, DOC_2, "a draft that cannot be parsed\n")
        before = self.state(self.root), self.state(self.home), self.branches()
        self.assertOpens(os.path.join(self.home, os.path.normpath(DOC_2)), "DEMO-1")
        self.assertOpens(os.path.join(self.home, os.path.normpath(DOC_2)), "demo-1", cwd=self.home)
        self.assertEqual((self.state(self.root), self.state(self.home), self.branches()), before)

    def test_without_a_home_the_spec_of_this_checkout(self):
        self.write(DOC, SPEC)
        self.assertOpens(os.path.join(self.root, os.path.normpath(DOC)), "DEMO-1")

    def test_only_another_branch_has_the_spec(self):
        self.on_branch("demo-1", "main", {DOC: SPEC})
        before = self.state(self.root), self.branches(), self.worktrees()
        self.assertRefuses("Version 1 of DEMO-1 is on another branch: demo-1", "Go on there: factory start DEMO-1")
        self.assertEqual((self.state(self.root), self.branches(), self.worktrees()), before)

    def test_a_higher_version_on_another_branch(self):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, SPEC)
        git(self.home, "add", "-A")
        git(self.home, "commit", "-q", "-m", "version 1")
        self.on_branch("demo-1-v2", "demo-1", {DOC_2: SPEC.replace("version: 1", "version: 2")})
        self.assertRefuses("Version 2 of DEMO-1 is on another branch: demo-1-v2", "Go on there.")
        lower = os.path.join(self.home, os.path.normpath(DOC))
        self.assertOpens(lower, lower)
        self.assertOpens(lower, DOC, cwd=self.home)

    def test_a_newer_build_on_another_branch_does_not_matter(self):
        self.write(DOC, SPEC)
        self.commit("version 1")
        self.on_branch("other", "main", {"docs/builds/demo-1-v1-20261228T104034955088Z.md": "a report\n"})
        self.assertOpens(os.path.join(self.root, os.path.normpath(DOC)), "DEMO-1")

    def test_no_spec_and_an_invalid_id(self):
        self.assertEqual(self.view("DEMO-1"), 2)
        self.assertIn("factory: no spec found for DEMO-1", self.err)
        self.assertEqual(self.view("nonsense"), 2)
        self.assertIn("factory: nonsense is neither a path to a .md file nor an ID like WF-14", self.err)
        self.assertEqual(self.out, "")
        self.assertIsNone(self.opened())

    def test_a_viewer_that_fails(self):
        self.write(DOC, SPEC)
        os.environ["FAKE_SESSION_EXIT"] = "3"
        path = os.path.join(self.root, os.path.normpath(DOC))
        self.assertEqual(self.view("DEMO-1"), 2)
        self.assertEqual(self.out, path + "\n")
        self.assertEqual(self.err, f"factory: {program(sys.executable)} ended with exit code 3\n")
        self.assertEqual(self.opened(), [path])

    def test_no_desktop(self):
        self.write(DOC, SPEC)
        del os.environ[viewer.SETTING]
        self.platform("linux")
        self.assertEqual(self.view("DEMO-1"), 0, self.err)
        self.assertEqual(self.out, os.path.join(self.root, os.path.normpath(DOC)) + "\n")
        self.assertEqual(self.err, viewer.NO_DESKTOP + "\n")
        self.assertIsNone(self.opened())


class ApproveTest(EnvCase, FixtureCase):
    """`o` at the last question of `factory approve`. The viewer is fake_session.py, in a terminal."""
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "viewer.json")
        os.environ["FAKE_SESSION_LOG"] = self.log
        os.environ[viewer.SETTING] = quoted(sys.executable, FAKE)
        self.terminal(True)
        self.path = os.path.join(self.root, os.path.normpath(FIXTURE_DOC))
        patch = mock.patch("factory.approval.against_repo.baseline", side_effect=against_repo.baseline)
        self.baseline = patch.start()
        self.addCleanup(patch.stop)

    def opened(self):
        """How often the viewer was started with the spec."""
        if not os.path.exists(self.log):
            return 0
        found = read_json(self.log)
        os.remove(self.log)
        self.assertEqual(found["argv"], [self.path])
        return 1

    def test_o_opens_the_spec_and_asks_again(self):
        terminal = Terminal("y", "o", "y", before={3: lambda: self.assertEqual(self.opened(), 1)})
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 3)
        self.assertEqual(self.baseline.call_count, 1)
        offer = f"{QUESTION} [y/N, d for details, o to open it] "
        self.assertIn(f"{offer}{self.path}\n{viewer.OPENED}\n\n{offer}Approved: {APPROVAL}\n", self.out)
        self.assertTrue(self.exists(APPROVAL))

    def test_o_after_the_details_and_capital_o(self):
        terminal = Terminal("y", "d", "O", "y")
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 4)
        self.assertEqual(self.opened(), 1)
        self.assertEqual(self.baseline.call_count, 1)
        offer = f"{QUESTION} [y/N, o to open it] "
        self.assertIn(f"{offer}{self.path}\n{viewer.OPENED}\n\n{offer}Approved: ", self.out)
        self.assertEqual(self.out.count("d for details"), 1)
        self.assertEqual(self.out.count("Files:"), 1)

    def test_a_viewer_that_fails_each_time(self):
        os.environ["FAKE_SESSION_EXIT"] = "3"
        terminal = Terminal("y", "o", "o", "n")
        self.assertEqual(self.approve(stdin=terminal), 1)
        self.assertEqual(terminal.asked, 4)
        failed = f"{self.path}\nCould not open it: {program(sys.executable)} ended with exit code 3\n\n{QUESTION}"
        self.assertEqual(self.out.count(failed), 2, self.out)
        self.assertIn("The spec is not approved.", self.out)
        self.assertFalse(self.exists(APPROVAL))

    def test_no_desktop(self):
        del os.environ[viewer.SETTING]
        self.platform("linux")
        terminal = Terminal("y", "o", "y")
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertIn(f"{self.path}\n{viewer.NO_DESKTOP}\n\n{QUESTION}", self.out)
        self.assertEqual(self.opened(), 0)

    def test_a_spec_changed_in_the_viewer_is_not_approved(self):
        os.environ[viewer.SETTING] = quoted(sys.executable, "-c",
                                            "import sys; open(sys.argv[1], 'a').write('An edit.\\n')")
        terminal = Terminal("y", "o", "y")
        self.assertEqual(self.approve(stdin=terminal), 2)
        self.assertTrue(self.read(FIXTURE_DOC).endswith("An edit.\n"))
        self.assertIn(f"{FIXTURE_DOC} changed meanwhile; nothing is approved. Run approve again", self.err)
        self.assertFalse(self.exists(APPROVAL))

    def test_run_them_now_does_not_offer_o(self):
        terminal = Terminal("o")
        self.assertEqual(self.approve(stdin=terminal), 1)
        self.assertIn("Run them now? [y/N] Nothing was run", self.out)
        self.assertNotIn("o to open it", self.out)
        self.assertEqual(self.opened(), 0)
        self.assertEqual(self.baseline.call_count, 0)


if __name__ == "__main__":
    unittest.main()
