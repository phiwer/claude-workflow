"""Which of a project's rule files apply to a set of paths. In each folder `AGENTS.md` counts, or `CLAUDE.md`
where that folder has no `AGENTS.md`; all of `.claude/rules/` always counts. Code decides this, so it is the same
for every vendor's worker."""
import os

from .common import git

NAMES = ("AGENTS.md", "CLAUDE.md")     # the first one that a folder has counts
RULES_DIR = ".claude/rules/"
WILDCARDS = "*?"


def applying(root, paths=()):
    """The tracked rule files that apply to `paths` (files or globs, relative to the root), as a list:
    the root's, those of the folders that hold a path, then .claude/rules/**/*.md."""
    tracked = [name for name in git(root, "ls-files", "-z").stdout.split("\0")
               if name and os.path.exists(os.path.join(root, name))]
    by_folder = {}
    for name in tracked:
        folder, _, base = name.rpartition("/")
        if base in NAMES and not _in_dot_claude(folder):
            by_folder.setdefault(folder, set()).add(base)
    found = []
    for folder in sorted(by_folder, key=lambda f: f.split("/") if f else []):
        if folder == "" or any(_counts(folder, path) for path in paths):
            base = next(n for n in NAMES if n in by_folder[folder])
            found.append(f"{folder}/{base}" if folder else base)
    found += sorted(name for name in tracked if name.startswith(RULES_DIR) and name.endswith(".md"))
    return found


def _in_dot_claude(folder):
    return folder == ".claude" or folder.startswith(".claude/")


def _counts(folder, path):
    """Whether the rule file of `folder` ("" for the root) applies to the file or glob `path`."""
    path = path.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    cut = min((path.index(c) for c in WILDCARDS if c in path), default=None)
    if cut is None:
        return _holds(folder, path.rpartition("/")[0])
    prefix = path[:cut].rpartition("/")[0]
    return _holds(folder, prefix) or _holds(prefix, folder)


def _holds(outer, inner):
    """Whether the folder `outer` is `inner` or one of the folders above it."""
    return outer == "" or inner == outer or inner.startswith(outer + "/")
