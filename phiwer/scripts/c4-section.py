#!/usr/bin/env python3
"""Print the C4 diagrams of a spec for a pull request description: python3 c4-section.py <doc>

Prints the C4 subsections of Decision (`### C1 ...` to `### C3 ...`) as they are in the spec, under the heading
"C4 diagrams", so that GitHub draws the Mermaid blocks. Exit 0: printed, 1: the spec has no diagrams, 2: the doc
cannot be read. Stdlib only.
"""
import importlib.util
import os
import re
import sys

HEADING = "C4 diagrams"  # references/pull-request.md looks for it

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
    decision = dict(check_spec.split(text)[1]).get("Decision", "")
    body = "\n\n".join(f"### {name}\n{part}".strip() for name, part in check_spec.parts(decision, "###")
                       if re.match(r"C[1-3]\b", name))
    if "```mermaid" not in body:
        print(f"no C4 diagrams in {argv[0]}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(f"## {HEADING}\n\n{body}\n".encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
