"""Tests for ticket.py: each runs the script as a subprocess in a temporary git repository."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "ticket.py"))
LIVE = "docs/specs/cw/cw-5-state.md"
ARCHIVED = "docs/specs/archive/cw/cw-5-state.md"
TABLE = "| Chunk | File | Change | For |\n|---|---|---|---|\n"


def doc(status="approved", ticks="  ", ticket="CW-5", review="", rows=None, as_built="", tier="tier: medium\n"):
    """A doc with one chunk per character of `ticks`: 'x' is ticked."""
    if rows is None:
        rows = "".join(f"| {n} | `src/{n}.py` | change | AC{n} |\n" for n in range(1, len(ticks) + 1))
    progress = "".join(f"- [{tick}] Chunk {n}: Title {n}\n" for n, tick in enumerate(ticks, 1))
    return (f"---\ntitle: State\nticket: {ticket}\nstatus: {status}\n{tier}---\n\n# State\n\n"
            f"## Chunks\n\n{TABLE}{rows}\n### Chunk progress\n{progress}{review}\n"
            f"## Gates\n- [x] 1. Problem\n\n## As-built\n{as_built}")


class TicketTests(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="ticket-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
        self.repo = self.new_repo("repo")

    # helpers

    def new_repo(self, name):
        repo = os.path.join(self.tmp, name)
        os.makedirs(repo)
        self.git("init", "-q", "-b", "main", cwd=repo)
        self.write("README.md", "text\n", repo)
        self.commit("Start", repo)
        return repo

    def git(self, *args, cwd=None, check=True):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=check,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def write(self, path, text, repo=None):
        full = os.path.join(repo or self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)
        return full

    def commit(self, message, repo=None):
        """Commit everything; returns the commit with 8 characters."""
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-q", "--allow-empty", "-m", message, cwd=repo)
        return self.git("rev-parse", "HEAD", cwd=repo)[:8]

    def chunk(self, number, repo=None, ticket="CW-5"):
        return self.commit(f"Do something\n\nMore.\n\nWorkflow: {ticket} chunk {number}\nCo-Authored-By: x", repo)

    def worktree(self, name, *args):
        path = os.path.join(self.tmp, name)
        self.git("worktree", "add", "-q", path, *(args or ("-b", name)))
        return path

    def lines(self, *args, cwd=None):
        result = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd or self.repo, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((0, ""), (result.returncode, result.stderr.decode()))
        return result.stdout.decode("utf-8").splitlines()

    def state(self, *args, cwd=None):
        """The output as a dict, with the `copy:` lines as a list."""
        found = {"copy": []}
        for line in self.lines(*(args or ("CW-5",)), cwd=cwd):
            key, _, value = line.partition(": ")
            if key == "copy":
                found["copy"].append(value)
            else:
                self.assertNotIn(key, found)
                found[key] = value
        return found

    def assert_state(self, state, following, found):
        self.assertEqual((state, following), (found.get("state"), found.get("next")), found)

    # tests

    def test_ac1_each_state(self):
        clean, violations = "- Build review: CLEAN after 1 pass\n", "- Build review: VIOLATIONS: one\n"
        cases = [
            ("no doc", None, None, 0, "none", "/wf-design CW-5"),
            ("draft", LIVE, doc("draft"), 0, "draft", "/wf-design CW-5"),
            ("approved", LIVE, doc(), 0, "approved", "/wf-build CW-5"),
            ("some done", LIVE, doc(), 1, "building", "/wf-build CW-5"),
            ("some ticked", LIVE, doc(ticks="x "), 0, "building", "/wf-build CW-5"),
            ("all done", LIVE, doc(ticks=" x"), 1, "built", "/wf-build CW-5"),
            ("reviewed", LIVE, doc(ticks="xx", review=violations + clean), 0, "built", "/wf-close CW-5"),
            ("violations", LIVE, doc(ticks="xx", review=clean + violations), 0, "built", "/wf-build CW-5"),
            ("interrupted close", LIVE, doc("built", "xx"), 0, "built", "/wf-close CW-5"),
            ("closed", ARCHIVED, doc("built", "xx"), 0, "closed", "nothing"),
            ("superseded", LIVE, doc("superseded"), 0, "closed", "nothing"),
            ("unknown status", LIVE, doc("paused"), 0, "unclear", "ask the user"),
        ]
        for index, (name, path, text, done, state, following) in enumerate(cases):
            with self.subTest(name):
                repo = self.new_repo(f"case-{index}")
                if path:
                    self.write(path, text, repo)
                    self.commit("CW-5 Doc", repo)
                for number in range(1, done + 1):
                    self.chunk(number, repo)
                self.assert_state(state, following, self.state(cwd=repo))

    def test_the_whole_output(self):
        self.write(LIVE, doc(review="- Build review: CLEAN\n"))
        self.write(".claude/guardrails.json", "{}")
        self.commit("CW-5 Doc")
        commit = self.chunk(1)
        self.assertEqual(["ticket: CW-5", f"doc: {LIVE}", f"worktree: {self.repo}", "branch: main",
                          "tier: medium", "state: building", f"chunk 1: done {commit} Title 1",
                          "chunk 2: open Title 2", "review: clean", "guardrails: active",
                          "uncommitted: none", "next: /wf-build CW-5"], self.lines("cw-5"))

    def test_output_of_none_and_a_key_without_value(self):
        self.assertEqual(["ticket: CW-5", "state: none", "next: /wf-design CW-5"], self.lines("CW-5"))
        self.write(LIVE, doc("draft", rows="", tier=""))
        self.assertEqual(["ticket: CW-5", f"doc: {LIVE}", f"worktree: {self.repo}", "branch: main",
                          "state: draft", "review: none", "guardrails: inactive", f"uncommitted: {LIVE}",
                          "next: /wf-design CW-5"], self.lines("CW-5"))

    def test_ac2_chunk_lines(self):
        rows = "".join(f"| {n} | `src/{n}.py` | change | AC1 |\n" for n in (10, 3, 2, 1, 1))
        self.write(LIVE, doc(ticks=" x ", rows=rows))
        self.commit("CW-5 Doc")
        self.chunk(1)
        again, other = self.chunk(1), self.chunk(7)
        self.commit("Not a whole line\n\nWorkflow: CW-5 chunk 3 and more\nSee Workflow: CW-5 chunk 3")
        self.assertEqual([f"chunk 1: done {again} Title 1", "chunk 2: ticked, no commit line Title 2",
                          "chunk 3: open Title 3", f"chunk 7: done {other} (not in the doc)", "chunk 10: open"],
                         [line for line in self.lines("CW-5") if line.startswith("chunk")])

    def test_a_chunk_that_is_not_in_the_doc_does_not_count(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        self.chunk(7)
        self.assert_state("approved", "/wf-build CW-5", self.state())

    def test_ac3_a_running_build_in_another_worktree(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        other = self.worktree("cw-5")
        self.chunk(1, other)
        for cwd in (self.repo, other, os.path.join(other, "docs")):
            with self.subTest(cwd):
                found = self.state(cwd=cwd)
                self.assert_state("building", "/wf-build CW-5", found)
                self.assertEqual((other, "cw-5"), (found["worktree"], found["branch"]))

    def test_a_merged_build_counts_where_it_was_merged(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        other = self.worktree("cw-5")
        self.chunk(1, other)
        self.commit("Unrelated")
        self.git("merge", "-q", "--no-ff", "-m", "Merge\n\nWorkflow: CW-5 chunk 2", "cw-5")
        found = self.state()
        self.assertEqual((self.repo, "building", "open Title 2"),
                         (found["worktree"], found["state"], found["chunk 2"]))

    def test_an_archived_copy_is_newer_than_an_old_one(self):
        self.write(LIVE, doc("built", "xx"))
        self.commit("CW-5 Doc")
        self.worktree("old")
        os.makedirs(os.path.join(self.repo, os.path.dirname(ARCHIVED)))
        self.git("mv", LIVE, ARCHIVED)
        self.commit("Archive it")
        found = self.state(cwd=os.path.join(self.tmp, "old"))
        self.assert_state("closed", "nothing", found)
        self.assertEqual(ARCHIVED, found["doc"])

    def test_a_close_that_stopped_after_the_archive(self):
        self.write(LIVE, doc("approved", "xx"))
        self.commit("CW-5 Doc")
        other = self.worktree("cw-5")
        self.chunk(1, other)
        self.write(LIVE, doc("built", "xx"), other)
        os.makedirs(os.path.join(other, os.path.dirname(ARCHIVED)))
        self.git("mv", LIVE, ARCHIVED, cwd=other)
        for step in ("staged", "not staged"):
            with self.subTest(step):
                found = self.state()
                self.assert_state("built", "/wf-close CW-5", found)
                self.assertEqual((other, ARCHIVED), (found["worktree"], found["doc"]))
            self.git("reset", "-q", cwd=other)
        self.commit("CW-5 Close", other)
        self.assert_state("closed", "nothing", self.state())

    def test_an_archived_doc_with_uncommitted_changes(self):
        self.write(ARCHIVED, doc("built", "xx"))
        self.commit("CW-5 Close")
        self.write("new.txt", "x\n")
        self.assert_state("closed", "nothing", self.state())
        self.write(ARCHIVED, doc("built", "xx", as_built="More.\n"))
        for step in ("not staged", "staged"):
            with self.subTest(step):
                self.assert_state("built", "/wf-close CW-5", self.state())
            self.git("add", "-A")
        self.write(ARCHIVED, doc("superseded", "xx"))
        self.assert_state("closed", "nothing", self.state())

    def test_doc_commits_of_a_merged_branch_that_left_the_doc_as_it_was(self):
        self.write(LIVE, doc())
        self.commit("Doc")
        other = self.worktree("cw-5")
        for text in (doc(ticks="x "), doc()):
            self.write(LIVE, text, other)
            self.commit("Edit", other)
        self.commit("Unrelated")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "cw-5")
        self.assertEqual(self.repo, self.state().get("worktree"))

    def test_ac4_the_current_worktree_of_two_equal_ones(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        second, third = self.worktree("second"), self.worktree("third")
        self.commit("Not of the ticket", third)
        for cwd in (self.repo, second, third):
            self.assertEqual(cwd, self.state(cwd=cwd).get("worktree"))

    def test_the_first_of_equal_worktrees_when_the_current_one_has_no_doc(self):
        empty = self.worktree("empty")
        self.git("switch", "-q", "-c", "cw-5")
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        self.worktree("second")
        self.assertEqual(self.repo, self.state(cwd=empty).get("worktree"))

    def test_ac5_diverged_copies(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        other = self.worktree("cw-5")
        self.chunk(1, other)
        self.write(LIVE, doc(ticks=" x"))
        self.commit("Tick")
        lines = self.lines("CW-5")
        self.assertEqual(["ticket: CW-5", "state: unclear"], lines[:2])
        self.assertRegex(lines[2], r"^reason: \S")
        self.assertEqual([f"copy: {self.repo}/{LIVE} (main)", f"copy: {other}/{LIVE} (cw-5)",
                          "next: ask the user"], lines[3:])

    def test_ac6_two_docs_in_one_folder(self):
        for index, folder in enumerate(("docs/specs/cw", "docs/specs/archive/cw")):
            with self.subTest(folder):
                repo = self.new_repo(f"two-{index}")
                first = self.write(f"{folder}/cw-5-a.md", doc("built", "xx"), repo)
                second = self.write(f"{folder}/cw-5-b.md", doc("built", "xx"), repo)
                found = self.state(cwd=repo)
                self.assert_state("unclear", "ask the user", found)
                self.assertEqual([f"{first} (main)", f"{second} (main)"], found["copy"])

    def test_the_archive_is_read_only_without_a_doc_outside_it(self):
        self.write(ARCHIVED, doc("superseded"))
        self.write(LIVE.replace("state", "again"), doc())
        self.assert_state("approved", "/wf-build CW-5", self.state())

    def test_ac7_branch_name(self):
        self.write(LIVE, doc())
        commit = self.commit("CW-5 Doc")
        self.git("switch", "-q", "-c", "feature/cw-5")
        self.git("tag", "feature/cw-5")
        self.assertEqual("feature/cw-5", self.state().get("branch"))
        self.git("switch", "-q", "--detach")
        self.assertEqual(f"detached at {commit}", self.state().get("branch"))

    def test_ac8_a_longer_number_is_another_ticket(self):
        self.write("docs/specs/cw/cw-55-other.md", doc(ticket="CW-55"))
        self.write("docs/specs/cw/cw-5-wrong.md", doc(ticket="CW-55"))
        self.commit("CW-55 Doc")
        self.assert_state("none", "/wf-design CW-5", self.state())
        self.write(LIVE, doc(ticket="cw-5"))
        self.commit("CW-5 Doc")
        other = self.worktree("other")
        self.chunk(1, other, ticket="CW-55")
        self.write("docs/specs/cw/cw-55-other.md", doc("draft", ticket="CW-55"))
        self.commit("CW-55 Again")
        found = self.state()
        self.assert_state("approved", "/wf-build CW-5", found)
        self.assertEqual("open Title 1", found["chunk 1"])

    def test_ac9_uncommitted_files(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        names = [f"src/f{n:02}.py" for n in range(1, 24)]
        for name in names[:20]:
            self.write(name, "x\n")
        self.assertEqual(", ".join(names[:20]), self.state().get("uncommitted"))
        for name in names[20:]:
            self.write(name, "x\n")
        self.assertEqual(", ".join(names[:20]) + ", and 3 more", self.state().get("uncommitted"))

    def test_ac10_no_ticket_id(self):
        for args in ((), ("",), ("docs/specs/cw/cw-5-state.md",), ("CW",), ("CW-5x",), ("5-5",)):
            with self.subTest(args):
                self.assertEqual(["ticket: none given", "state: none", "next: ask for the ticket ID"],
                                 self.lines(*args))

    def test_ac11_outside_a_repo(self):
        found = self.state(cwd=self.tmp)
        self.assert_state("unclear", "ask the user", found)
        self.assertIn("not a git repository", found["reason"])

    def test_ac11_a_table_that_cannot_be_used(self):
        for rows, reason in (("", "no rows"), ("| one | `a.py` | x | y |\n", "Chunk cell is not one integer")):
            with self.subTest(reason):
                path = self.write(LIVE, doc(rows=rows))
                found = self.state()
                self.assert_state("unclear", "ask the user", found)
                self.assertIn(reason, found["reason"])
                self.assertEqual([f"{path} (main)"], found["copy"])
        self.write(LIVE, doc("superseded", rows="| one | `a.py` | x | y |\n"))
        found = self.state()
        self.assert_state("closed", "nothing", found)
        self.assertNotIn("chunk 1", found)

    def test_ac11_a_sample_in_a_code_block_does_not_count(self):
        sample = (f"```markdown\n## Chunks\n\n{TABLE}| 1 | `a.py` | change | AC1 |\n\n### Chunk progress\n"
                  "- [x] Chunk 1: Sample\n- [x] Chunk 2: Sample\n- Build review: CLEAN\n```\n\n")
        text = doc()
        cases = {
            "before the section": text.replace("## Chunks\n", f"{sample}## Chunks\n", 1),
            "inside the section": text.replace("## Chunks\n", f"## Chunks\n\n{sample}", 1),
            "in the progress list": text.replace("### Chunk progress\n", f"### Chunk progress\n{sample}", 1),
        }
        for name, sampled in cases.items():
            with self.subTest(name):
                self.write(LIVE, sampled)
                found = self.state()
                self.assert_state("approved", "/wf-build CW-5", found)
                self.assertEqual(("open Title 1", "open Title 2", "none"),
                                 (found["chunk 1"], found["chunk 2"], found["review"]))

    def test_ac12_a_review_line_in_as_built(self):
        self.write(LIVE, doc(ticks="xx", as_built="- Build review: CLEAN\n"))
        found = self.state()
        self.assert_state("built", "/wf-build CW-5", found)
        self.assertEqual("none", found["review"])

    def test_ac13_a_deleted_worktree(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        other = self.worktree("cw-5")
        self.chunk(1, other)
        shutil.rmtree(other)
        found = self.state()
        self.assert_state("approved", "/wf-build CW-5", found)
        self.assertEqual(self.repo, found["worktree"])

    def test_ac14_unmerged_file(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        self.git("switch", "-q", "-c", "other")
        self.write("README.md", "theirs\n")
        self.commit("Theirs")
        self.git("switch", "-q", "main")
        self.write("README.md", "ours\n")
        self.chunk(1)
        self.git("merge", "-q", "other", check=False)
        found = self.state()
        self.assert_state("building", "/wf-build CW-5", found)
        self.assertEqual("unmerged paths", found["uncommitted"])

    def test_the_spec_dir_of_the_project(self):
        self.write(".claude/workflow/project-config.json", json.dumps({"specDir": "specs"}))
        self.write(LIVE, doc())
        self.write("specs/cw/cw-5-state.md", doc("draft"))
        self.assertEqual("specs/cw/cw-5-state.md", self.state().get("doc"))

    def test_a_branch_without_commits(self):
        repo = os.path.join(self.tmp, "empty")
        os.makedirs(repo)
        self.git("init", "-q", "-b", "main", cwd=repo)
        self.write(LIVE, doc(), repo)
        found = self.state(cwd=repo)
        self.assert_state("approved", "/wf-build CW-5", found)
        self.assertEqual("main", found["branch"])

    def test_in_a_submodule(self):
        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        outer = self.new_repo("outer")
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", self.repo, "sub", cwd=outer)
        found = self.state(cwd=os.path.join(outer, "sub"))
        self.assert_state("approved", "/wf-build CW-5", found)
        self.assertEqual(os.path.join(outer, "sub"), found["worktree"])

    def test_names_that_are_not_ascii(self):
        self.write("docs/specs/cw/cw-5-å \"b\".md", doc())
        self.commit("Doc")
        other = self.worktree("other")
        self.write("docs/specs/cw/cw-5-å \"b\".md", doc(ticks="x "), other)
        self.commit("Tick", other)
        self.write("ö.txt", "x\n", other)
        found = self.state()
        self.assertEqual((other, "ö.txt"), (found.get("worktree"), found.get("uncommitted")))

    def test_nothing_is_written(self):
        def snapshot():
            files = {}
            for folder, _, names in os.walk(self.tmp):
                for name in names:
                    path = os.path.join(folder, name)
                    with open(path, "rb") as handle:
                        files[path] = (handle.read(), os.stat(path).st_mtime_ns)
            return files

        self.write(LIVE, doc())
        self.commit("CW-5 Doc")
        self.worktree("cw-5")
        self.write("new.txt", "x\n")
        os.utime(os.path.join(self.repo, "README.md"), (1, 1))  # makes a plain `git status` write the index
        before = snapshot()
        self.assert_state("approved", "/wf-build CW-5", self.state())
        self.assertEqual(before, snapshot())


if __name__ == "__main__":
    unittest.main()
