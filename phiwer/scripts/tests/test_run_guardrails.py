"""Tests for run-guardrails.py.

Run with: python3 -m unittest discover -s phiwer/scripts/tests

End-to-end cases run the script as a subprocess in a temporary git repository. The glob matcher
and the table parser are tested directly; the script's file name has a hyphen, so it is loaded
with importlib instead of imported by name.
"""
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "run-guardrails.py"))
_spec = importlib.util.spec_from_file_location("run_guardrails", SCRIPT)
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)

HAS_BASH = shutil.which("bash") is not None
DOC = "docs/spec.md"
REPORT = ".claude/workflow/report.json"

DEFAULT_ROWS = [
    (1, "`src/a.py`"),
    (1, "`src/b.py`"),
    (2, "`src/c.py`"),
    (3, "`src/d.py`"),
]


def doc_text(rows, extra=""):
    lines = ["---", "status: approved", "---", "", "# Spec", "", "## Plan", "Text.", "",
             "## Implementation", "Intro.", "", "| Chunk | File | Change | Why |",
             "|-------|------|--------|-----|"]
    lines += [f"| {chunk} | {cell} | change | why |" for chunk, cell in rows]
    lines += ["", "### Chunk progress", "- [ ] Chunk 1", extra]
    return "\n".join(lines) + "\n"


def read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return ""


def config(checks=None, **extra):
    data = {"version": 1, "checks": checks if checks is not None else
            [{"id": "ok", "run": "true"}]}
    data.update(extra)
    return data


class RepoCase(unittest.TestCase):
    """A temporary git repo with a committed doc, config and a few source files."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="guardrails-test-")
        self.repo = os.path.join(self.tmp, "repo")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.repo)
        os.makedirs(self.outside)
        self.env = dict(os.environ)
        self.env.pop("CLAUDE_CODE_GIT_BASH_PATH", None)
        self.env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
        self.git("init", "-q")
        self.write(".gitignore", ".claude/workflow/\nignored/\n")
        for name in ("a", "b", "c", "d"):
            self.write(f"src/{name}.py", f"{name} = 1\n")
        self.write(DOC, doc_text(DEFAULT_ROWS))
        self.write(".claude/guardrails.json", json.dumps(config()))
        self.commit()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def remove(self, path):
        os.remove(os.path.join(self.repo, path))

    def set_config(self, data, commit=True):
        self.write(".claude/guardrails.json", json.dumps(data))
        if commit:
            self.commit()

    def set_rows(self, rows, commit=True):
        self.write(DOC, doc_text(rows))
        if commit:
            self.commit()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.head()

    def head(self):
        return self.git("rev-parse", "HEAD")

    def run_script(self, args, env=None, report=REPORT):
        result = subprocess.run([sys.executable, SCRIPT] + list(args) + ["--report", report],
                                cwd=self.repo, env=env or self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=120)
        path = os.path.join(self.repo, report)
        data = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        return result.returncode, result.stdout.decode(), data

    def chunk(self, n=1, base=None, attempt=1, **kwargs):
        return self.run_script(["--doc", DOC, "--chunk", str(n), "--base", base or self.head(),
                                "--attempt", str(attempt)], **kwargs)

    def kinds(self, report):
        return [(f["kind"], f.get("path", f.get("id"))) for f in report["failures"]]


class ChunkModeTests(RepoCase):

    def test_01_clean_pass(self):
        self.write("src/a.py", "a = 2\n")
        code, out, report = self.chunk()
        self.assertEqual(code, 0, out)
        self.assertEqual(report["result"], "pass")
        self.assertEqual(report["changedFiles"], ["src/a.py"])
        self.assertEqual(report["chunk"], "1")
        self.assertEqual(report["attempt"], 1)
        self.assertEqual(report["base"], self.head())
        self.assertEqual([c["id"] for c in report["checksRun"]], ["ok"])

    def test_02_failing_check_stops_later_checks(self):
        self.set_config(config([{"id": "first", "run": "true"},
                                {"id": "bad", "run": "echo boom-output; exit 3"},
                                {"id": "later", "run": "true"}]))
        self.write("src/a.py", "a = 2\n")
        code, out, report = self.chunk()
        self.assertEqual(code, 1)
        failure = report["failures"][0]
        self.assertEqual((failure["kind"], failure["id"], failure["exit"]), ("check", "bad", 3))
        self.assertIn("boom-output", failure["outputTail"])
        self.assertFalse(failure["timedOut"])
        self.assertEqual([c["id"] for c in report["checksRun"]], ["first", "bad"])
        self.assertIn("check bad: exit 3", out)

    def test_03_protected_file(self):
        self.set_config(config([{"id": "marker", "run": f"touch {self.outside}/ran"}],
                               protectedPaths=["secret.txt"]))
        self.write("secret.txt", "s\n")
        self.commit()
        self.set_rows(DEFAULT_ROWS + [(2, "`secret.txt`")])
        self.write("secret.txt", "changed\n")
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertIn(("protected", "secret.txt"), self.kinds(report))
        self.assertEqual(report["checksRun"], [])
        self.assertFalse(os.path.exists(os.path.join(self.outside, "ran")))

    def test_04_config_always_protected(self):
        base = self.head()
        self.set_config(config([{"id": "ok", "run": "true"}, {"id": "x", "run": "true"}]),
                        commit=False)
        code, _, report = self.chunk(base=base)
        self.assertEqual(code, 1)
        self.assertIn(("protected", ".claude/guardrails.json"), self.kinds(report))
        # newly created: the config is read from the base, so "new" means removed from the
        # index and present as an untracked file
        self.git("checkout", "--", ".claude/guardrails.json")
        self.git("rm", "-q", "--cached", ".claude/guardrails.json")
        code, _, report = self.chunk(base=base)
        self.assertEqual(code, 1)
        self.assertIn(("protected", ".claude/guardrails.json"), self.kinds(report))

    def test_05_shrink_only(self):
        self.write("store/base.txt", "one\ntwo\nthree\n")
        self.write("store/gone.txt", "x\n")
        self.set_config(config(shrinkOnlyPaths=["store/**"], protectedPaths=["store/**"]))
        self.set_rows(DEFAULT_ROWS + [(1, "`store/base.txt`"), (1, "`store/gone.txt`"),
                                      (1, "`store/new.txt`")])
        # removed line passes, deleted file passes, also protected -> judged as shrink-only
        self.write("store/base.txt", "one\nthree\n")
        self.remove("store/gone.txt")
        code, out, report = self.chunk()
        self.assertEqual(code, 0, out)
        # added line fails
        self.write("store/base.txt", "one\ntwo\nthree\nfour\n")
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertIn({"kind": "shrink-only", "path": "store/base.txt", "addedLines": 1},
                      report["failures"])
        self.assertNotIn("protected", [k for k, _ in self.kinds(report)])
        # new untracked file fails with its line count
        self.git("checkout", "--", "store/base.txt")
        self.write("store/new.txt", "a\nb\nc\n")
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertIn({"kind": "shrink-only", "path": "store/new.txt", "addedLines": 3},
                      report["failures"])

    def test_06_scope_doc_and_status_cases(self):
        self.write("src/c.py", "c = 2\n")
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertEqual(self.kinds(report), [("scope", "src/c.py")])
        self.git("checkout", "--", "src/c.py")
        # doc edited: doc-edited, no scope failure for it
        self.write(DOC, doc_text(DEFAULT_ROWS, extra="edited"))
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertEqual(self.kinds(report), [("doc-edited", DOC)])
        self.git("checkout", "--", DOC)
        # untracked new listed file and deleted listed file pass; workflow dir ignored
        self.set_rows(DEFAULT_ROWS + [(1, "`src/new.py`")])
        self.write("src/new.py", "n = 1\n")
        self.remove("src/b.py")
        self.write(".claude/workflow/state.json", "{}")
        code, out, report = self.chunk()
        self.assertEqual(code, 0, out)
        self.assertEqual(report["changedFiles"], ["src/b.py", "src/new.py"])

    def test_06b_rename_counts_old_path(self):
        self.set_rows(DEFAULT_ROWS + [(1, "`src/renamed.py`")])
        self.git("mv", "src/c.py", "src/renamed.py")
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertEqual(self.kinds(report), [("scope", "src/c.py")])
        self.assertIn("src/renamed.py", report["changedFiles"])

    def test_06c_unlisted_workflow_file_ignored_even_if_not_gitignored(self):
        with open(os.path.join(self.repo, ".gitignore"), "w") as handle:
            handle.write("")
        self.commit()
        self.write(".claude/workflow/x.json", "{}")
        self.write(".claude/worktrees/wt/file.txt", "x")
        code, out, report = self.chunk(report=os.path.join(self.outside, "r.json"))
        self.assertEqual(code, 0, out)
        self.assertEqual(report["changedFiles"], [])

    def test_07_chunk_all_and_specific(self):
        self.write("src/d.py", "d = 2\n")
        code, _, report = self.chunk(n="all")
        self.assertEqual(code, 0)
        self.assertEqual(report["chunk"], "all")
        code, _, report = self.chunk(n=2)
        self.assertEqual(code, 1)
        self.assertEqual(self.kinds(report), [("scope", "src/d.py")])
        code, _, report = self.chunk(n="02")
        self.assertEqual(report["chunk"], "2")

    def _expect_error(self, n=1, contains=None):
        stale = os.path.join(self.repo, REPORT)
        os.makedirs(os.path.dirname(stale), exist_ok=True)
        with open(stale, "w") as handle:
            handle.write('{"stale": true}')
        code, out, report = self.chunk(n=n)
        self.assertEqual(code, 2, out)
        self.assertEqual(report["result"], "error")
        self.assertNotIn("stale", report)
        self.assertEqual(report["mode"], "chunk")
        if contains:
            self.assertIn(contains, report["error"])
        self.assertTrue(out.splitlines()[0].startswith("guardrails: ERROR"))
        self.assertTrue(out.splitlines()[-1].startswith("report: "))
        return report

    def test_08_usage_errors(self):
        self.write(DOC, "# no table\n")
        self.commit()
        self._expect_error(contains="Implementation")
        self.set_rows([("x", "`src/a.py`")])
        self._expect_error(contains="Chunk cell")
        self.set_rows([(1, "src/a.py")])
        self._expect_error(contains="backticked")
        self.set_rows([(1, "`/src/a.py`")])
        self._expect_error(contains="starts with /")
        self.set_rows([(1, "`src/../a.py`")])
        self._expect_error(contains="..")
        self.set_rows(DEFAULT_ROWS)
        self._expect_error(n=9, contains="chunk 9")
        self.set_config({"version": 2, "checks": []})
        self._expect_error(contains="version")
        self.set_config(config([{"id": "x", "run": "true"}, {"id": "x", "run": "true"}]))
        self._expect_error(contains="duplicate")
        self.set_config(config(maxAttempts=0))
        self._expect_error(contains="maxAttempts")
        self.git("rm", "-q", ".claude/guardrails.json")
        self.commit()
        self._expect_error(contains="not found")

    @unittest.skipUnless(HAS_BASH, "bash not available")
    def test_08b_check_command_not_found(self):
        self.set_config(config([{"id": "missing", "run": "no-such-command-xyz --flag"}]))
        report = self._expect_error(contains="check missing could not be started")
        self.assertIn("127", report["error"])

    def test_09_timeout(self):
        self.set_config(config([{"id": "slow", "run": "sleep 30", "timeoutSec": 1}]))
        started = time.monotonic()
        code, out, report = self.chunk()
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(code, 1)
        failure = report["failures"][0]
        self.assertEqual((failure["exit"], failure["timedOut"]), (None, True))
        self.assertIn("check slow: timed out after 1s", out)

    def test_11_deterministic_report(self):
        self.set_config(config([{"id": "a", "run": "echo hello"},
                                {"id": "b", "run": "echo out; exit 1"}]))
        self.write("src/a.py", "a = 2\n")
        self.write("src/c.py", "c = 2\n")
        self.write(DOC, doc_text(DEFAULT_ROWS, extra="x"))
        reports = []
        for _ in range(2):
            self.git("checkout", "--", DOC)
            _, _, report = self.chunk()
            for entry in report["checksRun"]:
                entry["seconds"] = 0
            reports.append(report)
        self.assertEqual(reports[0], reports[1])
        self.git("checkout", "--", "src/c.py")
        reports = []
        for _ in range(2):
            _, _, report = self.chunk()
            for entry in report["checksRun"]:
                entry["seconds"] = 0
            reports.append(report)
        self.assertEqual(reports[0], reports[1])
        self.assertEqual(reports[0]["failures"][0]["id"], "b")

    def test_13_unexpected_commit(self):
        base = self.head()
        self.set_config(config([{"id": "marker", "run": f"touch {self.outside}/ran"}]),
                        commit=False)
        self.write("src/a.py", "a = 2\n")
        self.git("add", "src/a.py")
        self.git("commit", "-q", "-m", "sneaky")
        self.git("checkout", "--", ".claude/guardrails.json")
        code, _, report = self.chunk(base=base)
        self.assertEqual(code, 1)
        self.assertEqual(report["failures"], [{"kind": "unexpected-commit", "head": self.head()}])
        self.assertEqual(report["changedFiles"], [])
        self.assertEqual(report["checksRun"], [])

    @unittest.skipUnless(HAS_BASH, "bash not available")
    def test_14_shell_selection(self):
        _, _, report = self.chunk()
        if os.name == "nt":
            self.assertTrue(report["shell"].lower().endswith("\\bin\\bash.exe"), report["shell"])
            self.assertNotIn("system32", report["shell"].lower())
        else:
            self.assertEqual(report["shell"], shutil.which("bash", path=self.env.get("PATH")))
        fake = os.path.join(self.outside, "mybash")
        os.symlink(shutil.which("bash"), fake)
        env = dict(self.env, CLAUDE_CODE_GIT_BASH_PATH=fake)
        self.set_config(config([{"id": "who", "run": 'echo "$0"; exit 1'}]))
        code, _, report = self.chunk(env=env)
        self.assertEqual(report["shell"], fake)
        self.assertIn("mybash", report["failures"][0]["outputTail"])

    def test_15_summary_line_cap(self):
        for i in range(40):
            self.write(f"extra/f{i:02d}.txt", "x\n")
        code, out, _ = self.chunk()
        lines = out.splitlines()
        self.assertEqual(code, 1)
        self.assertLessEqual(len(lines), 30)
        self.assertIn("… and 25 more", lines)
        self.assertTrue(lines[-1].startswith("report: "))
        for i in range(40):
            self.remove(f"extra/f{i:02d}.txt")
        self.set_config(config([{"id": "loud", "run": "for i in $(seq 1 500); do echo line$i; done; exit 1"}]))
        code, out, report = self.chunk()
        lines = out.splitlines()
        self.assertEqual(code, 1)
        self.assertLessEqual(len(lines), 30)
        self.assertTrue(lines[-1].startswith("report: "))
        self.assertIn("  line500", lines)
        self.assertEqual(len(report["failures"][0]["outputTail"].splitlines()), 150)

    def test_15b_output_is_utf8_whatever_the_code_page(self):
        for i in range(40):
            self.write(f"extra/f{i:02d}.txt", "x\n")
        env = dict(self.env, PYTHONIOENCODING="cp1252")
        result = subprocess.run([sys.executable, SCRIPT, "--doc", DOC, "--chunk", "1", "--base",
                                 self.head(), "--attempt", "1", "--report", REPORT],
                                cwd=self.repo, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(result.returncode, 1)
        self.assertIn("… and 25 more", result.stdout.decode("utf-8").splitlines())

    def test_16_glob_token_in_file_cell(self):
        self.set_rows([(1, "`src/*.py`")])
        self.write("src/c.py", "c = 2\n")
        self.write("src/new.py", "x\n")
        code, out, _ = self.chunk()
        self.assertEqual(code, 0, out)
        self.write("src/sub/deep.py", "x\n")
        code, _, report = self.chunk()
        self.assertEqual(self.kinds(report), [("scope", "src/sub/deep.py")])

    def test_17_table_read_from_base(self):
        self.write("src/x.py", "x\n")
        self.write(DOC, doc_text(DEFAULT_ROWS + [(1, "`src/x.py`")]))
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertEqual(self.kinds(report), [("doc-edited", DOC), ("scope", "src/x.py")])
        self.git("add", DOC)
        self.git("commit", "-q", "-m", "row")
        code, out, _ = self.chunk()
        self.assertEqual(code, 0, out)

    def test_18_authorization(self):
        self.set_config(config(protectedPaths=["rules/**"]))
        self.write("rules/one.md", "r\n")
        self.commit()
        self.set_rows(DEFAULT_ROWS + [(1, "`rules/one.md`"), (2, "`rules/two.md`"),
                                      (3, "`rules/*.md`")])
        self.write("rules/one.md", "r2\n")
        code, out, report = self.chunk(n=1)
        self.assertEqual(code, 0, out)
        self.assertEqual(report["authorizedProtected"], ["rules/one.md"])
        # listed only for another chunk
        code, _, report = self.chunk(n=2)
        self.assertIn(("protected", "rules/one.md"), self.kinds(report))
        # matched only by a glob token
        code, _, report = self.chunk(n=3)
        self.assertEqual(self.kinds(report), [("protected", "rules/one.md")])
        # a token naming the config is a table error
        self.git("checkout", "--", "rules/one.md")
        self.set_rows(DEFAULT_ROWS + [(1, "`.claude/guardrails.json`")])
        self._expect_error(contains="guardrails.json")

    def test_19_checks_changing_the_tree(self):
        self.set_config(config([{"id": "litter", "run": "echo x > untracked.txt"}]))
        code, _, report = self.chunk()
        self.assertEqual(code, 2)
        self.assertEqual(report["error"], "check-changed-tree")
        self.assertEqual(report["changedByChecks"], ["untracked.txt"])
        self.assertEqual([c["id"] for c in report["checksRun"]], ["litter"])
        self.remove("untracked.txt")
        self.set_config(config([{"id": "touch", "run": "echo more >> src/d.py"}]))
        code, _, report = self.chunk()
        self.assertEqual((code, report["changedByChecks"]), (2, ["src/d.py"]))
        self.git("checkout", "--", "src/d.py")
        self.set_config(config([{"id": "ign", "run": "mkdir -p ignored && echo x > ignored/out"}]))
        code, out, _ = self.chunk()
        self.assertEqual(code, 0, out)
        # shrink-only file changed by a check: shrinking passes even when unlisted
        self.write("store/s.txt", "1\n2\n3\n")
        self.set_config(config([{"id": "shrink", "run": "tail -n +2 store/s.txt > ignored/s && cp ignored/s store/s.txt"}],
                               shrinkOnlyPaths=["store/**"]))
        code, out, _ = self.chunk()
        self.assertEqual(code, 0, out)
        self.git("checkout", "--", "store/s.txt")
        self.set_config(config([{"id": "grow", "run": "echo 4 >> store/s.txt"}],
                               shrinkOnlyPaths=["store/**"]))
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertEqual(report["failures"],
                         [{"kind": "shrink-only", "path": "store/s.txt", "addedLines": 1}])

    def test_21_status_handling(self):
        self.set_rows(DEFAULT_ROWS + [(1, "`src/copy.py`")])
        # a copy counts as its new path only (staged copy detected by status)
        self.git("config", "status.renames", "copies")
        shutil.copy(os.path.join(self.repo, "src/a.py"), os.path.join(self.repo, "src/copy.py"))
        self.write("src/a.py", "a = 1\na = 2\n")
        self.git("add", "src/copy.py", "src/a.py")
        code, out, report = self.chunk()
        self.assertEqual(code, 0, out)
        self.assertEqual(report["changedFiles"], ["src/a.py", "src/copy.py"])
        self.git("reset", "-q", "--hard")
        # shrink-only file not listed is not in scope... it is exempt from scope
        self.write("store/s.txt", "1\n2\n")
        self.set_config(config(shrinkOnlyPaths=["store/**"]))
        self.write("store/s.txt", "1\n")
        code, out, _ = self.chunk()
        self.assertEqual(code, 0, out)
        self.git("checkout", "--", "store/s.txt")
        # unmerged path is a script error
        self.git("checkout", "-q", "-b", "other")
        self.write("src/a.py", "other\n")
        self.commit()
        self.git("checkout", "-q", "-")
        self.write("src/a.py", "mine\n")
        base = self.commit()
        subprocess.run(["git", "merge", "-q", "other"], cwd=self.repo, env=self.env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        code, _, report = self.chunk(base=base)
        self.assertEqual(code, 2)
        self.assertIn("unmerged", report["error"])

    def test_22_unwritable_report_keeps_exit_code(self):
        self.write("src/c.py", "c = 2\n")
        blocker = os.path.join(self.outside, "file")
        with open(blocker, "w") as handle:
            handle.write("x")
        code, _, _ = self.chunk(report=os.path.join(blocker, "r.json"))
        self.assertEqual(code, 1)
        self.git("checkout", "--", "src/c.py")
        code, _, _ = self.chunk(report=os.path.join(blocker, "r.json"))
        self.assertEqual(code, 0)

    def test_23_config_read_from_commit(self):
        self.set_config(config([{"id": "bad", "run": "exit 1"}]))
        self.set_config(config([]), commit=False)
        code, _, report = self.chunk()
        self.assertEqual(code, 1)
        self.assertIn(("protected", ".claude/guardrails.json"), self.kinds(report))
        # protected stops before checks; with the edit gone, the committed check still fails
        self.git("checkout", "--", ".claude/guardrails.json")
        code, _, report = self.chunk()
        self.assertEqual(self.kinds(report), [("check", "bad")])
        # config only in the working tree
        self.git("rm", "-q", "--cached", ".claude/guardrails.json")
        self.git("commit", "-q", "-m", "untrack config")
        code, _, report = self.chunk()
        self.assertEqual(code, 2)
        self.assertIn("not found", report["error"])

    @unittest.skipIf(os.name == "nt", "POSIX process groups")
    def test_25_sigterm_kills_check(self):
        pid_file = os.path.join(self.outside, "pid")
        self.set_config(config([{"id": "long", "run": f"echo $$ > {pid_file}; sleep 60"}]))
        stale = os.path.join(self.repo, REPORT)
        os.makedirs(os.path.dirname(stale), exist_ok=True)
        with open(stale, "w") as handle:
            handle.write('{"stale": true}')
        proc = subprocess.Popen([sys.executable, SCRIPT, "--doc", DOC, "--chunk", "1", "--base",
                                 self.head(), "--attempt", "1", "--report", REPORT],
                                cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        deadline = time.monotonic() + 20
        while not read_text(pid_file).strip():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        self.assertFalse(os.path.exists(stale))
        pgid = int(read_text(pid_file))
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 2)
        with open(stale) as handle:
            report = json.load(handle)
        self.assertEqual(report["error"], "interrupted")
        deadline = time.monotonic() + 5
        while True:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                break
            if time.monotonic() > deadline:
                os.killpg(pgid, signal.SIGKILL)
                self.fail("check process group still running")
            time.sleep(0.05)

    @unittest.skipIf(os.name == "nt", "POSIX shell")
    def test_26_background_process_does_not_hang(self):
        pid_file = os.path.join(self.outside, "bgpid")
        self.set_config(config([{"id": "bg", "run": f"sleep 30 & echo $! > {pid_file}; exit 0"}]))
        started = time.monotonic()
        try:
            code, out, _ = self.chunk()
            self.assertLess(time.monotonic() - started, 15)
            self.assertEqual(code, 0, out)
        finally:
            if os.path.exists(pid_file):
                try:
                    os.kill(int(read_text(pid_file)), signal.SIGKILL)
                except (ValueError, ProcessLookupError):
                    pass


class ScopeTests(RepoCase):
    """--scope: a JSON file instead of the Implementation table."""

    def scope_file(self, entries=(), **changes):
        data = {"version": 1, "doc": DOC, "chunk": 2,
                "files": [{"op": op, "path": path} for op, path in entries],
                "locked": [], "skipChecks": [], "extraChecks": []}
        data.update(changes)
        path = os.path.join(self.outside, "scope.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({k: v for k, v in data.items() if v is not None}, handle)
        return path

    def scope(self, entries=(), **changes):
        return self.run_script(["--scope", self.scope_file(entries, **changes), "--base",
                                self.head(), "--attempt", "1"])

    def all_scope(self, **changes):
        return self.run_script(["--all", "--scope", self.scope_file(**changes)])

    def reset(self):
        self.git("reset", "-q", "--hard")
        self.git("clean", "-fdq")

    def extra(self, name, run, timeout=60):
        return {"id": name, "run": run, "timeoutSec": timeout}

    def test_each_op_that_fits(self):
        self.write("src/new.py", "n\n")
        self.write("src/a.py", "a = 2\n")
        self.remove("src/b.py")
        code, out, report = self.scope([("create", "src/new.py"), ("change", "src/a.py"),
                                        ("delete", "src/b.py")])
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("guardrails: PASS (chunk 2, attempt 1)"))
        self.assertEqual((report["mode"], report["doc"], report["chunk"]), ("chunk", DOC, "2"))
        self.assertEqual(report["changedFiles"], ["src/a.py", "src/b.py", "src/new.py"])
        # the same through globs, where nothing has to happen
        code, out, _ = self.scope([("create", "src/*.py"), ("change", "src/*.py"),
                                   ("delete", "src/*.py"), ("create", "other/**")])
        self.assertEqual(code, 0, out)

    def test_each_op_that_does_not_fit(self):
        def new():
            self.write("src/new.py", "n\n")

        def change():
            self.write("src/a.py", "a = 2\n")

        def delete():
            self.remove("src/a.py")

        for act, path, happened in ((new, "src/new.py", "create"), (change, "src/a.py", "change"),
                                    (delete, "src/a.py", "delete")):
            for op in {"create", "change", "delete"} - {happened}:
                with self.subTest(happened=happened, op=op):
                    act()
                    code, out, report = self.scope([(op, "src/*.py")])
                    self.assertEqual(code, 1)
                    self.assertEqual(report["failures"],
                                     [{"kind": "scope", "path": path, "op": happened}])
                    self.assertIn(f"scope: {path} ({happened})", out)
                    self.reset()
        self.write("src/c.py", "c = 2\n")
        _, _, report = self.scope([("change", "src/a.py")])
        self.assertEqual(self.kinds(report), [("scope", "src/c.py")])

    def test_ops_with_staged_changes(self):
        self.git("mv", "src/a.py", "src/moved.py")
        code, out, _ = self.scope([("delete", "src/a.py"), ("create", "src/moved.py")])
        self.assertEqual(code, 0, out)
        self.reset()
        # removed from the index only: the file was and is there
        self.git("rm", "-q", "--cached", "src/a.py")
        code, out, _ = self.scope([("change", "src/a.py")])
        self.assertEqual(code, 0, out)
        self.reset()
        # a file replaced by a folder is deleted
        self.remove("src/a.py")
        self.write("src/a.py/x", "x\n")
        code, out, _ = self.scope([("delete", "src/a.py"), ("create", "src/a.py/x")])
        self.assertEqual(code, 0, out)

    def test_missing(self):
        self.set_config(config([{"id": "marker", "run": f"touch {self.outside}/ran"}]))
        code, out, report = self.scope([("create", "src/new.py"), ("delete", "src/b.py"),
                                        ("change", "src/a.py"), ("delete", "src/z*.py")])
        self.assertEqual((code, report["result"]), (1, "fail"))
        self.assertEqual(report["failures"],
                         [{"kind": "missing", "path": "src/b.py", "op": "delete"},
                          {"kind": "missing", "path": "src/new.py", "op": "create"}])
        self.assertIn("missing: src/new.py (create)", out)
        self.assertFalse(os.path.exists(os.path.join(self.outside, "ran")))
        # an ignored file would never be committed, so it was not created
        self.write("ignored/x.txt", "x\n")
        _, _, report = self.scope([("create", "ignored/x.txt")])
        self.assertEqual(self.kinds(report), [("missing", "ignored/x.txt")])
        # after scope
        self.write("src/c.py", "c = 2\n")
        _, _, report = self.scope([("create", "a.py")])
        self.assertEqual(self.kinds(report), [("scope", "src/c.py"), ("missing", "a.py")])

    def test_protected_and_locked(self):
        self.set_config(config(protectedPaths=["rules/**"], shrinkOnlyPaths=["store/**"]))
        self.write("rules/one.md", "r\n")
        self.write("docs/x.approval.json", "{}\n")
        self.write("store/s.txt", "1\n2\n")
        self.commit()
        self.write("rules/one.md", "r2\n")
        code, out, report = self.scope([("change", "rules/one.md")])
        self.assertEqual(code, 0, out)
        self.assertEqual(report["authorizedProtected"], ["rules/one.md"])
        _, _, report = self.scope([("change", "rules/*.md")])
        self.assertEqual(self.kinds(report), [("protected", "rules/one.md")])
        _, _, report = self.scope([("change", "rules/one.md")], locked=["rules/*.md"])
        self.assertEqual(self.kinds(report), [("protected", "rules/one.md")])
        self.reset()
        self.write("docs/x.approval.json", "{1}\n")
        for path in ("docs/**", "docs/x.approval.json"):
            _, _, report = self.scope([("change", path)], locked=["docs/**/*.approval.json"])
            self.assertEqual(self.kinds(report), [("protected", "docs/x.approval.json")])
        self.reset()
        # shrink-only files stay exempt from scope, but not from the lock
        self.write("store/s.txt", "1\n")
        code, out, _ = self.scope()
        self.assertEqual(code, 0, out)
        _, _, report = self.scope(locked=["store/s.txt"])
        self.assertEqual(self.kinds(report), [("protected", "store/s.txt")])

    def test_doc_and_config(self):
        self.write(DOC, "edited\n")
        _, _, report = self.scope([("change", "docs/**")], locked=[DOC])
        self.assertEqual(self.kinds(report), [("doc-edited", DOC)])
        self.reset()
        self.set_config(config([]), commit=False)
        _, _, report = self.scope([("change", ".claude/guardrails.json")])
        self.assertEqual(self.kinds(report), [("protected", ".claude/guardrails.json")])

    def test_doc_needs_no_table(self):
        self.write(DOC, "# No table\n")
        self.commit()
        code, out, _ = self.scope()
        self.assertEqual(code, 0, out)

    def test_unexpected_commit(self):
        base = self.head()
        self.commit()
        code, _, report = self.run_script(["--scope", self.scope_file(), "--base", base,
                                           "--attempt", "1"])
        self.assertEqual((code, report["failures"][0]["kind"]), (1, "unexpected-commit"))

    def test_skip_and_extra_checks(self):
        self.set_config(config([{"id": "red", "run": "exit 1"}, {"id": "ok", "run": "true"}]))
        code, out, report = self.scope(skipChecks=["red"], extraChecks=[self.extra("more", "true")])
        self.assertEqual(code, 0, out)
        self.assertEqual([c["id"] for c in report["checksRun"]], ["ok", "more"])
        # the first failure ends a chunk run
        _, _, report = self.scope(extraChecks=[self.extra("more", "true")])
        self.assertEqual([c["id"] for c in report["checksRun"]], ["red"])
        # --all ignores skipChecks and everything else about the chunk
        self.write("src/a.py", "a = 2\n")
        code, _, report = self.all_scope(skipChecks=["red"], extraChecks=[self.extra("more", "true")],
                                         files=None, doc=None, chunk=None, locked=["**"])
        self.assertEqual((code, report["mode"]), (1, "all"))
        self.assertEqual(self.kinds(report), [("check", "red")])
        self.assertEqual([c["id"] for c in report["checksRun"]], ["red", "ok", "more"])

    def test_all_reports_every_failure(self):
        loud = "for i in $(seq 1 100); do echo {0}$i; done; exit 1"
        self.set_config(config([{"id": "one", "run": loud.format("first")}]))
        code, out, report = self.all_scope(extraChecks=[
            self.extra("two", loud.format("second")), self.extra("three", "sleep 30", 1)])
        self.assertEqual(code, 1)
        self.assertEqual(sorted(f["id"] for f in report["failures"]), ["one", "three", "two"])
        lines = out.splitlines()
        self.assertLessEqual(len(lines), 30)
        for line in ("check one: exit 1", "  first100", "check two: exit 1", "  second100",
                     "check three: timed out after 1s"):
            self.assertIn(line, lines)

    @unittest.skipUnless(HAS_BASH, "bash not available")
    def test_check_that_cannot_start(self):
        extra = [self.extra("absent", "no-such-command-xyz")]
        for code, _, report in (self.scope(extraChecks=extra), self.all_scope(extraChecks=extra)):
            self.assertEqual(code, 1)
            self.assertEqual((self.kinds(report), report["failures"][0]["exit"]),
                             ([("check", "absent")], 127))
        self.set_config(config([{"id": "absent", "run": "no-such-command-xyz"}]))
        for code, _, report in (self.scope(), self.all_scope()):
            self.assertEqual((code, report["result"]), (2, "error"))

    def test_bad_scope_file(self):
        bad = [{key: None} for key in ("version", "doc", "chunk", "files", "locked", "skipChecks",
                                       "extraChecks")]
        bad += [{"version": 2}, {"files": [{"op": "rename", "path": "a"}]},
                {"files": [{"op": "create"}]}, {"extraChecks": [{"id": "x", "run": "true"}]}]
        for changes in bad:
            with self.subTest(changes=changes):
                code, out, report = self.scope(**changes)
                self.assertEqual((code, report["result"]), (2, "error"), out)
                self.assertIn("scope file", report["error"])
        path = os.path.join(self.outside, "broken.json")
        for text in ("{", "[]", None):
            if text is None:
                os.remove(path)
            else:
                with open(path, "w") as handle:
                    handle.write(text)
            for args in (["--base", "HEAD", "--attempt", "1"], ["--all"]):
                code, _, report = self.run_script(["--scope", path] + args)
                self.assertEqual((code, report["result"]), (2, "error"))

    def test_usage_errors(self):
        path = self.scope_file()
        for args in ([], ["--doc", DOC], ["--chunk", "1"], ["--preflight"], ["--base", "HEAD"],
                     ["--all", "--base", "HEAD"]):
            code, _, report = self.run_script(["--scope", path] + args)
            self.assertEqual(code, 2, args)
            self.assertIsNone(report, args)


class RunCheckTests(unittest.TestCase):

    @unittest.skipIf(os.name == "nt", "POSIX process groups")
    def test_interrupted_check_leaves_no_process(self):
        class Stop(Exception):
            pass

        def stop(signum, frame):
            raise Stop()

        tmp = tempfile.mkdtemp(prefix="guardrails-test-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        pid_file = os.path.join(tmp, "pid")
        previous = signal.signal(signal.SIGALRM, stop)
        self.addCleanup(signal.signal, signal.SIGALRM, previous)
        self.addCleanup(signal.setitimer, signal.ITIMER_REAL, 0)
        signal.setitimer(signal.ITIMER_REAL, 1)
        with self.assertRaises(Stop):
            rg.run_check({"id": "long", "run": f"echo $$ > {pid_file}; sleep 60; true",
                          "timeoutSec": 60}, tmp, rg.select_shell())
        pgid = int(read_text(pid_file))
        deadline = time.monotonic() + 5
        while True:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                break
            if time.monotonic() > deadline:
                os.killpg(pgid, signal.SIGKILL)
                self.fail("check process group still running")
            time.sleep(0.05)


class AllModeTests(RepoCase):

    def test_12_all_runs_checks_only(self):
        self.set_config(config([{"id": "ok", "run": "true"}], protectedPaths=["src/**"]))
        self.write("src/a.py", "changed\n")
        self.write("unlisted.txt", "x\n")
        code, out, report = self.run_script(["--all"])
        self.assertEqual(code, 0, out)
        self.assertEqual(report["mode"], "all")
        self.assertEqual(report["failures"], [])
        self.assertTrue(out.startswith("guardrails: PASS (all)"))
        self.set_config(config([{"id": "bad", "run": "exit 1"}]))
        code, _, report = self.run_script(["--all"])
        self.assertEqual(code, 1)

    def test_usage_errors_without_report(self):
        for args in (["--all", "--doc", DOC], ["--chunk", "1", "--doc", DOC],
                     ["--preflight"], ["--chunk", "x", "--doc", DOC, "--base", "HEAD",
                                       "--attempt", "1"]):
            code, _, report = self.run_script(args)
            self.assertEqual(code, 2, args)
            self.assertIsNone(report, args)


class PreflightTests(RepoCase):

    def test_20_preflight(self):
        self.set_config(config(protectedPaths=["rules/**", "CLAUDE.md"]))
        self.write("README.md", "x\n")
        self.set_rows(DEFAULT_ROWS + [(2, "`rules/one.md`"), (2, "`rules/*.md`"),
                                      (3, "`frontend.md`"), (3, "`README.md`"),
                                      (1, "`CLAUDE.md`")])
        code, out, report = self.run_script(["--preflight", "--doc", DOC])
        self.assertEqual(code, 0, out)
        self.assertEqual(report["authorizedProtected"],
                         [{"chunk": 1, "path": "CLAUDE.md"}, {"chunk": 2, "path": "rules/one.md"}])
        self.assertEqual(report["warnings"], [{"chunk": 1, "path": "CLAUDE.md"},
                                              {"chunk": 3, "path": "frontend.md"}])
        self.assertEqual(report["dirtyFiles"], [])
        self.assertTrue(out.startswith("guardrails: PASS (preflight)"))
        self.set_rows([(1, "`../x`")])
        code, _, report = self.run_script(["--preflight", "--doc", DOC])
        self.assertEqual(code, 2)
        self.assertEqual(report["result"], "error")

    def test_24_preflight_dirty_files(self):
        self.write("unrelated.txt", "x\n")
        self.write("src/a.py", "a = 9\n")
        code, out, report = self.run_script(["--preflight", "--doc", DOC])
        self.assertEqual(code, 0)
        self.assertEqual(report["dirtyFiles"], ["src/a.py", "unrelated.txt"])
        self.assertIn("dirty: unrelated.txt", out)


class GlobMatcherTests(unittest.TestCase):

    def test_10_plan_examples(self):
        m = rg.glob_match
        self.assertTrue(m("src/*.java", "src/A.java"))
        self.assertFalse(m("src/*.java", "src/a/B.java"))
        self.assertTrue(m("src/**", "src/A.java"))
        self.assertTrue(m("src/**", "src/a/B.java"))
        self.assertTrue(m("**/pom.xml", "pom.xml"))
        self.assertTrue(m("**/pom.xml", "a/b/pom.xml"))
        self.assertFalse(m("CLAUDE.md", "docs/CLAUDE.md"))
        self.assertTrue(m("CLAUDE.md", "CLAUDE.md"))

    def test_10_question_mark_backslash_case(self):
        m = rg.glob_match
        self.assertTrue(m("a?.txt", "ab.txt"))
        self.assertFalse(m("a?.txt", "a/.txt"))
        self.assertFalse(m("a?.txt", "abc.txt"))
        self.assertTrue(m("src\\*.py", "src/x.py"))
        self.assertFalse(m("Src/*.py", "src/x.py"))
        self.assertTrue(m("a/**/b.txt", "a/b.txt"))
        self.assertTrue(m("a/**/b.txt", "a/x/y/b.txt"))
        self.assertTrue(m("a.b", "a.b"))
        self.assertFalse(m("a.b", "axb"))


class TableParserTests(unittest.TestCase):

    def test_parses_rows_and_tokens(self):
        rows = rg.parse_implementation_table(doc_text([
            (1, "`a/x.py`, `a/y.py`"), (2, "`b/*.py`"), (10, "`c.md`")]))
        self.assertEqual(rows, [(1, ["a/x.py", "a/y.py"]), (2, ["b/*.py"]), (10, ["c.md"])])

    def test_skips_tables_with_other_headers(self):
        text = ("## Implementation\n\n| Key | Value |\n|---|---|\n| `x` | y |\n\n"
                "| chunk | FILE | Change |\n|---|---|---|\n| 02 | `p/q.md` | c |\nafter\n"
                "| 3 | `ignored.md` | c |\n")
        self.assertEqual(rg.parse_implementation_table(text), [(2, ["p/q.md"])])

    def test_errors(self):
        for text in ("no heading\n", "## Implementation\nno table\n",
                     doc_text([("1, 2", "`a.py`")]), doc_text([(1, "none")]),
                     doc_text([(1, "``")]), doc_text([(1, "`a b.py`")]),
                     doc_text([(1, "`a\\b.py`")])):
            with self.assertRaises(rg.GuardrailError):
                rg.parse_implementation_table(text)


if __name__ == "__main__":
    unittest.main()
