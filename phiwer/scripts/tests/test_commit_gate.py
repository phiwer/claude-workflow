"""Tests for commit_gate.py: the hook that decides about each `git commit` of Claude.

The cases run the script as Claude Code does, with the hook's JSON on standard input, in a temporary
git repository. A pass is always made by a real run of run-guardrails.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GATE = os.path.join(SCRIPTS, "commit_gate.py")
GUARDRAILS = os.path.join(SCRIPTS, "run-guardrails.py")
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")
sys.path.insert(0, SCRIPTS)
import commit_gate  # noqa: E402

DOC = "docs/specs/cw/a.md"
ARCH = "src/test/ArchitectureTest.java"
GROW = "tests/t.txt"
FREE = ["docs/specs/**", "ROADMAP.md"]
REFUSAL = "Commit refused: these files have not passed the guardrails as they are now."
FORM = "Commit refused: the gate reads a commit only in this form, in a command of its own:"
ALL = "git add -A && git commit -m x"
DOC_TEXT = f"""# Spec

## Chunks

| Chunk | File | Change |
|-------|------|--------|
| 1 | `src/a.txt` | change |
| 2 | `{ARCH}` | change |
| 2 | `{GROW}` | May change existing tests |
"""

class GateCase(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="gate-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update({"GIT_CONFIG_GLOBAL": GITCONFIG, "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
        self.git("init", "-q", "-b", "main")
        self.write(".gitignore", ".claude/workflow/\nignored.txt\n")
        self.write("src/a.txt", "a\n")
        self.write("sub/b.txt", "b\n")
        self.write(ARCH, "one\ntwo\n")
        self.write(GROW, "one\ntwo\n")
        self.write("ROADMAP.md", "- [ ] x\n")
        self.write(DOC, DOC_TEXT)
        self.set_config(protectedPaths=[ARCH], growOnlyPaths=["tests/**"], freePaths=FREE)
        self.commit()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def write(self, path, text, root=None):
        full = os.path.join(root or self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def set_config(self, **extra):
        self.write(".claude/guardrails.json",
                   json.dumps({"version": 1, "checks": [{"id": "ok", "run": "true"}], **extra}))

    def set_project(self, data):
        self.write(".claude/workflow/project-config.json", json.dumps(data))

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")

    def guarded_repo(self, name):
        """Another repo with guardrails, without changes."""
        root = os.path.join(self.tmp, name)
        os.makedirs(root)
        self.git("init", "-q", "-b", "main", cwd=root)
        self.write(".claude/guardrails.json", '{"version": 1, "checks": []}', root=root)
        self.git("add", "-A", cwd=root)
        self.git("commit", "-q", "-m", "c", cwd=root)
        return root

    def passes(self, *args):
        """A run that passes: in change mode, or in chunk mode when a chunk is given."""
        mode = args if "--chunk" in args else ("--change", *args)
        result = subprocess.run(
            [sys.executable, GUARDRAILS, *mode, "--base", self.git("rev-parse", "HEAD"),
             "--report", ".claude/workflow/r.json"],
            cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(0, result.returncode, result.stdout.decode())

    def chunk(self, number):
        self.passes("--chunk", str(number), "--doc", DOC, "--attempt", "1")

    def gate(self, command, cwd=None, stdin=None):
        data = stdin if stdin is not None else json.dumps(
            {"cwd": cwd or self.repo, "tool_name": "Bash", "tool_input": {"command": command}})
        result = subprocess.run([sys.executable, GATE], input=data.encode(), cwd=self.tmp, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return result.returncode, result.stdout.decode(), result.stderr.decode()

    def goes_on(self, command, cwd=None):
        self.assertEqual((0, "", ""), self.gate(command, cwd), command)

    def refused(self, command, text=REFUSAL, cwd=None):
        code, out, err = self.gate(command, cwd)
        self.assertEqual((2, ""), (code, out), command)
        self.assertIn(text, err, command)
        return err

    def not_in_form(self, command, part="", cwd=None):
        self.assertIn(f"\nNot in this form: {part}", self.refused(command, FORM, cwd), command)

    def asks(self, command, *paths):
        code, out, err = self.gate(command)
        self.assertEqual((0, ""), (code, err), command)
        answer = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(("PreToolUse", "ask"), (answer["hookEventName"], answer["permissionDecision"]))
        for path in paths:
            self.assertIn(path, answer["permissionDecisionReason"])


class PassTests(GateCase):

    def test_refuses_without_a_pass(self):  # AC1
        self.write("src/a.txt", "b\n")
        err = self.refused("git commit -m x")
        head = self.git("rev-parse", "HEAD")
        self.assertIn(f"python3 {GUARDRAILS} --change --base {head} --report .claude/workflow/guardrails.json", err)
        self.assertIn('Only files under `freePaths`? Name them: git commit -m "<message>" -- <paths>\n'
                      "Is the spec folder or the roadmap missing there? The user adds it to `freePaths` in "
                      ".claude/guardrails.json and commits that, in this branch too.\n", err)

    def test_goes_on_after_a_pass(self):  # AC2
        self.write("src/a.txt", "b\n")
        for run in (lambda: self.chunk(1), self.passes):
            run()
            self.goes_on(ALL)
            self.git("add", "-A")
            self.goes_on("git commit -m x")
            self.git("reset", "-q")

    def test_a_later_change_makes_the_pass_invalid(self):  # AC2
        self.write("src/a.txt", "b\n")
        self.passes()
        self.write("src/a.txt", "c\n")
        self.refused(ALL)
        self.write("src/a.txt", "b\n")
        self.goes_on(ALL)
        self.write("src/new.txt", "n\n")
        self.refused(ALL)
        os.remove(os.path.join(self.repo, "src/new.txt"))
        os.chmod(os.path.join(self.repo, "src/a.txt"), 0o755)
        self.refused(ALL)
        os.chmod(os.path.join(self.repo, "src/a.txt"), 0o644)
        self.git("commit", "-q", "--allow-empty", "-m", "other")
        self.refused(ALL)

    def test_a_broken_record_is_no_pass(self):
        self.write("src/a.txt", "b\n")
        for text in ("{", "[]", '{"version": 1}'):
            self.write(".git/phiwer-guardrails-pass.json", text)
            self.refused(ALL)

    def test_only_free_files_need_no_pass(self):  # AC3
        self.goes_on(ALL)
        self.write(DOC, "changed\n")
        self.write("docs/specs/token-ledger/x.md", "new\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.goes_on("git add -A && git commit -m x")

    def test_a_merge_goes_on(self):  # AC9
        self.git("checkout", "-q", "-b", "other")
        self.write("src/a.txt", "other\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("src/a.txt", "main\n")
        self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "other")
        for command in (ALL, "git commit -am x", "git commit", "git -C sub commit --no-edit", "git commit -F -",
                        "git add -A; git commit -m \"$MSG\"", "git commit --amend && git log"):
            self.goes_on(command)
        self.write("src/a.txt", "both\n")
        self.goes_on("git add -A && git commit --no-edit")
        other = self.guarded_repo("other")
        self.not_in_form(f"git commit --no-edit && git -C {other} commit", "--no-edit")
        self.goes_on(f"git -C {self.repo} commit", cwd=self.tmp)

    def test_asks_for_a_protected_file(self):  # AC11
        self.write(ARCH, "one\n")
        self.chunk(2)
        self.asks(ALL, ARCH)
        self.passes("--allow", ARCH)
        self.asks(ALL, ARCH)

    def test_asks_for_a_rewritten_test(self):  # AC11
        self.write(GROW, "one\nchanged\n")
        self.chunk(2)
        self.asks(ALL, GROW)
        self.passes("--allow", GROW)
        self.asks(ALL, GROW)
        self.write(GROW, "one\ntwo\nthree\n")
        self.passes()
        self.goes_on(ALL)

    def test_a_moved_submodule_makes_the_pass_invalid(self):  # AC18
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.git("init", "-q", cwd=other)
        self.git("commit", "-q", "--allow-empty", "-m", "1", cwd=other)
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", other, "module")
        self.commit()
        module = os.path.join(self.repo, "module")
        self.git("commit", "-q", "--allow-empty", "-m", "2", cwd=module)
        self.passes()
        self.goes_on(ALL)
        self.git("commit", "-q", "--allow-empty", "-m", "3", cwd=module)
        self.refused(ALL)

    def test_the_config_is_for_the_user(self):
        self.set_config(protectedPaths=[])
        self.refused(ALL, "only the user can commit")

    def test_each_worktree_has_its_own_pass(self):
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", tree)
        self.write("src/a.txt", "b\n")
        self.write("src/a.txt", "b\n", root=tree)
        self.passes()
        self.goes_on(ALL)
        self.refused(ALL, cwd=tree)


class NamedPathTests(GateCase):

    def setUp(self):
        super().setUp()
        self.write("src/a.txt", "b\n")

    def test_free_paths_go_on(self):  # AC8
        self.write(DOC, "changed\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.write("docs/specs/new.md", "x\n")
        for command in (f"git commit -m x -- {DOC} ROADMAP.md", f"git commit -qm x -- {DOC}",
                        "git commit -m x -- docs/specs", "git commit -m x -- docs", "git commit -m x -- 'docs/specs/*'",
                        "cd docs/specs && git commit -m x -- cw/a.md", "cd docs && git commit -m x -- .",
                        "git add docs/specs/new.md && git commit -m x -- docs/specs/new.md",
                        f"git add -- {DOC} && git commit -F - -- {DOC} <<'EOF'\nx\nEOF",
                        f"git add -A && git commit -m x -- {DOC}"):
            self.goes_on(command)

    def test_a_deleted_or_moved_file_is_free(self):  # AC8
        os.makedirs(os.path.join(self.repo, "docs/specs/archive"))
        os.rename(os.path.join(self.repo, DOC), os.path.join(self.repo, "docs/specs/archive/a.md"))
        os.remove(os.path.join(self.repo, "ROADMAP.md"))
        for paths in (DOC, "docs/specs/cw", "ROADMAP.md", f"{DOC} docs/specs/archive ROADMAP.md"):
            self.goes_on(f"git add -- docs/specs/archive/a.md && git commit -m x -- {paths}")

    def test_other_paths_do_not(self):  # AC8
        self.write(DOC, "changed\n")
        for command in (f"git commit -m x -- {DOC} src/a.txt", "git commit -m x -- src", "git commit -m x --",
                        "git commit -m x", "git commit -m x -- .", "git commit -m x -- docs/specs/../../src/a.txt",
                        "git commit -m x -- '*.txt'", "git commit -m x -- 's*'", "git commit -m x -- ':(top)src'",
                        "cd docs/specs && git commit -m x -- :/src", "cd docs/specs && git commit -m x -- ':!x' ../..",
                        "git add -A && git commit -m x", f"git add -- {DOC} && git commit -m x"):
            self.refused(command)
        self.passes()
        self.goes_on("git commit -m x -- .")

    def test_a_new_file_that_the_commit_takes_needs_a_pass(self):  # AC8
        self.write("src/new.txt", "n\n")
        self.refused("git add -- src/new.txt && git commit -m x -- docs src/new.txt")
        self.write("docs/other.md", "n\n")
        self.goes_on("git commit -m x -- docs")  # not in the index, so git leaves it out
        self.refused("git add -- docs && git commit -m x -- docs")

    def test_a_protected_file_is_never_free(self):  # AC8
        self.git("checkout", "--", "src/a.txt")
        self.set_config(protectedPaths=["docs/adr/**"], freePaths=["docs/**", "ROADMAP.md"])
        self.write("docs/adr/1.md", "a\n")
        self.commit()
        self.goes_on("git add docs && git commit -m x -- docs")
        self.write("docs/adr/1.md", "b\n")
        for command in (ALL, "git commit -m x -- docs", "git commit -m x -- docs/adr/1.md"):
            self.refused(command)
        self.goes_on(f"git commit -m x -- {DOC}")
        self.passes("--allow", "docs/adr/1.md")
        self.asks("git commit -m x -- docs", "docs/adr/1.md")


class FreePathsTests(GateCase):
    """What needs no pass is what `freePaths` names in the config of HEAD."""

    def configure(self, **extra):
        self.set_config(**extra)
        self.commit()

    def test_the_project_config_frees_nothing(self):  # AC1 of CW-33
        self.set_project({"specDir": "src", "roadmapFile": "sub/b.txt"})
        self.write("src/a.txt", "b\n")
        self.write("sub/b.txt", "c\n")
        self.refused("git commit -m x -- src")
        self.refused("git commit -m x -- sub/b.txt")

    def test_only_what_the_key_names_is_free(self):  # AC2 of CW-33
        self.write("specs/a.md", "a\n")
        self.configure(freePaths=["specs/**", "ROADMAP.md"])
        self.write("specs/a.md", "b\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.goes_on("git commit -m x -- specs/a.md ROADMAP.md")
        self.goes_on(ALL)
        self.write("src/a.txt", "b\n")
        self.goes_on("git commit -m x -- specs/a.md ROADMAP.md")
        self.refused(ALL)
        self.write(DOC, "changed\n")
        self.refused(f"git commit -m x -- {DOC}")

    def test_without_the_key_and_with_an_empty_list(self):  # AC3 of CW-33
        for extra, free in (({}, True), ({"freePaths": []}, False)):
            self.configure(**extra)
            self.write(DOC, json.dumps(extra))
            self.write("ROADMAP.md", json.dumps(extra))
            (self.goes_on if free else self.refused)(f"git commit -m x -- {DOC}")
            self.refused("git commit -m x -- ROADMAP.md")

    def test_only_the_key_in_head_counts(self):  # AC4 of CW-33
        self.write("src/a.txt", "b\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.set_config(freePaths=["src/**"])
        for staged in (False, True):
            if staged:
                self.git("add", "-A")
            self.refused("git commit -m x -- src")
            self.goes_on("git commit -m x -- ROADMAP.md")

    def test_a_key_that_is_no_list_of_strings(self):  # AC5 of CW-33
        for value in ("docs/**", [1], None, {}):
            self.configure(freePaths=value)
            self.write(DOC, "changed\n")
            self.refused(f"git commit -m x -- {DOC}", "invalid config: freePaths must be a list of strings")

    def test_what_the_guardrails_protect_is_never_free(self):  # AC6 of CW-33
        self.write("base.txt", "1\n2\n")
        self.configure(freePaths=["**"], protectedPaths=[ARCH], growOnlyPaths=["tests/**"],
                       shrinkOnlyPaths=["base.txt"])
        self.write("src/a.txt", "b\n")
        self.goes_on(ALL)
        for path, text in ((ARCH, "one\n"), (GROW, "one\ntwo\nthree\n"), ("base.txt", "1\n"),
                           (".claude/guardrails.json", '{"version": 1, "checks": []}')):
            self.write(path, text)
            self.refused(f"git commit -m x -- {path}")
            self.refused(ALL)
            self.goes_on("git commit -m x -- src/a.txt")
            self.git("checkout", "--", path)


class TempFolderTests(GateCase):
    """AC10 of CW-33: no commit takes a file that no run of the guardrails judges."""

    KEPT = ".claude/workflow/kept.txt"
    GONE = ".claude/worktrees/gone.txt"
    NEW = ".claude/worktrees/new.txt"

    def setUp(self):
        super().setUp()
        self.write(self.KEPT, "k\n")
        self.write(self.GONE, "g\n")
        self.git("add", "-f", "--", self.KEPT, self.GONE)
        self.commit()

    def takes(self, command, *paths):
        self.assertEqual(
            "Commit refused: it would take files that no run of the guardrails judges:\n"
            + "".join(f"  {path}\n" for path in paths)
            + "Leave them out of git add. Staged before? git restore --staged -- <paths>\n"
            "Only the user adds the folder to .gitignore, or commits such a file or its removal, outside Claude.\n",
            self.refused(command, ""), command)

    def change_all(self):
        self.write(self.KEPT, "changed\n")
        os.remove(os.path.join(self.repo, self.GONE))
        self.write(self.NEW, "n\n")

    def test_a_new_changed_or_deleted_file(self):
        self.change_all()
        for command, paths in ((ALL, (self.KEPT, self.GONE, self.NEW)),
                               (f"git add -- {self.NEW} && git commit -m x", (self.NEW,)),
                               (f"git commit -m x -- {self.KEPT}", (self.KEPT,)),
                               (f"git commit -m x -- {self.GONE}", (self.GONE,)),
                               ("git add -A && git commit -m 'Workflow: T-1 chunk 1'",
                                (self.KEPT, self.GONE, self.NEW))):
            self.takes(command, *paths)

    def test_also_after_a_pass(self):
        self.change_all()
        self.write("src/a.txt", "b\n")
        for run in (self.passes, lambda: self.chunk(1)):
            run()
            self.takes(ALL, self.KEPT, self.GONE, self.NEW)
            self.takes(f"git add -- src {self.NEW} && git commit -m x", self.NEW)
            self.goes_on("git add -- src && git commit -m x")
            self.goes_on("git commit -m x -- src")

    def test_also_when_every_path_is_free(self):
        self.set_config(freePaths=["**"])
        self.commit()
        self.change_all()
        self.takes(ALL, self.KEPT, self.GONE, self.NEW)
        self.takes(f"git commit -m x -- {self.KEPT}", self.KEPT)

    def test_a_file_that_was_staged_before(self):
        self.write("src/a.txt", "b\n")
        self.passes()
        self.write(".claude/workflow/forced.txt", "f\n")
        self.git("add", "-f", "--", ".claude/workflow/forced.txt")
        self.takes("git add -- src && git commit -m x", ".claude/workflow/forced.txt")
        self.goes_on("git commit -m x -- src")
        self.git("restore", "--staged", "--", ".claude/workflow/forced.txt")
        self.goes_on("git add -- src && git commit -m x")

    def test_a_commit_that_leaves_it_out_is_judged_as_before(self):
        self.change_all()
        self.write("src/a.txt", "b\n")
        self.write(DOC, "changed\n")
        self.refused("git add -- src && git commit -m x")
        self.goes_on(f"git commit -m x -- {DOC}")

    def test_many_files(self):
        names = [f".claude/worktrees/{number:02}.txt" for number in range(12)]
        for name in names:
            self.write(name, "n\n")
        self.takes(ALL, *names[:10], "and 2 more")


class LeftOutTests(GateCase):
    """A commit holds everything that passed, as it passed."""

    def setUp(self):
        super().setUp()
        self.write("src/b.txt", "b\n")
        self.commit()
        self.write("src/a.txt", "changed\n")
        self.write("src/b.txt", "changed\n")

    def leaves_out(self, command, *paths, cwd=None):
        text = "".join(f"  {path}\n" for path in paths)
        self.assertEqual("Commit refused: it would leave out changes that are part of what passed:\n" + text
                         + "Name them in git add too. Does a file not belong in this commit? Ask the user.\n",
                         self.refused(command, "", cwd), command)

    def test_a_file_that_is_left_out(self):  # AC5
        self.refused("git add -- src/a.txt && git commit -m x")  # the pass comes first
        self.passes()
        for command in ("git add -- src/a.txt && git commit -m x", "git commit -m x -- src/a.txt",
                        "git add -- src && git commit -m x -- src/a.txt",
                        "cd src && git add a.txt && git commit -F - <<'EOF'\nx\nEOF"):
            self.leaves_out(command, "src/b.txt")
        self.leaves_out("git commit -m x", "src/a.txt", "src/b.txt")
        for command in (ALL, "git add -- src && git commit -m x", "git commit -m x -- src",
                        "git add -- src/a.txt && git add -- src/b.txt && git commit -m x"):
            self.goes_on(command)

    def test_a_new_deleted_or_moved_file_that_is_left_out(self):  # AC5
        self.git("checkout", "--", "src/b.txt")
        self.write("src/new.txt", "n\n")
        os.remove(os.path.join(self.repo, "sub/b.txt"))
        self.passes()
        self.leaves_out("git add -u && git commit -m x", "src/new.txt")
        self.leaves_out("git add -- src && git commit -m x", "sub/b.txt")
        self.leaves_out("git add -- src && git commit -m x -- src/a.txt", "src/new.txt", "sub/b.txt")
        self.goes_on(ALL)
        self.git("checkout", "--", "sub/b.txt")
        os.rename(os.path.join(self.repo, "src/b.txt"), os.path.join(self.repo, "src/moved.txt"))
        self.passes()
        self.leaves_out("git add -- src/a.txt src/new.txt src/moved.txt && git commit -m x", "src/b.txt")
        self.goes_on("git add -- src && git commit -m x")

    def test_what_needs_no_pass_may_be_left_out(self):  # AC5
        self.write(".gitignore", "ignored.txt\n")
        self.write("ignored.txt", "i\n")
        self.write(DOC, "changed\n")
        self.write("docs/specs/new.md", "n\n")
        self.passes()
        self.write(".claude/workflow/new.txt", "n\n")
        self.leaves_out("git add -- src/a.txt .gitignore && git commit -m x", "src/b.txt")
        self.goes_on("git add -- src .gitignore && git commit -m x")

    def test_many_files_that_are_left_out(self):  # AC5
        self.git("checkout", "--", "src")
        names = [f"new/{number:02}.txt" for number in range(12)]
        for name in names[:10]:
            self.write(name, "n\n")
        self.passes()
        self.leaves_out("git commit -m x", *names[:10])
        for name in names[10:]:
            self.write(name, "n\n")
        self.passes()
        self.leaves_out("git commit -m x", *names[:10], "and 2 more")

    def test_another_version_than_the_one_on_disk(self):  # AC6
        self.git("add", "-A")
        self.write("src/a.txt", "changed again\n")
        self.passes()
        self.leaves_out("git commit -m x", "src/a.txt")
        self.leaves_out("git commit -m x -- src/b.txt", "src/a.txt")
        self.goes_on("git add -- src/a.txt && git commit -m x")
        self.goes_on("git commit -m x -- src")
        self.git("add", "-A")
        os.chmod(os.path.join(self.repo, "src/a.txt"), 0o755)
        self.passes()
        self.leaves_out("git commit -m x", "src/a.txt")
        self.goes_on(ALL)
        self.git("add", "-A")
        self.git("checkout", "HEAD", "--", "src/a.txt")
        self.git("add", "-A")
        self.write("src/a.txt", "staged\n")
        self.git("add", "-A")
        self.write("src/a.txt", "a\n")  # back to what HEAD has, but the commit takes the staged one
        self.passes()
        self.leaves_out("git commit -m x", "src/a.txt")

    def test_a_file_that_git_converts_is_not_left_out(self):  # AC6
        self.write(".gitattributes", "*.txt text\n")
        with open(os.path.join(self.repo, "src/a.txt"), "wb") as handle:
            handle.write(b"one\r\ntwo\r\n")
        self.passes()
        self.leaves_out("git add -- src/b.txt .gitattributes && git commit -m x", "src/a.txt")
        self.goes_on(ALL)

    def test_a_submodule_with_changed_files(self):  # AC15
        other = os.path.join(self.tmp, "other")
        self.write("f.txt", "1\n", root=other)
        self.git("init", "-q", cwd=other)
        self.git("add", "-A", cwd=other)
        self.git("commit", "-q", "-m", "1", cwd=other)
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", other, "module")
        self.commit()
        module = os.path.join(self.repo, "module")
        self.write("src/a.txt", "more\n")
        self.git("commit", "-q", "--allow-empty", "-m", "2", cwd=module)
        self.write("module/f.txt", "changed\n")
        self.write("module/new.txt", "n\n")
        for where in (None, ".gitmodules", ".git/config"):
            for ignore in ("none", "untracked", "dirty") if where else ("",):
                with self.subTest(where=where, ignore=ignore):
                    if where:
                        self.git("config", "-f", where, "submodule.module.ignore", ignore)
                    self.passes()
                    self.leaves_out("git add -- src .gitmodules && git commit -m x", "module")
                    self.goes_on("git add -- src .gitmodules module && git commit -m x")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        self.write("src/a.txt", "last\n")
        self.passes()
        self.goes_on("git add -- src && git commit -m x")

    def test_a_change_that_git_status_hides_is_not_left_out(self):
        other = self.guarded_repo("other")
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", other, "module")
        self.commit()
        self.git("commit", "-q", "--allow-empty", "-m", "2", cwd=os.path.join(self.repo, "module"))
        self.git("config", "diff.ignoreSubmodules", "all")
        self.write("src/a.txt", "more\n")
        self.write("src/b.txt", "more\n")
        self.passes()
        self.leaves_out("git add -- src/a.txt && git commit -m x", "src/b.txt")
        self.goes_on("git add -- src && git commit -m x")


class FormTests(GateCase):
    """What the gate reads as a commit, and what it refuses because it can't."""

    def setUp(self):
        super().setUp()
        self.write("src/a.txt", "b\n")
        self.write(".claude/workflow/m.txt", "Title\n")

    def without_and_with_a_pass(self):
        yield
        self.passes()
        yield

    def test_the_form_goes_on(self):  # AC1
        commands = (
            "git add -- src && git commit -m x", f"cd {self.repo} && git add -- src && git commit -m x",
            "cd sub && git add -A && git commit -m x", "cd sub/../src && git add . && git commit -m x",
            "git add -- src && git commit -q -m x", "git add -- src && git commit -m x -q",
            "git add -- src && git commit -qm x", "git add -- src && git commit -m x -m y",
            "git add -- src && git commit -qm x -m y", "git add -- src && git commit -m --amend",
            "git add -- src && git commit -F .claude/workflow/m.txt",
            "cd sub && git add -- ../src && git commit -q -F ../.claude/workflow/m.txt",
            "git add -- src && git commit -m 'one\n\ntwo && three; `four` $(five) \"six\"\n'",
            "git add -- src && git commit -m \"one\n\nit's two && three; <<'EOF' # {four} *\\n \\\"five\\\"\n\"",
            "git add -- src && git commit -F - <<'EOF'\nit's\n\n$MSG `x` \\\n  EOF\nEOF",
            "git add -- src && git commit -q -F - -- src <<'END_1'\nTitle\nEND_1\n",
            "git add src/a.txt && git commit -m x -- src", "git add -u && git commit -m x",
            "git add --update -- src && git add --all && git commit -m x -- src/a.txt sub",
            "git add \\\n  -- src \\\n  && git commit \\\n  -m x", "git add -- src &&\n  git commit -m x\n",
            "git add -- src&&git commit -m x", "'git' add -- 's'\"rc\"/a.txt && git commit -m 'a'\"b\"c=d",
        )
        for command in commands:
            self.refused(command)  # read as a commit, so the pass is missing
        self.passes()
        for command in commands:
            self.goes_on(command)

    def test_another_form_is_refused(self):  # AC2
        commands = {
            "git commit -am x": "-am", "git commit --amend -m x": "--amend", "git commit -C HEAD": "-C",
            "git commit -m x --trailer 'a: b'": "--trailer", "git commit --fixup HEAD": "--fixup",
            "git commit --no-verify -m x": "--no-verify", "git commit -n -m x": "-n",
            "git -C sub commit -m x": "git -C sub", "git -c a.b=c commit -m x": "git -c a.b=c",
            "A=1 git commit -m x": "A=1 git commit", "git commit": "git commit", "git commit -q": "git commit",
            "git add -f src && git commit -m x": "-f", "git add --chmod=+x src && git commit -m x": "--chmod=+x",
            "git add src -A && git commit -m x": "-A", "git add -- src; git commit -m x": "src;",
            "git add -- src\ngit commit -m x": "", "git add -- src || git commit -m x": "||",
            "sed -i s/a/b/ f && git commit -m x": "sed -i s/a/b/", "git commit -m x && git log": "git log",
            "git commit -m x && git commit -m y": "git commit -m", "git commit -m x; rm f": "x;",
            "git commit -m x > f": ">", "git commit -m x | cat": "|", "git commit -m x &": "&",
            "git status && git commit -m x": "git status", "# a\ngit commit -m x": "#", "git commit -m x # a": "#",
            "git commit -mx": "-mx", "git commit --message=x": "--message=x", "git commit --message x": "--message",
            "git commit -F.claude/workflow/m.txt": "-F.claude", "git commit -m": "-m", "git commit -m x -m": "-m",
            "git commit -m x -F .claude/workflow/m.txt": "-F", "git commit -F .claude/workflow/m.txt -m x": "-m",
            "git commit -F .claude/workflow/m.txt -F .claude/workflow/m.txt": "-F", "git commit -m x src": "src",
            "cd nowhere && git commit -m x": "cd nowhere", "cd - && git commit -m x": "cd -",
            "cd && git commit -m x": "cd", "cd sub sub && git commit -m x": "cd sub sub",
            "cd sub && cd .. && git commit -m x": "cd ..", "git add src && cd sub && git commit -m x": "cd sub",
            "git commit\\\n-m x && git commit -m x": "commit", "&& git commit -m x": "", "git commit -m 'x": "'x",
            "git commit -m \"x": "\"x",
        }
        for _ in self.without_and_with_a_pass():
            for command, part in commands.items():
                self.not_in_form(command, part)
        for command in commands:
            self.goes_on(command, cwd=self.tmp)

    def test_a_heredoc_in_another_form_is_refused(self):  # AC2
        for _ in self.without_and_with_a_pass():
            for command in ("git commit -F - <<'EOF'\nx\nEOF\ngit log", "git commit -F - <<'EOF'\nx\n EOF",
                            "git commit -F - <<'EOF'\nx\n", "git commit -F - <<'EOF'", "git commit -F -",
                            "git commit -F - < x", "git commit -F - <<-'EOF'\nx\nEOF",
                            "git commit -F - <<\"EOF\"\nx\nEOF",
                            "git commit -F - <<'EOF' && git log\nx\nEOF", "git commit -F - <<<'EOF'\nx\nEOF",
                            "git commit -m x <<'EOF'\nx\nEOF", "git commit -F .claude/workflow/m.txt <<'EOF'\nx\nEOF",
                            "git commit -F - -- src 2<<'EOF'\nx\nEOF", "git commit -F - \\<<'EOF'\nx\nEOF",
                            "git commit -m \"$(cat <<'EOF'\nx\nEOF\n)\""):
                self.not_in_form(command)

    def test_a_word_that_the_shell_would_change_is_refused(self):  # AC4
        commands = ['git commit -m "$MSG"', 'git commit -m "$(cat f)"', "git commit -m `cat f`",
                    'git commit -m "`cat f`"',
                    "git commit -m $'x'", "git commit -m $MSG", 'git commit -m "x\\\ny"', "git commit -m x\\ y",
                    "git commit -F - <<EOF\nx\nEOF", "git commit -m x -- a\\\nb", "git commit -m x\rgit log"]
        commands += [f"git add -- {word} && git commit -m x" for word in
                     ("src/*", "~/a", "{a,b}", "a?", "[a]", "a#b", "a!b", "a^b", "=ls", "a~b", "a\\*", "$DIR",
                      '"$DIR"')]
        commands += ['cd "$DIR" && git commit -m x', "cd ~ && git commit -m x", "cd s* && git commit -m x"]
        for _ in self.without_and_with_a_pass():
            for command in commands:
                self.not_in_form(command)

    def test_a_literal_dollar_goes_on(self):  # AC4
        self.passes()
        self.git("add", "-A")
        for command in ("git commit -m 'costs $5'", 'git commit -m "costs \\$5"', "git commit -m '`x` $(y) $MSG *'",
                        'git commit -m "\\`x\\` \\\\ \\n"', "git add -- 'src/*' && git commit -m x"):
            self.goes_on(command)

    def test_an_escape_in_double_quotes_is_read_as_the_shell_does(self):  # AC4
        command = 'git add -- "a\\"b" "c\\$d" "e\\\\f" "g\\`h" "i\\nj" && git commit -m x'
        found = commit_gate.read_form(command, self.repo)
        for shell in filter(shutil.which, ("bash", "zsh")):
            typed = command.replace("git add --", "printf '%s\\0'").replace(" && git commit -m x", "")
            words = subprocess.run([shell, "-c", typed], stdout=subprocess.PIPE, check=True).stdout.decode()
            self.assertEqual([["--", *words.split("\0")[:-1]]], found.adds)

    def test_the_repo_stays_as_it_is(self):  # AC7
        self.write("src/new.txt", "n\n")
        self.write(DOC, "changed\n")
        self.passes()
        commands = ("git add -A && git commit -m x -- docs", "git add -A && git commit -m x -- src docs",
                    "git add -- src docs && git commit -m x", "git commit -m x -- docs",
                    "git add -- no && git commit -m x -- no")
        for split in (False, True):
            if split:
                self.git("config", "core.splitIndex", "true")
                self.git("update-index", "--split-index")
            before = self.snapshot()
            for command in commands:
                self.gate(command)
                after = self.snapshot()
                self.assertEqual([], [path for path in {**before, **after} if before.get(path) != after.get(path)
                                      or (path in before) != (path in after)], command)

    def snapshot(self):
        """{path: (content, time)}, without the time of an object or a shared index: git renews it at each use."""
        found = {}
        for folder, _, names in os.walk(self.repo):
            found[folder] = None
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    renewed = name.startswith("sharedindex.") or "/.git/objects/" in path
                    found[path] = (handle.read(), None if renewed else os.stat(path).st_mtime_ns)
        return found

    def test_a_repo_path_with_a_colon_and_a_quote(self):
        self.write(DOC, "changed\n")
        place = os.path.join(self.tmp, 'a:b"c\\d')
        os.rename(self.repo, place)
        self.goes_on(f"git add -- docs && git commit -m x -- {DOC}", cwd=place)

    def test_what_git_refuses_is_refused(self):
        self.passes()
        self.refused("git add -- nofile && git commit -m x -- src", "fatal: pathspec 'nofile' did not match")
        self.refused("git add -- ignored.txt src && git commit -m x -- nofile", "did not match")
        self.refused("git commit -m x -- nofile", "error: pathspec 'nofile' did not match")

    def test_git_has_one_deadline(self):
        with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(commit_gate, "GIT_DEADLINE", 0):
            with self.assertRaisesRegex(commit_gate.Refused, "timed out"):
                commit_gate.decide("git commit -m x", self.repo)


class SearchTests(GateCase):
    """Commits in a command of another form, and the folders that such a command names."""

    def test_commands_without_a_commit_go_on(self):  # AC12
        self.write("src/a.txt", "b\n")
        for command in ('git log --grep "git commit"', "git log | grep commit", "git rev-parse HEAD^{commit}",
                        "git status # git commit", "git status # it's\necho x", "git show", "git commit-graph write",
                        "git log --grep commit", 'echo "git commit"', "git log > commit", "git status; echo commit",
                        "git diff $X | grep commit-graph", "echo my.git commit $X", "git log 'it\necho commit",
                        "echo 'commit git", "git log $((1 << 2))\necho commit", "git log \\\n  --grep commit",
                        "git push origin \"$B\"\necho commit"):
            self.goes_on(command)

    def test_what_counts_as_a_commit(self):  # AC12
        commands = ("env git commit", "(git commit -m x)", "x=$(git commit -m y)", "echo `git commit -m y`",
                    'git -C "$(cd .. && pwd)" commit -m x', "git add my\\ file && git commit -m x",
                    'git \\\ncommit -m "$(cat f)"', "cat > f <<'EOF'\nit's\nEOF\ngit commit -m x",
                    "git --no-pager --git-dir x commit", "{ git commit; }", "git 'commit'", "/usr/bin/git commit -m x",
                    "if true; then git commit; fi", "# don't\ngit commit", "git status # don't\ngit commit",
                    "git status # a \\\ngit commit -m x", "git status \\\n# it's\ngit commit -m 'x'",
                    "git status 2>&1 && git commit", "git 2>/dev/null commit", "git >f commit", "git >! commit -m x",
                    "git log &>f& git commit", "git -c 'a.b=\n' commit -am x", "git\tcommit $X", "gi\\\nt com\\\nmit",
                    'git commit -m "a\\\nb"', "git commit -F - <<EOF\n$X\nEOF", "git commit>f", "git commit;git log",
                    'git log "$X"; \\git commit', "git log $X && git commit", "=git commit -m x",
                    "# a\\\ngit commit -m \"$X\"", "git>f commit -m \"$X\"")
        for run in (lambda: self.write("src/a.txt", "b\n"), self.passes):
            run()
            for command in commands:
                self.not_in_form(command)

    def test_the_folder_of_the_commit(self):  # AC14
        plain = os.path.join(self.tmp, "plain dir")
        os.makedirs(plain)
        self.git("init", "-q", cwd=plain)
        self.write("src/a.txt", "b\n")
        for run in (lambda: None, self.passes):
            run()
            self.goes_on(f"cd '{plain}' && git commit -m x")
            self.goes_on(f"cd '{plain}' && git add a && git commit -m x")
            self.goes_on("cd .. && git commit -m x")
            for command in (f"git -C '{plain}' commit -m x && git commit -m y", "cd /tmp && cd - && git commit -m x",
                            "git pull && cd /tmp; git commit -m x", f"git -C '{plain}' commit -m x"):
                self.not_in_form(command)
        os.symlink(os.path.join(self.repo, "sub"), os.path.join(self.tmp, "link"))
        os.rename(self.repo, os.path.join(self.tmp, "my repo"))
        self.git("init", "-q", cwd=self.tmp)
        os.symlink(os.path.join(self.tmp, "my repo"), self.repo)
        self.env["HOME"] = self.tmp
        for command in (f"git -C {self.repo} commit -m x", "git -C repo commit", "cd repo; git commit",
                        "cd -P repo; git commit", "cd -- repo; git commit", "pushd repo && git commit",
                        "git -C 'my repo' commit", 'git -C "my repo"/sub commit', "cd my\\ repo; git commit",
                        "git -C plain\\ dir -C ../repo commit", "cd ~/repo; git commit", "cd / && git -C ~/repo commit",
                        "git --git-dir repo/.git commit", "git --git-dir=repo/.git commit",
                        "GIT_DIR=repo/.git git commit", "git --work-tree=repo commit",
                        "GIT_WORK_TREE='my repo' git commit",
                        "cd link/..; git commit", "(cd plain\\ dir; cd ../repo; git commit)",
                        'x=$(cd "my repo" && git commit)',
                        "cd \\\nrepo; git commit"):
            self.not_in_form(command, cwd=self.tmp)
        os.makedirs(os.path.join(plain, "a/b"))
        for command in ("cd ..; cd ..; cd ..; git commit", "git -C .. -C ../.. commit"):
            self.goes_on(command, cwd=os.path.join(plain, "a/b"))
            self.not_in_form(command.replace("; git", "; cd 'my repo'; git").replace(" commit", " -C 'my repo' commit"),
                             cwd=os.path.join(plain, "a/b"))
        for command in ("git -C 'plain dir' commit", "cd nowhere; git commit", 'cd "$DIR"; git commit',
                        "git commit -am x"):
            self.goes_on(command, cwd=self.tmp)

    def test_outside_guardrails(self):  # AC13 of CW-4
        self.goes_on("git commit -m x", cwd=self.tmp)
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        self.git("init", "-q", cwd=plain)
        self.write(".claude/guardrails.json", "{}", root=plain)
        self.goes_on("git commit -m x", cwd=plain)
        os.remove(os.path.join(plain, ".claude/guardrails.json"))
        self.git("commit", "-q", "--allow-empty", "-m", "c", cwd=plain)
        self.write("a.txt", "a\n", root=plain)
        self.goes_on("sed -i x f && git commit -m x", cwd=plain)

    def test_an_error_refuses_only_a_commit(self):
        self.write(".claude/guardrails.json", "{")
        self.commit()
        self.write("src/a.txt", "b\n")
        self.refused(ALL, "invalid config")
        self.not_in_form("git commit -am x")
        self.goes_on("git status")
        self.assertEqual(0, self.gate(None, stdin="no json: git status")[0])
        self.assertEqual(2, self.gate(None, stdin="no json: git commit")[0])

    def test_a_long_command_is_read_in_time(self):
        start = time.monotonic()
        for command in ("git $X " * 50000, "git " * 100000 + "$X", "git log '" + "a 'b' \"c\" " * 50000,
                        "git log $X" + " " * 200000, "git log # " + "git " * 50000):
            self.assertFalse(commit_gate.may_commit(command))
        for command in ("cd 'x " * 50001, "cd " * 50000, "cd" + " " * 100000, "cd .. " * 50000, "cd " + "'a'" * 50000):
            self.assertIn(self.repo, commit_gate.named_folders(command, self.repo))
        self.assertLess(time.monotonic() - start, 20)


class WorkflowLineTests(GateCase):
    """A commit whose message names a chunk needs the pass of that chunk."""

    LINE = "Workflow: T-1 chunk 1"
    FIX = "Workflow: T-1 fix"
    OTHER_DOC = "docs/specs/cw/b.md"
    MESSAGE = ".claude/workflow/T-1-commit.txt"

    def setUp(self):
        super().setUp()
        self.write(DOC, "---\nticket: T-1\n---\n" + DOC_TEXT)
        self.write(self.OTHER_DOC, "---\nticket: T-2\n---\n" + DOC_TEXT)
        self.commit()
        self.write("src/a.txt", "b\n")

    def message(self, *lines):
        self.write(self.MESSAGE, "\n".join(("Title", "", *lines, "")))
        return f"git add -A && git commit -F {self.MESSAGE}"

    def ways(self, *lines):
        """The commands that give these lines at the end of the message."""
        text = "\n".join(("Title", "", *lines))
        return (f'git add -A && git commit -m "{text}"', f"git add -A && git commit -qm Title -m '{text}'",
                f"git add -A && git commit -m '{text}' -m End", self.message(*lines),
                f"git add -A && git commit -F - <<'EOF'\n{text}\nEOF",
                f"cd sub && git add -A && git commit -q -F ../{self.MESSAGE}")

    def says(self, line, ending):
        return f'Commit refused: the message says "{line}", but the last pass was {ending}.\n' \
               "Run chunk mode for what the message says, never --change."

    def test_goes_on_after_the_pass_of_the_chunk(self):  # AC10
        self.chunk(1)
        for command in self.ways(self.LINE):
            self.goes_on(command)
        self.goes_on(self.message(self.LINE + "  ", "Co-Authored-By: x <x@example.com>"))

    def test_refused_after_another_pass(self):  # AC10
        runs = ((self.passes, "in change mode"),
                (lambda: self.chunk("all"), "for all chunks of T-1"),
                (lambda: self.passes("--chunk", "1", "--doc", self.OTHER_DOC, "--attempt", "1"),
                 "for chunk 1 of T-2"))
        for run, ending in runs:
            run()
            for command in self.ways(self.LINE):
                self.refused(command, self.says(self.LINE, ending))
        self.chunk(1)
        for command in self.ways("Workflow: T-1 chunk 2"):
            self.refused(command, self.says("Workflow: T-1 chunk 2", "for chunk 1 of T-1"))

    def test_each_line_must_fit(self):  # AC10
        self.chunk(1)
        for lines in ((self.LINE, "Workflow: T-1 chunk 2"), ("Workflow: T-1 chunk 2", self.LINE)):
            for command in self.ways(*lines):
                self.refused(command, self.says("Workflow: T-1 chunk 2", "for chunk 1 of T-1"))
        self.refused(f"git add -A && git commit -m '{self.LINE}' -m '{self.FIX}'",
                     self.says(self.FIX, "for chunk 1 of T-1"))

    def test_a_pass_without_a_ticket(self):  # AC10
        self.git("checkout", "--", ".")
        self.write(DOC, DOC_TEXT)
        self.commit()
        self.write("src/a.txt", "b\n")
        self.chunk(1)
        self.refused(self.message(self.LINE), self.says(self.LINE, "for one without a ticket"))
        path = os.path.join(self.repo, ".git/phiwer-guardrails-pass.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        del record["ticket"], record["chunk"]  # as 5.9.0 wrote it
        self.write(".git/phiwer-guardrails-pass.json", json.dumps(record))
        self.refused(self.message(self.LINE), self.says(self.LINE, "for one without a ticket"))
        self.goes_on(ALL)

    def test_a_fix_needs_the_pass_of_all_chunks(self):  # AC10
        self.chunk("all")
        for command in self.ways(self.FIX):
            self.goes_on(command)
        self.chunk(1)
        for command in self.ways(self.FIX):
            self.refused(command, self.says(self.FIX, "for chunk 1 of T-1"))

    def test_a_message_that_cannot_be_read(self):  # AC10
        for run in (lambda: self.chunk(1), self.passes):
            run()
            for name in ("nowhere.txt", "sub", "/dev/stdin", "''"):
                self.not_in_form(f"git add -A && git commit -F {name}", "-F")

    def test_the_number_is_read_as_a_number(self):  # AC4
        self.chunk(1)
        self.goes_on(self.message("Workflow: T-1 chunk 01"))
        self.passes()
        self.refused(self.message("Workflow: T-1 chunk 01"), self.says("Workflow: T-1 chunk 01", "in change mode"))

    def test_other_commits_are_judged_as_before(self):  # AC5
        self.refused(self.message(self.LINE))  # no pass at all
        self.passes()
        for command in self.ways("Workflow: t-1 chunk 1", "Workflow: later", "the chunk 1"):
            self.goes_on(command)
        for command in self.ways(f"see {self.LINE}", f"{self.LINE} x", f"  {self.LINE}"):
            self.goes_on(command)  # only a whole line counts
        self.write("src/a.txt", "c\n")
        self.refused(self.message(self.LINE))  # an old pass
        self.write(DOC, "changed\n")
        self.refused(f"git commit -m '{self.LINE}' -- {DOC}")  # with a line, no file is free
        self.goes_on(f"git commit -m x -- {DOC}")

    def test_a_merge_with_a_line_goes_on(self):  # AC5
        self.git("checkout", "-q", "-b", "other")
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("sub/b.txt", "main\n")
        self.commit()
        self.git("merge", "-q", "--no-commit", "other")
        self.goes_on(f"git commit -m '{self.LINE}'")
        self.goes_on("git commit -F -")
        self.goes_on("git commit -C other")

    def test_a_tree_without_changes(self):  # AC16
        self.git("checkout", "--", ".")
        err = self.refused(f"git commit -m '{self.LINE}'",
                           f'the message says "{self.LINE}", but no changed file needs a pass')
        self.assertIn("git reset --soft HEAD~1", err)
        self.assertNotIn("freePaths", err)
        self.goes_on("git commit -m x")
        self.write(DOC, "changed\n")  # a free file needs the pass too
        self.refused(f"git commit -m '{self.LINE}'")
        self.goes_on("git commit -m x")


class LineWithFreeFilesTests(GateCase):
    """With a `Workflow:` line no file is free: the commit holds all that passed for that chunk."""

    LINE = "Workflow: T-1 chunk 2"
    MINE = f"git add -A && git commit -m '{LINE}'"
    NAMED = f"git commit -m '{LINE}' -- ROADMAP.md"

    def setUp(self):
        super().setUp()
        rows = "".join(f"| {number} | `ROADMAP.md`, `src/a.txt` | change |\n" for number in (1, 2))
        self.write(DOC, "---\nticket: T-1\n---\n## Chunks\n\n| Chunk | File | Change |\n|---|---|---|\n" + rows)
        self.commit()

    def test_a_chunk_of_only_free_files_needs_its_pass(self):  # AC7 of CW-33
        self.write("ROADMAP.md", "- [x] x\n")
        says = f'the message says "{self.LINE}", but the last pass was '
        for run, text in ((lambda: None, REFUSAL), (self.passes, says + "in change mode"),
                          (lambda: self.chunk(1), says + "for chunk 1 of T-1")):
            run()
            for command in (self.MINE, self.NAMED):
                self.assertNotIn("freePaths", self.refused(command, text))
            self.goes_on("git commit -m x -- ROADMAP.md")
        self.chunk(2)
        for command in (self.MINE, self.NAMED, "git commit -m x -- ROADMAP.md", ALL):
            self.goes_on(command)

    def test_a_free_file_that_changed_after_the_pass(self):  # AC8 of CW-33
        self.chunk(2)  # on a clean tree
        self.write("ROADMAP.md", "- [x] x\n")
        self.refused(self.MINE)
        self.refused(self.NAMED)
        for code in ("a\n", "b\n"):
            self.write("src/a.txt", code)
            self.write("ROADMAP.md", "- [x] x\n")
            self.chunk(2)
            self.goes_on(self.MINE)
            self.write("ROADMAP.md", "- [x] y\n")
            self.refused(self.MINE)
            self.goes_on(ALL)
            self.write("ROADMAP.md", "- [x] x\n")
            self.goes_on(self.MINE)
            self.write("docs/specs/new.md", "n\n")
            self.refused(self.MINE)
            os.remove(os.path.join(self.repo, "docs/specs/new.md"))

    def test_what_is_left_out(self):  # AC9 of CW-33
        self.write("src/a.txt", "b\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.chunk(2)
        self.goes_on(self.MINE)
        self.goes_on(self.NAMED + " src")
        text = "Commit refused: it would leave out changes that are part of what passed:\n  {}\nName them"
        for add, left in (("src", "ROADMAP.md"), ("ROADMAP.md", "src/a.txt")):
            self.refused(f"git add -- {add} && git commit -m '{self.LINE}'", text.format(left))
            self.refused(f"git commit -m '{self.LINE}' -- {add}", text.format(left))
        self.goes_on("git add -- src && git commit -m x")
        self.goes_on("git commit -m x -- src")

    def test_a_record_from_before_the_update(self):
        self.write("src/a.txt", "b\n")
        self.chunk(2)
        path = os.path.join(self.repo, ".git/phiwer-guardrails-pass.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record.pop("all", None)
        self.write(".git/phiwer-guardrails-pass.json", json.dumps(record))
        self.refused(self.MINE)
        self.goes_on(ALL)

    def test_an_unreadable_message_comes_before_the_pass(self):
        self.write("ROADMAP.md", "- [x] x\n")
        self.not_in_form("git add -A && git commit -F nowhere.txt", "-F nowhere.txt")
        self.not_in_form("git commit -F nowhere.txt -- ROADMAP.md", "-F nowhere.txt")


class GitOptionsTests(unittest.TestCase):
    """The form has only its own options, whatever the git on this machine knows."""

    OPTION = re.compile(r" {4}(?:-(?P<letter>\w)\b)?(?:, )?(?:--(?P<no>\[no-\])?(?P<name>[a-z][a-z-]*))?")

    def options(self):
        # --help-all also lists the options that -h hides, such as --allow-empty.
        text = subprocess.run(["git", "commit", "--help-all"], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT).stdout.decode()
        found = set()
        for line in text.splitlines():
            if not re.match(r" {4}-", line):
                continue
            match = self.OPTION.match(line)
            self.assertTrue(match and (match["letter"] or match["name"]), f"cannot read this line of git: {line}")
            if match["letter"]:
                found.add("-" + match["letter"])
            if match["name"]:
                found.add("--" + match["name"])
            if match["no"]:
                found.add("--no-" + match["name"])
        self.assertGreater(len(found), 50, text)
        return found

    def test_every_other_option_is_refused(self):  # AC3
        own = {"-q", "-m", "-F"}
        options = self.options()
        self.assertEqual(own, own & options)
        for option in sorted(options - own) + ["--a-later-one", "-9"]:
            for command in (f"git commit {option} -m x", f"git commit -m x {option}", f"git commit -m x {option} y",
                            f"git commit -m x {option}=y", f"git commit -q {option} y -m x -- p"):
                with self.subTest(command=command):
                    with self.assertRaisesRegex(commit_gate.NotInForm, "^" + re.escape(option)):
                        commit_gate.read_form(command, "/")
                    self.assertTrue(commit_gate.may_commit(command))


if __name__ == "__main__":
    unittest.main()
