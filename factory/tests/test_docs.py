"""Tests of the documentation: the links, the `factory` commands, the skills and the JSON blocks that the docs
show have to exist and be valid. They read the files only, and start no session and no LLM.
Run with:
python3 -m unittest factory.tests.test_docs
"""
import contextlib
import functools
import io
import json
import os
import posixpath
import re
import shlex
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [REPO]

from factory import cli, workflow, workspace  # noqa: E402
from factory.common import FactoryError, guardrails  # noqa: E402

DOCS = ["README.md", "docs/reference.md", "docs/upgrading.md", "factory/README.md",
        "phiwer/references/guardrails.md"]
UPGRADING = "docs/upgrading.md"

FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([^`\s]*)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
INLINE_CODE = re.compile(r"`([^`\n]+(?:\n[^`\n]+)?)`")
LINK = re.compile(r"!?\[([^\]]*)\]\(\s*<?([^)\s>]*)>?(?:\s+\"[^\"]*\")?\s*\)")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
SKILL = re.compile(r"/phiwer:([A-Za-z0-9_-]+)")
PLACEHOLDER = re.compile(r"^[<\[]")
TOP_OPTIONS = {"--version", "--help"}


def read(path):
    with open(os.path.join(REPO, *path.split("/")), encoding="utf-8") as handle:
        return handle.read().replace("\r\n", "\n")


def blocks(text):
    """The fenced blocks: (language, body, line number of the fence) per block."""
    found, fence, lang, body, start = [], None, "", [], 0
    for number, line in enumerate(text.split("\n"), 1):
        match = FENCE.match(line)
        if fence is None:
            if match:
                fence, lang, body, start = match.group(1), match.group(2).lower(), [], number
        elif match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2):
            found.append((lang, "\n".join(body), start))
            fence = None
        else:
            body.append(line)
    return found


def prose(text):
    """The text with every fenced block blanked, line for line."""
    lines, fence = [], None
    for line in text.split("\n"):
        match = FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)
            lines.append("")
        elif fence is not None:
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2):
                fence = None
            lines.append("")
        else:
            lines.append(line)
    return "\n".join(lines)


def slug(heading):
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(text):
    """The anchors that GitHub makes from the headings outside code fences."""
    seen, result = {}, []
    for line in prose(text).split("\n"):
        match = HEADING.match(line)
        if not match:
            continue
        base = slug(match.group(2))
        count = seen.get(base, 0)
        seen[base] = count + 1
        result.append(base if count == 0 else f"{base}-{count}")
    return result


def broken_links(path, text):
    """The relative links and images outside code whose file does not exist, or whose anchor is not in it."""
    problems = []
    plain = INLINE_CODE.sub(lambda m: "x" * len(m.group(0).split("\n")[0]), prose(text))
    folder = posixpath.dirname(path)
    for match in LINK.finditer(plain):
        target = match.group(2)
        if not target or SCHEME.match(target):
            continue
        file_part, _, anchor = target.partition("#")
        if file_part:
            rel = posixpath.normpath(posixpath.join(folder, file_part))
            full = os.path.join(REPO, *rel.split("/"))
            if rel.startswith("..") or not os.path.exists(full):
                problems.append(f"link to a missing file: {target}")
                continue
        else:
            rel = path
        if anchor:
            if file_part and not os.path.isfile(os.path.join(REPO, *rel.split("/"))):
                problems.append(f"link with an anchor to a folder: {target}")
            elif anchor not in anchors(text if not file_part else read(rel)):
                problems.append(f"link to a missing anchor: {target}")
    return problems


def _words(line):
    try:
        return shlex.split(line, comments=True)
    except ValueError:
        return line.split("#", 1)[0].split()


def commands(text):
    """The `factory` commands in fenced blocks and in inline code, as lists of words."""
    found = []
    for _, body, _ in blocks(text):
        lines = body.split("\n")
        index = 0
        while index < len(lines):
            line = lines[index].strip()
            index += 1
            if line.startswith("$ "):
                line = line[2:].lstrip()
            if line.split(" ", 1)[0] != "factory":
                continue
            while line.endswith("\\") and index < len(lines):
                line = line[:-1] + " " + lines[index].strip()
                index += 1
            found.append(_words(line))
    for match in INLINE_CODE.finditer(prose(text)):
        words = _words(match.group(1).replace("\n", " "))
        if len(words) > 1 and words[0] == "factory":
            found.append(words)
    return found


def _help(*argv):
    out = io.StringIO()
    with mock.patch.dict(os.environ, {"COLUMNS": "1000"}), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            cli.main([*argv, "--help"])
        except SystemExit:
            pass
    return out.getvalue()


@functools.lru_cache(maxsize=None)
def subcommands():
    match = re.search(r"\{([a-z,-]+)\}", _help())
    return tuple(match.group(1).split(",")) if match else ()


@functools.lru_cache(maxsize=None)
def options(subcommand):
    return frozenset(re.findall(r"(?<![\w-])--[A-Za-z0-9][A-Za-z0-9-]*", _help(subcommand)))


def unknown_commands(text):
    """The `factory` commands whose subcommand or option does not exist, and the `/phiwer:` skills without a
    folder in phiwer/skills/."""
    problems = []
    for words in commands(text):
        shown = " ".join(words)
        rest = [w.strip("[]") for w in words[1:]]
        before = []
        while rest and rest[0].startswith("-"):
            before.append(rest.pop(0).split("=", 1)[0])
        if not rest:
            problems += [f"unknown option {o} in: {shown}" for o in before if o not in TOP_OPTIONS]
            continue
        sub = words[1 + len(before)]
        if PLACEHOLDER.match(sub):
            continue
        if sub not in subcommands():
            problems.append(f"unknown command {sub} in: {shown}")
            continue
        problems += [f"unknown option {o} in: {shown}" for o in before if o not in TOP_OPTIONS]
        known = options(sub)
        for word in rest[1:]:
            option = word.split("=", 1)[0]
            if option.startswith("--") and option not in known:
                problems.append(f"unknown option {option} in: {shown}")
    for name in sorted(set(SKILL.findall(text))):
        if not os.path.isdir(os.path.join(REPO, "phiwer", "skills", name)):
            problems.append(f"unknown skill /phiwer:{name}")
    return problems


def _guardrails_problems(raw, text):
    try:
        with mock.patch.object(guardrails, "show_from_commit", return_value=text):
            loaded = guardrails.load_config(REPO, "HEAD")
    except guardrails.GuardrailError as exc:
        return [str(exc)]
    problems = [f"unknown key {k}" for k in raw if k != "version" and k not in loaded]
    check_keys = set(guardrails_check_keys())
    for check in raw.get("checks", []):
        problems += [f"unknown key checks[].{k}" for k in check if k not in check_keys]
    return problems


def _config_problems(text):
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(os.path.join(root, ".factory"))
        with open(os.path.join(root, ".factory", "config.json"), "w", encoding="utf-8") as handle:
            handle.write(text)
        try:
            workflow.load_config(root)
        except FactoryError as exc:
            return [str(exc)]
    return []


def _repos_problems(text):
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(os.path.join(root, ".factory"))
        with open(os.path.join(root, *workspace.LIST.split("/")), "w", encoding="utf-8") as handle:
            handle.write(text)
        try:
            workspace.load(root)
        except FactoryError as exc:
            return [str(exc)]
    return []


def repos_blocks(text):
    """The `json` blocks with the key `repos`: the lists of repos of a workspace."""
    found = []
    for lang, body, line in blocks(text):
        if lang != "json":
            continue
        try:
            raw = json.loads(body)
        except ValueError:
            continue
        if isinstance(raw, dict) and "repos" in raw:
            found.append((body, line))
    return found


def invalid_configs(text):
    """The `json` blocks that are not valid JSON, or that their loader refuses."""
    problems = []
    for lang, body, line in blocks(text):
        if lang != "json":
            continue
        try:
            raw = json.loads(body)
        except ValueError as exc:
            problems.append(f"block at line {line}: not valid JSON ({exc})")
            continue
        if not isinstance(raw, dict):
            continue
        if "checks" in raw:
            found = _guardrails_problems(raw, body)
        elif "repos" in raw:
            found = _repos_problems(body)
        elif "version" in raw and "doc" not in raw:
            found = _config_problems(body)
        else:
            found = []
        problems += [f"block at line {line}: {p}" for p in found]
    return problems


def guardrails_keys():
    """The keys that guardrails.load_config returns, those of a check as checks[].<key>."""
    text = '{"version": 1, "checks": [{"id": "a", "run": "b"}]}'
    with mock.patch.object(guardrails, "show_from_commit", return_value=text):
        loaded = guardrails.load_config(REPO, "HEAD")
    return sorted(loaded) + [f"checks[].{k}" for k in guardrails_check_keys()]


def guardrails_check_keys():
    text = '{"version": 1, "checks": [{"id": "a", "run": "b"}]}'
    with mock.patch.object(guardrails, "show_from_commit", return_value=text):
        return sorted(guardrails.load_config(REPO, "HEAD")["checks"][0])


def schema_keys():
    """Every key of config.schema.json other than $schema, nested ones as design.command or workers.<name>.model."""
    with open(os.path.join(REPO, "factory", "schemas", "config.schema.json"), encoding="utf-8") as handle:
        schema = json.load(handle)
    keys = []
    for key, value in schema["properties"].items():
        if key == "$schema":
            continue
        keys.append(key)
        keys += [f"{key}.{k}" for k in value.get("properties", {})]
        extra = value.get("additionalProperties")
        if isinstance(extra, dict):
            keys += [f"{key}.<name>.{k}" for k in extra.get("properties", {})]
    return keys


def first_column(text, heading):
    """The words in backticks in the first column of the first table under the first heading that starts with
    `heading`."""
    lines = prose(text).split("\n")
    start = next((i for i, line in enumerate(lines)
                  if HEADING.match(line) and HEADING.match(line).group(2).startswith(heading)), None)
    if start is None:
        return None
    cells, in_table = [], False
    for line in lines[start + 1:]:
        if HEADING.match(line):
            break
        if line.startswith("|"):
            in_table = True
            cell = line.strip().strip("|").split("|")[0]
            cells += re.findall(r"`([^`]+)`", cell)
        elif in_table:
            break
    return cells


class ValidTest(unittest.TestCase):
    def doc(self, path):
        full = os.path.join(REPO, *path.split("/"))
        self.assertTrue(os.path.isfile(full), f"{path} is missing")
        return read(path)

    def test_every_doc_exists(self):
        for path in DOCS:
            self.doc(path)

    def test_links_lead_to_files_and_headings(self):
        problems = [f"{path}: {p}" for path in DOCS for p in broken_links(path, self.doc(path))]
        self.assertEqual(problems, [])

    def test_commands_options_and_skills_exist(self):
        problems = [f"{path}: {p}" for path in DOCS if path != UPGRADING
                    for p in unknown_commands(self.doc(path))]
        self.assertEqual(problems, [])

    def test_factory_readme_shows_every_subcommand(self):
        shown = {words[1] for words in commands(self.doc("factory/README.md")) if len(words) > 1}
        self.assertTrue(subcommands())
        self.assertEqual(sorted(set(subcommands()) - shown), [])

    def test_json_blocks_are_accepted(self):
        problems = [f"{path}: {p}" for path in DOCS for p in invalid_configs(self.doc(path))]
        self.assertEqual(problems, [])

    def test_factory_readme_lists_every_config_key(self):
        shown = first_column(self.doc("factory/README.md"), "Config keys")
        self.assertIsNotNone(shown, "factory/README.md has no heading Config keys")
        self.assertEqual(sorted(set(schema_keys()) - set(shown)), [])

    def test_guardrails_reference_lists_every_config_key(self):
        shown = first_column(self.doc("phiwer/references/guardrails.md"), "Config")
        self.assertIsNotNone(shown, "phiwer/references/guardrails.md has no heading that starts with Config")
        self.assertEqual(sorted(set(guardrails_keys()) - set(shown)), [])

    def test_helpers_report_each_kind_of_error(self):
        path = "docs/example.md"
        text = "# Title\n\n## Two words\n\n"
        self.assertEqual(anchors(text + "## Two words\n```\n# not a heading\n```\n"),
                         ["title", "two-words", "two-words-1"])
        self.assertEqual(anchors("## `factory close` & more\n"), ["factory-close--more"])
        self.assertEqual(len(broken_links(path, text + "[x](missing.md)\n")), 1)
        self.assertEqual(len(broken_links(path, text + "[x](#no-such-heading)\n")), 1)
        self.assertEqual(len(broken_links(path, text + "[x](../README.md#no-such-heading)\n")), 1)
        self.assertEqual(broken_links(path, text + "[x](../factory/README.md#evals) [y](#two-words) [z](https://x.org/a)\n"
                                      "`[x](missing.md)`\n```\n[x](missing.md)\n```\n"), [])
        self.assertEqual(len(unknown_commands("Run `factory destroy X-1`.\n")), 1)
        self.assertEqual(len(unknown_commands("```bash\n$ factory build --fast X-1\n```\n")), 1)
        self.assertEqual(len(unknown_commands("Then /phiwer:wf-close.\n")), 1)
        self.assertEqual(len(unknown_commands("`factory --run X-1`\n")), 1)
        self.assertEqual(len(unknown_commands("```\nfactory check --run X-1\n```\n")), 1)
        self.assertEqual(unknown_commands(
            "`factory status X-1`, `factory\nbuild X-1`, `factory --version`, `factory`, `factory/README.md`,\n"
            "`cd \"$(factory start DEMO-1)\"`, `factory <command> --help`, /phiwer:wf-design\n"
            "```\nfactory check --run-checks X-1   # --fast is a comment\n"
            "factory eval review --trials 5 \\\n    --baseline x.json\n```\n"), [])
        guard = '```json\n{"version": 1, "checks": [], "%s": ["tests/**"]}\n```\n'
        self.assertEqual(len(invalid_configs(guard % "testPath")), 1)
        self.assertEqual(invalid_configs(guard % "testPaths"), [])
        self.assertEqual(len(invalid_configs(
            '```json\n{"version": 1, "checks": [{"id": "a", "run": "b", "timeout": 1}]}\n```\n')), 1)
        config = '```json\n{"version": 1, "worktrees": %s}\n```\n'
        self.assertEqual(len(invalid_configs(config % '"yes"')), 1)
        self.assertEqual(invalid_configs(config % "true"), [])
        self.assertEqual(len(invalid_configs('```json\n{"a": 1,}\n```\n')), 1)
        self.assertEqual(invalid_configs('```json\n{"version": 1, "doc": "x.md", "files": []}\n```\n'), [])


class ReposExampleTest(unittest.TestCase):
    def test_factory_readme_shows_a_list_of_repos_that_load_accepts(self):
        found = repos_blocks(read("factory/README.md"))
        self.assertTrue(found, "factory/README.md shows no json block with repos")
        for body, line in found:
            self.assertEqual(_repos_problems(body), [], f"block at line {line}")

    def test_a_list_with_an_unknown_key_is_refused(self):
        repo = '{"url": "git@github.com:a/b.git", "for": "a thing"%s}'
        text = '```json\n{"version": 1, "repos": {"b": %s}}\n```\n'
        self.assertEqual(invalid_configs(text % (repo % "")), [])
        self.assertEqual(len(invalid_configs(text % (repo % ', "owner": "me"'))), 1)
        self.assertEqual(len(invalid_configs('```json\n{"version": 1, "repos": {}, "extra": 1}\n```\n')), 1)
        self.assertEqual(len(invalid_configs((text % (repo % "")).replace('"b"', '".."'))), 1)


GUIDE_HEADINGS = ["TL;DR", "Who does what", "Set up a project", "Build a feature", "Add your own guardrail",
                  "More rules, step by step", "More"]
TICKET_COMMANDS = ["design", "approve", "build", "close"]
NOT_FOR_SOMEONE_NEW = ["worktree", "jira", "wf-init", "wf-discover", "lens", "factory start"]


def headings(text, level):
    """The headings of exactly `level` outside code fences, as (line index, text)."""
    found = []
    for index, line in enumerate(prose(text).split("\n")):
        match = HEADING.match(line)
        if match and len(match.group(1)) == level:
            found.append((index, match.group(2)))
    return found


def section(text, name):
    """The lines of the `##` section `name`, its heading included, up to the next `##` heading."""
    lines = text.split("\n")
    starts = headings(text, 2)
    for number, (index, title) in enumerate(starts):
        if title == name:
            end = starts[number + 1][0] if number + 1 < len(starts) else len(lines)
            return "\n".join(lines[index:end]).rstrip("\n")
    return None


def fenced_subcommands(text):
    """The subcommands of the `factory` commands in fenced blocks, in their order."""
    only_blocks = "\n".join(f"```\n{body}\n```" for _, body, _ in blocks(text))
    return [words[1] for words in commands(only_blocks) if len(words) > 1]


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.text = read("README.md")

    def section(self, name):
        found = section(self.text, name)
        self.assertIsNotNone(found, f"README.md has no section {name}")
        return found

    def test_length_and_headings(self):
        self.assertLessEqual(len(self.text.rstrip("\n").split("\n")), 300)
        self.assertEqual([title for _, title in headings(self.text, 2)], GUIDE_HEADINGS)
        for name, count in (("Add your own guardrail", 3), ("More rules, step by step", 4)):
            self.assertEqual(len(headings(self.section(name), 3)), count, name)

    def test_tldr_is_short_and_has_no_image(self):
        tldr = self.section("TL;DR")
        self.assertLessEqual(len(tldr.split("\n")), 20)
        self.assertNotIn("![", tldr)
        self.assertNotIn("<img", tldr.lower())

    def test_ticket_commands_in_order_and_nothing_extra(self):
        for name in ("TL;DR", "Build a feature"):
            text = self.section(name)
            shown = [sub for sub in fenced_subcommands(text) if sub in TICKET_COMMANDS]
            firsts = [shown.index(sub) if sub in shown else -1 for sub in TICKET_COMMANDS]
            self.assertNotIn(-1, firsts, f"{name} lacks one of {TICKET_COMMANDS}: {shown}")
            self.assertEqual(firsts, sorted(firsts), f"{name} shows them out of order: {shown}")
            for word in NOT_FOR_SOMEONE_NEW:
                self.assertNotIn(word, text.lower(), f"{name} mentions {word}")

    def test_who_does_what_shows_the_picture(self):
        images = [match.group(1) for match in LINK.finditer(self.section("Who does what"))
                  if match.group(0).startswith("!") and match.group(2) == "docs/who-does-what.svg"]
        self.assertTrue(images, "Who does what does not show docs/who-does-what.svg")
        for lane in ("Human", "Software", "LLM"):
            self.assertIn(lane, images[0])

    def test_helpers_find_sections_and_commands(self):
        text = "# T\n\n## A\n```\n## not a heading\nfactory build X-1\nfactory design X-1\n```\n### B\n## C\n"
        self.assertEqual([t for _, t in headings(text, 2)], ["A", "C"])
        self.assertEqual(section(text, "C"), "## C")
        self.assertEqual(len(headings(section(text, "A"), 3)), 1)
        self.assertEqual(fenced_subcommands(text + "`factory close X-1`\n"), ["build", "design"])


if __name__ == "__main__":
    unittest.main()
