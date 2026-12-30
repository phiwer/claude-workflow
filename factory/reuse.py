"""When a check that passed need not run again: its command and the files it checks are the same.

A check's full key covers its id, its command, the shell and the file list of the working tree. A project
check with `paths` also has a narrow key, over the same and the globs, but only the files that match them.
A build keeps the keys of the checks that passed in `Run.passed`, in memory only."""
import hashlib
import json
import os
import shutil
import tempfile

from . import progress
from .common import git, guardrails


def files(root, spec_id, config):
    """{path: "<mode> <hash>"} of each file that git tracks, or that is new and not ignored, as git would
    commit it. The ticket's design output is left out. Works on a copy of git's index, so the real one
    and `git status` stay as they were."""
    index = git(root, "rev-parse", "--path-format=absolute", "--git-path", "index").stdout.strip()
    with tempfile.TemporaryDirectory(prefix="factory-index-") as folder:
        copy = os.path.join(folder, "index")
        if os.path.exists(index):
            # copy2 keeps the modification time, by which git notices an edit within the same second.
            shutil.copy2(index, copy)
        env = dict(os.environ, GIT_INDEX_FILE=copy)
        git(root, "add", "-A", env=env)
        out = git(root, "ls-files", "-s", "-z", env=env).stdout
    listed = {}
    for entry in out.split("\0"):
        if not entry:
            continue
        info, path = entry.split("\t", 1)
        mode, digest, _ = info.split(" ")
        if path.startswith(guardrails.DROPPED_PREFIXES) or progress.is_design_output(path, spec_id, config):
            continue
        listed[path] = f"{mode} {digest}"
    return listed


def key(check, listed, paths=None):
    """The full key, or with `paths` the narrow one. `check` is an entry of against_repo.all_checks."""
    if paths is not None:
        listed = {path: value for path, value in listed.items()
                  if any(guardrails.glob_match(pattern, path) for pattern in paths)}
    data = {"id": check["id"], "run": check["run"], "shell": guardrails.select_shell(),
            "paths": paths, "files": sorted(listed.items())}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8", "surrogateescape")).hexdigest()


def keys(check, listed):
    """The full key, and the narrow one when the check has `paths`."""
    found = {key(check, listed)}
    if check.get("paths"):
        found.add(key(check, listed, check["paths"]))
    return found
