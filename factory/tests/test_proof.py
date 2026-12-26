"""Tests for proof.py: a new check has to fail with the chunk's non-test files set back. Run with:
python3 -m unittest discover -s factory/tests
"""
import json
import os
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import engine, progress, proof, steps  # noqa: E402
from factory.common import FactoryError, git, guardrails, head  # noqa: E402
from test_build import (REPORT, REVIEW, SLUGIFY, TEST_SHORTENED, TEXTKIT, BuildCase, call, chunk_1,  # noqa: E402
                        chunk_2)

SET_ASIDE = ".factory/runs/set-aside"
PASSING = "import unittest\n\nclass ShortenedTest(unittest.TestCase):\n    def test_cuts(self):\n        pass\n"


class ProofCase(BuildCase):
    """The fixture with an approved spec; `set_test_paths` commits a config that has testPaths."""
    def set_test_paths(self, globs=("tests/**",), **more):
        data = json.loads(self.read(".factory/guardrails.json"))
        data.update(testPaths=list(globs) if isinstance(globs, tuple) else globs, **more)
        self.write(".factory/guardrails.json", json.dumps(data))
        return self.commit("test paths")

    def respec(self, *changes):
        """Approves the spec again with these edits."""
        git(self.root, "reset", "-q", "--hard", "HEAD~1")
        self.edit(*changes)
        self.commit("design")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)

    def message(self, number):
        return git(self.root, "log", "--format=%B", f"--grep=chunk {number} sha256").stdout

    def run_object(self, **check_runs):
        """A run for calling prove directly; `check_runs` replace the commands of spec checks."""
        spec = self.spec()
        for check in spec["checks"]:
            if check["name"] in check_runs:
                check["run"], check["timeoutSec"] = check_runs[check["name"]]
        return engine.Run(self.root, spec, {"name": "test", "steps": []}, self.config)

    def work_1(self):
        """Chunk 1's work in the tree, uncommitted."""
        self.write("textkit.py", TEXTKIT)
        self.write("report.py", REPORT)
        self.write("tests/test_shortened.py", TEST_SHORTENED)
        for path in ("legacy.py", "tests/test_textkit.py"):
            os.remove(os.path.join(self.root, path))

    def snapshot(self):
        """Every file and folder outside .git and .factory/runs: its mode and its link or content."""
        found = {}
        for folder, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")
                       and os.path.join(folder, d) != os.path.join(self.root, ".factory", "runs")]
            for name in dirs + files:
                full = os.path.join(folder, name)
                info = os.lstat(full)
                if os.path.islink(full) or os.path.isdir(full):
                    content = os.readlink(full) if os.path.islink(full) else "dir"
                else:
                    with open(full, "rb") as handle:
                        content = handle.read()
                found[os.path.relpath(full, self.root)] = (stat.S_IMODE(info.st_mode), stat.S_IFMT(info.st_mode),
                                                           content)
        return found, git(self.root, "status", "--porcelain=v1", "-uall").stdout


class ProveTest(ProofCase):
    def test_a_check_that_passes_without_the_code_fails_the_chunk(self):
        self.set_test_paths()
        self.assertEqual(self.build(chunk_1(files={"tests/test_shortened.py": PASSING}), chunk_1(), chunk_2(),
                                    REVIEW), 0, self.output)
        self.assertIn("unproven rename-tests", self.output)
        found = json.loads(self.brief(self.prompts[1], "Guardrails"))
        self.assertEqual(found["failures"], [{"kind": "unproven", "id": "rename-tests"}])
        self.assertEqual(found["proof"], [{"check": "rename-tests", "result": "passes"}])
        self.assertIn("Factory-Proof: rename-tests: fails without the code", self.message(1))

    def test_checks_that_fail_without_the_code_are_committed(self):
        self.set_test_paths()
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertIn("Factory-Worker: fake (unknown)\nFactory-Proof: rename-tests: fails without the code\n",
                      self.message(1))
        self.assertIn("Factory-Worker: fake (unknown)\nFactory-Proof: slug-tests: fails without the code\n",
                      self.message(2))
        self.assertFalse(self.exists(SET_ASIDE))
        self.assertEqual(self.read("textkit.py"), TEXTKIT + SLUGIFY)

    def two_chunks_cover_rename_tests(self):
        self.respec(("- covers: AC1, AC2, AC5", "- covers: AC1, AC2, AC3, AC5"),
                    ("- change `CHANGELOG.md`: one line about `slugify`",
                     "- change `CHANGELOG.md`: one line about `slugify`\n"
                     "- change `tests/test_shortened.py`: the real cases"))
        self.set_test_paths()

    def chunk_2_with_the_test(self):
        found = chunk_2()
        found["files"]["tests/test_shortened.py"] = TEST_SHORTENED
        return found

    def test_a_check_is_tried_against_the_state_before_its_first_chunk(self):
        self.two_chunks_cover_rename_tests()
        quiet = call({}, status="STOPPED", escalation="later")
        self.assertEqual(self.build(chunk_1(files={"tests/test_shortened.py": PASSING}), quiet), 1, self.output)
        self.assertNotIn("Factory-Proof", self.message(1))
        report = git(self.root, "ls-files", "docs/builds").stdout.split()[-1]     # committed after chunk 1
        real, seen = guardrails.run_check, []

        def run_check(check, root, shell):
            if os.path.exists(os.path.join(root, SET_ASIDE)):
                seen.append((check["id"], self.exists(report), self.read("textkit.py")))
            return real(check, root, shell)

        with mock.patch.object(guardrails, "run_check", side_effect=run_check):
            self.assertEqual(self.build(self.chunk_2_with_the_test(), REVIEW), 0, self.output)
        self.assertIn("Factory-Proof: slug-tests: fails without the code\n"
                      "Factory-Proof: rename-tests: fails without the code\n", self.message(2))
        start = git(self.root, "show", "main:textkit.py").stdout
        self.assertEqual(sorted(seen), [("rename-tests", True, start), ("slug-tests", True, TEXTKIT)])

    def test_a_first_chunk_recorded_by_hand_is_not_tried(self):
        self.two_chunks_cover_rename_tests()
        self.work_1()
        self.commit("by hand")
        subprocess.run(["sh", "-c", progress.record_command(self.spec(), 1)], check=True, capture_output=True)
        self.assertEqual(self.build(self.chunk_2_with_the_test(), REVIEW), 0, self.output)
        text = self.message(2)
        self.assertIn("Factory-Proof: slug-tests: fails without the code", text)
        self.assertNotIn("rename-tests", text)

    def test_only_tests_changed(self):
        self.set_test_paths()
        self.write("tests/test_shortened.py", TEST_SHORTENED)
        run = self.run_object()
        with mock.patch.object(guardrails, "run_check") as run_check:
            found = proof.prove(run, 1, head(self.root))
        run_check.assert_not_called()
        self.assertEqual(found, [{"check": "rename-tests", "result": "only tests"}])
        self.assertIn("\nFactory-Proof: rename-tests: not tried, only tests changed\n",
                      progress.message(run.spec, 1, "run", ["fake (none)"], proofs=found))

    def test_a_timeout_or_a_command_that_cannot_start_counts_as_failing(self):
        self.set_test_paths()
        self.work_1()
        for command in (("sleep 20", 1), ("./no-such-program", 60)):
            with self.subTest(command=command[0]):
                began = time.monotonic()
                found = proof.prove(self.run_object(**{"rename-tests": command}), 1, head(self.root))
                self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
                self.assertLess(time.monotonic() - began, 15)
                self.assertFalse(self.exists(SET_ASIDE))

    def test_due(self):
        self.assertEqual(proof.due(self.root, self.spec(), 1), [("rename-tests", 1)])
        self.assertEqual(proof.due(self.root, self.spec(), 2), [("slug-tests", 2)])
        self.two_chunks_cover_rename_tests()
        self.assertEqual(proof.due(self.root, self.spec(), 1), [])
        self.assertEqual(proof.due(self.root, self.spec(), 2), [("slug-tests", 2), ("rename-tests", 1)])


class TestPathsTest(ProofCase):
    def no_proof(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertNotIn("Factory-Proof", git(self.root, "log", "--format=%B").stdout)
        self.assertEqual([r["output"]["proof"] for r in self.results("guardrails")], [[], []])

    def test_without_test_paths(self):
        self.no_proof()

    def test_with_an_empty_list(self):
        self.set_test_paths(())
        self.no_proof()

    def test_a_value_that_is_no_list_of_strings_is_refused(self):
        for wrong in ("tests/**", [3]):
            with self.subTest(wrong=wrong):
                self.set_test_paths(wrong)
                with self.assertRaisesRegex(guardrails.GuardrailError, "testPaths must be a list of strings"):
                    guardrails.load_config(self.root, "HEAD")
                with self.assertRaisesRegex(FactoryError, "testPaths"):
                    proof.prove(self.run_object(), 1, head(self.root))


class RestoreTest(ProofCase):
    def test_the_tree_is_as_it_was(self):
        self.write("tool.sh", "echo a\n")
        os.chmod(os.path.join(self.root, "tool.sh"), 0o755)
        os.symlink("textkit.py", os.path.join(self.root, "link"))
        self.write("old/gone.py", "x = 1\n")
        self.set_test_paths()
        self.work_1()
        self.write("tool.sh", "echo b\n")
        os.remove(os.path.join(self.root, "link"))
        os.symlink("report.py", os.path.join(self.root, "link"))
        os.chmod(os.path.join(self.root, "CHANGELOG.md"), 0o755)
        os.remove(os.path.join(self.root, "old/gone.py"))
        os.rmdir(os.path.join(self.root, "old"))
        self.write("new/deep/made.py", "y = 2\n")
        seen = os.path.join(self.tmp, "seen")
        command = (f"test -e old/gone.py && test ! -e new && test -x tool.sh && grep -q a tool.sh && "
                   f"test \"$(readlink link)\" = textkit.py && test ! -x CHANGELOG.md && touch {seen}; "
                   "echo x >> textkit.py; python3 -m unittest tests.test_shortened")
        before = self.snapshot()
        found = proof.prove(self.run_object(**{"rename-tests": (command, 60)}), 1, head(self.root))
        self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
        self.assertTrue(os.path.exists(seen))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.exists("old"))
        self.assertFalse(self.exists(SET_ASIDE))

    def test_baselines_are_put_back(self):
        self.write("store/a.txt", "a\n")
        self.write("store/b.txt", "b\n")
        self.set_test_paths(shrinkOnlyPaths=["store/**"])
        self.work_1()
        command = "echo y >> store/a.txt; rm store/b.txt; echo z > store/c.txt; false"
        before = self.snapshot()
        found = proof.prove(self.run_object(**{"rename-tests": (command, 60)}), 1, head(self.root))
        self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.exists("store/c.txt"))

    def test_a_manifest_that_is_there_already(self):
        self.set_test_paths()
        self.work_1()
        self.write(f"{SET_ASIDE}/manifest.json", json.dumps({
            "version": 1, "ticket": "OTHER-1", "chunk": 3, "head": "0" * 40, "files": [
                {"path": "mine.py", "aside": "x", "back": None, "baseline": False}]}))
        self.write(f"{SET_ASIDE}/aside/mine.py", "my work\n")
        run = self.run_object()
        before = self.snapshot()
        aside = sorted(os.walk(os.path.join(self.root, SET_ASIDE)))
        result = steps.execute(run, {"id": "guardrails", "uses": "guardrails"}, chunk=1, base=head(self.root))
        self.assertEqual(result["verdict"], "error", result["reason"])
        self.assertIn("Files are set aside in .factory/runs/set-aside, from OTHER-1 chunk 3:\n  mine.py\n"
                      "Copy what you need from its folder aside, then delete .factory/runs/set-aside.",
                      result["reason"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(sorted(os.walk(os.path.join(self.root, SET_ASIDE))), aside)
        self.assertEqual(self.read(f"{SET_ASIDE}/aside/mine.py"), "my work\n")

    def test_a_folder_without_a_manifest_is_deleted(self):
        self.set_test_paths()
        self.work_1()
        self.write(f"{SET_ASIDE}/aside/half.py", "x\n")
        self.assertEqual(proof.prove(self.run_object(), 1, head(self.root)),
                         [{"check": "rename-tests", "result": "fails"}])
        self.assertFalse(self.exists(SET_ASIDE))

    def test_compiled_code_is_not_taken_for_current(self):
        self.write("mod.py", "X = 1\n")
        self.set_test_paths()
        self.work_1()
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        command = f"{sys.executable} -c 'import mod; assert mod.X == 2'"
        run = self.run_object(**{"rename-tests": (command, 60)})
        with mock.patch.dict(os.environ, env, clear=True):
            while time.time() % 1 > 0.2:     # all of it within one second, as far as that goes
                time.sleep(0.01)
            self.write("mod.py", "X = 2\n")
            subprocess.run([sys.executable, "-c", "import mod"], cwd=self.root, check=True)
            found = proof.prove(run, 1, head(self.root))
            shown = subprocess.run([sys.executable, "-c", "import mod; print(mod.X)"], cwd=self.root, check=True,
                                   capture_output=True, text=True).stdout
        self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
        self.assertEqual(shown, "2\n")

    def test_ctrl_c_while_a_check_runs_without_the_code(self):
        self.set_test_paths()
        real = guardrails.run_check

        def run_check(check, root, shell):
            if os.path.exists(os.path.join(root, SET_ASIDE, "manifest.json")):
                raise KeyboardInterrupt
            return real(check, root, shell)

        with mock.patch.object(guardrails, "run_check", side_effect=run_check):
            self.assertEqual(self.build(chunk_1()), 2, self.output)
        self.assertIn("interrupted", self.output)
        self.assertEqual(self.read("textkit.py"), TEXTKIT)
        self.assertEqual(self.read("tests/test_shortened.py"), TEST_SHORTENED)
        self.assertFalse(self.exists("legacy.py"))
        self.assertFalse(self.exists(SET_ASIDE))


class Killed(BaseException):
    """A kill: nothing that the proof would do on its way out happens."""


class KilledTest(ProofCase):
    LISTED = "Files are set aside in .factory/runs/set-aside, from DEMO-2 chunk 1:\n  legacy.py\n  report.py\n" \
             "  textkit.py\n"

    def kill(self, during=None, **test_paths):
        """A build of chunk 1 that is killed while its proof runs a check; it leaves its lock. `during` runs
        then, in the set-back tree."""
        self.set_test_paths(**test_paths)
        real = guardrails.run_check

        def run_check(check, root, shell):
            if os.path.exists(os.path.join(root, SET_ASIDE, "manifest.json")):
                if during:
                    during()
                raise Killed
            return real(check, root, shell)

        with mock.patch.object(guardrails, "run_check", side_effect=run_check), \
                mock.patch.object(proof, "_put_back"), self.assertRaises(Killed):
            self.build(chunk_1())
        self.write(".factory/runs/lock", "1")
        self.assertEqual(self.read("textkit.py"), git(self.root, "show", "HEAD:textkit.py").stdout)
        self.assertEqual(proof.pending(self.root),
                         ["legacy.py", "report.py"] + (["store/a.txt", "store/b.txt"] if test_paths else []) +
                         ["textkit.py"])

    def aside(self):
        return sorted((folder, sorted(dirs), sorted(files)) for folder, dirs, files in
                      os.walk(os.path.join(self.root, SET_ASIDE)))

    def test_status_names_the_files_and_changes_nothing(self):
        self.kill()
        before, aside = self.snapshot(), self.aside()
        self.assertEqual(self.build(command="status"), 0, self.output)
        lock = os.path.join(self.root, ".factory", "runs", "lock")
        self.assertIn(f"A build is running here. If it is not, delete {lock}\n\n{self.LISTED}"
                      "The next factory build puts them back.\n", self.output)
        os.remove(lock)
        self.assertEqual(self.build(command="status"), 0, self.output)
        self.assertIn("Branch: ", self.output)
        self.assertTrue(self.output.endswith(f"\n\n{self.LISTED}The next factory build puts them back.\n"),
                        self.output)
        self.assertNotIn("Ways on", self.output)
        self.assertEqual((self.snapshot(), self.aside()), (before, aside))

    def test_a_build_with_the_lock_restores_nothing(self):
        self.kill()
        before, aside = self.snapshot(), self.aside()
        self.assertEqual(self.build(chunk_1()), 2, self.output)
        self.assertIn("another build is running here", self.output)
        self.assertEqual((self.snapshot(), self.aside()), (before, aside))

    def test_the_next_build_puts_them_back_first(self):
        self.kill()
        os.remove(os.path.join(self.root, ".factory", "runs", "lock"))
        # Of any ticket: the folder belongs to the checkout.
        manifest = json.loads(self.read(f"{SET_ASIDE}/manifest.json"))
        self.write(f"{SET_ASIDE}/manifest.json", json.dumps(dict(manifest, ticket="OTHER-1")))
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)
        self.assertIn("Put back 3 files that a killed build had set aside", self.output)
        self.assertIn("Factory-Proof: rename-tests: fails without the code", self.message(1))
        self.assertFalse(self.exists(SET_ASIDE))
        self.assertFalse(self.exists("legacy.py"))
        self.assertEqual(self.read("textkit.py"), TEXTKIT + SLUGIFY)

    def test_baselines_are_put_back_whatever_is_in_their_place(self):
        self.write("store/a.txt", "a\n")
        self.write("store/b.txt", "b\n")
        self.commit("store")

        def during():
            self.write("store/a.txt", "changed\n")
            os.remove(os.path.join(self.root, "store/b.txt"))
            self.write("store/c.txt", "made\n")

        self.kill(during, shrinkOnlyPaths=["store/**"])
        os.remove(os.path.join(self.root, ".factory", "runs", "lock"))
        self.assertEqual(proof.put_back(self.root), ["legacy.py", "report.py", "store/a.txt", "store/b.txt",
                                                     "textkit.py"])
        self.assertEqual((self.read("store/a.txt"), self.read("store/b.txt")), ("a\n", "b\n"))
        self.assertFalse(self.exists("store/c.txt"))
        self.assertEqual(self.read("textkit.py"), TEXTKIT)
        self.assertFalse(self.exists(SET_ASIDE))

    def refused(self, *texts):
        before, aside = self.snapshot(), self.aside()
        self.assertEqual(self.build(chunk_1()), 2, self.output)
        for text in texts + (self.LISTED + proof.COPY_ADVICE,):
            self.assertIn(text, self.output)
        self.assertNotIn("Ways on", self.output)
        self.assertEqual((self.snapshot(), self.aside()), (before, aside))
        self.assertEqual(len(self.left), 1)

    def test_a_file_edited_since(self):
        self.kill()
        os.remove(os.path.join(self.root, ".factory", "runs", "lock"))
        self.write("report.py", "mine\n")
        self.refused("These files were edited since a build was killed, so nothing was put back:\n  report.py\n")
        self.assertEqual(self.read("report.py"), "mine\n")

    def test_head_moved(self):
        self.kill()
        os.remove(os.path.join(self.root, ".factory", "runs", "lock"))
        git(self.root, "commit", "-q", "--allow-empty", "-m", "moved")
        self.refused("HEAD is no longer the commit that a killed build set files aside at, so nothing was put back.")

    def test_nothing_or_no_manifest(self):
        self.assertEqual((proof.pending(self.root), proof.put_back(self.root)), ([], []))
        self.write(f"{SET_ASIDE}/aside/half.py", "x\n")
        self.assertEqual(proof.pending(self.root), [])
        self.assertTrue(self.exists(SET_ASIDE))
        self.assertEqual(proof.put_back(self.root), [])
        self.assertFalse(self.exists(SET_ASIDE))


if __name__ == "__main__":
    unittest.main()
