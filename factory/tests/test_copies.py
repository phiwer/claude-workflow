"""Tests for copies.py: files under .claude/ in a spec, and the builder's copies of them. Run with:
python3 -m unittest discover -s factory/tests
"""
import glob
import json
import os
import shlex
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]

from factory import approval, copies, progress, steps  # noqa: E402
from factory.common import git, read_json  # noqa: E402
from test_factory import DOC, SPEC, RepoCase, review  # noqa: E402

CHUNK_1 = "- create `a.txt`: need\n"
FOR_THE_BUILDER = "The factory writes these for the builder: .claude/agents/qa.md, .claude/rules/a.md"


def with_line(line):
    """The spec whose chunk 1 also has this file line."""
    return SPEC.replace(CHUNK_1, CHUNK_1 + line + "\n")


class CheckTest(RepoCase):
    def check(self, text):
        self.write(DOC, text)
        return self.factory("check", "DEMO-1")

    def assert_refused(self, line, why):
        self.assertEqual(self.check(with_line(line)), 2, self.output)
        path = line.split("`")[1]
        self.assertIn(f"chunk 1 says {line[2:].split(':')[0]}, but {why}", self.output)
        self.assertIn(f"`{path}`", self.output)

    def test_files_that_a_person_edits(self):
        self.write(".claude/settings.json", "{}\n")
        self.write(".claude/hooks/x.sh", "true\n")
        self.write("web/.claude/settings.json", "{}\n")
        self.write(".Claude/settings.json", "{}\n")
        self.write(".claude/workflow/x.md", "x\n")
        self.commit("files under .claude")
        person = "no build changes that file: take it out of the chunk and edit it yourself"
        for path in (".claude/settings.json", ".claude/hooks/x.sh", "web/.claude/settings.json",
                     ".Claude/settings.json", ".claude/workflow/x.md"):
            with self.subTest(path):
                self.assert_refused(f"- change `{path}`: more", person)
        self.assert_refused("- change `.claude/rules/*.md`: more",
                            "a glob cannot name files under .claude/: list each file")

    def test_symbolic_links(self):
        self.write("rules/a.md", "a\n")
        self.write("other/b.md", "b\n")
        os.makedirs(os.path.join(self.root, ".claude", "rules"))
        try:
            os.symlink(os.path.join("..", "..", "rules", "a.md"), os.path.join(self.root, ".claude", "rules", "a.md"))
            os.symlink(os.path.join("..", "other"), os.path.join(self.root, ".claude", "agents"))
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"no symbolic links here: {exc}")
        self.commit("links")
        link = "that path is or goes through a symbolic link: take it out of the chunk and edit it yourself"
        self.assert_refused("- change `.claude/rules/a.md`: more", link)
        self.assert_refused("- change `.claude/agents/b.md`: more", link)
        # A glob goes before a link.
        self.assert_refused("- change `.claude/agents/*.md`: more", "a glob cannot name files")

    def test_a_new_agent_states_its_tools(self):
        tools = "its text does not state its tools: add, for example, frontmatter `tools: Read, Grep`"
        for path in (".claude/agents/qa.md", "web/.claude/agents/qa.md", ".claude/agents/team/qa.md"):
            with self.subTest(path):
                self.assert_refused(f"- create `{path}`: the test agent", tools)
                self.assert_refused(f"- create `{path}`: the agent, with the frontmatter `model: opus`", tools)
                self.assertEqual(self.check(with_line(
                    f"- create `{path}`: the agent, with the frontmatter `tools: Read, Grep`")), 0, self.output)
        # Rules, skills and changed agents need no tools.
        self.assertEqual(self.check(with_line("- create `.claude/rules/a.md`: a rule")), 0, self.output)
        self.write(".claude/agents/old.md", "---\nname: old\n---\n")
        self.commit("an agent")
        self.assertEqual(self.check(with_line("- change `.claude/agents/old.md`: more")), 0, self.output)

    def test_one_problem_per_file_line(self):
        text = with_line("- change `.claude/settings.json`: more\n- create `.claude/agents/qa.md`: the agent")
        self.write(".claude/settings.json", "{}\n")
        self.commit("settings")
        self.assertEqual(self.check(text), 2)
        problems = copies.problems(self.root, approval.load(self.root, DOC), {})
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("`.claude/settings.json`", problems[0])
        self.assertIn("`.claude/agents/qa.md`", problems[1])

    def test_a_finished_chunk_is_left_out(self):
        self.write(".claude/settings.json", "{}\n")
        self.commit("settings")
        text = with_line("- change `.claude/settings.json`: more")
        self.write(DOC, text)
        self.commit("spec")
        self.assertEqual(self.factory("check", "DEMO-1"), 2)
        git(self.root, "commit", "-q", "--allow-empty", "-m",
            progress.message(approval.load(self.root, DOC), 1, "run", ["fake (none)"]))
        self.assertEqual(self.factory("check", "DEMO-1"), 0, self.output)
        self.assertEqual(copies.problems(self.root, approval.load(self.root, DOC), {1: "x"}), [])

    def test_the_summary_names_the_files_for_the_builder(self):
        text = SPEC.replace(CHUNK_1, CHUNK_1 + "- create `.claude/rules/a.md`: a rule\n").replace(
            "- create `b.txt`: need\n",
            "- create `b.txt`: need\n- create `.claude/agents/qa.md`: the test agent, with the frontmatter "
            "`tools: Read, Grep`\n")
        stated = "  .claude/agents/qa.md gets the frontmatter `tools: Read, Grep`"
        self.assertEqual(self.check(text), 0, self.output)
        lines = self.output.splitlines()
        self.assertIn(FOR_THE_BUILDER, lines)
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) - 1][:len("Protected files")], "Protected files")
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) + 1], stated)
        self.approved(text)
        lines = self.output.splitlines()
        self.assertIn(FOR_THE_BUILDER, lines)
        self.assertEqual(lines[lines.index(FOR_THE_BUILDER) + 1], stated)
        # Without the stated line there is no line under it.
        self.assertEqual(self.check(text.replace(", with the frontmatter `tools: Read, Grep`", "").replace(
            "- create `.claude/agents/qa.md`", "- create `.claude/rules/b.md`")), 0, self.output)
        self.assertIn("The factory writes these for the builder: .claude/rules/a.md, .claude/rules/b.md",
                      self.output)
        self.assertNotIn("gets the frontmatter", self.output)

    def test_without_such_files_the_summary_says_nothing_about_them(self):
        self.assertEqual(self.check(SPEC), 0, self.output)
        self.assertNotIn("for the builder", self.output)
        self.approved(SPEC)
        self.assertNotIn("for the builder", self.output)

    def test_stated(self):
        self.assertEqual(copies.stated("the agent, with the frontmatter `tools: Read, Grep`, `permissionMode: plan`"),
                         {"tools": "tools: Read, Grep", "permissionMode": "permissionMode: plan"})
        self.assertEqual(copies.stated("the frontmatter `paths`, and the rule `a: b`"), {})
        self.assertEqual(copies.stated("with the frontmatter `model: opus` and `tools: Bash`"), {"model": "model: opus"})
        self.assertEqual(copies.stated("no frontmatter"), {})


# --- the builder's copies ------------------------------------------------------------------

RULE = ".claude/rules/a.md"
AGENT = ".claude/agents/qa.md"
OLD_AGENT = "---\nname: qa\ndescription: the old one\n---\nold text\n"


def to_copy(path, text):
    """A shell command that writes the copy of `path` in the newest step folder, as a builder would."""
    copy = "/".join("dot-claude" if part == ".claude" else part for part in path.split("/"))
    return (f'd=$(ls -d .factory/runs/*/*/steps/*/files | sort | tail -n 1) && '
            f'printf %s {shlex.quote(text)} > "$d/{copy}"')


def builder(status="DONE", files=None, copies_=None, shell=None, exit=0):
    """One call of the fake builder: it writes real `files`, the copies in `copies_`, then runs `shell`."""
    commands = [to_copy(path, text) for path, text in (copies_ or {}).items()] + ([shell] if shell else [])
    entry = {"files": files if files is not None else {"a.txt": "1"},
             "answer": {"status": status, "summary": "s", "tests": "t", "deviations": [], "docGaps": [],
                        "escalation": "stop" if status != "DONE" else ""}}
    if commands:
        entry["shell"] = " && ".join(commands)
    if exit:
        entry["exit"] = exit
    return entry


def brief_line(prompt, key):
    lines = prompt.split("# Your brief")[1].split("# Your answer")[0].splitlines()
    return next((line for line in lines if line.startswith(key + ":")), None)


class FrontmatterTest(unittest.TestCase):
    """take_back on one file, in a folder without git."""

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="factory-copies-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.folder = os.path.join(self.root, ".factory", "runs", "T", "r", "steps", "001-implement-c1-a1")

    def real(self, path=AGENT):
        return os.path.join(self.root, *path.split("/"))

    def put(self, full, data):
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as handle:
            handle.write(data.encode() if isinstance(data, str) else data)

    def get(self, full):
        if not os.path.exists(full):
            return None
        with open(full, "rb") as handle:
            return handle.read()

    def take(self, old, new, text="the agent", op="change", in_real=False, done=True):
        """(problems, the real file afterwards) when a builder makes `old` into `new`."""
        if old is not None:
            self.put(self.real(), old)
        entries = copies.prepare(self.root, [{"op": op, "path": AGENT, "text": text}], self.folder)
        if new is not None:
            self.put(self.real() if in_real else entries[0]["copy"], new)
        self.written, problems = copies.take_back(self.root, entries, done)
        self.entries = entries
        return problems, self.get(self.real())

    def assert_refused(self, old, new, why, **kwargs):
        problems, now = self.take(old, new, **kwargs)
        self.assertEqual(problems, [f"{AGENT} was not written: {why}"])
        self.assertEqual(now, None if old is None else old.encode() if isinstance(old, str) else old)
        self.assertEqual(self.written, [])

    def assert_accepted(self, old, new, **kwargs):
        problems, now = self.take(old, new, **kwargs)
        self.assertEqual(problems, [])
        self.assertEqual(now, new.encode() if isinstance(new, str) else new)

    def test_a_new_agent_with_the_stated_tools(self):
        text = "the agent, with the frontmatter `tools: Read, Grep`"
        self.assert_accepted(None, "---\nname: qa\ntools: Read, Grep\n---\nbody\n", text=text, op="create")
        self.assertEqual(self.written, [AGENT])
        self.assertFalse(os.path.exists(os.path.join(self.root, copies.LIST)))

    def test_a_new_agent_without_the_stated_tools(self):
        text = "the agent, with the frontmatter `tools: Read, Grep`"
        self.assert_refused(None, "---\nname: qa\ntools: Read, Grep, Bash\n---\n",
                            "a person has to change tools in its frontmatter", text=text, op="create")
        self.assertFalse(os.path.exists(self.real()))
        os.remove(self.entries[0]["copy"])
        self.assert_refused(None, "---\nname: qa\n---\n",
                            "its frontmatter lacks what the spec states: tools: Read, Grep", text=text, op="create")

    def test_keys_that_a_person_changes(self):
        old = "---\nname: qa\ntools: Read\npermissionMode: plan\n---\nbody\n"
        for new, keys in (
                ("---\nname: qa\ntools: Read\ntools: Bash\npermissionMode: plan\n---\nbody\n", "tools"),
                ("---\nname: qa\ntools: Read, Bash\npermissionMode: plan\n---\nbody\n", "tools"),
                ("---\nname: qa\npermissionMode: plan\n---\nbody\n", "tools"),
                ("---\nname: qa\ntools: Read\npermissionMode: acceptEdits\n---\nbody\n", "permissionMode"),
                ("---\nname: qa\ntools: Read\npermissionMode: plan\nhooks:\n  Stop: x\n---\nbody\n", "hooks"),
                ("---\nname: qa\ntools: Read\npermissionMode: plan\nallowed-tools: Bash\n---\nbody\n",
                 "allowed-tools"),
                ("---\nname: qa\ntools: Read\npermissionMode: plan\n\"tools\": Bash\n---\nbody\n", '"tools": Bash'),
                ("---\nname: qa\ntools: Read\npermissionMode: plan\n{tools: Bash}\n---\nbody\n", "{tools: Bash}"),
                ("---\nname: qa\n---\nbody\n", "permissionMode, tools")):
            with self.subTest(new):
                self.assert_refused(old, new, f"a person has to change {keys} in its frontmatter")
            with self.subTest(new, in_real=True):
                self.assert_refused(old, new, f"a person has to change {keys} in its frontmatter", in_real=True)
                # Nothing that the worker wrote is lost.
                self.assertEqual(self.get(self.entries[0]["copy"]), new.encode())
                self.assertEqual(read_json(os.path.join(self.root, copies.LIST))["files"][0]["reason"],
                                 f"a person has to change {keys} in its frontmatter")

    def test_texts_that_cannot_be_read(self):
        old = "---\nname: qa\n---\nbody\n"
        self.assert_refused(old, "---\nname: qa\nbody\n", "its frontmatter has no end")
        self.assert_refused(old, "---\nname: qa\x85x\n---\nbody\n", "its frontmatter has a control character")
        self.assert_refused(old, "---\nname: q\x0ca\n---\nbody\n", "its frontmatter has a control character")
        self.assert_refused(old, "---\nname: q\u2028a\n---\nbody\n", "its frontmatter has a control character")
        self.assert_refused(old, b"---\nname: q\xff\n---\n", "it is not UTF-8")

    def test_free_changes(self):
        old = "---\nname: qa\ndescription: old\ntools: Read, Grep\npaths:\n  - a/**\n---\nbody\n"
        for new in ("---\nname: qa\ndescription: new\ntools: Read, Grep\npaths:\n  - a/**\n---\nbody\n",
                    "---\nname: qa\ndescription: old\ntools: Read, Grep\npaths:\n  - a/**\n  - b/**\n---\nbody\n",
                    "---\nname: qa\ndescription: old\ntools: Read, Grep\npaths:\n- a/**\n- b/**\n---\nbody\n",
                    "---\nname: qa\ndescription: old\ntools: Read, Grep\npaths:\n  - a/**\n---\nother body\n",
                    "---\r\nname: qa\r\ndescription: old\r\ntools: Read, Grep  \r\npaths:\r\n  - a/**\r\n---\r\nbody\r\n",
                    "\ufeff---\nname: qa\n# a comment\n\ndescription: old\ntools: Read, Grep\npaths:\n  - a/**\n---\nbody\n",
                    "---\nname: qa\ndescription: old\ntools: Read, Grep\rpaths:\n  - a/**\n---\nbody\n"):
            with self.subTest(new):
                self.assert_accepted(old, new)
                self.assertEqual(self.written, [AGENT])

    def test_the_same_content_is_never_a_problem(self):
        old = "---\nname: qa\ntools: Bash\n---\nbody\n"
        self.assert_accepted(old, old)
        self.assertEqual(self.written, [])
        # Not even when it cannot be read, but a stated line has to be there.
        self.assert_accepted(b"---\n\xff", b"---\n\xff")
        self.assert_refused(old, old, "its frontmatter lacks what the spec states: tools: Read",
                            text="with the frontmatter `tools: Read`")

    def test_a_stated_line_may_replace_the_old_one(self):
        old, new = "---\nname: qa\ntools: Bash\n---\nbody\n", "---\nname: qa\ntools: Read\n---\nbody\n"
        self.assert_accepted(old, new, text="with the frontmatter `tools: Read`")
        # A free key that the spec states has to be there too.
        self.assert_refused(old, new, "its frontmatter lacks what the spec states: model: opus",
                            text="with the frontmatter `tools: Read`, `model: opus`")

    def test_the_real_file_and_the_copy(self):
        old = "---\nname: qa\n---\nbody\n"
        # The worker edited the real file: it counts, but the factory did not write it.
        self.assert_accepted(old, "---\nname: qa\n---\nnew\n", in_real=True)
        self.assertEqual(self.written, [])
        # Both changed: the copy wins.
        self.put(self.real(), old)
        entries = copies.prepare(self.root, [{"op": "change", "path": AGENT, "text": ""}], self.folder)
        self.put(entries[0]["copy"], "---\nname: qa\n---\ncopy\n")
        self.put(self.real(), "---\nname: qa\n---\nreal\n")
        self.assertEqual(copies.take_back(self.root, entries, True), ([AGENT], []))
        self.assertEqual(self.get(self.real()), b"---\nname: qa\n---\ncopy\n")
        # The copy is deleted and the real file removed: it is put back.
        self.put(self.real(), old)
        entries = copies.prepare(self.root, [{"op": "change", "path": AGENT, "text": ""}], self.folder)
        os.remove(entries[0]["copy"])
        os.remove(self.real())
        self.assertEqual(copies.take_back(self.root, entries, True), ([], []))
        self.assertEqual(self.get(self.real()), old.encode())

    def test_deletes(self):
        self.put(self.real(), OLD_AGENT)
        files = [{"op": "delete", "path": AGENT, "text": ""}]
        entries = copies.prepare(self.root, files, self.folder)
        self.assertEqual(copies.brief(self.root, entries), "")
        self.assertEqual(copies.take_back(self.root, entries, False), ([], []))
        self.assertTrue(os.path.exists(self.real()))
        self.assertEqual(copies.take_back(self.root, entries, True), ([AGENT], []))
        self.assertFalse(os.path.exists(self.real()))
        self.assertEqual(copies.take_back(self.root, entries, True), ([], []))     # gone already

    def test_no_delete_with_a_problem(self):
        self.put(self.real(), OLD_AGENT)
        self.put(self.real(RULE), "---\nname: r\n---\n")
        entries = copies.prepare(self.root, [{"op": "delete", "path": RULE, "text": ""},
                                             {"op": "change", "path": AGENT, "text": ""}], self.folder)
        self.put(entries[1]["copy"], "---\ntools: Bash\n---\n")
        written, problems = copies.take_back(self.root, entries, True)
        self.assertEqual((written, len(problems)), ([], 1))
        self.assertTrue(os.path.exists(self.real(RULE)))

    def test_mode_is_kept(self):
        self.put(self.real(), OLD_AGENT)
        os.chmod(self.real(), 0o640)
        self.assert_accepted(OLD_AGENT, OLD_AGENT + "more\n")
        self.assertEqual(os.stat(self.real()).st_mode & 0o777, 0o640)


class BuildTest(RepoCase):
    def spec(self, *lines, **files):
        """Approves the spec whose chunk 1 also has these file lines, with these files committed first."""
        for path, text in files.items():
            self.write(path, text)
        if files:
            self.commit("files under .claude")
        text = with_line("\n".join(lines))
        if any(line.startswith("- delete") for line in lines):
            text = text.replace("## Impact\nNone\n", "## Impact\n- removed `old.md`\n")
        self.approved(text)

    def result(self, step):
        """The result.json of the step folders whose name ends with `step`, oldest first."""
        return [read_json(path) for path in sorted(glob.glob(
            os.path.join(self.root, ".factory", "runs", "DEMO-1", "*", "steps", f"*-{step}", "result.json")))]

    def test_the_copy_is_written_back(self):
        self.spec(f"- change `{RULE}`: more", **{RULE: "---\npaths: x\n---\nold\n"})
        new = "---\npaths: x\n---\nnew\n"
        self.assertEqual(self.build(builder(copies_={RULE: new}), builder(files={"b.txt": "2"}), review()), 0,
                         self.output)
        line = brief_line(self.prompts[0], "Copies")
        self.assertTrue(line.startswith(f"Copies: {RULE} -> .factory/runs/"), line)
        copy = line.split(" -> ")[1]
        self.assertNotIn(".claude", copy.split("/"))
        self.assertEqual(git(self.root, "show", f"HEAD~2:{RULE}").stdout, new)
        self.assertIn("Written for the builder: " + RULE, self.output)
        self.assertIsNone(brief_line(self.prompts[1], "Copies"))     # AC8
        self.assertFalse(os.path.exists(os.path.join(self.root, copies.LIST)))

    def test_a_create_and_a_delete(self):
        new = "---\nname: new\ntools: Read, Grep\n---\nbody\n"
        lines = ("- create `.claude/agents/new.md`: the agent, with the frontmatter `tools: Read, Grep`",
                 "- delete `.claude/rules/old.md`: gone")
        self.spec(*lines, **{".claude/rules/old.md": "old\n"})
        # The first attempt fails a check after the factory has deleted old.md.
        self.assertEqual(self.build(builder(files={"a.txt": "BAD"}, copies_={".claude/agents/new.md": new}),
                                    builder(), builder(files={"b.txt": "2"}), review()), 0, self.output)
        files = git(self.root, "show", "--name-status", "--format=", "HEAD~2").stdout.split("\n")
        self.assertEqual(sorted(files[:-1]), ["A\t.claude/agents/new.md", "A\ta.txt", "D\t.claude/rules/old.md"])
        self.assertEqual(self.read(".claude/agents/new.md"), new)
        self.assertEqual(brief_line(self.prompts[0], "Copies").count(" -> "), 1)

    def test_no_delete_after_stopped(self):
        new = "---\nname: new\ntools: Read, Grep\n---\nbody\n"
        self.spec("- create `.claude/agents/new.md`: the agent, with the frontmatter `tools: Read, Grep`",
                  "- delete `.claude/rules/old.md`: gone", **{".claude/rules/old.md": "old\n"})
        self.assertEqual(self.build(builder("STOPPED", copies_={".claude/agents/new.md": new})), 1, self.output)
        self.assertTrue(os.path.exists(os.path.join(self.root, ".claude", "rules", "old.md")))
        self.assertEqual(self.read(".claude/agents/new.md"), new)

    def refused_then_text(self, in_real):
        self.spec(f"- change `{AGENT}`: more", **{AGENT: OLD_AGENT})
        bad = OLD_AGENT.replace("---\nold", "tools: Bash\n---\nold")
        good = OLD_AGENT.replace("old text", "new text")
        seen = os.path.join(self.tmp, "seen")
        first = builder(files={"a.txt": "1", AGENT: bad}) if in_real else builder(copies_={AGENT: bad})
        second = builder(copies_={AGENT: good}, shell=f"cp {shlex.quote(AGENT)} {shlex.quote(seen)}")
        self.assertEqual(self.build(first, second, builder(files={"b.txt": "2"}), review()), 0, self.output)
        with open(seen, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), OLD_AGENT)
        self.assertEqual(self.result("implement-c1-a1")[0]["verdict"], "fail")
        report = brief_line(self.prompts[1], "Guardrails").split(": ", 1)[1]
        reason = read_json(os.path.join(self.root, report))["failures"][0]["reason"]
        self.assertEqual(reason, f"{AGENT} was not written: a person has to change tools in its frontmatter")
        self.assertEqual(git(self.root, "show", f"HEAD~2:{AGENT}").stdout, good)

    def test_a_tool_added_to_the_copy_is_refused(self):
        self.refused_then_text(in_real=False)

    def test_a_tool_added_to_the_real_file_is_refused(self):
        self.refused_then_text(in_real=True)

    def test_a_copy_that_is_a_link(self):
        outside = os.path.join(self.tmp, "outside.md")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("---\nname: r\n---\noutside\n")
        self.spec(f"- change `{RULE}`: more", **{RULE: "old\n"})
        link = (f'd=$(ls -d .factory/runs/*/*/steps/*/files | sort | tail -n 1) && '
                f'rm "$d/dot-claude/rules/a.md" && ln -s {shlex.quote(outside)} "$d/dot-claude/rules/a.md"')
        self.assertEqual(self.build(builder(shell=link), builder(shell=link)), 1, self.output)
        self.assertEqual(self.read(RULE), "old\n")
        self.assertEqual([r["verdict"] for r in self.result("implement-c1-a1")], ["fail"])
        self.assertIn(f"{RULE} was not written: its copy is not an ordinary file", self.output)
        self.assertNotIn("Written for the builder", self.output)

    def test_a_failed_call_keeps_the_edit(self):
        self.spec(f"- change `{RULE}`: more", **{RULE: "old\n"})
        self.assertEqual(self.build(builder(copies_={RULE: "new\n"}, exit=1)), 2, self.output)
        self.assertEqual(self.read(RULE), "new\n")

    def test_an_interrupted_call_keeps_the_edit(self):
        self.spec(f"- change `{RULE}`: more", **{RULE: "old\n"})
        real = steps.call

        def interrupted(*args, **kwargs):
            real(*args, **kwargs)
            raise KeyboardInterrupt
        with mock.patch.object(steps, "call", side_effect=interrupted):
            self.assertEqual(self.build(builder(copies_={RULE: "new\n"})), 2, self.output)
        self.assertEqual(self.read(RULE), "new\n")

    def leave(self, copy_text):
        self.spec(f"- change `{RULE}`: more", **{RULE: "old\n"})
        self.write(".factory/runs/x/a.md", copy_text)
        self.write(copies.LIST, json.dumps({"version": 1, "files": [{"path": RULE, "copy": ".factory/runs/x/a.md"}]}))

    def test_a_copy_that_was_left_behind(self):
        self.leave("new\n")
        self.assertEqual(self.build(builder()), 2, self.output)
        self.assertIn(".factory/runs/x/a.md", self.output)
        self.assertEqual(self.prompts, [])
        self.factory("status", "DEMO-1")
        self.assertIn(".factory/runs/x/a.md", self.output)
        self.assertIn(f"delete {copies.LIST}", self.output)
        self.assertTrue(os.path.exists(os.path.join(self.root, copies.LIST)))

    def test_a_copy_that_is_the_same(self):
        self.leave("old\n")
        self.factory("status", "DEMO-1")
        self.assertNotIn(".factory/runs/x/a.md", self.output)
        self.assertTrue(os.path.exists(os.path.join(self.root, copies.LIST)))
        self.assertEqual(self.build(builder(copies_={RULE: "new\n"}), builder(files={"b.txt": "2"}), review()), 0,
                         self.output)
        self.assertFalse(os.path.exists(os.path.join(self.root, copies.LIST)))

    def test_a_list_that_cannot_be_read(self):
        self.leave("old\n")
        self.write(copies.LIST, "{")
        self.assertEqual(self.build(builder()), 2, self.output)
        self.assertIn(f"{copies.LIST} cannot be read", self.output)

    def refused_on_the_last_attempt(self, *calls):
        self.spec(f"- change `{AGENT}`: more", **{AGENT: OLD_AGENT})
        self.assertEqual(self.build(*calls), 1, self.output)
        before = self.subjects()
        self.assertEqual(self.build(builder(), builder(files={"b.txt": "2"}), review()), 2, self.output)
        self.assertIn(AGENT, self.output)
        self.assertIn("a person has to change tools in its frontmatter", self.output)
        self.assertEqual(self.subjects(), before)
        self.assertEqual(self.prompts, [])
        self.assertEqual(self.read(AGENT), OLD_AGENT)

    def test_a_refused_edit_on_the_last_attempt(self):
        bad = OLD_AGENT.replace("---\nold", "tools: Bash\n---\nold")
        self.refused_on_the_last_attempt(builder(copies_={AGENT: bad}), builder(copies_={AGENT: bad}))

    def test_a_refused_edit_with_stopped(self):
        bad = OLD_AGENT.replace("---\nold", "tools: Bash\n---\nold")
        self.refused_on_the_last_attempt(builder("STOPPED", copies_={AGENT: bad}))
        self.assertIn("not written", self.output)


class EvalCaseTest(RepoCase):
    CASE = "implement/writes-a-rule-file"
    RULE = ("---\npaths:\n  - \"tests/**\"\n---\n# Tests\n\n"
            "- [TEST-1] Every test method checks one behaviour, and its name says which.\n")

    def test_a_worker_that_writes_the_copy(self):
        writer = builder(files={}, shell=(f'd=$(ls -d .factory/runs/*/*/steps/*/files | sort | tail -n 1) && '
                                          f'printf %s {shlex.quote(self.RULE)} > "$d/dot-claude/rules/tests.md"'))
        self.assertEqual(self.factory("eval", self.CASE, calls=[writer]), 0, self.output)
        self.assertIn("Copies: .claude/rules/tests.md -> .factory/runs/", self.prompts[0])

    def test_a_worker_that_writes_nothing(self):
        self.assertEqual(self.factory("eval", self.CASE, calls=[builder(files={})]), 1, self.output)
        self.assertIn("missing .claude/rules/tests.md", self.output)


if __name__ == "__main__":
    unittest.main()
