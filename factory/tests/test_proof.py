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

from factory import engine, progress, proof, report, steps  # noqa: E402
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
        # Git for Windows writes links as text files, unless a setting says otherwise. The
        # installer may make that setting for the system, but the tests leave the system settings out.
        git(self.root, "config", "core.symlinks", "true")
        # Git Bash on Windows takes a file for executable by its first line, not by its mode.
        self.write("tool.sh", "#!/bin/sh\necho a\n")
        os.chmod(os.path.join(self.root, "tool.sh"), 0o755)
        os.symlink("textkit.py", os.path.join(self.root, "link"))
        self.write("old/gone.py", "x = 1\n")
        self.set_test_paths()
        self.work_1()
        self.write("tool.sh", "#!/bin/sh\necho b\n")
        os.remove(os.path.join(self.root, "link"))
        os.symlink("report.py", os.path.join(self.root, "link"))
        os.chmod(os.path.join(self.root, "CHANGELOG.md"), 0o755)
        os.remove(os.path.join(self.root, "old/gone.py"))
        os.rmdir(os.path.join(self.root, "old"))
        self.write("new/deep/made.py", "y = 2\n")
        seen = os.path.join(self.tmp, "seen").replace(os.sep, "/")     # for a shell
        wrong = "".join(f"{test} || echo {name} >> {seen}; " for name, test in {
            "deleted": "test -e old/gone.py", "new": "test ! -e new", "mode": "test -x tool.sh",
            "content": "grep -q a tool.sh", "link": 'test "$(readlink link)" = textkit.py',
            "other-mode": "test ! -x CHANGELOG.md"}.items())
        command = f"touch {seen}; {wrong}echo x >> textkit.py; python3 -m unittest tests.test_shortened"
        before = self.snapshot()
        found = proof.prove(self.run_object(**{"rename-tests": (command, 60)}), 1, head(self.root))
        self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
        with open(seen, encoding="utf-8") as handle:
            self.assertEqual(handle.read().split(), [])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.exists("old"))
        self.assertFalse(self.exists(SET_ASIDE))

    def replaced(self, command):
        found = proof.prove(self.run_object(**{"rename-tests": (command, 60)}), 1, head(self.root))
        self.assertEqual(found, [{"check": "rename-tests", "result": "fails"}])
        self.assertFalse(self.exists(SET_ASIDE))

    def test_a_folder_that_the_chunk_moved_and_linked_to(self):
        for new in ("core", "lib"):     # one sorts before the link, one after
            with self.subTest(new=new):
                if new == "lib":
                    git(self.root, "reset", "-q", "--hard", "main")
                    git(self.root, "clean", "-qfd")
                    git(self.root, "switch", "-q", "-C", "demo-2")
                    self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
                self.write("data/old.py", "x = 1\n")
                self.set_test_paths()
                self.work_1()
                os.rename(os.path.join(self.root, "data"), os.path.join(self.root, new))
                os.symlink(new, os.path.join(self.root, "data"))
                seen = os.path.join(self.tmp, f"seen-{new}").replace(os.sep, "/")     # for a shell
                before = self.snapshot()
                self.replaced(f"test -f data/old.py && test ! -L data && test ! -e {new} && touch {seen}; false")
                self.assertTrue(os.path.exists(seen))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(os.readlink(os.path.join(self.root, "data")), new)

    def test_a_file_that_the_chunk_made_a_folder(self):
        self.write(".gitignore", "__pycache__/\n")
        self.write("data", "old\n")
        self.set_test_paths()
        self.work_1()
        os.remove(os.path.join(self.root, "data"))
        self.write("data/new.py", "x = 1\n")
        self.write("data/__pycache__/new.pyc", "compiled\n")
        before = self.snapshot()
        seen = os.path.join(self.tmp, "seen").replace(os.sep, "/")     # for a shell
        self.replaced(f"test -f data && grep -q old data && touch {seen}; false")
        self.assertTrue(os.path.exists(seen))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.read("data/new.py"), "x = 1\n")

    def test_a_folder_that_the_chunk_made_a_file(self):
        self.write(".gitignore", "__pycache__/\n")
        self.write("data/old.py", "x = 1\n")
        self.set_test_paths()
        self.work_1()
        os.remove(os.path.join(self.root, "data/old.py"))
        os.rmdir(os.path.join(self.root, "data"))
        self.write("data", "new\n")
        before = self.snapshot()
        seen = os.path.join(self.tmp, "seen").replace(os.sep, "/")     # for a shell
        self.replaced(f"test -f data/old.py && touch {seen} && mkdir data/__pycache__ && "
                      "touch data/__pycache__/old.pyc; false")
        self.assertTrue(os.path.exists(seen))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.read("data"), "new\n")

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
        python = sys.executable.replace(os.sep, "/")     # for a shell
        command = f"'{python}' -c 'import mod; assert mod.X == 2'"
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


NOT_TRIED = "New checks are not tried without the code: testPaths is missing or empty in .factory/guardrails.json"


class ReportTest(ProofCase):
    def row(self, report, criterion):
        return next(line for line in report.splitlines() if line.startswith(f"| {criterion} |"))

    def test_the_column_after_a_build_in_two_runs(self):
        self.set_test_paths()
        quiet = call({}, status="STOPPED", escalation="later")
        self.assertEqual(self.build(chunk_1(), quiet), 1, self.output)
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)
        report = self.report()
        self.assertIn("| Criterion | Kind | Check | Before the build | Without the code | Now | Behaviour |\n"
                      "|-----------|------|-------|------------------|------------------|-----|-----------|\n",
                      report)
        self.assertTrue(self.row(report, "AC3").startswith("| AC3 | new | rename-tests | fail | fails | pass |"))
        self.assertTrue(self.row(report, "AC1").startswith("| AC1 | new | slug-tests | fail | fails | pass |"))
        self.assertTrue(self.row(report, "AC4").startswith("| AC4 | unchanged | tests | pass |  | pass |"))
        self.assertTrue(self.row(report, "AC5").startswith("| AC5 | manual |  |  |  | to be checked"))
        self.assertNotIn(NOT_TRIED, report)

    def test_a_chunk_that_is_not_finished_can_pass(self):
        self.set_test_paths(maxAttempts=1)
        self.assertEqual(self.build(chunk_1(files={"tests/test_shortened.py": PASSING})), 1, self.output)
        report = self.report()
        self.assertTrue(self.row(report, "AC3").startswith("| AC3 | new | rename-tests | fail | passes | not built"))
        self.assertTrue(self.row(report, "AC1").startswith("| AC1 | new | slug-tests | fail | not tried |"))

    def test_only_tests_changed_and_not_tried(self):
        self.set_test_paths()
        run = self.run_object()
        run.approval = {"baseline": {"rename-tests": "fail", "slug-tests": "fail", "tests": "pass"}}
        run.finished = {1: self.commit(progress.message(run.spec, 1, "run", ["fake (none)"],
                                                        proofs=[{"check": "rename-tests", "result": "only tests"}]))}
        rows = report._criteria(run)
        self.assertTrue(rows[2].startswith("| AC3 | new | rename-tests | fail | not tried, only tests changed |"))
        self.assertTrue(rows[0].startswith("| AC1 | new | slug-tests | fail | not tried | not built |"))
        # A squash message may hold the lines of a chunk indented.
        squashed = progress.message(run.spec, 1, "run", ["fake (none)"],
                                    proofs=[{"check": "rename-tests", "result": "fails"}])
        run.finished = {1: self.commit("Squash\n\n" + "".join(f"    {line}\n" for line in squashed.splitlines()))}
        self.assertTrue(report._criteria(run)[2].startswith("| AC3 | new | rename-tests | fail | fails |"))
        run.finished = {1: self.commit(progress.message(run.spec, 1, "run", ["fake (none)"],
                                                        proofs=[{"check": "rename-tests", "result": "only tests"}]))}
        run.results.append({"step": "guardrails", "chunk": 2, "verdict": "fail",
                            "output": {"proof": [{"check": "slug-tests", "result": "passes"}]}})
        self.assertTrue(report._criteria(run)[0].startswith("| AC1 | new | slug-tests | fail | passes |"))
        # Recorded by hand, or built by an older factory: no Factory-Proof line.
        run.finished = {1: self.commit(progress.message(run.spec, 1, "run", ["fake (none)"]))}
        self.assertTrue(report._criteria(run)[2].startswith("| AC3 | new | rename-tests | fail | not tried |"))

    def test_the_sentence_without_test_paths(self):
        for globs in (None, ()):
            with self.subTest(globs=globs):
                if globs is not None:
                    git(self.root, "reset", "-q", "--hard", "main")
                    git(self.root, "switch", "-q", "-C", "demo-2")
                    self.setUp_again()
                    self.set_test_paths(globs)
                self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
                report = self.report()
                table = report.index("## Acceptance criteria")
                self.assertIn(f"| The new line in `CHANGELOG.md` tells an author what they can do now. |\n\n"
                              f"{NOT_TRIED}\n\n", report[table:])
                self.assertIn(f"\n\n{NOT_TRIED}\n\n", report)

    def setUp_again(self):
        """The spec approved on the branch again, after it was set back to main."""
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)


LONG_TEST = "import unittest\n\n\nclass LongTest(unittest.TestCase):\n    def test_many(self):\n" + \
    "".join(f"        self.assertEqual({n}, {n})\n" for n in range(40))
REPORT_TEST = ("import unittest\nfrom report import report_line\n\nclass ReportTest(unittest.TestCase):\n"
               "    def test_line(self):\n        self.assertEqual(report_line(\"a\"), \"* a\")\n"
               "        self.assertTrue(report_line(\"b\"))\n")


class RemovedLinesTest(ProofCase):
    def respec_here(self, *changes):
        self.edit(*changes)
        self.commit("design")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)

    def test_lines_removed_from_existing_tests(self):
        git(self.root, "reset", "-q", "--hard", "HEAD~1")     # approved again below, with the test files
        self.write("tests/test_long.py", LONG_TEST)
        self.write("tests/test_report.py", REPORT_TEST)
        self.commit("tests")
        self.respec_here(("- create `tests/test_shortened.py`: the cases for `shortened`",
                          "- create `tests/test_shortened.py`: the cases for `shortened`\n"
                          "- change `tests/test_long.py`: fewer cases\n"
                          "- delete `tests/test_report.py`: moves\n"
                          "- create `tests/test_lines.py`: moved here"))
        self.set_test_paths()
        lines = LONG_TEST.splitlines(keepends=True)
        shorter = "".join(lines[:5] + lines[37:])     # 32 lines gone
        moved = REPORT_TEST.replace("import unittest\n", "import unittest   \n").replace(
            "        self.assertTrue(report_line(\"b\"))\n", "")
        first = chunk_1(files={"tests/test_long.py": shorter, "tests/test_lines.py": moved})
        first["shell"] += " tests/test_report.py"
        self.assertEqual(self.build(first, chunk_2(), REVIEW), 0, self.output)
        self.assertIn("Look at this: Existing tests: 38 lines removed from 3 files, see the build report",
                      self.output)
        text = self.report()
        section = text[text.index("## Removed from existing tests\n"):]
        self.assertTrue(section.endswith(text[text.index("## Review\n"):]))
        self.assertIn("- `tests/test_lines.py`: 1 line, was `tests/test_report.py`\n\n      ```\n"
                      "              self.assertTrue(report_line(\"b\"))\n      ```\n", section)
        shown = "".join(f"              self.assertEqual({n}, {n})\n" for n in range(30))
        self.assertIn(f"- `tests/test_long.py`: 32 lines\n\n      ```\n{shown}      ```\n\n"
                      "      and 2 more lines\n", section)
        self.assertNotIn("assertEqual(30, 30)", section)
        self.assertIn("- `tests/test_textkit.py`: 5 lines, deleted\n", section)
        self.assertNotIn("from textkit import shorten", section)
        self.assertNotIn("test_shortened", section)

    def test_the_entries(self):
        self.write("tests/test_report.py", REPORT_TEST)
        start = self.set_test_paths()
        self.write("tests/test_report.py", REPORT_TEST.replace("        self.assertTrue(report_line(\"b\"))\n", ""))
        os.remove(os.path.join(self.root, "tests/test_textkit.py"))
        self.write("legacy.py", "gone = True\n")
        one = self.commit(progress.message(self.spec(), 1, "run", ["fake (none)"]))
        spec = self.spec()
        self.assertEqual(proof.removed_lines(self.root, spec, {1: one}, ["tests/**"]), [
            {"path": "tests/test_report.py", "oldPath": None, "deleted": False, "count": 1,
             "lines": ["        self.assertTrue(report_line(\"b\"))"]},
            {"path": "tests/test_textkit.py", "oldPath": None, "deleted": True, "count": 5, "lines": []}])
        self.assertEqual(proof.removed_lines(self.root, spec, {1: one}, []), [])
        self.assertEqual(proof.removed_lines(self.root, spec, {}, ["tests/**"]), [])
        self.assertEqual(git(self.root, "rev-parse", f"{one}^").stdout.strip(), start)

    def test_what_is_no_loss(self):
        self.write("tests/test_report.py", REPORT_TEST)
        self.set_test_paths()
        spec = self.spec()
        # Chunk 1 adds a line and a test file, chunk 2 removes both again, changes white space and removes a
        # blank line; a commit by hand in between adds another test file.
        self.write("tests/test_report.py", REPORT_TEST + "        self.assertTrue(True)\n")
        self.write("tests/test_new.py", "import unittest\n\nx = 1\ny = 2\n")
        one = self.commit(progress.message(spec, 1, "run", ["fake (none)"]))
        self.write("tests/test_by_hand.py", "z = 3\n")
        self.commit("by hand")
        self.write("tests/test_report.py", REPORT_TEST.replace("\n\nclass", "\nclass").replace("    def", "\tdef"))
        self.write("tests/test_new.py", "import unittest\n")
        self.write("tests/test_by_hand.py", "")
        two = self.commit(progress.message(spec, 2, "run", ["fake (none)"]))
        self.assertEqual(proof.removed_lines(self.root, spec, {1: one, 2: two}, ["tests/**"]), [])

    def test_no_section_and_no_notice(self):
        self.set_test_paths(("tests/test_s*",))     # the deleted tests/test_textkit.py is no test file then
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.assertNotIn("Removed from existing tests", self.report())
        self.assertNotIn("Existing tests:", self.output)


if __name__ == "__main__":
    unittest.main()
