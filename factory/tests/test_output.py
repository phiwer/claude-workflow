"""Tests for what approve, check and build print. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from factory import against_repo, cli  # noqa: E402
from factory.common import git  # noqa: E402
from test_approval import APPROVAL, SLUG_TEST, FixtureCase  # noqa: E402
from test_build import BuildCase, chunk_1  # noqa: E402

RENAME_TEST = "`python3 -m unittest tests.test_shortened`, timeout 60"
NEW = "  2 prove the new behaviour: they fail now and must pass after the build"
GUARD = "  1 guard what exists: they pass now and must still pass"


class WordsTest(FixtureCase):
    def check(self, *args):
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["check", "DEMO-2", "--run-checks", *args])
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code

    def test_every_row_of_the_table(self):
        for result, new, text in (
                ("fail", True, "ok, fails until the build"),
                ("not started", True, "ok, cannot start until the build"),
                ("pass", True, "PROBLEM: passes already"),
                ("pass", False, "ok, passes"),
                ("fail", False, "PROBLEM: fails"),
                ("not started", False, "PROBLEM: cannot start"),
                ("timed out", True, "PROBLEM: timed out"),
                ("timed out", False, "PROBLEM: timed out")):
            self.assertEqual(against_repo.result_text(result, new), text, (result, new))

    def test_approve_says_what_the_results_mean(self):
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        lines = self.out.splitlines()
        for line in ("  tests         ok, passes", "  slug-tests    ok, fails until the build",
                     "  rename-tests  ok, fails until the build"):
            self.assertIn(line, lines)
        start = lines.index("Checks: all 3 as expected")
        self.assertEqual(lines[start + 1:start + 3], [NEW, GUARD])
        self.assertEqual(self.out.count("Checks: all 3 as expected"), 1)
        self.assertFalse([line for line in lines if line.endswith(": fail")], self.out)
        self.assertLess(lines.index("Running the checks:"), start)

    def test_check_says_the_same(self):
        self.assertEqual(self.check(), 0, self.err)
        self.assertIn("  slug-tests    ok, fails until the build\n", self.out)
        self.assertIn(f"Checks: all 3 as expected\n{NEW}\n{GUARD}\n", self.out)
        self.assertEqual(self.check("--json"), 0, self.err)
        self.assertIn(f"Checks: all 3 as expected\n{NEW}\n{GUARD}\n", self.err)
        self.assertNotIn("Checks:", self.out)

    def test_a_new_check_that_passes_already(self):
        self.edit((f"`{SLUG_TEST}`", "`true`"))
        for run in (lambda: self.approve("DEMO-2", "--yes"), self.check):
            self.assertEqual(run(), 2)
            self.assertIn("  slug-tests    PROBLEM: passes already\n", self.out)
            self.assertIn("check slug-tests passes already", self.err)
            self.assertIn("\nWhat to do:\n  slug-tests: make the criterion unchanged, or let the command "
                          "test the new behaviour", self.err)
            self.assertNotIn("Checks: all", self.out)
        self.assertFalse(self.exists(APPROVAL))

    def test_another_check_that_fails(self):
        self.write(".factory/guardrails.json", self.read(".factory/guardrails.json").replace(
            "python3 -m unittest discover -s tests -t .", "echo the end of it; false"))
        self.commit("a failing check")
        for run in (lambda: self.approve("DEMO-2", "--yes"), self.check):
            self.assertEqual(run(), 2)
            self.assertIn("  tests         PROBLEM: fails\n", self.out)
            self.assertIn("the end of it", self.err)
            self.assertTrue(self.err.rstrip().endswith(
                "What to do:\n  tests: make it pass before the build, or make its criterion new if the "
                "build has to"), self.err)

    def test_every_kind_of_advice_in_order(self):
        self.edit((f"`{SLUG_TEST}`", "`true`"), (RENAME_TEST, "`sleep 30`, timeout 1"),
                  ("## Acceptance criteria", "- other: `false`\n- also: `false`\n- lost: `no-such-command`\n\n"
                                             "## Acceptance criteria"))
        _, problems = against_repo.baseline(self.root, self.spec(), log=lambda line: None)
        self.assertEqual(len(problems), 5, problems)
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        advice = self.err.split("What to do:\n")[1].splitlines()
        self.assertEqual([line.split(":")[0] for line in advice],
                         ["  slug-tests", "  other, also", "  lost", "  rename-tests"])
        self.assertIn("  rename-tests  PROBLEM: timed out\n", self.out)
        self.assertIn("  lost          PROBLEM: cannot start\n", self.out)

    def test_changed_files_get_no_heading(self):
        self.edit((f"`{SLUG_TEST}`", "`echo x > made.txt; false`"))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("the checks changed files in the repo; let git ignore them, or write them "
                      "elsewhere:\n      made.txt", self.err)
        self.assertNotIn("What to do:", self.err)

    def test_without_a_shell_there_is_no_advice(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_GIT_BASH_PATH": "/no/such/shell"}):
            self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("  slug-tests    PROBLEM: cannot start\n", self.out)
        self.assertIn("check slug-tests could not be started", self.err)
        self.assertNotIn("What to do:", self.err)

    def test_a_new_check_that_cannot_start(self):
        self.edit((f"`{SLUG_TEST}`", "`./later.sh`"))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertIn("  slug-tests    ok, cannot start until the build\n", self.out)
        self.assertIn(f"Checks: all 3 as expected\n{NEW}\n{GUARD}\n"
                      "  1 of them cannot start yet: slug-tests. Is its command right?\n", self.out)
        self.assertTrue(self.exists(APPROVAL))

    def test_the_verdict_leaves_out_what_is_not_there(self):
        spec = self.spec()
        self.assertEqual(against_repo.verdict(spec, {}), ["Checks: none"])
        self.assertEqual(against_repo.verdict(spec, {"tests": "pass"}),
                         ["Checks: all 1 as expected", GUARD])
        self.assertEqual(against_repo.verdict(spec, {"slug-tests": "not started", "rename-tests": "not started"}), [
            "Checks: all 2 as expected", NEW,
            "  2 of them cannot start yet: slug-tests, rename-tests. Are their commands right?"])


    build = BuildCase.build

    def ready_to_build(self):
        """What BuildCase adds to the fixture: a fake worker and an approved spec."""
        self.plan = os.path.join(self.tmp, "plan.json")
        patch = mock.patch.dict(os.environ, {"FAKE_PLAN": self.plan})
        patch.start()
        self.addCleanup(patch.stop)
        fake = {"adapter": "command", "command": [sys.executable, os.path.join(HERE, "fake_worker.py")]}
        self.write(".factory/config.json", json.dumps(
            {"version": 1, "workers": {"fake": fake}, "roles": {"builder": "fake", "reviewer": "fake"}}))
        self.commit("settings")
        git(self.root, "branch", "-f", "main")

    def test_the_first_step_of_a_build_logs_the_verdict(self):
        self.ready_to_build()
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.build()     # no worker answers, so it stops after the first step
        self.assertIn("  slug-tests    ok, fails until the build\n", self.output)
        self.assertIn(f"Checks: all 3 as expected\n{NEW}\n{GUARD}\n", self.output)

    def test_a_build_that_finds_a_problem_gives_no_advice(self):
        self.ready_to_build()
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.write(".factory/guardrails.json", self.read(".factory/guardrails.json").replace(
            "python3 -m unittest discover -s tests -t .", "false"))
        self.commit("a failing check")
        self.assertEqual(self.build(chunk_1()), 2, self.output)
        self.assertIn("  tests         PROBLEM: fails\n", self.output)
        self.assertIn("check tests fails", self.output)
        self.assertNotIn("What to do:", self.output)
        self.assertNotIn("Checks: all", self.output)


if __name__ == "__main__":
    unittest.main()
