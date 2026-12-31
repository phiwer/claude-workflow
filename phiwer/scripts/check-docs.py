#!/usr/bin/env python3
"""Check the files that agents depend on. One file without dependencies, so that a repo can hold a copy
and run it as a guardrail check and in CI:

    python3 check-docs.py [--max-lines 200] [--adr-dir docs/adr [--require-rule]] [--spec-dir docs/specs]

- AGENTS.md and CLAUDE.md are at most --max-lines long, and the files they link to exist. With an
  AGENTS.md, CLAUDE.md imports it with a line `@AGENTS.md`.
- Every ADR has a known status, and an accepted one has a line `**Rule:** ...`. A missing rule is a warning,
  or a problem with --require-rule.
- Finished specs (built, superseded) are in <spec dir>/archive, and only they are.

Run it from the repo root. Exit codes: 0 no problems, 1 problems. Stdlib only.
"""
import argparse
import glob
import os
import re
import sys

STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")
RULE = re.compile(r"^[-*\s]*\*\*Rule:?\*\*:?[ \t]*(\S.*)$", re.M | re.I)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def without_code(text):
    return re.sub(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[^\n]*$", "", text, flags=re.S | re.M)


def frontmatter(text):
    found = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    return found.group(1) if found else ""


def adr_status(text):
    found = (re.search(r"^status:[ \t]*(\S.*)$", frontmatter(text), re.M | re.I)
             or re.search(r"^#{2,}[ \t]+Status[ \t]*\r?\n\s*(\S.*)$", text, re.M | re.I)
             or re.search(r"^[-*\s]*Status[*\s]*:[*\s]*(\S.*)$", text, re.M | re.I))
    return found.group(1).strip(" \t\r\"'*_") if found else ""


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
        status = adr_status(text)
        word = (re.match(r"[a-z]+", status.lower()) or [""])[0]
        shown = path.replace(os.sep, "/")
        if word not in STATUSES or "|" in status:
            problems.append(f"{shown}: status is '{status or 'missing'}', not one of {', '.join(STATUSES)}")
        elif word == "accepted":
            rule = RULE.search(text)
            if not rule or re.match(r"[\[<]", rule.group(1)):
                (problems if require_rule else warnings).append(f"{shown}: no '**Rule:**' line")
    return problems, warnings


def check_specs(folder):
    problems = []
    archive = os.path.join(folder, "archive") + os.sep
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.md"), recursive=True)):
        head = frontmatter(read(path))
        status = re.search(r"^status:[ \t]*([a-z]+)", head, re.M)
        if not status or not re.search(r"^ticket:[ \t]*\S", head, re.M):
            continue
        done, shown = status.group(1) in ("built", "superseded"), path.replace(os.sep, "/")
        if done and not path.startswith(archive):
            problems.append(f"{shown}: is {status.group(1)} but not archived; run /wf-close")
        elif not done and path.startswith(archive):
            problems.append(f"{shown}: is in the archive but {status.group(1)}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check AGENTS.md, CLAUDE.md, ADRs and spec locations.")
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
