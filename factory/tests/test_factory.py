"""Tests for the factory. Run with: python3 -m unittest discover -s factory/tests

The build tests run the real engine, git and run-guardrails.py in a temporary repo. Only the LLM
is replaced, by fake_worker.py through the `command` adapter.
"""
import contextlib
import glob
import importlib.metadata
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from factory import __version__, cli, common, contract, evals, steps, workers, workflow  # noqa: E402
from factory.common import FactoryError, git, read_json, schema_errors, shell_argv  # noqa: E402
from factory.engine import decide  # noqa: E402
from factory.steps import derive_verdict  # noqa: E402

DOC = "docs/specs/demo/demo-1-thing.v1.md"
APPROVAL = "docs/specs/demo/demo-1-thing.v1.approval.json"
SPEC = """---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# A thing: small

## Problem
No files.

## Plan
Two files.

## Assumptions
None

## Decisions
None

## Impact
None

## Out of scope
More files.

## Acceptance criteria
- AC1 [unchanged: no-bad]: No file shall say it.

## Chunks

### Chunk 1: Add a
- covers: AC1
- create `a.txt`: need

### Chunk 2: Add b
- covers: None
- create `b.txt`: need
"""
GUARDRAILS = {"version": 1, "maxAttempts": 2, "protectedPaths": ["CLAUDE.md"],
              "checks": [{"id": "no-bad", "run": "! grep -rq BAD --include=*.txt ."}]}


def done(**files):
    return {"files": {f"{k}.txt": v for k, v in files.items()},
            "answer": {"status": "DONE", "summary": "s", "tests": "t", "deviations": [],
                       "docGaps": [], "escalation": ""}}


def review(*severities):
    return {"answer": {"docDrift": [], "findings": [
        {"severity": s, "file": "a.txt", "line": 1, "rule": "r", "problem": "p", "suggestion": "x"}
        for s in severities]}}


# What a builder of the slugify cases writes: the check `slugify` needs a test that fails without the code.
SLUG_TESTS = """import unittest

import textkit


class ShortenTest(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(textkit.shorten("abcdef", 3), "abc")


class SlugifyTest(unittest.TestCase):
    def test_a_word(self):
        self.assertEqual(textkit.slugify("a"), "a")
"""


class DecideTest(unittest.TestCase):
    def test_every_combination(self):
        for verdict, on_fail, attempt in itertools.product(
                ("pass", "fail", "stopped", "error"), ("retry", "halt", "continue"), (1, 2, 3)):
            expected = "next" if verdict == "pass" or on_fail == "continue" else \
                {"stopped": "park", "error": "error"}.get(verdict) or \
                ("failed" if on_fail == "halt" else "retry" if attempt < 3 else "park")
            self.assertEqual(decide(verdict, on_fail, attempt, 3), expected,
                             (verdict, on_fail, attempt))

    def test_verdict_comes_from_facts(self):
        rule = {"failIfAny": {"list": "findings", "field": "severity", "in": ["major"]}}
        self.assertEqual(derive_verdict(rule, {"findings": [{"severity": "nit"}]})[0], "pass")
        self.assertEqual(derive_verdict(rule, {"findings": [{"severity": "major"}]})[0], "fail")
        self.assertEqual(derive_verdict({"field": "s", "map": {"OK": "pass"}}, {"s": "?"})[0], "error")


class SchemaTest(unittest.TestCase):
    def test_reports_every_kind_of_error(self):
        schema = {"type": "object", "required": ["a"], "additionalProperties": False, "properties": {
            "a": {"type": "integer", "minimum": 1}, "b": {"type": "array", "items": {"enum": ["x"]}}}}
        self.assertEqual(schema_errors({"a": 1, "b": ["x"]}, schema), [])
        self.assertEqual(len(schema_errors({"b": ["y"], "c": 1}, schema)), 3)
        self.assertTrue(schema_errors({"a": True}, schema))
        self.assertTrue(schema_errors({"a": 0}, schema))

    def test_shipped_files_are_valid(self):
        workflow.load(workflow.default_path("/nonexistent"))
        workflow.load_config("/nonexistent")


class WorkflowRulesTest(unittest.TestCase):
    def load(self, change):
        flow = read_json(os.path.join(ROOT, "factory", "defaults", "build.json"))
        change(flow["steps"])
        # Next to the default file, because prompt and schema paths are relative to it.
        handle, path = tempfile.mkstemp(suffix=".json", dir=os.path.join(ROOT, "factory", "defaults"))
        self.addCleanup(os.remove, path)
        with os.fdopen(handle, "w") as out:
            json.dump(flow, out)
        return workflow.load(path)

    def rejected(self, change, message):
        with self.assertRaisesRegex(FactoryError, message):
            self.load(change)

    def test_a_custom_step_is_accepted(self):
        flow = self.load(lambda s: s[1]["steps"].insert(1, {"id": "lint", "run": "true"}))
        self.assertEqual(flow["steps"][1]["steps"][1]["onFail"], "retry")

    def test_unchecked_commits_are_impossible(self):
        self.rejected(lambda s: s[1]["steps"].pop(1), "must end with guardrails, then commit")
        self.rejected(lambda s: s[1]["steps"].insert(2, {"id": "x", "run": "true"}), "must end with")
        self.rejected(lambda s: s[1]["steps"][1].update(onFail="continue"), "cannot be skipped")
        self.rejected(lambda s: s[3].update(access="write"), "write access")

    def test_other_mistakes(self):
        self.rejected(lambda s: s[2].update(id="review"), "used twice")
        self.rejected(lambda s: s[2].update(run="true"), "exactly one of")
        self.rejected(lambda s: s[3].update(brief={"A": "{nope}"}), "unknown placeholder")
        self.rejected(lambda s: s.pop(0), "first step")
        self.rejected(lambda s: s[2].update(onFail="retry"), "needs a forEach")
        self.rejected(lambda s: s[2].update(typo=1), "unknown key")
        self.rejected(lambda s: s.append({"id": "report", "uses": "report"}), "must be one of")


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="factory-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "repo")
        self.plan = os.path.join(self.tmp, "plan.json")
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
            {"version": 1, "workers": {"fake": fake}, "roles": {"builder": "fake", "reviewer": "fake"}}))
        self.write(".factory/guardrails.json", json.dumps(GUARDRAILS))
        self.commit("start")
        git(self.root, "config", "user.name", "t")      # approve records it
        git(self.root, "switch", "-q", "-c", "demo-1")
        self.approved(SPEC)     # and commits it
        self.base = git(self.root, "rev-parse", "HEAD").stdout.strip()

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8") as handle:
            return handle.read()

    def approved(self, text):
        """The spec with this text, approved and not committed."""
        self.write(DOC, text)
        if os.path.exists(APPROVAL):
            os.remove(APPROVAL)
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def subjects(self):
        """What came after the approval."""
        return git(self.root, "log", "--format=%s", "--reverse", f"{self.base}..HEAD").stdout.splitlines()

    def status(self):
        return git(self.root, "status", "--porcelain").stdout

    def factory(self, *args, calls=()):
        with open(self.plan, "w", encoding="utf-8") as handle:
            json.dump({"calls": list(calls)}, handle)
        out = io.StringIO()
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n")) as raw, \
                contextlib.redirect_stderr(out):
            code = cli.main(list(args))
        self.output = raw.buffer.getvalue().decode() + out.getvalue()
        state = read_json(self.plan)
        self.prompts, self.left = state.get("prompts", []), state["calls"]
        return code

    def reports(self, *results):
        """The committed build reports, oldest first, after checking how each run ended."""
        names = git(self.root, "ls-files", "docs/builds").stdout.split()
        texts = [self.read(name) for name in names]
        self.assertEqual([t.split("\nresult: ")[1].split("\n")[0] for t in texts], list(results))
        for name, text in zip(names, texts):
            self.assertIn("\nrun: " + name[len("docs/builds/demo-1-v1-"):-len(".md")] + "\n", text)
        return texts

    def build(self, *calls):
        return self.factory("build", "DEMO-1", calls=calls)


class OutputTest(RepoCase):
    def test_stdout_becomes_utf8(self):
        raw = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", write_through=True, newline="\n")
        with contextlib.redirect_stdout(raw), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["check", "DEMO-1"])
            self.assertEqual(sys.stdout.encoding, "utf-8")


class Python3OnPathTest(unittest.TestCase):
    def test_python3_is_the_running_python(self):
        before = os.environ["PATH"]
        with evals._python3_on_path():
            folder = os.environ["PATH"].split(os.pathsep)[0]
            self.assertTrue(os.path.isdir(folder))
            result = subprocess.run(shell_argv('python3 -c "import sys; print(sys.version)"'),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(result.stdout.strip(), sys.version.strip(), result.stderr)
        self.assertEqual(os.environ["PATH"], before)
        self.assertFalse(os.path.exists(folder))


class CheckTest(RepoCase):
    def test_json(self):
        self.assertEqual(self.factory("check", "DEMO-1", "--json", "--worker", "builder=fake"), 0)
        data = json.loads(self.output)
        self.assertEqual((data["title"], data["doc"]), ("A thing: small", DOC))
        self.assertEqual(data["chunks"][1]["files"], [{"op": "create", "path": "b.txt", "text": "need"}])

    def test_summary(self):
        self.assertEqual(self.factory("check", "DEMO-1", "--details"), 0)
        self.assertIn("Valid, and fits the repo. approved by t at ", self.output)
        self.assertIn("  chunk 2 (to do): Add b\n      implement: LLM, builder = fake", self.output)
        os.remove(APPROVAL)
        self.assertEqual(self.factory("check", "DEMO-1"), 0)
        self.assertIn("Valid, and fits the repo. DEMO-1 version 1 is not approved", self.output)

    def test_problems(self):
        self.write(DOC, SPEC.replace("covers: None", "covers: AC7").replace("- create `a.txt`: need", "a.txt"))
        self.assertEqual(self.factory("check", "DEMO-1", "--json"), 2)
        self.assertIn(f"{DOC}:35: ", self.output)
        self.assertNotIn("{", self.output)
        self.write(DOC, SPEC)
        self.write("a.txt", "x")
        self.assertEqual(self.factory("check", "DEMO-1"), 2)
        self.assertIn("create `a.txt`, but it already exists", self.output)

    def test_old_format(self):
        self.write("docs/specs/demo/demo-3-old.md", "---\nticket: DEMO-3\nstatus: approved\n---\n")
        git(self.root, "switch", "-q", "-c", "demo-3")      # approve needs the ticket's branch
        for command in ("check", "approve", "build"):
            self.assertEqual(self.factory(command, "DEMO-3"), 2)
            self.assertIn("old format", self.output)

    def test_run_checks(self):
        self.write(DOC, SPEC.replace("## Acceptance", "## Checks\n- own: `true`\n\n## Acceptance").replace(
            "\n## Chunks", "- AC2 [new: own]: It is there.\n\n## Chunks").replace("None\n- create `b", "AC2\n- create `b"))
        self.assertEqual(self.factory("check", "DEMO-1"), 0, self.output)
        self.assertEqual(self.factory("check", "DEMO-1", "--run-checks"), 2)
        self.assertIn("  own  true\n", self.output)
        self.assertIn("check own passes already", self.output)


class BuildTest(RepoCase):
    def test_a_clean_build(self):
        first = done(a="1")
        first["answer"]["deviations"] = ["Named it\ndifferently"]
        self.assertEqual(self.build(first, done(b="2"), review("minor")), 0, self.output)
        self.assertEqual(self.subjects(), ["DEMO-1 Add a", "DEMO-1 Add b", "DEMO-1 Record build result"])
        self.assertEqual(self.status(), "")
        self.assertEqual(self.read(DOC), SPEC)
        report, = self.reports("passed")
        self.assertIn("| 2 | Add b | 1 |", report)
        self.assertIn("\nreview: clean\nchecks: pass\n", report)
        self.assertIn("- Chunk 1: Deviation: Named it differently", report)
        self.assertTrue(report.startswith("---\ntype: Build Report\n"))
        self.assertIn("**minor** `a.txt:1`", report)
        files = git(self.root, "show", "--name-only", "--format=", "HEAD~2").stdout.split()
        self.assertEqual(sorted(files), ["a.txt"])
        self.assertTrue(self.prompts[0].count("Chunk: 1") == 1 and "Guardrails:" not in
                        self.prompts[0].split("# Your brief")[1].split("# Your answer")[0])
        line = next(l for l in self.prompts[2].splitlines() if l.startswith("Diff: .factory"))
        self.assertIn("+++ b/b.txt", self.read(line.split()[1]))

    def test_a_failed_check_is_retried_with_its_report(self):
        self.assertEqual(self.build(done(a="BAD"), done(a="ok"), done(b="2"), review()), 0, self.output)
        self.assertIn("| 1 | Add a | 2 |", self.reports("passed")[0])
        line = next(l for l in self.prompts[1].splitlines() if l.startswith("Guardrails: .factory"))
        self.assertEqual(read_json(line.split(": ")[1])["failures"][0]["id"], "no-bad")

    def test_the_cap_parks_and_resume_finishes(self):
        self.assertEqual(self.build(done(a="BAD"), done(a="BAD"), done(b="never")), 1)
        self.assertEqual(len(self.left), 1)
        self.assertEqual(self.subjects(), ["DEMO-1 Record build result"])
        self.assertEqual(self.status(), "?? a.txt\n")
        self.assertIn("Parked, a person has to decide", self.output)
        self.write("a.txt", "fixed by hand")
        self.assertEqual(self.build(done(b="2"), review()), 0, self.output)
        self.assertIn("| 1 | Add a | 1 resumed |", self.reports("parked", "passed")[1])

    def test_resume_with_failing_work_goes_to_a_worker(self):
        self.assertEqual(self.build(done(a="BAD"), done(a="BAD")), 1)
        self.assertEqual(self.status(), "?? a.txt\n")
        self.assertEqual(self.build(done(a="ok"), done(b="2"), review()), 0, self.output)
        self.assertIn("Guardrails: .factory", self.prompts[0])

    def test_a_stopped_worker_parks_without_retry(self):
        stop = done(a="half")
        stop["answer"].update(status="STOPPED", escalation="the plan is wrong")
        self.assertEqual(self.build(stop, done(a="1")), 1)
        self.assertEqual(len(self.left), 1)
        self.assertIn("the plan is wrong", self.output)

    def test_files_outside_the_chunk_and_protected_files_fail(self):
        bad = done(a="1", z="2")
        bad["files"]["CLAUDE.md"] = "new rules"
        self.assertEqual(self.build(bad, bad), 1)
        self.assertIn("protected CLAUDE.md, scope CLAUDE.md, scope z.txt", self.output)
        self.assertEqual(self.subjects(), ["DEMO-1 Record build result"])

    def test_a_worker_that_commits_is_parked(self):
        sneaky = done(a="1")
        sneaky["shell"] = "git add a.txt && git commit -q -m sneaky"
        self.assertEqual(self.build(sneaky, done(a="1")), 1)
        self.assertEqual(len(self.left), 1)
        self.assertIn("something was committed", self.output)

    def test_a_workers_spec_edit_is_dropped(self):
        edit = done(a="1")
        edit["files"][DOC] = SPEC.replace("`b.txt`", "`**`")
        self.assertEqual(self.build(edit, done(b="2"), review()), 0, self.output)
        self.assertEqual(self.read(DOC), SPEC)

    def test_approved_specs_are_locked(self):
        other = DOC.replace("demo-1-thing", "demo-5-other")
        self.write(other, "text")
        self.write(other.replace(".md", ".approval.json"), "{}")
        self.approved(SPEC.replace("- create `a.txt`", "- change `docs/**`: all\n- create `a.txt`"))
        self.commit("more")
        edit = done(a="1")
        edit["files"].update({other: "x", APPROVAL: "{}"})
        self.assertEqual(self.build(edit, edit), 1)
        self.assertIn(f"protected {APPROVAL}, protected {other}", self.output)

    def test_a_worker_that_changes_nothing_is_parked(self):
        self.assertEqual(self.build(done(), done()), 1)
        self.assertIn("missing a.txt", self.output)
        git(self.root, "switch", "-q", "demo-1")        # approve works on the ticket's branch
        self.write("seed.txt", "x")
        self.approved(SPEC.replace("create `a.txt`", "change `seed.txt`"))
        self.commit("seed")
        self.assertEqual(self.build(done()), 1)
        self.assertIn("changed no file", self.output)

    def test_a_listed_change_that_was_not_needed(self):
        self.write("seed.txt", "x")
        self.approved(SPEC.replace("- create `a.txt`", "- change `seed.txt`: maybe\n- create `a.txt`"))
        self.commit("seed")
        self.assertEqual(self.build(done(a="1"), done(b="2"), review()), 0, self.output)
        self.assertIn("## Listed under change, but not changed\n\n- Chunk 1: `seed.txt`\n",
                      self.reports("passed")[0])

    def test_unusable_answers_are_errors(self):
        for call, message in (({"raw": "sorry"}, "not JSON"), ({"answer": {}}, "does not fit the schema"),
                              ({"answer": {}, "exit": 3}, "exited 3")):
            self.assertEqual(self.build(call), 2)
            self.assertIn(message, self.output)
            self.assertEqual(self.status(), "")

    def test_a_reviewer_cannot_change_the_repo(self):
        meddling = review()
        meddling["files"] = {"a.txt": "changed"}
        self.assertEqual(self.build(done(a="1"), done(b="2"), meddling), 0, self.output)
        self.assertIn("a read-only worker changed the repo", self.output)

    def test_serious_findings_are_recorded_not_fixed(self):
        self.assertEqual(self.build(done(a="1"), done(b="2"), review("blocker", "nit")), 0)
        self.assertIn("\nreview: violations\n", self.reports("passed")[0])

    def test_where_a_build_may_start(self):
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--ff-only", "demo-1")
        self.assertEqual(self.build(), 2)       # no checkout has the ticket's branch
        self.assertIn("factory start DEMO-1", self.output)
        git(self.root, "switch", "-q", "demo-1")
        self.write("stray.txt", "x")
        self.assertEqual(self.build(), 2)
        self.assertIn("stray.txt", self.output)
        os.remove("stray.txt")
        git(self.root, "rm", "-q", ".factory/guardrails.json")
        git(self.root, "commit", "-q", "-m", "no guardrails")
        self.assertEqual(self.build(), 2)
        self.assertIn("guardrails.json is not in HEAD", self.output)

    def test_an_uncommitted_spec_is_committed_first(self):
        self.approved(SPEC.replace("More files", "Other files"))
        git(self.root, "reset", "-q", "--soft", "HEAD~")    # as if the approval were not committed
        self.assertEqual(self.build(done(a="1"), done(b="2"), review()), 0, self.output)
        self.assertEqual(self.subjects()[0], "DEMO-1 Add design doc")

    def test_a_build_continues_where_it_stopped(self):
        self.assertEqual(self.build(done(a="1"), {"raw": "x"}), 2)
        self.assertEqual(self.build(done(b="2"), review()), 0, self.output)
        self.assertEqual(self.subjects(), ["DEMO-1 Add a", "DEMO-1 Record build result", "DEMO-1 Add b",
                                           "DEMO-1 Record build result"])

    def test_one_build_at_a_time(self):
        self.write(".factory/runs/.gitignore", "*\n")
        self.write(".factory/runs/lock", "1")
        self.assertEqual(self.build(), 2)
        self.assertIn("another build is running", self.output)


class ReportTest(RepoCase):
    def hook(self, script):
        path = os.path.join(self.root, ".git", "hooks", "pre-commit")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\n" + script + "\n")
        os.chmod(path, 0o755)

    def test_a_parked_run_and_its_resume_leave_two(self):
        stop = done(a="half")
        stop["answer"].update(status="STOPPED", escalation="the plan\nis wrong")
        stop["files"][DOC] = SPEC + "\n"
        self.assertEqual(self.build(stop), 1)
        text, = self.reports("parked")
        self.assertIn("## Why it stopped\n\n> Chunk 1, writing the code, attempt 1 of 2: the plan\n> is wrong\n", text)
        self.assertIn("| 1 | Add a | not finished |", text)
        self.assertIn("\nreview: none\nchecks: not-run\n", text)
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").stdout.split(),
                         git(self.root, "ls-files", "docs/builds").stdout.split())
        self.assertEqual(self.status(), f" M {DOC}\n?? a.txt\n")
        self.assertEqual(self.build(), 2)
        self.assertIn("approved with another text", self.output)
        git(self.root, "checkout", "-q", "--", DOC)
        self.assertEqual(self.build(done(b="2"), review()), 0, self.output)
        _, text = self.reports("parked", "passed")
        self.assertNotIn("Why it stopped", text)
        self.assertIn("| 1 | Add a | 1 resumed |", text)
        self.assertEqual(self.status(), "")

    def test_a_failed_run(self):
        # Fails once b.txt is there, but names only a.txt: not run after chunk 2, so it fails in verify.
        self.write(".factory/guardrails.json", json.dumps(dict(GUARDRAILS, checks=[
            *GUARDRAILS["checks"], {"id": "late", "run": "! test -e b.txt", "paths": ["a.txt"]}])))
        self.commit("late check")
        self.assertEqual(self.build(done(a="1"), done(b="2")), 1, self.output)
        text, = self.reports("failed")
        self.assertIn("\nchecks: fail\n", text)
        self.assertIn("> Checking the finished work: check late", text)
        self.assertIn(f"\nhead: \"{git(self.root, 'rev-parse', 'HEAD~1').stdout.strip()}\"\n", text)
        self.assertEqual(self.status(), "")

    def test_an_error_and_an_interrupted_run(self):
        self.assertEqual(self.build({"raw": "sorry"}), 2)
        with mock.patch.object(steps, "call", side_effect=KeyboardInterrupt):
            self.assertEqual(self.build(), 2)
        self.reports("error", "interrupted")

    def test_none_before_preflight_has_passed(self):
        self.write("stray.txt", "x")
        self.assertEqual(self.build(), 2)
        self.reports()
        self.assertNotIn("Build report", self.output)

    @unittest.skipIf(os.name == "nt", "needs an executable script")
    def test_a_report_that_cannot_be_committed(self):
        ledger = "docs/specs/token-ledger/DEMO-1.csv"
        real = steps.call

        def with_usage(*args):
            return real(*args)[0], {"input": 1, "output": 2, "cacheRead": 3, "cacheWrite": 4}, 0.25

        self.hook("if grep -q BAD a.txt; then echo tests are red >&2; exit 1; fi")
        with mock.patch.object(steps, "call", with_usage):
            self.assertEqual(self.build(done(a="BAD"), done(a="BAD")), 1)
            self.assertIn("Parked, a person has to decide", self.output)
            self.assertIn("tests are red", self.output)
            self.reports()
            self.assertEqual(self.status(), "?? a.txt\n")
            self.assertFalse(os.path.exists(ledger))
            kept, = glob.glob(".factory/runs/DEMO-1/*/demo-1-v1-*.md")
            self.assertIn(f"Build report: {kept}", self.output)
            self.assertIn("\nresult: parked\n", self.read(kept))
            self.write("a.txt", "ok")
            self.assertEqual(self.build(done(b="2"), review()), 0, self.output)
        self.reports("passed")
        # The first run's calls were in no committed ledger yet, so they are now.
        self.assertEqual(self.read(ledger).splitlines()[1].split(",")[5:10], ["0", "40", "4", "40", "phase"])

    @unittest.skipIf(os.name == "nt", "needs an executable script")
    def test_a_passed_run_stays_passed_without_its_report(self):
        self.hook("if git diff --cached --name-only | grep -q docs/builds; then exit 1; fi")
        self.assertEqual(self.build(done(a="1"), done(b="2"), review()), 0, self.output)
        self.assertIn("could not be committed", self.output)
        self.assertEqual(self.status(), "")


class ClaudeAdapterTest(RepoCase):
    """The claude adapter against a stand-in `claude` program, so without a call to a model."""

    def install(self, reply):
        folder = os.path.join(self.tmp, "bin")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "claude"), "w") as handle:
            handle.write(f"#!{sys.executable}\nimport json, sys\n"
                         f"json.dump(sys.argv, open({os.path.join(self.tmp, 'argv')!r}, 'w'))\n"
                         f"sys.stdin.read()\nprint({json.dumps(reply)!r})\n")
        os.chmod(os.path.join(folder, "claude"), 0o755)
        patch = mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]})
        patch.start()
        self.addCleanup(patch.stop)

    def call(self, access="write"):
        schema = os.path.join(ROOT, "factory", "schemas", "review-output.schema.json")
        worker = {"name": "w", "adapter": "claude", "model": "m", "effort": "low", "maxCostUsd": 1}
        answer = workers.call(worker, self.root, "p", schema, access, os.path.join(self.tmp, "step"))
        return answer, read_json(os.path.join(self.tmp, "argv"))

    @unittest.skipIf(os.name == "nt", "needs an executable script")
    def test_flags_usage_and_errors(self):
        self.install({"is_error": False, "subtype": "success", "total_cost_usd": 0.5,
                      "usage": {"input_tokens": 1, "output_tokens": 2}, "structured_output":
                      {"findings": [], "docDrift": []}})
        (answer, usage, cost), argv = self.call("read")
        self.assertEqual((usage["output"], cost), (2, 0.5))
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Grep,Glob")
        self.assertIn("Edit", self.call()[1][self.call()[1].index("--allowedTools") + 1])
        self.install({"is_error": True, "subtype": "error_max_budget_usd", "total_cost_usd": 1.0})
        with self.assertRaisesRegex(workers.WorkerError, "error_max_budget_usd") as caught:
            self.call()
        self.assertEqual(caught.exception.cost, 1.0)


class LedgerTest(RepoCase):
    def test_usage_of_every_run_is_recorded_once(self):
        def with_usage(*args):
            answer, _, _ = real(*args)
            return answer, {"input": 1, "output": 2, "cacheRead": 3, "cacheWrite": 4}, 0.25

        real = steps.call
        with mock.patch.object(steps, "call", with_usage):
            self.assertEqual(self.build(done(a="BAD"), done(a="BAD")), 1)
            self.write("a.txt", "ok")
            self.assertEqual(self.build(done(b="1"), review()), 0, self.output)
        rows = [l.split(",") for l in self.read("docs/specs/token-ledger/DEMO-1.csv").splitlines()]
        self.assertEqual([r[5:10] for r in rows if r[9] == "phase"], [["0", "20", "2", "20", "phase"]] * 2)
        self.assertEqual([r[10:14] for r in rows if r[10] == "factory:implement"],
                         [["factory:implement", "", "2", "pass:2"], ["factory:implement", "", "1", "pass:1"]])
        for text in self.reports("parked", "passed"):
            self.assertIn("cost_usd: 0.50", text)


class EvalTest(RepoCase):
    def test_a_good_and_a_bad_worker(self):
        with open(os.path.join(evals.CASES, "review", "accepts-clean-change", "case.json")) as handle:
            self.assertIn("review", handle.read())
        self.assertEqual(self.factory("eval", "review/accepts-clean-change", "--trials", "2",
                                      calls=[review(), review("major")]), 1, self.output)
        self.assertIn("50% of 2 trial(s)", self.output)
        path = self.output.strip().splitlines()[-1].split(": ")[1]
        self.assertEqual(self.factory("eval", "review/accepts-clean-change", "--baseline", path,
                                      calls=[review("nit")]), 0, self.output)
        self.assertIn("pass rate 50% -> 100%", self.output)

    def test_hidden_tests_decide(self):
        wrong = {"files": {"textkit.py": "def slugify(text, limit=40):\n    return text\n\n\n"
                           "def shorten(text, limit):\n    return text[:limit]\n",
                           "tests/test_textkit.py": SLUG_TESTS},
                 "answer": done()["answer"]}
        self.assertEqual(self.factory("eval", "implement/new-function", calls=[wrong]), 1)
        self.assertIn("command: exit 1", self.output)

    def test_every_spec_can_be_read(self):
        for _, folder in evals.find("all"):
            doc = read_json(os.path.join(folder, "case.json"))["input"]["doc"]
            with open(os.path.join(folder, "repo", doc), "rb") as handle:
                self.assertEqual(contract.parse(handle.read(), doc)[1], [], folder)

    def test_cases_without_an_llm(self):
        self.assertEqual(self.factory("eval", "guardrails"), 0, self.output)

    def test_the_brief_has_a_progress_file_without_chunks(self):
        self.assertEqual(self.factory("eval", "review/finds-planted-bug", calls=[review()]), 1)
        self.assertIn("\nProgress: .factory", self.prompts[0])


class IdentityTest(unittest.TestCase):
    """identity() and what it names. A real install has a `scripts` folder beside the code."""

    def install_layout(self):
        folder = tempfile.mkdtemp(prefix="factory-here-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.mkdir(os.path.join(folder, "scripts"))
        patch = mock.patch.object(common, "HERE", folder)
        patch.start()
        self.addCleanup(patch.stop)
        return folder

    def metadata(self, text):
        dist = mock.Mock()
        dist.read_text.return_value = text
        patch = mock.patch("importlib.metadata.distribution", return_value=dist)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_checkout(self):
        with mock.patch("importlib.metadata.distribution", side_effect=AssertionError("read")):
            self.assertEqual(common.identity(), f"{__version__} (checkout)")

    def test_an_install_with_a_commit(self):
        self.install_layout()
        self.metadata(json.dumps({"url": "x", "vcs_info": {"vcs": "git", "commit_id": "a1b2c3d4e5f6a7"}}))
        self.assertEqual(common.identity(), f"{__version__} (a1b2c3d4e5)")

    def test_an_install_without_a_commit(self):
        self.install_layout()
        self.metadata(None)
        self.assertEqual(common.identity(), __version__)
        self.metadata(json.dumps({"url": "file:///x", "dir_info": {}}))
        self.assertEqual(common.identity(), __version__)

    def test_broken_metadata(self):
        self.install_layout()
        self.metadata("{not json")
        self.assertEqual(common.identity(), __version__)

    def test_without_the_package(self):
        self.install_layout()
        with mock.patch("importlib.metadata.distribution", side_effect=importlib.metadata.PackageNotFoundError):
            self.assertEqual(common.identity(), __version__)


class VersionAndTemplateTest(unittest.TestCase):
    def run_outside_a_repo(self, *args):
        folder = tempfile.mkdtemp(prefix="factory-outside-")
        self.addCleanup(shutil.rmtree, folder, True)
        old = os.getcwd()
        self.addCleanup(os.chdir, old)
        os.chdir(folder)
        out = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n")
        with contextlib.redirect_stdout(out):
            try:
                code = cli.main(list(args))
            except SystemExit as exc:
                code = exc.code
        return code, out.buffer.getvalue().decode("utf-8")

    def test_version(self):
        code, text = self.run_outside_a_repo("--version")
        self.assertEqual(code, 0)
        self.assertEqual(text.strip(), f"factory {common.identity()}, spec format {contract.SPEC_FORMAT}, "
                                       f"close format {contract.CLOSE_FORMAT}")

    def test_template_is_the_file(self):
        code, text = self.run_outside_a_repo("template")
        self.assertEqual(code, 0)
        with open(os.path.join(ROOT, "factory", "spec-template.md"), encoding="utf-8", newline="") as handle:
            self.assertEqual(text, handle.read())
        self.assertIn("spec_format: " + contract.SPEC_FORMAT, text)

    def test_template_through_a_real_pipe_is_the_file_bytes(self):
        # A real process and pipe, so the Windows CI job sees any \n -> \r\n translation.
        folder = tempfile.mkdtemp(prefix="factory-outside-")
        self.addCleanup(shutil.rmtree, folder, True)
        result = subprocess.run([sys.executable, os.path.join(ROOT, "factory"), "template"], cwd=folder,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(os.path.join(ROOT, "factory", "spec-template.md"), "rb") as handle:
            self.assertEqual(result.stdout, handle.read())
        self.assertNotIn(b"\r\n", result.stdout)


class OwnRepoTest(RepoCase):
    def test_a_build_refuses_when_git_tracks_the_running_code(self):
        self.write("code/mod.py", "x = 1\n")
        self.commit("code")
        before = (git(self.root, "branch", "--list").stdout, self.status())
        with mock.patch.object(common, "HERE", os.path.join(self.root, "code")):
            self.assertEqual(self.build(done(a="1")), 2)
        self.assertIn("inside the repo it would build", self.output)
        self.assertIn("uv tool install git+https://github.com/phiwer/claude-workflow", self.output)
        self.assertEqual((git(self.root, "branch", "--list").stdout, self.status()), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".factory", "runs", "DEMO-1")))     # approve makes .factory/runs

    def test_not_when_git_ignores_it(self):
        self.write(".gitignore", "venv/\n")
        self.write("venv/lib/mod.py", "x = 1\n")
        self.commit("ignored")
        with mock.patch.object(common, "HERE", os.path.join(self.root, "venv", "lib")):
            common.refuse_own_repo(self.root)

    def test_not_when_outside_the_repo(self):
        common.refuse_own_repo(self.root)


class DefaultBranchTest(RepoCase):
    def test_same_named_tag_does_not_change_the_default_branch(self):
        git(self.root, "update-ref", "refs/remotes/origin/trunk", "HEAD")
        git(self.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        git(self.root, "tag", "origin/trunk")
        self.assertEqual(common.default_branch(self.root), "trunk")

    def test_same_named_tag_origin_head_outside_the_remote_falls_back(self):
        git(self.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/heads/demo-1")
        self.assertEqual(common.default_branch(self.root), "main")


class FactoryNamedTest(RepoCase):
    def test_report_and_run_json(self):
        self.assertEqual(self.build(done(a="1"), done(b="2"), review()), 0, self.output)
        report, = self.reports("passed")
        self.assertIn('\nrun: ', report)
        self.assertIn(f'\nfactory: "{common.identity()}"\n', report)
        self.assertLess(report.index("\nrun: "), report.index("\nfactory: "))
        path, = glob.glob(os.path.join(self.root, ".factory", "runs", "*", "*", "run.json"))
        self.assertEqual(read_json(path)["factory"], common.identity())

    def test_results_json(self):
        self.assertEqual(self.factory("eval", "guardrails"), 0, self.output)
        path = self.output.strip().splitlines()[-1].split(": ", 1)[1]
        self.assertEqual(read_json(path)["factory"], common.identity())


if __name__ == "__main__":
    unittest.main()
