#!/usr/bin/env python3
"""Say where a ticket stands: python3 ticket.py <TICKET-ID>

Finds the ticket's doc in every worktree of the repo, takes the copy with the newest commits of the
ticket, and prints its state, its chunks and the next command as `key: value` lines. A chunk is done when
a commit has the line `Workflow: <ID> chunk <n>` or the doc has it ticked. When the state cannot be told,
it prints `state: unclear` with the reason. Writes nothing. Always exit 0. Stdlib only.
"""
import importlib.util
import os
import re
import sys

MAX_FILES = 20
UNBORN = re.compile(r"0+")  # what git shows as HEAD of a branch without commits

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-guardrails.py")
_spec = importlib.util.spec_from_file_location("run_guardrails", _path)
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)


class Unclear(Exception):
    """The state cannot be told; the message is the reason."""


class Doc:
    """One copy of the ticket's doc, as it is on disk in one worktree."""

    def __init__(self, tree, spec_dir, folder, name, text):
        self.root, self.head, self.branch = tree
        self.spec_dir, self.folder, self.text = spec_dir, folder, text
        self.path = f"{folder}/{name}"
        self.archived = folder.startswith(f"{spec_dir}/archive/")


# --- find the doc --------------------------------------------------------------------------

def worktrees():
    """[(path, HEAD, branch)] of the worktrees that are on disk, in git's order."""
    found = []
    for index, block in enumerate(rg.git_text(["worktree", "list", "--porcelain"], None).split("\n\n")):
        entry = dict(line.partition(" ")[::2] for line in block.splitlines())
        root, head = entry.get("worktree", ""), entry.get("HEAD", "")
        if "bare" in entry:
            continue
        if not os.path.exists(os.path.join(root, ".git")):
            if index > 0:
                continue  # its folder was deleted
            root = rg.git_text(["rev-parse", "--show-toplevel"], root)  # a submodule: git lists its git folder
        branch = entry.get("branch", "")  # a full ref, so a tag of the same name does not matter
        found.append((root, head, branch[len("refs/heads/"):] if branch else f"detached at {head[:8]}"))
    return found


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
    spec_dir = rg.free_paths(root)[0]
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


# --- choose the copy -----------------------------------------------------------------------

def log(doc, *args):
    """[(commit, message, names)] of the commits that the copy's HEAD reaches, without merge commits."""
    out = rg.git(["-c", "core.quotePath=false", "-c", "log.showRoot=true", "log", "--no-merges",
                  "--no-renames", "--no-show-signature", "--no-color", "--format=%x00%H%x00%B%x00",
                  *args], doc.root).stdout
    fields = out.decode("utf-8", "surrogateescape").split("\0")[1:]
    return list(zip(fields[::3], fields[1::3], fields[2::3]))


def ticket_commits(doc, ticket):
    """{commit: [chunk, ...]} of the ticket's commits that the copy's HEAD reaches: first those with a
    `Workflow:` line, in the order of `git log`, then the others that change its doc. Two narrow queries,
    because the names of all files in the whole history take too long in a large repo."""
    if UNBORN.fullmatch(doc.head):
        return {}
    start, commits = f"Workflow: {ticket} ", {}
    for commit, message, _ in log(doc, "--fixed-strings", f"--grep={start}", doc.head, "--"):
        lines = [line for line in message.split("\n") if line.startswith(start)]
        if lines:
            found = [re.fullmatch(rf"Workflow: {ticket} chunk ([0-9]+)\s*", line) for line in lines]
            commits[commit] = [int(match.group(1)) for match in found if match]
    folders = doc_folders(doc.spec_dir, ticket)
    # without --full-history, git leaves out a merged branch that did not change the doc in the end
    for commit, _, names in log(doc, "--full-history", "--name-only", doc.head, "--",
                                *(f":(top,literal){folder}" for folder in folders)):
        # git puts a name with special characters in quotes
        paths = [name.strip('"').rpartition("/") for name in names.split("\n")]
        if any(folder in folders and is_doc_name(name, ticket) for folder, _, name in paths):
            commits.setdefault(commit, [])
    return commits


def newest(docs, ticket):
    """(doc, its ticket commits) of the copy that counts."""
    copies = [(doc, ticket_commits(doc, ticket)) for doc in docs]
    every = {commit for _, commits in copies for commit in commits}
    best = [copy for copy in copies if len(copy[1]) == len(every)]
    if not best:
        raise Unclear("the copies of the doc have diverged: none has all commits of the ticket")
    top = rg.git(["rev-parse", "--show-toplevel"], None, check=False).stdout
    current = os.path.realpath(top.decode("utf-8", "surrogateescape").rstrip("\n")) if top else None
    return next((copy for copy in best if os.path.realpath(copy[0].root) == current), best[0])


# --- read the state ------------------------------------------------------------------------

def progress_lines(text):
    """The lines under `### Chunk progress` in the Chunks section."""
    section = re.search(r"^## Chunks[ \t]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    found = re.search(r"^### Chunk progress[ \t]*\n(.*?)(?=^#{1,3} |\Z)", section.group(1),
                      re.S | re.M) if section else None
    return found.group(1).splitlines() if found else []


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


def describe(ticket, docs):
    """The output lines. Adds each doc it finds to `docs`, also when it then fails."""
    double = False
    for tree in worktrees():
        found = docs_in(tree, ticket)
        docs += found
        double = double or len(found) > 1
    if double:
        raise Unclear("one folder has two or more docs of the ticket")
    if not docs:
        return [f"ticket: {ticket}", "state: none", f"next: /wf-design {ticket}"]
    doc, commits = newest(docs, ticket)
    status = front(doc.text, "status")
    try:
        done, chunk_lines = read_chunks(doc, commits)
    except (Unclear, rg.GuardrailError):
        if status == "approved":
            raise
        done, chunk_lines = {}, []
    review = read_review(doc.text)
    state, following = judge(doc, status, done, review, ticket)
    guarded = rg.git(["cat-file", "-e", f"HEAD:{rg.CONFIG_PATH}"], doc.root, check=False).returncode == 0
    tier = front(doc.text, "tier")
    return [f"ticket: {ticket}", f"doc: {doc.path}", f"worktree: {doc.root}", f"branch: {doc.branch}",
            *([f"tier: {tier}"] if tier else []), f"state: {state}", *chunk_lines, f"review: {review}",
            f"guardrails: {'active' if guarded else 'inactive'}",
            f"uncommitted: {uncommitted(doc.root)}", f"next: {following}"]


def report(args):
    ticket = args[0].upper() if args else ""
    if not re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", ticket):
        return ["ticket: none given", "state: none", "next: ask for the ticket ID"]
    docs = []
    try:
        return describe(ticket, docs)
    except Exception as exc:  # a skill needs the text, not a traceback
        reason = " ".join(str(exc).split()) or type(exc).__name__
        return [f"ticket: {ticket}", "state: unclear", f"reason: {reason}",
                *(f"copy: {os.path.join(doc.root, doc.path)} ({doc.branch})" for doc in docs),
                "next: ask the user"]


def main(argv):
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # `git status` would write the index otherwise
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    for line in report(argv):
        print(line.replace("\n", "\\n"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
