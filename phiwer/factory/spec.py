"""The build's input: reads an approved spec into the build-input format, and makes the few edits
the runner is allowed to make in it (tick a chunk, As-built lines, the build review line)."""
import glob
import os
import re

from .common import FactoryError, guardrails, one_line, read_text, validate

PROGRESS = re.compile(r"^- \[([ xX])\] Chunk (\d+)(?:: *(.*?))? *$")


def frontmatter(text):
    """The flat `key: value` subset of YAML frontmatter that specs use. Nested values are kept as
    plain text; a trailing ` # comment` is dropped."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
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


def find(root, spec_dir, target):
    """A path, or a ticket ID looked up as <specDir>/<prefix>/<ticket>-*.md. Repo-relative."""
    if target.endswith(".md"):
        full = os.path.realpath(os.path.abspath(target))
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        if not os.path.isfile(full) or rel.startswith("../"):
            raise FactoryError(f"{target} is not a file in {root}")
        return rel
    ticket = target.lower()
    pattern = os.path.join(root, spec_dir, ticket.split("-")[0], f"{glob.escape(ticket)}-*.md")
    found = sorted(glob.glob(pattern))
    if len(found) != 1:
        names = "".join(f"\n  - {os.path.relpath(f, root)}" for f in found)
        raise FactoryError(f"{len(found)} specs match {os.path.relpath(pattern, root)}, need 1{names}")
    return os.path.relpath(found[0], root).replace(os.sep, "/")


def _progress(text):
    """{chunk number: (done, title)} from the list under '### Chunk progress'."""
    chunks = {}
    inside = False
    for line in text.splitlines():
        if line.startswith("#"):
            inside = line.strip() == "### Chunk progress"
        match = PROGRESS.match(line) if inside else None
        if match:
            number = int(match.group(2))
            if number in chunks:
                raise FactoryError(f"chunk {number} is listed twice under Chunk progress")
            title = re.sub(r"\s*\(attempts: [^)]*\)$", "", match.group(3) or "")
            chunks[number] = (match.group(1) != " ", title)
    return chunks


def load(root, doc):
    """The spec as a validated build input."""
    text = read_text(os.path.join(root, doc))
    fields = frontmatter(text)
    try:
        rows = guardrails.parse_implementation_table(text)
    except guardrails.GuardrailError as exc:
        raise FactoryError(f"{doc}: {exc.message}")
    files = {}
    for number, tokens in rows:
        files.setdefault(number, []).extend(tokens)
    progress = _progress(text)
    if set(files) != set(progress):
        raise FactoryError(f"{doc}: the Implementation table has chunks {sorted(files)}, "
                           f"Chunk progress lists {sorted(progress)}")
    data = {
        "version": 1,
        "type": fields.get("type") or "Spec",
        "ticket": fields.get("ticket", ""),
        "title": fields.get("title", ""),
        "status": fields.get("status", ""),
        "doc": doc,
        "chunks": [{"number": n, "title": progress[n][1], "files": sorted(set(files[n])),
                    "done": progress[n][0]} for n in sorted(files)],
    }
    for key, source in (("tier", "tier"), ("builder", "implementer"),
                        ("builderEffort", "implementer_effort")):
        if fields.get(source):
            data[key] = fields[source]
    validate(data, "build-input.schema.json", doc)
    return data


def attempts(text):
    """{chunk number: attempts text} from the ticks."""
    found = re.findall(r"^- \[[xX]\] Chunk (\d+).*\(attempts: ([^)]*)\)\s*$", text, re.MULTILINE)
    return {int(number): value for number, value in found}


def tick(text, number, note):
    pattern = re.compile(rf"^- \[ \] (Chunk {number}\b.*?)[ \t]*$", re.MULTILINE)
    updated, count = pattern.subn(lambda m: f"- [x] {m.group(1)} (attempts: {note})", text, count=1)
    if not count:
        raise FactoryError(f"chunk {number} has no open line under Chunk progress")
    return updated


def _section_end(lines, heading):
    """Index after the last non-empty line of a section, or None without that heading."""
    start = next((i for i, line in enumerate(lines) if line.strip() == heading), None)
    if start is None:
        return None
    level = len(heading) - len(heading.lstrip("#"))
    end = start + 1
    while end < len(lines) and not re.match(rf"#{{1,{level}}} ", lines[end]):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def add_lines(text, heading, new):
    """Append lines at the end of a section, creating the section when it is missing."""
    if not new:
        return text
    lines = text.splitlines()
    end = _section_end(lines, heading)
    if end is None:
        lines += ["", heading]
        end = len(lines)
    lines[end:end] = [one_line(line) for line in new]
    return "\n".join(lines) + "\n"


def set_review_line(text, line):
    """Put the build review line under Chunk progress, replacing one from an earlier run."""
    lines = text.splitlines()
    end = _section_end(lines, "### Chunk progress")
    start = lines.index("### Chunk progress")
    lines[start:end] = [l for l in lines[start:end] if not l.startswith("- Build review:")]
    return add_lines("\n".join(lines) + "\n", "### Chunk progress", [line])
