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

from factory import against_repo, approval, cli  # noqa: E402
from factory.common import git  # noqa: E402
from test_approval import APPROVAL, DOC, SLUG_TEST, FixtureCase, Terminal  # noqa: E402
from test_build import REVIEW, STOP, BuildCase, chunk_1, chunk_2  # noqa: E402

RENAME_TEST = "`python3 -m unittest tests.test_shortened`, timeout 60"
NEW = "  2 prove the new behaviour: they fail now and must pass after the build"
GUARD = "  1 guard what exists: they pass now and must still pass"
NOT_TRIED = "New checks are not tried without the code: testPaths is missing or empty in .factory/guardrails.json"
TITLE = "DEMO-2 version 1: Rename shorten and add slugs"
QUESTION = "Approve this spec? Nothing can change it afterwards."


def run_check(case, *args):
    """Runs factory check on the fixture, and keeps what it printed in case.out and case.err."""
    out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["check", "DEMO-2", *args])
    case.out, case.err = out.buffer.getvalue().decode(), err.getvalue()
    return code


class WordsTest(FixtureCase):
    def check(self, *args):
        return run_check(self, "--run-checks", *args)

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
        self.assertIn("\n        slug-tests    ok, fails until the build, not run again\n", self.output)
        indent = " " * 8
        self.assertIn(f"\n{indent}Checks: all 3 as expected\n{indent}{NEW}\n{indent}{GUARD}\n", self.output)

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


class SummaryTest(FixtureCase):
    def count_runs(self):
        """Lets a check leave a line outside the repo each time it runs."""
        log = os.path.join(self.tmp, "ran").replace(os.sep, "/")     # for a shell
        self.edit((f"slug-tests: `{SLUG_TEST}`", f"slug-tests: `echo x >> {log}; {SLUG_TEST}`"))
        return log

    def runs(self, log):
        with open(log, encoding="utf-8") as handle:
            return len(handle.read().splitlines())

    def summary_lines(self):
        """The lines of the summary, from its title to the end of the part for the person."""
        lines = self.out.splitlines()
        start = lines.index(TITLE)
        end = next(i for i, line in enumerate(lines) if i > start and
                   (line.startswith(QUESTION) or line.startswith("Approved: ") or line == "Files:"))
        return lines[start:end]

    def test_what_everyone_needs_in_order(self):
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertEqual(self.summary_lines(), [
            TITLE, DOC, "",
            "Checks: all 3 as expected", NEW, GUARD, NOT_TRIED, "",
            "The build may change 7 files (create 2, change 3, delete 2), in 2 chunks:",
            "  1. Rename shorten to shortened", "  2. Add slugify",
            "Protected files among them: none", "",
            "For you to check after the build:",
            "  AC5  The new line in `CHANGELOG.md` tells an author what they can do now.", ""])
        after = self.out[self.out.index(TITLE):]
        for text in ("change report.py", SLUG_TEST, "AC1", "AC4", "unchanged", "Files:"):
            self.assertNotIn(text, after)

    def test_d_shows_the_details_and_asks_again(self):
        log = self.count_runs()
        terminal = Terminal("y", "d", "y")
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 3)
        self.assertEqual(self.runs(log), 1)
        first, second = self.out.split(f"{QUESTION} [y/N, d for details, o to open it] ")
        self.assertNotIn("Files:", first)
        self.assertIn(f"{QUESTION} [y/N, o to open it] ", second)
        details = second.split(QUESTION)[0]
        for line in ("Files:", "  Chunk 1: Rename shorten to shortened   (AC3)", "    change report.py",
                     "    delete legacy.py", "Criteria:",
                     f"  AC1  new        slug-tests    ok, fails until the build   echo x >> {log}; {SLUG_TEST}",
                     "  AC4  unchanged  tests         ok, passes", "  AC5  manual     for a person",
                     "Manual criteria in full:",
                     "  AC5  The new line in `CHANGELOG.md` tells an author what they can do now.",
                     "Names under Impact:", "  Removed `shorten`: 5 files, 4 in chunks, 1 kept",
                     "  Removed `legacy`: 1 file, 1 in chunks, 0 kept",
                     "  Changed `report_line`: 2 files, 1 in chunks, 1 kept"):
            self.assertIn(line, details.splitlines())
        self.assertNotIn("Not read by", details)
        self.assertTrue(self.exists(APPROVAL))

    def test_d_a_second_time_is_no(self):
        terminal = Terminal("y", "d", "d")
        self.assertEqual(self.approve(stdin=terminal), 1)
        self.assertEqual(terminal.asked, 3)
        self.assertEqual(self.out.count("Files:"), 1)
        self.assertIn("The spec is not approved.", self.out)
        self.assertFalse(self.exists(APPROVAL))

    def test_option_details(self):
        self.edit(("## Open questions", "## Rollout\nSlowly.\n\n## Open questions"))
        self.assertEqual(self.approve("DEMO-2", "--yes", "--details"), 0, self.err)
        self.assertIn("\n\nFiles:\n  Chunk 1:", self.out)
        self.assertIn("\n\nNot read by the factory:\n  ## Rollout\n", self.out)
        self.assertLess(self.out.index("For you to check"), self.out.index("Files:"))
        git(self.root, "rm", "-q", "--cached", APPROVAL)
        os.remove(os.path.join(self.root, APPROVAL))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertNotIn("Files:", self.out)
        self.assertNotIn("Criteria:", self.out)
        git(self.root, "rm", "-q", "--cached", APPROVAL)
        os.remove(os.path.join(self.root, APPROVAL))
        terminal = Terminal("y", "y")
        self.assertEqual(self.approve("DEMO-2", "--details", stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 2)
        self.assertIn(f"{QUESTION} [y/N, o to open it] ", self.out)
        self.assertNotIn("d for details", self.out)
        self.assertLess(self.out.index("Files:"), self.out.index(QUESTION))

    def test_protected_files_and_globs(self):
        self.write(".factory/guardrails.json", self.read(".factory/guardrails.json").replace(
            '"version": 1', '"version": 1, "protectedPaths": ["CHANGE*", "docs/**"]'))
        self.commit("settings")
        self.edit(("- delete `tests/test_textkit.py`", "- change `docs/*.md`: a glob\n"
                                                        "- delete `tests/test_textkit.py`"))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        lines = self.summary_lines()
        self.assertIn("The build may change 7 files (create 2, change 3, delete 2) and whatever matches "
                      "docs/*.md, in 2 chunks:", lines)
        self.assertIn("Protected files among them: CHANGELOG.md", lines)

    def test_counts_and_globs(self):
        spec = self.spec()
        one, two = spec["chunks"]
        files = lambda *pairs: [{"op": op, "path": path, "text": ""} for op, path in pairs]
        one["files"] = files(("change", "a.py"))

        def sentence(*chunks):
            spec["chunks"] = list(chunks)
            return approval.summary(self.root, spec, self.config, ["Checks: none"]).split("\n\n")[2] \
                .splitlines()[0]
        self.assertEqual(sentence(one), "The build may change 1 file (create 0, change 1, delete 0), in 1 chunk:")
        two["files"] = files(("create", "a.py"), ("change", "b.py"), ("delete", "b.py"), ("change", "c.py"),
                             ("change", "c.py"))
        self.assertEqual(sentence(one, two),
                         "The build may change 3 files (create 1, change 1, delete 1), in 2 chunks:")
        one["files"] = files(("change", "docs/*.md"), ("change", "src/*.py"))
        two["files"] = files(("change", "src/*.py"))
        self.assertEqual(sentence(one, two), "The build may change whatever matches docs/*.md, src/*.py, "
                                             "in 2 chunks:")

    def test_the_first_sentence_of_a_manual_criterion(self):
        spec = self.spec()
        for text, line in (
                ("The new line tells it.", "The new line tells it."),
                ("Read `a. b` in v1.2 now! Then more.", "Read `a. b` in v1.2 now! [...]"),
                ("Is it clear?\nMaybe.", "Is it clear? [...]"),
                ("No end at all", "No end at all")):
            spec["criteria"][4]["text"] = text
            self.assertEqual(approval.manual(spec), [f"  AC5  {line}"], text)

    def test_nothing_for_a_person(self):
        self.edit(("AC5 [manual]", "AC5 [unchanged: tests]"))
        self.assertEqual(self.approve("DEMO-2", "--yes", "--details"), 0, self.err)
        self.assertEqual(self.summary_lines()[-2:], ["Nothing for you to check after the build.", ""])
        self.assertNotIn("Manual criteria in full:", self.out)


class CheckTest(FixtureCase):
    def check(self, *args):
        return run_check(self, *args)

    def test_the_same_summary_as_approve(self):
        self.assertEqual(self.check("--run-checks"), 0, self.err)
        checked = self.out[self.out.index(TITLE):].splitlines()
        self.assertEqual(checked[2], "Valid, and fits the repo. DEMO-2 version 1 is not approved; "
                                     "run: factory approve DEMO-2")
        self.assertNotIn("is a valid build input", self.out)
        self.assertNotIn("Steps:", self.out)
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        approved = self.out[self.out.index(TITLE):self.out.index("Approved: ")].rstrip("\n").splitlines()
        self.assertEqual(checked[:2] + checked[3:], approved)
        self.assertEqual(self.check(), 0, self.err)
        self.assertRegex(self.out, r"\nValid, and fits the repo\. approved by Ada at \S+\n")

    def test_without_run_checks(self):
        self.assertEqual(self.check(), 0, self.err)
        self.assertIn(f"{DOC}\nValid, and fits the repo. DEMO-2 version 1 is not approved; run: factory "
                      f"approve DEMO-2\n\nChecks: not run. Add --run-checks to run them.\n{NOT_TRIED}\n\nThe build may "
                      "change", self.out)
        self.assertNotIn("Running the checks", self.out)

    def test_steps_only_with_details(self):
        self.assertEqual(self.check(), 0, self.err)
        self.assertNotIn("Steps:", self.out)
        self.assertNotIn("preflight", self.out)
        self.assertEqual(self.check("--details"), 0, self.err)
        details = self.out.split("\n\nFiles:\n")[1]
        self.assertIn("  AC4  unchanged  tests\n", details)     # no result column, nothing was run
        self.assertTrue(details.rstrip().split("\n\nSteps:\n")[1].startswith("  preflight: "), details)
        self.assertIn("\n  chunk 1 (to do): Rename shorten to shortened\n      implement: ", details)

    def test_with_finished_chunks(self):
        self.chunk(1)
        for args in ((), ("--run-checks",)):
            self.assertEqual(self.check(*args), 0, self.err)
            self.assertIn("\n\nChecks: not run, because they show the state before the build and chunks are "
                          f"finished.\n{NOT_TRIED}\n\nThe build may change 7 files", self.out)
            self.assertIn("  1. Rename shorten to shortened\n  2. Add slugify\n", self.out)
            self.assertNotIn("Running the checks", self.out)

    def test_json_is_unchanged(self):
        self.assertEqual(self.check("--json", "--details"), 0, self.err)
        self.assertEqual(json.loads(self.out)["id"], "DEMO-2")
        self.assertEqual(self.err, "")


def major_review():
    return {"answer": {"docDrift": [], "findings": [
        {"severity": "major", "file": "textkit.py", "line": 1, "rule": "r", "problem": "p", "suggestion": "x"}]}}


class BuildOutputTest(BuildCase):
    def lines(self):
        return self.output.splitlines()

    def test_numbered_steps_with_plain_names(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        numbered = [line for line in self.lines() if line.startswith("[")]
        self.assertEqual(numbered, [
            "[1/5] Checking the starting point", "[2/5] Chunk 1 of 2: Rename shorten to shortened",
            "[3/5] Chunk 2 of 2: Add slugify", "[4/5] Checking the finished work", "[5/5] Reviewing the changes"])
        text = self.output
        for part in ("\n[2/5] Chunk 1 of 2: Rename shorten to shortened\n        writing the code, attempt 1 of 3\n"
                     "        ok, ", "\n        checking the change\n        ok, ", "\n        committing\n        ok, "):
            self.assertIn(part, text)
        self.assertRegex(text, r"\n        committing\n        ok, \d+s: [0-9a-f]{10}\n")
        self.assertRegex(text, r"\nBuilt: DEMO-2 version 1, \$0\.00\nBuild report: docs/builds/\S+\n"
                               r"Records: \.factory/runs/DEMO-2/\S+\n\nFor you to check:\n"
                               r"  AC5  The new line in `CHANGELOG\.md` tells an author what they can do now\.\n\n"
                               r"Next: factory close DEMO-2\n$")
        self.assertNotIn("preflight", text)
        self.assertNotIn("Look at this", text)

    def test_a_failed_attempt_is_tried_again(self):
        old = self.read("report.py").replace("import shorten\n", "import shortened as shorten\n")
        self.assertEqual(self.build(chunk_1(files={"report.py": old}), chunk_1(), chunk_2(), REVIEW), 0,
                         self.output)
        self.assertRegex(self.output, r"\n        checking the change\n        problem, \d+s: impact report\.py "
                                      r"\(mentions shorten\)\. Trying again\.\n"
                                      r"        writing the code, attempt 2 of 3\n")

    def test_the_reason_a_build_stopped_is_the_same_everywhere(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1, self.output)
        why = "Chunk 2, writing the code, attempt 1 of 3: the plan is wrong"
        self.assertRegex(self.output, r"\n        writing the code, attempt 1 of 3\n        stopped, \d+s\n\n"
                                      r"Parked, a person has to decide: DEMO-2 version 1, \$0\.00\n"
                                      f"Why: {why}\nBuild report: ")
        self.assertEqual(self.output.count(why), 1, self.output)
        self.assertIn(f"## Why it stopped\n\n> {why}\n", self.report())
        self.build(command="status")
        self.assertIn(f"  > {why}\n", self.output)
        # Going on: the finished chunk keeps its number, and the open one's work is checked first.
        self.assertEqual(self.build(REVIEW), 0, self.output)
        self.assertIn("[1/5] Checking the starting point\n        the checks are not run, because the build of "
                      "this version has begun\n        ok, ", self.output)
        self.assertIn("\n[2/5] Chunk 1 of 2: Rename shorten to shortened\n        built already\n"
                      "[3/5] Chunk 2 of 2: Add slugify\n        checking the change, attempt 1 of 3\n", self.output)

    def test_a_review_that_is_not_clean(self):
        for answer, reason in ((major_review(), "1 blocker/major in findings"), ({"raw": "sorry"}, "")):
            self.assertEqual(self.build(chunk_1(), chunk_2(), answer), 0, self.output)
            self.assertIn("\n[5/5] Reviewing the changes\n        not clean, ", self.output)
            self.assertIn(". The build goes on.\n", self.output)
            after = self.output.split("\nBuilt: DEMO-2 version 1")[1]
            self.assertIn(f"\n\nLook at this: Reviewing the changes: {reason}", after)
            self.assertLess(after.index("Look at this"), after.index("For you to check"))
            self.assertEqual(after.count("Look at this"), 1)
            git(self.root, "reset", "-q", "--hard", "HEAD~3")

    def test_a_step_without_a_title_shows_its_id(self):
        flow = json.loads(self.read_file(os.path.join(os.path.dirname(HERE), "defaults", "build.json")))
        folder = os.path.join(os.path.dirname(HERE), "defaults")

        def plain(step):
            step.pop("title", None)
            for key in ("prompt", "output"):
                if key in step:
                    step[key] = os.path.normpath(os.path.join(folder, step[key]))
            for inner in step.get("steps", []):
                plain(inner)
        for step in flow["steps"]:
            plain(step)
        flow.pop("$schema")
        path = os.path.join(self.tmp, "plain.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(flow, handle)
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP), args=("DEMO-2", "--workflow", path)), 1,
                         self.output)
        self.assertIn("[1/5] preflight\n", self.output)
        self.assertIn("\n[2/5] Chunk 1 of 2: Rename shorten to shortened\n        implement, attempt 1 of 3\n",
                      self.output)
        self.assertIn("\n        guardrails\n", self.output)
        self.assertIn("\nWhy: Chunk 2, implement, attempt 1 of 3: the plan is wrong\n", self.output)

    def read_file(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()


if __name__ == "__main__":
    unittest.main()
