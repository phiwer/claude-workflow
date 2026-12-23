"""A ticket's branches and its home: the checkout that the factory works in for the ticket. Every
command derives the home from git; no file records it."""
import os
import re

from . import contract
from .common import FactoryError, git


def version_of(branch, spec_id):
    """1 for `<id>`, n for `<id>-v<n>` (n of 2 or more, no leading zeros), None for any other name."""
    if not branch:
        return None
    key = spec_id.lower()
    if branch == key:
        return 1
    match = re.fullmatch(re.escape(key) + r"-v([1-9][0-9]*)", branch)
    return int(match.group(1)) if match and int(match.group(1)) >= 2 else None


def same_path(a, b):
    """Whether two paths name the same folder, after links and, on Windows, case."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def checkouts(root):
    """Every checkout of root's repo, the main checkout first: [{path, branch or None, prunable}]."""
    out = git(root, "worktree", "list", "--porcelain", "-z").stdout
    entries, entry = [], None
    for field in out.split("\0"):
        if not field:
            entry = None
            continue
        key, _, value = field.partition(" ")
        if key == "worktree":
            entry = {"path": os.path.realpath(value), "branch": None, "prunable": False}
            entries.append(entry)
        elif entry is None:
            continue
        elif key == "branch":
            entry["branch"] = value[len("refs/heads/"):] if value.startswith("refs/heads/") else value
        elif key == "prunable":
            entry["prunable"] = True
    if not entries:
        raise FactoryError(f"git lists no checkout of the repo in {root}")
    return entries


def default_path(root, spec_id):
    """`<parent of the main checkout>/<its name>.worktrees/<id>`."""
    main = checkouts(root)[0]["path"]
    return os.path.join(os.path.dirname(main), os.path.basename(main) + ".worktrees", spec_id.lower())


def find(root, spec_id):
    """The ticket's home, or None. Changes nothing."""
    entries = [entry for entry in checkouts(root) if not entry["prunable"]]
    mine = [entry for entry in entries if version_of(entry["branch"], spec_id)]
    if len(mine) > 1:
        raise FactoryError(f"{spec_id} has its branches checked out in more than one place; keep one:\n"
                           + "\n".join(f"  {entry['path']} ({entry['branch']})" for entry in mine))
    if mine:
        return mine[0]["path"]
    default = default_path(root, spec_id)
    listed = next((entry["path"] for entry in entries if same_path(entry["path"], default)), None)
    if listed:
        return listed
    if os.path.lexists(default):
        raise FactoryError(f"{default} exists but is not a worktree of this repo; move it away")
    return None


def spec_id_of(target):
    """The ticket ID of a command's argument: an ID, upper-cased, or the ID in a spec's file name.
    None when there is none."""
    if target.endswith(".md"):
        match = contract.FILE_NAME.fullmatch(os.path.basename(target))
        return match.group(1).upper() if match else None
    found = target.upper()
    return found if contract.SPEC_ID.fullmatch(found) else None


def home(root, target):
    """The folder that a command for `target` (an ID or a spec's path) works in."""
    spec_id = spec_id_of(target)
    return (find(root, spec_id) if spec_id else None) or root


def target_in(home_path, target):
    """What to look the spec up by in the home: a path in it stays as it is, any other path gives its ID."""
    if not target.endswith(".md"):
        return target
    full = os.path.normcase(os.path.realpath(os.path.abspath(target)))
    inside = os.path.normcase(os.path.realpath(home_path))
    try:
        if os.path.commonpath([full, inside]) == inside:
            return target
    except ValueError:      # another drive
        pass
    return spec_id_of(target) or target


def require_branch(path, spec_id):
    """Raises unless the checkout at `path` is on one of the ticket's branches."""
    # The full name, as in `checkouts`: `--short` gives `heads/<name>` when a tag has the same name.
    found = git(path, "symbolic-ref", "-q", "HEAD", check=False)
    ref = found.stdout.strip() if found.returncode == 0 else ""
    branch = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref
    if not branch:
        raise FactoryError(f"{path} has a detached HEAD, not one of the branches of {spec_id}; "
                           f"switch it to {spec_id.lower()}, or {spec_id.lower()}-v<n> of a later version")
    if version_of(branch, spec_id) is None:
        raise FactoryError(f"{path} is on branch {branch}, not on one of the branches of {spec_id}; "
                           f"switch it to {spec_id.lower()}, or {spec_id.lower()}-v<n> of a later version")


def require_home(root, target):
    """The home of `target`'s ticket, on one of its branches, for a command that commits there."""
    spec_id = spec_id_of(target)
    if not spec_id:
        return root     # the command's own lookup tells what is wrong with the argument
    found = find(root, spec_id)
    if not found:
        raise FactoryError(f"{spec_id} is not started: no checkout has its branch {spec_id.lower()}. "
                           f"Run: factory start {spec_id}")
    require_branch(found, spec_id)
    return found


def _branches(root, spec_id):
    """{version: (branch name, whether it is local)} of the ticket's branches here and at origin; a
    local branch wins over origin's of the same name."""
    refs = git(root, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin").stdout
    found = {}
    for ref in refs.splitlines():
        for prefix, local in (("refs/heads/", True), ("refs/remotes/origin/", False)):
            if ref.startswith(prefix):
                name = ref[len(prefix):]
                version = version_of(name, spec_id)
                if version and (local or version not in found):
                    found[version] = (name, local)
    return found


def start(root, spec_id, log):
    """The ticket's home, created as a worktree at the default path when there is none."""
    found = find(root, spec_id)
    if found:
        log(f"{spec_id} is already started in {found}")
        return found
    settings = (".factory/config.json", ".factory/guardrails.json")
    for path in settings:
        if git(root, "status", "--porcelain", "--", path).stdout.strip():
            raise FactoryError(f"{path} has uncommitted changes in {root}, and the new worktree would not "
                               "have them; commit them first")
    path = default_path(root, spec_id)
    git(root, "worktree", "prune")
    branches = _branches(root, spec_id)
    if branches:
        name, local = branches[max(branches)]
        if local:
            git(root, "worktree", "add", path, name)
            done = f"on the existing branch {name}"
        else:
            git(root, "worktree", "add", "--track", "-b", name, path, f"origin/{name}")
            done = f"from origin/{name}"
    else:
        commit = git(root, "rev-parse", "--short", "HEAD").stdout.strip()
        git(root, "worktree", "add", "-b", spec_id.lower(), path, "HEAD")
        done = f"on a new branch {spec_id.lower()} at {commit}"
    home_path = os.path.realpath(path)
    log(f"Created {home_path} {done}")
    return home_path
