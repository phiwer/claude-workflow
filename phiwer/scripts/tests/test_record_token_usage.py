"""Tests for record-token-usage.py: a session that runs several phases counts each response once, the verdicts of
the subagents are recorded, and a ticket has one context file, whichever checkout it is recorded from."""
import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "record-token-usage.py"))
MANIFEST = os.path.join(os.path.dirname(SCRIPT), "..", ".claude-plugin", "plugin.json")
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")


class SharedSessionTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tokens-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.project = os.path.join(self.tmp, "cfg", "projects", "p")
        os.makedirs(self.project)

    def respond(self, msg_id, tokens, session="S", agent=None, model="m", report=None):
        path = os.path.join(self.project, f"{session}.jsonl")
        if agent:
            folder = os.path.join(self.project, session, "subagents")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"agent-{agent}.jsonl")
        line = {"type": "assistant", "message": {"id": msg_id, "model": model,
                                                 "usage": {"input_tokens": tokens}}}
        if report:
            line["message"]["content"] = [{"type": "text", "text": report}]
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")

    def run_script(self, *args, ticket="X-1", session="S"):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "cfg"),
                   CLAUDE_CODE_SESSION_ID=session)
        result = subprocess.run([sys.executable, SCRIPT, "--context", f"{ticket}-context.json",
                                 "--ledger-dir", "ledger", "--ticket", ticket] + list(args),
                                cwd=self.tmp, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                encoding="utf-8")
        return result.stdout

    def rows(self, ticket="X-1"):
        with open(os.path.join(self.tmp, "ledger", f"{ticket}.csv"), encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def phases(self, ticket="X-1"):
        return {r["phase"]: int(r["phase_total"]) for r in self.rows(ticket)
                if r["scope"] == "phase"}

    def test_two_phases_in_one_session(self):
        self.respond("a", 1000)
        self.respond("b", 500, agent="one")
        self.run_script("--phase", "wf-build")
        self.respond("c", 200)
        self.respond("d", 50, agent="two")
        self.run_script("--phase", "wf-close")
        self.run_script("--mode", "total")
        self.assertEqual(self.phases(), {"wf-build": 1500, "wf-close": 250,
                                         "ALL_PHASES_TOTAL": 1750})
        close = [r for r in self.rows() if r["phase"] == "wf-close"]
        self.assertEqual([r["subagent_count"] for r in close if r["scope"] == "phase"], ["1"])
        self.assertEqual([r["input_tokens"] for r in close if r["scope"] == "main"], ["200"])
        self.assertEqual([r["dispatches"] for r in close if r["scope"] == "subagent"], ["1"])

    def test_same_phase_again_keeps_its_own_responses(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.respond("b", 200)
        self.run_script("--phase", "wf-close")
        self.run_script("--mode", "total")
        self.assertEqual(self.phases()["ALL_PHASES_TOTAL"], 1200)

    def test_two_tickets_in_one_session(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.respond("b", 200)
        self.run_script("--phase", "wf-design", ticket="X-2")
        self.assertEqual(self.phases("X-2"), {"wf-design": 200})

    def test_separate_sessions(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        self.respond("b", 200, session="T")
        self.run_script("--phase", "wf-close", session="T")
        self.assertEqual(self.phases(), {"wf-build": 1000, "wf-close": 200})

    def test_the_total_is_printed_and_goes_into_the_ledger(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        printed = self.run_script("--mode", "total")
        self.assertIn("| wf-build | 0 | 0 | 1,000 |", printed)
        self.assertIn("**1,000**", printed)
        self.assertEqual(self.phases()["ALL_PHASES_TOTAL"], 1000)

    def test_a_close_that_goes_on_adds_a_total_with_every_phase(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.run_script("--mode", "total")
        self.respond("b", 200, session="T")
        self.run_script("--phase", "wf-close-s2", session="T")
        self.run_script("--mode", "total", session="T")
        totals = [r["phase_total"] for r in self.rows() if r["phase"] == "ALL_PHASES_TOTAL"]
        self.assertEqual(totals, ["1000", "1200"])

    def test_the_model_of_a_phase_is_that_of_its_own_responses(self):
        for msg_id in ("a", "b", "c"):
            self.respond(msg_id, 100, model="opus")
        self.run_script("--phase", "wf-build")
        for _block in range(3):
            self.respond("d", 100, model="haiku")
        self.respond("e", 100, model="sonnet")
        self.respond("f", 100, model="sonnet")
        self.run_script("--phase", "wf-close")
        self.assertEqual({"wf-build": "opus", "wf-close": "sonnet"},
                         {r["phase"]: r["model"] for r in self.rows() if r["scope"] == "phase"})

    def test_every_new_row_names_the_version_of_the_plugin(self):
        with open(MANIFEST, encoding="utf-8") as handle:
            version = json.load(handle)["version"]
        self.respond("a", 1000)
        self.respond("b", 500, agent="one")
        self.run_script("--phase", "wf-close")
        self.run_script("--mode", "total")
        self.assertEqual([(scope, version) for scope in ("phase", "main", "subagent", "phase")],
                         [(r["scope"], r["plugin_version"]) for r in self.rows()])

    def test_rows_from_before_have_no_version(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        path = os.path.join(self.tmp, "ledger", "X-1.csv")
        with open(path, encoding="utf-8", newline="") as handle:
            old = [row[:-1] for row in csv.reader(handle)]
        with open(path, "w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows(old)
        self.run_script("--phase", "wf-close")
        versions = {r["phase"]: r["plugin_version"] for r in self.rows()}
        self.assertEqual("", versions["wf-build"])
        self.assertNotEqual("", versions["wf-close"])

    def test_a_backfilled_session_has_no_version(self):
        """Which plugin a past session ran is not known."""
        self.respond("a", 1000)
        printed = self.run_script("--mode", "detail", "--phase", "wf-build")
        self.assertEqual([""], [r["plugin_version"] for r in csv.DictReader(printed.splitlines())])
        self.assertEqual([""], [r["plugin_version"] for r in self.rows()])

    def test_the_counts_of_the_critics_are_added_up(self):
        self.respond("main", 10)
        self.respond("a", 10, agent="one", report="Findings: 1 Blocker, 2 Major, 3 Minor, 0 Nit")
        self.respond("b", 10, agent="two", report="Findings: 0 Blocker, 4 Major, 0 Minor, 1 Nit")
        self.run_script("--phase", "wf-design")
        self.assertEqual(["Blocker:1;Major:6"],
                         [r["outcomes"] for r in self.rows() if r["scope"] == "subagent"])

    def test_a_critic_that_found_nothing_has_an_outcome(self):
        self.respond("main", 10)
        self.respond("a", 10, agent="one", report="Findings: 0 Blocker, 0 Major, 0 Minor, 0 Nit")
        self.run_script("--phase", "wf-design")
        self.assertEqual(["Blocker:0;Major:0"],
                         [r["outcomes"] for r in self.rows() if r["scope"] == "subagent"])

    def test_no_mode_writes_into_a_spec(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        for mode in ("record", "total"):
            with self.subTest(mode):
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    self.run_script("--mode", mode, "--phase", "wf-close", "--artifact", "spec.md")
                self.assertIn("unrecognized arguments: --artifact", failed.exception.stderr)


class OutcomeTests(unittest.TestCase):
    """The reports as the agents wrote them: as text, or as the input of the tool that hands them back."""

    REPORTS = {
        "DONE": "Status: DONE\nCommit: abc",
        "STOPPED": "**Status:** STOPPED",
        "BLOCKED": "Status: `BLOCKED`",
        "CLEAN": "All criteria are met.\n\n**Verdict:**\nCLEAN",
        "VIOLATIONS": "## Verdict\n\nVIOLATIONS: 2 blocker/major",
        "READY": "**Verdict:** READY. The guesses are small.",
        "GAPS": "## Verdict\n**GAPS.** Chunk 2 is open.",
        "UNCLEAR": "**Verdict**: UNCLEAR",
        "CLEAR": "**Verdict:** **CLEAR**",
        "RENDERED": "Status: RENDERED\nFiles: a.svg",
        "NOT_RENDERED": "Status: NOT_RENDERED",
        "FAILED": "Status: FAILED\nError: no brief",
    }

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("record_token_usage", SCRIPT)
        cls.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.script)

    def outcome(self, *contents):
        return "".join(self.outcomes(*contents))

    def outcomes(self, *contents):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", encoding="utf-8") as handle:
            for content in contents:
                handle.write(json.dumps({"type": "assistant", "message": {"content": content}}) + "\n")
            handle.flush()
            return self.script._breakdown(handle.name)[1]

    def test_each_verdict_is_found(self):
        for expected, report in self.REPORTS.items():
            with self.subTest(expected):
                self.assertEqual(expected, self.outcome([{"type": "text", "text": report}]))
                self.assertEqual(expected, self.outcome(
                    [{"type": "tool_use", "name": "SubagentHandback", "input": {"content": report}}]))

    def test_the_last_verdict_counts(self):
        self.assertEqual("READY", self.outcome([{"type": "text", "text": "**Verdict:** GAPS"}],
                                               [{"type": "text", "text": "**Verdict:** READY"}]))

    def test_the_findings_of_a_critic_are_counted(self):
        for report in ("Findings: 1 Blocker, 2 Major, 3 Minor, 4 Nit", "**Findings:** 1 Blocker, 2 Major, 3 Minor, 4 Nit",
                       "**Blocker**\n\nThe doc says Status: BLOCKED.\n\nFindings: 1 Blocker, 2 Major, 3 Minor, 4 Nit",
                       "Findings: 9 Blocker, 9 Major, 9 Minor, 9 Nit\nFindings: 1 Blocker, 2 Major, 3 Minor, 4 Nit"):
            for content in ({"type": "text", "text": report},
                            {"type": "tool_use", "name": "SubagentHandback", "input": {"content": report}}):
                with self.subTest(content):
                    self.assertEqual({"Blocker": 1, "Major": 2}, self.outcomes([content]))

    def test_the_last_line_in_the_critics_instructions_is_the_one_that_is_read(self):
        with open(os.path.join(os.path.dirname(SCRIPT), "..", "agents", "critic.md"), encoding="utf-8") as handle:
            line = re.findall(r"`(Findings: [^`]+)`", handle.read())[-1]
        self.assertEqual({}, self.outcomes([{"type": "text", "text": line}]))
        self.assertEqual({"Blocker": 7, "Major": 7},
                         self.outcomes([{"type": "text", "text": line.replace("<n>", "7")}]))

    def test_other_text_is_no_verdict(self):
        for text in ("The verdict is open. CLEAN code.", "Status: RENDERED | NOT_RENDERED | FAILED",
                     "Findings: 0 Blocker, 2 Major", "**Verdict:** READYMADE", "Status CLEAN"):
            with self.subTest(text):
                self.assertEqual("", self.outcome([{"type": "text", "text": text}]))


class ContextFileTests(SharedSessionTests):
    """Without --context, every checkout of a repository uses one file in the common git directory. The tests of
    SharedSessionTests run again, here without --context."""

    def setUp(self):
        super().setUp()
        self.main = os.path.join(self.tmp, "main")
        self.tree = os.path.join(self.tmp, "tree")
        self.git(self.tmp, "init", "-q", self.main)
        self.git(self.main, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--allow-empty", "-m", "start")
        self.git(self.main, "worktree", "add", "-q", self.tree)
        self.shared = os.path.join(self.main, ".git", "phiwer-workflow", "X-1-context.json")

    @staticmethod
    def git(cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, env=dict(os.environ, GIT_CONFIG_GLOBAL=GITCONFIG), check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def call(self, *args, cwd=None, session="S", check=True):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "cfg"), CLAUDE_CODE_SESSION_ID=session)
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd or self.main, env=env, check=check,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")

    def run_script(self, *args, ticket="X-1", session="S", cwd=None):
        return self.call("--ledger-dir", os.path.join(self.tmp, "ledger"), "--ticket", ticket, *args,
                         session=session, cwd=cwd).stdout

    def old_file(self, root, name="X-1-context.json"):
        return os.path.join(root, ".claude", "workflow", name)

    def write(self, path, text="{}"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def test_the_worktree_and_the_main_checkout_share_the_file(self):
        self.respond("a", 1000)
        folder = os.path.join(self.tree, "sub")
        os.makedirs(folder)
        self.run_script("--phase", "wf-build", cwd=folder)
        self.assertTrue(os.path.isfile(self.shared))
        self.assertIn("| wf-build | 0 | 0 | 1,000 |", self.run_script("--mode", "total"))

    def test_phases_recorded_with_context_are_in_the_total_and_count_once(self):
        # A session may record one phase with --context and the next without, or the other way round.
        for first, second in ((["--context", self.old_file(self.main)], []),
                              ([], ["--context", self.old_file(self.main)])):
            with self.subTest(first=first):
                self.respond("a", 1000)
                self.run_script("--phase", "wf-build", *first)
                self.respond("b", 200)
                self.run_script("--phase", "wf-close", *second)
                self.run_script("--mode", "total", *second)
                self.assertEqual(self.phases(), {"wf-build": 1000, "wf-close": 200, "ALL_PHASES_TOTAL": 1200})
                shutil.rmtree(os.path.dirname(self.shared))
                shutil.rmtree(os.path.join(self.main, ".claude"))
                shutil.rmtree(os.path.join(self.tmp, "ledger"))
                os.remove(os.path.join(self.project, "S.jsonl"))

    def test_a_total_finds_the_phases_of_the_old_file_before_the_new_folder_exists(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build", "--context", self.old_file(self.main))
        self.assertFalse(os.path.exists(os.path.dirname(self.shared)))
        self.assertIn("| wf-build | 0 | 0 | 1,000 |", self.run_script("--mode", "total"))
        self.assertTrue(os.path.isfile(self.shared))

    def test_outside_git_the_file_is_in_the_workflow_folder(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build", cwd=self.tmp)
        self.assertTrue(os.path.isfile(self.old_file(self.tmp)))

    def test_without_context_a_ticket_is_needed(self):
        for args in (["--phase", "wf-build"], ["--mode", "total"], ["--cleanup"]):
            with self.subTest(args):
                result = self.call(*args, check=False)
                self.assertEqual(2, result.returncode)
                self.assertIn("--ticket", result.stderr)

    def test_cleanup_deletes_the_files_of_the_ticket_only(self):
        mine = [self.shared, self.old_file(self.main), self.old_file(self.tree)]
        kept = [self.shared.replace("X-1", "X-10"), self.old_file(self.main, "X-10-context.json"),
                self.old_file(self.tree, "X-1-pr.md"), self.old_file(self.main, "token-session-S.json"),
                os.path.join(os.path.dirname(self.shared), "token-session-S.json")]
        for path in mine + kept:
            self.write(path)
        printed = self.call("--cleanup", "--ticket", "X-1", cwd=self.tree).stdout
        self.assertEqual([], [path for path in mine if os.path.exists(path)])
        self.assertEqual([], [path for path in kept if not os.path.exists(path)])
        self.assertEqual(3, printed.count("X-1-context.json"))
        self.assertIn("nothing to delete", self.call("--cleanup", "--ticket", "X-1").stdout)

    def test_cleanup_goes_with_no_other_action(self):
        self.write(self.shared)
        for args in (["--phase", "wf-close"], ["--mode", "total"], ["--context", "other.json"]):
            with self.subTest(args):
                self.assertEqual(2, self.call("--cleanup", "--ticket", "X-1", *args, check=False).returncode)
        self.assertTrue(os.path.exists(self.shared))

    def test_a_ticket_cannot_lead_out_of_the_folder(self):
        self.write(os.path.join(self.main, ".git", "X-1-context.json"))
        self.call("--cleanup", "--ticket", "../X-1")
        self.assertTrue(os.path.exists(os.path.join(self.main, ".git", "X-1-context.json")))


if __name__ == "__main__":
    unittest.main()
