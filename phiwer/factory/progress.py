"""Which chunks are finished. A chunk's commit says so in its message, so the answer survives a
rebase and a squash, and the spec itself never changes."""
import posixpath
import re
import shlex

from . import contract
from .common import FactoryError, changed_files, default_branch, git, one_line

LINE = re.compile(r"\s*Factory-Chunk: (\S+) v(\d+) chunk (\d+) sha256:([0-9a-f]{16})\s*")
REVERT = re.compile(r"This reverts commit ([0-9a-f]{7,64})")


# --- writing -------------------------------------------------------------------------------

def progress_line(spec, number):
    return f"Factory-Chunk: {spec['id']} v{spec['version']} chunk {number} sha256:{spec['sha256'][:16]}"


def _subject(spec, number):
    return f"{spec['id']} {next(c['title'] for c in spec['chunks'] if c['number'] == number)}"


def message(spec, number, run_id, workers=(), deviations=(), gaps=()):
    """The message of a chunk commit. `workers` are texts like `opus (claude-opus-5-5)`."""
    notes = [f"- Deviation: {one_line(text)}" for text in deviations] + \
        [f"- Spec gap: {one_line(text)}" for text in gaps]
    lines = [progress_line(spec, number), f"Factory-Run: {run_id}"] + \
        [f"Factory-Worker: {worker}" for worker in workers]
    blocks = [[_subject(spec, number)], list(dict.fromkeys(notes)), lines]
    return "\n\n".join("\n".join(block) for block in blocks if block) + "\n"


def record_command(spec, number):
    """For a person whose chunk commit lost its progress line: records the chunk as done."""
    return shlex.join(["git", "commit", "--allow-empty", "-m", _subject(spec, number),
                       "-m", progress_line(spec, number)])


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


def advice(root, spec, config):
    """How to go on with a new version. Every message that says so takes the text from here, so that
    none leads to a version that `approve` refuses."""
    spec_id = spec["id"]
    refs = _default_refs(root)
    merged = [version for ref in refs for _, version, _, _ in _built(root, spec_id, ref)]
    if merged:
        return f"version {max(merged)} is merged; use a new ticket ID"
    built = _built(root, spec_id, "HEAD")
    if not built:
        return f"write version {spec['version'] + 1}"
    last = max(version for _, version, _, _ in built)
    new = max(last + 1, spec["version"])
    base = _merge_base(root, refs)
    if not base:
        return (f"version {new} has to start without these chunks, and there is no default branch to "
                f"start from. The first chunk commit is {built[0][0][:10]}; start a branch before it")

    changed = sorted(changed_files(root))
    in_head = set(git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", "HEAD").stdout.split("\0"))
    unsafe = [p for p in changed if p in in_head and is_design_output(p, spec_id, config)]
    if unsafe:
        return (f"version {new} needs a branch without these chunks. First commit or restore the "
                f"changes in these files, then run this again to see how:" +
                "".join(f"\n  - {path}" for path in unsafe))
    unfinished = [p for p in changed if not is_design_output(p, spec_id, config)]
    differing = git(root, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=d", base, "HEAD").stdout
    bring = [p for p in differing.split("\0") if p and is_design_output(p, spec_id, config)]
    branch = git(root, "branch", "--show-current").stdout.strip() or built[-1][0]
    target = f"{spec_id.lower()}-v{new}"
    commands = []
    if unfinished:
        if git(root, "diff", "--cached", "--quiet", check=False).returncode:
            commands.append(["git", "reset", "-q"])     # stash cannot name a file deleted with git rm
        commands.append(["git", "stash", "push", "-u", "-m", f"{spec_id} v{last}, unfinished", "--",
                         *map(_pathspec, unfinished)])
    commands.append(["git", "switch", "-c", target, base])
    if bring:
        commands.append(["git", "checkout", branch, "--", *map(_pathspec, bring)])
    return (f"version {new} needs a branch without these chunks. Run:\n\n" +
            " &&\n".join(shlex.join(command) for command in commands) +
            f"\n\nThen {'approve' if spec['version'] == new else 'write'} version {new} there.")


def _pathspec(path):
    return f":(literal){path}" if re.search(r"^:|[*?\[\\]", path) else path
