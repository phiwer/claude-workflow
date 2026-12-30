"""A person's approval of one exact text of a spec: the summary, the questions, and the file
`<spec>.approval.json` that the build verifies."""
import os
import sys

from . import against_repo, contract, copies, progress, proof, reuse, viewer
from . import commands as printed     # approval.commands is the list of a spec's checks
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
                           f"run: {printed.factory('approve', spec['id'])}")
    return approval


# --- approving -----------------------------------------------------------------------------

def commands(spec):
    width = max(len(c["name"]) for c in spec["checks"])
    return "This spec runs these commands on your computer, now and during the build:\n" + \
        "\n".join(f"  {c['name']:<{width}}  {c['run']}" for c in spec["checks"])


def _first_sentence(text):
    """Up to the first `.`, `!` or `?` outside backticks that white space or the end follows, with
    ` [...]` when something is left out."""
    text, quoted = " ".join(text.split()), False
    for index, char in enumerate(text):
        if char == "`":
            quoted = not quoted
        elif char in ".!?" and not quoted and (index + 1 == len(text) or text[index + 1].isspace()):
            rest = text[index + 1:].strip()
            return text[:index + 1] + (" [...]" if rest else "")
    return text


def manual(spec):
    """The lines `  <id>  <first sentence>` of the manual criteria."""
    found = [c for c in spec["criteria"] if c["kind"] == "manual"]
    width = max((len(c["id"]) for c in found), default=0)
    return [f"  {c['id']:<{width}}  {_first_sentence(c['text'])}" for c in found]


def _plural(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")


def _files(spec):
    """The sentence about what the build may change, without the chunks under it."""
    ops, globs = {}, []
    for chunk in spec["chunks"]:
        for f in chunk["files"]:
            path = f["path"]
            if not against_repo.guardrails._is_literal(path):
                if path not in globs:
                    globs.append(path)
            elif f["op"] == "delete" or ops.get(path) != "delete" and \
                    (f["op"] == "create" or path not in ops):
                ops[path] = f["op"]
    matches = f"whatever matches {', '.join(globs)}" if globs else ""
    if ops or not globs:
        counts = ", ".join(f"{op} {list(ops.values()).count(op)}" for op in ("create", "change", "delete"))
        text = f"{_plural(len(ops), 'file')} ({counts})" + (f" and {matches}" if matches else "")
    else:
        text = matches
    return f"The build may change {text}, in {_plural(len(spec['chunks']), 'chunk')}:"


def _protected(root, spec):
    guardrails = against_repo.guardrails
    globs = against_repo.project_config(root)["protectedPaths"]
    return sorted({f["path"] for chunk in spec["chunks"] for f in chunk["files"]
                   if guardrails._is_literal(f["path"])
                   and any(guardrails.glob_match(glob, f["path"]) for glob in globs)})


def _for_the_builder(spec):
    """The files under .claude/ that the factory writes, and under them the frontmatter that the spec states."""
    paths = copies.by_factory(spec["chunks"])
    if not paths:
        return []
    lines = [f"The factory writes these for the builder: {', '.join(paths)}"]
    for path in paths:
        given = {}
        for chunk in spec["chunks"]:
            for f in chunk["files"]:
                if f["path"] == path:
                    given.update(copies.stated(f["text"]))
        if given:
            lines.append(f"  {path} gets the frontmatter " + ", ".join(f"`{line}`" for line in given.values()))
    return lines


def summary(root, spec, config, checks, state=""):
    """What everyone needs before approving. `checks`: the lines of against_repo.verdict, or the one
    line that says why the checks did not run; `state`: the approval's state, for check."""
    head_part = [f"{spec['id']} version {spec['version']}: {spec['title']}", spec["doc"]]
    if state:
        head_part.append(f"Valid, and fits the repo. {state}")
    checks = list(checks)
    if any(c["kind"] == "new" for c in spec["criteria"]) and not against_repo.project_config(root)["testPaths"]:
        checks.append(proof.NOT_TRIED)
    files = [_files(spec)] + [f"  {chunk['number']}. {chunk['title']}" for chunk in spec["chunks"]]
    files.append(f"Protected files among them: {', '.join(_protected(root, spec)) or 'none'}")
    files += _for_the_builder(spec)
    lines = manual(spec)
    person = ["For you to check after the build:"] + lines if lines else \
        ["Nothing for you to check after the build."]
    return "\n\n".join("\n".join(part) for part in (head_part, checks, files, person) if part)


def details(root, spec, config, results):
    """The rest of what a person approves. `results` come from against_repo.baseline, or are None
    when the checks did not run."""
    parts = []
    files = ["Files:"]
    for chunk in spec["chunks"]:
        files.append(f"  Chunk {chunk['number']}: {chunk['title']}   "
                     f"({', '.join(chunk['covers']) or 'covers no criterion'})")
        files += [f"    {f['op']} {f['path']}" for f in chunk["files"]]
    parts.append(files)

    if spec["criteria"]:
        own = {c["name"]: c["run"] for c in spec["checks"]}
        new = {c["check"] for c in spec["criteria"] if c["kind"] == "new"}
        rows = [(c["id"], c["kind"], c["check"],
                 against_repo.result_text(results[c["check"]], c["check"] in new)
                 if results is not None and c["check"] in results else "", own.get(c["check"], ""))
                if c["check"] else (c["id"], c["kind"], None, "", "") for c in spec["criteria"]]
        ids = max(len(row[0]) for row in rows)
        names = max(len(row[2] or "") for row in rows)
        texts = max((len(row[3]) for row in rows if row[2]), default=0)
        criteria = ["Criteria:"]
        for key, kind, check, text, command in rows:
            if check is None:
                middle = "for a person"
            else:
                middle = f"{check:<{names}}  " + (f"{text:<{texts}}   " if texts else "") + command
            criteria.append(f"  {key:<{ids}}  {kind:<9}  {middle}".rstrip())
        parts.append(criteria)

    found = [c for c in spec["criteria"] if c["kind"] == "manual"]
    width = max((len(c["id"]) for c in found), default=0)
    parts.append(["Manual criteria in full:"] + [f"  {c['id']:<{width}}  {c['text']}" for c in found]
                 if found else [])

    impact = []
    for groups in against_repo.impact_files(root, spec, config):
        entry = groups["entry"]
        where = f" in `{entry['in']}`" if entry["in"] else ""
        mentioned = groups["kept"] + groups["inChunks"] + groups["outside"]
        impact.append(f"  {entry['kind'].capitalize()} `{entry['name']}`{where}: "
                      f"{_plural(len(mentioned), 'file')}, "
                      f"{len(groups['inChunks'])} in chunks, {len(groups['kept'])} kept")
    parts.append(["Names under Impact:"] + impact if impact else [])
    parts.append(["Not read by the factory:"] + [f"  ## {name}" for name in spec["notRead"]]
                 if spec["notRead"] else [])
    return "\n\n".join("\n".join(part) for part in parts if part)


def _ask(question, more=False, offer_open=False):
    """`yes`, `no`, with `more` also `details` when the answer is d, and with `offer_open` also `open`
    when it is o."""
    print(f"{question} [y/N{', d for details' if more else ''}{', o to open it' if offer_open else ''}] ",
          end="", flush=True)
    answer = sys.stdin.readline().strip().lower()
    if answer in ("y", "yes"):
        return "yes"
    if more and answer == "d":
        return "details"
    return "open" if offer_open and answer == "o" else "no"


def _open(root, doc):
    """Prints the spec's absolute path, opens it, and prints how; or why it could not be opened."""
    path = os.path.normpath(os.path.join(root, doc))
    print(path, flush=True)
    try:
        text = viewer.show(path, root)
    except FactoryError as exc:
        text = f"Could not open it: {exc}"
    print(text + "\n", flush=True)


def _commit(root, config, spec):
    """Commits the ticket's uncommitted design output, the approval among it, if there is any."""
    paths = [path for path in sorted(changed_files(root))
             if progress.is_design_output(path, spec["id"], config)]
    if not paths:
        return
    sha = commit_paths(root, paths, f"{spec['id']} Approve version {spec['version']}: {spec['title']}\n")
    print(f"Committed {len(paths)} file{'' if len(paths) == 1 else 's'} as {sha[:10]} in {root}")


def approve(root, config, target, yes=False, more=False):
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
        if not yes and _ask("Run them now?") != "yes":
            print("Nothing was run, and the spec is not approved.")
            return 1
    print("Running the checks:", flush=True)
    listed = reuse.files(root, spec["id"], config)     # before the checks, which may change files
    results, problems = against_repo.baseline(root, spec)
    stop_on(doc, problems, against_repo.what_to_do(spec, results))
    print("\n" + summary(root, spec, config, against_repo.verdict(spec, results)) + "\n")
    if more:
        print(details(root, spec, config, results) + "\n")
    while not yes:
        answer = _ask("Approve this spec? Nothing can change it afterwards.", more=not more, offer_open=True)
        if answer == "yes":
            break
        if answer == "no":
            print("The spec is not approved.")
            return 1
        if answer == "open":
            _open(root, doc)
            continue
        more = True     # the checks have run already: d shows what they found, and asks again
        print("\n" + details(root, spec, config, results) + "\n")

    if contract.spec_hash(_read_bytes(root, doc)) != spec["sha256"]:
        raise FactoryError(f"{doc} changed meanwhile; nothing is approved. Run approve again")
    reuse.save(root, against_repo.all_checks(root, spec), listed, results)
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
