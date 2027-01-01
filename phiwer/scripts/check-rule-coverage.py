#!/usr/bin/env python3
"""Report which project rules have a guardrail check behind them.

A rule comes from one of two sources:
- a prose rule in CLAUDE.md or .claude/rules/*.md, written as a list item that starts with a
  bracketed id, for example `- [ARCH-3] Aggregates reference other aggregates by id only.`
  (pattern `[A-Z][A-Z0-9]*-\\d+`; ticket tags stay in parentheses and are not read);
- a rule file (an ADR), one rule per file matched by the config's `ruleFiles` globs, with its
  repo-relative path as id. ADRs whose status is superseded, deprecated, rejected, obsolete or
  withdrawn are left out.

A check in `.claude/guardrails.json` names the rules it enforces in `rules`: an entry with a `/`
is a rule-file path, anything else a bracketed id. The script prints a Markdown table
`| Rule | Text | Enforced by |`, one row per active rule sorted by id, then any stale mappings.

Usage:
    python3 check-rule-coverage.py --rules CLAUDE.md '.claude/rules/*.md' \
        --config .claude/guardrails.json

Run it from the repo root. The config is read from the working tree and may be absent (then
every prose rule is `prose only`). Exit codes: 0 no stale mapping, 1 a check names an unknown
id, a missing path, a path not matched by ruleFiles or an inactive ADR, or an id is defined
twice; 2 an unreadable config or, when ruleFiles is used, not a git repository. Stdlib only.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

GIT_TIMEOUT = 60
PROSE_RULE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[([A-Z][A-Z0-9]*-\d+)\]\s+(.*)$")
FENCE = re.compile(r"^\s*(```|~~~)")
INACTIVE_PREFIXES = ("superseded", "deprecated", "rejected", "obsolete", "withdrawn")  # as in list-adrs.py


class CoverageError(Exception):
    """No report can be given: exit 2."""


def glob_match(pattern, path):
    """Match a repo-relative '/'-separated path against a guardrail glob, anchored at both ends,
    case-sensitively. '**/' is zero or more whole directories, any other '**' is any characters
    including '/', '*' is any characters except '/', '?' is one character except '/', and
    everything else is literal."""
    pattern = pattern.replace("\\", "/")
    parts = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            parts.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            parts.append(".*")
            i += 2
        elif pattern[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    return re.fullmatch("".join(parts), path, re.DOTALL) is not None


def _read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return ""


def _expand(patterns):
    """Prose rule files from paths or globs, each once, in a stable order; missing ones skipped."""
    paths = []
    seen = set()
    for pattern in patterns:
        matches = sorted(glob.glob(pattern, recursive=True))
        for match in matches:
            norm = os.path.normpath(match).replace(os.sep, "/")
            real = os.path.realpath(match)
            if os.path.isfile(match) and real not in seen:
                seen.add(real)
                paths.append(norm)
    return paths


def _split_frontmatter(text):
    """(frontmatter lines or None, body lines)."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                return lines[1:index], lines[index + 1:]
    return None, lines


def load_config(path):
    """{'checks': [{'id', 'rules'}], 'ruleFiles': [...]}; an absent file gives no checks."""
    if not os.path.exists(path):
        return {"checks": [], "ruleFiles": []}
    try:
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise CoverageError(f"config {path} is not readable JSON ({exc})")
    if not isinstance(config, dict):
        raise CoverageError(f"config {path}: the top level must be an object")
    checks = config.get("checks", [])
    if not isinstance(checks, list):
        raise CoverageError(f"config {path}: checks must be a list")
    parsed = []
    for index, check in enumerate(checks):
        if not isinstance(check, dict) or not isinstance(check.get("id"), str):
            raise CoverageError(f"config {path}: checks[{index}] needs a string id")
        rules = check.get("rules", [])
        if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
            raise CoverageError(f"config {path}: check {check['id']}: rules must be a list of "
                                f"strings")
        parsed.append({"id": check["id"], "rules": rules})
    rule_files = config.get("ruleFiles", [])
    if not isinstance(rule_files, list) or not all(isinstance(r, str) for r in rule_files):
        raise CoverageError(f"config {path}: ruleFiles must be a list of strings")
    return {"checks": parsed, "ruleFiles": rule_files}


def prose_rules(paths):
    """[(id, text, file)] for every bracketed list item outside fenced code blocks."""
    rules = []
    for path in paths:
        in_fence = False
        for line in _read(path).splitlines():
            if FENCE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            match = PROSE_RULE.match(line)
            if match:
                rules.append((match.group(1), match.group(2).strip(), path))
    return rules


def listed_files():
    """Tracked and untracked, non-ignored files under the current directory."""
    try:
        result = subprocess.run(["git", "ls-files", "-z", "--cached", "--others",
                                 "--exclude-standard"], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CoverageError(f"git ls-files could not be run: {exc}")
    if result.returncode != 0:
        raise CoverageError("not a git repository (git ls-files failed)")
    names = result.stdout.decode("utf-8", "surrogateescape").split("\0")
    return sorted({name for name in names if name})


def adr_title(path):
    _, body = _split_frontmatter(_read(path))
    for line in body:
        if line.startswith("# "):
            return line[2:].strip()
    return os.path.basename(path)


def adr_status(path):
    """The ADR's status text, or None: frontmatter `status:`, else the first non-empty line
    after `## Status`, else a line starting `Status:`."""
    front, body = _split_frontmatter(_read(path))
    for line in front or []:
        match = re.match(r"^status:\s*(.*)$", line)
        if match:
            return match.group(1).strip().strip("\"'")
    for index, line in enumerate(body):
        if line.strip() == "## Status":
            for later in body[index + 1:]:
                if later.strip():
                    return later.strip()
            break
    for line in body:
        if line.startswith("Status:"):
            return line[len("Status:"):].strip()
    return None


def is_inactive(status):
    return status is not None and status.lower().startswith(INACTIVE_PREFIXES)


def rule_files(patterns):
    """{path: active?} for every listed file matched by a ruleFiles glob."""
    if not patterns:
        return {}
    files = {}
    for path in listed_files():
        if any(glob_match(pattern, path) for pattern in patterns):
            files[path] = not is_inactive(adr_status(path))
    return files


def coverage(rule_paths, config):
    """(rows, stale): rows are (id, text, [check ids]) sorted by id; stale are report lines."""
    prose = prose_rules(rule_paths)
    files = rule_files(config["ruleFiles"])
    rows = [[rid, text, []] for rid, text, _ in prose]
    rows += [[path, adr_title(path), []] for path, active in files.items() if active]
    by_id = {}
    for row in rows:
        by_id.setdefault(row[0], []).append(row)
    stale = []
    for check in config["checks"]:
        for entry in check["rules"]:
            if "/" in entry:
                if entry in files:
                    reason = None if files[entry] else "inactive"
                elif not os.path.exists(entry):
                    reason = "missing file"
                else:
                    reason = "not in ruleFiles"
            else:
                reason = None if entry in by_id else "unknown id"
            if reason:
                stale.append(f"- {check['id']}: {entry} ({reason})")
                continue
            for row in by_id[entry]:
                if check["id"] not in row[2]:
                    row[2].append(check["id"])
    defined = {}
    for rid, _, path in prose:
        defined.setdefault(rid, []).append(path)
    for rid in sorted(defined):
        if len(defined[rid]) > 1:
            stale.append(f"- duplicate id: {rid} ({', '.join(defined[rid])})")
    rows.sort(key=lambda row: row[0])
    return rows, stale


def _cell(text):
    return text.replace("|", "\\|")


def render(rows, stale):
    lines = ["| Rule | Text | Enforced by |", "|------|------|-------------|"]
    for rid, text, checks in rows:
        lines.append(f"| {_cell(rid)} | {_cell(text)} | "
                     f"{_cell(', '.join(checks)) if checks else 'prose only'} |")
    if stale:
        lines += ["", "Stale mappings:"] + stale
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Show which project rules have a guardrail check behind them.")
    parser.add_argument("--rules", nargs="+", default=[],
                        help="prose rule files or globs (expanded by the script)")
    parser.add_argument("--config", required=True,
                        help="path to .claude/guardrails.json (may be absent)")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        rows, stale = coverage(_expand(args.rules), config)
    except CoverageError as exc:
        print(f"check-rule-coverage: {exc}", file=sys.stderr)
        return 2
    for line in render(rows, stale):
        print(line)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
