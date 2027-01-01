#!/usr/bin/env python3
"""A change of the plugin needs a new version, else an installed plugin does not get it: python3 .github/check-version.py <base>

Fails when files of the plugin, its tests aside, changed since HEAD left <base>, and the version in plugin.json is not
higher than the one in <base>. CI runs it on every push: against origin/main on a branch, and on main against what main
was before the push. Exit codes: 0 fine, 1 the version has to go up, 2 it cannot be judged. Stdlib only.
"""
import json
import subprocess
import sys

MANIFEST = "phiwer/.claude-plugin/plugin.json"
PLUGIN = ["phiwer", ":(exclude)phiwer/scripts/tests"]


def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")


def version(commit):
    return json.loads(git("show", f"{commit}:{MANIFEST}"))["version"]


def main(argv):
    if len(argv) != 1:
        print("usage: check-version.py <base>", file=sys.stderr)
        return 2
    base = argv[0]
    try:
        changed = git("diff", "--name-only", f"{base}...HEAD", "--", *PLUGIN).splitlines()
        old, new = version(base), version("HEAD")
        higher = [int(n) for n in new.split(".")] > [int(n) for n in old.split(".")]
    except (subprocess.CalledProcessError, ValueError, KeyError) as exc:
        print(f"version: cannot compare with {base}: {exc}", file=sys.stderr)
        return 2
    if changed and not higher:
        print(f"version: {len(changed)} files of the plugin changed, but the version is {new} and was {old}.")
        print(f"Raise it in {MANIFEST}. Changed: {', '.join(changed[:5])}{', ...' if len(changed) > 5 else ''}")
        return 1
    print(f"version: OK ({old} -> {new}, {len(changed)} files of the plugin changed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
