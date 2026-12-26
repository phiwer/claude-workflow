"""Tests for approval.py, against_repo.py and progress.py, on a copy of the fixture repo. Run with:
python3 -m unittest discover -s factory/tests
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from factory import against_repo, approval, cli, contract, progress, workflow  # noqa: E402
from factory.common import FactoryError, changed_files, git, head, read_json  # noqa: E402

DOC = "docs/specs/demo/demo-2-slugs.v1.md"
DOC2 = "docs/specs/demo/demo-2-slugs.v2.md"
APPROVAL = "docs/specs/demo/demo-2-slugs.v1.approval.json"
LEDGER = "docs/specs/token-ledger/DEMO-2.csv"
SLUG_TEST = "python3 -m unittest tests.test_slugify"


class Terminal(io.StringIO):
    """A stdin that looks like a terminal. `before` maps a question's number to something that
    happens while it is open."""
    def __init__(self, *answers, before=None):
        super().__init__()
        self.answers, self.before, self.asked = list(answers), before or {}, 0

    def isatty(self):
        return True

    def readline(self, *_):
        self.asked += 1
        self.before.get(self.asked, lambda: None)()
        return self.answers.pop(0) + "\n" if self.answers else ""


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="factory-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "repo")
        shutil.copytree(os.path.join(HERE, "fixtures", "complete"), self.root,
                        ignore=shutil.ignore_patterns("__pycache__"))
        settings = os.path.join(self.tmp, "gitconfig")
        with open(settings, "w", encoding="utf-8") as handle:
            handle.write("[user]\n\tname = Ada\n\temail = ada@example.com\n")
        patch = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": settings, "GIT_CONFIG_NOSYSTEM": "1"})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        git(self.root, "init", "-q", "-b", "main")
        self.commit("start")
        git(self.root, "switch", "-q", "-c", "demo-2")
        self.config = workflow.load_config(self.root)

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8") as handle:
            return handle.read()

    def exists(self, path):
        return os.path.exists(os.path.join(self.root, path))

    def edit(self, *changes, path=DOC):
        text = self.read(path)
        for old, new in changes:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        self.write(path, text)

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", message)
        return head(self.root)

    def spec(self, doc=DOC):
        return approval.load(self.root, doc)

    def chunk(self, number, spec=None):
        """Commits whatever is in the tree as this chunk."""
        return self.commit(progress.message(spec or self.spec(), number, "run", ["fake (none)"]))

    def version_2(self):
        self.write(DOC2, self.read(DOC))
        self.edit(("version: 1", "version: 2"),
                  ("# Rename shorten and add slugs\n",
                   "# Rename shorten and add slugs\nChanged from version 1: nothing.\n"), path=DOC2)

    def approve(self, *args, stdin=None):
        out, err = io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n"), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", stdin or io.StringIO()):
            code = cli.main(["approve", *(args or ("DEMO-2",))])
        self.out, self.err = out.buffer.getvalue().decode(), err.getvalue()
        return code


class ApproveTest(FixtureCase):
    NOT_TRIED = "New checks are not tried without the code: testPaths is missing or empty in .factory/guardrails.json"

    def test_the_sentence_about_test_paths(self):
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertIn(f"must still pass\n{self.NOT_TRIED}\n\nThe build may change", self.out)
        spec = self.spec()
        config = json.loads(self.read(".factory/guardrails.json"))
        for globs in ([], ["tests/**"]):
            self.write(".factory/guardrails.json", json.dumps(dict(config, testPaths=globs)))
            self.commit("test paths")
            text = approval.summary(self.root, spec, self.config, ["Checks: none"])
            self.assertEqual(self.NOT_TRIED in text, not globs, globs)
        self.write(".factory/guardrails.json", json.dumps(config))
        self.commit("no test paths")
        old = [dict(c, kind="unchanged") if c["kind"] == "new" else c for c in spec["criteria"]]
        self.assertNotIn(self.NOT_TRIED, approval.summary(self.root, dict(spec, criteria=old), self.config,
                                                          ["Checks: none"]))

    def count_runs(self):
        """Lets the spec's own checks leave a line outside the repo."""
        log = os.path.join(self.tmp, "ran").replace(os.sep, "/")     # for a shell
        self.edit((f"slug-tests: `{SLUG_TEST}`", f"slug-tests: `echo x >> {log}; {SLUG_TEST}`"))
        return log

    def test_yes_to_both_questions(self):
        terminal = Terminal("y", "YES")
        before = head(self.root)
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 2)
        self.assertLess(self.out.index(f"slug-tests    {SLUG_TEST}"), self.out.index("Run them now? [y/N]"))
        for line in ("DEMO-2 version 1: Rename shorten and add slugs", DOC,
                     "  1. Rename shorten to shortened",
                     "Protected files among them: none"):
            self.assertIn(line, self.out.splitlines())
        self.assertNotIn("Not read by", self.out)
        found = read_json(os.path.join(self.root, APPROVAL))
        self.assertEqual(found.pop("approvedAt")[-6:], "+00:00")
        self.assertEqual(found, {
            "version": 1, "approvedBy": "Ada", "confirmedBy": "prompt", "commit": before,
            "spec": {"id": "DEMO-2", "version": 1, "file": "demo-2-slugs.v1.md",
                     "sha256": self.spec()["sha256"]},
            "baseline": {"tests": "pass", "slug-tests": "fail", "rename-tests": "fail"}})
        self.assertEqual(approval.verify(self.root, self.spec())["approvedBy"], "Ada")
        self.assertEqual(list(changed_files(self.root)), [])     # approve committed it
        self.assertEqual(git(self.root, "show", "--name-only", "--format=%s", "HEAD").stdout.split(),
                         "DEMO-2 Approve version 1: Rename shorten and add slugs".split() + [APPROVAL])

    def test_no_to_the_first_question_runs_nothing(self):
        log = self.count_runs()
        for answer in ("n", ""):
            terminal = Terminal(answer)
            self.assertEqual(self.approve(stdin=terminal), 1)
            self.assertEqual(terminal.asked, 1)
        self.assertFalse(os.path.exists(log))
        self.assertFalse(self.exists(APPROVAL))

    def test_no_to_the_second_question_approves_nothing(self):
        log = self.count_runs()
        self.assertEqual(self.approve(stdin=Terminal("y", "n")), 1)
        self.assertTrue(os.path.exists(log))
        self.assertFalse(self.exists(APPROVAL))

    def test_ctrl_c_approves_nothing(self):
        def interrupt():
            raise KeyboardInterrupt
        self.assertEqual(self.approve(stdin=Terminal("y", before={2: interrupt})), 1)
        self.assertFalse(self.exists(APPROVAL))

    def test_option_yes_shows_the_same_and_asks_nothing(self):
        self.edit(("## Open questions", "## Rollout\nSlowly.\n\n## Open questions"))
        self.write(".factory/guardrails.json", self.read(".factory/guardrails.json").replace(
            '"version": 1', '"version": 1, "protectedPaths": ["CHANGE*"]'))
        self.commit("settings")
        self.assertEqual(self.approve("DEMO-2", "--yes", "--details"), 0, self.err)
        for text in ("This spec runs these commands", "Chunk 2: Add slugify",
                     "Protected files among them: CHANGELOG.md",
                     "Not read by the factory:\n  ## Rollout"):
            self.assertIn(text, self.out)
        self.assertNotIn("[y/N]", self.out)
        self.assertEqual(read_json(os.path.join(self.root, APPROVAL))["confirmedBy"], "--yes")

    def test_without_a_terminal(self):
        log = self.count_runs()
        self.assertEqual(self.approve(), 2)
        self.assertIn("run it in a terminal, or add --yes", self.err)
        self.assertFalse(os.path.exists(log))

    def test_without_own_checks_there_is_one_question(self):
        text = self.read(DOC)
        text = re.sub(r"## Checks\n.*?(?=## Acceptance)", "", text, flags=re.DOTALL)
        self.write(DOC, re.sub(r"\[new: [\w-]+\]", "[manual]", text))
        terminal = Terminal("y")
        self.assertEqual(self.approve(stdin=terminal), 0, self.err)
        self.assertEqual(terminal.asked, 1)

    def test_without_a_git_name(self):
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull}):
            self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("git config --global user.name", self.err)

    def test_twice_and_after_an_edit(self):
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        before = self.read(APPROVAL)
        self.assertEqual(self.approve(), 0)
        self.assertIn("already approved and unchanged", self.out)
        self.edit(("## Plan", "## Plans"))      # broken as well as changed
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("version 1 was approved with another text. Restore it, or save your text as "
                      "version 2.", self.err)
        self.assertEqual(self.read(APPROVAL), before)

    def test_an_edit_while_the_question_is_open(self):
        edit = lambda: self.edit(("typed by hand", "typed by foot"))
        self.assertEqual(self.approve(stdin=Terminal("y", "y", before={2: edit})), 2)
        self.assertIn("changed meanwhile", self.err)
        self.assertFalse(self.exists(APPROVAL))

    def test_problems_stop_it_even_with_yes(self):
        self.edit(("version: 1", "version: 1\ntype: Spec"))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn(f"\n{DOC}:1: ", self.err)
        git(self.root, "checkout", "--", DOC)
        self.write("other.py", "from textkit import shorten\n")
        git(self.root, "add", "other.py")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("other.py", self.err)
        self.assertFalse(self.exists(APPROVAL))

    def test_a_replaced_version_is_refused(self):
        self.version_2()
        self.assertEqual(self.approve(DOC, "--yes"), 2)
        self.assertIn("replaced by version 2", self.err)

    def test_verify(self):
        with self.assertRaisesRegex(FactoryError, "not approved"):
            approval.verify(self.root, self.spec())
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0)
        self.version_2()
        self.write(APPROVAL.replace(".v1.", ".v2."), self.read(APPROVAL))
        with self.assertRaisesRegex(FactoryError, "is for DEMO-2 version 1"):
            approval.verify(self.root, self.spec(DOC2))
        found = json.loads(self.read(APPROVAL))
        del found["baseline"]
        self.write(APPROVAL, json.dumps(found))
        with self.assertRaisesRegex(FactoryError, "baseline is missing"):
            approval.verify(self.root, self.spec())


class CompareTest(FixtureCase):
    def compare(self, finished=(), rev=None):
        return against_repo.compare(self.root, self.spec(), self.config, finished, rev)

    def one(self, expected, **kwargs):
        problems = self.compare(**kwargs)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(expected, problems[0])
        return problems[0]

    def test_the_fixture_fits(self):
        self.assertEqual(self.compare(), [])
        self.assertEqual(self.compare(rev="HEAD"), [])

    def test_sources(self):
        self.edit(("[verified: `report.py`, `legacy.py`]", "[verified: `tests/`, 3.1, `gone.py`]"))
        self.one("A1 was verified against `gone.py`")
        self.assertEqual(self.compare(finished={1: "x"}, rev="HEAD"), [])

    def test_check_names(self):
        self.edit(("[unchanged: tests]", "[unchanged: test]"))
        self.one("AC4 names the check test")
        self.edit(("[unchanged: test]", "[unchanged: tests]"), ("- rename-tests:", "- tests:"),
                  ("[new: rename-tests]", "[manual]"))
        self.one("tests is also the name of a check")
        git(self.root, "rm", "-q", "--cached", ".factory/guardrails.json")
        git(self.root, "commit", "-q", "-m", "x")
        self.one("commit it first")

    def test_files(self):
        self.edit(("- change `report.py`", "- change `reports.py`"),
                  ("- create `tests/test_slugify.py`", "- create `tests/test_shortened.py`"),
                  ("- note: keep", "- change `legacy.py`: gone by now\n- note: keep"))
        problems = against_repo.files(self.root, self.spec(), {})
        self.assertEqual(len(problems), 3, problems)
        self.assertIn("chunk 1 says change `reports.py`", problems[0])
        self.assertIn("chunk 2 says create `tests/test_shortened.py`, but it already exists", problems[1])
        self.assertIn("chunk 2 says change `legacy.py`", problems[2])

    def test_an_ignored_path_and_a_folder_cannot_be_created(self):
        self.edit(("- create `tests/test_slugify.py`", "- create `__pycache__/slug.py`"))
        self.one("git ignores that path")
        self.edit(("- create `__pycache__/slug.py`", "- create `tests`"))
        self.one("already exists")

    def test_working_tree_or_head(self):
        self.write("tests/test_slugify.py", "")     # half a chunk
        self.one("already exists")
        self.assertEqual(self.compare(rev="HEAD"), [])
        os.remove(os.path.join(self.root, "tests/test_slugify.py"))
        os.remove(os.path.join(self.root, "textkit.py"))
        self.assertEqual(len(against_repo.files(self.root, self.spec(), {})), 2)
        self.assertEqual(self.compare(rev="HEAD"), [])

    def test_a_mention_outside_chunks_and_keeps(self):
        self.write("src/a.py", "shorten(1)\n")
        self.write("src/b.py", "shortened(1) unshorten my_shorten shorten2\n")
        self.write("docs/builds/old.md", "shorten\n")
        self.write("docs/shorten.txt", "a path counts\n")
        self.write("src/c.bin", "shorten\0")
        self.assertEqual(self.compare(), [])     # untracked files are not searched
        self.commit("more")
        for rev in (None, "HEAD"):
            text = self.one("`shorten` is also mentioned in 2 file(s)", rev=rev)
            self.assertEqual(re.findall(r"^ +(\S+)$", text, re.MULTILINE), ["docs/shorten.txt", "src/a.py"])
        self.one("`shorten`", finished={1: "x"})
        self.assertEqual(self.compare(finished={1: "x", 2: "x"}), [])
        self.edit(("- removed `shorten`\n", "- removed `shorten` in `*.py`\n"))
        self.assertEqual(self.compare(), [])

    def test_names_that_do_not_end_in_a_letter(self):
        self.write("a.txt", "xshorten(y\n")
        self.commit("a")
        entry = {"name": "(y", "in": None}
        self.assertEqual(against_repo.mentions(self.root, entry, self.config), ["a.txt"])
        entry["name"] = "shorten("
        self.assertNotIn("a.txt", against_repo.mentions(self.root, entry, self.config))

    def test_a_name_that_is_nowhere(self):
        self.edit(("- removed `legacy`", "- removed `legacyy`"))
        self.one("`legacyy` is mentioned nowhere")
        self.assertNotIn("nowhere", "".join(
            against_repo.impact(self.root, self.spec(), self.config, {1: "x"})))

    def test_a_long_list_is_cut(self):
        for number in range(23):
            self.write(f"many/{number:02}.py", "shorten\n")
        self.commit("many")
        text = self.one("23 file(s) that no chunk and no keep names, the first 20 are:")
        self.assertIn("many/19.py", text)
        self.assertNotIn("many/20.py", text)

    def test_leftovers(self):
        def left(chunk=None):
            return [(f["kind"], f["name"], f["path"]) for f in
                    against_repo.leftovers(self.root, self.spec(), self.config, chunk)]
        os.remove(os.path.join(self.root, "legacy.py"))
        os.remove(os.path.join(self.root, "tests/test_textkit.py"))
        self.write("tests/test_shortened.py", "from textkit import shorten\n")
        self.write("new.py", "import legacy\n")
        # textkit.py is also in chunk 2, and new.py in no chunk.
        self.assertEqual(left(1), [("impact", "shorten", "report.py"),
                                   ("impact", "shorten", "tests/test_shortened.py")])
        self.assertEqual(left(2), [("impact", "shorten", "textkit.py")])
        self.assertEqual(len(left()), 4)
        self.assertIn(("impact", "legacy", "new.py"), left())

    def test_leftovers_skip_untracked_workflow_files(self):
        """changed_files ignores them too, so they are not part of any change."""
        def found():
            return {f["path"] for f in against_repo.leftovers(self.root, self.spec(), self.config)}

        self.write(".claude/workflow/X-context.json", '{"note": "shorten"}')
        self.write(".claude/workflow/shorten.json", "{}")
        self.write("new.py", "# shorten\n")
        self.assertIn("new.py", found())
        self.assertFalse([p for p in found() if p.startswith(".claude/")])
        git(self.root, "add", ".claude/workflow/X-context.json")
        self.assertIn(".claude/workflow/X-context.json", found())

    def test_an_approved_spec_in_a_chunk(self):
        other = "docs/specs/demo/demo-1-other.v1.md"
        self.write(other, "text\n")
        self.edit(("change `CHANGELOG.md`", f"change `{other}`"))
        self.assertEqual(self.compare(), [])     # not approved yet, so it may change
        self.write(other.replace(".md", ".approval.json"), "{}")
        for rev in (None, "HEAD"):
            self.commit("other")
            self.assertEqual(against_repo.locked_files(self.root, self.spec(), self.config, {}, rev), [
                f"Chunks: chunk 2 says change `{other}`, but nothing can change an approved spec or "
                f"its approval"])
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("nothing can change an approved spec", self.err)
        self.assertEqual(against_repo.locked_files(self.root, self.spec(), self.config, {2: "x"}), [])

    def test_checks_that_are_due(self):
        self.assertEqual(against_repo.not_due(self.spec(), 1), {"slug-tests"})
        self.assertEqual(against_repo.not_due(self.spec(), 2), set())
        self.edit(("covers: AC3", "covers: AC3, AC1"))     # due when its last chunk is done
        self.assertEqual(against_repo.not_due(self.spec(), 1), {"slug-tests"})


class BaselineTest(FixtureCase):
    def baseline(self):
        return against_repo.baseline(self.root, self.spec(), log=lambda line: None)

    def test_the_fixture(self):
        self.assertEqual(self.baseline(), (
            {"tests": "pass", "slug-tests": "fail", "rename-tests": "fail"}, []))

    def test_every_wrong_result_is_reported(self):
        self.edit((f"`{SLUG_TEST}`", "`true`"),
                  ("`python3 -m unittest tests.test_shortened`, timeout 60", "`sleep 30`, timeout 1"),
                  ("## Acceptance criteria", "- other: `echo why; false`\n- lost: `no-such-command`\n\n"
                                             "## Acceptance criteria"))
        results, problems = self.baseline()
        self.assertEqual(results, {"tests": "pass", "slug-tests": "pass", "rename-tests": "timed out",
                                   "other": "fail", "lost": "not started"})
        self.assertEqual(len(problems), 4, problems)
        for text, problem in zip(("passes already", "timed out after 1s", "why", "could not be started"),
                                 problems):
            self.assertIn(text, problem)

    def test_a_new_check_that_cannot_start_counts_as_failing(self):
        self.edit((f"`{SLUG_TEST}`", "`./later.sh`"))
        results, problems = self.baseline()
        self.assertEqual((results["slug-tests"], problems), ("not started", []))
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.assertIn("ok, cannot start until the build", self.out)
        self.assertEqual(read_json(os.path.join(self.root, APPROVAL))["baseline"]["slug-tests"], "fail")

    def test_a_check_that_writes_into_the_tree(self):
        self.edit((f"`{SLUG_TEST}`", "`echo x > made.txt; false`"))
        _, problems = self.baseline()
        self.assertEqual(len(problems), 1)
        self.assertIn("made.txt", problems[0])


class ProgressTest(FixtureCase):
    def finished(self, doc=DOC):
        return progress.read(self.root, self.spec(doc), self.config)

    def refused(self, *texts, doc=DOC):
        with self.assertRaises(FactoryError) as caught:
            self.finished(doc)
        for text in texts:
            self.assertIn(text, str(caught.exception))
        return str(caught.exception)

    def run_commands(self, text):
        commands = text.split("Run:\n\n")[1].split("\n\nThen")[0]
        subprocess.run(["sh", "-c", commands], cwd=self.root, check=True, capture_output=True)

    def test_the_message(self):
        spec = self.spec()
        text = progress.message(spec, 2, "run-1", ["opus (m)"], ["named it\n`_clean`"], ["no tabs"])
        line = f"Factory-Chunk: DEMO-2 v1 chunk 2 sha256:{spec['sha256'][:16]}"
        self.assertEqual(text, "DEMO-2 Add slugify\n\n- Deviation: named it `_clean`\n- Spec gap: no tabs\n\n"
                               f"{line}\nFactory-Run: run-1\nFactory-Worker: opus (m)\n")
        self.assertEqual(progress.message(spec, 2, "run-1"),
                         f"DEMO-2 Add slugify\n\n{line}\nFactory-Run: run-1\n")

    def test_reads_commits(self):
        self.assertEqual(self.finished(), {})
        one = self.chunk(1)
        self.commit("Factory-Chunk: DEMO-22 v1 chunk 9 sha256:0123456789abcdef")
        two = self.chunk(2)
        self.assertEqual(self.finished(), {1: one, 2: two})

    def test_a_recorded_chunk(self):
        subprocess.run(["sh", "-c", progress.record_command(self.spec(), 1)], check=True,
                       capture_output=True)
        self.assertEqual(self.finished(), {1: head(self.root)})

    def test_after_a_rebase(self):
        self.chunk(1)
        git(self.root, "switch", "-q", "main")
        self.write("x.txt", "x")
        self.commit("x")
        git(self.root, "switch", "-q", "demo-2")
        git(self.root, "rebase", "-q", "main")
        self.assertEqual(self.finished(), {1: head(self.root)})

    def test_after_a_squash(self):
        for number in (1, 2):
            self.write(f"{number}.txt", "x")
            self.chunk(number)
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--squash", "demo-2")
        git(self.root, "commit", "-q", "--no-edit")
        self.assertEqual(self.finished(), {1: head(self.root), 2: head(self.root)})

    def test_refusals(self):
        start = head(self.root)
        self.chunk(1)
        self.edit(("typed by hand", "typed by foot"))
        self.refused("the spec was changed after chunks were built from it", "commit or restore")
        git(self.root, "reset", "-q", "--hard", start)
        self.chunk(2)
        self.refused("chunk 2 is finished, but no commit says that chunk 1 is")
        git(self.root, "reset", "-q", "--hard", start)
        self.write("x.txt", "x")
        self.chunk(1)
        git(self.root, "revert", "--no-edit", "HEAD")
        self.refused("chunk 1 was reverted", "git switch -c demo-2-v2")
        git(self.root, "revert", "--no-edit", "HEAD")
        self.refused("chunk 1 was reverted")

    def test_advice_without_a_finished_chunk(self):
        self.assertEqual(progress.advice(self.root, self.spec(), self.config), "write version 2")

    def test_advice_when_chunks_are_merged(self):
        self.chunk(1)
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--ff-only", "demo-2")
        self.version_2()
        self.refused("version 1 is merged; use a new ticket ID", doc=DOC2)

    def advice(self, doc=DOC):
        return progress.advice(self.root, self.spec(doc), self.config)

    def branch(self):
        return git(self.root, "branch", "--show-current").stdout.strip()

    def built_chunk(self, number=1):
        """A chunk commit that changes a file, as a build makes it."""
        self.write(f"built_{number}.py", "x = 1\n")
        return self.chunk(number)

    def test_new_version_after_unfinished_work_and_no_chunk(self):
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.commit("design")
        self.write("tests/test_slugify.py", "half\n")     # AC1's file, so version 2 cannot be approved
        git(self.root, "rm", "-q", "legacy.py")
        self.version_2()
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        text = self.advice()
        self.assertTrue(text.endswith("\n\nThen write version 2 here."), text)
        self.assertNotIn("git switch", text)
        self.run_commands(text)
        self.assertEqual(self.branch(), "demo-2")
        self.assertEqual(git(self.root, "stash", "list", "--format=%s").stdout.strip(),
                         "On demo-2: DEMO-2 v1, unfinished")
        self.assertEqual(list(changed_files(self.root)), [DOC2])
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)

    def test_new_version_keeps_commits_before_the_first_chunk(self):
        for default in (True, False):
            with self.subTest(default=default):
                git(self.root, "switch", "-q", "-C", "demo-2", "main" if default else "keep")
                if default:
                    git(self.root, "branch", "keep")
                else:
                    git(self.root, "branch", "-q", "-D", "main", "demo-2-v2")
                self.write("setup.cfg", "[x]\n")
                before = self.commit("settings")
                self.built_chunk()
                self.run_commands(self.advice())
                self.assertEqual(self.branch(), "demo-2-v2")
                self.assertEqual(head(self.root), before)     # nothing to bring over, so no commit
                self.assertTrue(self.exists("setup.cfg"))
                self.assertEqual(self.finished(), {})

    def test_new_version_without_a_commit_to_start_from(self):
        git(self.root, "switch", "-q", "--orphan", "alone")
        git(self.root, "checkout", "demo-2", "--", ".")
        first = self.chunk(1)
        text = self.advice()
        self.assertIn(f"the first chunk commit, {first[:10]}, has no parent", text)
        self.assertNotIn("git switch", text)

    def test_new_version_after_a_recorded_chunk(self):
        start = head(self.root)
        self.write("textkit.py", "squashed\n")
        squash = self.commit("squashed")
        subprocess.run(["sh", "-c", progress.record_command(self.spec(), 1)], check=True,
                       capture_output=True)
        first = head(self.root)
        self.built_chunk(2)
        text = self.advice()
        self.assertIn(f"\n  {squash[:10]} squashed", text)
        self.run_commands(text)
        self.assertEqual(self.branch(), "demo-2-v2")
        self.assertEqual(git(self.root, "rev-parse", "HEAD~1").stdout.strip(), start)
        self.assertNotIn("squashed", self.read("textkit.py"))
        self.assertEqual(self.finished(), {})
        git(self.root, "switch", "-q", "demo-2")
        git(self.root, "branch", "-q", "-D", "main", "demo-2-v2")
        self.version_2()
        self.refused("no default branch", first[:10], doc=DOC2)

    def test_new_version_names_the_commits_that_stay_behind(self):
        git(self.root, "switch", "-q", "-c", "side")
        self.write("side.py", "x = 1\n")
        self.commit("side")
        git(self.root, "switch", "-q", "demo-2")
        self.built_chunk()
        self.write("other.py", "x = 1\n")
        other = self.commit("it's the other one")
        self.write(LEDGER, "rows\n")
        ledger = self.commit("ledger")
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge side", "side")
        merge = head(self.root)
        self.built_chunk(2)
        self.version_2()
        git(self.root, "add", DOC2)     # must not end up in the commit of the records
        text = self.advice(DOC2)
        lines = [f"{other[:10]} it's the other one", f"{merge[:10]} merge side"]
        after = text.split("\n\nThen approve version 2 there.\n")[1]
        self.assertEqual([line.strip() for line in after.splitlines()[1:]], lines)
        self.assertIn("git merge", after)
        self.assertNotIn(ledger[:10], text)
        self.run_commands(text)
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, f"?? {DOC2}\n")
        self.assertEqual(git(self.root, "log", "-1", "--format=%B").stdout.strip(),
                         "DEMO-2 Bring over the records of version 1\n\n" + "\n".join(lines))
        self.assertEqual(git(self.root, "show", "--name-only", "--format=").stdout.split(), [LEDGER])
        git(self.root, "cherry-pick", other)
        self.assertTrue(self.exists("other.py"))

    def test_new_version_keeps_the_list_without_records(self):
        self.built_chunk()
        self.write("other.py", "x = 1\n")
        other = self.commit("other")
        text = self.advice()
        self.assertNotIn("git checkout", text)
        self.run_commands(text)
        self.assertEqual(git(self.root, "log", "-1", "--format=%b").stdout.strip(), f"{other[:10]} other")

    def test_new_version_from_a_detached_head(self):
        self.built_chunk()
        self.write("docs/builds/demo-2-v1-run.md", "report\n")
        self.commit("report")
        git(self.root, "switch", "-q", "--detach")
        self.run_commands(self.advice())
        self.assertEqual(self.branch(), "demo-2-v2")
        self.assertTrue(self.exists("docs/builds/demo-2-v1-run.md"))

    def existing_branch(self):
        """demo-2-v2 has a ledger of its own; work has another one and a report. Returns the text."""
        git(self.root, "switch", "-q", "-c", "demo-2-v2")
        self.write(LEDGER, "newer\n")
        self.commit("newer")
        git(self.root, "switch", "-q", "demo-2")
        self.built_chunk()
        self.write(LEDGER, "older\n")
        self.write("docs/builds/demo-2-v1-run.md", "report\n")
        self.commit("records")
        self.write("textkit.py", "half\n")

    def check_existing_branch(self):
        text = self.advice()
        self.assertNotIn("git switch -c", text)
        self.assertIn("\n\nThen run factory status DEMO-2 there.", text)
        self.run_commands(text)
        self.assertEqual(self.branch(), "demo-2-v2")
        self.assertEqual(self.read(LEDGER), "newer\n")
        self.assertEqual(git(self.root, "show", "--name-only", "--format=").stdout.split(),
                         ["docs/builds/demo-2-v1-run.md"])
        self.assertEqual(changed_files(self.root), {})
        self.assertIn("DEMO-2 v1, unfinished", git(self.root, "stash", "list").stdout)

    def test_new_version_on_a_branch_that_exists(self):
        self.existing_branch()
        self.check_existing_branch()
        git(self.root, "switch", "-q", "demo-2")
        self.assertNotIn("git commit", self.advice())     # everything is there now

    def test_new_version_on_a_branch_that_only_a_remote_has(self):
        self.existing_branch()
        remote = os.path.join(self.tmp, "remote.git")
        git(self.root, "init", "-q", "--bare", remote)
        git(self.root, "remote", "add", "origin", remote)
        git(self.root, "push", "-q", "origin", "demo-2-v2")
        git(self.root, "branch", "-q", "-D", "demo-2-v2")
        self.check_existing_branch()

    def test_new_version_in_another_worktree(self):
        self.built_chunk()
        folder = os.path.join(self.tmp, "other tree")
        git(self.root, "worktree", "add", "-q", "-b", "demo-2-v2", folder, "main")
        text = self.advice()
        self.assertIn("other tree", text)
        self.assertNotIn("Run:", text)
        self.assertNotIn("git ", text)

    def test_new_version_when_this_branch_has_its_name(self):
        self.built_chunk()
        git(self.root, "branch", "-q", "-m", "demo-2-v2")
        text = self.advice()
        self.assertIn("Rename this branch first", text)
        self.assertNotIn("git ", text)

    def test_the_commands_lead_to_an_approved_version_2(self):
        self.write(LEDGER, "rows\n")
        self.write("docs/builds/DEMO-2-v1-run.md", "report\n")
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)
        self.commit("design")
        self.write("report.py", self.read("report.py") + "# built\n")
        self.chunk(1)
        git(self.root, "rm", "-q", "legacy.py")     # chunk 2, unfinished; a deletion in the index
        self.write("textkit.py", "half\n")
        self.write("new [file].py", "half\n")
        self.version_2()
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("this branch has chunk 1 of version 1", self.err)
        self.run_commands(self.err)
        self.assertEqual(git(self.root, "branch", "--show-current").stdout.strip(), "demo-2-v2")
        self.assertEqual(git(self.root, "stash", "list", "--format=%s").stdout.strip(),
                         "On demo-2: DEMO-2 v1, unfinished")
        self.assertEqual(list(changed_files(self.root)), [DOC2])
        for path in (LEDGER, "docs/builds/DEMO-2-v1-run.md", APPROVAL):
            self.assertTrue(self.exists(path), path)
        self.assertEqual(self.approve("DEMO-2", "--yes"), 0, self.err)

    def test_uncommitted_ledger_rows_are_not_put_at_risk(self):
        self.write(LEDGER, "rows\n")
        self.commit("ledger")
        self.chunk(1)
        self.write(LEDGER, "rows\nmore\n")
        self.version_2()
        text = self.refused("commit or restore", LEDGER, doc=DOC2)
        self.assertNotIn("git switch", text)
        self.assertEqual(self.read(LEDGER), "rows\nmore\n")

    def test_design_output(self):
        for path, expected in {
                DOC: True, DOC2: True, APPROVAL: True, LEDGER: True,
                "docs/specs/demo/demo-2-assets/a/b.png": True, "docs/builds/demo-2-v1-x.md": True,
                "docs/specs/demo/demo-21-x.v1.md": False, "docs/builds/DEMO-21-v1-x.md": False,
                "docs/specs/demo/demo-2-notes.txt": False, "textkit.py": False}.items():
            self.assertEqual(progress.is_design_output(path, "DEMO-2", self.config), expected, path)

    def test_approve_after_chunks_without_an_approval(self):
        self.chunk(1)
        self.assertEqual(self.approve("DEMO-2", "--yes"), 2)
        self.assertIn("Restore " + APPROVAL, self.err)
        self.assertEqual(contract.approval_path(DOC), APPROVAL)


if __name__ == "__main__":
    unittest.main()
