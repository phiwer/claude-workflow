"""Compares a spec with the repo: the files it lists, the names under Impact, and the checks.

`spec` is the data of contract.py with `doc` and `sha256`, `config` the factory's config, `finished`
the chunks that progress.py found. `rev` is None for the working tree, or a commit. Unless said
otherwise a function returns a list of problems, one text each."""
import os
import posixpath
import re
import shutil

from . import contract, copies
from .common import FactoryError, git, guardrails

CONFIG = guardrails.CONFIG_PATH
LISTED_FILES = 20     # in a message about a name
OUTPUT_LINES = 20     # of a check, in a message


def compare(root, spec, config, finished, rev=None):
    """Everything that can be compared without running a command."""
    return ([] if finished else sources(root, spec, rev)) + check_names(root, spec) + \
        files(root, spec, finished, rev) + locked_files(root, spec, config, finished, rev) + \
        copies.problems(root, spec, finished) + impact(root, spec, config, finished, rev)


# --- files ---------------------------------------------------------------------------------

def _paths(output):
    return {path for path in output.split("\0") if path}


def _existing(root, rev, untracked):
    """Repo-relative paths of the files that git tracks; in the working tree without deleted ones,
    and on request with the new ones that are not ignored. New files that changed_files leaves out are
    no part of any change, so they are left out here too."""
    if rev:
        return _paths(git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", rev).stdout)
    found = {path for path in _paths(git(root, "ls-files", "-z").stdout)
             if os.path.lexists(os.path.join(root, path))}
    if untracked:
        new = _paths(git(root, "ls-files", "-z", "--others", "--exclude-standard").stdout)
        found |= {path for path in new if not path.startswith(guardrails.DROPPED_PREFIXES)}
    return found


def _is_folder(path, existing):
    return any(other.startswith(path + "/") for other in existing)


def sources(root, spec, rev=None):
    existing = _existing(root, rev, untracked=True)
    problems = []
    for assumption in spec["assumptions"]:
        for text in re.findall(r"`([^`]+)`", assumption["source"] or ""):
            path = posixpath.normpath(text)
            if path != "." and path not in existing and not _is_folder(path, existing):
                problems.append(f"Assumptions: {assumption['id']} was verified against `{text}`, "
                                f"which is not a file or folder in this repo")
    return problems


def files(root, spec, finished, rev=None):
    """Walks the open chunks in order. Globs are not tested."""
    existing = _existing(root, rev, untracked=True)
    entries = [(chunk["number"], f["op"], f["path"]) for chunk in spec["chunks"]
               if chunk["number"] not in finished for f in chunk["files"]
               if guardrails._is_literal(f["path"])]
    created = [path for _, op, path in entries if op == "create"]
    ignored = set()
    if created:
        # --no-index: a path that an earlier chunk deletes is still in the index now.
        found = git(root, "check-ignore", "-z", "--no-index", "--stdin", check=False,
                    stdin="\0".join(created) + "\0")
        if found.returncode > 1:
            raise FactoryError(f"git check-ignore failed: {found.stderr.strip()}")
        ignored = _paths(found.stdout)
    problems = []
    for number, op, path in entries:
        where = f"Chunks: chunk {number} says {op} `{path}`, but"
        if op == "create":
            if path in existing or _is_folder(path, existing):
                problems.append(f"{where} it already exists at that point")
            elif path in ignored:
                problems.append(f"{where} git ignores that path, so it would never be committed")
            existing.add(path)
        else:
            if path not in existing:
                problems.append(f"{where} there is no such file at that point")
            if op == "delete":
                existing.discard(path)
    return problems


def locked(root, config, rev=None):
    """What no chunk may change: a glob for every approval, and the path of each approved spec."""
    folder, existing = posixpath.normpath(config["specDir"]), _existing(root, rev, untracked=True)
    return [f"{folder}/**/*.approval.json"] + sorted(
        path for path in existing if path.startswith(folder + "/") and path.endswith(".md")
        and contract.approval_path(path) in existing)


def locked_files(root, spec, config, finished, rev=None):
    """The guardrails would refuse these in every attempt, so they are problems from the start."""
    patterns = locked(root, config, rev)
    return [f"Chunks: chunk {chunk['number']} says {f['op']} `{f['path']}`, but nothing can change an "
            f"approved spec or its approval"
            for chunk in spec["chunks"] if chunk["number"] not in finished for f in chunk["files"]
            if guardrails._is_literal(f["path"])
            and any(guardrails.glob_match(pattern, f["path"]) for pattern in patterns)]


# --- names under Impact --------------------------------------------------------------------

def _word(name):
    """Finds the name as a whole word. An end that is no word character needs no boundary."""
    return re.compile((r"(?<!\w)" if re.match(r"\w", name) else "") + re.escape(name) +
                      (r"(?!\w)" if re.search(r"\w\Z", name) else ""))


def _content(root, rev, path):
    if rev:
        return git(root, "cat-file", "blob", f"{rev}:{path}").stdout
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="surrogateescape") as handle:
            return handle.read()
    except OSError as exc:
        raise FactoryError(f"cannot read {path}: {exc}")


def mentions(root, entry, config, rev=None, untracked=False):
    """Sorted paths of the files that mention the name of one Impact entry, in their content or in
    their path. The folders with specs and build reports are history and not searched."""
    word = _word(entry["name"])
    history = tuple(posixpath.normpath(config[key]) + "/" for key in ("specDir", "reportDir"))

    def searched(path):
        return not path.startswith(history) and \
            (entry["in"] is None or guardrails.glob_match(entry["in"], path))

    args = ["grep", "-zlIF", "--full-name", "--no-color", "--no-recurse-submodules"]
    args += ["--untracked"] if untracked and not rev else []
    found = git(root, *args, "-e", entry["name"], *([rev] if rev else []), check=False)
    if found.returncode > 1:
        raise FactoryError(f"git grep failed: {found.stderr.strip()}")
    candidates = {path[len(rev) + 1:] if rev else path for path in _paths(found.stdout)}
    existing = _existing(root, rev, untracked)
    hits = {path for path in existing if searched(path) and word.search(path)}
    hits |= {path for path in (candidates & existing) - hits
             if searched(path) and word.search(_content(root, rev, path))}
    return sorted(hits)


def _kept(entry, path):
    return any(guardrails.glob_match(keep["glob"], path) for keep in entry["keep"])


def _listed(chunks, path):
    return any(guardrails.glob_match(f["path"], path) for chunk in chunks for f in chunk["files"])


def impact_files(root, spec, config, rev=None):
    """Per Impact entry: {"entry", "kept", "inChunks", "outside"}, the last three lists of paths."""
    result = []
    for entry in spec["impact"]:
        groups = {"entry": entry, "kept": [], "inChunks": [], "outside": []}
        for path in mentions(root, entry, config, rev):
            groups["kept" if _kept(entry, path) else
                   "inChunks" if _listed(spec["chunks"], path) else "outside"].append(path)
        result.append(groups)
    return result


def impact(root, spec, config, finished, rev=None):
    if all(chunk["number"] in finished for chunk in spec["chunks"]):
        return []
    problems = []
    for groups in impact_files(root, spec, config, rev):
        entry, outside = groups["entry"], groups["outside"]
        name = f"`{entry['name']}`" + (f" in `{entry['in']}`" if entry["in"] else "")
        if outside:
            cut = f", the first {LISTED_FILES} are" if len(outside) > LISTED_FILES else ""
            problems.append(f"Impact: {name} is also mentioned in {len(outside)} file(s) that no "
                            f"chunk and no keep names{cut}:" +
                            "".join(f"\n      {path}" for path in outside[:LISTED_FILES]))
        elif not finished and not groups["kept"] and not groups["inChunks"]:
            problems.append(f"Impact: {name} is mentioned nowhere; is the name right?")
    return problems


def leftovers(root, spec, config, chunk=None):
    """Files in the working tree that still mention a removed name, as guardrail failures. With a
    chunk number: only files that this chunk lists and no later chunk does."""
    own = [c for c in spec["chunks"] if c["number"] == chunk]
    later = [c for c in spec["chunks"] if chunk is not None and c["number"] > chunk]
    return [{"kind": "impact", "path": path, "name": entry["name"]}
            for entry in spec["impact"] if entry["kind"] == "removed"
            for path in mentions(root, entry, config, untracked=True)
            if not _kept(entry, path)
            and (chunk is None or _listed(own, path) and not _listed(later, path))]


# --- checks --------------------------------------------------------------------------------

def project_config(root):
    """The committed .factory/guardrails.json."""
    try:
        return guardrails.load_config(root, "HEAD")
    except guardrails.GuardrailError as exc:
        missing = git(root, "cat-file", "-e", f"HEAD:{CONFIG}", check=False).returncode != 0
        raise FactoryError(f"{CONFIG} is not in HEAD; commit it first" if missing
                           else f"{CONFIG} in HEAD: {exc.message}")


def check_names(root, spec):
    try:
        project = {check["id"] for check in project_config(root)["checks"]}
    except FactoryError as exc:
        return [str(exc)]
    own = {check["name"] for check in spec["checks"]}
    problems = [f"Checks: {name} is also the name of a check in {CONFIG}; use another name"
                for name in sorted(own & project)]
    return problems + [
        f"Acceptance criteria: {c['id']} names the check {c['check']}, which is neither under "
        f"Checks nor in {CONFIG}" for c in spec["criteria"]
        if c["check"] is not None and c["check"] not in own | project]


def all_checks(root, spec):
    """The project's checks, then the spec's own, in the form that run_check takes."""
    return project_config(root)["checks"] + [
        {"id": c["name"], "run": c["run"], "timeoutSec": c["timeoutSec"]} for c in spec["checks"]]


def _new_checks(spec):
    return {c["check"] for c in spec["criteria"] if c["kind"] == "new"}


def not_due(spec, chunk):
    """Names of the checks that are still expected to fail after this chunk: a later chunk covers a
    `new` criterion that names them."""
    later = {key for c in spec["chunks"] if c["number"] > chunk for key in c["covers"]}
    return {c["check"] for c in spec["criteria"] if c["kind"] == "new" and c["id"] in later}


RESULT_TEXT = {
    (True, "fail"): "ok, fails until the build",
    (True, "not started"): "ok, cannot start until the build",
    (True, "pass"): "PROBLEM: passes already",
    (False, "pass"): "ok, passes",
    (False, "fail"): "PROBLEM: fails",
    (False, "not started"): "PROBLEM: cannot start",
}

WHAT_TO_DO = (     # in this order
    (lambda new, result: new and result == "pass",
     "make the criterion unchanged, or let the command test the new behaviour"),
    (lambda new, result: not new and result == "fail",
     "make it pass before the build, or make its criterion new if the build has to"),
    (lambda new, result: not new and result == "not started",
     "correct the command, or install what it needs"),
    (lambda new, result: result == "timed out",
     "find out why it takes so long, or give it a longer timeout"),
)


def result_text(result, new):
    """What a check's result before the build means; `new` when a [new: ...] criterion names it."""
    return "PROBLEM: timed out" if result == "timed out" else RESULT_TEXT[(bool(new), result)]


def _shell_starts():
    """Whether the shell that runs the checks exists. Without it no check can start, and nothing
    about a check's own command can be advised."""
    shell = guardrails.select_shell()
    return shell == "platform" or shutil.which(shell) is not None


def verdict(spec, results):
    """The lines that sum up the results when none of them is a problem."""
    if not results:
        return ["Checks: none"]
    new_checks = _new_checks(spec)
    new = [name for name in results if name in new_checks]
    lines = [f"Checks: all {len(results)} as expected"]
    if new:
        lines.append(f"  {len(new)} prove the new behaviour: they fail now and must pass after the build")
    if len(results) > len(new):
        lines.append(f"  {len(results) - len(new)} guard what exists: they pass now and must still pass")
    waiting = [name for name in new if results[name] == "not started"]
    if waiting:
        question = "Is its command right?" if len(waiting) == 1 else "Are their commands right?"
        lines.append(f"  {len(waiting)} of them cannot start yet: {', '.join(waiting)}. {question}")
    return lines


def what_to_do(spec, results):
    """One line of advice per kind of problem among the results, without a heading."""
    if not _shell_starts():
        return []
    new_checks = _new_checks(spec)
    lines = []
    for applies, advice in WHAT_TO_DO:
        names = [name for name, result in results.items() if applies(name in new_checks, result)]
        if names:
            lines.append(f"  {', '.join(names)}: {advice}")
    return lines


def baseline(root, spec, log=print, known=None):
    """Runs every check on the working tree as it is. Returns ({check: result}, problems), with the
    results pass, fail, not started and timed out. `known`: {check: result} of the checks that are not
    run again; they are in the results like the others, with `, not run again` after their text."""
    known = known or {}
    expected_to_fail, shell = _new_checks(spec), guardrails.select_shell()
    shrink_only = project_config(root)["shrinkOnlyPaths"]
    results, problems = {}, []
    checks = all_checks(root, spec)
    width = max((len(check["id"]) for check in checks), default=0)
    try:
        before = guardrails.tree_snapshot(root, shrink_only)
        for check in checks:
            name, new = check["id"], check["id"] in expected_to_fail
            if name in known:
                results[name] = known[name]
                log(f"  {name:<{width}}  {result_text(results[name], new)}, not run again")
                continue
            tail = ""
            try:
                # extra: a new check that cannot start is a failure, not an error of the script.
                entry, failure = guardrails.run_check(dict(check, extra=new), root, shell)
            except guardrails.GuardrailError as exc:
                # For a new check only the shell itself can fail to start, which is a problem.
                results[name], new = "not started", False
                problems.append(exc.message)
            else:
                tail = "".join(f"\n      {line}" for line in
                               (failure or {"outputTail": ""})["outputTail"].splitlines()[-OUTPUT_LINES:])
                if not failure:
                    results[name] = "pass"
                    if new:
                        problems.append(f"check {name} passes already, but a [new: {name}] criterion "
                                        f"says that it fails until the build is done")
                elif failure["timedOut"]:
                    results[name] = "timed out"
                    problems.append(f"check {name} timed out after {check['timeoutSec']}s{tail}")
                else:
                    results[name] = "not started" if entry["exit"] in (126, 127) else "fail"
                    if not new:
                        problems.append(f"check {name} fails (exit {entry['exit']}), but it has to "
                                        f"pass before the build{tail}")
            log(f"  {name:<{width}}  {result_text(results[name], new)}")
        after = guardrails.tree_snapshot(root, shrink_only)
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)
    changed = sorted(path for path in set(before) | set(after)
                     if path not in before or path not in after or before[path] != after[path])
    if changed:
        problems.append("the checks changed files in the repo; let git ignore them, or write them "
                        "elsewhere:" +
                        "".join(f"\n      {path}" for path in changed))
    return results, problems
