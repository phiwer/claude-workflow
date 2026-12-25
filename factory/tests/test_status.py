"""Tests for status.py and for what a stopped build prints, with fake_worker.py instead of an LLM. Run
with: python3 -m unittest discover -s factory/tests
"""
import os
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import status  # noqa: E402
from factory.common import FactoryError, commit_paths, git  # noqa: E402
from test_approval import APPROVAL, DOC, DOC2, LEDGER  # noqa: E402
from test_build import REVIEW, STOP, BuildCase, chunk_1, chunk_2  # noqa: E402

BUILD = "\n     factory build DEMO-2\n"
CLOSE_RECORD = DOC.replace(".md", ".close.md")


class StatusCase(BuildCase):
    def status(self, code=0, target="DEMO-2"):
        """The output of `factory status`, which changes nothing."""
        def state():
            return [git(self.root, *args).stdout for args in (
                ("status", "--porcelain"), ("for-each-ref",), ("stash", "list"), ("branch", "--show-current"))]
        before = state()
        self.assertEqual(self.build(command="status", args=(target,)), code, self.output)
        self.assertEqual(state(), before)
        return self.output

    def contains(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)

    def lacks(self, text, *parts):
        for part in parts:
            self.assertNotIn(part, text)

    def without_options(self, text):
        self.assertNotRegex(text, r"factory build DEMO-2 ")

    def stop(self, *calls, code=1, args=("DEMO-2",)):
        """A build that stops. Returns the ways on that it printed, which status has to repeat."""
        self.assertEqual(self.build(*calls, args=args), code, self.output)
        self.assertEqual(self.output.count("Ways on."), 1, self.output)
        ways = "Ways on." + self.output.split("Ways on.")[1].split("factory: warning")[0]
        self.assertTrue(self.status().endswith(ways), self.output)
        return ways

    def run_commands(self, text):
        commands = text.split("Run:\n\n")[1].split("\n\nThen")[0]
        subprocess.run(["sh", "-c", commands], cwd=self.root, check=True, capture_output=True)

    def failed_verify(self):
        """Chunk 2's commit brings a file along that verify objects to."""
        def commit(root, paths, message):
            if "chunk 2 " in message:
                self.write("late.py", "# legacy\n")
                paths = paths + ["late.py"]
            return commit_paths(root, paths, message)
        return mock.patch("factory.steps.commit_paths", commit)

    def no_report_commit(self):
        return mock.patch("factory.report.commit_paths", side_effect=FactoryError("no commit today"))


class WaysOnTest(StatusCase):
    def test_parked_in_chunk_2(self):
        ways = self.stop(chunk_1(), chunk_2(**STOP))
        text = self.output
        report = git(self.root, "ls-files", "docs/builds").stdout.strip()
        self.contains(text, "DEMO-2 version 1: Rename shorten and add slugs\n", f"{DOC}, approved by Ada at ",
                      "\nBranch: demo-2\n", f"\nLast build: parked, {report}\n  > Chunk 2, writing the code, attempt 1 of 3: "
                      "the plan is wrong\n", "\nChunks: 1 of 2 finished\n",
                      "\nUnfinished work: CHANGELOG.md, tests/test_slugify.py, textkit.py\n")
        self.lacks(text, "Stashes:", "Uncommitted design output:", "First commit")
        self.contains(ways, "\n1. ", BUILD,
                      "\n     git stash push -u -m 'DEMO-2 v1, unfinished' -- CHANGELOG.md tests/test_slugify.py "
                      "textkit.py && factory build DEMO-2\n",
                      "\n2. ", "\n     change textkit.py\n     create tests/test_slugify.py\n     change CHANGELOG.md\n"
                      "     factory build DEMO-2\n",
                      "\n3. ", "a file that chunk 2 does not list", "\ngit switch -c demo-2-v2 ",
                      "Then write version 2 there.")
        self.lacks(ways, "report.py")
        self.lacks(text, "\nIn ")
        self.without_options(text)

    def test_the_stash_command_leads_to_a_build(self):
        ways = self.stop(chunk_1(), chunk_2(**STOP))
        command = next(line for line in ways.splitlines() if "git stash" in line and "factory build" in line)
        subprocess.run(["sh", "-c", command.split(" && factory build")[0]], cwd=self.root, check=True,
                       capture_output=True)
        self.contains(self.status(), "\nStashes: stash@{0} DEMO-2 v1, unfinished\n", BUILD)
        self.assertEqual(self.build(chunk_2(), REVIEW), 0, self.output)

    def test_stopped_without_a_change(self):
        nothing = {"answer": {**chunk_1()["answer"], **STOP}}
        ways = self.stop(nothing)
        self.contains(ways, f"run it again.{BUILD}2. ", "make the change of chunk 1 by hand",
                      "\n     delete legacy.py\n", "create tests/test_shortened.py\n     factory build DEMO-2\n",
                      "write version 2")
        self.without_options(ways)
        self.lacks(self.output, "git stash", "Unfinished work", "uncommitted")
        self.contains(self.output, "Chunks: 0 of 2 finished")

    def test_after_a_failed_verify(self):
        with self.failed_verify():
            ways = self.stop(chunk_1(), chunk_2())
        self.contains(self.output, "Last build: failed", "Chunks: 2 of 2 finished")
        self.contains(ways, "commit a fix", BUILD, "3. The plan is wrong: ")
        self.lacks(ways, "for example because")
        self.without_options(ways)
        self.write("late.py", "")
        text = self.status()
        self.contains(text, "commit the uncommitted files as the fix",
                      "-- late.py && factory build DEMO-2\n")
        self.without_options(text)

    def test_after_a_worker_error(self):
        ways = self.stop(chunk_1(), dict(chunk_2(), exit=1), code=2)
        self.contains(self.output, "Last build: error")
        self.contains(ways, BUILD)
        self.without_options(ways)

    def test_without_a_home(self):
        self.stop(chunk_1(**STOP))
        git(self.root, "switch", "-q", "-c", "other")      # no checkout has the ticket's branch now
        text = self.status()
        self.lacks(text, "Home:", "\nIn ")
        self.contains(text, "\n     factory start DEMO-2 && factory build DEMO-2\n",
                      "textkit.py && factory start DEMO-2 && factory build DEMO-2\n")

    def test_commits_that_do_not_fit_after_the_build(self):
        """The builder undid a chunk; the build's own exit code stays."""
        stop = dict(chunk_2(**STOP), shell="git revert --no-edit HEAD", files={})
        self.assertEqual(self.build(chunk_1(), stop), 1, self.output)
        self.contains(self.output, "chunk 1 was reverted")
        self.contains(self.status(), "Last build: parked", "chunk 1 was reverted")
        self.lacks(self.output, "Ways on", "Chunks:")

    def test_a_build_that_was_killed(self):
        with mock.patch("factory.engine.report.write"):
            self.assertEqual(self.build(chunk_1(**STOP)), 1)
        text = self.status()
        self.contains(text, "Ways on.", BUILD)
        self.lacks(text, "Last build")


class ResumeTest(StatusCase):
    def test_uncommitted_design_output(self):
        self.stop(chunk_1(), chunk_2(**STOP))
        self.write(LEDGER, "rows\n")
        self.refused(f"  - {LEDGER}", "Commit or restore them first")
        self.lacks(self.output, "  - textkit.py", "Ways on")
        self.contains(self.status(), f"\nUncommitted design output: {LEDGER}\n",
                      f"\n\nFirst commit or restore:\n  {LEDGER}\n\nWays on.")

    def test_the_spec_itself_comes_first(self):
        self.stop(chunk_1(**STOP))
        git(self.root, "rm", "-q", "--cached", APPROVAL)
        git(self.root, "commit", "-q", "-m", "the approval is not committed")
        self.write(LEDGER, "rows\n")
        self.refused(f"{APPROVAL} is not the same as in HEAD")

    def test_an_asset_that_the_chunk_lists(self):
        asset = "docs/specs/demo/demo-2-assets/sample.txt"
        os.remove(os.path.join(self.root, APPROVAL))
        self.edit(("- create `tests/test_slugify.py`",
                   f"- create `{asset}`: a sample\n- create `tests/test_slugify.py`"))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        half = chunk_2(**STOP)
        half["files"][asset] = "x"
        self.stop(chunk_1(), half)
        self.contains(self.output, f"\nUnfinished work: CHANGELOG.md, {asset}, ")
        self.lacks(self.output, "First commit", "Uncommitted design output")
        self.assertEqual(self.build(REVIEW), 0, self.output)

class OtherCasesTest(StatusCase):
    def test_from_the_approval_to_the_close(self):
        self.contains(self.status(), "Approved and not built yet", "\n  factory build DEMO-2\n")
        approved = self.read(APPROVAL)
        os.remove(os.path.join(self.root, APPROVAL))
        self.contains(self.status(), "run: factory approve DEMO-2")
        self.lacks(self.output, "factory build")
        self.write(APPROVAL, approved)
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.lacks(self.output, "Ways on")
        self.contains(self.status(), "Last build: passed", "\n  factory close DEMO-2\n")
        self.lacks(self.output, "Ways on")
        self.write(CLOSE_RECORD, "text\n")
        self.contains(self.status(), "factory close DEMO-2")
        self.write(CLOSE_RECORD, "text\n\n## Generated by factory close\n")
        self.commit("close")
        self.contains(self.status(), f"Built and closed, see {CLOSE_RECORD}")

    def test_a_complete_record_that_is_not_committed(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.write(CLOSE_RECORD, "text\n\n## Generated by factory close\n")
        self.contains(self.status(), "The close record is complete but not committed. Next:\n  factory close DEMO-2")
        self.lacks(self.output, "Built and closed")
        self.commit("DEMO-2 Close version 1\n\nFactory-Close: DEMO-2 v1")
        self.contains(self.status(), f"Built and closed, see {CLOSE_RECORD}")
        self.lacks(self.output, "not committed")

    def test_a_changed_spec(self):
        self.edit(("typed by hand", "typed by foot"))
        self.write("textkit.py", "mine\n")
        self.contains(self.status(), "approved with another text",
                      "commit these files or put them away:\n  textkit.py\n")
        self.lacks(self.output, "git stash")

    def test_an_unrelated_file_before_the_first_build(self):
        self.write("textkit.py", "mine\n")
        self.contains(self.status(), "commit these files or put them away:\n  textkit.py\n",
                      "\n  factory build DEMO-2\n")
        self.lacks(self.output, "git stash")
        self.without_options(self.output)

    def test_not_started_on_the_default_branch(self):
        self.commit("design")
        git(self.root, "branch", "-f", "main")
        git(self.root, "switch", "-q", "main")
        self.contains(self.status(), "\n  factory start DEMO-2 && factory build DEMO-2\n")
        self.lacks(self.output, "Home:")

    def test_a_passed_build_and_a_later_one_that_failed(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.write("late.py", "# legacy\n")
        self.commit("late")
        self.assertEqual(self.build(REVIEW), 1, self.output)
        self.contains(self.status(), "Last build: failed", "\n  factory close DEMO-2\n")
        self.lacks(self.output, "Ways on")

    def test_a_passed_build_without_a_committed_report(self):
        with self.no_report_commit():
            self.assertEqual(self.build(chunk_1(), chunk_2(), REVIEW), 0, self.output)
        self.contains(self.status(), "Last build: passed, .factory/runs/DEMO-2/", "\n  factory build DEMO-2\n")
        self.lacks(self.output, "factory close", "Ways on")
        self.assertEqual(self.build(REVIEW), 0, self.output)
        self.contains(self.status(), "factory close DEMO-2")

    def test_the_newest_report_wins_wherever_it_is(self):
        self.stop(chunk_1(), chunk_2(**STOP))
        git(self.root, "stash", "push", "-q", "-u")
        with self.no_report_commit():
            self.stop(chunk_2(status="STOPPED", escalation="again"))
        self.contains(self.output, "Last build: parked, .factory/runs/DEMO-2/",
                      "> Chunk 2, writing the code, attempt 1 of 3: again")

    def test_a_running_build(self):
        self.write(".factory/runs/lock", "1")
        text = self.status()
        self.contains(text, "A build is running", os.path.join(self.root, ".factory", "runs", "lock"))
        self.lacks(text, "Branch:", "factory build")

    def test_no_usable_spec(self):
        self.contains(self.status(2, "DEMO-9"), "no spec found for DEMO-9")
        self.contains(self.status(2, "nonsense"), "neither a path")
        self.edit(("## Plan", "## Plans"))
        self.contains(self.status(2), "problem(s) in the spec")

    def test_a_broken_report(self):
        path = "docs/builds/demo-2-v1-20261221T100000000000Z.md"
        self.write(path, "no frontmatter\n")
        self.contains(self.status(2), path)

    def test_a_detached_head(self):
        self.stop(chunk_1(), chunk_2(**STOP))
        git(self.root, "switch", "-q", "--detach")
        self.contains(self.status(), "\nBranch: none\n", "Ways on.")


class OtherBranchTest(StatusCase):
    def elsewhere(self, *names):
        self.lacks(self.output, "Ways on", "Branch:", "factory build")
        self.assertIn(f" is on another branch: {', '.join(names)}\n", self.output)

    def test_a_higher_version(self):
        self.commit("design")
        git(self.root, "switch", "-q", "-c", "demo-2-v2")
        self.version_2()
        self.commit("version 2")
        self.contains(self.status(), "DEMO-2 version 2:")
        git(self.root, "update-ref", "refs/remotes/origin/demo-2-v2", "HEAD")
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(self.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        git(self.root, "switch", "-q", "demo-2")
        self.contains(self.status(), "Version 2 of DEMO-2")
        self.elsewhere("demo-2-v2", "origin/demo-2-v2", "origin/main")
        # Without a spec of this ID in the tree.
        git(self.root, "rm", "-q", "-r", "docs/specs/demo")
        git(self.root, "commit", "-q", "-m", "none here")
        self.status()
        self.elsewhere("demo-2-v2", "origin/demo-2-v2", "origin/main")

    def test_same_named_tag_does_not_change_the_branch_names(self):
        self.commit("design")
        git(self.root, "switch", "-q", "-c", "demo-2-v2")
        self.version_2()
        self.commit("version 2")
        git(self.root, "update-ref", "refs/remotes/origin/demo-2-v2", "HEAD")
        git(self.root, "tag", "demo-2-v2")
        git(self.root, "tag", "origin/demo-2-v2")
        git(self.root, "switch", "-q", "demo-2")
        self.contains(self.status(), "Version 2 of DEMO-2")
        self.elsewhere("demo-2-v2", "origin/demo-2-v2")

    def test_same_named_tag_a_local_and_a_remote_branch_with_one_name(self):
        self.commit("design")
        git(self.root, "update-ref", "refs/remotes/origin/x", "HEAD")
        git(self.root, "switch", "-q", "-c", "origin/x")
        self.version_2()
        self.commit("version 2")
        git(self.root, "switch", "-q", "demo-2")
        self.contains(self.status(), "Version 2 of DEMO-2")
        self.elsewhere("origin/x")
        git(self.root, "update-ref", "refs/remotes/origin/x", "refs/heads/origin/x")
        self.status()
        self.elsewhere("origin/x")

    def test_a_newer_build_of_the_same_version(self):
        self.commit("design")
        git(self.root, "branch", "early")
        self.stop(chunk_1(), chunk_2(**STOP))
        git(self.root, "stash", "push", "-q", "-u")
        git(self.root, "switch", "-q", "early")
        self.contains(self.status(), "A newer build of DEMO-2 version 1")
        self.elsewhere("demo-2")

    def test_a_branch_that_is_behind_its_remote_one(self):
        self.commit("design")
        self.stop(chunk_1(), chunk_2(**STOP))
        git(self.root, "update-ref", "refs/remotes/origin/work", "HEAD")
        git(self.root, "stash", "push", "-q", "-u")
        git(self.root, "reset", "-q", "--hard", "HEAD~2")
        self.status()
        self.elsewhere("origin/work")

    def test_a_branch_for_a_version_that_is_not_written(self):
        self.assertEqual(self.build(chunk_1(), chunk_2(**STOP)), 1)
        self.write("other.py", "x = 1\n")
        other = commit_paths(self.root, ["other.py"], "it's another one")
        self.run_commands(self.status())
        text = self.status()
        self.contains(text, "\nBranch: demo-2-v2\n", "for version 2, which is not written yet",
                      "\nStashes: stash@{0} DEMO-2 v1, unfinished\n", f"\n  {other[:10]} it's another one\n")
        self.lacks(text, "factory build", "Ways on")
        self.version_2()
        self.contains(self.status(), "DEMO-2 version 2:", "factory approve DEMO-2")

    def test_a_branch_with_chunks_that_is_named_for_the_next_version(self):
        git(self.root, "branch", "-m", "demo-2-v2")
        ways = self.stop(chunk_1(), chunk_2(**STOP))
        self.contains(ways, "Rename this branch first")


if __name__ == "__main__":
    unittest.main()
