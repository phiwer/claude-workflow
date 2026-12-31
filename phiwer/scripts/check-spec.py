#!/usr/bin/env python3
"""Check a design doc before review and approval: python3 check-spec.py <doc>

Checks form, not content: the sections, the architecture decision, the C4 diagrams, the acceptance
criteria and the chunks that cover them, and what was left over from the template. Exit 0: no
problems (there may be a warning about length), 1: problems, 2: the doc cannot be read. Stdlib only.
"""
import importlib.util
import os
import re
import sys

ALWAYS = ["Problem", "Context", "Architecture decision", "C4 diagrams", "Plan", "Acceptance criteria",
          "Boundaries", "Implementation", "Gates", "As-built"]
ORDER = ["Problem", "Context", "Architecture decision", "C4 diagrams", "Plan", "Interfaces", "Rollout",
         "Acceptance criteria", "Boundaries", "Implementation", "Open questions", "Gates", "As-built"]
DECISION = ["Placement", "Responsibility", "Because", "Rejected placement", "Expected sizes",
            "Decided by"]
LIMITS = {"medium": 1500, "large": 3000}

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-guardrails.py")
_spec = importlib.util.spec_from_file_location("run_guardrails", _path)
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)


def split(text):
    """(frontmatter dict, [(heading, body)]) of the doc; headings inside code blocks don't count."""
    front = {}
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if match:
        for line in match.group(1).splitlines():
            key, sep, value = line.partition(":")
            if sep:
                front[key.strip()] = re.sub(r"\s+#.*$", "", value).strip()
        text = text[match.end():]
    sections = []
    fence = None
    for line in text.splitlines():
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if mark and fence is None:
            fence = mark.group(1)
        elif mark and mark.group(1).startswith(fence):
            fence = None
        heading = re.match(r"## (.+?)\s*$", line) if fence is None else None
        if heading:
            sections.append((heading.group(1), []))
        elif sections:
            sections[-1][1].append(line)
    return front, [(name, "\n".join(lines)) for name, lines in sections]


def prose(text):
    """The text without code blocks, and with inline code replaced by one word."""
    text = re.sub(r"^\s*(`{3,}|~{3,}).*?^\s*\1`*\s*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "code", text)


def check(text):
    """(problems, warnings, counted words) of a doc."""
    problems, warnings = [], []
    front, sections = split(text)
    body = dict(sections)
    names = [name for name, _ in sections]
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"section appears twice: {name}")
    tier = front.get("tier", "")
    if tier not in LIMITS:
        problems.append("frontmatter: tier must be medium or large")
    for key in ("title", "ticket", "updated"):
        if not front.get(key) or "<" in front[key]:
            problems.append(f"frontmatter: {key} is not filled in")
    required = ALWAYS + (["Rollout"] if tier == "large" else [])
    problems += [f"missing section: {n}" for n in required if n not in names]
    problems += [f"empty section: {n}" for n in names if n != "As-built" and not body[n].strip()]
    known = [n for n in names if n in ORDER]
    if known != sorted(known, key=ORDER.index):
        problems.append("sections are not in the template's order: " + ", ".join(ORDER))

    for name, content in sections:
        if name == "As-built":
            continue
        clean = prose(content)
        if "<!--" in clean:
            problems.append(f"{name}: a comment from the template is left")
        left = re.findall(r"<[A-Za-z][^<>\n]*>|<\.\.\.>", re.sub(r"<!--.*?-->", "", clean, flags=re.S))
        if left:
            more = f" and {len(left) - 1} more" if len(left) > 1 else ""
            problems.append(f"{name}: placeholder left: {left[0]}{more} (real code goes in backticks)")

    decision = body.get("Architecture decision", "")
    for label in DECISION:
        if not re.search(rf"\*\*{label}:\*\*[ \t]*\S", decision):
            problems.append(f"Architecture decision: {label} is missing")

    diagrams = re.split(r"^### ", body.get("C4 diagrams", ""), flags=re.M)[1:]
    for level in ("C1", "C2", "C3"):
        if not any(part.startswith(level) and "```mermaid" in part for part in diagrams):
            problems.append(f"C4 diagrams: no {level} diagram")

    criteria = {}
    content = body.get("Acceptance criteria", "")
    for item in re.split(r"^(?=- )", content, flags=re.M):
        match = re.match(r"- (AC\d+)\b", item)
        if not match:
            continue
        if match.group(1) in criteria:
            problems.append(f"{match.group(1)} is defined twice")
        criteria[match.group(1)] = item
        if "(manual)" not in item and not re.search(r"\bTests?:\s*\S", item):
            problems.append(f"{match.group(1)}: no 'Test:' and not (manual)")
    if "Acceptance criteria" in body:
        if not criteria:
            problems.append("Acceptance criteria: no line starts with '- AC1'")
        if not re.search(r"^- Default:[ \t]*\S", content, re.M):
            problems.append("Acceptance criteria: no '- Default:' line")

    for label in ("Impact", "Out of scope", "Stop if"):
        if "Boundaries" in body and not re.search(rf"\*\*{label}:\*\*\s*\S", body["Boundaries"]):
            problems.append(f"Boundaries: {label} is missing")

    if "Implementation" in body:
        try:
            rows = rg._table_rows(text)
        except rg.GuardrailError as exc:
            problems.append(exc.message)
        else:
            covered = {ac for row in rows for ac in re.findall(r"\bAC\d+\b", row[2])}
            number = lambda ac: int(ac[2:])
            problems += [f"{ac}: no chunk covers it"
                         for ac in sorted(set(criteria) - covered, key=number)]
            problems += [f"Implementation names {ac}, which does not exist"
                         for ac in sorted(covered - set(criteria), key=number)]
            ticks = {int(n) for n in re.findall(r"^- \[[ xX]\] Chunk (\d+)", body["Implementation"], re.M)}
            if ticks != {row[0] for row in rows}:
                problems.append("Chunk progress does not list the same chunks as the table")

    questions = prose(body.get("Open questions", "")).strip()
    if questions and not re.match(r"none\b", questions, re.I):
        problems.append("Open questions: not empty; settle them or let the user accept them elsewhere")

    counted = 0
    for name, content in sections:
        if name in ("Implementation", "Open questions", "Gates", "As-built"):
            continue
        lines = [ln for ln in prose(content).splitlines() if not ln.lstrip().startswith("|")]
        counted += sum(1 for word in " ".join(lines).split() if re.search(r"\w", word))
    limit = LIMITS.get(tier)
    if limit and counted > limit:
        warnings.append(f"{counted} words, over the limit of {limit} for {tier}: cut, or split the ticket")
    return problems, warnings, counted


def main(argv):
    if len(argv) != 1:
        print("usage: check-spec.py <doc>", file=sys.stderr)
        return 2
    try:
        with open(argv[0], encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        print(f"spec: cannot read {argv[0]}: {exc}", file=sys.stderr)
        return 2
    problems, warnings, counted = check(text)
    print(f"spec: {'PROBLEMS' if problems else 'OK'} ({counted} words)")
    for line in problems:
        print(f"- {line}")
    for line in warnings:
        print(f"warning: {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
