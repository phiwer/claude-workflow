"""A ticket's branches and its home: the checkout that the factory works in for the ticket. Every
command derives the home from git; no file records it."""
import os
import re
import subprocess
import time

from . import commands, contract, workflow
from .common import FactoryError, changed_files, current_ref, default_branch, git, lock_path, same_path, shell_argv
from .session import foreground


def version_of(branch, spec_id):
    """1 for `<id>`, n for `<id>-v<n>` (n of 2 or more, no leading zeros), None for any other name."""
    if not branch:
        return None
    key = spec_id.lower()
    if branch == key:
        return 1
    match = re.fullmatch(re.escape(key) + r"-v([1-9][0-9]*)", branch)
    return int(match.group(1)) if match and int(match.group(1)) >= 2 else None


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
    ref = current_ref(path)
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
                           f"Run: {commands.factory('start', spec_id)}")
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


def next_ref(root, spec_id):
    """The full ref of the ticket's highest version branch, local or at origin, or None."""
    branches = _branches(root, spec_id)
    if not branches:
        return None
    name, local = branches[max(branches)]
    return f"refs/heads/{name}" if local else f"refs/remotes/origin/{name}"


def _has(root, ref):
    return git(root, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", check=False).returncode == 0


def start_point(root):
    """Where a new ticket branch starts: the tip of the default branch, local, else at origin; else
    HEAD. A full ref, since a tag can have a branch's name."""
    name = default_branch(root)
    for ref in (f"refs/heads/{name}", f"refs/remotes/origin/{name}") if name else ():
        if _has(root, ref):
            return ref
    return "HEAD"


def _short(root, ref):
    return git(root, "rev-parse", "--short", f"{ref}^{{commit}}").stdout.strip()


def start(root, spec_id, log, worktree=None):
    """The ticket's home. Without one, it switches `root` to the ticket's branch, or creates a worktree
    at the default path on it: `worktree` decides, None for the config's "worktrees". Then, when the home
    is a worktree, found or created, it runs the command of the key "setup" of the home's config there."""
    found = find(root, spec_id)
    if found:
        log(f"{spec_id} is already started in {found}")
        home_path = found
    else:
        config = workflow.load_config(root)     # also with an option, so an invalid config is refused
        if worktree is None:
            worktree = config.get("worktrees", False)
        home_path = _in_worktree(root, spec_id, log) if worktree else _in_checkout(root, spec_id, log)
    _set_up(home_path, spec_id, log)
    return home_path


def _set_up(home_path, spec_id, log):
    """Runs the home's setup command in the home, unless the home is the main checkout, the config has
    none, or a build runs there. Its output goes to standard error, its standard input is empty."""
    if same_path(checkouts(home_path)[0]["path"], home_path):
        return
    command = workflow.load_config(home_path).get("setup")
    if not command:
        return
    lock = lock_path(home_path)
    if os.path.lexists(lock):
        log(f"A build is running in {home_path}, so the setup was not run. If no build is running, delete {lock}")
        return
    log(f"Setting up {home_path}: {command}")
    began = time.monotonic()
    code = foreground(shell_argv(command), home_path, stdin=subprocess.DEVNULL, stdout=2, stderr=2)
    if code != 0:
        raise FactoryError(f"the setup command failed with exit code {code} in {home_path}: {command}\n"
                           f"The worktree stays. Fix the cause there, then run: {commands.factory('start', spec_id)}")
    log(f"Setup done, {round(time.monotonic() - began)}s")


def _in_checkout(root, spec_id, log):
    """Switches `root` to the ticket's branch, after refusals that change nothing."""
    main = checkouts(root)[0]["path"]
    parent = os.path.join(os.path.dirname(main), os.path.basename(main) + ".worktrees")
    if same_path(os.path.dirname(os.path.realpath(root)), parent):
        raise FactoryError(f"{root} is the worktree of another ticket, and switching it would take that "
                           f"ticket's home away. Run {commands.factory('start', spec_id)} in the main checkout {main}, "
                           f"or use --worktree")
    lock = lock_path(root)
    if os.path.lexists(lock):
        raise FactoryError(f"a build is running in {root}, so its branch cannot be switched. "
                           f"If no build is running, delete {lock}")
    files = sorted(changed_files(root))
    if files:
        raise FactoryError(f"{root} has uncommitted files, and the switch to {spec_id}'s branch needs "
                           "a clean tree:\n" + "\n".join(f"  {path}" for path in files)
                           + "\nCommit them, move them away, or have git ignore them (.gitignore, or "
                           ".git/info/exclude for your own files); or use --worktree")
    before_ref = current_ref(root)
    before = before_ref[len("refs/heads/"):] if before_ref.startswith("refs/heads/") else before_ref
    before = before or _short(root, "HEAD")
    git(root, "worktree", "prune")
    ref = next_ref(root, spec_id)
    if ref and ref.startswith("refs/heads/"):
        name = ref[len("refs/heads/"):]
        git(root, "switch", "-q", "--no-overwrite-ignore", name)
        done = f"to the existing branch {name}"
    elif ref:
        name = ref[len("refs/remotes/origin/"):]
        git(root, "switch", "-q", "--no-overwrite-ignore", "--track", "-c", name, ref)
        done = f"to {name} from origin/{name}"
    else:
        point = start_point(root)
        commit = _short(root, point)
        git(root, "switch", "-q", "--no-overwrite-ignore", "--no-track", "-c", spec_id.lower(), point)
        done = f"to a new branch {spec_id.lower()} at {commit}"
    home_path = os.path.realpath(root)
    log(f"Switched {home_path} from {before} {done}")
    return home_path


def _in_worktree(root, spec_id, log):
    """Creates a worktree at the default path on the ticket's branch."""
    settings = (".factory/config.json", ".factory/guardrails.json")
    for path in settings:
        if git(root, "status", "--porcelain", "--", path).stdout.strip():
            raise FactoryError(f"{path} has uncommitted changes in {root}, and the new worktree would not "
                               "have them; commit them first")
    path = default_path(root, spec_id)
    git(root, "worktree", "prune")
    ref = next_ref(root, spec_id)
    if ref and ref.startswith("refs/heads/"):
        name = ref[len("refs/heads/"):]
        git(root, "worktree", "add", path, name)
        done = f"on the existing branch {name}"
    elif ref:
        name = ref[len("refs/remotes/origin/"):]
        git(root, "worktree", "add", "--track", "-b", name, path, ref)
        done = f"from origin/{name}"
    else:
        point = start_point(root)
        commit = _short(root, point)
        git(root, "worktree", "add", "--no-track", "-b", spec_id.lower(), path, point)
        done = f"on a new branch {spec_id.lower()} at {commit}"
    home_path = os.path.realpath(path)
    log(f"Created {home_path} {done}")
    return home_path
