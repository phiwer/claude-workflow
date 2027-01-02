"""The frontmatter of the plugin's skills and agents, its hook, and what they say about Jira."""
import glob
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import commit_gate  # noqa: E402

PLUGIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKILLS = sorted(glob.glob(os.path.join(PLUGIN, "skills/*/SKILL.md")))
AGENTS = sorted(glob.glob(os.path.join(PLUGIN, "agents/*.md")))
REPO = os.path.dirname(PLUGIN)
DOCS = [os.path.join(REPO, "README.md"), *sorted(glob.glob(os.path.join(REPO, "docs/guide/*.md")))]


def frontmatter(path):
    """The top-level keys between the first two `---` lines, with their values as text."""
    with open(path, encoding="utf-8") as handle:
        block = re.match(r"---\n(.*?)\n---\n", handle.read(), re.S)
    if not block:
        raise AssertionError(f"no frontmatter: {path}")
    return dict(re.findall(r"^([\w-]+):[ \t]*(.*)$", block.group(1), re.M))


class PluginTests(unittest.TestCase):

    def test_finds_skills_and_agents(self):
        self.assertTrue(SKILLS)
        self.assertTrue(AGENTS)

    def test_no_skill_sets_a_model(self):
        # In a skill it holds for one turn only; the session's model decides.
        for path in SKILLS:
            with self.subTest(path):
                self.assertNotIn("model", frontmatter(path))

    def test_every_agent_sets_a_model(self):
        for path in AGENTS:
            with self.subTest(path):
                self.assertTrue(frontmatter(path).get("model"))

    def test_no_skill_lists_task(self):
        # The tool is called Agent today.
        for path in SKILLS:
            with self.subTest(path):
                tools = re.split(r"[,\s]+", frontmatter(path).get("allowed-tools", ""))
                self.assertNotIn("Task", tools)


def read(*parts):
    with open(os.path.join(PLUGIN, *parts), encoding="utf-8") as handle:
        return handle.read()


def one_line(text):
    """The text without its line breaks, so that a sentence is found wherever it wraps."""
    return " ".join(text.split())


class HookTest(unittest.TestCase):

    def test_the_commit_gate_runs_before_each_git_command(self):
        hooks = json.loads(read("hooks/hooks.json"))["hooks"]
        self.assertEqual(["PreToolUse"], list(hooks))
        (entry,) = hooks["PreToolUse"]
        self.assertEqual("Bash", entry["matcher"])
        # `Bash(git *)` does not match a path to git, such as `/usr/bin/git`.
        self.assertEqual(["Bash(git *)", "Bash(*/git *)"], [hook["if"] for hook in entry["hooks"]])
        for hook in entry["hooks"]:
            with self.subTest(hook["if"]):
                self.assertEqual({"type": "command", "command": "python3",
                                  "args": ["${CLAUDE_PLUGIN_ROOT}/scripts/commit_gate.py"],
                                  "if": hook["if"], "timeout": 60, "onFailure": "block"}, hook)
                self.assertTrue(os.path.isfile(hook["args"][0].replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN)))

    def test_the_docs_name_the_version_that_the_hook_needs(self):
        # Before 2.1.295, Claude Code ignores `onFailure`: a gate that cannot start lets the commit go on.
        for path in ("README.md", "docs/guide/quick-start.md"):
            with self.subTest(path), open(os.path.join(REPO, path), encoding="utf-8") as handle:
                self.assertIn("Claude Code 2.1.295 or later", one_line(handle.read()))

    def test_the_mod_names_a_model_for_each_phase(self):
        # Its behaviour is tested by `claude plugin test phiwer`, which CI cannot run.
        self.assertEqual(["./register.ts"], json.loads(read("hooks/hooks.json"))["modules"])
        named = re.findall(r"^  'phiwer:([\w-]+)': '(?:opus|sonnet)',$", read("hooks/register.ts"), re.M)
        phases = [os.path.basename(os.path.dirname(path)) for path in SKILLS]
        self.assertEqual(sorted(set(phases) - {"wf-init"}), sorted(named))


class JiraTest(unittest.TestCase):

    def section(self, heading):
        """The text under a `##` heading of jira.md."""
        found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", read("references/jira.md"), re.S | re.M)
        self.assertIsNotNone(found, f"no section '{heading}' in jira.md")
        return found.group(1)

    def close_paragraph(self, text):
        """The paragraph of /wf-close that holds the text."""
        found = [p for p in re.split(r"\n\s*\n", read("skills/wf-close/SKILL.md")) if text in p]
        self.assertEqual(1, len(found), f"paragraphs with '{text}'")
        return one_line(found[0])

    def test_the_build_does_not_know_jira(self):
        for path in ("skills/wf-build/SKILL.md", "references/guardrails-build.md"):
            with self.subTest(path):
                self.assertEqual([], [line for line in read(path).splitlines() if "jira" in line.lower()])

    def test_only_creating_and_updating_are_optional(self):
        rows = re.findall(r"^\| `(\w+)`([^|]*)\|", self.section("Operations"), re.M)
        self.assertEqual(
            {"getProject", "getIssue", "listTransitions", "transition", "addComment", "createIssue", "updateIssue"},
            {name for name, _ in rows})
        self.assertEqual(7, len(rows))
        self.assertEqual({"createIssue", "updateIssue"}, {name for name, mark in rows if "(optional)" in mark})

    def test_no_file_keeps_jira_state_per_ticket(self):
        gone = ("commented", "noIssue", "jira.skipped", "jira.disabled", "design-chosen", "description-updated")
        paths = glob.glob(os.path.join(PLUGIN, "**/*.md"), recursive=True)
        self.assertTrue(paths)
        for path in paths:
            text = read(path)
            with self.subTest(path):
                self.assertEqual([], [name for name in gone if name in text])

    def test_a_failed_call_asks_and_is_named_at_the_end(self):
        policy = one_line(self.section("Failure policy"))
        self.assertIn("show the error and ask", policy)
        self.assertIn("retry, or go on without this update", policy)
        self.assertRegex(policy, r"last message names each update left out")

    def test_without_a_ticket_the_session_goes_on_without_jira(self):
        check = one_line(self.section("Is there a ticket"))
        self.assertRegex(check, r"no Jira key, or .*not found.*: say so in one line and go on without Jira")
        self.assertNotIn("ask the user", one_line(self.section("Operations")))

    def test_close_checks_for_a_ticket_itself(self):
        self.assertIn("`getIssue`", self.close_paragraph("`addComment`"))
        self.assertIn("The Jira check is not skipped", self.close_paragraph("**Started by `/wf-build`:**"))

    def test_a_chosen_status_goes_into_the_config(self):
        transition = self.section("Transition by name")
        self.assertIn("project-config.json", transition)
        self.assertNotIn("context file", one_line(transition))


class BuildTest(unittest.TestCase):
    """An implementer checks and commits its own chunk, and /wf-build only directs."""

    SKILL = "skills/wf-build/SKILL.md"
    AGENT = "agents/implementer.md"

    def section(self, path, heading):
        """The text under the `##` heading that starts so, on one line."""
        found = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", read(path), re.S | re.M)
        self.assertIsNotNone(found, f"no section '{heading}' in {path}")
        return one_line(found.group(1))

    def test_the_implementer_knows_its_brief(self):
        brief = self.section(self.AGENT, "Before you start")
        for line in ("Doc:", "Chunk:", "Guardrails:", "Attempts:", "Findings:"):
            with self.subTest(line):
                self.assertIn(line, brief)

    def test_the_implementer_commits_with_the_lines_that_the_build_reads(self):
        commit = self.section(self.AGENT, "Commit")
        for line in ("Workflow: TRA-1544 chunk 2", "Workflow: TRA-1544 fix", "Deviation:", "Not seen failing:",
                     "Gap:", "Attempts:"):
            with self.subTest(line):
                self.assertIn(line, commit)

    def test_the_implementer_commits_without_a_file_in_a_form_that_the_gate_reads(self):
        # A subagent may not be allowed to write under .claude/, so the message is in the command.
        text = read(self.AGENT)
        self.assertNotIn("commit.txt", text)
        blocks = [b for b in re.findall(r"^```bash\n(.*?)^```$", text, re.S | re.M) if "git commit" in b]
        self.assertEqual(1, len(blocks))
        command = blocks[0].replace("<paths>", "src/a.txt")
        for paths in ([], ["src/a.txt"]):
            with self.subTest(paths=paths):
                shown = command.replace(" <<'EOF'", "".join(f" -- {path}" for path in paths) + " <<'EOF'")
                commit = commit_gate.read_form(shown, PLUGIN)
                self.assertEqual([["--", "src/a.txt"]], commit.adds)
                self.assertEqual(paths, commit.paths)
                self.assertIn("Workflow: TRA-1544 chunk 2", commit.texts[0].split("\n"))

    def test_nothing_says_that_the_implementer_must_not_commit(self):
        for path in (self.AGENT, self.SKILL, "references/guardrails-build.md"):
            with self.subTest(path):
                self.assertNotRegex(one_line(read(path)), r"(?i)do not commit or push|session commits|the implementer committed")

    def test_the_implementer_stops_after_the_last_attempt(self):
        self.assertIn("After `Attempts` failed runs, answer `STOPPED` with the failed check, and commit nothing.",
                      self.section(self.AGENT, "Check"))

    def test_the_implementer_goes_through_the_other_cases_of_a_finding(self):
        # A fix of the reported case alone opened a new gap in CW-4 and again in CW-8.
        self.assertIn('"Fixing a finding"', self.section(self.AGENT, "Before you start"))
        fixing = self.section(self.AGENT, "Fixing a finding")
        for text in ("Before you write the fix, state the rule", "Go through the other cases of that rule",
                     "Fix every case that breaks the rule", "Check what the old code did right",
                     "Leave everything that falls under another rule"):
            with self.subTest(text):
                self.assertIn(text, fixing)

    def test_the_build_starts_from_the_state_of_the_ticket(self):
        self.assertIn('!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"`', read(self.SKILL).splitlines())

    def test_the_build_asks_for_the_state_after_each_implementer(self):
        loop = self.section(self.SKILL, "Step 1")
        self.assertRegex(loop, r"phiwer:implementer.*scripts/ticket\.py")
        self.assertNotIn("git diff", loop)

    def test_the_build_goes_on_only_when_three_things_hold(self):
        loop = self.section(self.SKILL, "Step 1")
        for text in ("the chunk is `done`", "`uncommitted` is `none`", "exactly one commit was added",
                     "Otherwise show the user what differs", "do not commit in the implementer's place"):
            with self.subTest(text):
                self.assertIn(text, loop)

    def test_the_build_asks_when_the_fetch_fails(self):
        # The fetch failed without a question in CW-6, CW-8, CW-9 and CW-13: it can need a touch of the security key.
        review = self.section(self.SKILL, "Step 2")
        self.assertRegex(review, r'If the fetch fails, show the error and ask.*touch .*security key.*"Try again".*'
                                 r'as often as it takes.*"Go on without it".*local `\{BASE\}`.*`main: not checked: fetch failed`')
        self.assertNotIn("If the fetch fails, say so and go on", review)

    def test_the_build_settles_minor_findings_once(self):
        # Left open, they led to an implementer and a reviewer at the close in CW-7 to CW-24.
        review = self.section(self.SKILL, "Step 2")
        self.assertRegex(review, r'If pass 1 has Minors, also next to a Blocker or Major, show them and ask once.*'
                                 r'"Accept as-is" \(recommended\) or "Fix selected now"')
        self.assertRegex(review, r"each Blocker, Major and selected Minor into `\.claude/workflow/\{TICKET\}-findings\.md`")
        self.assertRegex(review, r"\*\*Pass 2,\*\*[^*]*Its Minors are accepted: no question, no fix")
        self.assertRegex(review, r"each accepted Minor under `### Accepted gaps` in As-built\. Commit the doc alone")
        self.assertRegex(self.section(self.SKILL, "Step 3"), r"Show: [^.]*accepted Minors")

    def test_the_close_does_not_raise_what_the_build_settled(self):
        self.assertRegex(self.section("skills/wf-close/SKILL.md", "Step 1"),
                         r"What `/wf-build` put there is settled, and so are its Nits: don't raise them again or start an "
                         r"implementer for them, unless the user asks")

    def test_the_subagent_that_runs_the_tests_is_a_cheap_one(self):
        # Without a model it inherits that of the session.
        self.assertRegex(self.section(self.SKILL, "Step 2"),
                         r"A subagent with `model: haiku` runs the project's full test")
        self.assertRegex(self.section("skills/wf-close/SKILL.md", "Step 1"),
                         r"let a subagent with `model: haiku` run the test")

    def test_a_short_build_closes_at_once_and_a_long_one_names_the_command_for_a_new_session(self):
        end = self.section(self.SKILL, "Step 3")
        self.assertRegex(end, r"review is CLEAN and nothing is left for the user\. After a short build, close at once: read "
                              r"`\$\{CLAUDE_PLUGIN_ROOT\}/skills/wf-close/SKILL\.md`")
        self.assertRegex(end, r"long when this session built more than two chunks or a review fix: then don't close, "
                              r"unless the user says to.*run `/wf-close \{TICKET\}` in a new session")

    def test_no_text_says_that_every_clean_build_closes_the_ticket(self):
        paths = [os.path.join(PLUGIN, self.SKILL), os.path.join(PLUGIN, "skills/wf-close/SKILL.md"), os.path.join(REPO, "README.md"),
                 os.path.join(REPO, "docs/guide/phases.md"), os.path.join(REPO, "docs/guide/quick-start.md")]
        for path in paths:
            with self.subTest(path):
                text = one_line(read(path))
                self.assertNotRegex(text, r"(?i)after a clean build|a clean build goes on|if all is clean, it closes|"
                                          r"closes the ticket when (all|the result) is")
                self.assertRegex(text, r"(?i)short (clean )?build")

    def test_the_build_skill_stays_small(self):
        self.assertLessEqual(len(read(self.SKILL).encode("utf-8")), 9000)

    def test_no_template_asks_for_parallel_chunks(self):
        paths = glob.glob(os.path.join(PLUGIN, "skills/wf-design/references/templates/*.md"))
        self.assertTrue(paths)
        for path in [*paths, os.path.join(PLUGIN, self.SKILL)]:
            with self.subTest(path):
                self.assertNotIn("parallel", read(path))


class PullRequestTest(unittest.TestCase):
    """The pull request that /wf-design opens, and that /wf-close updates."""

    section = BuildTest.section

    def test_the_pull_request_of_a_design_is_a_draft_and_always_has_the_diagrams(self):
        design = one_line(self.section("references/pull-request.md", "For a design"))
        self.assertIn("scripts/c4-section.py", design)
        self.assertIn("Always a draft", design)
        self.assertRegex(design, r"If it fails, fix the cause first")
        self.assertNotIn("leave the diagrams out", design)
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, "scripts/c4-section.py")))

    def test_nothing_of_a_design_is_pushed_before_a_yes(self):
        design = one_line(self.section("references/pull-request.md", "For a design"))
        self.assertRegex(design, r"Ask before every push")
        self.assertRegex(design, r"push that fails.*ask again")
        self.assertNotIn("covers pushing later commits", design)
        self.assertNotRegex(one_line(read("skills/wf-design/SKILL.md")), r"Never push\.")

    def test_the_design_asks_after_the_approved_design_is_committed(self):
        record = one_line(self.section("skills/wf-design/SKILL.md", "Step 8"))
        self.assertRegex(record, r"Commit the approved design.*always ask.*references/pull-request\.md")
        approval = one_line(self.section("skills/wf-design/SKILL.md", "Step 7"))
        self.assertRegex(approval, r"Pull request before the approval.*only when the user asks for one")
        self.assertNotIn("offer once", approval)

    def test_the_build_asks_at_its_start_when_there_is_no_open_pull_request(self):
        start = one_line(self.section("skills/wf-build/SKILL.md", "Step 0"))
        self.assertRegex(start, r"no open pull request.*\"For a design\" in `\$\{CLAUDE_PLUGIN_ROOT\}/references/pull-request\.md`")
        self.assertRegex(start, r'"Not now".*the build goes on')

    def test_the_close_updates_the_pull_request_of_the_design(self):
        already = self.section("references/pull-request.md", "The branch has one already")
        for text in ("gh pr edit", "gh pr ready", "Keep what a person has added"):
            with self.subTest(text):
                self.assertIn(text, already)


class ReviewRoundTest(unittest.TestCase):
    """A design is read in one round, and a second one looks only at what the first one changed."""

    SKILL = "skills/wf-design/SKILL.md"
    READERS = ("agents/goldfish.md", "agents/critic.md")
    section = BuildTest.section

    def paragraph(self, name):
        """The paragraphs of Step 5 from the bold name up to the next bold name, on one line."""
        step = re.search(r"^## Step 5[^\n]*\n(.*?)(?=^## )", read(self.SKILL), re.S | re.M).group(1)
        found = re.search(rf"^\*\*{re.escape(name)}\*\*(.*?)(?=^\*\*|\Z)", step, re.S | re.M)
        self.assertIsNotNone(found, f"no '{name}' in Step 5")
        return one_line(found.group(1))

    def test_the_readers_read_the_same_draft_in_parallel(self):
        first = self.paragraph("First round.")
        self.assertRegex(first, r"goldfish and the critic read the same draft in parallel")
        self.assertIn("Nobody edits the doc until all reports are in", first)

    def test_a_second_round_needs_a_change_that_decides_what_gets_built(self):
        second = self.paragraph("Second round.")
        self.assertIn("a behaviour, an interface, an acceptance criterion, a chunk, an assumption or the "
                      "architecture decision", second)
        self.assertRegex(second, r"Doc: \{doc path\} Changed: \S")
        self.assertIn("There is no third round", self.paragraph("After the second round."))

    def test_the_critic_of_a_medium_design_comes_back_only_when_it_found_enough(self):
        second = self.paragraph("Second round.")
        self.assertIn("The same roles read as in the first round", second)
        self.assertRegex(second, r"For medium, the goldfish always comes back, and the critic only when its first report "
                                 r"had a Blocker or at least two Majors\.")
        self.assertRegex(second, r"`UNCLEAR`.*Every reader of the first round then comes back")

    def test_an_unclear_doc_is_read_again_as_a_whole(self):
        self.assertRegex(self.paragraph("Second round."),
                         r"`UNCLEAR`, or explained the goal or the system wrongly, the second round always runs, "
                         r"and all its readers .*whole doc.*without the `Changed:` line")

    def test_later_changes_and_a_reopened_design(self):
        later = self.paragraph("Later changes.")
        for text in ("before the approval counts like a fix", "gets the second round", "read by nobody",
                     "gate 6 is open again", "choose the readers anew",
                     "first round already has a `Changed:` line", "since the approval", "`unread:`"):
            with self.subTest(text):
                self.assertIn(text, later)
        for name, text in (("reopen.md", one_line(read("skills/wf-design/references/reopen.md"))),
                           ("Step 7", self.section(self.SKILL, "Step 7"))):
            with self.subTest(name):
                self.assertRegex(text, r"Later changes.{0,5} in Step 5")

    def test_gate_6_holds_what_a_fresh_session_needs(self):
        gate = self.paragraph("The line of gate 6")
        for line in (
                "round 1 (goldfish 4, critic 2, security 1); next: goldfish, critic on Interfaces and details, AC4",
                "round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); next: last read, goldfish on Decision, AC4; "
                "unread: Decision, AC4"):
            with self.subTest(line):
                self.assertIn(f"- [ ] 6. Goldfish clean (large: critic clean too): {line}", gate)
        self.assertIn("- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2); round 2 "
                      "(goldfish 1, critic 1); last read (goldfish 1); unread: Decision (goldfish only), AC4", gate)
        self.assertRegex(gate, r"listed guesses of a goldfish, or the Blockers and Majors of a critic")
        self.assertRegex(gate, r"`UNCLEAR` stands in place of the number")
        self.assertRegex(gate, r"`next:` names the readers of the second round or the last read")

    def test_critics_that_find_no_fewer_are_a_reason_to_split(self):
        after = self.paragraph("After the second round.")
        self.assertRegex(after, r"\*\*Critics:\*\* those that read in both rounds, added up\. At least one Blocker or "
                                r"Major in the second, and no fewer than in the first \(2 then 2\): say with the findings "
                                r"that the doc is not getting better, name both counts, and recommend a split\.")

    def test_a_goldfish_that_lists_no_fewer_calls_only_for_a_last_read(self):
        after = self.paragraph("After the second round.")
        self.assertRegex(after, r"\*\*Goldfish:\*\* at least one guess listed in the second round, and no fewer than in "
                                r"the first \(1 then 4\): say so too, but recommend only a last read\.")

    def test_each_comparison_stands_on_its_own(self):
        after = self.paragraph("After the second round.")
        self.assertIn("Each comparison stands on its own; when both apply, recommend the split.", after)
        self.assertIn("Say nothing for a count that fell (7 then 5), ended at 0 or is missing, as after `UNCLEAR`.",
                      after)

    def test_the_last_read_reads_what_nobody_read(self):
        last = self.paragraph("Last read.")
        for text in ("one new goldfish can read all that is `unread:`, after the fixes",
                     "no critic sees it, and you tell the user so", "`Changed:` line that names what is `unread:`",
                     "Offer it when a comparison above applied and something is `unread:`.",
                     "A large ticket with Decision, Scope or a criterion in there gets it without a question."):
            with self.subTest(text):
                self.assertIn(text, last)
        self.assertRegex(self.paragraph("Later changes."), r"unless \"Last read\.\" asks for one and it was not used yet")
        self.assertRegex(self.paragraph("The line of gate 6"),
                         r"Only a fix that would need a second round makes a part `unread:`")
        self.assertRegex(self.section("skills/wf-design/references/gates.md", "6."),
                         r"\*\*Pass:\*\* no round and no last read is due")

    def test_there_is_one_last_read_and_it_marks_what_it_read(self):
        last = self.paragraph("Last read.")
        for text in ("There is one at most, until a design is reopened.", "an `UNCLEAR` is an open point",
                     "What it read stays in `unread:`, marked `(goldfish only)`; what is fixed after it is unmarked"):
            with self.subTest(text):
                self.assertIn(text, last)
        self.assertRegex(one_line(read("skills/wf-design/references/reopen.md")),
                         r"into `next:` on the line of gate 6, without `\(goldfish only\)`")
        for path in (os.path.join(PLUGIN, "skills/wf-design/references/writing-a-spec.md"),
                     os.path.join(REPO, "docs/guide/specs.md")):
            with self.subTest(path):
                self.assertRegex(one_line(read(path)), r"only the goldfish of the last read")

    def test_the_approval_commit_keeps_the_counts(self):
        self.assertRegex(self.section(self.SKILL, "Step 7"),
                         r"approval commit has one `Review:` line with the rounds and counts of gate 6.*"
                         r"`Review: round 1 \(goldfish 4, critic 2\); round 2 \(goldfish 1, critic 1\); "
                         r"last read \(goldfish 1\)`")

    def test_the_guide_knows_the_last_read(self):
        for name in ("phases.md", "working-effectively.md"):
            with self.subTest(name):
                self.assertRegex(one_line(read(os.path.join(REPO, "docs/guide", name))), r"last read")

    def test_the_readers_know_what_changed(self):
        for path in self.READERS:
            text = one_line(read(path))
            with self.subTest(path):
                self.assertIn("`Changed:`", self.section(path, "The brief"))
                self.assertIn("`Changed:`", frontmatter(os.path.join(PLUGIN, path))["description"])
                self.assertNotRegex(text, r"(?i)\bonly the (doc )?path|after the doc passes|goldfish test")

    def test_the_critic_reports_no_small_findings_on_changes(self):
        brief = self.section("agents/critic.md", "The brief")
        self.assertRegex(brief, r"- `Changed: [^`]*`:(?:(?!- `Lens:`).)*With this line, report only Blockers and "
                                r"Majors, and end with `0 Minor, 0 Nit`")

    def test_a_guess_has_two_readings_and_small_ones_are_counted(self):
        report = self.section("agents/goldfish.md", "Report format")
        self.assertIn("both readings", report)
        self.assertRegex(report, r"Either .*, or .*I took: ")
        self.assertRegex(report, r"Small ones, not listed: \d")

    def test_the_tiers_say_who_reads_and_not_how_often(self):
        path = "skills/wf-design/references/tiers.md"
        self.assertNotRegex(one_line(read(path)), r"(?i)\b(\d+|one|two|three|second|third)\b[^.;|]{0,20}\brounds?\b")
        self.assertRegex(self.section(path, "Medium"), r"critic[^.]*before the first round")

    def test_no_text_keeps_the_loop(self):
        paths = glob.glob(os.path.join(PLUGIN, "skills/wf-design/**/*.md"), recursive=True)
        self.assertTrue(paths)
        for path in [*paths, *DOCS]:
            with self.subTest(path):
                self.assertNotRegex(one_line(read(path)), r"(?i)3 rounds|goldfish loop|critic loop|round cap")


class RemovedPartsTest(unittest.TestCase):
    """The skills start from ticket.py, and the token script counts from the ledger alone."""

    MARKDOWN = sorted(glob.glob(os.path.join(PLUGIN, "**/*.md"), recursive=True))

    def test_the_removed_names_are_gone(self):
        self.assertFalse(os.path.exists(os.path.join(PLUGIN, "skills/wf-clear-context")))
        gone = ("wf-clear-context", "deleteSpecOnClose", "designDir", "legacyDocDir", "archiveDir", "worktreePath",
                "docPath", "compliance-reviewer", "Constitution Alignment")
        self.assertTrue(self.MARKDOWN)
        for path in self.MARKDOWN:
            text = read(path)
            with self.subTest(path):
                self.assertEqual([], [name for name in gone if name in text])

    def test_no_text_has_a_context_file_or_a_total_row(self):
        for path in self.MARKDOWN:
            text = read(path)
            with self.subTest(path):
                self.assertNotRegex(text, r"[-.]context\.json|ALL_PHASES_TOTAL|total row")
                self.assertNotRegex(text, r'(record-token-usage\.py"|"\$TU") .*--(context|cleanup)\b')

    def test_no_file_uses_the_skill_folder(self):
        for path in self.MARKDOWN:
            with self.subTest(path):
                self.assertNotIn("SKILL_DIR", read(path))

    def test_design_and_close_start_from_the_state_of_the_ticket(self):
        for skill, script in (("wf-design", "ticket.py"), ("wf-close", "close-check.py")):
            with self.subTest(skill):
                self.assertIn(f'!`python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/{script}" "$0"`',
                              read("skills", skill, "SKILL.md").splitlines())

    def test_close_runs_the_script_itself_when_the_build_reads_it(self):
        # A `!` line does not run in a file that is only read.
        self.assertRegex(one_line(read("skills/wf-close/SKILL.md")),
                         r"\*\*Started by `/wf-build`:\*\*[^#]*\$\{CLAUDE_PLUGIN_ROOT\}/scripts/close-check\.py")

    @staticmethod
    def named(path):
        """(position, name, file) of each file of the plugin that the text names: a path from the plugin's root, or
        `references/...`, which means the folder of the skill, also in a reference."""
        text = read(path)
        found = [(match.start(), match.group(0), PLUGIN + match.group(1))
                 for match in re.finditer(r"\$?\{(?:CLAUDE_)?PLUGIN_ROOT\}(/[\w./-]*[\w/-])", text)]
        skill = re.match(r"(.*/skills/[^/]+)/", path)
        if skill:
            found += [(match.start(), match.group(1), os.path.join(skill.group(1), match.group(1)))
                      for match in re.finditer(r"`(references/[\w./-]*[\w/-])", text)]
        return sorted(found)

    def test_what_a_skill_or_reference_names_exists(self):
        found = 0
        for path in [path for path in self.MARKDOWN if "/skills/" in path or "/references/" in path]:
            files = self.named(path)
            names = re.findall(r"\bphiwer:([a-z][a-z-]*[a-z])", read(path))
            found += len(files) + len(names)
            with self.subTest(path):
                self.assertEqual([], [name for _, name, target in files if not os.path.exists(target)])
                self.assertEqual([], [name for name in names
                                      if not os.path.isfile(os.path.join(PLUGIN, "agents", name + ".md"))
                                      and not os.path.isfile(os.path.join(PLUGIN, "skills", name, "SKILL.md"))])
        self.assertGreater(found, 0)

    def test_a_skill_says_what_the_plugin_root_in_a_file_stands_for(self):
        # Nothing expands in a file that is read. SKILL.md files are expanded, and wf-close says what holds when not.
        found = 0
        for path in SKILLS:
            reads = [position for position, _, target in self.named(path)
                     if os.path.isfile(target) and not target.endswith("SKILL.md") and "{PLUGIN_ROOT}" in read(target)]
            if not reads:
                continue
            found += 1
            with self.subTest(path):
                self.assertRegex(one_line(read(path)[:reads[0]]), r"`\{PLUGIN_ROOT\}` is `\$\{CLAUDE_PLUGIN_ROOT\}`")
        self.assertEqual(4, found)

    def test_the_build_and_the_close_say_what_replaces_the_variable_in_a_file_that_is_only_read(self):
        # wf-build cannot write the name with `${}`, which would expand.
        self.assertRegex(one_line(read("skills/wf-build/SKILL.md")),
                         r"skills/wf-close/SKILL\.md`[^#]*`CLAUDE_PLUGIN_ROOT` is not expanded[^.]*every path there[^.]*"
                         r"`\$\{CLAUDE_PLUGIN_ROOT\}`")
        self.assertRegex(one_line(read("skills/wf-close/SKILL.md")),
                         r"\*\*Started by `/wf-build`:\*\*[^#]*`CLAUDE_PLUGIN_ROOT` is not expanded[^.]*every path")


class CloseFactsTest(unittest.TestCase):
    """/wf-close takes the facts of a close from close-check.py, and collects none of them itself."""

    SKILL = "skills/wf-close/SKILL.md"

    def step(self, number):
        found = re.search(rf"^## Step {number}:.*?(?=^## |\Z)", read(self.SKILL), re.S | re.M)
        return one_line(found.group(0))

    def test_the_close_skill_stays_small(self):
        self.assertLessEqual(len(read(self.SKILL).encode("utf-8")), 17000)

    def test_no_separate_command_collects_a_fact(self):
        text = one_line(read(self.SKILL))
        for command in ("ticket.py", "git diff", "symbolic-ref", "check-rule-citations.py", "check-rule-coverage.py",
                        "git branch --merged", "in the `phase` column", "Delete the ticket's"):
            with self.subTest(command):
                self.assertNotIn(command, text)

    def test_the_lines_that_the_close_names_are_those_of_the_script(self):
        script, text = read("scripts/close-check.py"), read(self.SKILL)
        for key in ("base", "drift", "diff", "not in the Chunks table", "in the Chunks table, not changed",
                    "ledger", "phase-key", "rule never cited", "rule without a check", "stale rule mapping",
                    "temp files", "worktree merged", "stale worktrees", "could not delete"):
            with self.subTest(key):
                self.assertIn(f"`{key}:`", text)
                self.assertIn(f"{key}: ", script)

    def test_a_fact_that_is_not_checked_does_not_stop_the_close(self):
        self.assertRegex(self.step(0), r"`not checked: <reason>`.*[Ss]how .*to the user.*the close goes on")

    def test_the_verification_judges_the_drift_and_the_table(self):
        step = self.step(1)
        self.assertRegex(step, r"`drift: none`.*don't re-run")
        self.assertRegex(step, r"`drift: not reviewed` or `drift: not checked`.*whole branch.*item 4")
        self.assertRegex(step, r"item 4 for `\{head-sha\}\.\.HEAD` only, also when `merge after the review:`.*no drift: rerun the tests")
        for key in ("`diff:`", "`not in the Chunks table:`", "`in the Chunks table, not changed:`", "`base:`"):
            with self.subTest(key):
                self.assertIn(key, step)
        self.assertRegex(step, r"Whatever the answer says, run the report again")

    def test_the_retrospective_reads_the_review_findings(self):
        self.assertRegex(self.step(3), r"read `\.claude/workflow/\{TICKET\}-findings\.md` if it is there")

    def test_the_retrospective_explains_what_did_not_run_as_stated(self):
        self.assertRegex(self.step(0), r"Show the user the [^.]*`ran:`[^.]*`differs:`[^.]* lines")
        self.assertRegex(self.step(3), r"`differs:` line[^.]*cause")

    def test_the_rules_step_runs_the_report_again_after_a_change(self):
        self.assertRegex(self.step(4), r"After a rule change, run the report again")

    def test_the_token_step_takes_the_phase_key_of_the_report(self):
        self.assertRegex(self.step(6), r"`\{phase-key\}` is what `phase-key:` says")
        self.assertRegex(self.step(6), r"second recording[^.]*run the report again")
        self.assertRegex(self.step(6), r"`closed`[^.]*no `phase-key:` line.*highest `wf-close` number in the ledger")

    def test_the_close_out_names_only_free_paths(self):
        step = self.step(7)
        self.assertRegex(step, r"\*\*The close-out\*\*[^*]*under `freePaths`")
        self.assertRegex(step, r"\*\*All the rest\*\* goes in one second commit:[^*]*the spec and the ledger too")
        self.assertRegex(step, r"[Nn]one (?:is )?free[^.]*only (?:this|the second) (?:one|commit)")
        self.assertNotRegex(step, r"those under `\{specDir\}`")

    def test_the_clean_up_comes_after_the_pull_request_and_before_the_worktree_goes(self):
        step = self.step(7)
        self.assertRegex(step, r"Commit the doc.*\*\*Pull request\.\*\*.*close-check\.py\" \{TICKET\} --cleanup"
                               r".*git worktree remove")
        self.assertRegex(step, r"`--pr-open` when the pull request is open")
        self.assertRegex(step, r"`could not delete:`[^#]*! rm ")


class LedgerTest(unittest.TestCase):
    """A record can add the last steps of an earlier ticket to that ticket's ledger, which has to be committed too."""

    DESIGN = "skills/wf-design/SKILL.md"
    SMALL = "skills/wf-design/references/small-ticket.md"
    BUILD = "skills/wf-build/SKILL.md"
    CLOSE = "skills/wf-close/SKILL.md"
    DISCOVER = "skills/wf-discover/SKILL.md"

    def test_each_commit_of_the_ledger_takes_the_others_that_the_record_printed(self):
        for path, commit in (
                (self.DESIGN, r"Commit only the ticket's own files[^#]*?token-ledger/\{TICKET\}\.csv`, "
                              r"and every other ledger that the record printed"),
                (self.SMALL, r"just before the commit, in one Bash call, and put `\{specDir\}/token-ledger/\{TICKET\}\.csv` in it, "
                             r"and every other ledger that the record printed"),
                (self.BUILD, r"Commit only the ledger and every other it printed, by name"),
                (self.CLOSE, r"doc close-out including `\{specDir\}/token-ledger/\{TICKET\}\.csv`, "
                             r"every other ledger that the record printed")):
            with self.subTest(path):
                self.assertRegex(one_line(read(path)), commit)

    def test_only_the_discovery_which_commits_nothing_adds_no_tails(self):
        recording = [path for path in RemovedPartsTest.MARKDOWN if "record-token-usage.py" in read(path)]
        self.assertEqual({os.path.join(PLUGIN, path) for path in
                          (self.DESIGN, self.SMALL, self.BUILD, self.CLOSE, self.DISCOVER)}, set(recording))
        for path in recording:
            with self.subTest(path):
                commands = re.findall(r'^ *python3 .*--phase .*', read(path), re.M)
                self.assertEqual(1, len(commands))
                self.assertEqual(path.endswith(self.DISCOVER), "--no-tails" in commands[0])
        self.assertIn("**Do not commit.**", read(self.DISCOVER))

    def test_the_close_says_that_its_last_steps_are_not_in_the_total_yet(self):
        text = one_line(read(self.CLOSE))
        self.assertRegex(text, r"Show the user the table, and say that the next record, of any ticket, adds the last steps of this close")
        self.assertNotRegex(text, r"not in the total|phases that are not in it")


class SpecStructureTest(unittest.TestCase):
    """What the skills write into a spec keeps to the sections that check-docs.py defines."""

    CLOSE = "skills/wf-close/SKILL.md"
    BUILD = "skills/wf-build/SKILL.md"

    def step(self, number):
        found = re.search(rf"^## Step {number}:.*?(?=^## |\Z)", read(self.CLOSE), re.S | re.M)
        return one_line(found.group(0))

    def test_accepted_gaps_go_into_as_built(self):
        self.assertRegex(self.step(1), r"accept them and record them in As-built under `### Accepted gaps`")
        self.assertNotIn("Open questions", self.step(1))

    def test_later_lines_go_above_the_first_heading(self):
        self.assertRegex(self.step(1), r"every later line for As-built goes above its first `###` heading")
        self.assertRegex(self.step(2), r"Fill in As-built, above its first `###` heading")
        self.assertRegex(self.step(2), r"add a line to its As-built, above its first `###` heading")
        self.assertRegex(one_line(read(self.BUILD)),
                         r"`Not seen failing:` goes into As-built, above its first `###` heading")

    def test_as_built_always_says_something(self):
        self.assertRegex(self.step(2), r"If nothing differs, write that")

    def test_there_is_one_retrospective_in_as_built(self):
        text = self.step(3)
        self.assertRegex(text, r"As-built has one `### Retrospective`, its last heading, below `### Accepted gaps`")
        self.assertRegex(text, r"extend it[^.]*never add a second")
        self.assertNotRegex(text, r"(?<!#)## Retrospective`")

    def test_the_close_leaves_no_token_table_and_no_date_in_the_spec(self):
        text = read(self.CLOSE)
        for gone in ("--artifact", "Token Usage", "updated:"):
            with self.subTest(gone):
                self.assertNotIn(gone, text)

    def test_an_interrupted_close_always_records_the_tokens(self):
        start = self.step(0)
        self.assertRegex(start, r"earlier close was interrupted: fill in what is missing, then always go on from Step 6")
        self.assertNotIn("Step 7", start)

    def test_build_and_close_name_the_sections_of_the_definition(self):
        self.assertIn("against the Chunks table", self.step(1))
        self.assertIn("For each spec that Interfaces and details lists under Earlier specs", self.step(2))
        self.assertIn("(Chunks, Alternatives or As-built)", one_line(read(self.BUILD)))
        for path in (self.CLOSE, self.BUILD):
            with self.subTest(path):
                self.assertNotRegex(read(path), r"\bImplementation\b|\bVerification\b|doc's Context")

    def test_the_archive_step_names_what_is_refused(self):
        text = self.step(7)
        for part in ("`status: built`", "problem in its frontmatter or sections", "`structure: legacy`"):
            with self.subTest(part):
                self.assertIn(part, text)

    def test_a_project_template_keeps_to_the_definition(self):
        for skill in ("wf-design", "wf-init"):
            with self.subTest(skill):
                self.assertRegex(one_line(read(f"skills/{skill}/SKILL.md")),
                                 r"project[^#]*`SPEC_SECTIONS`[^#]*`###` heading")


class ApprovalTest(unittest.TestCase):
    """The user approves from part 1, and what only a draft needs goes; a reopened design gets it back."""

    SKILL = "skills/wf-design/SKILL.md"
    section = BuildTest.section

    def reopen(self):
        return one_line(read("skills/wf-design/references/reopen.md"))

    def test_the_user_approves_from_the_first_four_sections(self):
        self.assertIn("Intent, Decision, Acceptance criteria and Scope", self.section(self.SKILL, "Step 7"))

    def test_the_approval_removes_what_only_a_draft_has(self):
        approval = self.section(self.SKILL, "Step 7")
        self.assertRegex(approval, r"On approval, .*`status: approved`.*remove Open questions and Gates")
        self.assertRegex(approval, r"gate 6 has under `unread:` .*into `unread:` in the frontmatter.*"
                                   r"[Ll]eave the key out when everything was read")
        self.assertNotIn("tick the gates", approval)

    def test_a_reopened_design_gets_its_gates_back(self):
        text = self.reopen()
        self.assertRegex(text, r"Put Gates back\W.*every box ticked except gate 6")
        self.assertRegex(text, r"`unread:` .*out of the frontmatter .*into `next:` on the line of gate 6")

    def test_a_reopened_legacy_spec_is_converted_before_chunks_get_numbers(self):
        text = self.reopen()
        self.assertRegex(text, r"`structure: legacy`.*`SPEC_SECTIONS`.*`unread:` on its old gate 6 line.*"
                               r"run `ticket\.py` again.*New work gets new chunk numbers")

    def test_no_skill_dates_a_spec(self):
        self.assertNotIn("updated:", read(self.SKILL))


class RarePathsTest(unittest.TestCase):
    """The paths that most runs of /wf-design skip are read only when taken."""

    SKILL = "skills/wf-design/SKILL.md"
    SMALL = "skills/wf-design/references/small-ticket.md"
    REOPEN = "skills/wf-design/references/reopen.md"
    section = BuildTest.section

    def assert_moved(self, path, sentences):
        skill, reference = one_line(read(self.SKILL)), one_line(read(path))
        for text in sentences:
            with self.subTest(text):
                self.assertIn(text, reference)
                self.assertNotIn(text, skill)

    def test_the_design_skill_stays_small(self):
        self.assertLessEqual(len(read(self.SKILL).encode("utf-8")), 24500)

    def test_the_small_ticket_is_read_when_the_tier_is_confirmed(self):
        self.assertRegex(self.section(self.SKILL, "Step 2:"),
                         r"user confirm or override.*For \*\*small\*\*: [^.]*\. Read `references/small-ticket\.md`")
        self.assert_moved(self.SMALL, ("**Check it.**", "**Offer a review**", "**Commit** after a pass",
                                       "**Pull request:** follow", "**Jira**, if active", "**Finish:**"))

    def test_the_steps_to_reopen_are_read_when_the_user_agrees(self):
        self.assertRegex(self.section(self.SKILL, "Step 1"),
                         r"offer \(AskUserQuestion\) to reopen the design\. On yes, read `references/reopen\.md`")
        self.assert_moved(self.REOPEN, ("--restore", "Set `status: draft`", "**With `structure: legacy`",
                                        "**Put Gates back**", "Chunks that are done stay", "Earlier build review:"))


class PlanQuestionTest(unittest.TestCase):
    """Tier, branch and readers are one question, and the implementer is part of the approval."""

    SKILL = "skills/wf-design/SKILL.md"
    TIERS = "skills/wf-design/references/tiers.md"
    SMALL = "skills/wf-design/references/small-ticket.md"
    section = BuildTest.section
    paragraph = ReviewRoundTest.paragraph

    def test_one_question_has_the_tier_the_branch_and_the_readers(self):
        self.assertRegex(self.section(self.SKILL, "Step 2:"), r"tier, branch and readers, in one question")
        plan = self.section(self.TIERS, "The plan")
        for part in ("**Tier:**", "**Branch:**", "**Readers:**"):
            with self.subTest(part):
                self.assertIn(part, plan)
        self.assertRegex(plan, r'"Go on with this plan"[^.]*first[^.]*"Change a part"')

    def test_the_branch_is_asked_again_only_when_the_plan_did_not_settle_it(self):
        self.assertRegex(self.section(self.SKILL, "Step 3"), r"default branch, unless the user chose it in the plan")
        self.assertRegex(one_line(read(self.SMALL)), r"default branch, unless the user chose it in the plan")

    def test_the_readers_are_kept_in_the_doc_and_asked_again_only_for_a_reason(self):
        self.assertRegex(self.section(self.TIERS, "The plan"), r"line of gate 6[^.]*`next: first round, goldfish and critic`")
        self.assertRegex(self.paragraph("First round."), r"ask about the critic only when [^.]*missing[^.]*new risk")

    def test_the_implementer_is_named_in_the_approval_without_a_question(self):
        approval = self.section(self.SKILL, "Step 7")
        self.assertRegex(approval, r"In the text of the approval question, not as one of its own, propose the implementer model and effort")
        self.assertRegex(approval, r'"Approve" or "Change something first"')
        self.assertNotIn("In the same question, propose the implementer", approval)

    def test_a_medium_design_asks_five_questions(self):
        asked = self.section(self.TIERS, "What is asked")
        self.assertRegex(asked, r"five questions")
        self.assertEqual(["plan", "problem", "placement", "approval", "pull request"],
                         re.findall(r"\d\. \*\*The ([^*]+)\*\*", asked))


class ResearcherTest(unittest.TestCase):
    """In a design, researchers read the code; the session reads it only in a narrow case."""

    SKILL = "skills/wf-design/SKILL.md"
    section = BuildTest.section

    def test_the_design_sends_researchers_before_it_reads_code(self):
        step = self.section(self.SKILL, "Step 4")
        self.assertIn("`phiwer:researcher`", step)
        self.assertLess(step.index("`phiwer:researcher`"), step.index("How to behave while planning"))

    def test_no_text_offers_reading_the_code_as_an_equal_choice(self):
        for path in (self.SKILL, "skills/wf-design/references/architecture-decision.md"):
            with self.subTest(path):
                self.assertNotRegex(one_line(read(path)), r"(?i)(?:read|look in) the code,? or dispatch")


class SectionNamesTest(unittest.TestCase):
    """No text of the plugin names a section that a spec no longer has."""

    FILES = [*DOCS,
             *sorted(path for folder in ("skills", "agents", "references")
                     for path in glob.glob(os.path.join(PLUGIN, folder, "**/*.md"), recursive=True))]
    ALLOWED = re.compile(r"Interfaces and details|### (?:Interfaces|Rollout)\b|Architecture decision made by the user"
                         r'|heading "C4 diagrams"')
    WORD = r"(?:Problem|Context|Plan|Interfaces|Rollout)\b"
    GONE = re.compile(r"Architecture decision|Boundaries|\bImplementation\b|Token Usage|Verification in older docs"
                      r'|["`](?:#+ )?C4 diagrams["`]|C4 diagrams["`]? section'
                      rf'|["`](?:#+ )?{WORD}["`]|{WORD}["`]? section|\b(?:the doc\'s|[Ii]n|[Uu]nder) (?:the )?{WORD}')

    def gone(self, text):
        text = re.sub(r"^#{1,6} .*$", "", text, flags=re.M)  # a file's own headings
        return self.GONE.findall(self.ALLOWED.sub("-", one_line(text)))

    def test_no_text_names_a_section_that_is_gone(self):
        self.assertGreater(len(self.FILES), 20)
        for path in self.FILES:
            with self.subTest(path):
                self.assertEqual([], self.gone(read(path)))

    def test_the_search_finds_the_old_names_and_lets_the_new_ones_pass(self):
        for text in ("the Architecture decision section", "up to Boundaries", "the Implementation\ntable",
                     "and Token Usage", 'the "C4 diagrams"', "the C4 diagrams section", "the Problem section",
                     'see "Plan"', "the doc's Context", "files in Context", "Under Rollout", "in\nInterfaces"):
            with self.subTest(text):
                self.assertEqual(1, len(self.gone(text)))
        for text in ("in Interfaces and details", "under `### Rollout`", "# Architecture decision", "## Context",
                     "gate 7, Architecture decision made by the user", 'the heading "C4 diagrams"', "draws C4 diagrams",
                     "in context", "Plan toward the gates"):
            with self.subTest(text):
                self.assertEqual([], self.gone(text))


class LimitsTest(unittest.TestCase):
    """The texts give the word limits that check-spec.py has."""

    def test_the_limits_are_those_of_the_check(self):
        limits = re.search(r"^LIMITS = \{\"medium\": \((\d+), (\d+)\), \"large\": \((\d+), (\d+)\)\}",
                           read("scripts/check-spec.py"), re.M)
        medium_1, medium_2, large_1, large_2 = (f"{int(number):,}" for number in limits.groups())
        rules = read("skills/wf-design/references/writing-a-spec.md")
        self.assertIn(f"| Medium | {medium_1} | {medium_2} |", rules)
        self.assertIn(f"| Large | {large_1} | {large_2} |", rules)
        self.assertRegex(one_line(read("../docs/guide/specs.md")),
                         rf"medium spec has at most {medium_1} words to approve and {medium_2} with the details, "
                         rf"a large one {large_1} and {large_2}")

    def test_the_critic_looks_for_what_part_2_hides(self):
        self.assertRegex(one_line(read("agents/critic.md")),
                         r"could object to .*only in Interfaces and details or Chunks")


class InitTest(unittest.TestCase):
    """/wf-init asks for the settings and writes them; the setups of Jira and the guardrails are references."""

    SKILL = "skills/wf-init/SKILL.md"
    JIRA = "references/jira-setup.md"
    GUARDRAILS = "references/guardrails-setup.md"

    def test_the_skill_stays_small(self):
        self.assertLessEqual(len(read(self.SKILL).encode("utf-8")), 12000)

    def test_generated_agents_and_excerpts_are_gone(self):
        gone = (".claude/context", "upgradeOnly", "localOnly", "replaceAgents", "qa-engineer", "wf-init template",
                "Working agreement")
        paths = glob.glob(os.path.join(PLUGIN, "**/*.md"), recursive=True)
        self.assertTrue(paths)
        for path in paths:
            text = one_line(read(path))
            with self.subTest(path):
                self.assertEqual([], [name for name in gone if name in text])

    def test_the_skill_names_both_setups(self):
        for path in (self.JIRA, self.GUARDRAILS):
            with self.subTest(path):
                self.assertIn("${CLAUDE_PLUGIN_ROOT}/" + path, read(self.SKILL))

    def test_the_jira_setup_names_every_operation(self):
        operations = re.findall(r"^\| `(\w+)`[^|]*\|", JiraTest.section(self, "Operations"), re.M)
        self.assertEqual(7, len(operations))
        setup = read(self.JIRA)
        self.assertEqual([], [name for name in operations if f"`{name}`" not in setup])

    def test_the_jira_setup_keeps_the_statuses(self):
        self.assertRegex(one_line(read(self.JIRA)), r"[Kk]eep `statuses` and `boardUrl` [^.]*unless the user changes them")

    def test_the_guardrails_setup_names_the_paths_and_the_docs_check(self):
        setup = read(self.GUARDRAILS)
        for name in ("protectedPaths", "growOnlyPaths", "shrinkOnlyPaths", "freePaths", "check-docs.py"):
            with self.subTest(name):
                self.assertIn(name, setup)

    def test_the_docs_check_is_proposed_only_when_it_passes(self):
        self.assertRegex(one_line(read(self.GUARDRAILS)),
                         r"[Rr]un the plugin's `check-docs\.py` first.*[Pp]ropose the docs check only when it passes")

    def test_one_table_holds_the_config_keys(self):
        tables = re.findall(r"^\| Key \|.*\n\|[-| ]+\|\n((?:\|.*\n)+)", read(self.SKILL), re.M)
        self.assertEqual(1, len(tables))
        keys = [row.split("|")[1].strip() for row in tables[0].splitlines()]
        self.assertEqual(sorted(["`specDir`", "`designTemplate`", "`roadmapFile`", "`discoveryDir`",
                                 "`worktreesEnabled`", "`jira`"]), sorted(keys))

    def test_a_project_template_needs_gates_but_not_open_questions(self):
        self.assertRegex(one_line(read(self.SKILL)),
                         r"every one required from `approved`, and Gates for the draft\. Open questions is optional")

    def test_every_skill_gets_a_permission_rule(self):
        text = read(self.SKILL)
        for path in SKILLS:
            rule = f"Skill(phiwer:{os.path.basename(os.path.dirname(path))})"
            with self.subTest(rule):
                self.assertIn(rule, text)

    def test_a_second_run_changes_nothing_unasked(self):
        text = one_line(read(self.SKILL))
        for pattern in (r"## Later run .*\"Keep everything\"", r"\"Keep everything\" writes nothing",
                        r"`\{\}` when no value differs",
                        r"existing `\.claude/guardrails\.json` is [^.]*never changed"):
            with self.subTest(pattern):
                self.assertRegex(text, pattern)

    def test_removing_jira_needs_a_confirmation(self):
        self.assertRegex(one_line(read(self.SKILL)), r"existing `jira` block[^.]*confirm[^.]*before you remove")

    def test_the_ignore_rule_is_checked_with_a_file_name(self):
        self.assertIn("git check-ignore -q .claude/workflow/project-config.json", read(self.SKILL))

    def test_the_docs_check_entry_takes_the_options_of_the_run(self):
        self.assertRegex(one_line(read(self.GUARDRAILS)),
                         r"\*\*It passes:\*\*.*same options as the run, `--adr-dir <folder>` included.*\*\*It fails:\*\*")

    def test_an_existing_copy_of_the_docs_check_is_the_one_that_runs(self):
        self.assertRegex(one_line(read(self.GUARDRAILS)),
                         r"When `\.claude/checks/check-docs\.py` exists, run that copy instead")

    def test_the_guardrails_are_written_after_the_last_answer(self):
        self.assertRegex(one_line(read(self.GUARDRAILS)),
                         r"\"Use these\", or after \"Change them\"[^.]*\. In a first run[^.]*only after the last answer")

    def test_every_run_names_a_guardrail_with_another_spec_folder(self):
        text = one_line(read(self.SKILL))
        self.assertEqual(1, text.count("--spec-dir"))
        self.assertRegex(text, r"## Last message .*In every run, when an existing `\.claude/guardrails\.json` has a "
                               r"`--spec-dir` that differs from the chosen `specDir`[^.]*by hand")

    def test_the_guardrails_question_shows_the_free_paths(self):
        question = re.search(r"^### 5\. Guardrails\n.*?(?=^### )", read(self.SKILL), re.S | re.M).group(0)
        self.assertRegex(one_line(question), r"Ask one question that shows [^:]*`freePaths`[^:]*spec folder[^:]*roadmap"
                                             r"[^:]*: \"Use these\"")

    def test_a_new_config_frees_the_spec_folder_and_the_roadmap(self):
        setup = read(self.GUARDRAILS)
        self.assertRegex(one_line(setup), r"\*\*`freePaths`\*\*[^*]*`\{specDir\}/\*\*`[^*]*`roadmapFile`")
        written = json.loads(re.search(r"^## The file\n.*?^```json\n(.*?)^```", setup, re.S | re.M).group(1))
        self.assertEqual("{specDir}/**", written["freePaths"][0])
        self.assertIn("roadmapFile", written["freePaths"][1])

    def test_every_run_names_an_existing_config_without_the_free_paths(self):
        text = one_line(read(self.SKILL))
        covers = r"`freePaths` [^.]*cover [^.]*`specDir` [^.]*`roadmapFile`"
        self.assertRegex(text, r"## Last message .*In every run, .*" + covers + r"[^.]*by hand")
        # "Keep everything" ends without the last message, so the list of settings says it too.
        self.assertRegex(text, r"## Later run 1\. List every setting .*" + covers + r".* 2\. Ask: \"Keep everything\"")

    def test_the_docs_check_is_copied_only_when_it_is_chosen(self):
        self.assertRegex(one_line(read(self.GUARDRAILS)),
                         r"## The file .*copy of the docs check only when that check is in the checks")


class ImplementerModelTest(unittest.TestCase):
    """The default model of the implementer follows the tier, and every place that states it says the same."""

    def test_the_agent_and_the_templates_default_to_sonnet_at_medium_effort(self):
        agent = frontmatter(os.path.join(PLUGIN, "agents", "implementer.md"))
        self.assertEqual(("sonnet", "medium"), (agent["model"], agent["effort"]))
        templates = glob.glob(os.path.join(PLUGIN, "skills/wf-design/references/templates/*.md"))
        self.assertTrue(templates)
        for path in templates:
            with self.subTest(path), open(path, encoding="utf-8") as handle:
                text = handle.read()
                self.assertEqual(["sonnet"], re.findall(r"^implementer:\s*(\w+)", text, re.M))
                self.assertEqual(["medium"], re.findall(r"^implementer_effort:\s*(\w+)", text, re.M))

    def test_a_doc_without_a_model_gets_the_default_of_its_tier(self):
        self.assertIn("`implementer` (default `sonnet`, for a large tier `opus`) and `implementer_effort` "
                      "(default `medium`)", one_line(read("references/dispatch-implementer.md")))

    def test_the_design_proposes_the_model_by_tier(self):
        text = one_line(read("skills/wf-design/SKILL.md"))
        self.assertRegex(text, r"propose the implementer model and effort[^.]*\. Default `sonnet` at `medium` effort for "
                               r"a routine medium ticket[^.]*\. Default `opus` at `medium` effort for a large ticket, and "
                               r"for a medium one that is subtle")


class DispatchTest(unittest.TestCase):
    """The brief and the model of an implementer stand in one reference, which /wf-build and /wf-close read."""

    REFERENCE = "references/dispatch-implementer.md"
    SKILLS = ("skills/wf-build/SKILL.md", "skills/wf-close/SKILL.md")
    section = BuildTest.section

    def test_the_reference_holds_the_brief(self):
        brief = re.search(r"^```\n(.*?)^```", read(self.REFERENCE), re.S | re.M)
        self.assertIsNotNone(brief, "no brief")
        self.assertEqual(["Doc", "Chunk", "Guardrails", "Attempts", "Findings"],
                         re.findall(r"^(\w+):", brief.group(1), re.M))
        self.assertIn('"{PLUGIN_ROOT}/scripts/run-guardrails.py"', brief.group(1))

    def test_the_reference_says_when_a_line_is_left_out_and_writes_the_real_path(self):
        text = one_line(read(self.REFERENCE))
        self.assertRegex(text, r"[Ll]eave the `Guardrails:` line out [^.]*inactive")
        self.assertRegex(text, r"[Ll]eave the `Findings:` line out [^.]*chunk")
        self.assertRegex(text, r"real path[^.]*never `\{PLUGIN_ROOT\}`")

    def test_neither_skill_holds_the_brief_or_the_model_defaults(self):
        for path in self.SKILLS:
            text = read(path)
            for part in (r"^\s*Doc: ", r"^\s*Attempts: \{", r"^\s*Guardrails: ", r"Findings: \.claude",
                         r"default `(sonnet|medium)`", r"for a large tier"):
                with self.subTest(path=path, part=part):
                    self.assertNotRegex(text, re.compile(part, re.M))

    def test_the_build_reads_it_before_the_first_dispatch(self):
        self.assertRegex(self.section(self.SKILLS[0], "Step 1"),
                         r"`\{PLUGIN_ROOT\}` is `\$\{CLAUDE_PLUGIN_ROOT\}`\. Before the first dispatch, and again when it is "
                         r"no longer in context, read `\$\{CLAUDE_PLUGIN_ROOT\}/references/dispatch-implementer\.md`"
                         r".*`phiwer:implementer`")

    def test_the_close_reads_it_before_it_fixes_a_gap(self):
        self.assertRegex(self.section(self.SKILLS[1], "Step 0"), r"`\{PLUGIN_ROOT\}` is `\$\{CLAUDE_PLUGIN_ROOT\}`")
        self.assertRegex(self.section(self.SKILLS[1], "Step 1"),
                         r"\*\*Small:\*\*.*Read `\$\{CLAUDE_PLUGIN_ROOT\}/references/dispatch-implementer\.md`, and again "
                         r"when it is no longer in context.*`phiwer:implementer`")


class SmallTicketTest(unittest.TestCase):
    """A small ticket has no spec and no /wf-close. So it is compared with its own text, and a
    review is offered, never run unasked."""

    SKILL = "skills/wf-design/references/small-ticket.md"

    def items(self):
        """The numbered items for a small ticket, each on one line, by their bold name."""
        small = re.search(r"^For \*\*small\*\*.*", read(self.SKILL), re.S | re.M).group(0)
        found = re.findall(r"^\d\. \*\*([^*]+?)[.:]?\*\*(.*?)(?=^\d\. |\Z)", small, re.S | re.M)
        return {name: one_line(text) for name, text in found}

    def test_the_offer_stands_between_the_checks_and_the_commit(self):
        self.assertEqual(["Compare it with the ticket", "Check it", "Offer a review", "Commit"], list(self.items())[:4])

    def test_each_thing_the_ticket_asks_for_is_done_or_left_out_with_a_reason(self):
        items = self.items()
        compare = items["Compare it with the ticket"]
        self.assertRegex(compare, r"Before you change anything, list each thing that [^.]*description[^.]*`roadmapFile`")
        self.assertRegex(compare, r"`done`[^.]*`left out: <reason>`")
        self.assertRegex(compare, r"Show the list")
        self.assertRegex(compare, r"left out without the user's yes, the roadmap entry is not marked complete")
        self.assertRegex(items["Commit"], r"list of item 1 [^.]*in the commit message")
        for name in ("Check it", "Commit"):
            with self.subTest(name):
                self.assertRegex(items[name], r"mark it complete[^.]*if item 1 allows it")

    def test_a_ticket_with_many_parts_is_proposed_as_medium_or_as_two(self):
        tiers = one_line(read("skills/wf-design/references/tiers.md"))
        self.assertRegex(tiers, r"A tier in the roadmap is a proposal")
        self.assertRegex(tiers, r"more than three things to do, or changes more than four files[^.]*as medium or as two tickets")
        self.assertRegex(tiers, r"Tests, documentation of the change, the version and the roadmap do not count")

    def test_the_review_is_offered_by_size_or_risk_and_runs_only_on_a_yes(self):
        offer = self.items()["Offer a review"]
        self.assertRegex(offer, r"more than two files, tests not counted, or a risky path")
        self.assertIn("AskUserQuestion", offer)
        self.assertRegex(offer, r"Otherwise don't ask")
        for option in ('"No review"', '"Review"'):
            with self.subTest(option):
                self.assertIn(option, offer)
        self.assertNotIn("tokens", offer)
        self.assertIn("tests not counted", one_line(read("skills/wf-design/references/tiers.md")))

    def test_there_is_one_review_and_its_fixes_are_checked_again(self):
        offer = self.items()["Offer a review"]
        self.assertIn("`phiwer:code-reviewer`", offer)
        self.assertRegex(offer, r"do item 2 again, with three new runs at most\. There is no second review")

    def test_the_reviewer_knows_the_brief_of_a_change_without_a_doc(self):
        agent = one_line(read("agents/code-reviewer.md"))
        for label in ("Goal:", "Change:", "Files:"):
            with self.subTest(label):
                self.assertIn(label, read(self.SKILL))
                self.assertIn(f"`{label}`", agent)

    def test_the_tokens_are_recorded_before_the_commit(self):
        commit = self.items()["Commit"]
        self.assertRegex(commit, r"record-token-usage\.py\" --phase small --ticket \"\{TICKET\}\" --ledger-dir")
        self.assertRegex(commit, r"\*\*Tokens,\*\* unless the user said not to: [^.]*in one Bash call")
        self.assertRegex(commit, r"fails or writes no file, go on without it\. Record once")

    def test_a_roadmap_or_ledger_that_is_not_free_is_in_the_pass(self):
        items = self.items()
        self.assertRegex(items["Check it"], r"`roadmapFile`[^.]*not under `freePaths`[^.]*before the run")
        self.assertRegex(items["Commit"], r"ledger[^.]*not under `freePaths`[^.]*item 2 once more")


class ElsewhereTest(unittest.TestCase):
    """What the skills do with a ticket that is on another branch, and how a close goes on from `closed`."""

    REFERENCE = "references/elsewhere.md"
    CLOSE = "skills/wf-close/SKILL.md"
    SMALL = "skills/wf-design/references/small-ticket.md"
    section = BuildTest.section

    def test_each_skill_reads_the_reference_before_it_looks_for_the_worktree(self):
        # `elsewhere` has no `worktree:` line, and the checked-out state is not the one to act on.
        for skill, step in (("wf-design", "Step 1:"), ("wf-build", "Step 0"), ("wf-close", "Step 0")):
            with self.subTest(skill):
                start = self.section(f"skills/{skill}/SKILL.md", step)
                self.assertRegex(start, r"With `state: elsewhere`, first read "
                                        r"`\$\{CLAUDE_PLUGIN_ROOT\}/references/elsewhere\.md` and follow it\..*`worktree:`")
                self.assertRegex(start, r"[Ss]how (the user )?each `hint:` line")

    def test_the_user_chooses_between_the_branch_and_what_is_checked_out(self):
        text = one_line(read(self.REFERENCE))
        self.assertRegex(text, r"AskUserQuestion")
        self.assertRegex(text, r'"Go to the branch"[^"]*which checkout changes[^"]*run `next:`[^"]*'
                               r"made a worktree, enter that one[^\"]*run the script again")
        self.assertRegex(text, r'"Go on here"[^.]*only with a `here:` line[^"]*`--here`[^"]*every later call[^.]*session')
        self.assertRegex(text, r"`git worktree repair` can end with an error although it worked")
        self.assertRegex(text, r"`next: ask the user`[^.]*no command")

    def test_the_design_names_the_commits_before_the_tier(self):
        self.assertRegex(self.section("skills/wf-design/SKILL.md", "Step 1:"),
                         r"`none`:\*\* start at Step 2\. With a `commits:` line, first [^.]*tell the user")

    def test_the_close_goes_on_from_closed(self):
        start, tokens, end = (self.section(self.CLOSE, f"Step {number}") for number in (0, 6, 7))
        self.assertRegex(start, r"`closed`: [^-]*item 4, then go on from Step 6")
        self.assertRegex(start, r"`status` is `superseded`, stop")
        self.assertRegex(start, r"interrupted close left can stay, but not with `spec in base: yes`")
        self.assertRegex(tokens, r"started with `spec in base: yes`[^.]*skip this step and items 1 to 4 of Step 7")
        self.assertRegex(end, r"\*\*Archive the spec\*\*, unless the close started with `closed`")
        self.assertRegex(end, r"interrupted close has updated it already, only ask to push")
        self.assertRegex(end, r"`statuses\.inReview` already[^.]*no second comment")
        self.assertRegex(end, r"`--pr-open` when the pull request is open or merged")
        self.assertIn("spec in base: ", read("scripts/close-check.py"))

    def test_a_small_ticket_cleans_up_after_the_pull_request(self):
        self.assertRegex(one_line(read(self.SMALL)),
                         r"\*\*Pull request:\*\*.*\*\*Clean up:\*\*.*scripts/close-check\.py\" \{TICKET\} --cleanup"
                         r".*`--pr-open` when the pull request is open.*\*\*Finish:\*\*")


class DocsTest(unittest.TestCase):
    """The README and the guide link to each other and to the plugin, and each link has to lead somewhere."""

    @staticmethod
    def prose(path):
        return re.sub(r"^ *```.*?^ *```", "", read(path), flags=re.M | re.S)

    def anchors(self, path):
        """The anchors of the headings, as GitHub makes them."""
        return [re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
                for heading in re.findall(r"^#{1,6} (.+)$", self.prose(path), re.M)]

    def test_each_link_leads_somewhere(self):
        self.assertGreater(len(DOCS), 5)
        for path in DOCS:
            for target in re.findall(r"\]\(([^)\s]+)\)", self.prose(path)):
                if "://" in target:
                    continue
                with self.subTest(path, target=target):
                    name, _, anchor = target.partition("#")
                    file = os.path.normpath(os.path.join(os.path.dirname(path), name)) if name else path
                    self.assertTrue(os.path.exists(file))
                    if anchor:
                        self.assertIn(anchor, self.anchors(file))

    def test_the_limits_of_the_gate_stand_once(self):
        # Two lists, kept the same by hand, lost a limit that still held.
        reference = os.path.join(PLUGIN, "references/guardrails.md")
        self.assertIn("limits", self.anchors(reference))
        guide = self.prose(os.path.join(REPO, "docs/guide/guardrails-reference.md"))
        section = re.search(r"^## Limits\n(.*?)(?=^## |\Z)", guide, re.M | re.S).group(1)
        self.assertIn("](../../phiwer/references/guardrails.md#limits)", section)
        self.assertNotRegex(section, r"(?m)^\s*[-*] ")

    def test_the_readme_links_to_each_page_of_the_guide(self):
        text = read(DOCS[0])
        for path in DOCS[1:]:
            with self.subTest(path):
                self.assertIn(f"](docs/guide/{os.path.basename(path)})", text)


if __name__ == "__main__":
    unittest.main()
