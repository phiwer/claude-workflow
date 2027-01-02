"""Tests for check-rule-coverage.py.

Run with: python3 -m unittest discover -s phiwer/scripts/tests

Cases run the script as a subprocess in a temporary git repository, from its root. The script's
file name has a hyphen, so it is loaded with importlib for the direct glob-matcher test.
"""
import importlib.util
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
SCRIPT = os.path.abspath(os.path.join(HERE, "..", "check-rule-coverage.py"))
LIST_ADRS = os.path.abspath(os.path.join(HERE, "..", "list-adrs.py"))
GUARDRAILS = os.path.abspath(os.path.join(HERE, "..", "run-guardrails.py"))
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


crc = _load("check_rule_coverage", SCRIPT)
rg = _load("run_guardrails_for_coverage", GUARDRAILS)

CONFIG = ".claude/guardrails.json"


class CoverageCase(unittest.TestCase):
    """A temporary git repository with a CLAUDE.md and one rules file."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="coverage-test-")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.env = dict(os.environ)
        self.env.update({"GIT_CONFIG_GLOBAL": GITCONFIG, "GIT_CONFIG_NOSYSTEM": "1"})
        subprocess.run(["git", "init", "-q"], cwd=self.repo, env=self.env, check=True)
        self.write("CLAUDE.md", "# Rules\n\n- [ARCH-1] Domain has no framework imports.\n"
                                "- Use tabs (TRA-1475).\n")
        self.write(".claude/rules/architecture-rules.md",
                   "# Architecture\n\n- [ARCH-2] Aggregates reference others by id only.\n"
                   "1. [TEST-1] Tests name the behaviour.\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)

    def set_config(self, checks, **extra):
        data = {"version": 1, "checks": checks}
        data.update(extra)
        self.write(CONFIG, json.dumps(data))

    def run_script(self):
        result = subprocess.run([sys.executable, SCRIPT, "--rules", "CLAUDE.md",
                                 ".claude/rules/*.md", "--config", CONFIG],
                                cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=60)
        return result.returncode, result.stdout.decode(), result.stderr.decode()

    def rows(self, out):
        """{rule id: (text, enforced by)} from the printed table."""
        rows = {}
        for line in out.splitlines():
            if line.startswith("| ") and not line.startswith("| Rule "):
                cells = [c.strip() for c in line.strip("|").split(" | ")]
                rows[cells[0]] = (cells[1], cells[2])
        return rows


class ProseRuleTests(CoverageCase):

    def test_mapped_and_prose_only(self):
        self.set_config([{"id": "arch", "run": "true", "rules": ["ARCH-1"]},
                         {"id": "unit", "run": "true", "rules": ["ARCH-1", "TEST-1"]}])
        code, out, err = self.run_script()
        self.assertEqual(code, 0, out + err)
        rows = self.rows(out)
        self.assertEqual(rows["ARCH-1"], ("Domain has no framework imports.", "arch, unit"))
        self.assertEqual(rows["ARCH-2"][1], "prose only")
        self.assertEqual(rows["TEST-1"], ("Tests name the behaviour.", "unit"))
        self.assertEqual(list(rows), ["ARCH-1", "ARCH-2", "TEST-1"])
        self.assertEqual(out.splitlines()[0], "| Rule | Text | Enforced by |")
        self.assertNotIn("Stale mappings:", out)

    def test_ticket_tag_is_not_a_rule(self):
        self.set_config([])
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        self.assertNotIn("TRA-1475", out)

    def test_unknown_id(self):
        self.set_config([{"id": "arch", "run": "true", "rules": ["ARCH-9"]}])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("Stale mappings:", out)
        self.assertIn("- arch: ARCH-9 (unknown id)", out)

    def test_id_defined_only_in_unpassed_file_is_unknown(self):
        self.write("docs/other.md", "- [ARCH-7] Elsewhere.\n")
        self.set_config([{"id": "arch", "run": "true", "rules": ["ARCH-7"]}])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("- arch: ARCH-7 (unknown id)", out)

    def test_no_config(self):
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertEqual(set(rows), {"ARCH-1", "ARCH-2", "TEST-1"})
        self.assertTrue(all(enforced == "prose only" for _, enforced in rows.values()))

    def test_duplicate_id(self):
        self.write(".claude/rules/test-rules.md", "- [ARCH-1] Again.\n")
        self.set_config([])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("- duplicate id: ARCH-1 (CLAUDE.md, .claude/rules/test-rules.md)", out)

    def test_fenced_code_block_is_not_a_rule(self):
        self.write("CLAUDE.md", "# Rules\n\n```\n- [ARCH-5] Example only.\n```\n"
                                "~~~md\n* [ARCH-6] Also example.\n~~~\n- [ARCH-1] Real.\n")
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertIn("ARCH-1", rows)
        self.assertNotIn("ARCH-5", rows)
        self.assertNotIn("ARCH-6", rows)

    def test_numbered_and_indented_items(self):
        self.write("CLAUDE.md", "1) [NUM-1] Numbered with paren.\n  + [NUM-2] Indented plus.\n"
                                "[NUM-3] Not a list item.\n- [num-4] Lower case.\n")
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertIn("NUM-1", rows)
        self.assertIn("NUM-2", rows)
        self.assertIn("TEST-1", rows)
        self.assertNotIn("NUM-3", rows)
        self.assertNotIn("num-4", rows)


class RuleFileTests(CoverageCase):

    def adr(self, name, text):
        self.write(f"docs/adr/{name}", text)

    def test_adr_mapped_and_prose_only(self):
        self.adr("0001-ports.md", "# 1. Ports and adapters\n\nBody.\n")
        self.adr("0002-ids.md", "# 2. Reference by id\n")
        self.adr("README.txt", "not a rule\n")
        self.set_config([{"id": "arch", "run": "true", "rules": ["docs/adr/0001-ports.md"]}],
                        ruleFiles=["docs/adr/*.md"])
        code, out, err = self.run_script()
        self.assertEqual(code, 0, out + err)
        rows = self.rows(out)
        self.assertEqual(rows["docs/adr/0001-ports.md"], ("1. Ports and adapters", "arch"))
        self.assertEqual(rows["docs/adr/0002-ids.md"], ("2. Reference by id", "prose only"))
        self.assertNotIn("docs/adr/README.txt", rows)

    def test_title_falls_back_to_file_name_and_skips_frontmatter(self):
        self.adr("0003-x.md", "---\ntitle: t\n---\nno heading\n")
        self.adr("0004-y.md", "---\n# not a title\n---\n# Real title\n")
        self.set_config([], ruleFiles=["docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertEqual(rows["docs/adr/0003-x.md"][0], "0003-x.md")
        self.assertEqual(rows["docs/adr/0004-y.md"][0], "Real title")

    def test_missing_path(self):
        self.set_config([{"id": "arch", "run": "true", "rules": ["docs/adr/0099-none.md"]}],
                        ruleFiles=["docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("- arch: docs/adr/0099-none.md (missing file)", out)

    def test_path_not_in_rule_files(self):
        self.write("docs/notes/x.md", "# X\n")
        self.set_config([{"id": "arch", "run": "true", "rules": ["docs/notes/x.md"]}],
                        ruleFiles=["docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("- arch: docs/notes/x.md (not in ruleFiles)", out)

    def test_inactive_statuses(self):
        self.adr("0001-madr.md", "---\nstatus: superseded by ADR-0005\n---\n# Madr\n")
        self.adr("0002-tools.md", "# Tools\n\n## Status\n\nSuperseded by [5](0005-x.md)\n")
        self.adr("0003-line.md", "# Line\n\nStatus: Deprecated\n")
        self.adr("0004-active.md", "# Active\n\n## Status\n\nAccepted\n")
        self.adr("0005-none.md", "# No status\n")
        self.set_config([], ruleFiles=["docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertNotIn("docs/adr/0001-madr.md", rows)
        self.assertNotIn("docs/adr/0002-tools.md", rows)
        self.assertNotIn("docs/adr/0003-line.md", rows)
        self.assertIn("docs/adr/0004-active.md", rows)
        self.assertIn("docs/adr/0005-none.md", rows)

    def test_the_same_adrs_are_active_as_in_the_list_of_adrs(self):
        inactive = ["**Status:** Superseded", "- Status: deprecated", "* **Status**: Rejected", "### Status\n\nObsolete",
                    "## status\nWithdrawn by the team", "Status: **Superseded** by 5"]
        active = ["**Status:** Accepted", "### Status\n\nProposed", "No status."]
        for number, text in enumerate(inactive + active):
            self.adr(f"{number:04}-x.md", f"# Title\n\n{text}\n")
        self.adr("0100-front.md", "---\nStatus: 'superseded'\n---\n# Title\n")
        with open(os.path.join(self.repo, "docs/adr/0101-latin.md"), "wb") as handle:
            handle.write("# Gr\u00f6\u00dfe\n\nStatus: Deprecated\n".encode("latin-1"))
        self.set_config([], ruleFiles=["docs/adr/*.md"])
        code, out, err = self.run_script()
        self.assertEqual(code, 0, out + err)
        listed = subprocess.run([sys.executable, LIST_ADRS, "docs/adr"], cwd=self.repo, stdout=subprocess.PIPE,
                                check=True).stdout.decode().splitlines()[:-1]
        in_force = [line.split(" | ")[0] for line in listed]
        self.assertEqual(in_force, [f"docs/adr/{number:04}-x.md" for number in range(6, 9)])
        self.assertEqual([rule for rule in self.rows(out) if rule.startswith("docs/adr/")], in_force)

    def test_a_deleted_adr_that_git_still_lists(self):
        self.adr("0001-gone.md", "# Gone\n")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, env=self.env, check=True)
        os.remove(os.path.join(self.repo, "docs/adr/0001-gone.md"))
        self.set_config([], ruleFiles=["docs/adr/*.md"])
        self.assertEqual(self.run_script()[0], 0)

    def test_inactive_adr_named_by_check(self):
        self.adr("0001-old.md", "# Old\n\nStatus: Rejected\n")
        self.set_config([{"id": "arch", "run": "true", "rules": ["docs/adr/0001-old.md"]}],
                        ruleFiles=["docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("- arch: docs/adr/0001-old.md (inactive)", out)
        self.assertNotIn("| docs/adr/0001-old.md |", out)

    def test_ignored_files_are_not_rule_files(self):
        self.write(".gitignore", "node_modules/\n")
        self.write("node_modules/pkg/docs/adr/0001.md", "# Vendored\n")
        self.adr("0001-real.md", "# Real\n")
        self.set_config([], ruleFiles=["**/docs/adr/*.md"])
        code, out, _ = self.run_script()
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertIn("docs/adr/0001-real.md", rows)
        self.assertNotIn("node_modules/pkg/docs/adr/0001.md", rows)

    def test_outside_git_repository(self):
        shutil.rmtree(os.path.join(self.repo, ".git"))
        self.set_config([], ruleFiles=["docs/adr/*.md"])
        env = dict(self.env, GIT_CEILING_DIRECTORIES=self.tmp)
        result = subprocess.run([sys.executable, SCRIPT, "--rules", "CLAUDE.md", "--config",
                                 CONFIG], cwd=self.repo, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(result.returncode, 2)


class MatcherTests(unittest.TestCase):

    def test_glob_matcher_source_identical(self):
        self.assertEqual(inspect.getsource(crc.glob_match), inspect.getsource(rg.glob_match))

    def test_glob_matcher_examples(self):
        self.assertTrue(crc.glob_match("docs/adr/*.md", "docs/adr/0001-x.md"))
        self.assertFalse(crc.glob_match("docs/adr/*.md", "docs/adr/old/0001-x.md"))


if __name__ == "__main__":
    unittest.main()
