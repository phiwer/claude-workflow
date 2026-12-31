#!/usr/bin/env python3
"""Check a design doc before review and approval: python3 check-spec.py <doc>

Checks form, not content: the frontmatter and the sections, as check-docs.py defines them for an
approved spec, whatever the status is; the architecture decision, the C4 diagrams, the acceptance
criteria and the chunks that cover them, and what was left over from the template. Exit 0: no
problems (there may be a warning about length), 1: problems, 2: the doc cannot be read. Stdlib only.
"""
import importlib.util
import os
import re
import sys

DECISION = ["Placement", "Responsibility", "Because", "Rejected placement", "Expected sizes",
            "Decided by"]
LIMITS = {"medium": 1500, "large": 3000}

CLOSING = ("As-built", "Retrospective", "Token Usage (all phases)")  # written after the approval


def _load(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{name}.py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rg, docs = _load("run-guardrails"), _load("check-docs")
split = docs.split  # c4-section.py takes it from here


def prose(text):
    """The text without code blocks, and with inline code replaced by one word."""
    text = re.sub(r"^\s*(`{3,}|~{3,}).*?^\s*\1`*\s*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "code", text)


def check(text):
    """(problems, warnings, counted words) of a doc."""
    problems, warnings = docs.structure_problems(text, "spec", "approved"), []
    front, sections = split(text)
    body = dict(sections)

    for name, content in sections:
        if name in CLOSING:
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

    counted = 0
    for name, content in sections:
        if name in ("Implementation", "Open questions", "Gates") + CLOSING:
            continue
        lines = [ln for ln in prose(content).splitlines() if not ln.lstrip().startswith("|")]
        counted += sum(1 for word in " ".join(lines).split() if re.search(r"\w", word))
    limit = LIMITS.get(front.get("tier"))
    if limit and counted > limit:
        warnings.append(f"{counted} words, over the limit of {limit} for {front['tier']}: cut, or split the ticket")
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
