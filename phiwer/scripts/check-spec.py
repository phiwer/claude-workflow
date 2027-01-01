#!/usr/bin/env python3
"""Check a design doc before review and approval: python3 check-spec.py <doc>

Checks form, not content: the frontmatter and the sections, as check-docs.py defines them for an
approved spec, whatever the status is, and Gates in a draft; the decision with its alternatives and C4
diagrams, the acceptance criteria and the chunks that cover them, the scope, the rollout of a large
spec, and what was left over from the template. Exit 0: no problems (there may be warnings about
length), 1: problems, 2: the doc cannot be read. Stdlib only.
"""
import importlib.util
import os
import re
import sys

PART_1 = ("Intent", "Decision", "Acceptance criteria", "Scope")  # what the user reads to approve
DECISION = ["Placement", "Responsibility", "Because", "Downside", "Public interfaces", "Expected sizes",
            "Decided by"]
BULLET = r"(?:(?:[-*+]|\d+[.)])[ \t]+)?"  # of a list item, if it is one
LIMITS = {"medium": (600, 1500), "large": (1000, 3000)}  # words in part 1, and with the details


def _load(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{name}.py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rg, docs = _load("run-guardrails"), _load("check-docs")
split, parts = docs.split, docs.parts  # c4-section.py takes them from here


def prose(text):
    """The text without code blocks, and with inline code replaced by one word."""
    return re.sub(r"`[^`\n]*`", "code", docs.without_code(text))


def labelled(text, label):
    """What stands after a label in a section: up to a table, a heading, the chunk notes or the next label. A label
    starts a line that is not indented, with or without a bullet; elsewhere it is only text."""
    found = re.search(rf"^{BULLET}\*\*{label}:\*\*(.*?)"
                      rf"(?=^\s*\||^#|^\W*Chunk notes:|^{BULLET}\*\*[^*\n]+:\*\*|\Z)",
                      docs.without_code(text), re.S | re.M)
    return found.group(1).strip() if found else ""


def missing(text, label):
    """The problem of a label without text, with a hint when it is only there indented."""
    text = docs.without_code(text)
    at = lambda indent: re.search(rf"^{indent}{BULLET}\*\*{label}:\*\*", text, re.M)
    hint = ": its label is indented, start it at the margin" if at(r"[ \t]+") and not at("") else ""
    return f"{label} is missing{hint}"


def words(text):
    """The number of words, without diagrams, tables and code blocks."""
    lines = [line for line in prose(text).splitlines() if not line.lstrip().startswith("|")]
    return sum(1 for word in " ".join(lines).split() if re.search(r"\w", word))


def check(text):
    """(problems, warnings, (words in part 1, words with the details)) of a doc."""
    problems, warnings = docs.structure_problems(text, "spec", "approved"), []
    front, sections = split(text)
    body = dict(sections)
    if front.get("status") == "draft" and "Gates" not in body:
        problems.append("missing section: Gates")

    for name, content in sections:
        if name == "As-built":  # written after the approval
            continue
        clean = prose(content)
        if "<!--" in clean:
            problems.append(f"{name}: a comment from the template is left")
        left = re.findall(r"<[A-Za-z][^<>\n]*>|<\.\.\.>", re.sub(r"<!--.*?-->", "", clean, flags=re.S))
        if left:
            more = f" and {len(left) - 1} more" if len(left) > 1 else ""
            problems.append(f"{name}: placeholder left: {left[0]}{more} (real code goes in backticks)")

    if "Decision" in body:
        decision = prose(body["Decision"])
        for label in DECISION:
            if not re.search(rf"\*\*{label}:\*\*[ \t]*\S", decision):
                problems.append(f"Decision: {label} is missing")
        below = parts(body["Decision"], "###")[1:]
        if not any(name == "Alternatives" and re.search(r"^[-*] +\S", prose(part), re.M) for name, part in below):
            problems.append("Decision: ### Alternatives has no item")
        for level in ("C1", "C2", "C3"):
            if not any(re.match(rf"{level}\b", name) and "```mermaid" in part for name, part in below):
                problems.append(f"Decision: no {level} diagram")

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

    for name, label in (("Scope", "Out of scope"), ("Scope", "Stop if"), ("Chunks", "Impact")):
        if name in body and not labelled(body[name], label):
            problems.append(f"{name}: {missing(body[name], label)}")

    details = body.get("Interfaces and details", "")
    if front.get("tier") == "large" and not any(name == "Rollout" and docs.filled(part)
                                                for name, part in parts(details, "###")):
        problems.append("Interfaces and details: ### Rollout is missing or empty")

    if "Chunks" in body:
        try:
            rows = rg._table_rows(text)
        except rg.GuardrailError as exc:
            problems.append(exc.message)
        else:
            covered = {ac for row in rows for ac in re.findall(r"\bAC\d+\b", row[2])}
            number = lambda ac: int(ac[2:])
            problems += [f"{ac}: no chunk covers it"
                         for ac in sorted(set(criteria) - covered, key=number)]
            problems += [f"Chunks names {ac}, which does not exist"
                         for ac in sorted(covered - set(criteria), key=number)]
            progress = dict(parts(body["Chunks"], "###")).get("Chunk progress", "")
            ticks = {int(n) for n in re.findall(r"^- \[[ xX]\] Chunk (\d+)", progress, re.M)}
            if ticks != {row[0] for row in rows}:
                problems.append("Chunk progress does not list the same chunks as the table")

    part_1 = sum(words(content) for name, content in sections if name in PART_1)
    counted = (part_1, part_1 + words(details) + words(labelled(body.get("Chunks", ""), "Impact")))
    for count, limit, what in zip(counted, LIMITS.get(front.get("tier"), ()), ("to approve", "with the details")):
        if count > limit:
            warnings.append(f"{count} words {what}, over the limit of {limit} for {front['tier']}: "
                            "cut, or split the ticket")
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
    print(f"spec: {'PROBLEMS' if problems else 'OK'} ({counted[0]} words to approve, {counted[1]} with the details)")
    for line in problems:
        print(f"- {line}")
    for line in warnings:
        print(f"warning: {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
