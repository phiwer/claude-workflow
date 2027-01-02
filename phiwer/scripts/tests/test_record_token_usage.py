"""Tests for record-token-usage.py: each response of a session counts once, also those after a record, whichever
checkout and branch it is recorded from, and the verdicts of the subagents are recorded."""
import csv
import datetime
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


class TranscriptCase(unittest.TestCase):
    """A folder with transcripts, and the script that runs there."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tokens-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.project = os.path.join(self.tmp, "cfg", "projects", "p")
        os.makedirs(self.project)
        self.minute = 0

    def time(self, minute):
        moment = datetime.datetime(2026, 1, 1) + datetime.timedelta(minutes=minute)
        return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def respond(self, msg_id, tokens, session="S", agent=None, model="m", report=None, at=None, output=0):
        """Add a line of a response: of the main session a minute after the one before, of a subagent at the time
        of the last one. `at` is another time, or "" for none."""
        self.minute += not agent
        path = os.path.join(self.project, f"{session}.jsonl")
        if agent:
            folder = os.path.join(self.project, session, "subagents")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"agent-{agent}.jsonl")
        line = {"type": "assistant", "message": {"id": msg_id, "model": model,
                                                 "usage": {"input_tokens": tokens, "output_tokens": output}}}
        at = self.time(self.minute) if at is None else at
        if at:
            line["timestamp"] = at
        if report:
            line["message"]["content"] = [{"type": "text", "text": report}]
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")

    def run_script(self, *args, ticket="X-1", session="S", cwd=None):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "cfg"),
                   CLAUDE_CODE_SESSION_ID=session)
        self.result = subprocess.run([sys.executable, SCRIPT, "--ledger-dir", "ledger", "--ticket", ticket]
                                     + list(args),
                                     cwd=cwd or self.tmp, env=env, check=True, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, encoding="utf-8")
        return self.result.stdout

    def rows(self, ticket="X-1", root=None):
        path = os.path.join(root or self.tmp, "ledger", f"{ticket}.csv")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def phases(self, ticket="X-1", root=None):
        return {r["phase"]: int(r["phase_total"]) for r in self.rows(ticket, root)
                if r["scope"] == "phase"}


class SharedSessionTests(TranscriptCase):

    def test_two_phases_in_one_session(self):
        self.respond("a", 1000)
        self.respond("b", 500, agent="one")
        self.run_script("--phase", "wf-build")
        self.respond("c", 200)
        self.respond("d", 50, agent="two")
        self.run_script("--phase", "wf-close")
        self.assertIn("**1,750**", self.run_script("--mode", "total"))
        self.assertEqual(self.phases(), {"wf-build": 1500, "wf-close": 250})
        close = [r for r in self.rows() if r["phase"] == "wf-close"]
        self.assertEqual([r["subagent_count"] for r in close if r["scope"] == "phase"], ["1"])
        self.assertEqual([r["input_tokens"] for r in close if r["scope"] == "main"], ["200"])
        self.assertEqual([r["dispatches"] for r in close if r["scope"] == "subagent"], ["1"])

    def test_same_phase_again_keeps_its_own_responses(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.respond("b", 200)
        self.run_script("--phase", "wf-close")
        self.assertEqual(["1000", "200"], [r["phase_total"] for r in self.rows() if r["scope"] == "phase"])
        self.assertIn("| wf-close | 0 | 0 | 1,200 |", self.run_script("--mode", "total"))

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

    def test_the_total_has_a_line_for_each_phase_and_writes_nothing(self):
        self.respond("a", 1000, output=7)
        self.respond("b", 30, agent="one", output=3)
        self.run_script("--phase", "wf-build")
        path = os.path.join(self.tmp, "ledger", "X-1.csv")
        with open(path, "a", encoding="utf-8", newline="") as handle:
            # An earlier version wrote the total, and before that phase rows without a scope.
            handle.write("t,X-1,ALL_PHASES_TOTAL,u,,,,,5000,phase\r\nt,X-1,wf-design,u,m,300,100,2,400\r\n")
        self.respond("c", 200, session="T")
        self.run_script("--phase", "wf-build", session="T")
        with open(path, encoding="utf-8") as handle:
            before = handle.read()
        printed = self.run_script("--mode", "total")
        self.assertEqual(["| wf-build | 1 | 10 | 1,240 |", "| wf-design | 2 | 0 | 400 |",
                          "| **grand total** |  | **10** | **1,640** |"], printed.splitlines()[4:7])
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(before, handle.read())

    def test_a_total_without_a_ledger_says_so(self):
        self.assertEqual("", self.run_script("--mode", "total"))
        self.assertIn("no per-phase usage", self.result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ledger")))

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
        self.assertEqual([(scope, version) for scope in ("phase", "main", "subagent")],
                         [(r["scope"], r["plugin_version"]) for r in self.rows()])

    def test_rows_from_before_have_no_version(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        path = os.path.join(self.tmp, "ledger", "X-1.csv")
        with open(path, encoding="utf-8", newline="") as handle:
            old = [row[:-3] for row in csv.reader(handle)]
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


class CountedUntilTests(TranscriptCase):
    """A record starts where the last one of its session ended, and adds what came after that of other sessions."""

    def recount(self, session="S"):
        """The tokens of all rows of a session, as (phase rows, detail rows)."""
        rows = [r for name in sorted(os.listdir(os.path.join(self.tmp, "ledger")))
                for r in self.rows(name[:-len(".csv")]) if r["session"] == session]
        return (sum(int(r["phase_total"]) for r in rows if r["scope"] == "phase"),
                sum(int(r["input_tokens"]) for r in rows if r["scope"] != "phase"))

    def test_every_row_has_the_session_and_the_time_of_the_last_response(self):
        self.respond("a", 1000)
        self.respond("b", 500, agent="one")
        self.respond("c", 10)
        self.respond("c", 10)
        self.run_script("--phase", "wf-build")
        self.assertEqual([("S", self.time(2))] * 3, [(r["session"], r["counted_until"]) for r in self.rows()])

    def test_the_next_record_has_only_what_came_after(self):
        for phase, ticket in (("wf-close", "X-1"), ("wf-design", "X-2"), ("wf-build", "X-1")):
            with self.subTest(phase=phase, ticket=ticket):
                self.respond("a", 1000)
                self.respond("b", 10)
                self.run_script("--phase", "wf-build")
                self.respond("b", 10)  # a later line of the same response
                self.respond("c", 200)
                self.run_script("--phase", phase, ticket=ticket)
                self.assertEqual((1210, 1210), self.recount())
                self.assertEqual("200", self.rows(ticket)[-1]["input_tokens"])
                shutil.rmtree(os.path.join(self.tmp, "ledger"))
                os.remove(os.path.join(self.project, "S.jsonl"))

    def test_a_record_without_new_responses_keeps_the_time(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        self.run_script("--phase", "wf-close")
        self.assertEqual([("wf-close", "0", "S", self.time(1))],
                         [(r["phase"], r["phase_total"], r["session"], r["counted_until"])
                          for r in self.rows() if r["phase"] == "wf-close"])

    def test_a_line_without_a_time_has_that_of_the_line_before(self):
        self.respond("a", 1000)
        self.respond("b", 10, at="")
        self.run_script("--phase", "wf-build")
        self.respond("c", 200)
        self.run_script("--phase", "wf-close")
        self.assertEqual({"wf-build": 1010, "wf-close": 200}, self.phases())
        self.assertEqual(self.time(1), self.rows()[0]["counted_until"])

    def test_what_a_subagent_does_after_the_last_main_response_is_for_the_next_record(self):
        self.respond("a", 1000)
        self.respond("b", 10, agent="one", at=self.time(0))
        self.respond("c", 20, agent="one", at=self.time(2), report="Status: DONE")
        self.respond("d", 40, agent="two", at=self.time(2))
        self.run_script("--phase", "wf-build")
        self.minute = 4
        self.respond("e", 200)
        self.run_script("--phase", "wf-close")
        self.assertEqual({"wf-build": 1010, "wf-close": 260}, self.phases())
        self.assertEqual([("1", ""), ("1", "DONE:1")],
                         [(r["dispatches"], r["outcomes"]) for r in self.rows() if r["scope"] == "subagent"])
        self.assertEqual(["1", "1"], [r["subagent_count"] for r in self.rows() if r["scope"] == "phase"])
        self.assertEqual((1270, 1270), self.recount())

    def test_a_verdict_in_a_later_line_of_a_counted_response_is_kept(self):
        self.respond("a", 1000, agent="one", at=self.time(1))
        self.respond("b", 10, at=self.time(1))
        self.run_script("--phase", "wf-build")
        self.respond("a", 1000, agent="one", report="Status: DONE", at=self.time(2))
        self.respond("c", 200, at=self.time(3))
        self.run_script("--phase", "wf-close")
        self.assertEqual([("1", "", "1000"), ("0", "DONE:1", "0")],
                         [(r["dispatches"], r["outcomes"], r["input_tokens"])
                          for r in self.rows() if r["scope"] == "subagent"])

    def test_the_end_of_an_earlier_session_becomes_a_tail(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("b", 200, model="n")
        self.respond("c", 30, agent="one", report="Status: DONE", at=self.time(3))
        self.respond("d", 5, session="T")
        printed = self.run_script("--phase", "wf-build", session="T")
        self.assertEqual({"wf-design": 1000, "wf-build": 5, "wf-design-tail": 230}, self.phases())
        tail = [r for r in self.rows() if r["phase"] == "wf-design-tail"]
        self.assertEqual(["phase", "main", "subagent"], [r["scope"] for r in tail])
        design = self.rows()[0]
        for row in tail:
            self.assertEqual((self.time(3), self.time(3), "S", design["user"], design["plugin_version"]),
                             (row["timestamp"], row["counted_until"], row["session"], row["user"],
                              row["plugin_version"]))
        self.assertEqual(("n", "200", "30", "1"), (tail[0]["model"], tail[0]["main_total"],
                                                   tail[0]["subagent_total"], tail[0]["subagent_count"]))
        self.assertTrue(printed.endswith("\ntoken-usage: added wf-design-tail of X-1 to ledger/X-1.csv\n"))
        self.assertEqual((1230, 1230), self.recount())

    def test_a_tail_grows_under_one_name(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("z", 5, session="T")
        for msg_id in ("b", "c"):
            self.respond(msg_id, 200)
            self.run_script("--phase", "wf-build", session="T")
            self.assertNotIn("tail", self.run_script("--phase", "wf-build", session="T"))
        self.assertEqual(["200", "200"], [r["phase_total"] for r in self.rows()
                                          if r["phase"] == "wf-design-tail" and r["scope"] == "phase"])
        self.assertEqual({"wf-design", "wf-build", "wf-design-tail"}, set(self.phases()))
        self.assertIn("| wf-design-tail | 0 | 0 | 400 |", self.run_script("--mode", "total"))

    def test_the_end_of_another_ticket_goes_into_its_own_file(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.respond("b", 200)
        self.respond("c", 5, session="T")
        printed = self.run_script("--phase", "wf-design", ticket="X-2", session="T")
        self.assertIn("token-usage: added wf-close-tail of X-1 to ledger/X-1.csv\n", printed)
        self.assertEqual({"wf-close": 1000, "wf-close-tail": 200}, self.phases())
        self.assertEqual({"wf-design": 5}, self.phases("X-2"))

    def test_the_tail_belongs_to_the_last_row_of_the_session(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-close")
        self.run_script("--phase", "wf-design", ticket="X-2")  # nothing new, so with the same time
        self.respond("b", 200)
        self.respond("c", 5, session="T")
        self.run_script("--phase", "wf-build", ticket="X-3", session="T")
        self.assertEqual({"wf-close": 1000}, self.phases())
        self.assertEqual({"wf-design": 0, "wf-design-tail": 200}, self.phases("X-2"))

    def test_what_comes_after_the_start_of_the_script_is_for_the_next_tail(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("b", 200)
        later = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        self.respond("c", 30, at=later.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        self.respond("d", 5, session="T")
        self.run_script("--phase", "wf-build", session="T")
        self.assertEqual(200, self.phases()["wf-design-tail"])
        self.assertEqual(self.time(2), self.rows()[-1]["counted_until"])

    def test_no_tails_when_told_so(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("b", 200)
        self.respond("c", 5, session="T")
        self.run_script("--phase", "wf-discover", "--no-tails", session="T")
        self.assertEqual({"wf-design": 1000, "wf-discover": 5}, self.phases())

    def test_no_tail_without_a_transcript_or_anything_new(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("b", 200, session="U")
        self.run_script("--phase", "wf-build", session="U")
        os.remove(os.path.join(self.project, "U.jsonl"))
        self.respond("c", 5, session="T")
        printed = self.run_script("--phase", "wf-close", session="T")
        self.assertNotIn("tail", printed + self.result.stderr)
        self.assertEqual({"wf-design": 1000, "wf-build": 200, "wf-close": 5}, self.phases())

    def test_a_tail_that_fails_does_not_stop_the_record(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design")
        self.respond("u", 7, session="U")
        self.run_script("--phase", "wf-design", session="U", ticket="X-2")
        self.respond("b", 200)
        self.respond("v", 9, session="U")
        ledger = os.path.join(self.tmp, "ledger", "X-1.csv")
        os.chmod(ledger, 0o444)
        self.respond("c", 5, session="T")
        printed = self.run_script("--phase", "wf-build", session="T", ticket="X-3")
        if os.access(ledger, os.W_OK):
            self.skipTest("root may write everywhere")
        self.assertIn("X-1.csv", self.result.stderr)
        self.assertNotIn("of X-1", printed)
        self.assertEqual({"wf-build": 5}, self.phases("X-3"))
        self.assertEqual({"wf-design": 7, "wf-design-tail": 9}, self.phases("X-2"))

    def test_rows_that_name_no_session_are_ignored(self):
        self.respond("a", 1000)
        self.run_script("--mode", "detail", "--phase", "wf-build")
        self.assertEqual([("", "")], [(r["session"], r["counted_until"]) for r in self.rows()])
        with open(os.path.join(self.tmp, "ledger", "X-1.csv"), "a", encoding="utf-8") as handle:
            handle.write("<<<<<<< HEAD\nt,X-1,wf-build,u,m,1,0,0,1,phase\n,,,phase,\n")
        self.run_script("--phase", "wf-build")
        self.assertEqual("1000", self.rows()[-1]["input_tokens"])

    def test_no_mode_writes_another_file(self):
        self.respond("a", 1000)
        for args in (["--phase", "wf-build"], ["--mode", "total"], ["--mode", "detail", "--phase", "wf-build"]):
            self.run_script(*args)
        found = [name for _root, _dirs, names in os.walk(self.tmp) for name in names]
        self.assertEqual(["S.jsonl", "X-1.csv"], sorted(found))

    def test_without_a_ledger_the_whole_session_is_printed(self):
        self.respond("a", 1000)
        self.run_script("--phase", "wf-build")
        self.respond("b", 200)
        self.respond("c", 30, agent="one", at=self.time(5))
        before = self.rows()
        self.assertIn("**1,230**", self.run_script("--phase", "wf-build", "--ledger-dir", ""))
        self.assertEqual(before, self.rows())

    def test_each_mode_names_what_it_needs(self):
        for args, needed in ((["--phase", "", "--mode", "record"], "--phase and --ticket"),
                             (["--phase", "wf-build", "--ticket", ""], "--phase and --ticket"),
                             (["--mode", "total", "--ticket", ""], "--ticket and --ledger-dir"),
                             (["--mode", "total", "--ledger-dir", ""], "--ticket and --ledger-dir"),
                             (["--phase", "a", "--context", "c.json"], "unrecognized arguments: --context"),
                             (["--cleanup"], "unrecognized arguments: --cleanup")):
            with self.subTest(args):
                with self.assertRaises(subprocess.CalledProcessError) as failed:
                    self.run_script(*args)
                self.assertEqual(2, failed.exception.returncode)
                self.assertIn(needed, failed.exception.stderr)


class BranchTests(TranscriptCase):
    """What another worktree or branch has counted is not counted again."""

    def setUp(self):
        super().setUp()
        self.main = os.path.join(self.tmp, "main")
        self.tree = os.path.join(self.tmp, "tree")
        self.git(self.tmp, "init", "-q", "-b", "main", self.main)
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                           # Settings of a user that change what git grep prints.
                           ("grep.lineNumber", "true"), ("grep.column", "true"), ("color.ui", "always"),
                           ("grep.patternType", "fixed")):
            self.git(self.main, "config", key, value)
        self.respond("a", 1000)
        self.run_script("--phase", "wf-design", cwd=self.main)
        self.commit(self.main)
        self.git(self.main, "branch", "other")

    @staticmethod
    def git(cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, env=dict(os.environ, GIT_CONFIG_GLOBAL=GITCONFIG), check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8").stdout

    def commit(self, root):
        self.git(root, "add", "-A")
        self.git(root, "commit", "-q", "-m", "ledger")

    def test_after_a_switch_of_branch_nothing_is_counted_again(self):
        self.respond("b", 200)
        self.run_script("--phase", "wf-build", cwd=self.main)
        self.commit(self.main)
        self.git(self.main, "switch", "-q", "other")
        self.respond("c", 30)
        self.run_script("--phase", "wf-close", cwd=self.main)
        self.assertEqual({"wf-design": 1000, "wf-close": 30}, self.phases(root=self.main))

    def test_two_branches_do_not_add_the_same_tail(self):
        self.respond("b", 200)
        self.respond("t", 5, session="T")
        self.run_script("--phase", "wf-build", session="T", cwd=self.main)
        self.assertIn("wf-design-tail", self.phases(root=self.main))
        self.commit(self.main)
        self.git(self.main, "switch", "-q", "other")
        self.respond("u", 7, session="U")
        self.run_script("--phase", "wf-build", session="U", cwd=self.main)
        self.assertEqual({"wf-design": 1000, "wf-build": 7}, self.phases(root=self.main))

    def test_a_row_that_stands_only_in_another_worktree_counts(self):
        self.git(self.main, "worktree", "add", "-q", self.tree, "other")
        self.respond("b", 200)
        self.run_script("--phase", "wf-build", cwd=self.tree)
        self.respond("c", 30)
        self.run_script("--phase", "wf-close", cwd=self.main)
        self.assertEqual({"wf-design": 1000, "wf-close": 30}, self.phases(root=self.main))

    def test_a_row_that_stands_only_in_a_remote_branch_counts(self):
        self.respond("b", 200)
        self.run_script("--phase", "wf-build", cwd=self.main)
        self.commit(self.main)
        commit = self.git(self.main, "rev-parse", "HEAD").strip()
        self.git(self.main, "reset", "-q", "--hard", "HEAD~1")
        self.git(self.main, "update-ref", "refs/remotes/origin/gone", commit)
        self.respond("c", 30)
        self.run_script("--phase", "wf-close", cwd=self.main)
        self.assertEqual({"wf-design": 1000, "wf-close": 30}, self.phases(root=self.main))

    def test_no_tail_for_a_ticket_without_a_ledger_in_this_checkout(self):
        self.run_script("--phase", "wf-build", ticket="X-2", cwd=self.main)
        self.respond("b", 200)
        self.run_script("--phase", "wf-build", ticket="X-2", cwd=self.main)
        self.commit(self.main)
        self.git(self.main, "switch", "-q", "other")
        self.respond("c", 30)
        self.respond("t", 5, session="T")
        printed = self.run_script("--phase", "wf-build", ticket="X-3", session="T", cwd=self.main)
        self.assertNotIn("tail", printed + self.result.stderr)
        self.assertEqual({"wf-design": 1000}, self.phases(root=self.main))
        self.assertEqual([], self.rows("X-2", self.main))

    def test_a_failed_lookup_keeps_the_record_and_adds_no_tail(self):
        self.git(self.main, "update-ref", "refs/heads/broken", "HEAD")
        with open(os.path.join(self.main, ".git", "refs", "heads", "broken"), "w", encoding="utf-8") as handle:
            handle.write("1" * 40 + "\n")
        self.respond("b", 200)
        self.respond("t", 5, session="T")
        self.run_script("--phase", "wf-build", session="T", cwd=self.main)
        self.assertIn("no tails are added", self.result.stderr)
        self.assertEqual({"wf-design": 1000, "wf-build": 5}, self.phases(root=self.main))
        self.run_script("--phase", "wf-close", cwd=self.main)
        self.assertEqual(200, self.phases(root=self.main)["wf-close"])

    def test_a_failed_lookup_in_the_branches_still_reads_the_worktrees(self):
        self.git(self.main, "worktree", "add", "-q", self.tree, "other")
        self.respond("b", 200)
        self.run_script("--phase", "wf-build", cwd=self.tree)
        with open(os.path.join(self.main, ".git", "refs", "heads", "broken"), "w", encoding="utf-8") as handle:
            handle.write("1" * 40 + "\n")
        self.respond("c", 30)
        self.run_script("--phase", "wf-close", cwd=self.main)
        self.assertIn("no tails are added", self.result.stderr)
        self.assertEqual(30, self.phases(root=self.main)["wf-close"])

    def test_branches_without_a_ledger_are_no_failure(self):
        self.git(self.main, "rm", "-q", "-r", "ledger")
        self.git(self.main, "commit", "-q", "--amend", "--allow-empty", "-m", "none")
        self.git(self.main, "branch", "-f", "other")
        self.run_script("--phase", "wf-build", cwd=self.main)
        self.assertEqual("", self.result.stderr)
        self.assertEqual({"wf-build": 1000}, self.phases(root=self.main))

    def test_a_repository_without_a_commit_or_a_ledger_folder(self):
        fresh = os.path.join(self.tmp, "fresh")
        self.git(self.tmp, "init", "-q", fresh)
        self.run_script("--phase", "wf-build", cwd=fresh)
        self.assertEqual("", self.result.stderr)
        self.assertEqual({"wf-build": 1000}, self.phases(root=fresh))


if __name__ == "__main__":
    unittest.main()
