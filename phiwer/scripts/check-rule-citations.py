#!/usr/bin/env python3
"""Report whether the rules of AGENTS.md or CLAUDE.md that cite a ticket are ever cited again.

Every such rule added via the retrospective in a close record carries a ticket tag, e.g.
"(TRA-1475)" or "(Precedent: TRA-1475 -- OrderSnapshotService...)" -- a claim that the rule
earned its place because of that ticket. This script checks whether that ticket is referenced again in any
LATER, DIFFERENT ticket's spec or close record (--design-dir), or in the older pipeline's
archived phase artifacts (*_PHASE*.md under --archive-dir) -- a signal the
rule is still actively relevant to how work gets reviewed and implemented.

A rule whose origin ticket is never cited again is not necessarily wrong -- it may just not
have come up -- but it is a legitimate candidate for a human to reconsider during the next
`factory close` rule-update pass, rather than assuming every rule earns permanent shelf
space by default.

Usage:
    python3 check-rule-citations.py --rules AGENTS.md [--rules .claude/rules/*.md ...] \
        --archive-dir docs/specs/archive [--design-dir docs/design] [--stale-days 90]

Without --rules it reads AGENTS.md, or CLAUDE.md when there is no AGENTS.md.

Best-effort: a missing/unreadable file is skipped, never aborts.
"""
import argparse
import glob
import os
import re
import sys

TAG_PATTERN = re.compile(r"\(([^)]*?\b([A-Z][A-Z0-9]+-\d+)\b[^)]*)\)")
TICKET_IN_TEXT = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")
# Old-format specs have `ticket:`; new-format specs and close records have `id:`.
FRONTMATTER_TICKETS = [re.compile(rf"^{key}:\s*([A-Za-z][A-Za-z0-9]+-\d+)\s*$", re.MULTILINE)
                       for key in ("ticket", "id")]

# Rule-numbering schemes (this project's own ORD-NN convention) are cross-references to
# other rules, not ticket citations -- excluded by default so "(see ORD-05)" isn't mistaken
# for a ticket tag. Extend with --exclude-prefix for other projects' internal rule IDs.
DEFAULT_EXCLUDED_PREFIXES = {"ORD"}


def _read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (FileNotFoundError, IsADirectoryError, UnicodeDecodeError):
        return ""


def _expand(patterns):
    paths = []
    for pattern in patterns:
        matches = glob.glob(pattern)
        paths.extend(matches if matches else ([pattern] if os.path.isfile(pattern) else []))
    return paths


def _label_for(content, tag_start):
    """Label a tag with the start of its enclosing bullet/paragraph, not an arbitrary
    fixed-width slice -- avoids cutting into the middle of a sentence."""
    para_start = 0
    for marker in ("\n\n", "\n- ", "\n1. ", "\n#"):
        idx = content.rfind(marker, 0, tag_start)
        if idx > para_start:
            para_start = idx
    label = re.sub(r"\s+", " ", content[para_start:tag_start]).strip()
    label = re.sub(r"^[-*#\d.\s]+", "", label)
    return label[:100] if label else "(rule text not found)"


def _extract_tags(rule_files, excluded_prefixes):
    """Find every rule paragraph carrying a ticket tag. Returns {ticket: [label, ...]}
    where label is a short excerpt identifying which rule the tag belongs to."""
    tags = {}
    for path in rule_files:
        content = _read(path)
        if not content:
            continue
        for match in TAG_PATTERN.finditer(content):
            ticket = match.group(2)
            prefix = ticket.split("-", 1)[0].upper()
            if prefix in excluded_prefixes:
                continue
            label = _label_for(content, match.start())
            tags.setdefault(ticket, []).append(f"{os.path.basename(path)}: {label}")
    return tags


def _ticket_from_path(path):
    match = re.search(r"([A-Z][A-Z0-9]+-\d+)", os.path.basename(os.path.dirname(path))) \
        or re.search(r"([A-Z][A-Z0-9]+-\d+)", os.path.basename(path))
    return match.group(1).upper() if match else None


def _ticket_from_design_doc(path, content):
    """Specs and close records carry their ticket in frontmatter; fall back to the path."""
    if content.startswith("---"):
        frontmatter = content.split("\n---", 1)[0]
        for pattern in FRONTMATTER_TICKETS:
            match = pattern.search(frontmatter)
            if match:
                return match.group(1).upper()
    return _ticket_from_path(path)


def _find_citations(archive_dir, design_dir=None):
    """{ticket: {citing_ticket: [file, ...]}} -- every OTHER ticket's phase artifact (or
    spec or close record) that mentions this ticket's tag."""
    citations = {}
    # The design dir (the spec dir since 2.5) usually contains the archive, so a file can match
    # both globs: count each file once, as an archived phase artifact if it is one.
    paths = {os.path.normpath(p): False
             for p in glob.glob(os.path.join(archive_dir, "**", "*_PHASE*.md"), recursive=True)}
    if design_dir:
        for p in glob.glob(os.path.join(design_dir, "**", "*.md"), recursive=True):
            paths.setdefault(os.path.normpath(p), True)
    for path, is_design_doc in sorted(paths.items()):
        content = _read(path)
        if not content:
            continue
        owning_ticket = _ticket_from_design_doc(path, content) if is_design_doc else _ticket_from_path(path)
        if not owning_ticket:
            continue  # an index, template or note: it lists tickets, it doesn't cite rules
        for mentioned in set(TICKET_IN_TEXT.findall(content)):
            if owning_ticket and mentioned.upper() == owning_ticket.upper():
                continue  # a ticket's own artifacts always mention itself; not a citation
            citations.setdefault(mentioned.upper(), {}).setdefault(
                owning_ticket or os.path.basename(path), []).append(path)
    return citations


def _default_rules():
    """AGENTS.md, or CLAUDE.md where there is no AGENTS.md: a CLAUDE.md beside an AGENTS.md does not hold."""
    return ["AGENTS.md"] if os.path.isfile("AGENTS.md") else ["CLAUDE.md"]


def main():
    parser = argparse.ArgumentParser(description="Report citation counts for tagged rules of AGENTS.md "
                                                 "or CLAUDE.md.")
    parser.add_argument("--rules", nargs="+", default=None,
                         help="rule file path(s) or globs to scan for (TICKET) tags; default AGENTS.md, "
                              "or CLAUDE.md when there is no AGENTS.md")
    parser.add_argument("--archive-dir", default="docs/specs/archive",
                         help="directory to scan for phase artifacts citing those tags")
    parser.add_argument("--design-dir", default="",
                         help="directory of specs and close records to scan as well (ticket from frontmatter)")
    parser.add_argument("--exclude-prefix", nargs="*", default=[],
                         help="additional non-ticket prefixes to exclude (ORD is always excluded)")
    args = parser.parse_args()

    rule_files = _expand(args.rules if args.rules is not None else _default_rules())
    if not rule_files:
        print("check-rule-citations: no rule files found, skipping", file=sys.stderr)
        return

    excluded = DEFAULT_EXCLUDED_PREFIXES | {p.upper() for p in args.exclude_prefix}
    tags = _extract_tags(rule_files, excluded)
    if not tags:
        print("check-rule-citations: no ticket-tagged rules found in the given files", file=sys.stderr)
        return

    citations = _find_citations(args.archive_dir, args.design_dir or None)

    print(f"# Rule citation report ({len(tags)} tagged rules)\n")
    print("| Origin ticket | Rule | Cited by | Times |")
    print("|---|---|---|---:|")
    stale = []
    for ticket, labels in sorted(tags.items()):
        citing = citations.get(ticket, {})
        count = sum(len(v) for v in citing.values())
        cited_by = ", ".join(sorted(citing.keys())) or "-- none --"
        for label in labels:
            print(f"| {ticket} | {label} | {cited_by} | {count} |")
        if count == 0:
            stale.append(ticket)

    if stale:
        print(f"\n**{len(stale)} rule(s) never cited again — candidates for the next factory close "
              f"rule-update pass to reconsider (not necessarily wrong, just unconfirmed "
              f"since origin):** {', '.join(stale)}")
    else:
        print("\nEvery tagged rule has been cited again by at least one other ticket's spec or close record.")


if __name__ == "__main__":
    main()
