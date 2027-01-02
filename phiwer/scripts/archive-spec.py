#!/usr/bin/env python3
"""Move a finished spec to the archive and keep every link to it working.

    python3 archive-spec.py <doc> --spec-dir docs/specs             a ticket that closes
    python3 archive-spec.py --all --spec-dir docs/specs             every finished spec, once
    python3 archive-spec.py <doc> --spec-dir docs/specs --restore   reopen an archived ticket

<spec dir>/<prefix>/<file> goes to <spec dir>/archive/<prefix>/<file>, with its <ticket>-assets
folder. Links and paths to it in the repo's Markdown files are rewritten, and so are the relative links
inside it. A spec that is not finished is refused: its status must be built or superseded and, for a
single doc, its frontmatter and sections must be as check-docs.py defines them for that status; a built
one that closes cannot have `structure: legacy`. Nothing is committed; the changed files are printed.

It works from the root of the repo: --spec-dir is relative to it, and a doc is looked for in the current
folder first, then from the root. A doc from outside the spec dir is refused. Exit codes: 0 done, 2 refused
or not possible. Stdlib only.
"""
import argparse
import glob
import importlib.util
import os
import posixpath
import re
import subprocess
import sys

DONE = ("built", "superseded")

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-docs.py")
_spec = importlib.util.spec_from_file_location("check_docs", _path)
docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(docs)


class Refused(Exception):
    pass


def git(*args):
    return subprocess.run(("git",) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def read(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def front(text, key):
    head = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    found = re.search(rf"^{key}:[ \t]*([^\s#]+)", head.group(1), re.M) if head else None
    return found.group(1) if found else ""


def structure_problems(text):
    """What keeps a spec that closes out of the archive."""
    problems = docs.structure_problems(text, "spec")
    front = docs.split(text)[0]
    if front.get("status") == "built" and front.get("structure") == "legacy":
        problems.append("structure: legacy is only for specs that were finished before this structure")
    return problems


def norm(path):
    return posixpath.normpath(os.path.relpath(path).replace(os.sep, "/"))


def plan(doc, spec_dir, restore, strict):
    """[(old, new)] for the doc and its assets folder; empty if it is where it belongs."""
    doc, archive = norm(doc), f"{spec_dir}/archive"
    if not os.path.isfile(doc):
        raise Refused(f"no such file: {doc}")
    if not doc.startswith(spec_dir + "/"):
        raise Refused(f"{doc} is not in {spec_dir}")
    text = read(doc)
    ticket, status = front(text, "ticket"), front(text, "status")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*-\d+", ticket):
        raise Refused(f"{doc}: no ticket in its frontmatter")
    if doc.startswith(archive + "/") != restore:
        return []
    if not restore:
        if status not in DONE:
            raise Refused(f"{doc}: status is {status or 'missing'}, not built or superseded")
        problems = structure_problems(text) if strict else []
        if problems:
            raise Refused("\n- ".join([f"{doc} has problems:"] + problems))
    folder = f"{spec_dir if restore else archive}/{ticket.split('-')[0].lower()}"
    moves = [(doc, f"{folder}/{posixpath.basename(doc)}")]
    assets = f"{posixpath.dirname(doc)}/{ticket.lower()}-assets"
    if os.path.isdir(assets):
        moves.append((assets, f"{folder}/{posixpath.basename(assets)}"))
    for _, new in moves:
        if os.path.exists(new):
            raise Refused(f"{new} exists already")
    return moves


def move(old, new):
    os.makedirs(os.path.dirname(new), exist_ok=True)
    if git("ls-files", "--", old).stdout.strip():
        result = git("mv", "--", old, new)
        if result.returncode != 0:
            raise Refused(f"git mv {old}: {result.stderr.decode('utf-8', 'replace').strip()}")
    else:
        os.rename(old, new)


def moved(path, moves):
    """Where a repo-relative path is after the moves."""
    for old, new in moves:
        if path == old or path.startswith(old + "/"):
            return new + path[len(old):]
    return path


def relink(text, was, now, moves):
    """The text of a Markdown file that was at `was` and is at `now`, with its links corrected."""
    def link(match):
        target, tail = re.fullmatch(r"([^#?]*)(.*)", match.group(2), re.S).groups()
        if not target or target.startswith("/") or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", target):
            return match.group(0)
        before = posixpath.normpath(posixpath.join(posixpath.dirname(was), target))
        after = moved(before, moves)
        if not os.path.exists(after):
            return match.group(0)  # broken before the move, or only an example
        if after == before and posixpath.dirname(was) == posixpath.dirname(now):
            return match.group(0)
        slash = "/" if target.endswith("/") else ""
        return match.group(1) + posixpath.relpath(after, posixpath.dirname(now) or ".") + slash + tail

    text = re.sub(r"(\]\(<?|^[ \t]*\[[^\]\n]+\]:[ \t]*<?)([^\s()<>]+)", link, text, flags=re.M)
    for old, new in moves:
        text = re.sub(rf"(?<![\w./-]){re.escape(old)}(?![\w-])", lambda _: new, text)
    return text


def run(moves):
    if not moves:
        return []
    for old, new in moves:
        move(old, new)
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md")
    files = {p for p in listed.stdout.decode("utf-8", "surrogateescape").split("\0") if p}
    files |= {new for _, new in moves if new.endswith(".md")}
    back = [(new, old) for old, new in moves]
    changed = []
    for path in sorted(files):
        if not os.path.isfile(path) or os.path.islink(path):
            continue
        try:
            text = read(path)
        except UnicodeDecodeError:
            continue
        fixed = relink(text, moved(path, back), path, moves)
        if fixed != text:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(fixed)
            changed.append(path)
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Move a finished spec to the archive.")
    parser.add_argument("doc", nargs="?")
    parser.add_argument("--spec-dir", default="docs/specs")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args(argv)
    if bool(args.doc) == args.all or (args.all and args.restore):
        parser.error("give one doc, or --all")
    if args.doc and os.path.isfile(args.doc):
        args.doc = os.path.abspath(args.doc)
    top = git("rev-parse", "--show-toplevel")
    if top.returncode == 0:
        os.chdir(os.fsdecode(top.stdout).rstrip("\r\n"))
    spec_dir = norm(args.spec_dir)
    try:
        if args.all:
            docs = [norm(p) for p in glob.glob(f"{spec_dir}/*/*.md")]
            docs = sorted(d for d in docs if not d.startswith(f"{spec_dir}/archive/")
                          and front(read(d), "ticket") and front(read(d), "status") in DONE)
        else:
            docs = [args.doc]
        moves = [pair for doc in docs for pair in plan(doc, spec_dir, args.restore, not args.all)]
        moves = list(dict.fromkeys(moves))
        changed = run(moves)
    except (Refused, OSError, UnicodeDecodeError) as exc:
        print(f"archive: {exc}", file=sys.stderr)
        return 2
    for old, new in moves:
        print(f"moved: {old} -> {new}")
    for path in changed:
        print(f"links updated: {path}")
    if not moves:
        print("archive: nothing to move")
    return 0


if __name__ == "__main__":
    sys.exit(main())
