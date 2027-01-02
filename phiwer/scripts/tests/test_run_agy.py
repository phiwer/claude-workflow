"""Tests for run-agy.py with a stand-in for agy, which records how it was called."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "run-agy.py"))
FAKE = """#!{python}
import json, os, sys
call = {{"args": sys.argv[1:], "cwd": os.getcwd(), "files": {{}}}}
for folder, dirs, files in os.walk("."):
    for name in files:
        path = os.path.join(folder, name)[2:]
        if not path.startswith(".git"):
            call["files"][path] = open(path, encoding="utf-8").read()
json.dump(call, open(os.environ["FAKE_LOG"], "w"))
if os.environ.get("FAKE_WRITE"):
    open("a.txt", "w").write("changed")
answer = {{"status": os.environ.get("FAKE_STATUS", "SUCCESS"), "response": os.environ["FAKE_RESPONSE"],
          "usage": {{"total_tokens": 42}}}}
print(os.environ.get("FAKE_RAW") or json.dumps(answer))
"""


@unittest.skipIf(os.name == "nt", "the stand-in is a script with a shebang")
class RunAgyTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agy-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        self.bin = os.path.join(self.tmp, "bin")
        self.log = os.path.join(self.tmp, "call.json")
        os.makedirs(self.repo)
        os.makedirs(self.bin)
        fake = os.path.join(self.bin, "agy")
        with open(fake, "w", encoding="utf-8") as handle:
            handle.write(FAKE.format(python=sys.executable))
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log,
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e.com")
        self.git("init", "-q")
        self.write(".gitignore", ".claude/workflow/\n")
        self.write("a.txt", "one\n")
        self.commit()
        self.write("a.txt", "two\n")
        self.commit()
        self.write("doc.md", "uncommitted spec\n")

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE).stdout.decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "c")

    def write(self, name, text):
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as handle:
            handle.write(text)

    def run_role(self, role, response, *extra, **env):
        args = [sys.executable, SCRIPT, "--role", role, "--report", ".claude/workflow/r.md"] + list(extra)
        result = subprocess.run(args, cwd=self.repo, env=dict(self.env, FAKE_RESPONSE=response, **env),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        path = os.path.join(self.repo, ".claude/workflow/r.md")
        report = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                report = handle.read()
        self.assertEqual(self.git("worktree", "list").count("\n"), 0, "the worktree is still there")
        self.assertEqual(self.git("status", "--porcelain"), "?? doc.md")
        return result.returncode, result.stdout.decode(), result.stderr.decode(), report

    def call(self):
        with open(self.log, encoding="utf-8") as handle:
            return json.load(handle)

    def test_review(self):
        code, out, err, report = self.run_role("code-reviewer", "Fine.\n**Verdict:** CLEAN", "--doc", "doc.md",
                                               "--range", "HEAD~1..HEAD", "--model", "m1")
        self.assertEqual(code, 0, err)
        self.assertIn("agy code-reviewer: CLEAN", out)
        self.assertIn("tokens: 42", out)
        self.assertIn("Fine.", report)
        call = self.call()
        self.assertNotEqual(os.path.realpath(call["cwd"]), os.path.realpath(self.repo))
        self.assertIn("+two", call["files"][".agy-input/change.diff"])
        self.assertEqual(call["files"]["doc.md"], "uncommitted spec\n")
        self.assertIn("Doc: doc.md", call["files"][".agy-input/brief.md"])
        self.assertTrue(call["files"][".agy-input/role.md"].startswith("You review"))
        settings = json.loads(call["args"][call["args"].index("--settings") + 1])
        self.assertEqual(settings["permissions"]["deny"], ["write_file(*)", "command(*)"])
        self.assertEqual(call["args"][call["args"].index("--model") + 1], "m1")
        self.assertNotIn("--dangerously-skip-permissions", call["args"])

    def test_other_roles(self):
        for role, answer, extra in (("goldfish", "Verdict: GAPS", ["--doc", "doc.md"]),
                                    ("critic", "0 blockers, 1 major, 2 minor", ["--doc", "doc.md"]),
                                    ("critic", "Findings: 0 Blocker, 1 Major, 2 Minor, 0 Nit", ["--doc", "doc.md"]),
                                    ("researcher", "**Answer:** in a.txt", ["--brief", "Question: where?"])):
            code, _, err, _ = self.run_role(role, answer, *extra)
            self.assertEqual(code, 0, role + err)

    def test_the_brief_of_a_second_round(self):
        code, _, err, _ = self.run_role("goldfish", "Verdict: READY", "--doc", "doc.md", "--brief", "Changed: AC4")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.call()["files"][".agy-input/brief.md"].splitlines(), ["Doc: doc.md", "Changed: AC4"])

    def test_no_usable_report(self):
        for text, env in (("no verdict", {"FAKE_RESPONSE": "I was not allowed to do that."}),
                          ("status ERROR", {"FAKE_STATUS": "ERROR"}),
                          ("no JSON", {"FAKE_RAW": "please sign in"}),
                          ("changed files", {"FAKE_WRITE": "1"})):
            env = dict({"FAKE_RESPONSE": "Verdict: READY"}, **env)
            response = env.pop("FAKE_RESPONSE")
            code, _, err, report = self.run_role("goldfish", response, "--doc", "doc.md", **env)
            self.assertEqual((code, report), (2, None))
            self.assertIn(text, err)

    def test_not_installed(self):
        git = os.path.dirname(shutil.which("git"))
        if os.path.exists(os.path.join(git, "agy")):
            self.skipTest("agy is installed beside git")
        code, _, err, _ = self.run_role("goldfish", "", "--doc", "doc.md", PATH=git)
        self.assertEqual(code, 2)
        self.assertIn("agy is not installed", err)


if __name__ == "__main__":
    unittest.main()
