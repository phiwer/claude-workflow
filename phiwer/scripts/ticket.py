#!/usr/bin/env python3
"""Say where a ticket stands: python3 ticket.py [--here] <TICKET-ID>

Finds the ticket's doc in every worktree of the repo and on every local or fetched remote branch, takes the
copy that includes the others, and prints its state, its chunks and the next command as `key: value` lines. A
chunk is done when a commit has the line `Workflow: <ID> chunk <n>` or the doc has it ticked.

A copy includes another when it has all its commits of the ticket, or, when neither has all of the other's, when
it once held exactly that doc and has all its finished chunks, as after a squash or a rebase. When the copy that
counts is on a branch that is not checked out, the state is `elsewhere`, `branch state:` is the one there, and
`next:` is the git command that leads to it. `--here` reads no branches.

`hint:` lines name a copy that diverged, and worktrees that cannot be read. When the state cannot be told, it
prints `state: unclear` with the reason. Writes and fetches nothing. Always exit 0. Stdlib only.
"""
import collections
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys

MAX_FILES = 20
UNBORN = re.compile(r"0+")  # what git shows as HEAD of a branch without commits

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-guardrails.py")
_spec = importlib.util.spec_from_file_location("run_guardrails", _path)
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)


class Unclear(Exception):
    """The state cannot be told; the message is the reason."""


# A local or remote branch. `name` is without refs/heads/ or refs/remotes/, `local` also without the remote.
Ref = collections.namedtuple("Ref", "full head name local")
# A worktree that cannot be read: its folder is there with a broken link, or is missing.
Lost = collections.namedtuple("Lost", "root branch missing locked")


class Doc:
    """One copy of the ticket's doc: as it is on disk in one worktree, or in the commits of `refs`, which are
    branches that are not checked out; then `root` is None."""

    def __init__(self, tree, spec_dir, folder, name, text):
        self.root, self.head, self.branch = tree
        self.spec_dir, self.folder, self.text = spec_dir, folder, text
        self.path = f"{folder}/{name}"
        self.archived = folder.startswith(f"{spec_dir}/archive/")
        self.commits, self.versions = {}, set()  # its ticket commits, and the blobs of the doc in them
        self.blob, self.refs, self.twins = None, [], []  # twins: all docs of a branch with two in one folder

    def finished(self):
        """The chunks of its table that are done."""
        try:
            return {chunk for chunk, done in read_chunks(self, self.commits)[0].items() if done}
        except (Unclear, rg.GuardrailError):
            return set()

    def shown(self):
        return (f"{self.branch}:{self.path}" if self.root is None
                else f"{os.path.join(self.root, self.path)} ({self.branch})")


# --- find the doc --------------------------------------------------------------------------

def can_read(root):
    try:
        return rg.git(["rev-parse", "--git-dir"], root, check=False).returncode == 0
    except rg.GuardrailError:  # the folder cannot be entered
        return False


def all_worktrees():
    """([(path, HEAD, branch)] of the worktrees that can be read, in git's order, [Lost] of the others)."""
    found, lost = [], []
    for index, block in enumerate(rg.git_text(["worktree", "list", "--porcelain"], None).split("\n\n")):
        entry = dict(line.partition(" ")[::2] for line in block.splitlines())
        root, head = entry.get("worktree", ""), entry.get("HEAD", "")
        if "bare" in entry:
            continue
        branch = entry.get("branch", "")  # a full ref, so a tag of the same name does not matter
        branch = branch[len("refs/heads/"):] if branch else f"detached at {head[:8]}"
        linked = os.path.exists(os.path.join(root, ".git"))
        if index > 0 and not (linked and can_read(root)):
            lost.append(Lost(root, branch, not os.path.isdir(root), "locked" in entry))
            continue
        if not linked:
            root = rg.git_text(["rev-parse", "--show-toplevel"], root)  # a submodule: git lists its git folder
        found.append((root, head, branch))
    return found, lost


def worktrees():
    """[(path, HEAD, branch)] of the worktrees that can be read, in git's order."""
    return all_worktrees()[0]


def front(text, key):
    """A value from the frontmatter, or ''."""
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    found = re.search(rf"^{key}:(.*)$", head.group(1), re.M) if head else None
    return re.sub(r"(^|\s+)#.*$", "", found.group(1).strip()).strip("\"'") if found else ""


def doc_folders(spec_dir, ticket):
    prefix = ticket.split("-")[0].lower()
    return [f"{spec_dir}/{prefix}", f"{spec_dir}/archive/{prefix}"]


def is_doc_name(name, ticket):
    return name.startswith(ticket.lower() + "-") and name.endswith(".md")


def docs_in(tree, ticket):
    """The docs of the ticket in one worktree: those in the archive only when there is no other."""
    root = tree[0]
    spec_dir = rg.spec_dir(root)
    for folder in doc_folders(spec_dir, ticket):
        full, docs = os.path.join(root, folder), []
        for name in sorted(os.listdir(full)) if os.path.isdir(full) else []:
            path = os.path.join(full, name)
            if is_doc_name(name, ticket) and os.path.isfile(path):
                with open(path, encoding="utf-8-sig", errors="replace") as handle:
                    text = handle.read()
                if front(text, "ticket").upper() == ticket:
                    docs.append(Doc(tree, spec_dir, folder, name, text))
        if docs:
            return docs
    return []


# --- the commits of a copy -----------------------------------------------------------------

def log(root, *args):
    """[(commit, message, files)] of the commits that git log finds, without merge commits."""
    out = rg.git(["-c", "core.quotePath=false", "-c", "log.showRoot=true", "log", "--no-merges",
                  "--no-renames", "--no-show-signature", "--no-color", "--format=%x00%H%x00%B%x00",
                  *args], root).stdout
    fields = out.decode("utf-8", "surrogateescape").split("\0")[1:]
    return list(zip(fields[::3], fields[1::3], fields[2::3]))


def history(root, start, spec_dir, ticket):
    """({commit: [chunk, ...]}, {commit: {blob of the doc, ...}}) of the ticket's commits that `start` (arguments
    of git log) reaches: first those with a `Workflow:` line, in the order of `git log`, then the others that
    change its doc. Two narrow queries, because the names of all files in the whole history take too long in a
    large repo."""
    line_start, commits, blobs = f"Workflow: {ticket} ", {}, {}
    for commit, message, _ in log(root, "--fixed-strings", f"--grep={line_start}", *start, "--"):
        lines = [line for line in message.split("\n") if line.startswith(line_start)]
        if lines:
            found = [re.fullmatch(rf"Workflow: {ticket} chunk ([0-9]+)\s*", line) for line in lines]
            commits[commit] = [int(match.group(1)) for match in found if match]
    folders = doc_folders(spec_dir, ticket)
    # without --full-history, git leaves out a merged branch that did not change the doc in the end
    for commit, _, files in log(root, "--full-history", "--raw", "--no-abbrev", *start, "--",
                                *(f":(top,literal){folder}" for folder in folders)):
        for line in files.split("\n"):
            about, _, path = line.partition("\t")
            folder, _, name = path.strip('"').rpartition("/")  # git puts a name with special characters in quotes
            if folder in folders and is_doc_name(name, ticket):
                commits.setdefault(commit, [])
                blobs.setdefault(commit, set()).add(about.split()[3])
    return commits, blobs


def ticket_commits(doc, ticket):
    """{commit: [chunk, ...]} of the ticket's commits that the copy's HEAD reaches. See history()."""
    return {} if UNBORN.fullmatch(doc.head) else history(doc.root, [doc.head], doc.spec_dir, ticket)[0]


def read_objects(root, names):
    """[(type, content, ID)] of these objects, in one git call; (None, b"", "") for one that is not there."""
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}  # a partial clone would fetch what it lacks
    try:
        result = subprocess.run(["git", "cat-file", "--batch"], cwd=root, env=env, timeout=rg.GIT_TIMEOUT,
                                input="".join(f"{name}\n" for name in names).encode("utf-8", "surrogateescape"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.TimeoutExpired:
        raise Unclear(f"git cat-file timed out after {rg.GIT_TIMEOUT}s")
    if result.returncode != 0:
        raise Unclear(f"git cat-file failed: {result.stderr.decode('utf-8', 'replace')}")
    found, out, at = [], result.stdout, 0
    for _ in names:
        end = out.index(b"\n", at)
        header = re.fullmatch(rb"([0-9a-f]+) ([a-z]+) ([0-9]+)", out[at:end])
        size = int(header.group(3)) if header else -1  # without content, there is no line for it
        found.append((header.group(2).decode(), out[end + 1:end + 1 + size], header.group(1).decode())
                     if header else (None, b"", ""))
        at = end + 1 + size + 1
    return found


def docs_at(root, heads, spec_dir, ticket):
    """{head: [(folder, name, blob, text)]} of the ticket's docs in these commits, each given by its ID or the
    name of a ref: as docs_in() for a worktree."""
    places = [(head, folder) for head in heads for folder in doc_folders(spec_dir, ticket)]
    files = []
    trees = read_objects(root, [f"{head}:{folder}" for head, folder in places])
    for (head, folder), (kind, tree, tree_id) in zip(places, trees):
        width = len(tree_id) // 2  # of a binary object ID; the head may be a name of any length
        for entry in re.finditer(rb"([0-7]+) ([^\0]+)\0(.{%d})" % width, tree if kind == "tree" else b"", re.S):
            name = entry.group(2).decode("utf-8", "surrogateescape")
            if is_doc_name(name, ticket) and entry.group(1).startswith(b"100"):
                files.append((head, folder, name, entry.group(3).hex()))
    blobs = sorted({blob for _, _, _, blob in files})
    texts = {}
    for blob, (kind, content, _) in zip(blobs, read_objects(root, blobs)):
        if kind is None:
            raise Unclear(f"the doc {blob} is not in this clone")
        text = content.decode("utf-8-sig", "replace")
        texts[blob] = text.replace("\r\n", "\n").replace("\r", "\n")
    found = {}
    for head, folder, name, blob in files:
        if front(texts[blob], "ticket").upper() == ticket:
            docs = found.setdefault(head, [])
            if not docs or docs[0][0] == folder:
                docs.append((folder, name, blob, texts[blob]))
    return found


# --- copies on branches --------------------------------------------------------------------

def branches(root, trees):
    """([Ref] of the branches that no readable worktree has checked out, the full ref of the base or None)."""
    remotes = sorted(rg.git_text(["remote"], root).split("\n"), key=len, reverse=True)
    checked_out = {branch for _, _, branch in trees}
    refs, base = [], None
    for line in rg.git_text(["for-each-ref", "--format=%(refname) %(objectname) %(objecttype) %(symref)",
                             "refs/heads", "refs/remotes"], root).splitlines():
        full, head, kind, symref = (line.split(" ") + [""])[:4]
        if symref:
            base = symref if full == "refs/remotes/origin/HEAD" else base
        elif kind == "commit":
            name = re.sub(r"^refs/(heads|remotes)/", "", full)
            remote = next((remote for remote in remotes if remote and name.startswith(f"{remote}/")),
                          name.partition("/")[0])
            refs.append(Ref(full, head, name, name if full.startswith("refs/heads/") else name[len(remote) + 1:]))
    known = {ref.full for ref in refs}
    base = next((full for full in (base, "refs/remotes/origin/main", "refs/heads/main", "refs/heads/master")
                 if full in known), None)
    return [ref for ref in refs if not (is_local(ref) and ref.name in checked_out)], base


def is_local(ref):
    return ref.full.startswith("refs/heads/")


def reached(root, commits):
    """{commit: the ticket commits that it reaches} of every commit in the repo, in one walk."""
    found, nothing = {}, frozenset()
    for line in rg.git_text(["rev-list", "--all", "--parents", "--topo-order", "--reverse"], root).splitlines():
        commit, *parents = line.split()
        sets = {found.get(parent, nothing) for parent in parents}
        every = sets.pop() if len(sets) == 1 else nothing.union(*sets)
        found[commit] = every | {commit} if commit in commits else every
    return found


def branch_docs(root, trees, docs, counts, ticket):
    """The copies on branches, without those whose commits a checked-out copy has: one Doc for all branches
    with the same commits of the ticket and the same doc, the best branch first."""
    spec_dir = rg.spec_dir(root)
    commits, blobs = history(root, ["--topo-order", "--all"], spec_dir, ticket)
    if not commits or (counts and commits.keys() <= {commit for doc in docs for commit in doc.commits}):
        return []
    refs, base = branches(root, trees)
    sets = reached(root, commits)
    known = [doc.commits.keys() for doc in docs]
    refs = [ref for ref in refs if sets.get(ref.head) and not any(sets[ref.head] <= keys for keys in known)]
    main = re.sub(r"^refs/(heads|remotes/[^/]+)/", "", base or "")
    named = re.compile(rf"(?<![a-z0-9]){re.escape(ticket)}(?![0-9])", re.I)
    refs.sort(key=lambda ref: (ref.full not in (base, f"refs/heads/{main}"), not named.search(ref.local),
                               not is_local(ref), ref.name))
    at, found = docs_at(root, list(dict.fromkeys(ref.head for ref in refs)), spec_dir, ticket), {}
    for ref in refs:
        files = at.get(ref.head)
        if not files:
            continue
        key = (sets[ref.head], tuple(blob for _, _, blob, _ in files))
        if key not in found:
            twins = []
            for folder, name, blob, text in files:
                doc = Doc((None, ref.head, ref.name), spec_dir, folder, name, text)
                doc.blob = blob
                doc.commits = {commit: chunks for commit, chunks in commits.items() if commit in key[0]}
                doc.versions = {blob}.union(*(blobs.get(commit, ()) for commit in key[0]))
                twins.append(doc)
            found[key] = twins[0]
            twins[0].twins = twins if len(twins) > 1 else []
        found[key].refs.append(ref)
    return list(found.values())


# --- choose the copy -----------------------------------------------------------------------

def read_history(doc, ticket):
    """Fill in what includes() needs of a checked-out copy."""
    if not UNBORN.fullmatch(doc.head):
        doc.commits, blobs = history(doc.root, [doc.head], doc.spec_dir, ticket)
        files = docs_at(doc.root, [doc.head], doc.spec_dir, ticket).get(doc.head, [])
        # by name: a doc that was moved but not committed is in the other folder
        doc.blob = next((blob for _, name, blob, _ in files if name == os.path.basename(doc.path)), None)
        doc.versions = {doc.blob}.union(*blobs.values()) - {None}


def includes(one, other):
    """Whether the first copy has all that the other has."""
    if one.commits.keys() >= other.commits.keys():
        return True
    if one.commits.keys() <= other.commits.keys():
        return False
    return other.blob in one.versions and one.finished() >= other.finished()


def best(docs):
    """The copies that include all others."""
    return [doc for doc in docs if all(includes(doc, other) for other in docs)]


def top_level():
    """The checkout of the current folder, or None."""
    top = rg.git(["rev-parse", "--show-toplevel"], None, check=False).stdout
    return os.path.realpath(top.decode("utf-8", "surrogateescape").rstrip("\n")) if top else None


def newest(docs):
    """The checked-out copy that counts, or None when they have diverged."""
    found, current = best(docs), top_level()
    return next((doc for doc in found if os.path.realpath(doc.root) == current), found[0] if found else None)


def can_switch(ref, root, trees):
    """Whether `next:` can lead to the branch: not when a worktree has its local branch, and that one has
    commits of its own."""
    return is_local(ref) or all(
        rg.git(["merge-base", "--is-ancestor", head, ref.head], root, check=False).returncode == 0
        for _, head, branch in trees if branch == ref.local)


def elsewhere(docs, others, root, trees):
    """(the copies on branches that are ahead of every checked-out one, the one of them that counts, the Ref to
    go to). The last two are None when no copy counts or none can be reached."""
    ahead = [other for other in others
             if all(includes(other, doc) and not includes(doc, other) for doc in docs)]
    for other in best(ahead):
        ref = next((ref for ref in other.refs if can_switch(ref, root, trees)), None)
        if ref:
            other.branch = ref.name
            return ahead, other, ref
    return ahead, None, None


def without_included(docs):
    """The copies that no other one is ahead of, each once."""
    found = []
    for doc in docs:
        if not any(includes(other, doc) and (other in found or not includes(doc, other))
                   for other in docs if other is not doc):
            found.append(doc)
    return found


def worktrees_enabled(root):
    try:
        with open(os.path.join(root, rg.PROJECT_CONFIG_PATH), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("worktreesEnabled") is True


def resolves(root, name):
    return rg.git(["rev-parse", "--verify", "--quiet", name], root, check=False).returncode == 0


def way_to(ref, ticket, root, trees, lost):
    """The command that leads to the branch."""
    def command(*args, place=None):
        return shlex.join(["git", *(["-C", place] if place else []), *args])

    name = ref.name
    if not is_local(ref) and rg.git(["rev-parse", "--symbolic-full-name", name], root,
                                    check=False).stdout.decode("utf-8", "surrogateescape").strip() != ref.full:
        name = ref.full  # a tag or a local branch has the same name
    holder = next((tree for tree in lost if tree.branch == ref.local), None)
    if holder and not holder.missing:
        return command("worktree", "repair", holder.root)
    if holder and holder.locked:
        return "ask the user"
    tree = next((tree for tree in trees if tree[2] == ref.local), None)
    if tree:
        return command("merge", "--ff-only", name, place=tree[0])
    place = None if top_level() == os.path.realpath(root) else root
    steps = [command("worktree", "remove", holder.root, place=place)] if holder else []
    start, track = [ref.local], []
    if not resolves(root, f"refs/heads/{ref.local}"):
        remotes = [remote for remote in rg.git_text(["remote"], root).split("\n") if remote]
        having = [remote for remote in remotes if resolves(root, f"refs/remotes/{remote}/{ref.local}")]
        if len(having) != 1 or not ref.name.startswith(f"{having[0]}/") or resolves(root, ref.local):
            start, track = [name], ["--track"] if having else []
    if worktrees_enabled(root):
        if os.path.realpath(os.getcwd()) != os.path.realpath(root):
            place = root  # the path of the new worktree is relative to it
        used = {os.path.realpath(tree[0]) for tree in [*trees, *lost] if tree is not holder}
        folder, number = f".claude/worktrees/{ticket.lower()}", 1
        target = folder
        while os.path.realpath(os.path.join(root, target)) in used or os.path.exists(os.path.join(root, target)):
            number += 1
            target = f"{folder}-{number}"
        new = [] if start == [ref.local] else [*track, "-b", ref.local]
        steps.append(command("worktree", "add", *new, target, *start, place=place))
    else:
        new = [] if start == [ref.local] else track or ["-c", ref.local]
        steps.append(command("switch", *new, *start, place=place))
    return " && ".join(steps)


# --- read the state ------------------------------------------------------------------------

def progress_lines(text):
    """The lines under `### Chunk progress` in the Chunks section, without code blocks."""
    below = rg.docs.parts(rg.chunks_section(text) or "", "###")
    return next((body.splitlines() for name, body in below if name == "Chunk progress"), [])


def read_chunks(doc, commits):
    """({chunk of the table: done or not}, the output lines of all chunks)."""
    numbers = {chunk for chunk, _ in rg.parse_implementation_table(doc.text)}
    if not numbers:
        raise Unclear("the Chunks table has no rows")
    ticked, titles, committed = set(), {}, {}
    for line in progress_lines(doc.text):
        match = re.match(r"- \[([ xX])\] Chunk (\d+)\b:?(.*)", line)
        if match:
            titles[int(match.group(2))] = match.group(3).strip()
            if match.group(1) != " ":
                ticked.add(int(match.group(2)))
    for commit, chunks in commits.items():
        for chunk in chunks:
            committed.setdefault(chunk, commit[:8])
    lines = []
    for chunk in sorted(numbers | set(committed)):
        if chunk in committed:
            text = f"done {committed[chunk]}"
        else:
            text = "ticked, no commit line" if chunk in ticked else "open"
        title = titles.get(chunk, "") if chunk in numbers else "(not in the doc)"
        lines.append(f"chunk {chunk}: {text} {title}".rstrip())
    return {chunk: chunk in committed or chunk in ticked for chunk in numbers}, lines


def read_review(text):
    review = "none"
    for line in progress_lines(text):
        match = re.match(r"- Build review: (CLEAN|VIOLATIONS)", line)
        if match:
            review = match.group(1).lower()
    return review


def is_committed(doc):
    """Whether HEAD has the doc as it is on disk."""
    if doc.root is None:
        return True
    if rg.git(["cat-file", "-e", f"HEAD:{doc.path}"], doc.root, check=False).returncode != 0:
        return False
    return not rg.git(["status", "--porcelain", "--", f":(top,literal){doc.path}"], doc.root).stdout


def judge(doc, status, done, review, ticket):
    """(state, next command)."""
    design, build, close = (f"/wf-{phase} {ticket}" for phase in ("design", "build", "close"))
    if status == "draft":
        return "draft", design
    if status == "approved":
        if all(done.values()):
            return "built", close if review == "clean" else build
        return ("building" if any(done.values()) else "approved"), build
    if status == "superseded" or (status == "built" and doc.archived and is_committed(doc)):
        return "closed", "nothing"
    if status == "built":  # also in the archive, when the close stopped before its commit
        return "built", close
    raise Unclear(f"the doc has the status '{status}'" if status else "the doc has no status")


def uncommitted(root):
    if rg.git(["ls-files", "--unmerged"], root).stdout:
        return "unmerged paths"
    files = sorted(rg.changed_files(root))
    more = len(files) - MAX_FILES
    return (", ".join(files[:MAX_FILES]) + (f", and {more} more" if more > 0 else "")) or "none"


def judge_doc(doc, ticket):
    """(state, next command, chunk lines, review) of one copy."""
    status = front(doc.text, "status")
    try:
        done, chunk_lines = read_chunks(doc, doc.commits)
    except (Unclear, rg.GuardrailError):
        if status == "approved":
            raise
        done, chunk_lines = {}, []
    review = read_review(doc.text)
    return (*judge(doc, status, done, review, ticket), chunk_lines, review)


def state_of(doc, ticket):
    try:
        return judge_doc(doc, ticket)[0]
    except (Unclear, rg.GuardrailError):
        return "unclear"


def count_commits(root, start, ticket):
    """How many commits name the ticket in their subject."""
    subjects = rg.git(["log", "--no-show-signature", "--no-color", "--fixed-strings", f"--grep={ticket}",
                       "--format=%s", *start, "--"], root).stdout.decode("utf-8", "replace").split("\n")
    return sum(1 for subject in subjects if re.search(rf"(?<![A-Za-z0-9]){ticket}(?![0-9])", subject))


def describe(ticket, here, copies, hints):
    """The output lines, without the hints. Adds them to `hints`, and to `copies` the docs that an unclear
    state is about, also when it then fails."""
    trees, lost = all_worktrees()
    hints += [f"worktree {tree.root} is missing: deleted, moved or not mounted?" if tree.missing
              else f"cannot read worktree {tree.root}" for tree in lost]
    root = trees[0][0] if trees else os.getcwd()
    double = False
    for tree in trees:
        found = docs_in(tree, ticket)
        copies += found
        double = double or len(found) > 1
    docs = list(copies)
    for doc in docs:
        read_history(doc, ticket)
    counts = None if double or not docs else newest(docs)
    others = [] if here else branch_docs(root, trees, docs, counts, ticket)
    ahead, there, ref = elsewhere(docs, others, root, trees)
    rest = [other for other in without_included(others) if not any(includes(doc, other) for doc in docs)
            and not (there and includes(there, other))]
    if docs or there:
        hints += [f"another copy is on {other.branch}" for other in rest]
    if there:
        if there.twins:
            copies += there.twins
            raise Unclear(f"one folder on the branch {there.branch} has two or more docs of the ticket")
        try:
            state = judge_doc(there, ticket)[0]
        except (Unclear, rg.GuardrailError):
            copies.append(there)
            raise
        before = state_of(counts, ticket) if counts else None
        if not before == state == "closed":
            hints += [f"uncommitted changes in {os.path.join(doc.root, doc.path)}"
                      for doc in docs if not is_committed(doc)]
            return [f"ticket: {ticket}", f"doc: {there.path}", f"branch: {there.branch}", "state: elsewhere",
                    f"branch state: {state}", *([f"here: {before} in {counts.root}"] if counts else []),
                    f"next: {way_to(ref, ticket, root, trees, lost)}"]
    if double:
        raise Unclear("one folder has two or more docs of the ticket")
    if not docs and ahead:
        copies += without_included(ahead)
        raise Unclear("the doc is on several branches, and none has all commits of the ticket" if len(copies) > 1
                      else "the worktree that has the branch of the doc has commits of its own")
    if not docs:
        start = [head for _, head, _ in trees if not UNBORN.fullmatch(head)] if here else ["--branches", "--remotes"]
        count = count_commits(root, start, ticket) if start else 0
        return [f"ticket: {ticket}", "state: none", *([f"commits: {count}"] if count else []),
                f"next: /wf-design {ticket}"]
    if not counts:
        raise Unclear("the copies of the doc have diverged: none has all commits of the ticket")
    doc = counts
    state, following, chunk_lines, review = judge_doc(doc, ticket)
    guarded = rg.git(["cat-file", "-e", f"HEAD:{rg.CONFIG_PATH}"], doc.root, check=False).returncode == 0
    tier = front(doc.text, "tier")
    return [f"ticket: {ticket}", f"doc: {doc.path}", f"worktree: {doc.root}", f"branch: {doc.branch}",
            *([f"tier: {tier}"] if tier else []), f"state: {state}", *chunk_lines, f"review: {review}",
            f"guardrails: {'active' if guarded else 'inactive'}",
            f"uncommitted: {uncommitted(doc.root)}", f"next: {following}"]


def report(args):
    names = [arg for arg in args if arg != "--here"]
    ticket = names[0].upper() if names else ""
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", ticket):
        return ["ticket: none given", "state: none", "next: ask for the ticket ID"]
    copies, hints = [], []
    try:
        lines = describe(ticket, "--here" in args, copies, hints)
    except Exception as exc:  # a skill needs the text, not a traceback
        reason = " ".join(str(exc).split()) or type(exc).__name__
        lines = [f"ticket: {ticket}", "state: unclear", f"reason: {reason}",
                 *(f"copy: {doc.shown()}" for doc in copies), "next: ask the user"]
    return [*lines[:-1], *(f"hint: {hint}" for hint in hints), lines[-1]]


def main(argv):
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # `git status` would write the index otherwise
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    for line in report(argv):
        print(line.replace("\n", "\\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
