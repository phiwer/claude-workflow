#!/usr/bin/env python3
"""List the architecture decision records in force, one line each, without their text.

    python3 list-adrs.py <folder> [--match <word>]... [--limit 40]

Prints "path | status | title", and "| rule" when the record has a line "**Rule:** ...". With --match only those that contain one of the words (any case),
those with most of the words first, and a title hit before a hit in the text. Records that are
superseded, deprecated, rejected, obsolete or withdrawn are left out and counted. Stdlib only. Exit 2: no such folder.
"""
import argparse
import os
import re
import sys

INACTIVE = ("superseded", "deprecated", "rejected", "obsolete", "withdrawn")


def parse(text):
    """(title, status) of a record: MADR frontmatter, a "Status:" line or a "## Status" section."""
    front = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    head = front.group(1) if front else ""
    body = text[front.end():] if front else text
    title = re.search(r"^#[ \t]+(.+)$", body, re.M) or re.search(r"^title:[ \t]*(.+)$", head, re.M)
    status = (re.search(r"^status:[ \t]*(\S.*)$", head, re.M | re.I)
              or re.search(r"^#{2,}[ \t]+Status[ \t]*\r?\n\s*(\S.*)$", body, re.M | re.I)
              or re.search(r"^[-*\s]*Status[*\s]*:[*\s]*(\S.*)$", body, re.M | re.I))
    clean = lambda found: found.group(1).strip(" \t\r\"'*_") if found else ""
    return clean(title), clean(status)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def is_inactive(status):
    return status.lower().startswith(INACTIVE)


def rule_of(text):
    found = re.search(r"^[-*\s]*\*\*Rule:?\*\*:?[ \t]*(\S.*)$", text, re.M | re.I)
    return found.group(1).strip()[:200] if found and not re.match(r"[\[<]", found.group(1)) else ""


def main(argv=None):
    parser = argparse.ArgumentParser(description="List the ADRs in force, one line each.")
    parser.add_argument("folder")
    parser.add_argument("--match", action="append", default=[], metavar="WORD")
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args(argv)
    if not os.path.isdir(args.folder):
        print(f"adrs: no folder {args.folder}", file=sys.stderr)
        return 2
    words = [word.lower() for word in args.match if word.strip()]
    found, inactive = [], 0
    for folder, dirs, files in os.walk(args.folder):
        dirs.sort()
        for name in sorted(files):
            if not name.lower().endswith((".md", ".adoc")) or \
                    re.match(r"(readme|index|template|.*-template)\.", name, re.I):
                continue
            path = os.path.join(folder, name)
            text = read(path)
            title, status = parse(text)
            if is_inactive(status):
                inactive += 1
                continue
            label = f"{name} {title}".lower()
            in_text = sum(word in text.lower() or word in label for word in words)
            if words and not in_text:
                continue
            rank = (-in_text, -sum(word in label for word in words))
            line = f"{path.replace(os.sep, '/')} | {status[:40] or 'no status'} | {title[:120] or name}"
            rule = rule_of(text)
            found.append((rank, f"{line} | {rule}" if rule else line))
    found.sort(key=lambda item: item[0])
    for _, line in found[:args.limit]:
        print(line)
    more = len(found) - args.limit
    print(f"adrs: {len(found)} in force{' that match' if words else ''}, {inactive} not in force"
          + (f"; {more} not shown, use --match" if more > 0 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
