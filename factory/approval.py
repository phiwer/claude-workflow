"""A person's approval of one exact text of a spec: the summary, the questions, and the file
`<spec>.approval.json` that the build verifies."""
import os
import sys

from . import against_repo, contract, progress
from .common import (FactoryError, changed_files, commit_paths, git, head, read_json, utc_now, validate,
                     write_json)

SCHEMA = "approval.schema.json"


# --- the spec ------------------------------------------------------------------------------

def find(root, config, target):
    """The spec's repo-relative path. Refuses a path to a version that has a successor."""
    doc = contract.find(root, config["specDir"], target)
    match = contract.FILE_NAME.fullmatch(os.path.basename(doc))
    if match:
        versions = contract.versions(root, config["specDir"], match.group(1))
        if int(match.group(3)) < max(versions):
            raise FactoryError(f"{doc} is replaced by version {max(versions)}: {versions[max(versions)]}")
    return doc


def _read_bytes(root, doc):
    try:
        with open(os.path.join(root, doc), "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise FactoryError(f"cannot read {doc}: {exc}")


def load(root, doc):
    """The spec's data, with its path and hash. Raises FactoryError with every problem in it."""
    content = _read_bytes(root, doc)
    data, problems = contract.parse(content, doc)
    if problems:
        raise FactoryError(f"{len(problems)} problem(s) in the spec:\n"
                           + contract.format_problems(doc, problems))
    data.update(doc=doc, sha256=contract.spec_hash(content))
    validate(data, "spec.schema.json", doc)
    return data


def stop_on(doc, problems, advice=()):
    """`advice`: the lines of against_repo.what_to_do, put under a heading after the problems."""
    if problems:
        raise FactoryError(f"{doc} does not fit the repo:\n" + "\n".join(f"  - {p}" for p in problems) +
                           ("\nWhat to do:\n" + "\n".join(advice) if advice else ""))


# --- the approval file ---------------------------------------------------------------------

def _compare(root, doc, digest):
    """The approval of this text, or None when there is none. Raises when it is for another text."""
    path = contract.approval_path(doc)
    if not os.path.lexists(os.path.join(root, path)):
        return None
    approval = read_json(os.path.join(root, path))
    validate(approval, SCHEMA, path)
    found = approval["spec"]
    match = contract.FILE_NAME.fullmatch(os.path.basename(doc))
    if not match or (found["id"], found["version"], found["file"]) != \
            (match.group(1).upper(), int(match.group(3)), os.path.basename(doc)):
        raise FactoryError(f"{path} is for {found['id']} version {found['version']} in {found['file']}, "
                           f"not for {os.path.basename(doc)}")
    if found["sha256"] != digest:
        raise FactoryError(f"version {found['version']} was approved with another text. Restore it, or "
                           f"save your text as version {found['version'] + 1}.")
    return approval


def verify(root, spec):
    """The approval of exactly this spec; raises FactoryError without one."""
    approval = _compare(root, spec["doc"], spec["sha256"])
    if approval is None:
        raise FactoryError(f"{spec['id']} version {spec['version']} is not approved; "
                           f"run: factory approve {spec['id']}")
    return approval


# --- approving -----------------------------------------------------------------------------

def commands(spec):
    width = max(len(c["name"]) for c in spec["checks"])
    return "This spec runs these commands on your computer, now and during the build:\n" + \
        "\n".join(f"  {c['name']:<{width}}  {c['run']}" for c in spec["checks"])


def _count(paths):
    return f"{len(paths)} file" + ("" if len(paths) == 1 else "s")


def summary(root, spec, config, results):
    """What a person approves. `results` come from against_repo.baseline."""
    lines = [f"{spec['id']} version {spec['version']}: {spec['title']}", spec["doc"], ""]
    for chunk in spec["chunks"]:
        lines.append(f"Chunk {chunk['number']}: {chunk['title']}   "
                     f"({', '.join(chunk['covers']) or 'covers no criterion'})")
        lines += [f"  {f['op']} {f['path']}" for f in chunk["files"]] + [""]

    own = {c["name"]: c["run"] for c in spec["checks"]}
    says = {"pass": "passes now", "fail": "fails now, as it should",
            "not started": "cannot start now, counts as failing"}
    rows = [(c["id"], c["kind"], c["check"], says[results[c["check"]]], own.get(c["check"], ""))
            if c["check"] else (c["id"], c["kind"], None, "for you to look at after the build", "")
            for c in spec["criteria"]]
    ids = max(len(row[0]) for row in rows)
    names = max(len(row[2] or "") for row in rows)
    texts = max(len(row[3]) for row in rows if row[2]) if names else 0
    for key, kind, check, text, command in rows:
        middle = f"{check:<{names}}  {text:<{texts}}" if check else text
        lines.append(f"{key:<{ids}}  {kind:<9}  {middle}   {command}".rstrip())

    for groups in against_repo.impact_files(root, spec, config):
        entry = groups["entry"]
        where = f" in `{entry['in']}`" if entry["in"] else ""
        found = groups["kept"] + groups["inChunks"] + groups["outside"]
        lines.append(f"{entry['kind'].capitalize()} `{entry['name']}`{where}: {_count(found)}, "
                     f"{len(groups['inChunks'])} in chunks, {len(groups['kept'])} kept")
    guardrails = against_repo.guardrails
    globs = against_repo.project_config(root)["protectedPaths"]
    protected = {f["path"] for chunk in spec["chunks"] for f in chunk["files"]
                 if guardrails._is_literal(f["path"])
                 and any(guardrails.glob_match(glob, f["path"]) for glob in globs)}
    lines.append(f"Allows changes to protected files: {', '.join(sorted(protected)) or 'none'}")
    if spec["notRead"]:
        lines.append("Not read by the factory: " + ", ".join(f"## {name}" for name in spec["notRead"]))
    return "\n".join(lines)


def _yes(question):
    print(f"{question} [y/N] ", end="", flush=True)
    return sys.stdin.readline().strip().lower() in ("y", "yes")


def _commit(root, config, spec):
    """Commits the ticket's uncommitted design output, the approval among it, if there is any."""
    paths = [path for path in sorted(changed_files(root))
             if progress.is_design_output(path, spec["id"], config)]
    if not paths:
        return
    sha = commit_paths(root, paths, f"{spec['id']} Approve version {spec['version']}: {spec['title']}\n")
    print(f"Committed {len(paths)} file{'' if len(paths) == 1 else 's'} as {sha[:10]} in {root}")


def approve(root, config, target, yes=False):
    """Returns the exit code: 0 approved, 1 a person said no. Problems raise FactoryError."""
    if git(root, "var", "GIT_COMMITTER_IDENT", check=False).returncode != 0:
        raise FactoryError("approve commits the approval, but git cannot commit here: user.name and "
                           "user.email are missing. Set them with: git config --global user.name "
                           '"<your name>" and git config --global user.email "<your email>"')
    doc = find(root, config, target)
    # Before reading the spec: an edit of an approved text may well have broken it.
    if _compare(root, doc, contract.spec_hash(_read_bytes(root, doc))):
        print(f"{doc} is already approved and unchanged")
        _commit(root, config, load(root, doc))
        return 0
    spec = load(root, doc)
    if progress.read(root, spec, config):
        raise FactoryError(f"chunks were already built from {doc}, so its checks can no longer show "
                           f"the state before the build. Restore {contract.approval_path(doc)}")
    stop_on(doc, against_repo.compare(root, spec, config, {}))
    name = git(root, "config", "user.name", check=False).stdout.strip()
    if not name:
        raise FactoryError('the approval records who approved, but git knows no name; set it with: '
                           'git config --global user.name "<your name>"')
    if not yes and not sys.stdin.isatty():
        raise FactoryError("approve asks questions; run it in a terminal, or add --yes")

    if spec["checks"]:
        print(commands(spec))
        if not yes and not _yes("Run them now?"):
            print("Nothing was run, and the spec is not approved.")
            return 1
    print("Running the checks:", flush=True)
    results, problems = against_repo.baseline(root, spec)
    stop_on(doc, problems, against_repo.what_to_do(spec, results))
    print("\n" + "\n".join(against_repo.verdict(spec, results)))
    print("\n" + summary(root, spec, config, results) + "\n")
    if not yes and not _yes("Approve this spec? Nothing can change it afterwards."):
        print("The spec is not approved.")
        return 1

    if contract.spec_hash(_read_bytes(root, doc)) != spec["sha256"]:
        raise FactoryError(f"{doc} changed meanwhile; nothing is approved. Run approve again")
    approval = {
        "version": 1,
        "spec": {"id": spec["id"], "version": spec["version"], "file": os.path.basename(doc),
                 "sha256": spec["sha256"]},
        "approvedBy": name, "approvedAt": utc_now(), "confirmedBy": "--yes" if yes else "prompt",
        "commit": head(root),
        "baseline": {check: "pass" if result == "pass" else "fail" for check, result in results.items()}}
    path = contract.approval_path(doc)
    validate(approval, SCHEMA, path)
    write_json(os.path.join(root, path), approval)
    print(f"Approved: {path}")
    _commit(root, config, spec)
    return 0
