#!/usr/bin/env python3
"""Report whether CLAUDE.md rules that cite a ticket are ever cited again.

Every CLAUDE.md rule added via a retrospective carries a ticket tag, e.g. "(TRA-1475)" or
"(Precedent: TRA-1475 -- OrderSnapshotService...)" -- a claim that the rule earned its place
because of that ticket. This script checks whether that ticket is referenced again in any
LATER, DIFFERENT ticket's design doc (--design-dir), or in the older pipeline's archived
phase artifacts (*_PHASE*.md under --archive-dir) -- a signal the
rule is still actively relevant to how work gets reviewed and implemented.

A rule whose origin ticket is never cited again is not necessarily wrong -- it may just not
have come up -- but it is a legitimate candidate for a human to reconsider during the next
/wf-close rule-update pass, rather than assuming every rule earns permanent shelf
space by default.

Usage:
    python3 check-rule-citations.py --rules CLAUDE.md .claude/rules/*.md --design-dir docs/specs
    python3 check-rule-citations.py --rules CLAUDE.md --archive-dir docs/specs/archive

--design-dir is read with all its folders, an archive in it included. The default of --archive-dir
therefore counts only without --design-dir. A tag counts only when its prefix is a folder of specs in
there, such as tra/ for TRA-1475, so "(UTF-8)" is no ticket tag. --exclude-prefix names
prefixes of rule ids, so that "(see ORD-05)" does not count as a ticket tag.

Best-effort: a missing/unreadable file is skipped, never aborts.
"""
import argparse
import glob
import os
import re
import sys

TAG_PATTERN = re.compile(r"\(([^)]*?\b([A-Z][A-Z0-9]+-\d+)\b[^)]*)\)")
TICKET_IN_TEXT = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")
FRONTMATTER_TICKET = re.compile(r"^ticket:\s*([A-Za-z][A-Za-z0-9]+-\d+)[ \t]*(?:[ \t]#.*)?$", re.MULTILINE)

DEFAULT_ARCHIVE = "docs/specs/archive"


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


def _extract_tags(rule_files, prefixes):
    """Find every rule paragraph carrying a ticket tag with one of the prefixes. Returns {ticket: [label, ...]}
    where label is a short excerpt identifying which rule the tag belongs to."""
    tags = {}
    for path in rule_files:
        content = _read(path)
        if not content:
            continue
        for match in TAG_PATTERN.finditer(content):
            ticket = next((found for found in TICKET_IN_TEXT.findall(match.group(1))
                           if found.split("-", 1)[0] in prefixes), None)
            if not ticket:
                continue
            label = _label_for(content, match.start())
            tags.setdefault(ticket, []).append(f"{os.path.basename(path)}: {label}")
    return tags


def _ticket_from_path(path):
    match = re.search(r"([A-Z][A-Z0-9]+-\d+)", os.path.basename(os.path.dirname(path))) \
        or re.search(r"([A-Z][A-Z0-9]+-\d+)", os.path.basename(path))
    return match.group(1).upper() if match else None


def _ticket_from_design_doc(path, content):
    """Design docs (wf-design) carry their ticket in frontmatter; fall back to the path."""
    match = FRONTMATTER_TICKET.search(content.split("\n---", 1)[0]) if content.startswith("---") else None
    return match.group(1).upper() if match else _ticket_from_path(path)


def _spec_files(archive_dir=None, design_dir=None):
    """{path: is it a design doc, and not a phase artifact}"""
    # The design dir (the spec dir since 2.5) usually contains the archive, so a file can match
    # both globs: count each file once, as an archived phase artifact if it is one.
    paths = {}
    if archive_dir:
        for p in glob.glob(os.path.join(archive_dir, "**", "*_PHASE*.md"), recursive=True):
            paths[os.path.normpath(p)] = False
    if design_dir:
        for p in glob.glob(os.path.join(design_dir, "**", "*.md"), recursive=True):
            paths.setdefault(os.path.normpath(p), True)
    return paths


def _ticket_prefixes(paths):
    """The prefixes that have a folder of specs, in upper case: tra/ and the older TRA-1475/ both give TRA."""
    folders = {os.path.basename(os.path.dirname(os.path.abspath(path))) for path in paths}
    return {re.sub(r"-\d+$", "", folder).upper() for folder in folders}


def _find_citations(paths):
    """{ticket: {citing_ticket: [file, ...]}} -- every OTHER ticket's phase artifact (or
    design doc) that mentions this ticket's tag. paths: from _spec_files."""
    citations = {}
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


def never_cited(rule_files, design_dir, excluded_prefixes):
    """[(ticket, file, label)] of the tagged rules that no other ticket's doc in design_dir cites, with
    the labels of the printed table. excluded_prefixes: as --exclude-prefix, in upper case."""
    paths = _spec_files(design_dir=design_dir)
    citations, prefixes = _find_citations(paths), _ticket_prefixes(paths) - excluded_prefixes
    found = [(ticket, path, label) for path in rule_files
             for ticket, labels in _extract_tags([path], prefixes).items() if ticket not in citations
             for label in labels]
    return sorted(found, key=lambda rule: rule[0])


def main():
    parser = argparse.ArgumentParser(description="Report citation counts for tagged CLAUDE.md rules.")
    parser.add_argument("--rules", nargs="+", default=["CLAUDE.md"],
                         help="rule file path(s) or globs to scan for (TICKET) tags")
    parser.add_argument("--archive-dir", default="",
                         help="directory to scan for phase artifacts citing those tags "
                              f"(default: {DEFAULT_ARCHIVE}, or none with --design-dir)")
    parser.add_argument("--design-dir", default="",
                         help="directory of wf-design docs to scan as well (ticket from frontmatter)")
    parser.add_argument("--exclude-prefix", nargs="*", default=[],
                         help="prefixes that are not tickets, such as those of rule ids")
    args = parser.parse_args()

    rule_files = _expand(args.rules)
    if not rule_files:
        print("check-rule-citations: no rule files found, skipping", file=sys.stderr)
        return

    archive_dir = args.archive_dir or ("" if args.design_dir else DEFAULT_ARCHIVE)
    paths = _spec_files(archive_dir, args.design_dir)
    tags = _extract_tags(rule_files, _ticket_prefixes(paths) - {p.upper() for p in args.exclude_prefix})
    if not tags:
        print("check-rule-citations: no ticket-tagged rules found in the given files", file=sys.stderr)
        return

    citations = _find_citations(paths)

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
        print(f"\n**{len(stale)} rule(s) never cited again — candidates for the next /wf-close "
              f"rule-update pass to reconsider (not necessarily wrong, just unconfirmed "
              f"since origin):** {', '.join(stale)}")
    else:
        print("\nEvery tagged rule has been cited again by at least one later ticket.")


if __name__ == "__main__":
    main()
