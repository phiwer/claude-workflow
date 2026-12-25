"""Tests for close.py. A build is imitated by committing its files and a report. Run with:
python3 -m unittest discover -s factory/tests
"""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import __version__, against_repo, approval, close, contract  # noqa: E402
from factory.common import git, read_json  # noqa: E402
from test_factory import APPROVAL, DOC, GUARDRAILS, RepoCase  # noqa: E402

RECORD = "docs/specs/demo/demo-1-thing.v1.close.md"
LEDGER = "docs/specs/token-ledger/DEMO-1.csv"
SPEC = """---
type: Spec
spec_format: 1
id: DEMO-1
version: 1
---

# A thing: small

## Problem
No files.

## Plan
One file.

## Assumptions
None

## Decisions
None

## Impact
- removed `oldname`

## Out of scope
More files.

## Checks
- has-a: `test -e a.txt`

## Acceptance criteria
- AC1 [unchanged: no-bad]: No file shall say it.
- AC2 [new: has-a]: It is there.
- AC3 [manual]: It looks good
  on a wide screen.
- AC4 [manual]: It reads well.

## Chunks

### Chunk 1: Add a
- covers: AC2, AC3, AC4
- create `a.txt`: need
- change `seed.txt`: drop the name
"""
MANUAL = "- AC3 [pass]: Looked at it.\n- AC4 [accepted]: Clumsy, but\n  good enough."
RUNS = [f"2026122{day}T100000000000Z" for day in range(1, 8)]
HEADER = "timestamp,ticket,phase,user,phase_total,scope\n"


class CloseCase(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("seed.txt", "oldname\n")
        self.commit("seed")
        self.approved(SPEC)
        git(self.root, "branch", "-f", "main")      # the build's base has the spec; the build goes on demo-1
        self.write("a.txt", "1")
        self.write("seed.txt", "x\n")
        self.commit(f"DEMO-1 Add a\n\nFactory-Run: {RUNS[1]}")

    def report(self, run=RUNS[1], result="passed", review="clean", version=1, cost="1.25", commit=True):
        """The report of a build of what is in HEAD."""
        approved = APPROVAL.replace(".v1.", f".v{version}.")
        digest = read_json(approved if os.path.exists(approved) else APPROVAL)["spec"]["sha256"]
        path = f"docs/builds/demo-1-v{version}-{run}.md"
        self.write(path, f'---\ntype: Build Report\nid: DEMO-1\nversion: {version}\nsha256: "{digest}"\n'
                         f'result: {result}\nreview: {review}\nchecks: pass\nbase: "{self.sha("main")}"\n'
                         f'head: "{self.sha("HEAD")}"\nrun: {run}\ncost_usd: {cost}\n---\n\n# Build\n')
        if commit:
            self.commit(f"DEMO-1 Record build result\n\nFactory-Run: {run}\n")
        return path

    def sha(self, rev):
        return git(self.root, "rev-parse", rev).stdout.strip()

    def record(self, manual=MANUAL, after="None", earlier="None", retrospective="It went well."):
        self.write(RECORD, "---\ntype: Close Record\nclose_format: 1\nid: DEMO-1\nversion: 1\n---\n\n"
                           "# Close of DEMO-1 version 1: A thing: small\n\n"
                           f"## Manual criteria\n{manual}\n\n## After the build\n{after}\n\n"
                           f"## Earlier specs\n{earlier}\n\n## Retrospective\n{retrospective}\n")

    def close(self, code, *expected):
        self.assertEqual(self.factory("close", "--record-only", "DEMO-1"), code, self.output)
        for text in expected:
            self.assertIn(text, self.output)

    def problem(self, *expected):
        """Exit 1, and nothing generated."""
        self.close(1, *expected)
        self.assertNotIn(close.GENERATED, self.read(RECORD))

    def commit_file(self, path, text, message):
        self.write(path, text)
        self.commit(message)
        return self.sha("HEAD")[:10]

    def rebase(self, **files):
        """Moves main on and puts this branch on top of it."""
        git(self.root, "switch", "-q", "main")
        for name, text in files.items():
            self.write(f"{name}.txt", text)
        self.commit("elsewhere")
        git(self.root, "switch", "-q", "demo-1")
        git(self.root, "rebase", "-q", "main")


class SkeletonTest(CloseCase):
    def test_a_clean_build(self):
        self.report()
        self.close(1, f"Close record: {RECORD}\n", f"{RECORD}:11: Manual criteria: AC3 is [?]",
                   "Retrospective: the section is empty")
        self.assertEqual(self.read(RECORD), (
            "---\ntype: Close Record\nclose_format: 1\nid: DEMO-1\nversion: 1\n---\n\n"
            "# Close of DEMO-1 version 1: A thing: small\n\n"
            "## Manual criteria\n- AC3 [?]: It looks good on a wide screen.\n- AC4 [?]: It reads well.\n\n"
            "## After the build\nNone\n\n## Earlier specs\nNone\n\n## Retrospective\n"))
        before = self.read(RECORD)
        self.close(1)
        self.assertNotIn("Close record: ", self.output)
        self.assertEqual(self.read(RECORD), before)

    def test_what_came_after_the_build(self):
        self.report(review="violations")
        first = self.commit_file("b.txt", "2", "Fix --> b")
        second = self.commit_file("b.txt", "3", "Fix it again")
        self.close(1, "the build review line has no text yet", "the review line has no text yet")
        self.assertIn(f"## After the build\n- build review: ?\n- review {first}^..{second}: ?\n"
                      f"<!-- The commits after the build:\n  - {first} Fix -- > b\n  - {second} Fix it again\n"
                      f"-->\n\n## Earlier specs\n", self.read(RECORD))
        # Filled in, the skeleton is a valid record.
        text = self.read(RECORD).replace("[?]", "[pass]").replace(": ?", ": Done.") + "Fine.\n"
        self.write(RECORD, text)
        self.close(0)
        self.assertTrue(self.read(RECORD).startswith(text))


class CompleteTest(CloseCase):
    def test_the_generated_part(self):
        self.report(run=RUNS[0], result="parked", cost="0.50", version=1)
        path = self.report()
        self.write(LEDGER, HEADER + "t,DEMO-1,wf-design,u,100,phase\nt,DEMO-1,wf-design,u,,main\n"
                                    "t,DEMO-1,wf-build,u,300,phase\nt,DEMO-1,wf-design,u,50,phase\n"
                                    "t,DEMO-1,ALL_PHASES_TOTAL,u,450,phase\nt,DEMO-1,wf-design,u,7,\n")
        self.record()
        above = self.read(RECORD)
        self.close(0, f"{RECORD} is complete\n")
        approved = read_json(APPROVAL)
        text = self.read(RECORD)
        self.assertEqual(re.sub(r"closed: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\n", "closed: now\n", text), above + f"""
## Generated by factory close
<!-- Written by factory close and replaced on every run. Edits here are lost. -->
- spec: `{DOC}`, sha256 `{approved['spec']['sha256']}`
- approved: by t at {approved['approvedAt']}, confirmed by --yes
- build: `{path}`, run {RUNS[1]}, result passed, review clean, checks pass,
  {self.sha('main')[:10]}..{self.sha('HEAD~1')[:10]}
- later runs that did not pass: None
- earlier versions: None
- criteria: 1 new, 1 unchanged, 2 manual
- commits after the build: None
- rebased: no
- verified again: no
- project checks changed since approval: no
- build cost: 1.75 USD over 2 runs
- closed: now

| phase | rows | total tokens |
|-------|-----:|-------------:|
| wf-design | 2 | 150 |
| wf-build | 1 | 300 |
| **total** | 3 | 450 |

1 ledger row was not counted: it has no scope or no whole-number phase_total.
""")

    def test_run_again(self):
        self.report()
        self.record()
        self.close(0)
        first = self.read(RECORD).replace("- closed: 2", "- closed: 1")     # a time that cannot come back
        self.write(RECORD, first)
        self.close(0)
        self.assertEqual(self.read(RECORD), first)
        self.commit("DEMO-1 Close version 1\n\nFactory-Close: DEMO-1 v1")
        self.write(LEDGER, HEADER + "t,DEMO-1,wf-close,u,5,phase\nt,DEMO-1,wf-close,u,x,phase\nt,DEMO-1,a,u,1,\n")
        self.close(0)
        text = self.read(RECORD)
        self.assertEqual(text.count(close.GENERATED), 1)
        self.assertNotIn("No token ledger", text)
        self.assertIn("| wf-close | 1 | 5 |", text)
        self.assertTrue(text.endswith("\n2 ledger rows were not counted: they have no scope or no whole-number "
                                      "phase_total.\n"))

    def test_without_a_usable_ledger(self):
        self.report()
        self.record()
        self.close(0)
        self.assertTrue(self.read(RECORD).endswith(f"Z\n\nNo token ledger at {LEDGER}.\n"))
        for text in ("", "a,b\n1,2\n"):
            self.write(LEDGER, text)
            self.close(0)
            self.assertTrue(self.read(RECORD).endswith(f"\nThe token ledger {LEDGER} could not be read.\n"))

    def test_later_runs_that_did_not_pass(self):
        self.report()
        self.report(run=RUNS[2], result="failed")
        self.report(run=RUNS[3], result="error")
        self.record()
        self.close(0)
        text = self.read(RECORD)
        self.assertIn(f"- later runs that did not pass: {RUNS[2]} (failed), {RUNS[3]} (error)\n", text)
        self.assertIn(f"-v1-{RUNS[1]}.md`, run {RUNS[1]}, result passed", text)
        self.assertIn("- commits after the build: None\n", text)

    def test_the_project_checks_changed(self):
        self.write(".factory/guardrails.json", json.dumps(dict(GUARDRAILS, maxAttempts=1)))
        self.commit("other checks")
        self.report()
        self.record()
        self.close(0)
        self.assertIn("- project checks changed since approval: yes\n", self.read(RECORD))


class EarlierVersionsTest(CloseCase):
    def later_version(self, number):
        """Approves this version on the branch, and imitates its build, which adds v<number>.txt."""
        doc = DOC.replace(".v1.", f".v{number}.")
        self.write(doc, SPEC.replace("version: 1", f"version: {number}")
                   .replace("# A thing: small\n", f"# A thing: small\n\nChanged from version {number - 1}: more.\n")
                   .replace("a.txt", f"v{number}.txt").replace("- change `seed.txt`: drop the name\n", "")
                   .replace("- removed `oldname`", "None"))
        self.assertEqual(self.factory("approve", "DEMO-1", "--yes"), 0, self.output)
        self.write(f"v{number}.txt", "1")
        self.commit(f"DEMO-1 Build version {number}")

    def closed(self, number):
        """The generated part of the close record of this version."""
        record = RECORD.replace(".v1.", f".v{number}.")
        self.record()
        os.rename(RECORD, record)
        self.write(record, self.read(record).replace("version: 1\n", f"version: {number}\n"))
        self.close(0)
        return self.read(record)

    def test_earlier_versions_with_their_runs(self):
        # Written newest first: the order comes from the run ids.
        last = self.report(run=RUNS[1], result="failed", cost="2.70")
        self.report(run=RUNS[0], result="parked", cost="0.50")
        self.later_version(2)
        self.report(run=RUNS[2], result="parked", version=2)
        self.report(run=RUNS[3], version=2)
        self.assertIn(f"- later runs that did not pass: None\n- earlier versions:\n"
                      f"  - version 1: 2 runs (parked, failed), 3.20 USD, last report `{last}`\n- criteria: ",
                      self.closed(2))

    def test_earlier_versions_without_a_report_or_a_spec(self):
        self.later_version(2)
        path = self.report(run=RUNS[2], result="error", version=2, cost="1")
        self.later_version(3)
        os.remove(DOC.replace(".v1.", ".v2."))
        os.remove(APPROVAL.replace(".v1.", ".v2."))
        self.commit("without the spec of version 2")
        self.report(run=RUNS[3], version=3)
        self.assertIn(f"- earlier versions:\n  - version 1: no build report\n"
                      f"  - version 2: 1 run (error), 1.00 USD, last report `{path}`\n- criteria: ",
                      self.closed(3))

    def test_earlier_versions_do_not_include_a_later_one(self):
        self.report()
        self.report(run=RUNS[2], result="parked", version=2)
        self.record()
        self.close(0)
        self.assertIn("- earlier versions: None\n", self.read(RECORD))


class PersonsPartsTest(CloseCase):
    def setUp(self):
        super().setUp()
        self.report()

    def test_manual_criteria(self):
        for manual, message in (
                ("- AC3 [pass]: Fine.", "Manual criteria: AC4 is missing"),
                ("None", "Manual criteria: AC3 is missing"),
                (MANUAL.replace("[pass]", "[?]"), ":11: Manual criteria: AC3 is [?]; expected [pass] or [accepted]"),
                (MANUAL.replace("Looked at it.", "?"), "Manual criteria: AC3 has no text yet"),
                (MANUAL + "\n- AC1 [pass]: Fine.", ":14: Manual criteria: AC1 is not a manual criterion"),
                (MANUAL + "\n- AC3 [pass]: Fine.", "AC3 is there twice"),
                (MANUAL + "\nprose", 'cannot read "prose"')):
            with self.subTest(manual):
                self.record(manual=manual)
                self.problem(message)

    def test_earlier_specs(self):
        self.write("docs/specs/demo/demo-7-old.md", "---\nstatus: built\n---\n")
        self.write("docs/specs/demo/demo-8-x.v1.close.md", "a close record is no spec")
        self.write("docs/design/old-1.md", "x")
        self.commit("old specs\n\nFactory-Close: DEMO-1 v1")
        for earlier, message in (
                ("- supersedes DEMO-9: all of it", "DEMO-9 has no spec docs/specs/demo/demo-9-*.md"),
                ("- changes DEMO-8: all of it", "DEMO-8 has no spec"),
                ("- changes DEMO-1: all of it", "DEMO-1 is the spec that is being closed"),
                ("- supersedes OLD-1 `docs/design/no.md`: all", "there is no file `docs/design/no.md`"),
                ("- changes DEMO-7:", "DEMO-7 has no text yet"),
                ("", "Earlier specs: the section is empty"),
                ("None\n- changes DEMO-7: x", "expected nothing beside None")):
            with self.subTest(earlier):
                self.record(earlier=earlier)
                self.problem(message)
        self.record(earlier="- supersedes DEMO-7: all\n- changes OLD-1 `docs/design/old-1.md`: a bit")
        self.close(0)

    def test_the_frame(self):
        self.record()
        good = self.read(RECORD)
        for old, new, message in (("version: 1", "version: 2", ":5: frontmatter: expected version: 1"),
                                  ("close_format: 1", "close_format: 2", ":3: frontmatter: expected close_format: 1"),
                                  ("## Earlier specs\nNone\n", "", "## Earlier specs is missing"),
                                  ("It went well.", "", "Retrospective: the section is empty")):
            with self.subTest(new or old):
                self.write(RECORD, good.replace(old, new, 1))
                self.problem(message)

    def test_uncommitted_files(self):
        self.record()
        self.write("stray.txt", "x")
        self.write("seed.txt", "y")
        self.problem("uncommitted: seed.txt", "uncommitted: stray.txt")
        self.assertNotIn("uncommitted: docs", self.output)


class AfterTheBuildTest(CloseCase):
    def test_the_builds_review(self):
        self.report()
        self.record(after="- build review: Fixed.")
        self.problem("a build review line, but the build's review was clean")
        for run, review in ((RUNS[2], "violations"), (RUNS[3], "none")):
            os.remove(RECORD)
            self.report(run=run, review=review)
            self.record()
            self.problem(f"the build's review was {review}; expected - build review: ")
            self.record(after="- build review: ?")
            self.problem("the build review line has no text yet")
        self.record(after="- build review: Fixed.")
        self.close(0)

    def test_commits_after_the_build(self):
        self.report()
        self.record(after="- review a..b: clean")
        self.problem("a review line, but no commit came after the build")
        first = self.commit_file("b.txt", "2", "Fix b")
        second = self.commit_file("b.txt", "3", "Fix it again")
        self.write("docs/specs/demo/demo-1-assets/x.txt", "x")
        self.commit("only design output")
        self.record()
        self.problem(f"for the commits after the build:\n  - {first} Fix b\n  - {second} Fix it again\n")
        self.assertNotIn("only design output", self.output)
        for name in (first, "0" * 10):
            self.record(after=f"- review {first}^..{name}: clean")
            self.problem(f"the review ends at {name}, not at {second}", f"  - {first} Fix b\n")
        self.record(after=f"- review {first}^..{second}: clean")
        self.close(0, "Running the checks again")
        self.assertIn(f"- commits after the build:\n  - {first} Fix b\n  - {second} Fix it again\n- rebased: no\n"
                      f"- verified again: on {self.sha('HEAD')[:10]}, 2 checks pass, no mentions of removed names\n",
                      self.read(RECORD))
        self.assertEqual(self.status(), f" M {RECORD}\n")

    def test_a_review_names_commits_by_id(self):
        self.report()
        fix = self.commit_file("b.txt", "2", "Fix b")
        # HEAD and work are the newest commit now, but not once the close record is committed.
        for start, end, names in ((fix + "^", "HEAD", "HEAD"), (fix + "^", "demo-1", "demo-1"),
                                  (fix + "^", "-h", "-h"), ("main", fix, "main"), ("x", "HEAD", "x and HEAD")):
            with self.subTest(names):
                self.record(after=f"- review {start}..{end}: clean")
                self.problem(f"the review line has {names} where a commit id is expected; the newest commit "
                             f"after the build is {fix}\n")

    def test_the_closes_own_commits(self):
        self.report()
        fix = self.commit_file("b.txt", "2", "Fix b")
        self.record(after=f"- review {fix}^..{fix}: clean")
        self.close(0)
        self.commit("DEMO-1 Close version 1\n\nFactory-Close: DEMO-1 v1")
        self.commit_file("CLAUDE.md", "rules", "DEMO-1 Rules\n\nFactory-Close: DEMO-1 v1")
        self.close(0)
        self.assertEqual(self.status(), "")     # not even the commit that was verified
        other = self.commit_file("b.txt", "3", "After the close\n\n  Factory-Close: DEMO-1 v1")
        self.close(1, f"  - {fix} Fix b\n  - {other} After the close\n")

    def test_a_merge(self):
        self.report()
        git(self.root, "switch", "-q", "main")
        self.commit_file("m.txt", "1", "Work of others")
        git(self.root, "switch", "-q", "demo-1")
        git(self.root, "merge", "-q", "--no-ff", "-m", "Merge main", "main")
        merge = self.sha("HEAD")[:10]
        self.record()
        self.problem(f"  - {merge} Merge main\n")
        self.assertNotIn("Work of others", self.output)
        self.record(after=f"- review {merge}^..{merge}: clean")
        self.close(0)
        self.assertIn(f"- commits after the build:\n  - {merge} Merge main\n- rebased: no\n"
                      f"- verified again: on {merge},", self.read(RECORD))


class RebaseTest(CloseCase):
    def test_checks_run_again(self):
        self.report()
        old = self.sha("HEAD~1")[:10]
        self.rebase(m="1")
        self.record()
        self.close(0)
        text, tip = self.read(RECORD), self.sha("HEAD")[:10]
        self.assertIn(f"- rebased: yes, the build ran on {old}, which this branch no longer contains\n"
                      f"- verified again: on {tip}, 2 checks pass, no mentions of removed names\n", text)
        self.commit("DEMO-1 Close version 1\n\nFactory-Close: DEMO-1 v1")
        self.close(0)
        self.assertEqual(self.status(), "")

    def test_a_check_fails(self):
        self.report()
        self.rebase(m="BAD")
        self.record()
        self.problem("verify: no-bad failed\n")
        self.assertNotIn("has-a failed", self.output)

    def test_a_check_of_the_spec_fails(self):
        self.report()
        git(self.root, "rm", "-q", "a.txt")
        git(self.root, "commit", "-q", "-m", "gone")
        gone = self.sha("HEAD")[:10]
        self.record(after=f"- review {gone}^..{gone}: clean")
        self.problem("verify: has-a failed\n")

    def test_a_removed_name_is_back(self):
        self.report()
        self.rebase(m="oldname")
        self.record()
        self.problem("verify: m.txt mentions oldname\n")

    def test_a_check_without_a_verdict(self):
        self.report()
        self.rebase(m="1")
        self.record()
        with mock.patch.object(close, "run_guardrails", return_value={"result": "error", "error": "no luck"}):
            self.close(2, "factory: the checks gave no verdict: no luck")


class CannotCloseTest(CloseCase):
    def refused(self, *expected):
        before = self.status()
        self.close(2, "factory: ", *expected)
        self.assertEqual(self.status(), before)
        self.assertFalse(os.path.exists(RECORD))

    def test_no_passed_build(self):
        self.refused("DEMO-1 version 1 has no report of a passed build in docs/builds/")
        self.report(result="parked")
        self.refused("no report of a passed build")
        self.report(run=RUNS[2], version=2)
        self.refused("no report of a passed build")

    def test_a_changed_or_unapproved_spec(self):
        self.report()
        self.write(DOC, SPEC.replace("More files", "Other files"))
        self.refused("version 1 was approved with another text")
        self.write(DOC, SPEC)
        os.remove(APPROVAL)
        self.refused("DEMO-1 version 1 is not approved")

    def test_another_branch(self):
        path = self.report()
        text = self.read(path)
        git(self.root, "switch", "-q", "main")
        self.commit_file(path, text, "Only the report")
        self.refused(f"Factory-Run: {RUNS[1]}", "close on the build's branch, before the merge")

    def test_a_merged_branch(self):
        self.report()
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "-m", "Merge demo-1", "demo-1")
        self.refused("close on the build's branch")

    def test_a_squash(self):
        self.report()
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--squash", "demo-1")
        self.commit(f"DEMO-1 all of it\n\nFactory-Run: {RUNS[1]}")
        self.refused("close on the build's branch")

    def test_a_broken_report(self):
        path = self.report(cost="much")
        self.refused(f'{path}: frontmatter: cost_usd is "much"')

    def test_an_old_format(self):
        self.write("docs/specs/demo/demo-3-old.md", "---\nticket: DEMO-3\n---\n")
        self.assertEqual(self.factory("close", "--record-only", "DEMO-3"), 2)
        self.assertIn(contract.OLD_FORMAT, self.output)

    def test_an_unexpected_exception(self):
        for error in (ValueError("boom"), KeyboardInterrupt()):
            with mock.patch.object(approval, "verify", side_effect=error):
                self.assertEqual(self.factory("close", "--record-only", "DEMO-1"), 2)
        with mock.patch.object(against_repo, "leftovers", side_effect=ValueError("boom")):
            self.report()
            self.rebase(m="1")
            self.record()
            self.close(2, "factory: unexpected ValueError: boom")


class VersionTest(RepoCase):
    def test_formats(self):
        with self.assertRaises(SystemExit), mock.patch("argparse.ArgumentParser._print_message") as shown:
            self.factory("--version")
        text = shown.call_args[0][0]
        self.assertTrue(text.startswith(f"factory {__version__}"), text)
        self.assertTrue(text.endswith("spec format 1, close format 1\n"), text)


if __name__ == "__main__":
    unittest.main()
