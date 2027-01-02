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
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")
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
    lines = ["---", "status: approved", "---", "", "# Spec", "", "## Decision", "Text.", "",
             "## Chunks", "Intro.", "", "| Chunk | File | Change | Why |",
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
        self.env.update({"GIT_CONFIG_GLOBAL": GITCONFIG, "GIT_CONFIG_NOSYSTEM": "1",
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
        with open(full, "w", encoding="utf-8") as handle:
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
        self._expect_error(contains="doc has no '## Chunks' section")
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
        self.set_config(config([{"id": "shrink", "run": "sed -i '1d' store/s.txt"}],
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


class GrowOnlyTests(RepoCase):

    def setUp(self):
        super().setUp()
        self.write("test/t.py", "assert one\nassert two\n")
        self.write("test/u.py", "assert u\n")
        self.set_config(config(growOnlyPaths=["test/**"]))
        self.set_rows(DEFAULT_ROWS + [(1, "`test/t.py`"), (1, "`test/new.py`")])

    def allow(self, chunk=1, cell="`test/t.py`"):
        text = doc_text(DEFAULT_ROWS + [(1, "`test/t.py`"), (1, "`test/new.py`")])
        row = f"| {chunk} | {cell} | New rule. May change existing tests | why |\n"
        self.write(DOC, text.replace("\n\n### Chunk progress", "\n" + row + "\n### Chunk progress"))
        self.commit()

    def failure(self):
        code, out, report = self.chunk()
        self.assertEqual(code, 1, out)
        return report["failures"], out

    def test_new_file_and_added_lines_pass(self):
        self.write("test/t.py", "assert one\nassert more\nassert two\n")
        self.write("test/new.py", "assert new\n")
        self.assertEqual(self.chunk()[0], 0)
        self.git("add", "-A")
        self.assertEqual(self.chunk()[0], 0)

    def test_changed_line_fails(self):
        self.write("test/t.py", "assert one\nassert True\n")
        failures, out = self.failure()
        self.assertEqual(failures, [{"kind": "grow-only", "path": "test/t.py", "deleted": False,
                                     "removedLines": 1}])
        self.assertIn("grow-only: test/t.py (-1 lines)", out)

    def test_deleted_file_fails(self):
        self.remove("test/t.py")
        failures, out = self.failure()
        self.assertTrue(failures[0]["deleted"])
        self.assertIn("grow-only: test/t.py (deleted)", out)

    def test_rename_fails(self):
        self.git("mv", "test/t.py", "test/new.py")
        self.assertEqual([(f["kind"], f["path"]) for f in self.failure()[0]],
                         [("grow-only", "test/t.py")])

    def test_removed_from_index_and_rewritten_fails(self):
        self.git("rm", "-q", "--cached", "test/t.py")
        self.write("test/t.py", "assert True\n")
        self.assertEqual(self.failure()[0][0]["kind"], "grow-only")

    def test_binary_fails(self):
        with open(os.path.join(self.repo, "test/t.py"), "wb") as handle:
            handle.write(b"\0\1")
        self.assertIsNone(self.failure()[0][0]["removedLines"])

    def write_bytes(self, path, data):
        with open(os.path.join(self.repo, path), "wb") as handle:
            handle.write(data)

    def test_lines_after_a_last_line_without_a_newline_pass(self):
        self.write_bytes("test/t.py", b"one\ntwo")
        self.commit()
        for data in (b"one\ntwo\nthree\n", b"one\ntwo\nthree", b"one\ntwo\n", b"zero\none\ntwo\nthree\n",
                     b"one\nmore\ntwo\nthree\n", b"one\ntwo\r\nthree\r\n"):
            self.write_bytes("test/t.py", data)
            code, out, _ = self.chunk()
            self.assertEqual(code, 0, (data, out))

    def test_a_changed_last_line_without_a_newline_fails(self):
        self.write_bytes("test/t.py", b"one\ntwo")
        self.commit()
        for data, removed in ((b"one\ntwo or True\n", 1), (b"one\ntwo or True", 1), (b"one\n", 1),
                              (b"ONE\ntwo\nthree\n", 1), (b"three\n", 2)):
            self.write_bytes("test/t.py", data)
            self.assertEqual(self.failure()[0][0]["removedLines"], removed, data)

    def test_mark_in_the_doc_allows_it(self):
        self.allow()
        self.write("test/t.py", "assert True\n")
        self.assertEqual(self.chunk()[0], 0)
        self.assertEqual(self.chunk("all")[0], 0)

    def test_mark_of_another_chunk_or_a_glob_does_not(self):
        for args in ({"chunk": 2}, {"cell": "`test/*.py`"}):
            self.allow(**args)
            self.write("test/t.py", "assert True\n")
            self.assertEqual(self.failure()[0][0]["kind"], "grow-only")
            self.git("checkout", "--", "test/t.py")

    def test_unlisted_test_still_fails_scope(self):
        self.write("test/u.py", "assert u\nassert v\n")
        self.assertEqual([f["kind"] for f in self.failure()[0]], ["scope"])

    def test_preflight_lists_the_marked_files(self):
        self.allow()
        _, out, report = self.run_script(["--preflight", "--doc", DOC])
        self.assertEqual(report["authorizedRewrites"], [{"chunk": 1, "path": "test/t.py"}])
        self.assertIn("existing tests may change: chunk 1: test/t.py", out)


class NoVerdictTests(RepoCase):
    """A file that cannot be named or read gives exit 2 and a whole report, never a traceback."""

    def no_verdict(self, result, *parts):
        code, out, report = result
        self.assertEqual(code, 2, out)
        self.assertEqual(report["result"], "error")
        for part in parts:
            self.assertIn(part, report["error"])
        self.assertTrue(out.startswith("guardrails: ERROR"), out)
        self.assertIn(f"report: {REPORT}", out)

    def write_raw(self, name):
        path = os.path.join(os.fsencode(self.repo), name)
        try:
            with open(path, "wb") as handle:
                handle.write(b"x\n")
        except OSError:
            self.skipTest("the file system takes only UTF-8 names")

    def test_name_that_is_not_utf8(self):
        self.write_raw(b"src/\xff.py")
        change = ["--change", "--base", self.head()]
        for env in (self.env, {**self.env, "PYTHONIOENCODING": "utf-8:strict"}):
            self.no_verdict(self.chunk(env=env), "not UTF-8", "src/\\xff.py")
            self.no_verdict(self.run_script(change, env=env), "not UTF-8")
            self.no_verdict(self.run_script(["--preflight", "--doc", DOC], env=env), "not UTF-8")
        self.assertEqual(self.run_script(["--all"])[0], 0)

    def test_name_that_is_not_utf8_under_a_dropped_prefix_is_ignored(self):
        self.write(".gitignore", "")
        self.commit()
        os.makedirs(os.path.join(self.repo, ".claude/workflow"), exist_ok=True)
        self.write_raw(b".claude/workflow/\xff")
        self.assertEqual(self.chunk()[0], 0)

    @unittest.skipUnless(HAS_BASH and os.name != "nt", "bash not available")
    def test_check_that_writes_a_name_that_is_not_utf8(self):
        self.write_raw(b"src/\xff.py")  # skips where such a name is not possible
        os.remove(os.path.join(os.fsencode(self.repo), b"src/\xff.py"))
        make = "touch \"$(printf 'src/\\377.py')\""
        for extra in ({}, {"shrinkOnlyPaths": ["src/**"]}):
            self.set_config(config([{"id": "make", "run": make}], **extra))
            code, out, report = self.run_script(["--all"])
            self.assertEqual(code, 1 if extra else 2, out)
            os.remove(os.path.join(os.fsencode(self.repo), b"src/\xff.py"))

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "needs file modes")
    def test_file_that_cannot_be_read(self):
        self.set_rows(DEFAULT_ROWS + [(1, "`src/new.py`")])
        self.write("src/new.py", "x\n")
        os.chmod(os.path.join(self.repo, "src/new.py"), 0)
        self.no_verdict(self.chunk(), "src/new.py")
        self.no_verdict(self.run_script(["--change", "--base", self.head()]), "src/new.py")
        self.no_verdict(self.run_script(["--all"]), "src/new.py")


class ReportPathTests(RepoCase):

    def refused(self, report, args=("--all",)):
        result = subprocess.run([sys.executable, SCRIPT, *args, "--report", report], cwd=self.repo, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(f"--report {report}", result.stderr.decode())
        self.assertNotIn("Traceback", result.stderr.decode())

    def test_path_that_git_shows_is_refused_in_every_mode(self):
        for args in (["--all"], ["--change", "--base", "HEAD"], ["--preflight", "--doc", DOC],
                     ["--doc", DOC, "--chunk", "1", "--base", "HEAD", "--attempt", "1"]):
            self.refused("report.json", args)
            self.assertFalse(os.path.exists(os.path.join(self.repo, "report.json")))

    def test_tracked_file_is_refused_and_kept(self):
        self.refused("src/a.py")
        self.assertEqual(read_text(os.path.join(self.repo, "src/a.py")), "a = 1\n")
        self.write("ignored/kept.txt", "x\n")
        self.git("add", "-f", "ignored/kept.txt")
        self.git("commit", "-q", "-m", "c")
        self.refused("ignored/kept.txt")
        self.assertEqual(read_text(os.path.join(self.repo, "ignored/kept.txt")), "x\n")

    def test_path_through_a_link_into_the_repo_is_refused(self):
        link = os.path.join(self.outside, "link")
        try:
            os.symlink(self.repo, link)
        except OSError:
            self.skipTest("no symbolic links")
        self.refused(os.path.join(link, "report.json"))

    def test_path_that_git_does_not_show_is_taken(self):
        for report in ("ignored/r.json", ".git/r.json", os.path.join(self.outside, "r.json")):
            self.assertEqual(self.run_script(["--all"], report=report)[2]["result"], "pass", report)
        self.write(".gitignore", "")
        self.commit()
        self.assertEqual(self.run_script(["--all"])[2]["result"], "pass")


class ChangeModeTests(RepoCase):
    """A small ticket: no design doc."""

    def setUp(self):
        super().setUp()
        self.write("test/t.py", "assert one\n")
        self.write("rules/r.md", "rule\n")
        self.set_config(config([{"id": "ok", "run": "test ! -e broken"}], growOnlyPaths=["test/**"],
                               protectedPaths=["rules/**"]))

    def change(self, *extra, base=None):
        return self.run_script(["--change", "--base", base or self.head()] + list(extra))

    def test_any_file_may_change(self):
        self.write("src/a.py", "a = 2\n")
        self.write("test/t.py", "assert one\nassert two\n")
        code, out, report = self.change()
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("guardrails: PASS (change)"))
        self.assertEqual(report["changedFiles"], ["src/a.py", "test/t.py"])

    def test_protected_and_existing_tests(self):
        self.write("test/t.py", "assert True\n")
        self.write("rules/r.md", "no rule\n")
        code, _, report = self.change()
        self.assertEqual((code, self.kinds(report)),
                         (1, [("protected", "rules/r.md"), ("grow-only", "test/t.py")]))
        self.assertEqual(report["checksRun"], [])
        self.assertEqual(self.change("--allow", "test/t.py")[0], 1)
        self.assertEqual(self.change("--allow", "test/t.py", "--allow", "rules/r.md")[0], 0)

    def test_config_cannot_be_allowed(self):
        base = self.head()
        self.set_config(config(), commit=False)
        self.assertEqual(self.change("--allow", ".claude/guardrails.json", base=base)[0], 1)

    def test_failing_check_and_commit(self):
        base = self.head()
        self.write("broken", "x\n")
        self.assertEqual(self.kinds(self.change()[2]), [("check", "ok")])
        self.commit()
        self.assertEqual(self.change(base=base)[2]["failures"][0]["kind"], "unexpected-commit")

    def test_usage(self):
        for args in (["--change"], ["--change", "--base", "HEAD", "--doc", DOC],
                     ["--all", "--allow", "x"]):
            self.assertEqual(self.run_script(args)[0], 2)


class RecordTests(RepoCase):
    """The record of a pass, which commit_gate.py compares with the files at the commit."""

    def setUp(self):
        super().setUp()
        self.set_config(config([{"id": "ok", "run": "test ! -e broken"}], protectedPaths=["src/b.py"]))
        self.path = os.path.join(self.repo, ".git/phiwer-guardrails-pass.json")

    def change(self, *extra):
        return self.run_script(["--change", "--base", self.head()] + list(extra))[0]

    def record(self):
        text = read_text(self.path)
        return json.loads(text) if text else None

    def test_a_pass_is_recorded(self):
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.chunk()[0], 0)
        self.assertEqual(self.record(), {"version": 1, "state": rg.commit_state(self.repo),
                                         "all": rg.commit_state(self.repo, every=True), "mode": "chunk",
                                         "ask": [], "ticket": None, "chunk": "1"})
        self.write("src/b.py", "b = 2\n")
        self.assertEqual(self.change("--allow", "src/b.py"), 0)
        self.assertEqual(self.record(), {"version": 1, "state": rg.commit_state(self.repo),
                                         "all": rg.commit_state(self.repo, every=True), "mode": "change",
                                         "ask": ["src/b.py"]})

    def test_the_record_names_the_ticket_and_the_chunk(self):
        rows = doc_text(DEFAULT_ROWS)
        for line, ticket in (("ticket: T-1", "T-1"), ("ticket: 't-1'  # the first", "T-1"), ("ticket:", None),
                             ("title: x", None)):
            self.write(DOC, rows.replace("---\n", f"---\n{line}\n", 1) + "\nticket: T-9\n")
            self.commit()
            self.write("src/a.py", "a = 2\n")
            for chunk in ("1", "all"):
                self.assertEqual(self.chunk(chunk)[0], 0)
                self.assertEqual((self.record()["ticket"], self.record()["chunk"]), (ticket, chunk), line)
            self.git("checkout", "--", ".")

    def test_the_ticket_is_read_with_windows_line_ends(self):
        with open(os.path.join(self.repo, DOC), "wb") as handle:
            text = doc_text(DEFAULT_ROWS).replace("---\n", "---\nticket: T-1\n", 1)
            handle.write(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
        self.commit()
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.chunk()[0], 0)
        self.assertEqual(self.record()["ticket"], "T-1")

    def test_a_failed_run_leaves_no_record(self):
        for run in (self.chunk, self.change):
            self.write("src/a.py", "a = 2\n")
            self.assertEqual(self.change(), 0)
            self.assertTrue(self.record())
            self.write("src/b.py", "b = 2\n")
            self.set_rows([(1, "`src/a.py`")], commit=False)
            run()
            self.assertIsNone(self.record())
            self.git("checkout", "--", ".")

    def test_a_run_without_a_verdict_leaves_no_record(self):
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.change(), 0)
        self.assertTrue(self.record())
        self.assertEqual(self.chunk(9)[0], 2)
        self.assertIsNone(self.record())

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_an_interrupted_run_leaves_no_record(self):
        started = os.path.join(self.outside, "started")
        self.set_config(config([{"id": "long", "run": f"test ! -e {self.outside}/wait || "
                                                      f"{{ touch {started}; sleep 60; }}"}]))
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.change(), 0)
        self.assertTrue(self.record())
        self.write("../outside/wait", "")
        proc = subprocess.Popen([sys.executable, SCRIPT, "--change", "--base", self.head(), "--report", REPORT],
                                cwd=self.repo, env=self.env, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while not os.path.exists(started):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(timeout=20), 2)
        self.assertIsNone(self.record())

    def test_the_other_modes_leave_the_record(self):
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.change(), 0)
        before = self.record()
        self.assertTrue(before)
        self.assertEqual(self.run_script(["--preflight", "--doc", DOC])[0], 0)
        self.assertEqual(self.record(), before)
        self.write("broken", "")
        self.assertEqual(self.run_script(["--all"])[0], 1)
        self.assertEqual(self.record(), before)

    def test_only_free_files_have_no_state(self):  # AC7 of CW-33
        self.write("docs/specs/a.md", "x\n")
        self.assertIsNone(rg.commit_state(self.repo))
        self.assertEqual(self.change(), 0)
        self.assertEqual(self.record(), {"version": 1, "state": None, "all": rg.commit_state(self.repo, every=True),
                                         "mode": "change", "ask": []})
        self.assertRegex(self.record()["all"], "^[0-9a-f]{64}$")

    def test_all_covers_the_free_files_too(self):  # AC8 of CW-33
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.change(), 0)
        only_code = self.record()
        self.assertEqual(only_code["state"], only_code["all"])
        self.write("docs/specs/a.md", "x\n")
        self.assertEqual(self.change(), 0)
        self.assertEqual(self.record()["state"], only_code["state"])
        self.assertNotEqual(self.record()["all"], only_code["all"])

    def test_no_record_when_nothing_changed(self):
        self.write("src/a.py", "a = 2\n")
        self.assertEqual(self.change(), 0)
        self.git("checkout", "--", ".")
        self.write(".claude/workflow/x.txt", "x\n")  # no run judges it
        self.assertEqual(self.change(), 0)
        self.assertIsNone(self.record())

    def test_a_record_that_cannot_be_written(self):
        os.makedirs(os.path.join(self.path, "x"))
        self.write("src/a.py", "a = 2\n")
        result = subprocess.run([sys.executable, SCRIPT, "--change", "--base", self.head(), "--report", REPORT],
                                cwd=self.repo, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0)
        self.assertIn("could not record the pass", result.stderr.decode())


class SpecDirTests(RepoCase):

    CONFIG = ".claude/workflow/project-config.json"

    def test_a_worktree_uses_the_main_checkout(self):
        self.write(self.CONFIG, json.dumps({"specDir": "specs/"}))
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", tree)
        self.assertEqual(rg.spec_dir(tree), "specs")
        self.assertEqual(rg.spec_dir(self.repo), "specs")
        # The first file that exists counts alone.
        self.write(os.path.join(tree, self.CONFIG), json.dumps({"specDir": "own"}))
        self.assertEqual(rg.spec_dir(tree), "own")
        self.write(os.path.join(tree, self.CONFIG), "{}")
        self.assertEqual(rg.spec_dir(tree), "docs/specs")

    def test_defaults(self):
        self.assertEqual(rg.spec_dir(self.repo), "docs/specs")
        for text in ("{", "[]", "{}"):
            self.write(self.CONFIG, text)
            self.assertEqual(rg.spec_dir(self.repo), "docs/specs", text)
        for value in ("", "/abs", ".", "a/..", "..", "../x", 3, None):
            self.write(self.CONFIG, json.dumps({"specDir": value}))
            self.assertEqual(rg.spec_dir(self.repo), "docs/specs", value)


class FreePathsTests(RepoCase):

    def test_the_key_and_its_default(self):  # AC3 of CW-33
        self.assertEqual(rg.load_config(self.repo, "HEAD")["freePaths"], ["docs/specs/**"])
        for value in ([], ["specs/**", "R.md"]):
            self.set_config(config(freePaths=value))
            self.assertEqual(rg.load_config(self.repo, "HEAD")["freePaths"], value)

    def test_a_key_that_is_no_list_of_strings(self):  # AC5 of CW-33
        for value in ("docs/**", [1], None, {}):
            self.set_config(config(freePaths=value))
            self.write("src/a.py", f"a = {value!r}\n")
            for code, _, report in (self.chunk(), self.run_script(["--change", "--base", self.head()])):
                self.assertEqual((code, report["error"]),
                                 (2, "invalid config: freePaths must be a list of strings"), value)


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
        text = ("## Chunks\n\n| Key | Value |\n|---|---|\n| `x` | y |\n\n"
                "| chunk | FILE | Change |\n|---|---|---|\n| 02 | `p/q.md` | c |\nafter\n"
                "| 3 | `ignored.md` | c |\n")
        self.assertEqual(rg.parse_implementation_table(text), [(2, ["p/q.md"])])

    def test_errors(self):
        for text in ("no heading\n", "## Chunks\nno table\n",
                     doc_text([("1, 2", "`a.py`")]), doc_text([(1, "none")]),
                     doc_text([(1, "``")]), doc_text([(1, "`a b.py`")]),
                     doc_text([(1, "`a\\b.py`")])):
            with self.assertRaises(rg.GuardrailError):
                rg.parse_implementation_table(text)

    def test_ac11_a_sample_in_a_code_block_does_not_count(self):
        rows = [(1, "`real.py`"), (2, "`other.py`")]
        table = "| Chunk | File | Change | For |\n|---|---|---|---|\n| 9 | `sample.py` | may change existing tests | x |\n"
        for fence in ("```", "~~~", "````"):
            sample = f"{fence}markdown\n## Chunks\n\n{table}{fence}\n\n"
            indented = f"- a list\n\n  {fence}\n{table}  {fence}\n\n"
            cases = {
                "before the section": doc_text(rows).replace("## Chunks\n", f"{sample}## Chunks\n", 1),
                "inside the section": doc_text(rows).replace("Intro.\n", f"Intro.\n\n{sample}", 1),
                "indented, inside": doc_text(rows).replace("Intro.\n", f"Intro.\n\n{indented}", 1),
            }
            for name, text in cases.items():
                with self.subTest(name, fence=fence):
                    self.assertEqual([(1, ["real.py"]), (2, ["other.py"])], rg.parse_implementation_table(text))
                    self.assertEqual(set(), rg.parse_rewrites(text))

    def test_ac11_only_a_sample_is_no_section_and_no_table(self):
        sample = "```\n## Chunks\n\n| Chunk | File |\n|---|---|\n| 1 | `a.py` |\n```\n"
        for text, message in ((sample, "no '## Chunks' section"), (f"## Chunks\n\n{sample}", "no table")):
            with self.assertRaisesRegex(rg.GuardrailError, message):
                rg.parse_implementation_table(text)

    def test_a_table_in_a_later_section_does_not_count(self):
        with self.assertRaisesRegex(rg.GuardrailError, "no table"):
            rg.parse_implementation_table("## Chunks\nno table\n\n## As-built\n\n| Chunk | File |\n|---|---|\n| 1 | `a.py` |\n")


if __name__ == "__main__":
    unittest.main()
