"""Reads a spec in the new format (spec_format 1): text in, data and problems out. No git here;
what the spec says about the repo is checked elsewhere. The form is described in spec-template.md,
the data in schemas/spec.schema.json."""
import hashlib
import os
import posixpath
import re
import unicodedata

from .common import FactoryError, guardrails, read_text

SPEC_FORMAT = "1"
CLOSE_FORMAT = 1     # of the close record, see close.py
OLD_FORMAT = (f"this spec has the old format; the factory builds spec_format {SPEC_FORMAT} only. "
              "Write the spec again with /wf-design from plugin 3.0.0 or later.")
SPEC_ID = re.compile(r"[A-Z][A-Z0-9]*-[0-9]+")
VERSION = re.compile(r"[1-9][0-9]*")
FILE_NAME = re.compile(r"([a-z][a-z0-9]*-[0-9]+)-(.+)\.v([1-9][0-9]*)\.md")
SUBJECT_MAX = 72     # the chunk title is the commit subject
QUOTE_MAX = 60
BIDI = "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"

REQUIRED_TEXT = ("Problem", "Plan", "Out of scope")
FREE_TEXT = REQUIRED_TEXT + ("Interfaces", "Stop if", "Edge cases")
REQUIRED_STRICT = ("Assumptions", "Decisions", "Impact", "Acceptance criteria", "Chunks")
STRICT = REQUIRED_STRICT + ("Checks", "Open questions")
MAY_BE_NONE = ("Assumptions", "Decisions", "Impact", "Open questions")
NONE = re.compile(r"None(?:\.|[.:] .+)?")

# Per section: (kind, pattern for the text after "- ", form shown in an error, what a line looks
# like that was probably meant to be this form).
ITEMS = {
    "Assumptions": [
        ("verified", r"A(\d+) \[verified: (.+?)\]: (.+)", "- A1 [verified: `path`]: claim",
         r".*\[verified"),
        ("accepted", r"A(\d+) \[accepted\]: (.+ If wrong: .+)",
         "- A1 [accepted]: claim. If wrong: what then", r".*\[accepted"),
    ],
    "Decisions": [
        ("decision", r"D(\d+): (.+)", "- D1: choice over alternative, because reason", ""),
    ],
    "Impact": [
        ("impact", r"(removed|changed) `([^`]+)`(?: in `([^`]+)`)?",
         "- removed `name` or - changed `name` in `glob`", ""),
    ],
    "Checks": [
        ("check", r"([A-Za-z0-9][\w.-]*): `([^`]+)`(?:, timeout (\d+))?",
         "- name: `command` or - name: `command`, timeout 900", ""),
    ],
    "Acceptance criteria": [
        ("checked", r"AC(\d+) \[(new|unchanged): ([A-Za-z0-9][\w.-]*)\]: (.+)",
         "- AC1 [new: check]: behaviour", r".*\[(new|unchanged)"),
        ("manual", r"AC(\d+) \[manual\]: (.+)", "- AC1 [manual]: what a person looks at",
         r".*\[manual"),
    ],
    "Chunks": [
        ("covers", r"covers: (None|AC\d+(?:, AC\d+)*)", "- covers: AC1, AC2", r"covers"),
        ("file", r"(create|change|delete) `([^`]+)`: (.+)", "- change `path`: what changes",
         r"(create|change|delete)"),
        ("note", r"note: (.+)", "- note: text for the builder", r"note"),
    ],
    "Open questions": [],
}
KEEP = re.compile(r"keep `([^`]+)`: (.+)")
KEEP_FORM = "  - keep `glob`: reason"
CHUNK_HEADING = re.compile(r"### Chunk (\d+): (.+)")
CHUNK_FORM = "### Chunk 1: title"


def frontmatter(text):
    """The flat `key: value` subset of YAML frontmatter that specs use. Nested values are kept as
    plain text; a trailing ` # comment` is dropped."""
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise FactoryError("the spec has no frontmatter block")
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        match = re.match(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$", line)
        if not match:
            continue
        value = (match.group(2) or "").strip()
        quoted = re.match(r"""^(["'])(.*?)\1\s*(?:#.*)?$""", value)
        value = quoted.group(2) if quoted else re.sub(r"(^|\s+)#.*$", "", value).strip()
        if match.group(1) in fields:
            raise FactoryError(f"frontmatter key {match.group(1)} is there twice")
        fields[match.group(1)] = value
    raise FactoryError("the spec's frontmatter block is not closed with ---")


def spec_hash(content):
    """SHA-256 of the file's bytes, the same whatever line endings the checkout uses."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def approval_path(doc):
    return doc[:-len(".md")] + ".approval.json"


# --- finding a spec ------------------------------------------------------------------------

def versions(root, spec_dir, spec_id):
    """{version: repo-relative path} of every new-format file of this ID."""
    key = spec_id.lower()
    folder = os.path.join(root, spec_dir, key.split("-")[0])
    found = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        match = FILE_NAME.fullmatch(name)
        if not match or match.group(1) != key:
            continue
        version, path = int(match.group(3)), _relative(root, os.path.join(folder, name))
        if version in found:
            raise FactoryError(f"{spec_id.upper()} version {version} is there twice:\n"
                               f"  - {found[version]}\n  - {path}")
        found[version] = path
    return found


def find(root, spec_dir, target):
    """A path, or an ID, which means its highest version, approved or not. Repo-relative. Whether
    a path to a lower version is acceptable is up to the caller; see `versions`."""
    if target.endswith(".md"):
        full = os.path.realpath(os.path.abspath(target))
        rel = _relative(root, full)
        if not os.path.isfile(full) or rel.startswith("../"):
            raise FactoryError(f"{target} is not a file in {root}")
        match = FILE_NAME.fullmatch(os.path.basename(rel))
        if match and rel not in versions(root, spec_dir, match.group(1)).values():
            folder = _relative(root, os.path.join(root, spec_dir, match.group(1).split("-")[0]))
            raise FactoryError(f"{rel} is in the wrong folder; it belongs in {folder}/")
        return rel
    spec_id = target.upper()
    if not SPEC_ID.fullmatch(spec_id):
        raise FactoryError(f"{target} is neither a path to a .md file nor an ID like WF-14")
    found = versions(root, spec_dir, spec_id)
    if found:
        return found[max(found)]
    folder = os.path.join(root, spec_dir, spec_id.lower().split("-")[0])
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    for name in names:
        if name.startswith(spec_id.lower() + "-") and name.endswith(".md"):
            path = os.path.join(folder, name)
            if not re.search(r"^spec_format:", read_text(path), re.MULTILINE):
                raise FactoryError(f"{_relative(root, path)}:1: {OLD_FORMAT}")
    raise FactoryError(f"no spec found for {spec_id}; expected "
                       f"{_relative(root, folder)}/{spec_id.lower()}-<short name>.v<version>.md")


def _relative(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


# --- reading a spec ------------------------------------------------------------------------

def parse(text, name):
    """(data, problems). `text` is the file's content, as bytes or decoded; `name` its
    repo-relative path. `data` fits schemas/spec.schema.json once the caller has added `doc` and
    `sha256`, and is None when there are problems. `problems` is a list of (line, message)."""
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError as exc:
            return None, [(text.count(b"\n", 0, exc.start) + 1, "the file is not UTF-8")]
    reader = _Reader(text.replace("\r\n", "\n"), name)
    data = reader.read()
    if reader.problems:
        return None, sorted(reader.problems, key=lambda problem: problem[0])
    return data, []


def format_problems(name, problems):
    return "\n".join(f"{name}:{line}: {message}" for line, message in problems)


class _Reader:
    forms = ITEMS     # close.py reads other sections in the same way

    def __init__(self, text, name):
        self.text = text
        self.name = name
        self.problems = []
        self.unreadable = set()     # sections with a line that could not be read
        self.none = set()           # sections that say None

    def problem(self, line, message):
        self.problems.append((line, message))

    def cannot_read(self, section, line, text, form):
        self.unreadable.add(section)
        self.problem(line, f'{section}: cannot read "{text[:QUOTE_MAX]}"; expected {form}')

    def read(self):
        self._characters()
        if not self._header():
            return None
        self._split()
        self._free_text()
        items = {name: self._items(name) for name in STRICT if name != "Chunks"}
        data = {
            "id": self.id, "version": self.version, "title": self.title,
            "assumptions": self._assumptions(items["Assumptions"]),
            "decisions": self._decisions(items["Decisions"]),
            "impact": self._impact(items["Impact"]),
            "checks": self._checks(items["Checks"]),
            "criteria": self._criteria(items["Acceptance criteria"]),
        }
        data["chunks"] = self._chunks(data["criteria"])
        data["notRead"] = [s for s in self.sections if s not in FREE_TEXT + STRICT]
        return data

    # Steps 1 to 4: characters, frontmatter, comments, headings

    def _characters(self):
        lines = self.text.split("\n")
        for index, line in enumerate(lines):
            bad = [c for c in line
                   if c in BIDI or (c != "\t" and unicodedata.category(c) == "Cc")]
            if bad:
                codes = ", ".join(f"U+{ord(c):04X}" for c in dict.fromkeys(bad))
                self.problem(index + 1, f"control characters are not allowed ({codes})")
                for char in bad:    # a message may quote this line on a terminal
                    line = line.replace(char, "\ufffd")
                lines[index] = line
        self.text = "\n".join(lines)

    def _header(self):
        """Reads the frontmatter. False when the rest cannot be judged."""
        try:
            fields = frontmatter(self.text)
        except FactoryError as exc:
            self.problem(1, str(exc))
            return False
        if "spec_format" not in fields:
            self.problems = [(1, OLD_FORMAT)]
            return False
        lines = self.text.split("\n")
        self.body_start = next(i for i, l in enumerate(lines) if i and l.strip() == "---") + 1

        def check(key, fits, form):
            if key not in fields:
                self.problem(1, f"frontmatter: {key} is missing; expected {form}")
            elif not fits(fields[key]):
                at = next(i for i, l in enumerate(lines) if l.startswith(key + ":"))
                self.problem(at + 1, f'frontmatter: {key} is "{fields[key]}"; expected {form}')
            else:
                return fields[key]
            return None

        if not check("spec_format", SPEC_FORMAT.__eq__, SPEC_FORMAT):
            return False
        check("type", "Spec".__eq__, "Spec")
        self.id = check("id", SPEC_ID.fullmatch, "an ID like WF-14")
        version = check("version", VERSION.fullmatch, "a whole number from 1")
        self.version = int(version) if version else None
        if self.id and version:
            match = FILE_NAME.fullmatch(os.path.basename(self.name))
            if not match or (match.group(1), match.group(3)) != (self.id.lower(), version):
                self.problem(1, f"the file name does not fit the id and version; expected "
                                f"{self.id.lower()}-<short name>.v{version}.md")
        return True

    def _split(self):
        """Fills title and sections: {name: (heading line, [(line, text, in a fence), ...])}."""
        lines = self.text.split("\n")
        body = re.sub(r"^( *)(?:<!--.*?--> *)+", lambda m: m.group(1) + "\n" * m.group().count("\n"),
                      "\n".join(lines[self.body_start:]), flags=re.MULTILINE | re.DOTALL)
        unclosed = re.search(r"^ *<!--", body, re.MULTILINE)
        if unclosed:
            self.problem(self.body_start + body.count("\n", 0, unclosed.start()) + 1,
                         "this comment is never closed with -->")
        self.title, title_line = None, None
        self.sections = {}
        intro = current = []
        fence = None
        for number, line in enumerate(body.split("\n"), self.body_start + 1):
            mark = re.match(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$", line)
            if fence:
                current.append((number, line, True))
                if mark and mark.group(1).startswith(fence[1]) and not mark.group(2).strip():
                    fence = None
            elif mark:
                fence = (number, mark.group(1))
                current.append((number, line, True))
            elif line.startswith("# ") and line[2:].strip():
                if title_line:
                    self.problem(number, f"a second title; the first is on line {title_line}")
                else:
                    self.title, title_line = line[2:].strip(), number
            elif line.startswith("## ") and line[3:].strip():
                name, current = line[3:].strip(), []
                if name in self.sections:
                    self.problem(number, f"## {name} is there twice; the first is on line "
                                         f"{self.sections[name][0]}")
                else:
                    self.sections[name] = (number, current)
            else:
                current.append((number, line, False))
        if fence:
            self.problem(fence[0], "this fenced block is never closed")
        if not title_line:
            self.problem(1, "there is no title; expected one # heading")
        if self.version and self.version > 1:
            start = f"Changed from version {self.version - 1}:"
            first = next(((n, l) for n, l, _ in intro if l.strip()), (title_line or 1, ""))
            if not first[1].strip().startswith(start):
                self.problem(first[0], f'the text before the first ## heading must start with "{start}"')

    # Step 5: sections

    def _free_text(self):
        for name in REQUIRED_TEXT + REQUIRED_STRICT:
            if name not in self.sections:
                self.problem(1, f"## {name} is missing")
        for name in REQUIRED_TEXT:
            if name in self.sections and not any(l.strip() for _, l, _ in self.sections[name][1]):
                self.problem(self.sections[name][0], f"{name}: the section is empty")
        if "Edge cases" in self.sections:
            line, content = self.sections["Edge cases"]
            defaults = [n for n, l, fenced in content if l.startswith("- default:") and not fenced]
            if len(defaults) != 1:
                self.problem(defaults[1] if defaults else line,
                             'Edge cases: expected one line that starts with "- default:"')

    def _form(self, section, text):
        """The form that the writer probably meant, else every form of the section."""
        if section == "Open questions":
            return "None, once every question is settled"
        meant = [form for _, _, form, hint in self.forms[section] if hint and re.match(hint, text)]
        return " or ".join(meant or [form for _, _, form, _ in self.forms[section]])

    def _items(self, section):
        """[(line, kind, groups, sub-items)] of a strict section; sub-items are (line, text)."""
        if section not in self.sections:
            return []
        heading, content = self.sections[section]
        content = [entry for entry in content if entry[1].strip()] \
            if section not in MAY_BE_NONE else self._without_none(section, content)
        if not content and section not in self.none and section != "Checks":
            expected = self._form(section, "")
            if section in MAY_BE_NONE and section != "Open questions":
                expected += " or None"
            self.problem(heading, f"{section}: the section is empty; expected {expected}")
        return self._match(section, content)

    def _without_none(self, section, content):
        """The lines that are not blank, without a paragraph that says None."""
        start = next((i for i, entry in enumerate(content) if entry[1].strip()), None)
        if start is None:
            return []
        end = start
        while end < len(content) and content[end][1].strip() and not content[end][2] \
                and not re.match(r"- |#", content[end][1]):
            end += 1
        if NONE.fullmatch(" ".join(line.strip() for _, line, _ in content[start:end])) \
                and not content[start][1].startswith(" "):
            self.none.add(section)
            extra = next((entry for entry in content[end:] if entry[1].strip()), None)
            if extra:
                self.cannot_read(section, extra[0], extra[1].strip(), "nothing beside None")
            return []
        return [entry for entry in content if entry[1].strip()]

    def _match(self, section, content):
        raw = []
        for number, line, fenced in content:
            if line.startswith("- ") and not fenced:
                raw.append((number, [line[2:].rstrip()], []))
            elif raw and line.startswith("  "):
                _, parts, subs = raw[-1]
                if section == "Impact" and line.lstrip().startswith("- "):
                    subs.append((number, [line.strip()[2:]]))
                else:
                    (subs[-1][1] if subs else parts).append(line.strip())
            else:
                self.cannot_read(section, number, line.strip(), self._form(section, line.strip()))
        found = []
        for number, parts, subs in raw:
            text = " ".join(parts)
            for kind, pattern, _, _ in self.forms[section]:
                match = re.fullmatch(pattern, text)
                if match:
                    found.append((number, kind, match.groups(),
                                  [(line, " ".join(words)) for line, words in subs]))
                    break
            else:
                self.cannot_read(section, number, "- " + text, self._form(section, text))
        return found

    def _unique(self, section, line, key, seen):
        if key in seen:
            self.problem(line, f"{section}: {key} is there twice")
        seen.add(key)

    def _assumptions(self, items):
        found, seen = [], set()
        for line, kind, groups, _ in items:
            key = f"A{int(groups[0])}"
            self._unique("Assumptions", line, key, seen)
            found.append({"id": key, "kind": kind, "text": groups[-1],
                          "source": groups[1] if kind == "verified" else None})
        return found

    def _decisions(self, items):
        found, seen = [], set()
        for line, _, groups, _ in items:
            key = f"D{int(groups[0])}"
            self._unique("Decisions", line, key, seen)
            found.append({"id": key, "text": groups[1]})
        return found

    def _impact(self, items):
        found = []
        for _, _, (kind, name, within), subs in items:
            keep = []
            for line, text in subs:
                match = KEEP.fullmatch(text)
                if match:
                    keep.append({"glob": match.group(1), "reason": match.group(2)})
                else:
                    self.cannot_read("Impact", line, "- " + text, KEEP_FORM)
            found.append({"kind": kind, "name": name, "in": within, "keep": keep})
        return found

    def _checks(self, items):
        found, seen = [], set()
        for line, _, (name, command, timeout), _ in items:
            self._unique("Checks", line, name, seen)
            seconds = guardrails.DEFAULT_TIMEOUT_SEC if timeout is None else int(timeout)
            if seconds < 1:
                self.problem(line, f"Checks: the timeout of {name} must be at least 1 second")
            found.append({"name": name, "run": command, "timeoutSec": seconds})
        return found

    def _criteria(self, items):
        found, seen, kinds = [], set(), {}
        self.criterion_lines = {}
        for line, kind, groups, _ in items:
            key, check = f"AC{int(groups[0])}", None
            self._unique("Acceptance criteria", line, key, seen)
            self.criterion_lines.setdefault(key, line)
            if kind == "checked":
                kind, check = groups[1], groups[2]
                if kinds.setdefault(check, kind) != kind:
                    self.problem(line, f"Acceptance criteria: {key} says {kind}, but an earlier "
                                       f"criterion says {kinds[check]} for the same check {check}")
            found.append({"id": key, "kind": kind, "check": check, "text": groups[-1]})
        return found

    def _chunks(self, criteria):
        """Reads the chunks and applies the rules that connect them with the other sections. A rule
        is skipped when a line it depends on could not be read: that line is the problem."""
        if "Chunks" not in self.sections:
            return []
        heading, content = self.sections["Chunks"]
        blocks = []     # (heading line, number or None when unreadable, title, lines)
        for number, line, fenced in content:
            if re.match(r"#+ ", line) and not fenced:
                match = CHUNK_HEADING.fullmatch(line.rstrip())
                if not match:
                    self.cannot_read("Chunks", number, line.strip(), CHUNK_FORM)
                blocks.append((number, int(match.group(1)) if match else None,
                               match.group(2).strip() if match else None, []))
            elif blocks and line.strip():
                blocks[-1][3].append((number, line, fenced))
            elif line.strip():
                self.cannot_read("Chunks", number, line.strip(), f"{CHUNK_FORM} before it")
        if not blocks and "Chunks" not in self.unreadable:
            self.problem(heading, f"Chunks: the section is empty; expected {CHUNK_FORM}")

        chunks, covered, expected = [], set(), 1
        for line, number, title, lines in blocks:
            if number is not None and number != expected:
                self.problem(line, f"Chunks: this is chunk {number}; expected chunk {expected}")
            expected = (expected if number is None else number) + 1
            if title and self.id and len(f"{self.id} {title}") > SUBJECT_MAX:
                self.problem(line, f'Chunks: "{self.id} {title}" is the commit subject; '
                                   f"it must be at most {SUBJECT_MAX} characters")
            chunk = self._chunk(line, number, title, lines)
            covered.update(chunk["covers"])
            chunks.append(chunk)
        if "Chunks" in self.unreadable or not blocks:
            return chunks
        for criterion in criteria:
            if criterion["kind"] != "unchanged" and criterion["id"] not in covered:
                self.problem(self.criterion_lines[criterion["id"]],
                             f"Acceptance criteria: no chunk covers {criterion['id']}")
        return chunks

    def _chunk(self, heading, number, title, lines):
        problems_before = len(self.problems)
        items = self._match("Chunks", lines)
        readable = len(self.problems) == problems_before
        covers, files, notes, seen = None, [], [], set()
        for line, kind, groups, _ in items:
            if kind == "note":
                notes.append(groups[0])
            elif kind == "covers":
                if covers is not None:
                    self.problem(line, "Chunks: a chunk has one covers line; this is another")
                covers = covers or []
                self._covers(line, groups[0], covers)
            else:
                op, path, text = groups
                self._path(line, op, path, seen)
                files.append({"op": op, "path": path, "text": text})
        if readable and covers is None:
            self.problem(heading, "Chunks: this chunk has no covers line; expected "
                                  "- covers: AC1, AC2 or - covers: None")
        if readable and not files:
            self.problem(heading, "Chunks: this chunk has no file line; expected "
                                  "- change `path`: what changes")
        return {"number": number, "title": title, "covers": covers or [], "files": files,
                "notes": notes}

    def _covers(self, line, text, covers):
        for key in [] if text == "None" else text.split(", "):
            key = f"AC{int(key[2:])}"
            if key not in self.criterion_lines and "Acceptance criteria" in self.sections \
                    and "Acceptance criteria" not in self.unreadable:
                self.problem(line, f"Chunks: {key} is not under Acceptance criteria")
            if key not in covers:
                covers.append(key)

    def _path(self, line, op, path, seen):
        reason = guardrails._invalid_token(path)
        if reason:
            self.problem(line, f"Chunks: the path `{path}` is not allowed: {reason}")
        elif path != posixpath.normpath(path):     # paths are compared as text, with what git reports
            self.problem(line, f"Chunks: the path `{path}` is not allowed: write it as "
                               f"`{posixpath.normpath(path)}`")
        elif path in (self.name, approval_path(self.name)):
            self.problem(line, f"Chunks: `{path}` is the spec or its approval; no chunk may change it")
        literal = guardrails._is_literal(path)
        key = path if literal else (op, path)
        if key in seen:
            self.problem(line, f"Chunks: `{path}` is there twice in this chunk"
                               + ("" if literal else f" with {op}"))
        seen.add(key)
        if op == "delete" and "Impact" in self.none:
            self.problem(line, f"Chunks: this deletes `{path}`, but Impact says None")
