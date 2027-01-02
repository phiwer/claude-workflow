"""Tests for ledger-report.py: what a ticket's ledger says that ran, against what the plugin states."""
import csv
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(SCRIPTS, "ledger-report.py")
HEADER = ("timestamp", "ticket", "phase", "user", "model", "main_total", "subagent_total", "subagent_count",
          "phase_total", "scope", "agent_type", "effort", "dispatches", "outcomes", "plugin_version")
OPUS, SONNET, HAIKU = "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"


def load():
    spec = importlib.util.spec_from_file_location("ledger_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(phase, model, version="7.1.0"):
    return {"phase": phase, "model": model, "scope": "main", "plugin_version": version}


def agent(phase, name, model, dispatches=1, outcomes=""):
    return {"phase": phase, "model": model, "scope": "subagent", "agent_type": name, "dispatches": dispatches,
            "outcomes": outcomes, "plugin_version": "7.1.0"}


# A ticket that ran as the plugin says.
DESIGN = [main("wf-design", OPUS), agent("wf-design", "phiwer:researcher", SONNET, 2),
          agent("wf-design", "phiwer:goldfish", SONNET, 2, "GAPS:1;READY:1"),
          agent("wf-design", "phiwer:critic", OPUS, 2, "Blocker:0;Major:3")]
BUILD = [main("wf-build", SONNET), agent("wf-build", "phiwer:implementer", SONNET, 3, "DONE:3"),
         agent("wf-build", "phiwer:code-reviewer", OPUS, 1, "CLEAN:1"), agent("wf-build", "general-purpose", HAIKU)]


class LedgerReportTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ledger-report-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def report(self, rows, ticket="X-1"):
        with open(os.path.join(self.tmp, f"{ticket}.csv"), "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, HEADER)
            writer.writeheader()
            writer.writerows(rows)
        return self.run_script(ticket)

    def run_script(self, *tickets, code=0):
        result = subprocess.run([sys.executable, SCRIPT, *tickets, "--ledger-dir", self.tmp], check=False,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        self.assertEqual((code, ""), (result.returncode, result.stderr))
        return result.stdout.splitlines()

    def differs(self, rows):
        return [line[len("differs: "):] for line in self.report(rows) if line.startswith("differs: ")]

    def test_a_ticket_that_ran_as_the_plugin_says(self):
        lines = self.report(DESIGN + BUILD)
        self.assertEqual("ticket: X-1", lines[0])
        self.assertRegex(lines[1], r"^ran: plugin 7\.1\.0, compared with what \d+\.\d+\.\d+ says$")
        self.assertEqual([f"ran: wf-design on {OPUS}",
                          f"ran: wf-design: 2 phiwer:researcher on {SONNET}",
                          f"ran: wf-design: 2 phiwer:goldfish on {SONNET}: GAPS:1;READY:1",
                          f"ran: wf-design: 2 phiwer:critic on {OPUS}: Blocker:0;Major:3",
                          f"ran: wf-build on {SONNET}",
                          f"ran: wf-build: 3 phiwer:implementer on {SONNET}: DONE:3",
                          f"ran: wf-build: 1 phiwer:code-reviewer on {OPUS}: CLEAN:1",
                          f"ran: wf-build: 1 general-purpose on {HAIKU}",
                          "differs: none"], lines[2:])

    def test_the_model_of_a_phase(self):
        self.assertEqual([f"wf-build-s2 on {OPUS}, not sonnet (hooks/register.ts)"],
                         self.differs(DESIGN + BUILD + [main("wf-build-s2", OPUS)]))

    def test_a_small_ticket_runs_in_the_design_command(self):
        self.assertEqual(["none"], self.differs([main("small", OPUS)]))
        self.assertEqual([f"small on {SONNET}, not opus (hooks/register.ts)"], self.differs([main("small", SONNET)]))

    def test_the_model_of_an_agent(self):
        rows = DESIGN + [agent("wf-design", "phiwer:goldfish", OPUS, 1, "READY:1")]
        self.assertEqual([f"phiwer:goldfish on {OPUS}, not sonnet (agents/goldfish.md)"], self.differs(rows))

    def test_the_model_of_an_implementer_can_come_from_the_spec(self):
        rows = [main("wf-build", SONNET), agent("wf-build", "phiwer:implementer", OPUS, 1, "DONE:1")]
        self.assertEqual([f"phiwer:implementer on {OPUS}, not sonnet (agents/implementer.md), unless the spec names it"],
                         self.differs(rows))

    def test_a_design_without_a_researcher(self):
        self.assertEqual(["wf-design without a phiwer:researcher"], self.differs([main("wf-design", OPUS)]))
        # One in a later session of the design is enough.
        self.assertEqual(["none"], self.differs([main("wf-design", OPUS), main("wf-design-s2", OPUS),
                                                 agent("wf-design-s2", "phiwer:researcher", SONNET)]))

    def test_dispatches_without_an_outcome(self):
        rows = DESIGN[:2] + [agent("wf-design", "phiwer:goldfish", SONNET, 3, "READY:1"),
                             agent("wf-design", "phiwer:critic", OPUS, 2)]
        self.assertEqual(["2 of 3 phiwer:goldfish without an outcome", "2 of 2 phiwer:critic without an outcome"],
                         self.differs(rows))

    def test_an_outcome_in_a_later_record_counts(self):
        # A tail belongs to its phase, and a subagent can report after the record that has its dispatch.
        rows = DESIGN[:2] + [agent("wf-design", "phiwer:goldfish", SONNET, 1),
                             agent("wf-design-tail", "phiwer:goldfish", SONNET, 0, "READY:1")]
        self.assertEqual(["none"], self.differs(rows))
        self.assertIn(f"ran: wf-design: 1 phiwer:goldfish on {SONNET}: READY:1", self.report(rows))

    def test_the_tests_after_a_review_run_on_a_cheap_model(self):
        for phase in ("wf-build", "wf-close"):
            reviewed = [main(phase, SONNET), agent(phase, "phiwer:code-reviewer", OPUS, 1, "CLEAN:1")]
            expected = f"{phase} without a subagent on haiku for the tests (skills/{phase}/SKILL.md)"
            with self.subTest(phase):
                self.assertEqual([expected], self.differs(reviewed))
                self.assertEqual([expected], self.differs(reviewed + [agent(phase, "general-purpose", SONNET)]))
                # These have a model of their own, and run no tests.
                self.assertEqual([expected], self.differs(reviewed + [agent(phase, "web-fetch", HAIKU)]))
                self.assertEqual(["none"], self.differs([main(phase, SONNET)]))

    def test_rows_of_earlier_versions(self):
        # Without detail rows only the model of the phase is known, and the old total is no phase.
        rows = [{"phase": "wf-design", "model": OPUS}, {"phase": "wf-build"},
                {"phase": "ALL_PHASES_TOTAL", "scope": "phase"}]
        self.assertEqual([f"ran: wf-design on {OPUS}, no details recorded",
                          "ran: wf-build on an unknown model, no details recorded", "differs: none"],
                         self.report(rows)[2:])
        self.assertRegex(self.report(rows)[1], "^ran: plugin version not recorded, compared")

    def test_a_response_without_a_real_model_is_no_model(self):
        self.assertEqual(["none"], self.differs(DESIGN + [main("wf-design", "<synthetic>")]))

    def test_several_tickets_and_one_without_a_ledger(self):
        self.report(DESIGN)
        lines = self.run_script("X-1", "X-2")
        self.assertEqual(["ticket: X-2", "ran: no ledger", "differs: not checked: no ledger"], lines[-3:])
        self.assertIn("ticket: X-1", lines)

    def test_what_the_plugin_states_is_found(self):
        # A statement that moves or is worded otherwise would silently end its check.
        plugin = load().stated()
        self.assertEqual({"wf-discover": "opus", "wf-design": "opus", "wf-build": "sonnet", "wf-close": "sonnet"},
                         plugin.phases)
        self.assertEqual({"wf-build": "haiku", "wf-close": "haiku"}, plugin.runners)
        files = {name[:-len(".md")] for name in os.listdir(os.path.join(SCRIPTS, "..", "agents"))}
        self.assertEqual(files, set(plugin.agents))
        self.assertTrue(all(model for model, _ in plugin.agents.values()))
        self.assertEqual({"researcher"}, {name for name, (_, reports) in plugin.agents.items() if not reports})


if __name__ == "__main__":
    unittest.main()
