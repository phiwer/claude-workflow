"""Tests for close_session.py: `factory close` runs the close session in the ticket's home, checks the
record afterwards and commits it. A stand-in session, fake_session.py, records what it was started with,
and writes or commits what a test asks it to. A build is imitated by committing its files and a report.
The names start with the check that runs them. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import re
import shlex
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, REPO]

from factory import close, close_session, cli, workflow  # noqa: E402
from factory.common import FactoryError, git, read_json  # noqa: E402
from test_close import HEADER, LEDGER, MANUAL, RECORD, RUNS, SPEC  # noqa: E402
from test_factory import APPROVAL, DOC  # noqa: E402
from test_ticket import TicketCase  # noqa: E402

SESSION = [sys.executable, os.path.join(HERE, "fake_session.py"), "{ticket}", "{prompt_file}"]
PROMPT = ".factory/runs/DEMO-1/close/prompt.md"
JIRA = ".factory/runs/DEMO-1/close/jira.md"
COMPLETE = ("---\ntype: Close Record\nclose_format: 1\nid: DEMO-1\nversion: 1\n---\n\n"
            "# Close of DEMO-1 version 1: A thing: small\n\n"
            f"## Manual criteria\n{MANUAL}\n\n## After the build\nNone\n\n"
            "## Earlier specs\nNone\n\n## Retrospective\nIt went well.\n")


class CloseSessionCase(TicketCase):
    """A ticket with its home in a worktree, a passed build there, and a close command that runs
    fake_session.py. The main checkout stays on main."""
    def setUp(self):
        super().setUp()
        self.log = os.path.join(self.tmp, "session.json")
        patch = mock.patch.dict(os.environ, {"FAKE_SESSION_LOG": self.log})
        patch.start()
        self.addCleanup(patch.stop)
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        config["close"] = {"command": SESSION}
        self.write(".factory/config.json", json.dumps(config))
        self.commit("close command")
        self.assertEqual(self.start(), 0, self.err)
        self.write_in(self.home, "seed.txt", "oldname\n")
        self.commit_in("seed")
        self.write_in(self.home, DOC, SPEC)
        self.assertEqual(self.run_in(self.home, "approve", "DEMO-1", "--yes"), 0, self.output)
        self.write_in(self.home, "a.txt", "1")
        self.write_in(self.home, "seed.txt", "x\n")
        self.commit_in(f"DEMO-1 Add a\n\nFactory-Run: {RUNS[1]}")

    def commit_in(self, message):
        git(self.home, "add", "-A")
        git(self.home, "commit", "-q", "-m", message)

    def sha(self, rev="HEAD"):
        return git(self.home, "rev-parse", rev).stdout.strip()

    def report(self):
        """The committed report of a passed build of what is in HEAD."""
        digest = read_json(os.path.join(self.home, APPROVAL))["spec"]["sha256"]
        path = f"docs/builds/demo-1-v1-{RUNS[1]}.md"
        self.write_in(self.home, path, f'---\ntype: Build Report\nid: DEMO-1\nversion: 1\nsha256: "{digest}"\n'
                                       f'result: passed\nreview: clean\nchecks: pass\nbase: "{self.sha("HEAD~1")}"\n'
                                       f'head: "{self.sha()}"\nrun: {RUNS[1]}\ncost_usd: 1.25\n---\n\n# Build\n')
        self.commit_in(f"DEMO-1 Record build result\n\nFactory-Run: {RUNS[1]}\n")
        return path

    def read_in(self, rel):
        with open(os.path.join(self.home, rel), encoding="utf-8") as handle:
            return handle.read()

    def close(self, *args, cwd=None, env=None, interactive=True):
        """`factory close`; sets self.out (standard output) and self.err."""
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with mock.patch.dict(os.environ, env or {}), \
                mock.patch("factory.close_session.interactive", return_value=interactive), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            os.chdir(cwd or self.root)
            try:
                code = cli.main(["close", *args])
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

    def home_status(self):
        return git(self.home, "status", "--porcelain").stdout

    @staticmethod
    def writes(files):
        return {"FAKE_SESSION_WRITE": json.dumps(files)}


class FlowTest(CloseSessionCase):
    def setUp(self):
        super().setUp()
        self.report()

    def test_flow_the_skeleton_then_the_session_in_the_home(self):
        tip = self.sha()
        self.assertEqual(self.close("DEMO-1", env={"FAKE_SESSION_SEE": json.dumps([RECORD])}), 1, self.err)
        found = self.session()
        self.assertSamePath(found["cwd"], self.home)
        self.assertEqual(found["argv"], ["DEMO-1", PROMPT])
        self.assertEqual(found["seen"], {RECORD: True})
        self.assertIn(f"Close record: {RECORD}\n", self.out)
        self.assertEqual(self.sha(), tip)
        self.assertEqual(self.close("demo-1", cwd=self.home), 1, self.err)
        self.assertSamePath(self.session()["cwd"], self.home)
        self.assertNotIn("Close record: ", self.out)

    def test_flow_a_filled_in_record_is_committed(self):
        self.write_in(self.home, LEDGER, HEADER + "t,DEMO-1,wf-close,u,5,phase\n")
        self.assertEqual(self.close("DEMO-1", env=self.writes({RECORD: COMPLETE})), 0, self.err)
        self.assertIsNotNone(self.session())
        self.assertEqual(git(self.home, "log", "-1", "--format=%B").stdout.strip(),
                         "DEMO-1 Close version 1\n\nFactory-Close: DEMO-1 v1")
        self.assertEqual(git(self.home, "show", "--format=", "--name-only", "HEAD").stdout.split(), [RECORD, LEDGER])
        self.assertIn(close.GENERATED, git(self.home, "show", f"HEAD:{RECORD}").stdout)
        self.assertEqual(self.home_status(), "")
        spec = {"id": "DEMO-1", "version": 1}
        self.assertEqual(self.out, f"Close record: {RECORD}\n{RECORD} is complete\n"
                                   f"Committed 2 files as {self.sha()[:10]}\n\n"
                                   f"{close_session.after_merge(self.home, spec)}\n")
        self.assertEqual(self.err, "")

    def test_flow_an_incomplete_record(self):
        tip = self.sha()
        self.write_in(self.home, "stray.txt", "x")
        self.assertEqual(self.close("DEMO-1"), 1, self.err)
        self.assertIn(f"{RECORD}:11: Manual criteria: AC3 is [?]", self.err)
        self.assertIn("Retrospective: the section is empty", self.err)
        self.assertIn("uncommitted: stray.txt", self.err)
        self.assertTrue(self.err.endswith("\nGo on with: factory close DEMO-1\n"), self.err)
        self.assertEqual(self.sha(), tip)
        self.assertNotIn("is complete", self.out)

    def test_flow_the_session_exits_with_3(self):
        env = dict(self.writes({RECORD: COMPLETE}), FAKE_SESSION_EXIT="3")
        self.assertEqual(self.close("DEMO-1", env=env), 0, self.err)
        self.assertEqual(self.err, "the session exited with 3\n")
        self.assertIn("Close version 1", git(self.home, "log", "-1", "--format=%s").stdout)

    def test_flow_a_complete_record_needs_no_session(self):
        self.write_in(self.home, RECORD, COMPLETE)
        self.assertEqual(self.close("DEMO-1"), 0, self.err)
        self.assertIsNone(self.session())
        tip = self.sha()
        self.assertIn(f"{RECORD} is complete\nCommitted 1 file as {tip[:10]}\n\n", self.out)
        self.assertEqual(self.home_status(), "")
        self.assertEqual(self.close("DEMO-1"), 0, self.err)
        self.assertIsNone(self.session())
        self.assertEqual(self.sha(), tip)
        self.assertNotIn("Committed", self.out)
        self.assertTrue(self.out.startswith(f"{RECORD} is complete\n\nDEMO-1 version 1 is closed on demo-1"), self.out)
        self.assertEqual(self.close("DEMO-1", "--force"), 0, self.err)
        self.assertIsNotNone(self.session())
        self.assertEqual(self.sha(), tip)
        self.assertEqual(self.home_status(), "")

    def test_flow_the_session_commits_rules(self):
        env = dict(self.writes({RECORD: COMPLETE}), FAKE_SESSION_COMMIT=json.dumps(
            {"message": "DEMO-1 Rules\n\nFactory-Close: DEMO-1 v1", "files": {"CLAUDE.md": "rules\n"}}))
        self.assertEqual(self.close("DEMO-1", env=env), 0, self.err)
        self.assertEqual(git(self.home, "log", "-2", "--format=%s").stdout.split("\n")[:2],
                         ["DEMO-1 Close version 1", "DEMO-1 Rules"])
        text = self.read_in(RECORD)
        self.assertIn("- commits after the build: None\n", text)
        self.assertIn("- verified again: no\n", text)
        self.assertEqual(self.home_status(), "")

    def test_flow_git_refuses_the_commit(self):
        hook = os.path.join(self.root, ".git", "hooks", "pre-commit")
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\necho no commits today >&2\nexit 1\n")
        os.chmod(hook, 0o755)
        tip = self.sha()
        self.assertEqual(self.close("DEMO-1", env=self.writes({RECORD: COMPLETE})), 2, self.err)
        self.assertIn("factory: git commit failed: no commits today", self.err)
        self.assertEqual(self.sha(), tip)
        self.assertIn(close.GENERATED, self.read_in(RECORD))
        self.assertIsNotNone(self.session())
        os.remove(hook)
        self.assertEqual(self.close("DEMO-1"), 0, self.err)
        self.assertIsNone(self.session())
        self.assertIn("Committed 1 file as ", self.out)

    def test_flow_a_path_counts_for_its_id(self):
        self.assertEqual(self.close(os.path.join("elsewhere", os.path.basename(DOC)),
                                    env=self.writes({RECORD: COMPLETE})), 0, self.err)
        self.assertSamePath(self.session()["cwd"], self.home)


class RefuseTest(CloseSessionCase):
    def refused(self, *args, expected=(), interactive=True, env=None):
        tip = self.sha()
        self.assertEqual(self.close(*args, interactive=interactive, env=env), 2, self.err)
        self.assertTrue(self.err.startswith("factory: "), self.err)
        for text in expected:
            self.assertIn(text, self.err)
        self.assertIsNone(self.session())
        self.assertEqual(self.sha(), tip)

    def test_refuse_without_a_terminal(self):
        self.report()
        self.refused("DEMO-1", interactive=False, expected=("in a terminal", "factory close --record-only DEMO-1"))
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))

    def test_refuse_an_argument_without_an_id(self):
        self.refused("nonsense", expected=("factory: nonsense is not an ID like WF-14\n",))

    def test_refuse_without_a_home(self):
        self.refused("DEMO-2", expected=("DEMO-2 is not started", "factory start DEMO-2"))

    def test_refuse_without_a_committer_identity(self):
        self.report()
        git(self.root, "config", "--unset", "user.name")
        git(self.root, "config", "user.useConfigOnly", "true")
        names = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL")
        with mock.patch.dict(os.environ):
            for name in names:
                os.environ.pop(name, None)
            self.refused("DEMO-1", expected=("factory: close commits the close record, but git cannot commit here",))
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))

    def test_refuse_without_a_passed_build(self):
        self.refused("DEMO-1", expected=("DEMO-1 version 1 has no report of a passed build in docs/builds/\n"
                                         "Run: factory status DEMO-1\n",))
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))
        self.assertEqual(self.close("--record-only", "DEMO-1"), 2)
        self.assertEqual(self.err, "factory: DEMO-1 version 1 has no report of a passed build in docs/builds/\n")

    def test_refuse_a_program_that_does_not_exist(self):
        self.report()
        config = read_json(os.path.join(self.home, ".factory/config.json"))
        config["close"] = {"command": ["no-such-close-session", "{prompt_file}"]}
        self.write_in(self.home, ".factory/config.json", json.dumps(config))
        self.commit_in("another close command")
        self.refused("DEMO-1", expected=("cannot start no-such-close-session",))
        self.assertTrue(os.path.exists(os.path.join(self.home, RECORD)))

    def test_refuse_force_with_record_only(self):
        self.report()
        self.refused("--force", "--record-only", "DEMO-1", expected=("use --record-only or --force, not both",))

    def test_refuse_no_guardrails_in_head(self):
        self.report()
        git(self.home, "rm", "-q", ".factory/guardrails.json")
        self.commit_in("no guardrails")
        self.refused("DEMO-1", expected=(".factory/guardrails.json is not in HEAD",))
        self.assertTrue(os.path.exists(os.path.join(self.home, RECORD)))

    def test_refuse_record_only_asks_nothing(self):
        self.report()
        tip = self.sha()
        self.assertEqual(self.close("--record-only", "DEMO-1", interactive=False), 1, self.err)
        self.assertIn("Manual criteria: AC3 is [?]", self.err)
        self.assertNotIn("Go on with", self.err)
        self.write_in(self.home, RECORD, COMPLETE)
        self.assertEqual(self.close("--record-only", "DEMO-1", interactive=False), 0, self.err)
        self.assertEqual(self.out, f"{RECORD} is complete\n")
        self.assertIsNone(self.session())
        self.assertEqual(self.sha(), tip)
        self.assertEqual(self.home_status(), f"?? {RECORD}\n")


class PromptTest(CloseSessionCase):
    def test_prompt_the_facts_and_the_text(self):
        report = self.report()
        self.assertEqual(self.close("DEMO-1"), 1, self.err)
        main = self.root
        scripts = os.path.join(REPO, "phiwer", "scripts")
        facts = (f"Ticket: DEMO-1\nVersion: 1\nSpec: {DOC}\nClose record: {RECORD}\nBuild report: {report}\n"
                 f"Home: {os.path.realpath(self.home)}\nMain checkout: {main}\nSpec directory: docs/specs\n"
                 f"Report directory: docs/builds\nRule files: none\nScripts: {scripts}\n"
                 f"Jira reference: {JIRA}\nCheck command: factory close --record-only DEMO-1\n"
                 "Check timeout: 1260\n\n")
        with open(os.path.join(REPO, "factory", "prompts", "closer.md"), encoding="utf-8") as handle:
            closer = handle.read()
        self.assertEqual(self.read_in(PROMPT), facts + closer)
        with open(os.path.join(REPO, "phiwer", "references", "jira.md"), encoding="utf-8") as handle:
            self.assertEqual(self.read_in(JIRA), handle.read())
        for path in (PROMPT, JIRA):
            self.assertEqual(git(self.home, "check-ignore", "-q", path, check=False).returncode, 0, path)
        self.assertEqual(self.home_status(), f"?? {RECORD}\n")

    def test_prompt_written_new_each_time(self):
        self.report()
        self.write_in(self.home, PROMPT, "old")
        self.write_in(self.home, JIRA, "old")
        self.write_in(self.home, ".factory/runs/.gitignore", "")
        self.assertEqual(self.close("DEMO-1"), 1, self.err)
        self.assertTrue(self.read_in(PROMPT).startswith("Ticket: DEMO-1\n"))
        self.assertNotEqual(self.read_in(JIRA), "old")
        self.assertEqual(self.read_in(".factory/runs/.gitignore"), "*\n")

    def test_prompt_the_default_command(self):
        config = workflow.load_config(self.tmp)     # no .factory/config.json there
        self.assertEqual(close_session.command(config, "DEMO-1", PROMPT), [
            "claude", "--model", "sonnet", "Read .factory/runs/DEMO-1/close/prompt.md and follow it, to close DEMO-1."])

    def test_prompt_placeholders_in_order(self):
        config = {"close": {"command": ["a {ticket}", "{prompt_file}", "{x}"]}}
        self.assertEqual(close_session.command(config, "demo-1", "{ticket}"), ["a DEMO-1", "{ticket}", "{x}"])

    def test_prompt_a_projects_close_replaces_the_default(self):
        config = read_json(os.path.join(self.root, ".factory/config.json"))
        config["close"] = {"command": ["mine"]}
        self.write(".factory/config.json", json.dumps(config))
        self.assertEqual(workflow.load_config(self.root)["close"], {"command": ["mine"]})
        for value in ({"command": []}, {"command": "claude"}, {"command": ["claude"], "model": "x"}, {}):
            with self.subTest(value):
                config["close"] = value
                self.write(".factory/config.json", json.dumps(config))
                with self.assertRaises(FactoryError):
                    workflow.load_config(self.root)

    def test_prompt_the_packaged_files(self):
        with open(os.path.join(REPO, "pyproject.toml"), encoding="utf-8") as handle:
            text = handle.read()
        section = text.split("[tool.hatch.build.targets.wheel.force-include]\n", 1)[1].split("\n[", 1)[0]
        sources = re.findall(r'^"([^"]+)"\s*=\s*"[^"]+"$', section, re.MULTILINE)
        for source in sources:
            self.assertTrue(os.path.isfile(os.path.join(REPO, source)), source)
        names = {os.path.basename(source) for source in sources}
        self.assertLessEqual({"check-rule-citations.py", "check-rule-coverage.py", "jira.md"}, names)


class CleanupTest(TicketCase):
    def refs(self):
        return [git(self.root, *args).stdout for args in (("for-each-ref",), ("stash", "list"), ("worktree", "list"))]

    def after_merge(self, home, version):
        before = self.refs()
        text = close_session.after_merge(home, {"id": "DEMO-1", "version": version})
        self.assertEqual(self.refs(), before)
        return text

    def stash(self, message):
        self.write("left.txt", message)
        git(self.root, "stash", "push", "-q", "-u", "-m", message)

    def test_cleanup_a_home_that_is_the_main_checkout(self):
        git(self.root, "branch", "demo-1")
        git(self.root, "branch", "demo-1-vendor-fix")
        git(self.root, "switch", "-q", "-c", "demo-1-v2")
        self.stash("DEMO-1 v1, unfinished")
        self.stash("DEMO-2 v1, unfinished")
        self.stash("DEMO-1 v2, unfinished")
        self.assertEqual(self.after_merge(self.root, 2), f"""\
DEMO-1 version 2 is closed on demo-1-v2, ready to merge. A commit made after this needs another
factory close DEMO-1 before the merge.

After the merge, in {self.root}:
  git switch main
  git branch -d demo-1-v2
Not merged, from earlier versions; -D also deletes the commits that stayed behind there:
  git branch -D demo-1
Left-over stashes, when nothing in them is needed any more:
  git stash drop 'stash@{{2}}'
  git stash drop 'stash@{{0}}'""")

    def test_cleanup_a_home_that_is_a_worktree(self):
        self.assertEqual(self.start(), 0, self.err)
        self.assertEqual(self.after_merge(self.home, 1), f"""\
DEMO-1 version 1 is closed on demo-1, ready to merge. A commit made after this needs another
factory close DEMO-1 before the merge.

After the merge, in {self.root}:
  git worktree remove {shlex.quote(os.path.realpath(self.home))}
  git branch -d demo-1""")

    def test_cleanup_without_a_default_branch(self):
        git(self.root, "switch", "-q", "-c", "demo-1")
        git(self.root, "branch", "-m", "main", "trunk")
        text = self.after_merge(self.root, 1)
        self.assertIn(f"in {self.root}:\n  (first switch this checkout to the branch that the ticket was merged "
                      "into)\n  git branch -d demo-1", text)
        self.assertNotIn("Not merged", text)
        self.assertNotIn("stash", text)


if __name__ == "__main__":
    unittest.main()
