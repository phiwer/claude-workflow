#!/usr/bin/env python3
"""Print the C4 diagrams of a spec for a pull request description: python3 c4-section.py <doc>

Prints the section "C4 diagrams" as it is in the spec, so that GitHub draws the Mermaid blocks. Exit 0:
printed, 1: the spec has no diagrams, 2: the doc cannot be read. Stdlib only.
"""
import importlib.util
import os
import sys

SECTION = "C4 diagrams"

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-spec.py")
_spec = importlib.util.spec_from_file_location("check_spec", _path)
check_spec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_spec)


def main(argv):
    if len(argv) != 1:
        print("usage: c4-section.py <doc>", file=sys.stderr)
        return 2
    try:
        with open(argv[0], encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        print(f"cannot read {argv[0]}: {exc}", file=sys.stderr)
        return 2
    body = dict(check_spec.split(text)[1]).get(SECTION, "").strip()
    if "```mermaid" not in body:
        print(f"no C4 diagrams in {argv[0]}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(f"## {SECTION}\n\n{body}\n".encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
