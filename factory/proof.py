"""The proof that a new check depends on the code of its chunk: the check runs again with the chunk's
non-test files set back to the state before it, and has to fail there.

The files are set aside as plain copies in .factory/runs/set-aside/, one folder per checkout, with a
manifest that is written once, after both copies are complete and before anything in the checkout changes.
A set-aside/ without a manifest means that nothing was changed yet."""
import json
import os
import shutil
import stat
import time

from . import against_repo, progress
from .common import FactoryError, current_ref, git, guardrails, head, read_json, tree_state

FOLDER = ".factory/runs/set-aside"
MANIFEST = "manifest.json"
COPY_ADVICE = "Copy what you need from its folder aside, then delete .factory/runs/set-aside."
NEXT_BUILD = "The next factory build puts them back."
MTIME_STEP = 2     # seconds; Python takes a .pyc for current when the size and the second are the same


# --- which checks, against which state -----------------------------------------------------

def due(root, spec, chunk):
    """[(check name, first chunk that covers a `new` criterion with it)] for the new checks that become due
    with this chunk, in the order of against_repo.all_checks. Chunks are numbers."""
    now = against_repo.not_due(spec, chunk - 1) - against_repo.not_due(spec, chunk)
    if not now:
        return []
    criteria = {}
    for criterion in spec["criteria"]:
        if criterion["kind"] == "new" and criterion["check"] in now:
            criteria.setdefault(criterion["check"], set()).add(criterion["id"])
    first = {name: min(c["number"] for c in spec["chunks"] if ids & set(c["covers"]))
             for name, ids in criteria.items()}
    return [(check["id"], first[check["id"]]) for check in against_repo.all_checks(root, spec)
            if check["id"] in first]


def _before(run, chunk, first, base):
    """The state before the first chunk that covers the check, or None when it cannot be tried."""
    if first == chunk:
        return base
    commit = run.finished.get(first)
    if not commit:
        return None
    parent = git(run.root, "rev-parse", "-q", "--verify", f"{commit}^1", check=False).stdout.strip()
    if not parent:
        return None
    trees = git(run.root, "rev-parse", f"{parent}^{{tree}}", f"{commit}^{{tree}}").stdout.split()
    # Recorded by hand: the parent holds the chunk's code already.
    return None if trees[0] == trees[1] else parent


# --- the proof -----------------------------------------------------------------------------

def prove(run, chunk, base):
    """Runs the proof on the working tree and leaves the tree as it was. Returns [{"check", "result"}] in the
    order of `due`, with the results `fails`, `passes` and `only tests`. A check that cannot be tried is left out;
    without testPaths that is every check. Raises FactoryError, and changes nothing, when set-aside/ has a
    manifest already: those are the only copies of someone's work."""
    try:
        return _prove(run, chunk, base)
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)
    except OSError as exc:
        raise FactoryError(f"the proof failed: {exc}")


def _prove(run, chunk, base):
    root = run.root
    config = against_repo.project_config(root)
    tests, checks = config["testPaths"], due(root, run.spec, chunk)
    if not tests or not checks:
        return []
    _clear(root)
    groups = {}
    for name, first in checks:
        before = _before(run, chunk, first, base)
        if before:
            groups.setdefault(before, []).append(name)
    known = {check["id"]: check for check in against_repo.all_checks(root, run.spec)}
    results = {}
    for before, names in groups.items():
        results.update(_group(run, chunk, before, [known[name] for name in names], tests,
                              config["shrinkOnlyPaths"]))
    return [{"check": name, "result": results[name]} for name, _ in checks if name in results]


def _group(run, chunk, before, checks, tests, shrink_only):
    """Sets aside, sets back, runs and puts back for the checks that share one state before."""
    root, spec_id = run.root, run.spec["id"]
    differing = sorted(path for path in _differing(root, before)
                       if not any(guardrails.glob_match(glob, path) for glob in tests)
                       and not progress.is_design_output(path, spec_id, run.config))
    if not differing:
        return {check["id"]: "only tests" for check in checks}
    paths = sorted(set(differing) | set(_baselines(root, shrink_only)))
    state, ref = tree_state(root), current_ref(root)
    manifest = _set_aside(run, chunk, before, paths, shrink_only)
    results = {}
    try:
        _restore_all(root, manifest, "back")
        shell = guardrails.select_shell()
        for check in checks:
            # extra: a check that cannot start without the code counts as failing, as one that times out.
            _, failure = guardrails.run_check(dict(check, extra=True), root, shell)
            results[check["id"]] = "fails" if failure else "passes"
    finally:
        _put_back(root, manifest, ref, shrink_only)
    after = tree_state(root)
    changed = sorted(path for path in set(state[1]) | set(after[1])
                     if state[1].get(path) != after[1].get(path) or (path in state[1]) != (path in after[1]))
    if changed:
        raise FactoryError("the checks changed files in the repo while they ran without the code; let git "
                           "ignore them, or write them elsewhere:" + "".join(f"\n  {path}" for path in changed))
    return results


def _paths(output):
    return [path for path in output.split("\0") if path and not path.startswith(guardrails.DROPPED_PREFIXES)]


def _differing(root, before):
    """The paths that differ between the state before and the working tree, with the new files that git does
    not ignore."""
    changed = git(root, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", before, "--").stdout
    new = git(root, "ls-files", "-z", "--others", "--exclude-standard").stdout
    return set(_paths(changed)) | set(_paths(new))


def _baselines(root, shrink_only):
    """The files in the working tree that match shrinkOnlyPaths."""
    if not shrink_only:
        return []
    tracked = [path for path in _paths(git(root, "ls-files", "-z").stdout)
               if os.path.lexists(os.path.join(root, path))]
    new = _paths(git(root, "ls-files", "-z", "--others", "--exclude-standard").stdout)
    return sorted({path for path in tracked + new if any(guardrails.glob_match(g, path) for g in shrink_only)})


# --- the folder set-aside/ -----------------------------------------------------------------

def set_aside_text(manifest, then):
    """The message about files that are set aside; `then` says what to do."""
    return (f"Files are set aside in {FOLDER}, from {manifest['ticket']} chunk {manifest['chunk']}:\n" +
            "".join(f"  {entry['path']}\n" for entry in manifest["files"]) + then)


def _clear(root):
    """Deletes a set-aside/ without a manifest; refuses one with a manifest."""
    folder = os.path.join(root, FOLDER)
    if not os.path.lexists(folder):
        return
    manifest = os.path.join(folder, MANIFEST)
    if os.path.lexists(manifest):
        try:
            text = set_aside_text(read_json(manifest), COPY_ADVICE)
        except (FactoryError, KeyError, TypeError):
            text = f"Files are set aside in {FOLDER}. {COPY_ADVICE}"
        raise FactoryError(text)
    shutil.rmtree(folder)


def _is_file(base, path):
    """A file or a link at `path` under `base`. A folder does not count: the files in it are listed on their own.
    Nor does anything that is reached through a linked folder: the link stands for it."""
    parts = path.split("/")
    if any(os.path.islink(os.path.join(base, *parts[:end])) for end in range(1, len(parts))):
        return False
    full = os.path.join(base, path)
    return os.path.islink(full) or (os.path.lexists(full) and not os.path.isdir(full))


def _digest(root, path):
    """guardrails.file_digest, with a folder taken for no file."""
    return guardrails.file_digest(root, path) if _is_file(root, path) else None


def _copy(source, target):
    """A file, or a link as a link, with its mode."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    if os.path.islink(source):
        # Windows has links to files and links to folders, and only finds out which when the target exists. It may
        # not be there yet, so the kind comes from the link that is copied. Other systems have no such attribute.
        attributes = getattr(os.lstat(source), "st_file_attributes", 0)
        os.symlink(os.readlink(source), target,
                   target_is_directory=bool(attributes & stat.FILE_ATTRIBUTE_DIRECTORY))
    else:
        shutil.copy2(source, target)


def _set_aside(run, chunk, before, paths, shrink_only):
    """Fills aside/ and back/, then writes the manifest. Changes nothing in the checkout."""
    root = run.root
    folder = os.path.join(root, FOLDER)
    aside, back = os.path.join(folder, "aside"), os.path.join(folder, "back")
    os.makedirs(aside)
    os.makedirs(back)
    try:
        for path in paths:
            if _is_file(root, path):
                _copy(os.path.join(root, path), os.path.join(aside, path))
        in_before = set(git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", before).stdout.split("\0"))
        wanted = [path for path in paths if path in in_before]
        if wanted:
            # Leaves the index and the checkout alone.
            git(root, f"--work-tree={back}", "--literal-pathspecs", "restore", f"--source={before}", "--worktree",
                "--pathspec-from-file=-", "--pathspec-file-nul", stdin="\0".join(wanted) + "\0")
        manifest = {"version": 1, "ticket": run.spec["id"], "chunk": chunk, "head": head(root), "files": [
            {"path": path, "aside": _digest(aside, path), "back": _digest(back, path),
             "baseline": any(guardrails.glob_match(glob, path) for glob in shrink_only)} for path in paths]}
        partial = os.path.join(folder, MANIFEST + ".new")
        with open(partial, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(partial, os.path.join(folder, MANIFEST))
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return manifest


def _remove(root, path):
    """Deletes a file and the folders that this leaves empty."""
    full = os.path.join(root, path)
    if os.path.lexists(full):
        os.remove(full)
    parent = os.path.dirname(full)
    while parent != root and os.path.isdir(parent) and not os.path.islink(parent) and not os.listdir(parent):
        os.rmdir(parent)
        parent = os.path.dirname(parent)


def _remove_folder(folder):
    """Deletes a folder that stands where a file goes, when it holds only compiled code and empty folders.
    Anything else in it makes this raise OSError: nobody has a copy of it."""
    for current, _, files in os.walk(folder, topdown=False):
        if os.path.basename(current) == "__pycache__":
            for name in files:
                os.remove(os.path.join(current, name))
        os.rmdir(current)


def _restore(root, source, path):
    """Gives the file in the checkout the content of the one in `source`. A file gets a new modification time,
    so that no stale compiled code is taken for current."""
    origin, target = os.path.join(source, path), os.path.join(root, path)
    if os.path.isdir(target) and not os.path.islink(target):
        _remove_folder(target)
    old = os.lstat(target) if os.path.lexists(target) else None
    if old:
        os.remove(target)
    _copy(origin, target)
    if not os.path.islink(target):
        now = time.time()
        when = now if old is None else max(now, old.st_mtime + MTIME_STEP)
        os.utime(target, (when, when))


def _restore_all(root, manifest, side):
    source = os.path.join(root, FOLDER, side)
    paths = [entry["path"] for entry in manifest["files"]]
    present = {path for path in paths if _is_file(source, path)}
    # Deletions first: a file and a folder can change places, and the one has to go before the other comes.
    for path in paths:
        if path not in present and _is_file(root, path):
            _remove(root, path)
    for path in paths:
        if path in present:
            _restore(root, source, path)


def _put_back(root, manifest, ref, shrink_only):
    """Restores the files as the chunk left them, deletes baselines that a check created, then set-aside/.
    When HEAD moved, puts nothing back and keeps set-aside/."""
    if head(root) != manifest["head"] or current_ref(root) != ref:
        raise FactoryError("HEAD moved during the proof, so nothing was put back. " +
                           set_aside_text(manifest, COPY_ADVICE))
    try:
        _restore_all(root, manifest, "aside")
        listed = {entry["path"] for entry in manifest["files"]}
        for path in _baselines(root, shrink_only):
            if path not in listed:
                _remove(root, path)
        shutil.rmtree(os.path.join(root, FOLDER))
    except OSError as exc:
        raise FactoryError(f"cannot put the files back: {exc}\n" + set_aside_text(manifest, COPY_ADVICE))


# --- what a person sees --------------------------------------------------------------------

NOT_TRIED = "New checks are not tried without the code: testPaths is missing or empty in .factory/guardrails.json"


def removed_lines(root, spec, finished, test_paths):
    """[{"path", "oldPath", "deleted", "count", "lines"}] for the test files that existed before the first chunk and
    lost lines. `oldPath` is None unless the file was renamed, `deleted` a boolean, `count` the number of lines
    that are gone, `lines` their texts, all of them, or [] for a deleted file."""
    if not finished or not test_paths:
        return []
    first = finished[min(finished)]
    start = git(root, "rev-parse", "-q", "--verify", f"{first}^1", check=False).stdout.strip()
    if not start:
        return []
    tip = head(root)
    # One comparison of the two ends: what an earlier chunk added and a later one removed is no loss.
    entries = git(root, "diff", "--name-status", "-z", "-M", "--no-ext-diff", start, tip, "--").stdout.split("\0")
    found, index = [], 0
    while index < len(entries) and entries[index]:
        status = entries[index]
        if status[0] in "RC":
            old, new, index = entries[index + 1], entries[index + 2], index + 3
        else:
            old = new = entries[index + 1]
            index += 2
        if status[0] not in "MTDR" or not any(guardrails.glob_match(glob, old) for glob in test_paths):
            continue
        if status[0] == "D":
            text = git(root, "show", "--no-textconv", f"{start}:{old}").stdout
            count = sum(1 for line in text.splitlines() if line.strip())
            if count:
                found.append({"path": old, "oldPath": None, "deleted": True, "count": count, "lines": []})
            continue
        lines = _removed(root, f"{start}:{old}", f"{tip}:{new}")
        if lines:
            found.append({"path": new, "oldPath": old if status[0] == "R" else None, "deleted": False,
                          "count": len(lines), "lines": lines})
    return found


def _removed(root, old, new):
    """The non-blank lines of the blob `old` that `new` lacks, white space left out."""
    patch = git(root, "diff", "-w", "-U0", "--no-ext-diff", "--no-textconv", "--no-color", old, new).stdout
    lines, hunks = [], False
    for line in patch.splitlines():
        if line.startswith("@@"):
            hunks = True
        elif hunks and line.startswith("-") and line[1:].strip():
            lines.append(line[1:])
    return lines


# --- after a killed build ------------------------------------------------------------------

def _manifest(root):
    """The manifest in set-aside/, or None when there is none."""
    path = os.path.join(root, FOLDER, MANIFEST)
    if not os.path.lexists(path):
        return None
    try:
        manifest = read_json(path)
    except FactoryError as exc:
        manifest = str(exc)
    keys = {"path", "aside", "back", "baseline"}
    if not (isinstance(manifest, dict) and {"ticket", "chunk", "head", "files"} <= set(manifest)
            and isinstance(manifest["files"], list)
            and all(isinstance(entry, dict) and keys <= set(entry) for entry in manifest["files"])):
        raise FactoryError(f"{FOLDER}/{MANIFEST} cannot be read. Files are set aside in {FOLDER}. {COPY_ADVICE}")
    return manifest


def pending(root):
    """The paths that are set aside, without changing anything; [] when there are none."""
    manifest = _manifest(root)
    return [entry["path"] for entry in manifest["files"]] if manifest else []


def notice(root, then=NEXT_BUILD):
    """The message about the files that are set aside, or an empty text when there are none."""
    manifest = _manifest(root)
    return set_aside_text(manifest, then) if manifest else ""


def put_back(root):
    """At the start of a build: restores what a killed build set aside. Returns the restored paths, [] when there
    is nothing. Raises FactoryError, and restores nothing, when that would lose someone's work."""
    try:
        return _put_back_killed(root)
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)
    except OSError as exc:
        raise FactoryError(f"cannot put back the files that a killed build set aside: {exc}\n"
                           f"Files are set aside in {FOLDER}. {COPY_ADVICE}")


def _put_back_killed(root):
    folder = os.path.join(root, FOLDER)
    if not os.path.lexists(folder):
        return []
    manifest = _manifest(root)
    if manifest is None:     # killed before anything in the checkout changed
        shutil.rmtree(folder)
        return []
    text = set_aside_text(manifest, COPY_ADVICE)
    if head(root) != manifest["head"]:
        raise FactoryError(f"HEAD is no longer the commit that a killed build set files aside at, so nothing was "
                           f"put back.\n{text}")
    # A baseline is always put back, whatever is in its place; any other file has to be one of the two copies.
    edited = [entry["path"] for entry in manifest["files"] if not entry["baseline"]
              and _digest(root, entry["path"]) not in (entry["aside"], entry["back"])]
    if edited:
        raise FactoryError("These files were edited since a build was killed, so nothing was put back:" +
                           "".join(f"\n  {path}" for path in edited) + f"\n{text}")
    shrink_only = against_repo.project_config(root)["shrinkOnlyPaths"]
    _restore_all(root, manifest, "aside")
    listed = {entry["path"] for entry in manifest["files"]}
    for path in _baselines(root, shrink_only):
        if path not in listed:
            _remove(root, path)
    shutil.rmtree(folder)
    return [entry["path"] for entry in manifest["files"]]
