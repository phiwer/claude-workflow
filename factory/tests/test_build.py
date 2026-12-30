"""Builds the fixture spec from its approval to its report, with fake_worker.py instead of an LLM. Run
with: python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import cli, steps  # noqa: E402
from factory.common import (changed_files, commit_paths, git, read_json, run_guardrails,  # noqa: E402
                            run_process)  # noqa: E402
from test_approval import APPROVAL, DOC, DOC2, FixtureCase  # noqa: E402

TEXTKIT = '''def shortened(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"
'''
SLUGIFY = '''

def slugify(text, limit=40):
    words = "".join(c if c.isascii() and c.isalnum() else " " for c in text.lower()).split()
    if not words:
        raise ValueError("no usable characters")
    return "-".join(words)[:limit].strip("-")
'''
TEST_SHORTENED = '''import unittest
from textkit import shortened

class ShortenedTest(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(shortened("abcdef", 4), "abc…")
'''
TEST_SLUGIFY = '''import unittest
from textkit import slugify

class SlugifyTest(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")
        self.assertRaises(ValueError, slugify, "!")
'''
REPORT = "from textkit import shortened\n\ndef report_line(title):\n    return \"* \" + shortened(title, 10)\n"


def call(files, shell="", **answer):
    return {"files": files, "shell": shell, "answer": {
        "status": "DONE", "summary": "s", "tests": "t", "deviations": [], "docGaps": [],
        "escalation": "", **answer}}


def chunk_1(**changes):
    files = {"textkit.py": TEXTKIT, "report.py": REPORT, "tests/test_shortened.py": TEST_SHORTENED}
    return call(dict(files, **changes.pop("files", {})),
                "rm -f legacy.py tests/test_textkit.py", **changes)


def chunk_2(**changes):
    return call({"textkit.py": TEXTKIT + SLUGIFY, "tests/test_slugify.py": TEST_SLUGIFY,
                 "CHANGELOG.md": "# Changelog\n- 1.1: `slugify`\n- 1.0: `shorten` cuts a text\n"}, **changes)


REVIEW = {"answer": {"findings": [], "docDrift": []}}
STOP = {"status": "STOPPED", "escalation": "the plan is wrong"}


class BuildCase(FixtureCase):
    """The fixture with an approved spec, and what a test needs to build it. Has no tests itself."""
    def setUp(self):
        super().setUp()
        self.plan = os.path.join(self.tmp, "plan.json")
        patch = mock.patch.dict(os.environ, {"FAKE_PLAN": self.plan})
        patch.start()
        self.addCleanup(patch.stop)
        fake = {"adapter": "command", "command": [sys.executable, os.path.join(HERE, "fake_worker.py")]}
        self.write(".factory/config.json", json.dumps(
            {"version": 1, "workers": {"fake": fake}, "roles": {"builder": "fake", "reviewer": "fake"}}))
        self.commit("settings")
        git(self.root, "branch", "-f", "main")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)

    def build(self, *calls, args=("DEMO-2",), command="build"):
        with open(self.plan, "w", encoding="utf-8") as handle:
            json.dump({"calls": list(calls)}, handle)
        raw, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with contextlib.redirect_stdout(raw), contextlib.redirect_stderr(err):
            code = cli.main([command, *args])
        self.output = raw.buffer.getvalue().decode() + err.getvalue()
        state = read_json(self.plan)
        self.prompts, self.left = state.get("prompts", []), state["calls"]
        return code

    def refused(self, *texts, args=("DEMO-2",)):
        """Stops in preflight, so without a call to a worker."""
        self.assertEqual(self.build(chunk_1(), args=args), 2, self.output)
        self.assertEqual(len(self.left), 1)
        for text in texts:
            self.assertIn(text, self.output)

    def brief(self, prompt, key):
        """The content of the file that a line of the brief names."""
        line = next(l for l in prompt.split("# Your brief")[1].splitlines() if l.startswith(key + ": "))
        return self.read(line.split(": ", 1)[1].split()[0])

    def results(self, step):
        runs = os.path.join(self.root, ".factory", "runs", "DEMO-2")
        steps = os.path.join(runs, sorted(os.listdir(runs))[-1], "steps")
        return [read_json(os.path.join(steps, name, "result.json")) for name in sorted(os.listdir(steps))
                if step in name]

    def report(self):
        return self.read(git(self.root, "ls-files", "docs/builds").stdout.split()[-1])


class FixtureBuildTest(BuildCase):
    def test_a_clean_build(self):
        before = self.read(DOC), self.read(APPROVAL)
        first = chunk_1(deviations=["named it\ndifferently"], docGaps=["tabs"])
        self.assertEqual(self.build(first, chunk_2(), REVIEW), 0, self.output)
        self.assertEqual((self.read(DOC), self.read(APPROVAL)), before)
        self.assertEqual(changed_files(self.root), {})
        self.assertEqual(git(self.root, "log", "--format=%s", "--reverse", "main..").stdout.splitlines(), [
            "DEMO-2 Approve version 1: Rename shorten and add slugs", "DEMO-2 Rename shorten to shortened",
            "DEMO-2 Add slugify",
            "DEMO-2 Record build result"])

        # What each worker was told.
        self.assertIn("You implement one chunk of an approved spec", self.prompts[0])
        self.assertEqual(self.brief(self.prompts[0], "Progress"),
                         "# Finished chunks\nNone\n# Checks to run yourself for chunk 1\n"
                         "- rename-tests: `python3 -m unittest tests.test_shortened`\n"
                         "# Checks that the factory runs after you\n"
                         "- tests: `python3 -m unittest discover -s tests -t .`\n")
        text = self.brief(self.prompts[1], "Progress")
        for part in ("## Chunk 1, commit ", "- Deviation: named it differently\n- Spec gap: tabs\n",
                     "legacy.py", "# Checks to run yourself for chunk 2\n- slug-tests: `"):
            self.assertIn(part, text)
        text = self.brief(self.prompts[2], "Progress")
        self.assertIn("- Deviation: named it differently", text)
        self.assertIn("## Chunk 2, commit ", text)
        self.assertNotIn("# Checks to run yourself", text)
        self.assertNotIn("# Checks that the factory runs after you", text)

        ran = [[c["id"] for c in r["output"]["checksRun"]] for r in self.results("guardrails")]
        self.assertEqual(ran, [["tests", "rename-tests"], ["tests", "slug-tests", "rename-tests"]])

        text = self.report()
        for part in ("\nid: DEMO-2\nversion: 1\nsha256: \"" + self.spec()["sha256"] + "\"\nresult: passed\n",
                     "| AC1 | new | slug-tests | fail | not tried | pass |", "| AC4 | unchanged | tests | pass |  | pass |",
                     "| AC5 | manual |  |  |  | to be checked by a person |",
                     "- Chunk 1: Deviation: named it differently\n- Chunk 1: Spec gap: tabs\n"):
            self.assertIn(part, text)
        self.assertNotIn("Listed under change", text)

        self.assertEqual(self.build(args=("DEMO-2", "--run-checks", "--details"), command="check"), 0,
                         self.output)
        self.assertIn("chunk 2 (done)", self.output)
        self.assertIn("Checks: not run, because they show the state before the build", self.output)

    def test_not_approved_or_changed(self):
        self.edit(("typed by hand", "typed by foot"))
        self.refused("approved with another text")
        git(self.root, "checkout", "--", DOC)
        os.remove(os.path.join(self.root, APPROVAL))
        self.refused("DEMO-2 version 1 is not approved; run: factory approve DEMO-2")

    def test_an_approval_that_git_ignores(self):
        self.write(".gitignore", "__pycache__/\n*.approval.json\n")
        git(self.root, "rm", "-q", "--cached", APPROVAL)     # approve committed it
        self.commit("ignore")
        self.refused(f"{APPROVAL} is not the same as in HEAD")

    def test_version_2(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1)
        self.version_2()
        self.refused("is replaced by version 2", args=(DOC,))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("this branch has chunk 1 of version 1", self.err)
        # Approved elsewhere, so that only the branch is wrong.
        found = json.loads(self.read(APPROVAL))
        found["spec"].update(version=2, file=os.path.basename(DOC2), sha256=self.spec(DOC2)["sha256"])
        self.write(APPROVAL.replace(".v1.", ".v2."), json.dumps(found))
        self.refused("this branch has chunk 1 of version 1", "git switch -c demo-2-v2")

    def test_from_a_parked_version_1_to_a_built_version_2(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1)
        self.assertIn("| AC1 | new | slug-tests | fail | not tried | not built |", self.report())
        self.assertIn("| AC3 | new | rename-tests | fail | not tried | not verified |", self.report())
        commands = self.output.split("Run:\n\n")[1].split("\n\nThen write version 2 there.")[0]
        subprocess.run(["sh", "-c", commands], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(git(self.root, "branch", "--show-current").stdout.strip(), "demo-2-v2")
        self.version_2()
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        files = git(self.root, "ls-files", "docs").stdout.split()
        self.assertLessEqual({DOC, APPROVAL, DOC2}, set(files))
        self.assertEqual(sum(f.startswith("docs/builds/demo-2-v1-") for f in files), 1)
        self.assertEqual(sum(f.startswith("docs/builds/demo-2-v2-") for f in files), 1)

    def test_the_repo_has_moved_on(self):
        self.write("other.py", "from textkit import shorten\n")
        self.commit("other")
        self.refused("the repo no longer fits", "other.py", "Otherwise: write version 2")
        self.assertNotIn("--allow-empty", self.output)
        git(self.root, "rm", "-q", "other.py")
        self.write("tests/test_report.py", "import nothing\n")
        self.commit("red")
        self.refused("check tests fails", "git commit --allow-empty", "Otherwise: write version 2")

    def test_lost_progress_lines(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1)
        git(self.root, "stash", "push", "-q", "-u")
        tree = git(self.root, "rev-parse", "HEAD^{tree}").stdout.strip()
        lost = git(self.root, "commit-tree", tree, "-p", "main", "-m", "squashed").stdout.strip()
        git(self.root, "reset", "-q", "--hard", lost)     # the build needs the ticket's branch
        self.refused("there is no such file", "git commit --allow-empty")
        command = next(l for l in self.output.splitlines() if "--allow-empty" in l and "chunk 1 " in l)
        subprocess.run(["sh", "-c", command], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)
        self.assertIn("earlier run |", self.report())

    def test_resume(self):
        """A1 cites legacy.py, which chunk 1 deletes."""
        self.assertEqual(self.build(chunk_1(deviations=["early"]), chunk_2(**STOP)), 1)
        one = git(self.root, "rev-parse", "HEAD~1").stdout.strip()
        self.assertEqual(self.build(REVIEW), 0, self.output)
        self.assertIn("You review an implementation", self.prompts[0])
        text = self.report()
        self.assertIn(f"| 1 | Rename shorten to shortened | commit {one[:10]}, earlier run |", text)
        self.assertIn("| 2 | Add slugify | 1 resumed |", text)
        self.assertIn("- Chunk 1: Deviation: early", text)

    def test_a_hand_fixed_chunk_keeps_the_workers_notes(self):
        bad = {"textkit.py": "broken(\n"}
        self.commit("design")
        # Thrown away before the next build, so these notes must not come back.
        self.assertEqual(self.build(chunk_1(files=bad, deviations=["old"], **{"status": "STOPPED"})), 1)
        git(self.root, "reset", "-q", "--hard")
        git(self.root, "clean", "-q", "-f", "-d", "-e", ".factory")
        self.assertEqual(self.build(chunk_1(files=bad, deviations=["first"], docGaps=["tabs"],
                                            status="STOPPED")), 1)
        # A resumed run that a worker continues and that parks again.
        self.assertEqual(self.build(chunk_1(files=bad, deviations=["second"], status="STOPPED")), 1,
                         self.output)
        self.write("textkit.py", TEXTKIT)
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)
        text = git(self.root, "log", "--format=%B", "--grep=chunk 1 sha256").stdout
        self.assertIn("\n\n- Deviation: first\n- Deviation: second\n- Spec gap: tabs\n\nFactory-Chunk", text)
        self.assertIn("Factory-Worker: fake (unknown)", text)
        self.assertNotIn("old", text)
        self.assertIn("- Deviation: first", self.brief(self.prompts[0], "Progress"))

    def test_notes_of_discarded_work_stay_out_after_an_interrupted_worker(self):
        self.commit("design")
        self.assertEqual(self.build(chunk_1(files={"textkit.py": "broken(\n"}, deviations=["old"],
                                            status="STOPPED")), 1)
        git(self.root, "reset", "-q", "--hard")
        git(self.root, "clean", "-q", "-f", "-d", "-e", ".factory")
        real = steps.call

        def interrupted(*args, **kwargs):
            real(*args, **kwargs)
            raise KeyboardInterrupt
        with mock.patch.object(steps, "call", side_effect=interrupted):
            self.build(chunk_1())
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)
        text = git(self.root, "log", "--format=%B", "--grep=chunk 1 sha256").stdout
        self.assertIn("Factory-Chunk", text)
        self.assertNotIn("old", text)

    def test_resume_after_a_new_mention(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1)
        self.write("other.py", "from textkit import shorten\n")
        git(self.root, "add", "other.py")
        git(self.root, "commit", "-q", "-m", "other", "--", "other.py")
        self.refused("other.py", "git switch -c demo-2-v2")

    def test_resume_on_the_first_chunk_needs_no_baseline(self):
        self.commit("design")
        self.assertEqual(self.build(chunk_1(**STOP)), 1)
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)

    def test_a_mention_that_stays_is_retried(self):
        old = self.read("report.py").replace("import shorten\n", "import shortened as shorten\n")
        self.assertEqual(self.build(chunk_1(files={"report.py": old}), chunk_1(), chunk_2(), REVIEW),
                         0, self.output)
        self.assertIn("impact report.py (mentions shorten)", self.output)
        found = json.loads(self.brief(self.prompts[1], "Guardrails"))
        self.assertEqual((found["result"], found["failures"]),
                         ("fail", [{"kind": "impact", "path": "report.py", "name": "shorten"}]))

    def test_a_fix_after_a_failed_verify(self):
        # A project test that only fails once chunk 2 is committed.
        self.write("tests/test_late.py", "import os, unittest\n\nclass Late(unittest.TestCase):\n"
                   "    def test(self):\n        self.assertFalse(os.path.exists('.git/late'))\n")
        git(self.root, "add", "tests/test_late.py")
        git(self.root, "commit", "-q", "-m", "late test")

        def commit(root, paths, message):
            if "chunk 2 " in message:     # a changed file, so that verify runs the checks again
                self.write("late.txt", "")
                paths = paths + ["late.txt"]
            sha = commit_paths(root, paths, message)
            if "chunk 2 " in message:
                self.write(".git/late", "")
            return sha

        with mock.patch("factory.steps.commit_paths", commit):
            self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 1, self.output)
        self.assertEqual(len(self.left), 1)
        self.assertIn("\nFailed: DEMO-2 version 1, ", self.output)
        self.assertIn("| AC4 | unchanged | tests | pass |  | fail |", self.report())
        self.assertIn("| AC1 | new | slug-tests | fail | not tried | pass |", self.report())
        os.remove(os.path.join(self.root, ".git", "late"))
        self.write("new.py", "from report import report_line\n")     # a `changed` name
        self.refused("new.py", "factory status DEMO-2")
        self.commit("fix")
        self.assertEqual(self.build(REVIEW), 0, self.output)

    def test_leftovers_fail_verify(self):
        def commit(root, paths, message):
            if "chunk 2 " in message:
                self.write("late.py", "# legacy\n")
                paths = paths + ["late.py"]
            return commit_paths(root, paths, message)

        with mock.patch("factory.steps.commit_paths", commit):
            self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 1, self.output)
        self.assertIn("Why: Checking the finished work: impact late.py (mentions legacy)", self.output)
        self.assertIn("\nresult: failed\n", self.report())

    def test_interrupted_in_preflight(self):
        os.remove(os.path.join(self.root, ".factory", "runs", "checks.json"))     # else no check runs
        with mock.patch("factory.against_repo.guardrails.run_check", side_effect=KeyboardInterrupt):
            self.assertEqual(self.build(), 2)
        self.assertNotIn("Ways on", self.output)
        self.assertFalse(self.exists("docs/builds"))

    @unittest.skipUnless(os.name == "posix", "process groups")
    def test_ctrl_c_during_a_chunks_checks_stops_the_check(self):
        started, ended = (os.path.join(self.tmp, name) for name in ("started", "ended"))
        self.write(".factory/guardrails.json", json.dumps({"version": 1, "checks": [
            {"id": "slow", "run": f"touch {started}; sleep 2; touch {ended}"}]}))
        self.commit("slow check")

        def interrupt():
            for _ in range(200):
                if os.path.exists(started):
                    break
                time.sleep(0.05)
            os.kill(os.getpid(), signal.SIGINT)

        thread = threading.Thread(target=interrupt)
        thread.start()
        with self.assertRaises(KeyboardInterrupt):
            run_guardrails(self.root, ".factory/runs/report.json", "--all")
        thread.join()
        time.sleep(2.5)
        self.assertFalse(os.path.exists(ended))

    def test_a_timeout_ends_the_children_too(self):
        late = os.path.join(self.tmp, "late")
        grandchild = f"import time; time.sleep(4); open({late!r}, 'w')"
        child = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {grandchild!r}])"
        self.assertEqual(run_process([sys.executable, "-c", child], self.root, timeout=2)[0], None)
        time.sleep(4)
        self.assertFalse(os.path.exists(late))

    @unittest.skipUnless(os.name == "posix", "process groups")
    def test_a_program_that_ignores_the_signal_is_killed(self):
        with mock.patch("factory.common.GRACE_SEC", 0.5):
            began = time.monotonic()
            code, out, _ = run_process(["sh", "-c", "trap '' TERM; echo here; while :; do sleep 0.1; done"],
                                       self.root, timeout=0.5)
        self.assertEqual((code, out), (None, "here\n"))
        self.assertLess(time.monotonic() - began, 5)

    @unittest.skipUnless(os.name == "posix", "process groups")
    def test_a_detached_child_that_holds_the_output_does_not_block(self):
        child = "import subprocess; subprocess.Popen(['sleep', '8'], start_new_session=True); print('here')"
        with mock.patch("factory.common.GRACE_SEC", 0.5):
            began = time.monotonic()
            code, out, _ = run_process([sys.executable, "-c", child], self.root, timeout=1)
        self.assertEqual((code, out), (None, "here\n"))
        self.assertLess(time.monotonic() - began, 5)


if __name__ == "__main__":
    unittest.main()
