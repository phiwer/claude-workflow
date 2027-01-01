#!/usr/bin/env python3
"""Check the files that agents depend on. One file without dependencies, so that a repo can hold a copy
and run it as a guardrail check and in CI:

    python3 check-docs.py [--max-lines 200] [--adr-dir docs/adr [--require-rule]] [--spec-dir docs/specs]

- AGENTS.md and CLAUDE.md are at most --max-lines long, and the files they link to exist. With an
  AGENTS.md, CLAUDE.md imports it with a line `@AGENTS.md`.
- Every ADR has the frontmatter and the sections that its status asks for, in the order of ADR_SECTIONS below, and
  an accepted one has a line `**Rule:** ...`. A missing rule is a warning, or a problem with --require-rule. An ADR
  from before this structure has `structure: legacy` in its frontmatter: only its status and rule are checked.
- Every spec has the frontmatter and the sections that its status asks for, in the order of SPEC_SECTIONS below.
  Finished specs (built, superseded) are in <spec dir>/archive, and only they are. A finished one from before
  this structure has `structure: legacy` in its frontmatter: only its status, ticket and place are checked.

SPEC_SECTIONS and ADR_SECTIONS are the one definition of the sections. check-spec.py and archive-spec.py import
the check of the structure from here.

Run it from the repo root. Exit codes: 0 no problems, 1 problems. Stdlib only.
"""
import argparse
import glob
import os
import re
import sys

STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")
SPEC_STATUSES = ("draft", "approved", "built", "superseded")
SPEC_SECTIONS = {  # in this order; the value says from when a section is required, "large": approved and tier large
    "Problem": "approved",
    "Context": "approved",
    "Architecture decision": "approved",
    "C4 diagrams": "approved",
    "Plan": "approved",
    "Domain model": "never",
    "Screens and states": "never",
    "State and data flow": "never",
    "Access and texts": "never",
    "Interfaces": "never",
    "Rollout": "large",
    "Acceptance criteria": "approved",
    "Boundaries": "approved",
    "Implementation": "approved",
    "Open questions": "never",
    "Gates": "approved",
    "As-built": "approved",  # empty until built
    "Retrospective": "built",
    "Token Usage (all phases)": "never",
}
ADR_SECTIONS = dict.fromkeys(("Context", "Decision", "Alternatives", "Consequences"), "accepted")
# kind of document: its statuses, those that require no sections, the first that does (the later ones require the
# same), its sections
KINDS = {
    "spec": (SPEC_STATUSES, ("draft", "superseded"), "approved", SPEC_SECTIONS),
    "adr": (STATUSES, ("proposed",), "accepted", ADR_SECTIONS),
}
SPEC_NAME = re.compile(r"[a-z][a-z0-9]*-[0-9]+-.*\.md", re.I)  # <ticket ID>-*.md, the ID as in ticket.py
# Opens a code block; with more backticks later on the line it is inline code.
FENCE = r"(?:`{3,}(?![^\n]*`)|~{3,}(?!~))"
PLACEHOLDER = re.compile(r"(?<!\w)<(?:[A-Za-z][^<>]*|\.\.\.)>")  # <the decision>, but not List<String> or < 5
RULE = re.compile(r"^[-*\s]*\*\*Rule:?\*\*:?[ \t]*(\S.*)$", re.M | re.I)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def without_code(text):
    """The text without its closed code blocks."""
    return re.sub(rf"^[ \t]*({FENCE}).*?^[ \t]*\1[`~]*[ \t]*$", "", text, flags=re.S | re.M)


def split(text):
    """(frontmatter dict, [(heading, body)]) of a document; headings in code blocks and comments don't count."""
    text = text.replace("\r\n", "\n")
    front = {}
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if match:
        for line in match.group(1).splitlines():
            key, sep, value = line.partition(":")
            if sep:
                front[key.strip()] = re.sub(r"(^|\s+)#.*$", "", value).strip()
        text = text[match.end():]
    sections = []
    fence, comment = None, False
    for line in text.splitlines():
        if fence is None:
            mark = None if comment else re.match(rf"\s*({FENCE})", line)
            fence = mark.group(1) if mark else None
        elif re.fullmatch(rf"\s*{fence}[`~]*\s*", line):
            fence = None
        if fence is None and (comment or re.match(r" {0,3}<!--", line)):
            comment = "-->" not in line
        heading = re.match(r"## (.+?)\s*$", line) if fence is None and not comment else None
        if heading:
            sections.append((heading.group(1), []))
        elif sections:
            sections[-1][1].append(line)
    return front, [(name, "\n".join(lines)) for name, lines in sections]


def status_problem(status, statuses):
    return [] if status in statuses else [f"status is '{status or 'missing'}', not one of {', '.join(statuses)}"]


def structure_problems(text, kind, status=None):
    """What is wrong with the frontmatter and the sections of a document, judged as one with this status;
    without it, with the status in the document."""
    statuses, loose, base, order = KINDS[kind]
    front, sections = split(text)
    problems = status_problem(front.get("status", ""), statuses)
    status = status or front.get("status", "")

    def unfilled(*keys):
        values = {key: front.get(key, "").strip("\"' ") for key in keys}
        return [f"frontmatter: {key} is not filled in" for key, value in values.items()
                if not value or PLACEHOLDER.search(re.sub(r"`[^`]*`", "code", value))]

    structure = front.get("structure", "")
    if structure == "legacy" and kind == "adr":
        return problems
    if structure == "legacy" and status in ("built", "superseded"):
        return problems + unfilled("ticket")
    if structure == "legacy":
        problems.append("frontmatter: structure is legacy, which only a built or superseded one may be")
    elif structure:
        problems.append(f"frontmatter: structure is '{structure}', not legacy")
    tier = front.get("tier", "")
    if kind == "spec" and tier not in ("medium", "large"):
        problems.append("frontmatter: tier must be medium or large")
    problems += unfilled("title", *["ticket"] * (kind == "spec"), "updated",
                         *["superseded-by"] * (status == "superseded"))

    names = [name for name, _ in sections]
    problems += [f"unknown section: {name}" for name in dict.fromkeys(names) if name not in order]
    known = [name for name in names if name in order]
    problems += [f"section appears twice: {name}" for name in order if known.count(name) > 1]
    if known != sorted(known, key=list(order).index):
        problems.append("sections are not in order: " + ", ".join(order))
    if status not in statuses or status in loose:
        return problems

    required = {base, status} | ({"large"} if tier == "large" else set())
    problems += [f"missing section: {name}" for name, since in order.items() if since in required and name not in names]
    for name, body in sections:
        body = re.sub(r"<!--.*?(-->|\Z)", "", body, flags=re.S).strip()
        if name not in order or (name == "As-built" and status != "built"):
            continue
        if not body:
            problems.append(f"empty section: {name}")
        elif name == "Open questions" and not re.fullmatch(r"[-*\s]*none\.?", body, re.I):
            problems.append("Open questions: not empty; settle them or let the user accept them elsewhere")
    return problems


def check_instructions(max_lines):
    problems = []
    agents, claude = os.path.isfile("AGENTS.md"), os.path.isfile("CLAUDE.md")
    if not agents and not claude:
        return ["there is no AGENTS.md or CLAUDE.md"]
    same = agents and claude and os.path.samefile("AGENTS.md", "CLAUDE.md")
    if agents and not same and not (claude and re.search(
            r"^\s*@(\./)?AGENTS\.md\s*$", without_code(read("CLAUDE.md")), re.M)):
        problems.append("CLAUDE.md does not import AGENTS.md: start it with the line @AGENTS.md")
    for name in ["AGENTS.md"] * agents + ["CLAUDE.md"] * (claude and not same):
        text = read(name)
        count = len(text.splitlines())
        if count > max_lines:
            problems.append(f"{name}: {count} lines, at most {max_lines}")
        text = without_code(text)
        targets = re.findall(r"\]\(<?([^\s()<>#]+)", text)
        targets += [t for t in re.findall(r"`([^`\s]+\.md)`", text) if "/" in t]
        for target in dict.fromkeys(targets):
            if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:|/|~", target) or re.search(r"[*<>{}\[\]]", target):
                continue
            if not os.path.exists(target):
                problems.append(f"{name}: {target} does not exist")
    return problems


def check_adrs(folder, require_rule):
    if not os.path.isdir(folder):
        return [f"no ADR folder {folder}"], []
    problems, warnings = [], []
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.md"), recursive=True)):
        if re.match(r"(readme|index|template|.*-template)\.", os.path.basename(path), re.I):
            continue
        text = read(path)
        shown = path.replace(os.sep, "/")
        problems += [f"{shown}: {problem}" for problem in structure_problems(text, "adr")]
        if split(text)[0].get("status") == "accepted":
            rule = RULE.search(text)
            if not rule or re.match(r"[\[<]", rule.group(1)):
                (problems if require_rule else warnings).append(f"{shown}: no '**Rule:**' line")
    return problems, warnings


def check_specs(folder):
    problems = []
    archive = os.path.join(folder, "archive") + os.sep
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.md"), recursive=True)):
        text = read(path)
        front = split(text)[0]
        if not SPEC_NAME.fullmatch(os.path.basename(path)) and "ticket" not in front and "status" not in front:
            continue
        status, shown = front.get("status", ""), path.replace(os.sep, "/")
        problems += [f"{shown}: {problem}" for problem in structure_problems(text, "spec")]
        if status in ("built", "superseded") and not path.startswith(archive):
            problems.append(f"{shown}: is {status} but not archived; run /wf-close")
        elif status in ("draft", "approved") and path.startswith(archive):
            problems.append(f"{shown}: is in the archive but {status}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check AGENTS.md, CLAUDE.md, ADRs and specs.")
    parser.add_argument("--max-lines", type=int, default=200)
    parser.add_argument("--adr-dir")
    parser.add_argument("--require-rule", action="store_true")
    parser.add_argument("--spec-dir")
    args = parser.parse_args(argv)
    problems, warnings = check_instructions(args.max_lines), []
    if args.adr_dir:
        found, warnings = check_adrs(args.adr_dir, args.require_rule)
        problems += found
    if args.spec_dir:
        problems += check_specs(args.spec_dir)
    print("docs: PROBLEMS" if problems else "docs: OK")
    for line in problems:
        print(f"- {line}")
    for line in warnings:
        print(f"warning: {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
