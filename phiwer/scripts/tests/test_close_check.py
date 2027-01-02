"""Tests for close-check.py: nearly all run the script as a subprocess in a temporary git repository."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(SCRIPTS, "close-check.py")
TICKET_SCRIPT = os.path.join(SCRIPTS, "ticket.py")
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")
SPEC = "docs/specs/cw/cw-5-state.md"
ARCHIVED = "docs/specs/archive/cw/cw-5-state.md"
LEDGER = "docs/specs/token-ledger/CW-5.csv"
FACTS = ["base", "drift", "diff", "not in the Chunks table", "in the Chunks table, not changed", "ledger",
         "phase-key", "ran", "differs", "rule never cited", "temp files"]


def spec(status="approved", files=("src/a.py",), review=""):
    rows = "".join(f"| 1 | `{name}` | change | AC1 |\n" for name in files)
    return (f"---\ntitle: State\nticket: CW-5\nstatus: {status}\n---\n\n# State\n\n## Chunks\n\n"
            f"| Chunk | File | Change | For |\n|---|---|---|---|\n{rows}\n### Chunk progress\n"
            f"- [x] Chunk 1: Title\n{review}\n## As-built\n")


class CloseCheckTests(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="close-check-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update({"GIT_CONFIG_GLOBAL": GITCONFIG, "GIT_CONFIG_NOSYSTEM": "1",
                         "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                         "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.write(".gitignore", ".claude/workflow/\n.claude/worktrees/\n")
        self.commit("Start")

    # helpers

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def write(self, path, text="x\n", root=None):
        full = os.path.join(root or self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)
        return full

    def commit(self, message, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "--allow-empty", "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def worktree(self, name, *args):
        path = os.path.join(self.tmp, name)
        self.git("worktree", "add", "-q", path, *(args or ("-b", name)))
        return path

    def built(self, files=("src/a.py",), changes=("src/a.py",), review=True, name="cw-5"):
        """A built ticket in a worktree of its own; returns the worktree."""
        self.write(SPEC, spec(files=files))
        self.commit("CW-5 Doc")
        tree = self.worktree(name)
        for changed in changes:
            self.write(changed, "one\ntwo\n", tree)
        end = self.commit("Do it\n\nWorkflow: CW-5 chunk 1", tree)
        if review:
            start = self.git("rev-parse", "main")
            line = f"- Build review: CLEAN after 1 pass(es) on {start}..{end[:10]}; tests green\n"
            self.write(SPEC, spec(files=files, review=line), tree)
            self.commit("CW-5 Review", tree)
        return tree

    def closed(self, name="cw-5"):
        """A closed ticket: the archived spec is committed in its worktree."""
        tree = self.built(name=name)
        os.makedirs(os.path.join(tree, os.path.dirname(ARCHIVED)))
        self.git("mv", SPEC, ARCHIVED, cwd=tree)
        self.write(ARCHIVED, spec("built"), tree)
        self.commit("CW-5 Close", tree)
        return tree

    def run_script(self, *args, cwd=None, script=SCRIPT):
        result = subprocess.run([sys.executable, script, *args], cwd=cwd or self.repo, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual("", result.stderr.decode())
        return result.returncode, result.stdout.decode("utf-8").splitlines()

    def report(self, *args, cwd=None):
        code, lines = self.run_script(*(args or ("CW-5",)), cwd=cwd)
        self.assertEqual(0, code)
        return lines

    def facts(self, cwd=None):
        """The fact lines of a built ticket: {key: [values]}."""
        lines = self.report(cwd=cwd)
        _, own = self.run_script("CW-5", cwd=cwd, script=TICKET_SCRIPT)
        self.assertEqual(own, lines[:len(own)])
        found = {}
        for line in lines[len(own):]:
            key, _, value = line.partition(": ")
            found.setdefault(key, []).append(value)
        return found

    def one(self, key, cwd=None):
        values = self.facts(cwd)[key]
        self.assertEqual(1, len(values), values)
        return values[0]

    def snapshot(self):
        found = {}
        for folder, _, names in os.walk(self.tmp):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found[path] = (handle.read(), os.stat(path).st_mtime_ns)
        return found

    # the report

    def test_ac1_facts_follow_the_lines_of_ticket(self):
        tree = self.built()
        before = self.snapshot()
        facts = self.facts()
        self.assertEqual(before, self.snapshot())
        self.assertEqual(FACTS, list(facts))
        self.assertEqual("main", facts["base"][0])
        self.assertEqual("1 file, 2 insertions(+), 0 deletions(-)", facts["diff"][0])
        self.assertEqual(facts, self.facts(cwd=tree))

    def test_ac1_only_the_lines_of_ticket_in_other_states(self):
        for args, status in ((("CW-5",), None), (("CW-5",), "draft"), (("CW-5",), "approved"), (("nonsense",), None),
                             ((), None), (("",), None)):
            with self.subTest(args=args, status=status):
                if status:
                    self.write(SPEC, spec(status).replace("- [x]", "- [ ]"))
                self.assertEqual(self.run_script(*args, script=TICKET_SCRIPT), (0, self.report(*args) if args else
                                 self.run_script()[1]))

    def test_base_is_origin_head_else_the_first_that_exists(self):
        self.built()
        head = self.git("rev-parse", "main")
        self.git("tag", "origin/main", head)
        self.assertEqual("main", self.one("base"))
        self.git("update-ref", "refs/remotes/origin/main", head)
        self.assertEqual("origin/main", self.one("base"))
        self.git("update-ref", "refs/remotes/origin/trunk", head)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual("origin/trunk", self.one("base"))

    def test_ac2_drift(self):
        tree = self.built()
        self.assertEqual("none", self.one("drift"))
        for name in (SPEC, "docs/specs/cw/cw-5-assets/a.svg", "docs/specs/archive/cw/cw-5-assets/b.svg",
                     "docs/specs/archive/cw/cw-5-state.md", LEDGER):
            old = ""
            if name == SPEC:
                with open(os.path.join(tree, SPEC), encoding="utf-8") as handle:
                    old = handle.read()
            self.write(name, old + "more\n", tree)
        self.commit("Docs", tree)
        self.assertEqual("none", self.one("drift", cwd=tree))
        self.write("src/b.py", root=tree)
        self.commit("Later", tree)
        self.assertEqual("src/b.py", self.one("drift", cwd=tree))

    def test_cw38_ac9_a_ledger_of_another_ticket_is_no_drift(self):
        tree = self.built()
        before = self.facts(tree)
        self.write("docs/specs/token-ledger/CW-6.csv", root=tree)
        self.commit("Ledgers", tree)
        facts = self.facts(tree)
        for key in ("drift", "diff", "not in the Chunks table"):
            self.assertEqual(before[key], facts[key])
        self.write("docs/specs/token-ledger-notes.csv", root=tree)
        self.commit("Notes", tree)
        self.assertEqual("docs/specs/token-ledger-notes.csv", self.one("drift", cwd=tree))

    def test_ac2_not_reviewed(self):
        self.built(review=False)
        tree = os.path.join(self.tmp, "cw-5")
        self.write(SPEC, spec("built", review="- Earlier build review: CLEAN on abcd..abcd\n"), tree)
        self.commit("Built", tree)
        self.assertEqual("not reviewed", self.one("drift"))

    def test_a_merge_of_the_base_after_the_review_is_no_drift(self):
        tree = self.built()
        self.write("theirs.py")
        self.commit("Other work")
        self.git("merge", "-q", "--no-ff", "-m", "Merge main", "main", cwd=tree)
        merge = self.git("rev-parse", "HEAD", cwd=tree)
        facts = self.facts()
        self.assertEqual(["none"], facts["drift"])
        self.assertEqual([f"{merge[:8]}, changed on both sides: none"], facts["merge after the review"])
        self.write("src/b.py", root=tree)
        self.commit("Later", tree)
        self.assertEqual("src/b.py", self.one("drift"))

    def test_a_merge_names_the_files_that_both_sides_changed(self):
        tree = self.built()
        self.write("src/a.py", "theirs\n")
        self.commit("Other work")
        subprocess.run(["git", "merge", "-q", "main"], cwd=tree, env=self.env, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
        self.write("src/a.py", "one\ntwo\ntheirs\n", tree)
        merge = self.commit("Merge main", tree)
        facts = self.facts()
        self.assertEqual(["none"], facts["drift"])
        self.assertEqual([f"{merge[:8]}, changed on both sides: src/a.py"], facts["merge after the review"])

    def test_a_merge_names_a_file_that_was_resolved_to_one_side(self):
        for side in ("--ours", "--theirs"):
            with self.subTest(side):
                self.setUp()
                tree = self.built()
                self.write("src/a.py", "theirs\n")
                self.commit("Other work")
                subprocess.run(["git", "merge", "-q", "main"], cwd=tree, env=self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
                self.git("checkout", "-q", side, "--", "src/a.py", cwd=tree)
                merge = self.commit("Merge main", tree)
                self.assertEqual(f"{merge[:8]}, changed on both sides: src/a.py", self.one("merge after the review"))

    def test_a_merge_names_a_file_that_was_edited_in_it(self):
        tree = self.built()
        self.write("theirs.py")
        self.commit("Other work")
        self.git("merge", "-q", "--no-ff", "--no-commit", "main", cwd=tree)
        self.write("theirs.py", "edited\n", tree)
        merge = self.commit("Merge main", tree)
        self.assertEqual(f"{merge[:8]}, changed on both sides: theirs.py", self.one("merge after the review"))

    def test_a_merge_of_another_branch_is_drift(self):
        tree = self.built()
        other = self.worktree("other")
        self.write("other.py", root=other)
        self.commit("Other work", other)
        self.git("merge", "-q", "--no-ff", "-m", "Merge other", "other", cwd=tree)
        facts = self.facts()
        self.assertEqual(["other.py"], facts["drift"])
        self.assertNotIn("merge after the review", facts)

    def test_drift_when_the_reviewed_commit_was_rewritten(self):
        tree = self.built()
        self.write("theirs.py")
        self.commit("Other work")
        self.git("rebase", "-q", "main", cwd=tree)
        self.assertEqual("theirs.py", self.one("drift"))

    def built_on_main(self):
        """Built on the default branch, with other work between the design and the build."""
        self.write(SPEC, spec(files=("src/a.py", "gone.py")))
        self.commit("CW-5 Doc")
        self.write("between.py")
        self.commit("Other work")
        self.write("src/a.py", "one\ntwo\n")
        self.write("new.py")
        self.commit("Do it\n\nWorkflow: CW-5 chunk 1")

    def test_the_facts_of_a_ticket_that_was_built_on_the_default_branch(self):
        self.built_on_main()
        other = self.worktree("other")
        self.write("other.py", root=other)
        self.commit("Other work", other)
        self.git("merge", "-q", "--no-ff", "-m", "Merge other", "other")
        for pushed in (False, True):
            with self.subTest(pushed=pushed):
                if pushed:
                    self.git("update-ref", "refs/remotes/origin/main", "main")
                facts = self.facts()
                self.assertEqual(["2 files, 3 insertions(+), 0 deletions(-)"], facts["diff"])
                self.assertEqual(["new.py"], facts["not in the Chunks table"])
                self.assertEqual(["gone.py"], facts["in the Chunks table, not changed"])

    def test_an_option_that_is_not_known_is_refused(self):
        self.closed()
        kept = self.write(".claude/workflow/CW-5-commit.txt")
        for args in (("CW-5", "--clean-up"), ("CW-5", "--cleanup", "--pr-opened"), ("-x", "CW-5")):
            with self.subTest(args):
                code, lines = self.run_script(*args)
                self.assertEqual(2, code)
                self.assertEqual([f"unknown option: {next(a for a in args if a in ('--clean-up', '--pr-opened', '-x'))}",
                                  "usage: close-check.py <TICKET-ID> [--cleanup [--pr-open]]"], lines)
        self.assertTrue(os.path.exists(kept))

    def test_ac3_the_chunks_table(self):
        self.built(files=("src/a.py", "src/*.md", "gone.py", "lib/**"), changes=("src/a.py", "src/b.py", "new.py"))
        facts = self.facts()
        self.assertEqual(["new.py, src/b.py"], facts["not in the Chunks table"])
        self.assertEqual(["src/*.md, gone.py, lib/**"], facts["in the Chunks table, not changed"])

    def test_ac3_long_lists_are_cut(self):
        self.built(changes=["src/a.py", *(f"n{i:02}.py" for i in range(23))])
        shown = self.one("not in the Chunks table")
        self.assertEqual(", ".join(f"n{i:02}.py" for i in range(20)) + ", and 3 more", shown)

    def test_ac4_ledger_and_phase_key(self):
        tree = self.built()
        header = "timestamp,ticket,phase\n"
        cases = [([], "none; missing: wf-design, wf-build", "wf-close"),
                 (["wf-design-s2", "wf-design-s2", "wf-buildx"], "wf-design-s2, wf-buildx; missing: wf-build",
                  "wf-close"),
                 (["wf-design", "wf-build", "wf-close"], "wf-design, wf-build, wf-close; missing: none", "wf-close-s2"),
                 (["wf-build", "wf-close", "wf-close-s2"], "wf-build, wf-close, wf-close-s2; missing: wf-design",
                  "wf-close-s3"),
                 (["wf-close-s2"], "wf-close-s2; missing: wf-design, wf-build", "wf-close-s3"),
                 (["wf-design", "wf-design-tail", "wf-build-tail", "wf-close", "wf-close-tail", "wf-close-s2-tail",
                   "ALL_PHASES_TOTAL"], "wf-design, wf-close; missing: wf-build", "wf-close-s2"),
                 (["wf-design-tail"], "none; missing: wf-design, wf-build", "wf-close")]
        for phases, ledger, key in cases:
            with self.subTest(phases):
                self.write(LEDGER, header + "".join(f"t,CW-5,{phase}\n" for phase in phases), tree)
                facts = self.facts()
                self.assertEqual(([ledger], [key]), (facts["ledger"], facts["phase-key"]))

    def test_cw39_what_ran_and_what_differs(self):
        tree = self.built()
        facts = self.facts()
        self.assertEqual((["no ledger"], ["not checked: no ledger"]), (facts["ran"], facts["differs"]))
        self.write(LEDGER, "phase,model,scope\nwf-design,claude-opus-5-6,main\n", tree)
        facts = self.facts()
        self.assertIn("wf-design on claude-opus-5-6", facts["ran"])
        self.assertEqual(["wf-design without a phiwer:researcher"], facts["differs"])

    def test_cw39_a_ledger_that_cannot_be_read(self):
        os.makedirs(os.path.join(self.built(), LEDGER))
        facts = self.facts()
        for key in ("ran", "differs"):
            self.assertTrue(facts[key][0].startswith("not checked: "), facts[key])

    def test_ac5_rules(self):
        tree = self.built()
        long = "- [GIT-1] " + "Read the full ref of a branch, never the short name of it. " * 2
        self.write("AGENTS.md", f"# Rules\n\n{long}(WF-23)\n- [GIT-2] Cited. (CW-1)\n", tree)
        os.symlink("AGENTS.md", os.path.join(tree, "CLAUDE.md"))
        self.write("docs/specs/cw/cw-2-x.md", "---\nticket: CW-2\n---\nCW-1\n", tree)
        self.write("docs/specs/archive/wf/wf-1-x.md", "---\nticket: WF-1\n---\nText.\n", tree)
        facts = self.facts()
        self.assertEqual(["WF-23 in CLAUDE.md: [GIT-1] Read the full ref of a branch, never the short name"],
                         facts["rule never cited"])
        self.assertNotIn("rule without a check", facts)
        self.assertNotIn("stale rule mapping", facts)
        self.write(".claude/guardrails.json", json.dumps({"version": 1, "checks": [
            {"id": "arch", "run": "true", "rules": ["GIT-2", "ARCH-9"]}]}), tree)
        facts = self.facts()
        self.assertEqual(["GIT-1 Read the full ref of a branch, never the short name of it. R"],
                         facts["rule without a check"])
        self.assertEqual(["arch: ARCH-9 (unknown id)"], facts["stale rule mapping"])

    def test_rule_ids_are_no_ticket_tags(self):
        tree = self.built()
        self.write("AGENTS.md", "- [GIT-1] Use the full ref. (see ARCH-3)\n- [GIT-2] Tag it. (see ARCH-3, WF-23)\n", tree)
        self.write(".claude/rules/arch.md", "- [ARCH-3] Refer by id. (see GIT-1)\n", tree)
        self.write("docs/specs/archive/wf/wf-1-x.md", "---\nticket: WF-1\n---\nText.\n", tree)
        self.assertEqual(["WF-23 in AGENTS.md: [GIT-2] Tag it."], self.facts()["rule never cited"])

    def test_the_rule_facts_restore_the_current_folder(self):
        tree = self.built()
        self.write(".claude/guardrails.json", json.dumps({"version": 1, "checks": []}), tree)
        spec_of_script = importlib.util.spec_from_file_location("close_check", SCRIPT)
        module = importlib.util.module_from_spec(spec_of_script)
        spec_of_script.loader.exec_module(module)
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        ticket = module.Ticket("CW-5", tree, SPEC)
        for fact in (module.never_cited, module.coverage):
            with self.subTest(fact.__name__):
                fact(ticket)
                self.assertEqual(before, os.getcwd())
                os.chdir(before)
        self.write(".claude/guardrails.json", "{", tree)
        with self.assertRaises(Exception):
            module.coverage(ticket)
        self.assertEqual(before, os.getcwd())

    def test_ac5_none(self):
        tree = self.built()
        self.write(".claude/guardrails.json", json.dumps({"version": 1, "checks": []}), tree)
        facts = self.facts()
        for key in ("rule never cited", "rule without a check", "stale rule mapping"):
            self.assertEqual(["none"], facts[key])

    def test_ac7_a_fact_that_fails(self):
        tree = self.built(files=("src/a.py",))
        self.write(".claude/guardrails.json", "{", tree)
        self.write(LEDGER, root=tree)
        os.remove(os.path.join(tree, LEDGER))
        os.makedirs(os.path.join(tree, LEDGER))
        self.git("branch", "-m", "main", "trunk")
        facts = self.facts()
        for key in ("base", "diff", "not in the Chunks table", "in the Chunks table, not changed", "ledger",
                    "phase-key", "rule without a check", "stale rule mapping"):
            self.assertTrue(facts[key][0].startswith("not checked: "), (key, facts[key]))
        self.assertEqual((["none"], ["none"], ["none"]),
                         (facts["drift"], facts["rule never cited"], facts["temp files"]))

    def test_ac7_already_merged(self):
        self.built()
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "cw-5")
        facts = self.facts()
        for key in ("diff", "not in the Chunks table", "in the Chunks table, not changed"):
            self.assertEqual(["not checked: already merged"], facts[key])

    def test_temp_files_of_every_worktree(self):
        tree = self.built()
        here = self.write(".claude/workflow/CW-5-pr.md")
        there = self.write(".claude/workflow/CW-5-notes.md", root=tree)
        self.write(".claude/workflow/CW-50-pr.md")
        self.assertEqual(", ".join(sorted([here, there])), self.one("temp files"))

    # the clean-up

    def test_ac8_cleanup(self):
        tree = self.closed()
        gone = [self.write(f".claude/workflow/CW-5-{name}", root=tree) for name in
                ("c4/a.mmd", "commit.txt", "findings.md", "guardrails.json", "guardrails-2.json")]
        gone[0] = os.path.dirname(gone[0])
        gone.append(self.write(".claude/workflow/CW-5-commit.txt"))
        old_context = self.write(".claude/workflow/CW-5-context.json", "{}")
        kept = self.write(".claude/workflow/CW-5-pr.md")
        unknown = self.write(".claude/workflow/CW-5-notes.md", root=tree)
        other = self.write(".claude/workflow/CW-50-commit.txt")
        outside = self.write("outside/keep.txt", root=self.tmp)
        link = os.path.join(self.repo, ".claude/workflow/CW-5-c4")
        os.symlink(os.path.dirname(outside), link)
        gone.append(link)

        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual(0, code, lines)
        self.assertEqual(sorted([f"deleted: {path}" for path in gone] + [f"kept: {kept}", f"unknown: {unknown}",
                                f"unknown: {old_context}"]), sorted(lines[:-2]))
        self.assertEqual([False] * 7, [os.path.lexists(path) for path in gone])
        self.assertEqual([True] * 5, [os.path.exists(path) for path in (kept, unknown, old_context, other, outside)])

        code, lines = self.run_script("CW-5", "--cleanup", "--pr-open", cwd=tree)
        self.assertEqual((0, sorted([f"deleted: {kept}", f"unknown: {unknown}", f"unknown: {old_context}"])),
                         (code, sorted(lines[:-2])))

    def test_ac8_a_linked_folder_is_not_followed(self):
        self.closed()
        outside = self.write("outside/CW-5-commit.txt", root=self.tmp)
        os.makedirs(os.path.join(self.repo, ".claude"))
        os.symlink(os.path.dirname(outside), os.path.join(self.repo, ".claude/workflow"))
        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual((0, [f"kept: {self.repo}/.claude/workflow/CW-5-commit.txt"]), (code, lines[:-2]))
        self.assertTrue(os.path.exists(outside))

    def test_ac8_a_link_to_the_folder_of_another_checkout_adds_nothing(self):
        tree = self.closed()
        path = self.write(".claude/workflow/CW-5-commit.txt", root=tree)
        os.makedirs(os.path.join(self.repo, ".claude"))
        os.symlink(os.path.dirname(path), os.path.join(self.repo, ".claude/workflow"))
        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual((0, [f"deleted: {path}"]), (code, lines[:-2]))

    def test_ac6_merged_and_stale_worktrees(self):
        tree = self.closed()
        stale = self.worktree("cw-16")
        dirty = self.worktree("cw-17")
        open_one = self.worktree("cw-18")
        for path, name in ((stale, "s.py"), (dirty, "d.py"), (open_one, "o.py")):
            self.write(name, root=path)
            self.commit("Work", path)
        self.worktree("empty")
        detached = self.worktree("detached", "--detach")
        self.write("x.py", root=detached)
        head = self.commit("Work", detached)
        self.commit("Main moves")
        for branch in ("cw-16", "cw-17", head):
            self.git("merge", "-q", "--no-ff", "-m", "Merge", branch)
        self.write("d.py", "changed\n", dirty)
        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual((0, ["worktree merged: no", f"stale worktrees: {stale} (cw-16)"]), (code, lines))
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "cw-5")
        code, lines = self.run_script("CW-5", "--cleanup", cwd=tree)
        self.assertEqual((0, ["worktree merged: yes", f"stale worktrees: {stale} (cw-16)"]), (code, lines))

    def test_ac6_the_worktree_of_the_ticket_does_not_follow_the_copy_of_the_spec(self):
        for name in ("cw-5", "feature"):
            with self.subTest(name):
                self.setUp()
                self.closed(name)
                self.git("merge", "-q", "--no-ff", "-m", "Merge", name)
                newer = self.worktree("cw-50")
                expected = (0, ["worktree merged: yes", "stale worktrees: none"])
                self.assertEqual(expected, self.run_script("CW-5", "--cleanup"))
                self.assertEqual(expected, self.run_script("CW-5", "--cleanup", cwd=newer))

    def test_ac6_a_fast_forwarded_worktree_with_the_name_of_the_ticket(self):
        self.closed()
        self.git("merge", "-q", "--ff-only", "cw-5")
        self.assertEqual((0, ["worktree merged: yes", "stale worktrees: none"]),
                         self.run_script("CW-5", "--cleanup"))

    def test_ac6_a_branch_on_top_of_the_ticket_is_not_its_worktree(self):
        for name in ("cw-5", "feature"):
            with self.subTest(name):
                self.setUp()
                self.closed(name)
                self.git("merge", "-q", "--no-ff", "-m", "Merge", name)
                stacked = self.worktree("next", "-b", "next", name)
                self.write("n.py", root=stacked)
                self.commit("Next\n\nWorkflow: CW-6 chunk 1", stacked)
                self.assertEqual((0, ["worktree merged: yes", "stale worktrees: none"]),
                                 self.run_script("CW-5", "--cleanup"))

    def test_ac6_the_main_checkout_has_no_merged_line(self):
        self.write(ARCHIVED, spec("built"))
        self.commit("CW-5 Close")
        self.assertEqual((0, ["stale worktrees: none"]), self.run_script("CW-5", "--cleanup"))

    def test_ac6_without_a_base(self):
        self.closed()
        self.git("branch", "-m", "main", "trunk")
        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual(0, code)
        self.assertEqual(["worktree merged", "stale worktrees"], [line.split(": ")[0] for line in lines])
        self.assertTrue(all(": not checked: " in line for line in lines), lines)

    def test_ac9_nothing_is_deleted_in_another_state(self):
        self.built()
        kept = self.write(".claude/workflow/CW-5-commit.txt")
        for args in (("CW-5",), ("CW-6",), ("nonsense",)):
            with self.subTest(args):
                _, own = self.run_script(*args, script=TICKET_SCRIPT)
                self.assertEqual((1, own), self.run_script(*args, "--cleanup", "--pr-open"))
        self.assertTrue(os.path.exists(kept))

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs folder permissions")
    def test_ac9_a_file_that_cannot_be_deleted(self):
        tree = self.closed()
        stuck = self.write(".claude/workflow/CW-5-commit.txt")
        gone = self.write(".claude/workflow/CW-5-findings.md", root=tree)
        folder = os.path.dirname(stuck)
        os.chmod(folder, 0o500)
        self.addCleanup(os.chmod, folder, 0o700)
        code, lines = self.run_script("CW-5", "--cleanup")
        self.assertEqual(1, code, lines)
        self.assertIn(f"could not delete: {stuck}: Permission denied", lines)
        self.assertIn(f"deleted: {gone}", lines)

    # branches that came into the base in another way than a merge

    def squash(self, branch="cw-5"):
        self.git("merge", "-q", "--squash", branch)
        return self.commit("CW-5 State (#12)")

    def rebase_in(self, branch="cw-5"):
        """What "rebase and merge" does: new commits on main, and the branch stays as it was."""
        self.write("between.py")
        self.commit("Other work")
        for commit in self.git("rev-list", "--reverse", f"main..{branch}").split():
            self.git("cherry-pick", "--allow-empty", commit)

    def closed_with_a_rule(self, name="cw-5"):
        tree = self.closed(name)
        self.write("AGENTS.md", "- [GIT-1] Use the full ref. (CW-5)\n", tree)
        self.commit("CW-5 Add a rule", tree)
        return tree

    def cleaned(self, ticket="CW-5", **kwargs):
        code, lines = self.run_script(ticket, "--cleanup", **kwargs)
        self.assertEqual(0, code, lines)
        return lines

    def close_other_ticket(self):
        self.write(ARCHIVED.replace("cw-5", "cw-6"), spec("built").replace("CW-5", "CW-6"))
        self.commit("CW-6 Close")

    def test_cw37_ac6_a_squashed_or_rebased_branch_is_merged(self):
        for way in ("squash", "rebase_in"):
            for name in ("cw-5", "feature"):
                with self.subTest(way=way, name=name):
                    self.setUp()
                    tree = self.closed_with_a_rule(name)
                    getattr(self, way)(name)
                    self.assertIn("state: closed", self.report())
                    expected = ["worktree merged: yes", "stale worktrees: none"]
                    self.assertEqual(expected, self.cleaned())
                    for path in ("src/a.py", "AGENTS.md"):
                        self.write(path, "other\n")
                        self.commit(f"Change {path}")
                    self.assertEqual(expected, self.cleaned())
                    self.assertEqual(expected, self.cleaned(cwd=tree))
                    self.close_other_ticket()
                    self.assertEqual([f"stale worktrees: {tree} ({name})"], self.cleaned("CW-6"))

    def test_cw37_ac6_an_empty_last_commit_does_not_matter(self):
        tree = self.closed_with_a_rule()
        self.commit("Start the build server again", tree)
        self.squash()
        self.write("AGENTS.md", "other\n")
        self.commit("Change the rule")
        self.assertEqual("worktree merged: yes", self.cleaned()[0])

    def test_cw37_ac6_a_branch_that_merged_the_base_before_the_squash(self):
        tree = self.closed_with_a_rule()
        self.write("theirs.py")
        self.commit("Other work")
        self.git("merge", "-q", "--no-ff", "-m", "Merge main", "main", cwd=tree)
        self.squash()
        self.write("AGENTS.md", "other\n")
        self.commit("Change the rule")
        self.assertEqual("worktree merged: yes", self.cleaned()[0])

    def test_cw37_ac6_the_oldest_fifty_commits_are_tried(self):
        for before, expected in ((49, "yes"), (50, "no")):
            with self.subTest(before):
                self.setUp()
                self.write("AGENTS.md", "start\n")
                self.commit("Rules")
                tree = self.closed_with_a_rule()
                for number in range(before):
                    self.write("AGENTS.md", f"{number}\n" if number < before - 1 else "start\n")
                    self.commit("Other work")
                self.squash()
                self.write("AGENTS.md", "other\n")
                self.commit("Change the rule")
                self.assertEqual(f"worktree merged: {expected}", self.cleaned()[0])

    def test_cw37_ac7_one_more_commit_after_the_squash(self):
        for path in ("src/later.py", "AGENTS.md"):
            with self.subTest(path):
                self.setUp()
                tree = self.closed_with_a_rule()
                self.squash()
                self.assertEqual("worktree merged: yes", self.cleaned()[0])
                self.write(path, "later\n", tree)
                self.commit("CW-5 Later", tree)
                self.assertEqual(["worktree merged: no", "stale worktrees: none"], self.cleaned())
                self.close_other_ticket()
                self.assertEqual(["stale worktrees: none"], self.cleaned("CW-6"))

    def test_cw37_git_without_the_merge_test_counts_as_not_merged(self):
        self.closed()
        self.squash()
        real, folder = shutil.which("git"), os.path.join(self.tmp, "bin")
        script = self.write("bin/git", f'#!/bin/sh\n[ "$1" = merge-tree ] && exit 129\nexec "{real}" "$@"\n', self.tmp)
        os.chmod(script, 0o755)
        self.assertEqual("worktree merged: yes", self.cleaned()[0])
        self.env["PATH"] = folder + os.pathsep + self.env["PATH"]
        self.assertEqual("worktree merged: no", self.cleaned()[0])

    def test_cw37_an_own_worktree_that_is_broken_is_not_merged(self):
        for name in ("cw-5", "feature"):
            for missing in (False, True):
                with self.subTest(name=name, missing=missing):
                    self.setUp()
                    tree = self.closed(name)
                    self.git("merge", "-q", "--no-ff", "-m", "Merge", name)
                    self.assertEqual("worktree merged: yes", self.cleaned()[0])
                    if missing:
                        shutil.rmtree(tree)
                    else:
                        self.write(".git", "gitdir: /nowhere\n", tree)
                    self.assertEqual(["worktree merged: no", "stale worktrees: none"], self.cleaned())

    # a ticket without a spec

    def test_cw37_ac13_cleanup_without_a_spec(self):
        tree = self.worktree("cw-5")
        kept = self.write(".claude/workflow/CW-55-commit.txt")
        gone = [self.write(".claude/workflow/CW-5-commit.txt"),
                self.write(".claude/workflow/CW-5-findings.md", root=tree)]
        self.commit("fix: CW-55 x", tree)
        _, own = self.run_script("CW-5", script=TICKET_SCRIPT)
        self.assertEqual((1, own), self.run_script("CW-5", "--cleanup"))
        self.assertEqual([True, True], [os.path.exists(path) for path in gone])
        for number in range(2):
            self.write("src/a.py", f"{number}\n", tree)
            self.commit("fix: CW-5 x", tree)
        self.assertIn("commits: 2", self.report())
        ends = ["worktree merged: no", "stale worktrees: none"]
        self.assertEqual([*(f"deleted: {path}" for path in gone), *ends], self.cleaned(cwd=tree))
        self.assertEqual([False, False, True], [os.path.exists(path) for path in (*gone, kept)])
        self.squash()
        self.assertEqual("worktree merged: yes", self.cleaned()[0])

    def test_cw37_ac13_the_pull_request_text_goes_only_with_pr_open(self):
        self.commit("fix: CW-5 x")
        path = self.write(".claude/workflow/CW-5-pr.md")
        self.assertEqual([f"kept: {path}", "stale worktrees: none"], self.cleaned())
        self.assertEqual((0, [f"deleted: {path}", "stale worktrees: none"]),
                         self.run_script("CW-5", "--cleanup", "--pr-open"))

    # a closed ticket, and --here

    def test_cw37_ac9_spec_in_base(self):
        tree = self.closed()
        _, own = self.run_script("CW-5", script=TICKET_SCRIPT, cwd=tree)
        self.assertEqual([*own, "spec in base: no"], self.report(cwd=tree))
        self.squash()
        self.assertEqual("spec in base: yes", self.report(cwd=tree)[-1])
        self.write("docs/specs/token-ledger/CW-5.csv", root=tree)
        self.commit("CW-5 Tokens", tree)
        self.write(ARCHIVED, spec("built") + "A later remark.\n")
        self.commit("Edit an old spec")
        self.assertEqual("spec in base: yes", self.report(cwd=tree)[-1])
        self.assertFalse([line for line in self.run_script("CW-5", "--cleanup")[1] if line.startswith("spec in")])

    def test_cw37_ac9_the_base_is_the_remote_one(self):
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.closed()
        self.git("merge", "-q", "--ff-only", "cw-5")
        self.assertEqual("spec in base: no", self.report()[-1])
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertEqual("spec in base: yes", self.report()[-1])

    def test_cw37_ac9_an_earlier_close_of_a_reopened_ticket_does_not_count(self):
        tree = self.closed()
        self.git("merge", "-q", "--ff-only", "cw-5")
        self.write(ARCHIVED, spec("built") + "Closed again.\n", tree)
        self.commit("CW-5 Close again", tree)
        self.assertEqual("spec in base: no", self.report(cwd=tree, *("CW-5", "--here"))[-1])

    def test_cw37_ac9_spec_in_base_without_a_base(self):
        self.closed()
        self.git("branch", "-m", "main", "trunk")
        self.assertTrue(self.report()[-1].startswith("spec in base: not checked: "))

    def test_cw37_ac9_the_length_of_the_base_name_does_not_matter(self):
        tree = self.closed()
        self.git("branch", "before", "main")
        self.squash()
        for length in (1, 4, 19, 21, 22, 23, 45, 100):
            for start, answer in (("before", "no"), ("main", "yes")):
                with self.subTest(length=length, answer=answer):
                    ref = f"refs/remotes/origin/{'b' * length}"
                    self.git("update-ref", ref, start)
                    self.git("symbolic-ref", "refs/remotes/origin/HEAD", ref)
                    self.assertEqual(f"spec in base: {answer}", self.report(cwd=tree)[-1])

    def test_cw37_ac9_the_spec_before_it_in_the_archive_does_not_matter(self):
        # an ID that ends in the byte of an octal digit looks like the start of the next file mode
        texts = (spec("built").replace("CW-5", "CW-4") + f"{number}\n" for number in range(10000))
        text = next(text for text in texts if hashlib.sha1(
            f"blob {len(text)}\0{text}".encode()).digest()[-1:] in b"01234567")
        tree = self.closed()
        self.write(ARCHIVED.replace("cw-5", "cw-4"), text, tree)
        self.commit("CW-4 Close", tree)
        self.squash()
        self.assertEqual("spec in base: yes", self.report(cwd=tree)[-1])

    def test_cw37_ac9_spec_in_base_with_sha256(self):
        self.repo = os.path.join(self.tmp, "sha256")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main", "--object-format=sha256")
        self.commit("Start")
        tree = self.closed()
        self.assertEqual("spec in base: no", self.report(cwd=tree)[-1])
        self.squash()
        for ref in ("refs/remotes/origin/main", f"refs/remotes/origin/{'b' * 50}"):
            with self.subTest(ref):
                self.git("update-ref", ref, "main")
                self.git("symbolic-ref", "refs/remotes/origin/HEAD", ref)
                self.assertEqual("spec in base: yes", self.report(cwd=tree)[-1])

    def test_cw37_ac2_here_reads_no_branches(self):
        self.write(SPEC, spec(review="- Build review: CLEAN after 1 pass(es)\n"))
        self.commit("Do it\n\nWorkflow: CW-5 chunk 1")
        self.git("switch", "-q", "-c", "cw-5")
        os.makedirs(os.path.join(self.repo, os.path.dirname(ARCHIVED)))
        self.git("mv", SPEC, ARCHIVED)
        self.write(ARCHIVED, spec("built"))
        self.commit("CW-5 Close")
        self.git("switch", "-q", "main")
        kept = self.write(".claude/workflow/CW-5-commit.txt")
        self.assertIn("state: elsewhere", self.report())
        self.assertEqual(1, self.run_script("CW-5", "--cleanup")[0])
        for args in (("--here", "CW-5"), ("CW-5", "--here")):
            with self.subTest(args):
                lines = self.report(*args)
                self.assertIn("state: built", lines)
                self.assertIn("base: main", lines)
                self.assertEqual(1, self.run_script(*args, "--cleanup")[0])
        self.assertTrue(os.path.exists(kept))


if __name__ == "__main__":
    unittest.main()
