"""Tests for reuse.py: a check that passed is not run again in a build while its command and the files it
checks are the same. Run with: python3 -m unittest factory.tests.test_reuse
"""
import json
import os
import re
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import against_repo, reuse, steps  # noqa: E402
from factory.common import commit_paths, git  # noqa: E402
from test_approval import APPROVAL, DOC, Terminal  # noqa: E402
from test_build import REVIEW, TEST_SHORTENED, BuildCase, chunk_1, chunk_2  # noqa: E402

TESTS = {"id": "tests", "run": "python3 -m unittest discover -s tests -t ."}
NOT_RUN = "Not run again, nothing they check has changed: "


class BuildTest(BuildCase):
    def checks(self, *checks):
        """The project's checks: these, committed after the approval."""
        self.write(".factory/guardrails.json", json.dumps({"version": 1, "checks": list(checks)}))
        self.commit("checks")

    def ran(self, step):
        """Per attempt of the step: the ids of the checks that really ran, and of those taken as passed."""
        return [([c["id"] for c in r["output"]["checksRun"] if not c.get("reused")],
                 [c["id"] for c in r["output"]["checksRun"] if c.get("reused")]) for r in self.results(step)]

    def section(self, title):
        """The lines of the output under a step's numbered line."""
        return re.split(r"\n\[\d/\d\] ", self.output.split(f"] {title}\n", 1)[1])[0]

    # AC3
    def test_verify_runs_no_check_that_passed_on_the_same_files(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertEqual(self.ran("guardrails"), [(["tests", "rename-tests"], []),
                                                 (["tests", "slug-tests", "rename-tests"], [])])
        self.assertIn(NOT_RUN + "tests, slug-tests, rename-tests\n", self.section("Checking the finished work"))
        verify, = self.results("verify")
        self.assertEqual(verify["output"]["checksRun"], [
            {"id": name, "exit": 0, "seconds": 0, "reused": True} for name in ("tests", "slug-tests", "rename-tests")])
        with open(os.path.join(self.root, self.rel_folder(verify), "report.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["checksRun"], verify["output"]["checksRun"])
        report = self.report()
        for part in ("| AC1 | new | slug-tests | fail | not tried | pass |", "| AC3 | new | rename-tests | fail | not tried | pass |",
                     "| AC4 | unchanged | tests | pass |  | pass |"):
            self.assertIn(part, report)

    def rel_folder(self, result):
        runs = os.path.join(self.root, ".factory", "runs", "DEMO-2")
        steps = os.path.join(runs, sorted(os.listdir(runs))[-1], "steps")
        return os.path.join(steps, next(n for n in sorted(os.listdir(steps)) if n.endswith("-" + result["step"])))

    # AC4
    def test_a_check_with_paths_runs_only_after_a_chunk_that_changes_them(self):
        self.checks(TESTS,
                    {"id": "on-report", "run": "true", "paths": ["report.py"]},        # changed by chunk 1
                    {"id": "on-old", "run": "true", "paths": ["legac?.py"]},        # deleted by chunk 1;
                    # the glob does not spell out the file's name, which is under Impact
                    {"id": "on-slugs", "run": "true", "paths": ["tests/test_slug*"]})  # added by chunk 2
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertEqual(self.ran("guardrails"), [
            (["tests", "on-report", "on-old", "rename-tests"], ["on-slugs"]),
            (["tests", "on-slugs", "slug-tests", "rename-tests"], ["on-report", "on-old"])])
        self.assertIn(NOT_RUN + "on-slugs\n", self.output.split("Chunk 1 of 2")[1].split("Chunk 2 of 2")[0])
        self.assertIn(NOT_RUN + "on-report, on-old\n", self.output.split("Chunk 2 of 2")[1].split("Checking")[0])
        self.assertEqual(self.ran("verify"), [(["on-report", "on-old"], ["tests", "on-slugs", "slug-tests",
                                                                          "rename-tests"])])

    # AC5
    def test_too_narrow_paths_fail_the_build_in_verify(self):
        self.checks(TESTS, {"id": "narrow", "run": "! test -e tests/test_slugify.py", "paths": ["report.py"]})
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 1, self.output)
        self.assertEqual(self.ran("guardrails")[1][1], ["narrow"])
        self.assertIn("Why: Checking the finished work: check narrow", self.output)
        self.assertIn("\nresult: failed\n", self.report())

    # AC6
    def test_the_attempt_after_a_failed_one(self):
        self.checks({"id": "whole", "run": "true"}, TESTS, {"id": "front", "run": "true", "paths": ["CHANGELOG.md"]})
        broken = TEST_SHORTENED.replace('"abc…"', '"wrong"')
        self.assertEqual(self.build(chunk_1(files={"tests/test_shortened.py": broken}), chunk_1(), chunk_2(), REVIEW),
                         0, self.output)
        first, second = self.results("guardrails-c1")
        self.assertEqual(first["verdict"], "fail")
        # Fails at the second check, so the script's list stays as it wrote it.
        self.assertEqual([(c["id"], c["exit"]) for c in first["output"]["checksRun"]], [("whole", 0), ("tests", 1)])
        self.assertEqual(self.ran("guardrails-c1")[1], (["whole", "tests", "rename-tests"], ["front"]))

    # AC7
    def test_verify_runs_every_check_when_the_commit_has_other_files(self):
        def commit(root, paths, message):
            if "chunk 2 " in message:
                self.write("late.txt", "")
                paths = paths + ["late.txt"]
            return commit_paths(root, paths, message)

        with mock.patch("factory.steps.commit_paths", commit):
            self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertEqual(self.ran("verify"), [(["tests", "slug-tests", "rename-tests"], [])])
        self.assertNotIn(NOT_RUN, self.section("Checking the finished work"))

    # AC8
    def test_the_file_list(self):
        def listed():
            return reuse.files(self.root, "DEMO-2", self.config)

        def state():
            with open(os.path.join(self.root, ".git", "index"), "rb") as handle:
                return handle.read(), git(self.root, "status", "--porcelain").stdout

        self.write(".gitignore", "__pycache__/\nignored.txt\n")
        self.write("gone.txt", "old\n")
        self.commit("more")
        self.write("textkit.py", self.read("textkit.py") + "# changed\n")
        self.write("new.txt", "new\n")
        os.remove(os.path.join(self.root, "gone.txt"))
        self.write("run.sh", "#!/bin/sh\n")
        os.chmod(os.path.join(self.root, "run.sh"), 0o755)
        if os.name == "posix":
            os.symlink("textkit.py", os.path.join(self.root, "link.py"))
        self.write("ignored.txt", "x\n")
        self.write(".claude/workflow/DEMO-2-context.json", "{}\n")
        self.write(DOC, self.read(DOC) + "\n")

        before, files = state(), listed()
        self.assertEqual(state(), before)
        for path in ("textkit.py", "new.txt", "run.sh", "report.py"):
            self.assertIn(path, files)
        self.assertTrue(files["run.sh"].startswith("100755 "))
        for path in ("gone.txt", "ignored.txt", DOC, ".claude/workflow/DEMO-2-context.json"):
            self.assertNotIn(path, files)
        if os.name == "posix":
            self.assertTrue(files["link.py"].startswith("120000 "))

        git(self.root, "add", "-A")
        git(self.root, "reset", "-q", "--", DOC)
        git(self.root, "commit", "-q", "-m", "committed")
        self.assertEqual(listed(), files)

        self.write("new.txt", "nex\n")     # one byte, same size, within the same second
        changed = listed()
        self.assertNotEqual(changed["new.txt"], files["new.txt"])
        self.write("new.txt", "new\n")
        self.assertEqual(listed(), files)
        os.chmod(os.path.join(self.root, "new.txt"), 0o755)
        self.assertNotEqual(listed()["new.txt"], files["new.txt"])

    def test_the_keys(self):
        check = {"id": "front", "run": "true", "paths": ["front/**"]}
        files = {"front/a.js": "100644 1", "back/b.py": "100644 2"}
        other = dict(files, **{"back/b.py": "100644 3"})
        self.assertNotEqual(reuse.key(check, files), reuse.key(check, other))
        self.assertEqual(reuse.key(check, files, check["paths"]), reuse.key(check, other, check["paths"]))
        self.assertNotEqual(reuse.key(check, files), reuse.key(dict(check, run="false"), files))
        self.assertEqual(len(reuse.keys(check, files)), 2)
        self.assertEqual(reuse.keys({"id": "x", "run": "true"}, files), {reuse.key({"id": "x", "run": "true"}, files)})


class ApprovalTest(BuildCase):
    ALL = ["tests", "slug-tests", "rename-tests"]

    def first_step(self, *calls):
        """The ids of the checks that the first step of a build ran; the step's lines are in self.step."""
        ran, real = [], against_repo.guardrails.run_check

        def spy(check, *args, **kwargs):
            ran.append(check["id"])
            return real(check, *args, **kwargs)

        with mock.patch.object(against_repo.guardrails, "run_check", spy):
            self.build(*calls)     # without calls it stops after the first step
        self.step = self.output.split("] Checking the starting point\n", 1)[1].split("\n[2/", 1)[0]
        return ran

    def saved(self):
        with open(os.path.join(self.root, reuse.FILE), encoding="utf-8") as handle:
            return json.load(handle)

    def save(self, data):
        self.write(reuse.FILE, data if isinstance(data, str) else json.dumps(data))

    # AC9
    def test_a_build_right_after_the_approval_runs_no_check(self):
        year_ago = os.path.getmtime(os.path.join(self.root, reuse.FILE)) - 366 * 24 * 3600
        os.utime(os.path.join(self.root, reuse.FILE), (year_ago, year_ago))
        self.assertEqual(self.first_step(), [])
        for line in ("  tests         ok, passes, not run again\n",
                     "  slug-tests    ok, fails until the build, not run again\n",
                     "  rename-tests  ok, fails until the build, not run again\n"):
            self.assertIn(line, self.step)
        verdict = self.step.splitlines()[3:-1]     # after the lines of the checks, before the step's end
        self.assertEqual(verdict[0].strip(), "Checks: all 3 as expected")
        os.remove(os.path.join(self.root, reuse.FILE))
        self.assertEqual(self.first_step(), self.ALL)
        self.assertNotIn("not run again", self.step)
        self.assertEqual(self.step.splitlines()[3:-1], verdict)

    # AC10
    def test_a_commit_after_the_approval_runs_every_check(self):
        self.write("other.txt", "x\n")
        self.commit("other")
        self.assertEqual(self.first_step(), self.ALL)

    def test_a_change_of_the_project_checks_runs_every_check(self):
        self.write(".factory/guardrails.json", json.dumps(json.loads(self.read(".factory/guardrails.json")), indent=4))
        self.commit("the same checks, written otherwise")
        self.assertEqual(self.first_step(), self.ALL)

    def test_a_missing_or_broken_file_runs_every_check(self):
        good = self.saved()
        one_bad = json.loads(json.dumps(good))
        one_bad["results"]["rename-tests"] = {"key": one_bad["results"]["rename-tests"]["key"]}
        for data in (None, "not json", "[]", dict(good, version=2), dict(good, version=True),
                     dict(good, results=[]), one_bad):
            with self.subTest(data=data):
                if data is None:
                    os.remove(os.path.join(self.root, reuse.FILE))
                else:
                    self.save(data)
                self.assertEqual(self.first_step(), self.ALL)
                self.assertNotIn("not run again", self.step)
                self.assertNotIn(reuse.FILE, self.output)

    def test_another_key_runs_that_check_only(self):
        data = self.saved()
        data["results"]["slug-tests"]["key"] = "0" * 64
        self.save(data)
        self.assertEqual(self.first_step(), ["slug-tests"])
        self.assertIn("  tests         ok, passes, not run again\n", self.step)
        self.assertIn("  slug-tests    ok, fails until the build\n", self.step)

    # AC11
    def test_a_result_that_is_not_the_expected_one_is_not_used(self):
        data = self.saved()
        self.assertEqual({name: entry["result"] for name, entry in data["results"].items()},
                         {"tests": "pass", "slug-tests": "fail", "rename-tests": "fail"})
        data["results"]["tests"]["result"] = "fail"
        data["results"]["slug-tests"]["result"] = "pass"
        self.save(data)
        self.assertEqual(self.first_step(), ["tests", "slug-tests"])
        self.assertIn("Checks: all 3 as expected", self.step)

    # AC12
    def test_a_file_that_a_builder_writes_changes_nothing_in_the_build(self):
        data = self.saved()
        for entry in data["results"].values():
            entry["result"] = "nonsense"
        written = json.dumps(data)
        loads = []
        real = reuse.load

        def spy(root):
            loads.append(self.read(reuse.FILE))
            return real(root)

        with mock.patch.object(reuse, "load", spy):
            self.assertEqual(self.build(chunk_1(files={reuse.FILE: written}), chunk_2(), REVIEW), 0, self.output)
        self.assertEqual(len(loads), 1)
        self.assertNotEqual(loads[0], written)
        self.assertEqual(self.read(reuse.FILE), written)     # the build never writes it

    def test_a_build_with_finished_chunks_does_not_read_it(self):
        self.build(chunk_1())     # chunk 1 is done, then no worker answers
        with mock.patch.object(reuse, "load", side_effect=AssertionError("read")):
            self.assertEqual(self.first_step(chunk_2(), REVIEW), [])
        self.assertIn("the checks are not run", self.step)
        self.assertEqual(self.results("verify")[0]["verdict"], "pass")

    def test_a_declined_approval_does_not_write_it(self):
        os.remove(os.path.join(self.root, reuse.FILE))
        os.remove(os.path.join(self.root, APPROVAL))
        self.assertEqual(self.approve(stdin=Terminal("y", "n")), 1, self.err)
        self.assertFalse(os.path.exists(os.path.join(self.root, reuse.FILE)))

    def test_an_approval_of_an_approved_text_leaves_it(self):
        self.save("kept")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertEqual(self.read(reuse.FILE), "kept")


class BuilderTest(BuildCase):
    OWN, FACTORY = "# Checks to run yourself for chunk {}\n", "# Checks that the factory runs after you\n"
    TESTS = "- tests: `python3 -m unittest discover -s tests -t .`\n"
    RENAME = "- rename-tests: `python3 -m unittest tests.test_shortened`\n"
    SLUG = "- slug-tests: `python3 -m unittest tests.test_slugify`\n"

    def checks_part(self, prompt):
        text = self.brief(prompt, "Progress")
        return text[text.index("# Checks to run yourself"):]

    # AC13
    def test_the_builder_runs_the_checks_of_its_criteria(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        # slug-tests is due only after chunk 2, so chunk 1 has it in neither list.
        self.assertEqual(self.checks_part(self.prompts[0]),
                         self.OWN.format(1) + self.RENAME + self.FACTORY + self.TESTS)
        self.assertEqual(self.checks_part(self.prompts[1]),
                         self.OWN.format(2) + self.SLUG + self.FACTORY + self.TESTS + self.RENAME)

    def test_after_a_failed_attempt_the_builder_runs_every_due_check(self):
        broken = TEST_SHORTENED.replace('"abc…"', '"wrong"')
        self.assertEqual(self.build(chunk_1(files={"tests/test_shortened.py": broken}), chunk_1(), chunk_2(), REVIEW),
                         0, self.output)
        self.assertNotIn("\nGuardrails: ", self.prompts[0].split("# Your brief")[1])
        self.assertIn("\nGuardrails: ", self.prompts[1].split("# Your brief")[1])
        self.assertEqual(self.checks_part(self.prompts[1]),
                         self.OWN.format(1) + self.TESTS + self.RENAME + self.FACTORY + "None\n")

    def test_a_chunk_whose_criteria_name_no_due_check(self):
        spec = self.spec()
        for chunk in spec["chunks"]:
            if chunk["number"] == 1:
                chunk["covers"] = ["AC5"]     # manual, names no check
        run = types.SimpleNamespace(root=self.root, spec=spec, finished={})
        text = steps._progress_text(run, 1)
        self.assertEqual(text[text.index("# Checks to run yourself"):],
                         self.OWN.format(1) + "None\n" + self.FACTORY + self.TESTS + self.RENAME)


if __name__ == "__main__":
    unittest.main()
