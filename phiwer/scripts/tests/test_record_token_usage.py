"""Tests for record-token-usage.py: a session that runs several phases counts each response once."""
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "record-token-usage.py"))


class SharedSessionTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tokens-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.project = os.path.join(self.tmp, "cfg", "projects", "p")
        os.makedirs(self.project)

    def respond(self, msg_id, tokens, session="S", agent=None):
        path = os.path.join(self.project, f"{session}.jsonl")
        if agent:
            folder = os.path.join(self.project, session, "subagents")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"agent-{agent}.jsonl")
        line = {"type": "assistant", "message": {"id": msg_id, "model": "m",
                                                 "usage": {"input_tokens": tokens}}}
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

    def test_no_mode_writes_into_a_spec(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        for mode in ("record", "total"):
            with self.subTest(mode):
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    self.run_script("--mode", mode, "--phase", "wf-close", "--artifact", "spec.md")
                self.assertIn("unrecognized arguments: --artifact", failed.exception.stderr)


if __name__ == "__main__":
    unittest.main()
