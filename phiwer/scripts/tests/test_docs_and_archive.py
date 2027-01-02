"""Tests for archive-spec.py and check-docs.py in a throwaway repo."""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GITCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "gitconfig")
TEXT = ("Intent", "Decision", "Acceptance criteria", "Scope", "Interfaces and details", "Chunks")


def spec(status, *more, tier="medium", front="", without=()):
    """A spec with every required section but `without`, and with `more` sections, as text, after them."""
    names = [name for name in TEXT if name not in without]
    return (f"---\ntitle: One\nticket: TRA-1\nstatus: {status}\ntier: {tier}\n"
            f"{front}---\n\n# One\n\n"
            + "".join(f"## {name}\nText.\n\n" for name in names) + "".join(more))


def adr(status, *more, front="", without=()):
    """An ADR with its four sections but `without`, and with `more` sections, as text, after them."""
    bodies = {"Context": "Text.", "Decision": "Text.\n\n- **Rule:** Do it.", "Alternatives": "- x: lost.",
              "Consequences": "- y"}
    return (f"---\ntitle: Ids only\nstatus: {status}\nupdated: 2026-12-31\n{front}---\n\n# ADR-1: Ids only\n\n"
            + "".join(f"## {name}\n{body}\n\n" for name, body in bodies.items() if name not in without) + "".join(more))


BUILT = ("## As-built\nAs planned.\n\n", "### Retrospective\nFine.\n")
LINKS = """# One

[code](../../../src/a.java) and [other](tra-2-two.md#plan) and [site](https://e.com/docs/specs/tra/tra-1-one.md)
![image](tra-1-assets/x.png) and `[text](file)`
"""


def linked(status, *more, **kwargs):
    """A spec as from `spec`, with links in it."""
    return spec(status, *more, **kwargs).replace("# One\n", LINKS, 1)


class RepoCase(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=GITCONFIG, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")

    def write(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def read(self, name):
        with open(os.path.join(self.repo, name), encoding="utf-8") as handle:
            return handle.read()

    def exists(self, name):
        return os.path.exists(os.path.join(self.repo, name))

    def git(self, *args):
        return subprocess.run(("git",) + args, cwd=self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE).stdout.decode()

    def script(self, name, *args, folder="."):
        result = subprocess.run([sys.executable, os.path.join(SCRIPTS, name)] + list(args),
                                cwd=os.path.join(self.repo, folder),
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode()


class ArchiveTests(RepoCase):

    OLD, NEW = "docs/specs/tra/tra-1-one.md", "docs/specs/archive/tra/tra-1-one.md"

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.write(self.OLD, linked("built", *BUILT))
        self.write("docs/specs/tra/tra-1-assets/x.png", "x")
        self.write("docs/specs/tra/tra-2-two.md", "---\nticket: TRA-2\nstatus: approved\n---\n"
                   "Earlier: `docs/specs/tra/tra-1-one.md`, [it](tra-1-one.md), [ref]\n\n[ref]: ./tra-1-one.md#plan\n")
        self.write("AGENTS.md", "[spec](docs/specs/tra/tra-1-one.md) [no](docs/specs/tra/tra-1-one.mdx)\n")
        self.write("src/a.java", "")
        self.git("add", "-A")
        self.git("commit", "-qm", "c")

    def test_moves_and_keeps_links(self):
        code, out = self.script("archive-spec.py", self.OLD)
        self.assertEqual(code, 0, out)
        self.assertFalse(self.exists(self.OLD))
        self.assertTrue(self.exists("docs/specs/archive/tra/tra-1-assets/x.png"))
        text = self.read(self.NEW)
        self.assertIn("[code](../../../../src/a.java)", text)
        self.assertIn("[other](../../tra/tra-2-two.md#plan)", text)
        self.assertIn("https://e.com/docs/specs/tra/tra-1-one.md", text)
        self.assertIn("![image](tra-1-assets/x.png) and `[text](file)`", text)
        self.assertIn("`docs/specs/archive/tra/tra-1-one.md`, [it](../archive/tra/tra-1-one.md)",
                      self.read("docs/specs/tra/tra-2-two.md"))
        self.assertIn("[ref]: ../archive/tra/tra-1-one.md#plan", self.read("docs/specs/tra/tra-2-two.md"))
        self.assertEqual(self.read("AGENTS.md"),
                         "[spec](docs/specs/archive/tra/tra-1-one.md) [no](docs/specs/tra/tra-1-one.mdx)\n")
        self.assertIn("links updated: AGENTS.md", out)
        self.assertEqual(self.script("archive-spec.py", self.NEW), (0, "archive: nothing to move\n"))

    def test_restore_undoes_it(self):
        self.script("archive-spec.py", self.OLD)
        self.assertEqual(self.script("archive-spec.py", self.NEW, "--restore")[0], 0)
        self.git("add", "-A")
        self.assertEqual(self.git("diff", "--cached", "--", self.OLD, "AGENTS.md"), "")

    def test_works_from_the_root_when_started_in_a_subfolder(self):
        args = {"src": [self.OLD], "docs": ["specs/tra/tra-1-one.md"], "docs/specs/tra": ["--all"]}
        for folder, given in args.items():
            code, out = self.script("archive-spec.py", *given, folder=folder)
            self.assertEqual(code, 0, out)
            self.assertIn(f"moved: {self.OLD} -> {self.NEW}", out)
            self.assertTrue(self.exists(self.NEW))
            self.assertFalse(self.exists(f"{folder}/docs"))
            self.assertIn("(docs/specs/archive/tra/tra-1-one.md)", self.read("AGENTS.md"))
            code, out = self.script("archive-spec.py", self.NEW, "--restore", folder=folder)
            self.assertEqual(code, 0, out)
            self.git("add", "-A")
            self.assertEqual(self.git("diff", "--cached", "--", self.OLD, "AGENTS.md"), "")

    def test_refuses_a_doc_from_outside_the_spec_dir(self):
        for doc in ("notes/tra-5-x.md", "docs/specs-old/tra/tra-5-x.md"):
            self.write(doc, linked("built", *BUILT).replace("TRA-1", "TRA-5"))
            for more in ([], ["--restore"]):
                code, out = self.script("archive-spec.py", doc, *more)
                self.assertEqual(code, 2, out)
                self.assertIn(f"{doc} is not in docs/specs", out)
            self.assertTrue(self.exists(doc))
        self.assertFalse(self.exists("docs/specs/archive"))

    def refused(self, text, *reasons):
        """The spec with this text is refused for these reasons, and nothing has moved or changed."""
        self.write(self.OLD, text)
        before = self.git("status", "--short", "-uall")
        code, out = self.script("archive-spec.py", self.OLD)
        self.assertEqual(code, 2, out)
        for reason in reasons:
            self.assertIn(reason, out)
        self.assertNotIn("moved:", out)
        self.assertEqual(self.git("status", "--short", "-uall"), before)
        self.assertEqual(self.read(self.OLD), text.replace("\r\n", "\n"))
        self.assertTrue(self.exists("docs/specs/tra/tra-1-assets/x.png"))
        self.assertFalse(self.exists(self.NEW))

    def test_refuses_an_unfinished_spec(self):
        self.refused(linked("approved", *BUILT), "status is approved")
        self.refused(linked("built", "## As-built\n\n", BUILT[1]), "As-built: no text above the first ### heading")
        self.refused(linked("built", BUILT[0]), "As-built: ### Retrospective is missing or empty")

    def test_refuses_a_structure_problem(self):
        self.refused(linked("built", *BUILT, "\n## Limits\nText.\n", without=["Scope"]),
                     "unknown section: Limits", "missing section: Scope")
        self.refused(linked("built", *BUILT).replace("title: One\n", ""), "frontmatter: title is not filled in")
        self.refused(linked("built", *BUILT, "\n## Limits\n").replace("\n", "\r\n"), "unknown section: Limits")

    def test_refuses_a_legacy_spec_that_closes(self):
        for text in (linked("built", *BUILT, front="structure: legacy\n"),
                     "---\nticket: TRA-1\nstatus: built\nstructure: legacy\n---\n## Verification\n"):
            self.refused(text, "structure: legacy")

    def test_a_superseded_spec_needs_no_sections(self):
        few = [name for name in TEXT if name != "Intent"]
        self.refused(linked("superseded", without=few), "frontmatter: superseded-by is not filled in")
        self.write(self.OLD, linked("superseded", without=few, front="superseded-by: TRA-2\n"))
        code, out = self.script("archive-spec.py", self.OLD)
        self.assertEqual(code, 0, out)

    def test_windows_line_ends(self):
        self.write(self.OLD, linked("built", *BUILT).replace("\n", "\r\n"))
        code, out = self.script("archive-spec.py", self.OLD)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.repo, self.NEW), "rb") as handle:
            self.assertNotRegex(handle.read(), rb"[^\r]\n")

    def test_all_and_restore_do_not_judge_the_structure(self):
        self.write(self.OLD, linked("built", "## Limits\n", front="structure: legacy\n"))
        code, out = self.script("archive-spec.py", "--all")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.exists(self.NEW))
        code, out = self.script("archive-spec.py", self.NEW, "--restore")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.exists(self.OLD))

    def test_all(self):
        code, out = self.script("archive-spec.py", "--all")
        self.assertEqual((code, out.count("moved:")), (0, 2))
        self.assertTrue(self.exists("docs/specs/tra/tra-2-two.md"))

    def test_untracked_spec(self):
        self.write("docs/specs/tra/tra-3-x.md", linked("built", *BUILT).replace("TRA-1", "TRA-3"))
        self.assertEqual(self.script("archive-spec.py", "docs/specs/tra/tra-3-x.md")[0], 0)
        self.assertIn("../../../../src/a.java", self.read("docs/specs/archive/tra/tra-3-x.md"))


class CheckDocsTests(RepoCase):

    def setUp(self):
        super().setUp()
        self.write("AGENTS.md", "See [adr](docs/adr/) and `docs/adr/1.md`.\n```\n[x](gone.md)\n```\n")
        self.write("CLAUDE.md", "@AGENTS.md\n")
        self.write("docs/adr/1.md", adr("accepted"))
        self.write("docs/adr/2.md", adr("superseded", front="superseded-by: ADR-1\n"))
        self.write("docs/specs/tra/a.md", spec("approved", "## As-built\n"))
        self.write("docs/specs/archive/tra/b.md", spec("built", *BUILT))

    def check(self, *extra):
        return self.script("check-docs.py", "--adr-dir", "docs/adr", "--spec-dir", "docs/specs", *extra)

    def test_good(self):
        self.assertEqual(self.check("--require-rule"), (0, "docs: OK\n"))

    def test_problems(self):
        cases = [
            ("CLAUDE.md", "Rules.\n", "CLAUDE.md does not import AGENTS.md"),
            ("AGENTS.md", "x\n" * 201, "AGENTS.md: 201 lines, at most 200"),
            ("AGENTS.md", "[a](docs/no.md)\n", "AGENTS.md: docs/no.md does not exist"),
            ("docs/adr/1.md", "# A\n", "docs/adr/1.md: status is 'missing'"),
            ("docs/adr/1.md", adr("proposed | accepted"), "status is 'proposed | accepted'"),
            ("docs/specs/tra/a.md", spec("built", *BUILT), "is built but not archived"),
            ("docs/specs/archive/tra/b.md", spec("draft"), "is in the archive but draft"),
        ]
        for name, text, expected in cases:
            before = self.read(name)
            self.write(name, text)
            code, out = self.check()
            self.assertEqual(code, 1, expected)
            self.assertIn(expected, out)
            self.write(name, before)

    def test_missing_rule_warns(self):
        for text in (adr("accepted").replace("Do it.", "<what>"),
                     "---\nstatus: accepted\nstructure: legacy\n---\n# A\n"):
            self.write("docs/adr/1.md", text)
            code, out = self.check()
            self.assertEqual(code, 0, out)
            self.assertIn("warning: docs/adr/1.md: no '**Rule:**' line", out)
            self.assertEqual(self.check("--require-rule")[0], 1)

    def test_only_claude_md(self):
        os.remove(os.path.join(self.repo, "AGENTS.md"))
        self.write("CLAUDE.md", "Rules.\n")
        self.assertEqual(self.check()[0], 0)

    def found(self, text, name="docs/specs/tra/a.md"):
        """The problems of a spec with this text; those of an archived one without its place."""
        self.write(name, text)
        code, out = self.check()
        os.remove(os.path.join(self.repo, name))
        lines = [line[len(f"- {name}: "):] for line in out.splitlines() if line.startswith(f"- {name}: ")]
        self.assertEqual(code, 1 if lines else 0, out)
        return lines

    def archived(self, text):
        return self.found(text, "docs/specs/archive/tra/c.md")

    def test_unknown_section(self):
        for status in ("draft", "approved"):
            text = spec(status, "## As-built\n", "Text.\n\n## Limits\nText.\n")
            self.assertEqual(self.found(text), ["unknown section: Limits"])
        for status in ("built", "superseded"):
            text = spec(status, *BUILT, "\n## Limits\n", front="superseded-by: TRA-2\n")
            self.assertEqual(self.archived(text), ["unknown section: Limits"])
        for hidden in ("```\n## Limits\n```\n", "~~~~\n~~~\n## Limits\n~~~~\n", "<!-- Later:\n## Limits\n-->\n"):
            self.assertEqual(self.found(spec("approved", "## As-built\n", hidden)), [])

    def test_what_opens_and_closes_a_code_block(self):
        tail = "## As-built\n"
        for line in ("```a``` is code", "  ```a``` is code", "````a``` b```` is code", "```a` b", "``` ```"):
            self.assertEqual(self.found_adr(adr("accepted").replace("Text.", line, 1)), [], line)
            self.assertEqual(self.found(spec("approved", tail).replace("Text.", line, 1)), [], line)
            self.assertEqual(self.found(spec("approved", tail, f"{line}\n## Limits\n")), ["unknown section: Limits"])
        for block in ("```java\n## Limits\n```\n", "    ```\n## Limits\n    ```\n", "````\n```\n## Limits\n````\n",
                      "```\n## Limits\n`````  \n", "~~~ a `b` ~~~\n## Limits\n~~~\n", "~~~\n```\n## Limits\n~~~\n",
                      "```\n```a``` is code\n## Limits\n```\n", "```\n```java\n## Limits\n```\n"):
            self.assertEqual(self.found(spec("approved", tail, block)), [], block)
            self.assertEqual(self.found(spec("approved", tail, block, "## Limits\n")), ["unknown section: Limits"])
        self.assertEqual(self.found(spec("approved", tail, "```\n## Limits\n")), [])

    def test_code_in_the_instructions(self):
        block = "```\n[x](gone.md)\n```\n"
        self.write("CLAUDE.md", f"```a``` is code\n@AGENTS.md\n{block}")
        self.assertEqual(self.check(), (0, "docs: OK\n"))
        self.write("AGENTS.md", f"```a``` is code\n[a](docs/no.md)\n{block}")
        self.assertEqual(self.check(), (1, "docs: PROBLEMS\n- AGENTS.md: docs/no.md does not exist\n"))
        self.write("AGENTS.md", "~~~ a `b` ~~~\n[x](gone.md)\n~~~~\n```\n```a``` is code\n[x](gone.md)\n```\n")
        self.assertEqual(self.check(), (0, "docs: OK\n"))

    def test_order_and_twice(self):
        for status in ("draft", "approved"):
            self.assertEqual(self.found(spec(status, "## As-built\n\n## Scope\nText.\n", without=["Scope"])),
                             ["sections are not in order: Intent, Decision, Acceptance criteria, Scope, "
                              "Interfaces and details, Chunks, Open questions, Gates, As-built"])
            self.assertEqual(self.found(spec(status, "## Chunks\nText.\n\n## As-built\n")),
                             ["section appears twice: Chunks"])

    def test_sections_that_a_status_requires(self):
        few = [name for name in TEXT if name != "Intent"]
        missing = [f"missing section: {name}" for name in few + ["As-built"]]
        self.assertEqual(self.found(spec("draft", "## Gates\n<!-- x -->\n", without=few, tier="large")), [])
        self.assertEqual(self.found(spec("approved", without=few)), missing)
        self.assertEqual(self.archived(spec("built", without=few)), missing)
        self.assertEqual(self.archived(spec("superseded", without=few, front="superseded-by: TRA-2\n")), [])
        for empty in ("", "<!-- one\ntwo -->\n"):
            for name in TEXT:
                text = spec("approved", "## As-built\n").replace(f"## {name}\nText.\n", f"## {name}\n{empty}")
                self.assertEqual(self.found(text), [f"empty section: {name}"])

    def test_each_missing_or_old_section_is_named(self):
        for name in TEXT:
            self.assertEqual(self.found(spec("approved", "## As-built\n", without=[name])),
                             [f"missing section: {name}"])
        self.assertEqual(self.found(spec("approved")), ["missing section: As-built"])
        for name in ("Plan", "Retrospective", "Token Usage (all phases)"):
            self.assertEqual(self.found(spec("approved", "## As-built\n", f"## {name}\nText.\n")),
                             [f"unknown section: {name}"])

    def test_sections_of_a_draft(self):
        more = ("## Open questions\nNone\n\n", "## Gates\n- [x] 1. Problem\n\n")
        expected = ["Open questions: only in a draft", "Gates: only in a draft"]
        self.assertEqual(self.found(spec("draft", *more)), [])
        self.assertEqual(self.found(spec("approved", *more, "## As-built\n")), expected)
        self.assertEqual(self.archived(spec("built", *more, *BUILT)), expected)
        self.assertEqual(self.archived(spec("superseded", *more, front="superseded-by: TRA-2\n")), [])
        for name, text in (("Open questions", "- Who pays?\n"), ("Gates", "")):
            self.assertEqual(self.found(spec("approved", f"## {name}\n{text}\n## As-built\n")),
                             [f"{name}: only in a draft"])

    def test_as_built_of_a_built_spec(self):
        text, retro = "As-built: no text above the first ### heading", "As-built: ### Retrospective is missing or empty"
        gaps = "### Accepted gaps\n- AC4 is not done.\n\n"
        cases = [
            ("As planned.\n\n" + gaps + BUILT[1], []),
            ("", [text, retro]),
            ("<!-- one\ntwo -->\n\n" + BUILT[1], [text]),
            (gaps + BUILT[1], [text]),
            ("As planned.\n\n" + gaps, [retro]),
            ("As planned.\n\n### Retrospective\n", [retro]),
            ("As planned.\n\n### Retrospective\n<!-- x -->\n\n" + gaps, [retro]),
            ("As planned.\n```\n### Retrospective\nFine.\n```\n", [retro]),
            ("```\n### not a heading\n```\n\n" + BUILT[1], []),
        ]
        for body, expected in cases:
            self.assertEqual(self.archived(spec("built", f"## As-built\n{body}")), expected, body)
        self.assertEqual(self.archived(spec("built", BUILT[0], "#" + BUILT[1])), [retro])
        self.assertEqual(self.found(spec("approved", "## As-built\n" + gaps)), [])

    def test_gaps_are_not_open_questions(self):
        gap = "- AC4 is not done.\n"
        for questions in (gap, f"None\n{gap}", "None yet: who pays?\n", f"```\n{gap}```\n"):
            self.assertEqual(self.archived(spec("built", f"## Open questions\n{questions}\n", *BUILT)),
                             ["Open questions: only in a draft"])
        self.assertEqual(self.archived(spec("built", BUILT[0], f"### Accepted gaps\n{gap}\n", BUILT[1])), [])

    def test_legacy(self):
        def old(status):
            return f"---\nticket: TRA-1\nstatus: {status}\nstructure: legacy\n---\n## Verification\n"
        self.assertEqual(self.archived(old("built")), [])
        self.assertEqual(self.archived(old("superseded")), [])
        self.assertEqual(self.found(old("built")), ["is built but not archived; run /wf-close"])
        self.assertEqual(self.archived(old("built").replace("ticket: TRA-1\n", "")),
                         ["frontmatter: ticket is not filled in"])
        for status in ("draft", "approved"):
            self.assertEqual(self.found(spec(status, "## As-built\n", front="structure: legacy\n")),
                             ["frontmatter: structure is legacy, which only a built or superseded one may be"])
        self.assertEqual(self.archived(spec("built", *BUILT, front="structure: old\n")),
                         ["frontmatter: structure is 'old', not legacy"])

    def test_frontmatter(self):
        good = spec("approved", "## As-built\n")
        cases = [
            ("title: One\n", "", "frontmatter: title is not filled in"),
            ("title: One\n", 'title: ""\n', "frontmatter: title is not filled in"),
            ("ticket: TRA-1", "ticket: <TICKET-ID>", "frontmatter: ticket is not filled in"),
            ("tier: medium", "tier: small", "frontmatter: tier must be medium or large"),
            ("status: approved", "status: Approved",
             "status is 'Approved', not one of draft, approved, built, superseded"),
            ("status: approved\n", "", "status is 'missing', not one of draft, approved, built, superseded"),
        ]
        for old, new, expected in cases:
            self.assertEqual(self.found(good.replace(old, new)), [expected])
        self.assertEqual(self.found(good.replace("tier: medium", "tier: medium   # medium | large")), [])
        for more in ("updated:\n", "unread: AC4, chunk 2\n"):
            self.assertEqual(self.found(spec("approved", "## As-built\n", front=more)), [])
        self.assertEqual(self.found(good.replace("\n", "\r\n")), [])
        for value in ("", "superseded-by:\n", "superseded-by:    # the ticket\n"):
            self.assertEqual(self.archived(spec("superseded", front=value)),
                             ["frontmatter: superseded-by is not filled in"])

    def test_placeholders_in_the_frontmatter(self):
        for title in ("Keep latency < 5 ms", "Keep latency <5 ms", "Keep 3 < x and y > 4", '"a <= b: c -> d"',
                      "Return List<String>", "Use `<dialog>` for questions", "<"):
            self.assertEqual(self.found(spec("draft").replace("title: One", f"title: {title}")), [], title)
            self.assertEqual(self.found_adr(adr("accepted").replace("title: Ids only", f"title: {title}")), [], title)
        for title in ("<Feature name>", "Add <Feature name> to orders", '"<the decision>"', "Keep x < 5 for <orders>",
                      "<...>"):
            self.assertEqual(self.found(spec("draft").replace("title: One", f"title: {title}")),
                             ["frontmatter: title is not filled in"], title)
        self.assertEqual(self.found_adr(adr("accepted").replace("2026-12-31", "<YYYY-MM-DD>")),
                         ["frontmatter: updated is not filled in"])

    def test_placeholders_of_the_bundled_templates(self):
        folder = os.path.join(SCRIPTS, "..", "skills", "wf-design", "references")
        names = [os.path.join("templates", name) for name in sorted(os.listdir(os.path.join(folder, "templates")))]
        self.assertEqual(len(names), 3)
        for name in names + ["adr-template.md"]:
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                text = handle.read()
            text = text[text.index("---\ntitle:"):]
            keys = ["title", "updated"] if name == "adr-template.md" else ["title", "ticket"]
            found = self.found_adr(text) if name == "adr-template.md" else self.found(text)
            self.assertEqual([line for line in found if line.startswith("frontmatter:")],
                             [f"frontmatter: {key} is not filled in" for key in keys], name)

    ADR_STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")

    def found_adr(self, text):
        return self.found(text, "docs/adr/3.md")

    def test_adr_unknown_section_order_and_twice(self):
        for status in self.ADR_STATUSES:
            def one(*more, **kwargs):
                return self.found_adr(adr(status, *more, front="superseded-by: ADR-2\n", **kwargs))
            self.assertEqual(one("## Limits\nText.\n"), ["unknown section: Limits"])
            self.assertEqual(one("```\n## Limits\n```\n"), [])
            self.assertEqual(one("## Context\nText.\n", without=["Context"]),
                             ["sections are not in order: Context, Decision, Alternatives, Consequences"])
            self.assertEqual(one("## Consequences\nText.\n"), ["section appears twice: Consequences"])

    def test_adr_sections_that_a_status_requires(self):
        few = ["Context", "Alternatives", "Consequences"]
        for status in self.ADR_STATUSES:
            loose = status == "proposed"
            front = "superseded-by: ADR-2\n"
            self.assertEqual(self.found_adr(adr(status, front=front, without=few)),
                             [] if loose else [f"missing section: {name}" for name in few])
            self.assertEqual(self.found_adr(adr(status, front=front).replace("- y", "<!-- y -->")),
                             [] if loose else ["empty section: Consequences"])

    def test_adr_status_is_in_the_frontmatter(self):
        missing = "status is 'missing', not one of proposed, accepted, rejected, deprecated, superseded"
        good = adr("accepted")
        self.assertEqual(self.found_adr(good), [])
        self.assertEqual(self.found_adr(good.replace("\n", "\r\n")), [])
        without = good.replace("status: accepted\n", "")
        self.assertEqual(self.found_adr(without.replace("## Context\n", "- **Status:** accepted\n\n## Context\n")),
                         [missing])
        self.assertEqual(self.found_adr(without.replace("## Context\n", "## Status\naccepted\n\n## Context\n")),
                         [missing, "unknown section: Status"])
        self.assertEqual(self.found_adr(adr("Accepted")), [missing.replace("missing", "Accepted")])

    def test_adr_frontmatter(self):
        good = adr("accepted")
        for key, line in (("title", "title: Ids only\n"), ("updated", "updated: 2026-12-31\n")):
            self.assertEqual(self.found_adr(good.replace(line, "")), [f"frontmatter: {key} is not filled in"])
        self.assertEqual(self.found_adr(good.replace("title: Ids only", 'title: "Ids: only"')), [])
        for front in ("", "superseded-by:   # the ADR\n"):
            self.assertEqual(self.found_adr(adr("superseded", front=front)),
                             ["frontmatter: superseded-by is not filled in"])
        self.assertEqual(self.found_adr(adr("accepted", front="structure: old\n")),
                         ["frontmatter: structure is 'old', not legacy"])

    def test_adr_legacy(self):
        for status in self.ADR_STATUSES:
            text = f"---\nstatus: {status}\nstructure: legacy\n---\n# A\n\n**Rule:** Do it.\n\n## Status\n"
            self.assertEqual(self.found_adr(text), [])
            self.assertEqual(len(self.found_adr(text.replace(f"status: {status}", "status: done"))), 1)

    def test_which_files_are_specs(self):
        self.assertIn("status is 'missing', not one of draft, approved, built, superseded",
                      self.found("# One\n", "docs/specs/b2b/b2b-1-one.md"))
        notes = "docs/specs/notes.md"
        self.assertIn("frontmatter: ticket is not filled in", self.found("---\nstatus: draft\n---\n", notes))
        self.assertIn("status is 'missing', not one of draft, approved, built, superseded",
                      self.found("---\nticket: TRA-1\n---\n", notes))
        self.assertEqual(self.found("---\ntitle: Notes\n---\n## Limits\n", notes), [])


class ThisRepoTests(RepoCase):

    OPEN = "- docs/specs/cw/cw-13-"  # written in the sections of before CW-13, until it is archived

    def test_the_docs_check_passes(self):
        self.repo = os.path.abspath(os.path.join(SCRIPTS, "..", ".."))
        _, out = self.script("check-docs.py", "--spec-dir", "docs/specs")
        first, *found = out.splitlines()
        self.assertIn(first, ("docs: OK", "docs: PROBLEMS"))
        self.assertEqual([line for line in found if not line.startswith(self.OPEN)], [])


if __name__ == "__main__":
    unittest.main()
