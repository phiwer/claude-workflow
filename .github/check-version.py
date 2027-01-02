#!/usr/bin/env python3
"""A change of the plugin needs a new version, else an installed plugin does not get it:
python3 .github/check-version.py [--any-step] <base>

Tickets are built side by side, so the version is set at the close, after main is merged, one step above it. This fails
when
- files of the plugin, its tests aside, changed since HEAD left <base>, and the version in plugin.json is not one step
  above the one in <base>: the next patch, minor or major. With --any-step it only has to be higher, for a push to main
  that holds more than one merge.
- an open spec names a version that is still to come: another ticket may take it first.

CI runs it on every push and pull request: against origin/main, and on main against what main was before the push.
Exit codes: 0 fine, 1 something has to change, 2 it cannot be judged. Stdlib only.
"""
import json
import re
import subprocess
import sys

MANIFEST = "phiwer/.claude-plugin/plugin.json"
PLUGIN = ["phiwer", ":(exclude)phiwer/scripts/tests"]
SEMVER = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")
IN_TEXT = re.compile(r"(?<![\d.])(\d+)\.(\d+)\.(\d+)(?!\.?\d)")


def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")


def version(commit):
    return json.loads(git("show", f"{commit}:{MANIFEST}"))["version"]


def parse(text):
    """((major, minor, patch), suffix), which sort as semver says: a suffix comes before the version without one."""
    match = SEMVER.fullmatch(text)
    if not match:
        raise ValueError(f"not a version: {text}")
    parts = (match.group(4) or "").split(".")
    suffix = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts] if match.group(4) else [(2, 0, "")]
    return tuple(int(n) for n in match.groups()[:3]), suffix


def steps(core):
    major, minor, patch = core
    return [(major, minor, patch + 1), (major, minor + 1, 0), (major + 1, 0, 0)]


def dotted(core):
    return ".".join(str(n) for n in core)


def planned(core):
    """Lines of open specs that name a later version of this major, or the next major."""
    found = []
    for path in git("ls-tree", "-r", "--name-only", "-z", "HEAD", "--", "docs/specs").split("\0"):
        if not path.endswith(".md") or path.startswith("docs/specs/archive/"):
            continue
        for number, line in enumerate(git("show", f"HEAD:{path}").splitlines(), 1):
            for match in IN_TEXT.finditer(line):
                named = tuple(int(n) for n in match.groups())
                if (named[0] == core[0] and named > core) or named == (core[0] + 1, 0, 0):
                    found.append(f"{path}:{number} names {match.group(0)}")
    return found


def main(argv):
    any_step = argv[:1] == ["--any-step"]
    argv = argv[any_step:]
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: check-version.py [--any-step] <base>", file=sys.stderr)
        return 2
    base = argv[0]
    try:
        changed = git("diff", "--name-only", f"{base}...HEAD", "--", *PLUGIN).splitlines()
        old, new = version(base), version("HEAD")
        was, now = parse(old), parse(new)
        specs = planned(was[0])
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError) as exc:
        print(f"version: cannot compare with {base}: {exc}", file=sys.stderr)
        return 2
    failed = False
    if changed and not (now > was and (any_step or now[0] in [was[0], *steps(was[0])])):
        failed = True
        patch, minor, major = (dotted(core) for core in steps(was[0]))
        print(f"version: {len(changed)} files of the plugin changed, but the version is {new} and {base} has {old}.")
        print(f"At the close, merge main and then set {patch}, {minor} or {major} in {MANIFEST}.")
        print(f"Changed: {', '.join(changed[:5])}{', ...' if len(changed) > 5 else ''}")
    if specs:
        failed = True
        print("version: an open spec names a version that is still to come. Leave it out: it is set at the close.")
        print("\n".join(specs))
    if failed:
        return 1
    print(f"version: OK ({old} -> {new}, {len(changed)} files of the plugin changed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
