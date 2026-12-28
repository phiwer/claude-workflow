"""Which chunks are finished. A chunk's commit says so in its message, so the answer survives a
rebase and a squash, and the spec itself never changes."""
import posixpath
import re
import shlex

from . import commands, contract
from .common import FactoryError, changed_files, default_branch, git, head, one_line

LINE = re.compile(r"\s*Factory-Chunk: (\S+) v(\d+) chunk (\d+) sha256:([0-9a-f]{16})\s*")
REVERT = re.compile(r"This reverts commit ([0-9a-f]{7,64})")


# --- writing -------------------------------------------------------------------------------

def progress_line(spec, number):
    return f"Factory-Chunk: {spec['id']} v{spec['version']} chunk {number} sha256:{spec['sha256'][:16]}"


def _subject(spec, number):
    return f"{spec['id']} {next(c['title'] for c in spec['chunks'] if c['number'] == number)}"


PROOF_TEXT = {"fails": "fails without the code", "only tests": "not tried, only tests changed"}


def message(spec, number, run_id, workers=(), deviations=(), gaps=(), proofs=()):
    """The message of a chunk commit. `workers` are texts like `opus (claude-opus-5-5)`, `proofs` the list
    that proof.prove returns."""
    notes = [f"- Deviation: {one_line(text)}" for text in deviations] + \
        [f"- Spec gap: {one_line(text)}" for text in gaps]
    lines = [progress_line(spec, number), f"Factory-Run: {run_id}"] + \
        [f"Factory-Worker: {worker}" for worker in workers] + \
        [f"Factory-Proof: {p['check']}: {PROOF_TEXT[p['result']]}" for p in proofs if p["result"] in PROOF_TEXT]
    blocks = [[_subject(spec, number)], list(dict.fromkeys(notes)), lines]
    return "\n\n".join("\n".join(block) for block in blocks if block) + "\n"


def record_command(spec, number, root=None):
    """For a person whose chunk commit lost its progress line: records the chunk as done. With `root`, the
    checkout to commit in, it has -C when the command was started elsewhere."""
    argv = ["git", "commit", "--allow-empty", "-m", _subject(spec, number), "-m", progress_line(spec, number)]
    return shlex.join(commands.git(root, argv) if root else argv)


# --- reading -------------------------------------------------------------------------------

def _commits(root, rev, text):
    """[(commit, message)] of the commits whose message contains the text, oldest first."""
    out = git(root, "log", "-z", "--reverse", "--topo-order", "--no-show-signature", "--no-color",
              "--encoding=UTF-8", "--format=%H%n%B", "--fixed-strings", f"--grep={text}", rev, "--").stdout
    return [tuple(record.split("\n", 1)) for record in out.split("\0") if record]


def _built(root, spec_id, rev):
    """[(commit, version, chunk, hash)] for every progress line of this ID, oldest first."""
    found = []
    for commit, text in _commits(root, rev, f"Factory-Chunk: {spec_id} v"):
        for line in text.split("\n"):
            match = LINE.fullmatch(line)
            if match and match.group(1) == spec_id:
                found.append((commit, int(match.group(2)), int(match.group(3)), match.group(4)))
    return found


def log(root, rev, *args):
    """The commits on the first-parent line, newest first."""
    out = git(root, "log", "-z", "--first-parent", "--no-show-signature", "--no-color", "--encoding=UTF-8",
              "--format=%H%n%P%n%s%n%B", *args, rev, "--").stdout
    commits = []
    for record in out.split("\0"):
        if record:
            sha, parents, subject, message = record.split("\n", 3)
            commits.append({
                "sha": sha, "merge": len(parents.split()) > 1, "lines": message.split("\n"),
                # A message may hold bytes that are no UTF-8, which cannot be written to a file.
                "subject": subject.encode("utf-8", "replace").decode("utf-8")})
    return commits


def files_of(root, sha):
    """What a commit changes; nothing for a merge."""
    out = git(root, "diff-tree", "--root", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", sha).stdout
    return [path for path in out.split("\0") if path]


def read(root, spec, config):
    """{chunk: commit} for the finished chunks, the first commit that says so. Raises FactoryError
    when the commits do not fit this version of the spec."""
    built = _built(root, spec["id"], "HEAD")
    name = f"{spec['id']} version {spec['version']}"
    for commit, version, number, digest in built:
        if version == spec["version"] and digest != spec["sha256"][:16]:
            raise FactoryError(f"{name}: the spec was changed after chunks were built from it "
                               f"(chunk {number}, commit {commit[:10]}). Restore that text, or keep "
                               f"your text for a new version: {advice(root, spec, config)}")
    for commit, version, number, _ in built:
        if version != spec["version"]:
            raise FactoryError(f"{name}: this branch has chunk {number} of version {version} "
                               f"(commit {commit[:10]}): {advice(root, spec, config)}")
    finished = {}
    for commit, _, number, _ in built:
        finished.setdefault(number, commit)
    unknown = set(finished) - {chunk["number"] for chunk in spec["chunks"]}
    if unknown:
        raise FactoryError(f"{name}: commit {finished[min(unknown)][:10]} says that it finished chunk "
                           f"{min(unknown)}, which the spec does not have")
    for number in range(1, max(finished, default=0)):
        if number not in finished:
            raise FactoryError(f"{name}: chunk {max(finished)} is finished, but no commit says that "
                               f"chunk {number} is")
    reverted = [sha for _, text in _commits(root, "HEAD", "This reverts commit ")
                for sha in REVERT.findall(text)] if built else []
    for commit, _, number, _ in built:
        if any(commit.startswith(sha) for sha in reverted):
            raise FactoryError(f"{name}: chunk {number} was reverted (commit {commit[:10]}): "
                               f"{advice(root, spec, config)}")
    return finished


# --- what belongs to the design, and how to go on with a new version -----------------------

def is_design_output(path, spec_id, config):
    """The specs and approvals of every version of this ID, its assets, its ledger file and its
    build reports."""
    key = spec_id.lower()
    specs, reports = (posixpath.normpath(config[k]) for k in ("specDir", "reportDir"))
    if path == f"{specs}/token-ledger/{spec_id}.csv":
        return True
    folder, name = posixpath.split(path)
    if folder == reports:
        return re.fullmatch(rf"{re.escape(key)}-v\d+-.+\.md", name, re.IGNORECASE) is not None
    home = f"{specs}/{key.split('-')[0]}"
    if path.startswith(f"{home}/{key}-assets/"):
        return True
    match = contract.FILE_NAME.fullmatch(re.sub(r"\.approval\.json$", ".md", name))
    return folder == home and match is not None and match.group(1) == key


def _default_refs(root):
    """The default branch, at origin and here."""
    name = default_branch(root)
    refs = (f"refs/remotes/origin/{name}", f"refs/heads/{name}") if name else ()
    return [ref for ref in refs
            if git(root, "rev-parse", "-q", "--verify", ref, check=False).returncode == 0]


def _merge_base(root, refs):
    """The closest one to HEAD, or an empty text."""
    found = [git(root, "merge-base", "HEAD", ref, check=False).stdout.strip() for ref in refs]
    return min((base for base in found if base), default="", key=lambda base: int(
        git(root, "rev-list", "--count", f"{base}..HEAD").stdout))


def _start(root, built, refs):
    """(where a branch without these chunks starts, or an empty text; why there is no such commit)."""
    first = built[0][0]
    parents = {commit: git(root, "rev-parse", "-q", "--verify", f"{commit}^1", check=False).stdout.strip()
               for commit, _, _, _ in built}
    for commit, parent in parents.items():
        if parent and len(set(git(root, "rev-parse", f"{parent}^{{tree}}",
                                  f"{commit}^{{tree}}").stdout.split())) == 1:
            # Recorded by hand (record_command), so the parent already holds the chunk's code.
            return _merge_base(root, refs), (f"there is no default branch to start from. The first chunk "
                                             f"commit is {first[:10]}; start a branch before it")
    return parents[first], f"the first chunk commit, {first[:10]}, has no parent to start from"


def _find_branch(root, name):
    """(the ref of a branch here, or else at a remote; the folder of the worktree that has it checked
    out). Empty texts when there is none."""
    local = f"refs/heads/{name}"
    out = git(root, "for-each-ref", "--format=%(refname)%00%(worktreepath)", local,
              f"refs/remotes/*/{name}").stdout
    found = dict(line.split("\0", 1) for line in out.splitlines())
    if local in found:
        return local, found[local]
    return next((ref for ref in found if ref.endswith(f"/{name}")), ""), ""


def _files_in(root, rev):
    return set(git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", rev).stdout.split("\0")) - {""}


def _staying_behind(root, spec_id, config, start, built):
    """The commits since the start that a new branch lacks and version n may need, oldest first, each
    as `<short id> <subject>`."""
    chunks = {commit for commit, _, _, _ in built}
    return [f"{c['sha'][:10]} {c['subject']}" for c in reversed(log(root, f"{start}..HEAD"))
            if c["sha"] not in chunks and (c["merge"] or not all(
                is_design_output(path, spec_id, config) for path in files_of(root, c["sha"])))]


def _reset(root):
    """Empties the index, when there is something in it: stash cannot name a file deleted with git rm,
    and the commit of the records must not take anything else along."""
    return [["git", "reset", "-q"]] if git(root, "diff", "--cached", "--quiet", check=False).returncode else []


def _stash(spec_id, version, paths):
    return ["git", "stash", "push", "-u", "-m", f"{spec_id} v{version}, unfinished", "--",
            *map(_pathspec, paths)]


def _run(root, argvs):
    """The commands for the checkout `root`, with -C when the command was started elsewhere."""
    return "Run:\n\n" + " &&\n".join(shlex.join(commands.git(root, argv)) for argv in argvs) + "\n\nThen "


def advice(root, spec, config):
    """How to go on with a new version. Every message that says so takes the text from here, so that
    none leads to a version that `approve` refuses."""
    spec_id = spec["id"]
    refs = _default_refs(root)
    merged = [version for ref in refs for _, version, _, _ in _built(root, spec_id, ref)]
    if merged:
        return f"version {max(merged)} is merged; use a new ticket ID"
    built = _built(root, spec_id, "HEAD")
    changed = sorted(changed_files(root))
    unfinished = [p for p in changed if not is_design_output(p, spec_id, config)]
    if not built:
        new = spec["version"] + 1
        if not unfinished:
            return f"write version {new}"
        return (f"version {new} needs a tree without the unfinished work. " +
                _run(root, _reset(root) + [_stash(spec_id, spec["version"], unfinished)]) +
                f"write version {new} here.")
    last = max(version for _, version, _, _ in built)
    new = max(last + 1, spec["version"])
    needs = f"version {new} needs a branch without these chunks. "
    target = f"{spec_id.lower()}-v{new}"
    branch = git(root, "branch", "--show-current").stdout.strip()
    if branch == target:
        return (f"{needs}It would be named {target}, but this branch, which has the chunks, has that "
                f"name already. Rename this branch first, then run this again to see how")
    other, folder = _find_branch(root, target)
    if folder:
        return f"{needs}The branch {target} exists already and is checked out in {folder}: go on there"
    start, no_start = _start(root, built, refs)
    if not start and not other:
        return f"version {new} has to start without these chunks, and {no_start}"

    in_head = _files_in(root, "HEAD")
    unsafe = [p for p in changed if p in in_head and is_design_output(p, spec_id, config)]
    if unsafe:
        return (f"{needs}First commit or restore the changes in these files, then run this again to see "
                f"how:" + "".join(f"\n  - {path}" for path in unsafe))
    if other:     # never a file over one that is there
        bring = in_head - _files_in(root, other)
    else:
        bring = git(root, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=d", start,
                    "HEAD").stdout.split("\0")
    bring = sorted(p for p in bring if p and is_design_output(p, spec_id, config))
    behind = _staying_behind(root, spec_id, config, start, built) if start else []

    argvs = _reset(root)
    if unfinished:
        argvs.append(_stash(spec_id, last, unfinished))
    argvs.append(["git", "switch", target] if other else ["git", "switch", "-c", target, start])
    if bring:
        argvs.append(["git", "checkout", branch or head(root), "--", *map(_pathspec, bring)])
    if bring or behind and not other:
        argvs.append(["git", "commit", "-q", *([] if bring else ["--allow-empty"]),
                         "-m", f"{spec_id} Bring over the records of version {last}",
                         *(["-m", "\n".join(behind)] if behind else [])])
    then = f"run {commands.factory('status', spec_id)} there." if other else \
        f"{'approve' if spec['version'] == new else 'write'} version {new} there."
    text = needs + (f"The branch {target} exists already. " if other else "") + _run(root, argvs) + then
    if behind:
        text += (f"\nThese commits stay behind, oldest first. Bring over those that version {new} needs with "
                 f"git cherry-pick; a merge is not cherry-picked but made again with git merge:" +
                 "".join(f"\n  {line}" for line in behind))
    return text


def _pathspec(path):
    return f":(literal){path}" if re.search(r"^:|[*?\[\\]", path) else path
