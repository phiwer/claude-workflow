"""Tests for the factory. Run with: python3 -m unittest discover -s phiwer/factory/tests

The build tests run the real engine, git and run-guardrails.py in a temporary repo. Only the LLM
is replaced, by fake_worker.py through the `command` adapter.
"""
import contextlib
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
PLUGIN = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PLUGIN)

from factory import cli, evals, spec as specs, workers, workflow  # noqa: E402
from factory.common import FactoryError, git, read_json, schema_errors  # noqa: E402
from factory.engine import decide  # noqa: E402
from factory.steps import derive_verdict  # noqa: E402

DOC = "docs/specs/demo/demo-1-thing.md"
SPEC = """---
title: "A thing: small"   # quoted
ticket: DEMO-1
status: approved        # draft | approved
tier: medium
---

# A thing

## Implementation

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `a.txt` | Add | Need |
| 2 | `b.txt` | Add | Need |

### Chunk progress
Ticked per chunk.
- [ ] Chunk 1: Add a
- [ ] Chunk 2: Add b

## Verification
- Files exist

## As-built
Filled in later.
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
        flow = read_json(os.path.join(PLUGIN, "factory", "defaults", "build.json"))
        change(flow["steps"])
        # Next to the default file, because prompt and schema paths are relative to it.
        handle, path = tempfile.mkstemp(suffix=".json", dir=os.path.join(PLUGIN, "factory", "defaults"))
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
        self.write(".claude/guardrails.json", json.dumps(GUARDRAILS))
        self.write(DOC, SPEC)
        self.commit("start")

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8") as handle:
            return handle.read()

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def subjects(self):
        return git(self.root, "log", "--format=%s", "--reverse", "main..HEAD").stdout.splitlines()

    def status(self):
        return git(self.root, "status", "--porcelain").stdout

    def factory(self, *args, calls=()):
        with open(self.plan, "w", encoding="utf-8") as handle:
            json.dump({"calls": list(calls)}, handle)
        out = io.StringIO()
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), write_through=True)) as raw, \
                contextlib.redirect_stderr(out):
            code = cli.main(list(args))
        self.output = raw.buffer.getvalue().decode() + out.getvalue()
        state = read_json(self.plan)
        self.prompts, self.left = state.get("prompts", []), state["calls"]
        return code

    def build(self, *calls, args=("--branch", "work")):
        return self.factory("build", "DEMO-1", *args, calls=calls)


class SpecTest(RepoCase):
    def test_build_input(self):
        self.assertEqual(self.factory("check", "DEMO-1", "--json"), 0)
        data = json.loads(self.output)
        self.assertEqual(data["title"], "A thing: small")
        self.assertEqual(data["chunks"][1], {"number": 2, "title": "Add b", "files": ["b.txt"], "done": False})

    def test_bad_input_is_refused(self):
        for old, new, message in (
                ("status: approved", "status: draft", "status: must be one of approved"),
                ("ticket: DEMO-1\n", "", "ticket"),
                ("- [ ] Chunk 2: Add b\n", "", "Chunk progress lists"),
                ("Chunk 2: Add b", "Chunk 2", "title: must not be empty"),
                ("| `b.txt` |", "| b |", "without a backticked path")):
            self.write(DOC, SPEC.replace(old, new))
            self.assertEqual(self.factory("check", "DEMO-1"), 2, old)
            self.assertIn(message, self.output)

    def test_edits(self):
        text = specs.tick(SPEC, 1, "2")
        self.assertIn("- [x] Chunk 1: Add a (attempts: 2)\n", text)
        self.assertIn("(attempts: 1)\n\n## Verification", specs.tick(SPEC, 2, "1"))
        text = specs.set_review_line(specs.set_review_line(text, "- Build review: X"), "- Build review: Y")
        self.assertNotIn("review: X", text)
        self.assertIn("- [ ] Chunk 2: Add b\n- Build review: Y\n\n## Verification", text)
        self.assertTrue(specs.add_lines(text, "## As-built", ["- n"]).endswith("Filled in later.\n- n\n"))


class BuildTest(RepoCase):
    def test_a_clean_build(self):
        first = done(a="1")
        first["answer"]["deviations"] = ["Named it\ndifferently"]
        self.assertEqual(self.build(first, done(b="2"), review("minor")), 0, self.output)
        self.assertEqual(self.subjects(), ["DEMO-1 Add a", "DEMO-1 Add b", "DEMO-1 Record build result"])
        self.assertEqual(self.status(), "")
        doc = self.read(DOC)
        self.assertIn("- [x] Chunk 2: Add b (attempts: 1)", doc)
        self.assertIn("- Build review: CLEAN after 1 pass(es) on ", doc)
        self.assertIn("- Chunk 1: Named it differently", doc)
        report = self.read("docs/builds/demo-1-build.md")
        self.assertTrue(report.startswith("---\ntype: Build Report\n"))
        self.assertIn("**minor** `a.txt:1`", report)
        files = git(self.root, "show", "--name-only", "--format=", "HEAD~2").stdout.split()
        self.assertEqual(sorted(files), sorted(["a.txt", DOC]))
        self.assertTrue(self.prompts[0].count("Chunk: 1") == 1 and "Guardrails:" not in
                        self.prompts[0].split("# Your brief")[1].split("# Your answer")[0])
        self.assertNotIn("model: opus", self.prompts[0])
        line = next(l for l in self.prompts[2].splitlines() if l.startswith("Diff: .factory"))
        self.assertIn("+++ b/b.txt", self.read(line.split()[1]))

    def test_a_failed_check_is_retried_with_its_report(self):
        self.assertEqual(self.build(done(a="BAD"), done(a="ok"), done(b="2"), review()), 0, self.output)
        self.assertIn("(attempts: 2)", self.read(DOC))
        line = next(l for l in self.prompts[1].splitlines() if l.startswith("Guardrails: .factory"))
        self.assertEqual(read_json(line.split(": ")[1])["failures"][0]["id"], "no-bad")

    def test_the_cap_parks_and_resume_finishes(self):
        self.assertEqual(self.build(done(a="BAD"), done(a="BAD"), done(b="never")), 1)
        self.assertEqual(len(self.left), 1)
        self.assertEqual(self.subjects(), [])
        self.assertIn("PARKED", self.output)
        self.assertEqual(self.build(done(a="x")), 2)
        self.assertIn("uncommitted changes", self.output)
        self.write("a.txt", "fixed by hand")
        self.assertEqual(self.build(done(b="2"), review(), args=("--branch", "work", "--resume")), 0, self.output)
        self.assertIn("Chunk 1: Add a (attempts: 1 resumed)", self.read(DOC))

    def test_resume_with_failing_work_goes_to_a_worker(self):
        git(self.root, "switch", "-q", "-c", "work")
        self.write("a.txt", "BAD")
        self.assertEqual(self.build(done(a="ok"), done(b="2"), review(), args=("--resume",)), 0, self.output)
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
        self.assertEqual(self.subjects(), [])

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
        self.assertNotIn("`**`", self.read(DOC))

    def test_a_worker_that_changes_nothing_is_parked(self):
        self.assertEqual(self.build(done()), 1)
        self.assertIn("changed no file", self.output)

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
        self.assertIn("- Build review: VIOLATIONS: 1 blocker/major", self.read(DOC))

    def test_where_a_build_may_start(self):
        self.assertEqual(self.build(args=()), 2)
        self.assertIn("on main", self.output)
        self.write("stray.txt", "x")
        self.assertEqual(self.build(), 2)
        self.assertIn("stray.txt", self.output)
        os.remove("stray.txt")
        git(self.root, "switch", "-q", "main")
        git(self.root, "rm", "-q", ".claude/guardrails.json")
        git(self.root, "commit", "-q", "-m", "no guardrails")
        self.assertEqual(self.build(args=("--branch", "other")), 2)
        self.assertIn("guardrails.json not found", self.output)

    def test_an_uncommitted_spec_is_committed_first(self):
        self.write(DOC, SPEC.replace("tier: medium", "tier: large"))
        self.assertEqual(self.build(done(a="1"), done(b="2"), review()), 0, self.output)
        self.assertEqual(self.subjects()[0], "DEMO-1 Add design doc")

    def test_an_existing_branch_continues_where_it_was(self):
        self.assertEqual(self.build(done(a="1"), {"raw": "x"}), 2)
        git(self.root, "switch", "-q", "main")
        self.assertEqual(self.build(done(b="2"), review()), 0, self.output)
        self.assertEqual(self.subjects(), ["DEMO-1 Add a", "DEMO-1 Add b", "DEMO-1 Record build result"])

    def test_one_build_at_a_time(self):
        self.write(".factory/runs/.gitignore", "*\n")
        self.write(".factory/runs/lock", "1")
        self.assertEqual(self.build(), 2)
        self.assertIn("another build is running", self.output)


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
        schema = os.path.join(PLUGIN, "factory", "schemas", "review-output.schema.json")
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
        from factory import steps

        def with_usage(*args):
            answer, _, _ = real(*args)
            return answer, {"input": 1, "output": 2, "cacheRead": 3, "cacheWrite": 4}, 0.25

        real = steps.call
        with mock.patch.object(steps, "call", with_usage):
            self.assertEqual(self.build(done(a="BAD"), done(a="BAD")), 1)
            self.write("a.txt", "ok")
            self.assertEqual(self.build(done(b="1"), review(), args=("--resume",)), 0, self.output)
        rows = [l.split(",") for l in self.read("docs/specs/token-ledger/DEMO-1.csv").splitlines()]
        self.assertEqual(rows[1][5:10], ["0", "40", "4", "40", "phase"])
        self.assertEqual(rows[2][10:14], ["factory:implement", "", "3", "pass:3"])
        self.assertIn("cost_usd: 1.00", self.read("docs/builds/demo-1-build.md"))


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
                           "def shorten(text, limit):\n    return text[:limit]\n"},
                 "answer": done()["answer"]}
        self.assertEqual(self.factory("eval", "implement/new-function", calls=[wrong]), 1)
        self.assertIn("command: exit 1", self.output)

    def test_cases_without_an_llm(self):
        self.assertEqual(self.factory("eval", "guardrails"), 0, self.output)


if __name__ == "__main__":
    unittest.main()
