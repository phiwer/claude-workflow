"""Tests for design.py: `factory design` starts the session in the ticket's home. A stand-in session,
fake_session.py, records what it was started with. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import signal
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import cli, design, status, workflow  # noqa: E402
from factory.common import FactoryError, read_json  # noqa: E402
from test_factory import DOC, GUARDRAILS, SPEC  # noqa: E402
from test_ticket import TicketCase, norm  # noqa: E402

SESSION = [sys.executable, os.path.join(HERE, "fake_session.py"), "{ticket}", "/x {ticket} {description}"]
POSIX = os.name == "posix"


class DesignCase(TicketCase):
    """TicketCase with a committed design command that runs fake_session.py."""
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "session.json")
        patch = mock.patch.dict(os.environ, {"FAKE_SESSION_LOG": self.log})
        patch.start()
        self.addCleanup(patch.stop)
        self.configure(SESSION)

    def configure(self, argv, commit=True):
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        config["design"] = {"command": argv}
        self.write(".factory/config.json", json.dumps(config))
        if commit:
            self.commit("design command")

    def design(self, *args, cwd=None, env=None, interactive=True):
        """`factory design`; sets self.out (standard output) and self.err."""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with mock.patch.dict(os.environ, env or {}), \
                mock.patch("factory.design.interactive", return_value=interactive), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            os.chdir(cwd or self.root)
            try:
                code = cli.main(["design", *args])
            finally:
                os.chdir(self.root)
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code

    def session(self):
        """What the session was started with, or None when it did not run."""
        if not os.path.exists(self.log):
            return None
        found = read_json(self.log)
        os.remove(self.log)
        return found

    def spec_in_home(self, text=SPEC):
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, DOC, text)

    def described(self):
        return status.describe(self.home, workflow.load_config(self.home), "DEMO-1", self.root)


class LaunchTest(DesignCase):
    def test_launch_creates_the_home_and_runs_there(self):
        self.assertEqual(self.design("DEMO-1", "fix", "the", "thing"), 0, self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())
        self.assertIn("refs/heads/demo-1", self.branches())
        found = self.session()
        self.assertSamePath(found["cwd"], self.home)
        self.assertEqual(found["argv"], ["DEMO-1", "/x DEMO-1 fix the thing"])
        self.assertIn("on a new branch demo-1", self.err)

    def test_launch_arguments_as_text(self):
        self.assertEqual(self.design("demo-1", "fix", 'the $thing; "x"'), 0, self.err)
        self.assertEqual(self.session()["argv"], ["DEMO-1", '/x DEMO-1 fix the $thing; "x"'])
        self.assertEqual(self.design("demo-1"), 0, self.err)
        self.assertEqual(self.session()["argv"], ["DEMO-1", "/x DEMO-1"])

    def test_launch_in_the_existing_home(self):
        self.assertEqual(self.start(), 0, self.err)
        trees, branches = self.worktrees(), self.branches()
        for cwd in (self.root, self.home):
            with self.subTest(cwd):
                self.assertEqual(self.design("DEMO-1", cwd=cwd), 0, self.err)
                self.assertSamePath(self.session()["cwd"], self.home)
                self.assertIn("already started", self.err)
                self.assertEqual((self.worktrees(), self.branches()), (trees, branches))


class ConfigTest(DesignCase):
    def test_config_default_command(self):
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        del config["design"]
        self.write(".factory/config.json", json.dumps(config))
        config = workflow.load_config(self.root)
        self.assertEqual(design.command(config, "DEMO-1", "fix it"), ["claude", "/phiwer:wf-design DEMO-1 fix it"])
        self.assertEqual(design.command(config, "demo-1", ""), ["claude", "/phiwer:wf-design DEMO-1"])

    def test_config_placeholders_in_order(self):
        config = {"design": {"command": ["a {ticket}", " {description} ", "{x}"]}}
        self.assertEqual(design.command(config, "DEMO-1", "{ticket} {y}"), ["a DEMO-1", "{ticket} {y}", "{x}"])

    def test_config_folders_in_a_code_repo(self):
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        config["design"] = {"command": SESSION[:2] + ["{folders}"] + SESSION[2:], "folder": "--add-dir={folder}"}
        self.write(".factory/config.json", json.dumps(config))
        self.commit("folders")
        self.assertEqual(self.design("DEMO-1", "fix"), 0, self.err)
        self.assertEqual(self.session()["argv"], ["DEMO-1", "/x DEMO-1 fix"])
        self.assertNotIn("access", self.err)
        config = {"design": {"command": ["a", "{folders}", "x{folders}", "{ticket}"], "folder": "-d={folder}"}}
        self.assertEqual(design.command(config, "DEMO-1", "", ("/a", "/b")),
                         ["a", "-d=/a", "-d=/b", "x{folders}", "DEMO-1"])
        self.assertEqual(design.command({"design": {"command": ["a", "{folders}"]}}, "DEMO-1", "", ("/a",)), ["a"])

    def test_config_invalid_design(self):
        for value in ({"command": []}, {"command": "claude"}, {"command": ["claude"], "adapter": "claude"}, {}):
            with self.subTest(value):
                self.configure(value, commit=False)
                with self.assertRaises(FactoryError):
                    workflow.load_config(self.root)

    def test_config_replaces_the_default_whole(self):
        self.configure(["other", "{ticket}"], commit=False)
        self.assertEqual(workflow.load_config(self.root)["design"], {"command": ["other", "{ticket}"]})


class ExitTest(DesignCase):
    def test_exit_with_the_sessions_code_and_print_the_status(self):
        self.spec_in_home()
        for code in (0, 3):
            with self.subTest(code):
                self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_EXIT": str(code)}), code, self.err)
                self.assertIn(self.described(), self.out)

    @unittest.skipUnless(POSIX, "signals")
    def test_exit_killed_by_sigterm(self):
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_SIGNAL": str(int(signal.SIGTERM))}), 143)

    def test_exit_with_the_sessions_code_when_files_cannot_be_read(self):
        self.spec_in_home()
        for name in ("status.describe", "contract.find", "approval.load"):
            for error in (OSError("unreadable"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "unreadable")):
                with self.subTest(name, error=error), mock.patch(f"factory.design.{name}", side_effect=error):
                    self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_EXIT": "3"}), 3, self.err)
                    self.assertIn(f"factory: {error}", self.err)

    def test_exit_without_a_spec(self):
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_EXIT": "4"}), 4, self.err)
        with self.assertRaises(FactoryError) as caught:
            self.described()
        self.assertIn(f"factory: {caught.exception}", self.err)


class RefuseTest(DesignCase):
    def test_refuse_without_a_terminal(self):
        before = (self.worktrees(), self.branches())
        self.assertEqual(self.design("DEMO-1", interactive=False), 2)
        self.assertIn("factory start DEMO-1", self.err)
        self.assertEqual((self.worktrees(), self.branches()), before)
        self.assertIsNone(self.session())

    def test_refuse_a_bad_id_and_an_uncommitted_config(self):
        self.assertEqual(self.design("DEMO"), 2)
        self.assertIn("is not an ID like WF-14", self.err)
        self.assertIsNone(self.session())
        self.configure(SESSION + ["more"], commit=False)
        self.assertEqual(self.design("DEMO-1"), 2)
        self.assertIn("uncommitted changes", self.err)
        self.assertIsNone(self.session())

    def test_refuse_a_missing_program(self):
        self.configure(["no-such-program-of-the-factory", "{ticket}"])
        self.assertEqual(self.design("DEMO-1"), 2)
        self.assertIn("factory: cannot start no-such-program-of-the-factory", self.err)
        self.assertIn((norm(self.home), "demo-1"), self.worktrees())

    def test_refuse_restores_sigint_when_popen_fails(self):
        self.configure(["no-such-program-of-the-factory"])
        before = signal.getsignal(signal.SIGINT)
        self.assertEqual(self.design("DEMO-1"), 2)
        self.assertIs(signal.getsignal(signal.SIGINT), before)


class SigintTest(DesignCase):
    @unittest.skipUnless(POSIX, "signals")
    def test_sigint_leaves_the_factory_alive(self):
        self.spec_in_home()
        before = signal.getsignal(signal.SIGINT)
        self.assertEqual(self.design("DEMO-1", env={"FAKE_SESSION_SIGINT": "1"}), 0, self.err)
        self.assertIsNotNone(self.session())
        self.assertIn(self.described(), self.out)
        self.assertIs(signal.getsignal(signal.SIGINT), before)

    @unittest.skipUnless(POSIX, "signals")
    def test_sigint_is_not_ignored_in_the_session(self):
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertIs(self.session()["sigint_ignored"], False)


class ValidateTest(DesignCase):
    def use_check(self, run):
        guardrails = dict(GUARDRAILS, checks=[{"id": "no-bad", "run": run}])
        self.write(".factory/guardrails.json", json.dumps(guardrails))
        self.commit("guardrails")

    def test_validate_a_valid_spec_without_its_checks(self):
        self.use_check("echo ran > ran.txt")
        self.spec_in_home()
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        line = f"{DOC} is a valid build input; its checks run in factory approve"
        self.assertIn(self.described() + "\n" + line, self.out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "ran.txt")))
        self.assertNotIn("factory: ", self.err)

    def test_validate_a_spec_with_a_problem(self):
        self.spec_in_home(SPEC.replace("- covers: None\n", ""))
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertIn("factory: ", self.err)
        self.assertIn("covers", self.err)
        self.assertNotIn("is a valid build input", self.out)

    def test_validate_nothing_when_approved_or_missing(self):
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertNotIn("is a valid build input", self.out)
        self.assertEqual(self.err.count("factory: "), 1, self.err)     # only the status's message
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(self.run_in(self.home, "approve", "DEMO-1", "--yes"), 0, self.output)
        self.assertEqual(self.design("DEMO-1"), 0, self.err)
        self.assertNotIn("is a valid build input", self.out)
        self.assertNotIn("factory: ", self.err)


if __name__ == "__main__":
    unittest.main()
