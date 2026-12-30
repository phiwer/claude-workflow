"""When a check that passed need not run again: its command and the files it checks are the same.

A check's full key covers its id, its command, the shell and the file list of the working tree. A project
check with `paths` also has a narrow key, over the same and the globs, but only the files that match them.
A build keeps the keys of the checks that passed in `Run.passed`, in memory only. `factory approve` writes
the results it got, with their full keys, to FILE, which the build's first step reads."""
import hashlib
import json
import os
import shutil
import tempfile

from . import progress
from .common import git, guardrails, write_json, write_text

FILE = ".factory/runs/checks.json"
VERSION = 1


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


def save(root, checks, listed, results):
    """Writes the results of these checks, {check id: result}, with their full keys on the files listed;
    replaces an earlier file whole."""
    write_text(os.path.join(root, os.path.dirname(FILE), ".gitignore"), "*\n")
    write_json(os.path.join(root, FILE), {"version": VERSION, "results": {
        check["id"]: {"key": key(check, listed), "result": results[check["id"]]}
        for check in checks if check["id"] in results}})


def load(root):
    """{check id: {"key", "result"}} from FILE; {} when it is missing, cannot be read, or has another
    version or shape anywhere."""
    try:
        with open(os.path.join(root, FILE), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or set(data) != {"version", "results"} or data["version"] != VERSION \
            or isinstance(data["version"], bool) or not isinstance(data["results"], dict):
        return {}
    for entry in data["results"].values():
        if not isinstance(entry, dict) or set(entry) != {"key", "result"} \
                or not all(isinstance(entry[name], str) for name in entry):
            return {}
    return data["results"]
