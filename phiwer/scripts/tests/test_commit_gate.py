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
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GATE = os.path.join(SCRIPTS, "commit_gate.py")
GUARDRAILS = os.path.join(SCRIPTS, "run-guardrails.py")
sys.path.insert(0, SCRIPTS)
import commit_gate  # noqa: E402

DOC = "docs/specs/cw/a.md"
ARCH = "src/test/ArchitectureTest.java"
GROW = "tests/t.txt"
REFUSAL = "Commit refused: these files have not passed the guardrails as they are now."
OWN_COMMAND = "in a command of its own"
DOC_TEXT = f"""# Spec

## Chunks

| Chunk | File | Change |
|-------|------|--------|
| 1 | `src/a.txt` | change |
| 2 | `{ARCH}` | change |
| 2 | `{GROW}` | May change existing tests |
"""

# The options of `git commit` that somebody has compared with the gate. Before you add one, check what it does
# to the gate's answers: does it take a value (VALUE_OPTIONS, and the letters in read_options), does it commit
# more than the paths after `--` (STAGED_TOO), and can the message, or a line of it, come from it (message_lines)?
REVIEWED_OPTIONS = set("""
    --include --interactive --patch --all --only --pathspec-from-file --pathspec-file-nul --amend
    --file --message --reedit-message --reuse-message --fixup --squash --trailer --template --edit --cleanup
    --author --date --reset-author --signoff --gpg-sign --status --allow-empty --allow-empty-message
    --quiet --verbose --unified --inter-hunk-context --verify --post-rewrite --untracked-files
    --dry-run --short --branch --ahead-behind --porcelain --long --null
""".split())


class GateCase(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="gate-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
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
        self.set_config(protectedPaths=[ARCH], growOnlyPaths=["tests/**"])
        self.set_project({"roadmapFile": "ROADMAP.md"})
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
        self.assertIn('git commit -m "<message>" -- <paths>', err)

    def test_goes_on_after_a_pass(self):  # AC2
        self.write("src/a.txt", "b\n")
        for run in (lambda: self.chunk(1), self.passes):
            run()
            self.goes_on("git commit -am x")
            self.git("add", "-A")
            self.goes_on("git commit -m x")
            self.git("reset", "-q")

    def test_a_later_change_makes_the_pass_invalid(self):  # AC2
        self.write("src/a.txt", "b\n")
        self.passes()
        self.write("src/a.txt", "c\n")
        self.refused("git commit -am x")
        self.write("src/a.txt", "b\n")
        self.goes_on("git commit -am x")
        self.write("src/new.txt", "n\n")
        self.refused("git commit -am x")
        os.remove(os.path.join(self.repo, "src/new.txt"))
        os.chmod(os.path.join(self.repo, "src/a.txt"), 0o755)
        self.refused("git commit -am x")
        os.chmod(os.path.join(self.repo, "src/a.txt"), 0o644)
        self.git("commit", "-q", "--allow-empty", "-m", "other")
        self.refused("git commit -am x")

    def test_a_broken_record_is_no_pass(self):
        self.write("src/a.txt", "b\n")
        for text in ("{", "[]", '{"version": 1}'):
            self.write(".git/phiwer-guardrails-pass.json", text)
            self.refused("git commit -am x")

    def test_only_free_files_need_no_pass(self):  # AC3
        self.goes_on("git commit --amend --no-edit")
        self.write(DOC, "changed\n")
        self.write("docs/specs/token-ledger/x.md", "new\n")
        self.write("ROADMAP.md", "- [x] x\n")
        self.goes_on("git add -A && git commit -m x")

    def test_a_merge_goes_on(self):  # AC5
        self.git("checkout", "-q", "-b", "other")
        self.write("src/a.txt", "other\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("src/a.txt", "main\n")
        self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "other")
        self.goes_on("git commit -am x")
        self.write("src/a.txt", "both\n")
        self.goes_on("git add -A && git commit --no-edit")

    def test_asks_for_a_protected_file(self):  # AC6
        self.write(ARCH, "one\n")
        self.chunk(2)
        self.asks("git commit -am x", ARCH)
        self.passes("--allow", ARCH)
        self.asks("git commit -am x", ARCH)

    def test_asks_for_a_rewritten_test(self):  # AC6
        self.write(GROW, "one\nchanged\n")
        self.chunk(2)
        self.asks("git commit -am x", GROW)
        self.passes("--allow", GROW)
        self.asks("git commit -am x", GROW)
        self.write(GROW, "one\ntwo\nthree\n")
        self.passes()
        self.goes_on("git commit -am x")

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
        self.goes_on("git commit -am x")
        self.git("commit", "-q", "--allow-empty", "-m", "3", cwd=module)
        self.refused("git commit -am x")

    def test_the_config_is_for_the_user(self):
        self.set_config(protectedPaths=[])
        self.refused("git commit -am x", "only the user can commit")

    def test_each_worktree_has_its_own_pass(self):
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", tree)
        self.write("src/a.txt", "b\n")
        self.write("src/a.txt", "b\n", root=tree)
        self.passes()
        self.goes_on("git commit -am x")
        self.refused("git commit -am x", cwd=tree)


class NamedPathTests(GateCase):

    def setUp(self):
        super().setUp()
        self.write("src/a.txt", "b\n")

    def test_free_paths_go_on(self):  # AC4
        for command in (f"git commit -m x -- {DOC} ROADMAP.md", f"git commit -qm x -- {DOC}",
                        "git commit --message x --author 'A <a@b>' -- docs/specs",
                        f"git commit -U 3 --inter-hunk-context 3 -m x -- {DOC}",
                        "cd docs/specs && git commit -m x -- cw/a.md",
                        "git -C docs commit -m x -- specs/cw ../ROADMAP.md",
                        f"sed -i s/a/b/ {DOC} && git commit -m x -- {DOC}",
                        "echo x > docs/specs/new.md && git add docs/specs/new.md && "
                        "git commit -m x -- docs/specs/new.md",
                        f"git commit -m x -- {DOC} && git commit -m y -- ROADMAP.md"):
            self.goes_on(command)

    def test_other_paths_do_not(self):  # AC4
        for command in (f"git commit -m x -- {DOC} src/a.txt", f"git commit -m x src/a.txt -- {DOC}",
                        f"git commit -m x --include -- {DOC}", f"git commit -im x -- {DOC}",
                        f"git commit -i -m x -- {DOC}", f"git commit --inc -m x -- {DOC}",
                        f"git commit -m x {DOC}", "git commit -m x --", "git commit -m x",
                        "git commit -m x -- docs", "git commit -m x -- .",
                        "git commit -m x -- docs/specs/../../src/a.txt",
                        "git commit -m x -- 'docs/specs/*'", 'git commit -m x -- "docs/specs/$X"',
                        "git commit -m x -- docs/specs/`git log`", "git commit -m x -- docs/specs/{a,../../src/a.txt}",
                        "cd docs/specs && git commit -m x -- :/src", "cd docs/specs && git commit -m x -- ~/a"):
            self.refused(command)

    def test_a_heredoc_message(self):  # AC16
        for line in ("it's done", 'the "new" one', 'one " only', "git commit", "a ) b ( c", "EOF not yet"):
            for quoted in ("'EOF'", "EOF", '"EOF"'):
                message = f"git commit -m \"$(cat <<{quoted}\nTitle\n\n{line}\nEOF\n)\""
                self.goes_on(f"{message} -- {DOC}")
                self.refused(message)
        self.goes_on(f"git commit -m \"$(cat <<'EOF'\nit's\nEOF)\" -- {DOC}")
        self.goes_on(f"git commit -F - -- {DOC} <<-EOF\n\tit's\n\tEOF\n")

    def test_a_protected_file_is_never_free(self):  # AC17
        self.git("checkout", "--", "src/a.txt")
        self.set_project({"specDir": "docs", "roadmapFile": "ROADMAP.md"})
        self.set_config(protectedPaths=["docs/adr/**"])
        self.write("docs/adr/1.md", "a\n")
        self.commit()
        self.goes_on("git add docs && git commit -m x -- docs")
        for paths in ("docs", "docs/adr", "docs/adr/1.md"):
            self.refused(f"sed -i s/a/b/ docs/adr/1.md && git commit -m x -- {paths}", OWN_COMMAND)
        self.write("docs/adr/1.md", "b\n")
        for command in ("git commit -am x", "git commit -m x -- docs", "git commit -m x -- docs/adr/1.md"):
            self.refused(command)
        self.goes_on(f"git commit -m x -- {DOC}")
        self.passes("--allow", "docs/adr/1.md")
        self.asks("git commit -m x -- docs", "docs/adr/1.md")

    def test_a_folder_that_is_not_there_yet_can_hold_a_protected_file(self):
        self.set_config(protectedPaths=["docs/specs/adr/*.md"])
        self.commit()
        self.refused("mkdir docs/specs/adr && cp x.md docs/specs/adr && git add docs/specs/adr && "
                     "git commit -m x -- docs/specs/adr", OWN_COMMAND)

    def test_a_deleted_spec_folder(self):
        shutil.rmtree(os.path.join(self.repo, "docs/specs/cw"))
        self.goes_on("git commit -m x -- docs/specs/cw")
        self.goes_on(f"git commit -m x -- {DOC}")


class CommandTests(GateCase):

    def test_what_counts_as_a_commit(self):  # AC7
        self.write("src/a.txt", "b\n")
        for command in ("git commit -m x", "git add -A && git commit -m x", "git add -A\ngit commit -m x",
                        "git -C sub commit", "git -c a.b=c commit", "A=1 git commit", "env git commit",
                        "(git commit)", "git --no-pager --git-dir x commit", "{ git commit; }",
                        "git \\\n commit", "(git status) && git commit",
                        "# don't\ngit commit", "git commit -m \"a\nb\"", "git 'commit'"):
            self.refused(command)
        for command in ("x=$(git commit -m y)", "echo `git commit -m y`"):
            self.refused(command, "Commit refused")
        for command in ("git log --grep commit", "git show", 'echo "git commit"', "git commit-graph write",
                        "git status # git commit", "cat <<EOF | git apply\ngit commit\nEOF",
                        "git log $((1 << 2))\necho x"):
            self.goes_on(command)

    def test_a_change_before_the_commit(self):  # AC8
        commands = ("sed -i s/a/b/ f && git commit -a", "git stash pop && git commit -a",
                    "git add -f ignored.txt && git commit -m x", "git add -Af && git commit -m x",
                    "git add --force ignored.txt && git commit -m x", "git commit -m x && git commit -m y",
                    "git show HEAD:a > src/a.txt && git commit -a", "git log >> f; git commit -a",
                    "git status &> f && git commit -a", "git diff --output=f && git commit -a",
                    "git add --chmod=+x src/a.txt && git commit -m x", "git add --ch +x src/a.txt && git commit -m x")
        for command in commands:
            self.refused(command, OWN_COMMAND)
        self.write("src/a.txt", "b\n")
        self.passes()
        for command in commands:
            self.refused(command, OWN_COMMAND)
        for command in ("git commit -m x && git log -1", "git status 2>&1 && git commit -m x",
                        "git status >/dev/null 2>/dev/null; A=1 git diff && git commit -m x",
                        "cd sub && git add -A -- -f && git commit -m x", "git commit -m x; rm f > g"):
            self.goes_on(command)

    def test_a_command_that_cannot_be_split(self):  # AC9
        broken = "sed -i x f; git commit -m 'it"
        self.goes_on(broken)
        self.write("src/a.txt", "b\n")
        err = self.refused(broken)
        self.assertIn("-F <file>", err)
        self.refused(f"git commit -m \"x -- {DOC}")
        self.goes_on("git log 'it\necho commit")
        self.goes_on("echo 'commit git")
        self.passes()
        self.goes_on(broken)

    def test_a_folder_with_a_variable(self):  # AC10
        commands = ('git -C "$DIR" commit', "cd $DIR && git commit", "cd `pwd` && git commit",
                    'cd "$(git rev-parse --show-toplevel)" && git commit', "cd no* && git commit")
        for command in commands:
            self.refused(command, "path in full")
            self.goes_on(command, cwd=self.tmp)
        self.goes_on('cd "$DIR" && cd / && git commit')

    def test_the_folder_of_the_commit(self):
        self.write("src/a.txt", "b\n")
        self.refused("cd repo && git commit", cwd=self.tmp)
        self.refused(f"cd / && git -C {self.repo} -C sub commit", cwd=self.tmp)
        self.refused("cd .. && cd - && git commit")
        self.env["HOME"] = self.tmp
        self.refused("cd ~/repo && git commit", cwd="/")
        self.goes_on("cd .. && git commit")
        self.goes_on("cd nowhere && git commit")
        self.refused("pushd repo && git commit", OWN_COMMAND, cwd=self.tmp)
        self.goes_on("pushd / && git commit")
        self.refused("pushd / && popd && git commit", "path in full")
        self.refused("pushd && git commit", "path in full")
        # A folder change in a subshell ends with it.
        self.refused("(cd .. && git status) && git commit")
        self.refused("git add $(cd .. && git status); git commit")

    def test_outside_guardrails(self):  # AC13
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
        self.refused("git commit -am x", "invalid config")
        self.refused("git -c 'a.b=\n' commit -am x", "invalid config")
        self.goes_on("git status")
        self.assertEqual(0, self.gate(None, stdin="no json: git status")[0])
        self.assertEqual(2, self.gate(None, stdin="no json: git commit")[0])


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
        return f"git commit -a -F {self.MESSAGE}"

    def ways(self, *lines):
        """The commands that give these lines at the end of the message."""
        text = "\n".join(("Title", "", *lines))
        return (f'git commit -a -m "{text}"', f"git commit -am Title -m '{text}'",
                f'git commit -a --message="{text}"', f"git commit -a --mess '{text}'",
                f"git commit -a -m \"$(cat <<'EOF'\n{text}\nEOF\n)\"", self.message(*lines),
                f"git commit -aF{self.MESSAGE}", f"git commit -a --file={self.MESSAGE}",
                f"cd sub && git commit -a -F ../{self.MESSAGE}", f"git -C sub commit -a --file ../{self.MESSAGE}")

    def says(self, line, ending):
        return f'Commit refused: the message says "{line}", but the last pass was {ending}.\n' \
               "Run chunk mode for what the message says, never --change."

    def test_goes_on_after_the_pass_of_the_chunk(self):  # AC1
        self.chunk(1)
        for command in self.ways(self.LINE):
            self.goes_on(command)
        self.goes_on(self.message(self.LINE + "  ", "Co-Authored-By: x <x@example.com>"))

    def test_refused_after_another_pass(self):  # AC2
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

    def test_each_line_must_fit(self):  # AC2
        self.chunk(1)
        for lines in ((self.LINE, "Workflow: T-1 chunk 2"), ("Workflow: T-1 chunk 2", self.LINE)):
            for command in self.ways(*lines):
                self.refused(command, self.says("Workflow: T-1 chunk 2", "for chunk 1 of T-1"))
        self.refused(f"{self.message(self.LINE)} -m '{self.FIX}'", self.says(self.FIX, "for chunk 1 of T-1"))

    def test_a_pass_without_a_ticket(self):  # AC2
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
        self.goes_on("git commit -am x")

    def test_a_fix_needs_the_pass_of_all_chunks(self):  # AC3
        self.chunk("all")
        for command in self.ways(self.FIX):
            self.goes_on(command)
        self.chunk(1)
        for command in self.ways(self.FIX):
            self.refused(command, self.says(self.FIX, "for chunk 1 of T-1"))

    def test_a_message_that_cannot_be_read(self):  # AC4
        self.message(self.LINE)
        commands = (f"git commit -a -F - <<'EOF'\nTitle\n\n{self.LINE}\nEOF", "git commit -a -F - < x",
                    "git commit -a -F nowhere.txt", "git commit -a --file=/dev/stdin < x", "git commit -a -F sub",
                    'git commit -a -F "$FILE"', f'git commit -am x --trailer "{self.LINE}"',
                    "git commit -am x --trailer 'Workflow=T-1 chunk 1'",
                    "git commit -am x --trailer=Workflow:T-1\\ fix",
                    f"git commit -am $'Title\\n\\n{self.LINE}'", f"git commit -am $'{self.LINE}'",
                    f"git commit -am 'see {self.LINE}'", f'git commit -am "x {self.FIX}')
        for run in (lambda: self.chunk(1), self.passes):
            run()
            for command in commands:
                self.refused(command, "-F <file>")
        self.goes_on("git commit -am x --trailer 'Reviewed-by: x'")

    def test_a_message_that_the_shell_builds(self):  # AC4
        self.message(self.LINE)
        commands = (f'git commit -a -m "$(cat {self.MESSAGE})"', 'git commit -am "$(git log -1 --format=%B)"',
                    'git commit -am "$MSG"', "git commit -am $MSG", 'git commit -a --message="${MSG}"',
                    "git commit -a --mess=$MSG", 'git commit -am"$1"', "git commit -am `git log -1 --format=%B`",
                    f'git commit -am "x `cat {self.MESSAGE}`"', f"git commit -am $(cat {self.MESSAGE})",
                    'git commit -am "Workflow: T-1 chunk $N"', 'git commit -am "Workflow: T-1 chunk $((0 + 1))"',
                    'git commit -am Title -m "$MSG"', 'git commit -am "$MSG" -m Title', "git commit -am '$5'\"$MSG\"",
                    'git commit -a --date $(date -I) -m "$MSG"',
                    'git commit -am "$(cat <<EOF\nTitle\n\n$MSG\nEOF\n)"',
                    'git commit -am "$(cat <<EOF\nTitle\n\n`cat x`\nEOF\n)"',
                    'git commit -am "$(cat <<EOF\nTitle \\\\$MSG\nEOF\n)"',
                    "git commit -am \"$(cat <<'EOF'\nTitle\nEOF\n) $MSG\"",
                    "git commit -am \"$(cat <<'EOF' | sed s/x/y/\nTitle\nEOF\n)\"",
                    "git commit -am \"$(cat x - <<'EOF'\nTitle\nEOF\n)\"",
                    "git commit -am \"$(cat <<'EOF' < x\nTitle\nEOF\n)\"",
                    "git commit -am \"$(cat <<'EOF'\nTitle\nEOF\ncat x)\"")
        self.assertIn("--change", self.refused(commands[0]))  # no pass: the refusal of before
        for run in (lambda: self.chunk(1), self.passes):
            run()
            for command in commands:
                self.refused(command, "-F <file>")
        self.goes_on(f'git commit -m "$MSG" -- {DOC}')
        self.git("checkout", "--", ".")  # nothing needs a pass
        self.refused('git commit --allow-empty -m "$MSG"', "-F <file>")

    def test_a_literal_dollar_or_backtick_goes_on(self):  # AC4
        self.passes()
        for command in ("git commit -am 'costs $5, `x` and $(y)'", 'git commit -am "costs \\$5 and \\`x\\`"',
                        "git commit -am \\$MSG", 'git commit -am "5 $ or 5$"',
                        "git commit -am \"$(cat <<'EOF'\nTitle\n\n$MSG `x` $(y)\nEOF\n)\"",
                        "git commit -am \"$(cat <<-'EOF'\n\tTitle $MSG\n\tEOF\n)\"",
                        'git commit -am "$(cat <<\\EOF\nTitle $MSG\nEOF\n)"',
                        'git commit -am "$(cat <<EOF\nTitle \\$MSG \\`x\\` 5 $\nEOF\n)"',
                        'git commit -am x --author "$WHO"', "git commit -a --date $(date -I) -m x",
                        "git commit -am x && echo $MSG"):
            self.goes_on(command)

    def test_a_message_of_another_commit(self):  # AC4
        commands = ("git commit -a -C HEAD", "git commit -aCHEAD", "git commit -a -c HEAD", "git commit -a -C ORIG_HEAD",
                    "git commit -a --reuse-message=HEAD", "git commit -a --reuse HEAD",
                    "git commit -a --reedit-message HEAD", "git commit -a --reed=HEAD",
                    "git commit -a --amend -C HEAD~1", "git commit -a --amend --reedit-message=HEAD~1",
                    "git commit -a --amend -C HEAD -C HEAD~1",
                    "git commit -a --fixup=amend:HEAD", "git commit -a --fixup reword:HEAD", "git commit --fix=reword:HEAD")
        self.assertIn("--change", self.refused(commands[0]))  # no pass: the refusal of before
        for run in (lambda: self.chunk(1), self.passes):
            run()
            for command in commands:
                self.refused(command, "-F <file>")
        self.goes_on("git commit -a --amend -C HEAD")
        self.goes_on("git commit -a --amend --reset-author --no-edit")
        self.goes_on("git commit -a --fixup=HEAD")
        self.goes_on(f"git commit -C HEAD~1 -- {DOC}")
        self.git("checkout", "--", ".")  # nothing needs a pass
        self.refused("git commit --allow-empty -C HEAD", "-F <file>")
        self.refused("git commit --amend -C HEAD~1", "-F <file>")
        self.goes_on("git commit --amend -C HEAD")

    def test_the_number_is_read_as_a_number(self):  # AC4
        self.chunk(1)
        self.goes_on(self.message("Workflow: T-1 chunk 01"))
        self.passes()
        self.refused(self.message("Workflow: T-1 chunk 01"), self.says("Workflow: T-1 chunk 01", "in change mode"))

    def test_a_command_that_cannot_be_split_has_only_typed_lines(self):
        self.passes()
        self.refused(f"git commit -am 'x\n{self.LINE}\n", self.says(self.LINE, "in change mode"))
        self.goes_on("git commit -aF nowhere 'x")

    def test_other_commits_are_judged_as_before(self):  # AC5
        self.refused(self.message(self.LINE))  # no pass at all
        self.passes()
        for command in self.ways("Workflow: t-1 chunk 1", "Workflow: later", "the chunk 1"):
            self.goes_on(command)
        self.goes_on(self.message(f"see {self.LINE}"))
        self.write("src/a.txt", "c\n")
        self.refused(self.message(self.LINE))  # an old pass
        self.goes_on(f"git commit -m '{self.LINE}' -- {DOC}")
        self.goes_on(f"git commit -F - -- {DOC} < x")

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
        for paths in ((), (DOC,)):  # clean, and with a free file changed
            self.git("checkout", "--", ".")
            for path in paths:
                self.write(path, "changed\n")
            for option in ("--amend", "--allow-empty"):
                err = self.refused(f"git commit {option} -m '{self.LINE}'",
                                   f'the message says "{self.LINE}", but no changed file needs a pass')
                self.assertIn("git reset --soft HEAD~1", err)
                self.refused(f"git commit {option} -F -", "-F <file>")
                self.goes_on(f"git commit {option} -m x")

    def test_amend_keeps_the_lines_of_the_commit(self):  # AC17
        self.git("commit", "-qam", f"Title\n\n{self.LINE}")
        amend = ("git commit -a --amend --no-edit", "git commit --am -a", "git commit --amend -aC HEAD",
                 "git commit -a --amend --reedit-message=HEAD")
        for command in amend:
            self.goes_on(command)
        self.write("src/a.txt", "c\n")
        self.passes()
        for command in amend:
            self.refused(command, self.says(self.LINE, "in change mode"))
        self.goes_on("git commit -a --amend -m x")
        self.goes_on("git commit -am x")
        self.chunk(1)
        self.goes_on(amend[0])
        self.git("commit", "-qam", "no line")
        self.write("src/a.txt", "d\n")
        self.passes()
        self.goes_on(amend[0])


class FindCommitsTests(unittest.TestCase):

    def test_folder_and_arguments(self):
        found = commit_gate.find_commits("cd a && git -C b commit -m 'x y' -- c 2>&1 | tail", "/r")
        self.assertEqual([("/r/a/b", ["-m", "x y", "--", "c"], True)],
                         [(c.folder, c.args, c.harmless) for c in found])


class GitOptionsTests(unittest.TestCase):
    """The gate knows each option of `git commit`, as the git on this machine lists them."""

    LINE = re.compile(r" {4}(?:-(?P<letter>\w)\b)?(?:, )?(?:--(?P<no>\[no-\])?(?P<name>[a-z][a-z-]*))?"
                      r"(?P<value>\[| [<\[]|)")

    def options(self):
        """[(an option as it is typed, its long name without `no-`, "none", "optional" or "required")]."""
        # --help-all also lists the options that -h hides, such as --allow-empty.
        text = subprocess.run(["git", "commit", "--help-all"], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT).stdout.decode()
        found = []
        for line in text.splitlines():
            if not re.match(r" {4}-", line):
                continue
            match = self.LINE.match(line)
            self.assertTrue(match and (match["letter"] or match["name"]), f"cannot read this line of git: {line}")
            value = {"[": "optional", "": "none"}.get(match["value"], "required")
            name = match["name"] or ""
            long_name = "--" + name.removeprefix("no-") if name else "-" + match["letter"]
            if match["letter"]:
                found.append(("-" + match["letter"], long_name, value))
            if name:
                found.append(("--" + name, long_name, value))
            if match["no"]:
                found.append(("--no-" + name, long_name, "none"))
        self.assertGreater(len(found), 50, text)
        return found

    def test_each_option_is_reviewed(self):
        new = sorted({name for _, name, _ in self.options()} - REVIEWED_OPTIONS)
        self.assertEqual([], new, "git commit has options that the gate was never compared with: "
                                  "see the comment at REVIEWED_OPTIONS")

    def test_the_gate_reads_each_value_as_git_does(self):
        for option, _, value in self.options():
            with self.subTest(option=option, value=value):
                own = [(option, "7")] if value == "required" else [(option, None), ("", "7")]
                self.assertEqual((own, ["p"]), commit_gate.read_options([option, "7", "--", "p"]))
                if value != "none":
                    attached = option + ("=7" if option.startswith("--") else "7")
                    options, paths = commit_gate.read_options([attached, "--", "p"])
                    self.assertEqual((1, ["p"]), (len(options), paths))


if __name__ == "__main__":
    unittest.main()
