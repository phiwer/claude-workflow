#!/usr/bin/env python3
"""Report the facts of a close: python3 close-check.py [--here] <TICKET-ID> [--cleanup [--pr-open]]

Prints the lines of ticket.py and, when the ticket is `built`, the facts that /wf-close judges; when it is
`closed`, whether the base has this archived spec (`spec in base:`). A fact that fails says
`not checked: <reason>`. The report writes nothing, does not use the network and exits 0.

--cleanup is for a `closed` ticket, or one without a spec that has commits: it deletes the ticket's temp files in
every worktree and says which worktrees can go. It exits 1 in any other state, and when a file could not be
deleted. It does not follow links, and removes no worktree. A worktree is merged when the base has its commits, or
when merging it into the base, or into an earlier commit there, would change nothing, as after a squash or a rebase.

--here goes to ticket.py, which then reads no branches. An option that is not known is refused with exit code 2.
Stdlib only.
"""
import contextlib
import csv
import importlib.util
import os
import re
import shutil
import sys

MAX_TEXT = 60
MAX_MERGE_TESTS = 50  # commits of the base that a branch is merged into, besides its tip
RULE_FILES = ["CLAUDE.md", "AGENTS.md", ".claude/rules/*.md"]
OPTIONS = ("--cleanup", "--pr-open", "--here")
USAGE = "usage: close-check.py <TICKET-ID> [--cleanup [--pr-open]]"


def load(filename):
    """A script of this folder as a module."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(filename[:-len(".py")].replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tk = load("ticket.py")
rg = tk.rg


class NotChecked(Exception):
    """A fact cannot be told; the message is the reason."""


def reason(exc):
    return " ".join(str(exc).split()) or type(exc).__name__


def fact(keys, compute):
    """The lines that `compute` returns, or one `not checked` line for each key."""
    try:
        return compute()
    except Exception as exc:  # the other facts must still be printed
        return [f"{key}: not checked: {reason(exc)}" for key in keys]


def shown(names):
    """A file list, cut as in ticket.py."""
    more = len(names) - tk.MAX_FILES
    return (", ".join(names[:tk.MAX_FILES]) + (f", and {more} more" if more > 0 else "")) or "none"


@contextlib.contextmanager
def working_in(folder):
    """Work in a folder, for the scripts that read the current one."""
    before = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(before)


# --- git -----------------------------------------------------------------------------------

def base_ref(root):
    """The full ref of the default branch."""
    found = rg.git(["symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"], root, check=False).stdout
    head = found.decode("utf-8", "surrogateescape").strip()
    for ref in (head, "refs/remotes/origin/main", "refs/heads/main", "refs/heads/master"):
        if ref and rg.git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], root,
                          check=False).returncode == 0:
            return ref
    raise NotChecked("no origin/HEAD, origin/main, main or master")


def short_ref(ref):
    return re.sub(r"^refs/(remotes|heads)/", "", ref)


def is_ancestor(root, commit, ref):
    result = rg.git(["merge-base", "--is-ancestor", commit, ref], root, check=False)
    if result.returncode not in (0, 1):
        raise NotChecked(f"git merge-base: {result.stderr.decode('utf-8', 'replace')}")
    return result.returncode == 0


def adds_nothing(root, commit, head):
    """Whether merging `head` into the commit would change nothing. Git before 2.38 cannot tell: no."""
    result = rg.git(["merge-tree", "--write-tree", commit, head], root, check=False)
    tree = rg.git_text(["rev-parse", "--verify", f"{commit}^{{tree}}"], root)
    return result.returncode == 0 and result.stdout.decode("utf-8", "replace").strip() == tree


def squash_candidates(root, head, base):
    """The commits of the base that may have brought in a branch as other commits: those since the fork that
    change a file of the newest commit of the branch, oldest first."""
    newest = rg.git_text(["rev-list", "--topo-order", "--no-merges", "--full-history", "--max-count=1",
                          f"{base}..{head}", "--", ":/"], root)  # with a path, git leaves out empty commits
    if not newest:
        return []
    files = nul_fields(root, ["diff-tree", "--root", "--no-commit-id", "-r", "--name-only", "--no-renames",
                              "--no-relative", "-z", newest, "--"])
    fork = rg.git_text(["merge-base", base, head], root)
    return rg.git_text(["rev-list", "--first-parent", "--reverse", f"{fork}..{base}", "--",
                        *(f":(top,literal){name}" for name in files)], root).split()[:MAX_MERGE_TESTS]


def is_merged(root, head, base):
    """Whether the base has the work of `head`: its commits, or the same changes in others, as after a squash or
    a rebase. What cannot be judged is not merged."""
    try:
        return (is_ancestor(root, head, base) or adds_nothing(root, base, head)
                or any(adds_nothing(root, commit, head) for commit in squash_candidates(root, head, base)))
    except (NotChecked, rg.GuardrailError):
        return False


def nul_fields(root, args):
    out = rg.git(args, root).stdout.decode("utf-8", "surrogateescape")
    return [field for field in out.split("\0") if field]


def changed_between(root, start, end):
    return nul_fields(root, ["diff", "--name-only", "--no-renames", "--no-relative", "-z", start, end, "--"])


def first_parent_line(root, *revisions):
    return rg.git_text(["rev-list", "--first-parent", *revisions, "--"], root).split()


def own_work(root, start):
    """(files, merges) of the first-parent commits after `start`: the files that they changed, and for each
    merge of the base, whose files are not the ticket's, (commit, the files that both sides changed)."""
    files, merges, base = set(), [], None
    for commit in first_parent_line(root, f"{start}..HEAD"):
        parents = rg.git_text(["rev-parse", f"{commit}^@"], root).split()
        names = set(changed_between(root, parents[0], commit))
        if len(parents) > 1:
            base = base or base_ref(root)
        if len(parents) > 1 and all(is_ancestor(root, parent, base) for parent in parents[1:]):
            both = names.intersection(*(changed_between(root, parent, commit) for parent in parents[1:]))
            for parent in parents[1:]:  # a conflict that was resolved to one side is equal to that parent
                fork = rg.git_text(["merge-base", parents[0], parent], root)
                both |= set(changed_between(root, fork, parents[0])) & set(changed_between(root, fork, parent))
            merges.append((commit, both))
        else:
            files |= names
    return files, merges


# --- the facts -----------------------------------------------------------------------------

class Ticket:
    """The ticket and the worktree that its state comes from; without a doc, that is the main checkout."""

    def __init__(self, ticket, root, doc):
        self.id, self.root, self.doc = ticket, root, doc

    def spec_dir(self):
        return rg.spec_dir(self.root)

    def read_doc(self):
        with open(os.path.join(self.root, self.doc), encoding="utf-8-sig", errors="replace") as handle:
            return handle.read()

    def ledger_dir(self):
        return f"{self.spec_dir()}/token-ledger"

    def ledger(self):
        return f"{self.ledger_dir()}/{self.id}.csv"

    def is_own(self, path):
        """Whether a file is the ticket's spec, one of its assets or a ledger. A record of the ticket
        also adds the last steps of earlier tickets, to their ledgers."""
        name, assets = os.path.basename(self.doc), f"{self.id.lower()}-assets"
        return path.startswith(f"{self.ledger_dir()}/") or any(
            path == f"{folder}/{name}" or path.startswith(f"{folder}/{assets}/")
            for folder in tk.doc_folders(self.spec_dir(), self.id))


def review_end(text):
    """The end of the range of the last build review, or None."""
    entry, inside = "", False
    for line in tk.progress_lines(text):
        if line.startswith("- Build review:"):
            entry, inside = line, True
        elif inside and line[:1].isspace():
            entry += line
        else:
            inside = False
    found = re.search(r"\bon\s+[0-9a-fA-F]{4,64}\.\.([0-9a-fA-F]{4,64})\b", entry)
    return found.group(1) if found else None


def drift(ticket):
    end = review_end(ticket.read_doc())
    if not end:
        return ["drift: not reviewed"]
    end = rg.git_text(["rev-parse", "--verify", f"{end}^{{commit}}"], ticket.root)
    if end in first_parent_line(ticket.root, "HEAD"):
        names, merges = own_work(ticket.root, end)
    else:  # after a rebase or a merge of the ticket, its own commits cannot be told apart
        names, merges = changed_between(ticket.root, end, "HEAD"), []

    def others(files):
        return shown(sorted(name for name in files if not ticket.is_own(name)))

    return [f"drift: {others(names)}",
            *(f"merge after the review: {commit[:8]}, changed on both sides: {others(both)}"
              for commit, both in merges)]


def build_start(ticket):
    """The parent of the ticket's first chunk commit, or of its first commit when no chunk has one. Only for
    a ticket whose commits are on the first-parent line of HEAD: else it came in with a merge."""
    head = rg.git_text(["rev-parse", "HEAD"], ticket.root)
    doc = tk.Doc((ticket.root, head, ""), ticket.spec_dir(), *os.path.split(ticket.doc), "")
    commits = tk.ticket_commits(doc, ticket.id)
    wanted = {commit for commit, chunks in commits.items() if chunks} or set(commits)
    found = [commit for commit in first_parent_line(ticket.root, "HEAD") if commit in wanted]
    if not found or len(found) < len(wanted):
        raise NotChecked("already merged")
    return rg.git_text(["rev-parse", "--verify", f"{found[-1]}^"], ticket.root)


def changes(ticket):
    """[(added, deleted, path)] from the merge base to HEAD. When the base has HEAD already, as on the default
    branch, those of the commits since the build began."""
    base, own = base_ref(ticket.root), None
    if is_ancestor(ticket.root, "HEAD", base):
        start = build_start(ticket)
        own, _ = own_work(ticket.root, start)
    else:
        start = rg.git_text(["merge-base", "HEAD", base], ticket.root)
    fields = nul_fields(ticket.root, ["diff", "--numstat", "--no-renames", "--no-relative", "-z", start, "HEAD", "--"])
    rows = [tuple(field.split("\t", 2)) for field in fields]
    return [row for row in rows if own is None or row[2] in own]


def counted(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


def diff(ticket):
    rows = [row for row in changes(ticket) if not ticket.is_own(row[2])]
    added, deleted = (sum(int(row[i]) for row in rows if row[i] != "-") for i in (0, 1))  # "-" is a binary file
    return [f"diff: {counted(len(rows), 'file')}, {counted(added, 'insertion')}(+), {counted(deleted, 'deletion')}(-)"]


def table(ticket):
    changed = [row[2] for row in changes(ticket)]
    rows = rg.parse_implementation_table(ticket.read_doc())
    tokens = list(dict.fromkeys(token for _, row in rows for token in row))
    extra = sorted(path for path in changed
                   if not ticket.is_own(path) and not any(rg.glob_match(token, path) for token in tokens))
    unused = [token for token in tokens if not any(rg.glob_match(token, path) for path in changed)]
    return [f"not in the Chunks table: {shown(extra)}", f"in the Chunks table, not changed: {shown(unused)}"]


def ledger(ticket):
    path = os.path.join(ticket.root, ticket.ledger())
    phases = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            phases = list(dict.fromkeys(row["phase"] for row in csv.DictReader(handle) if row["phase"]))
    phases = [phase for phase in phases if phase != "ALL_PHASES_TOTAL" and not phase.endswith("-tail")]
    missing = [name for name in ("wf-design", "wf-build")
               if not any(re.fullmatch(rf"{name}(-s\d+)?", phase) for phase in phases)]
    closes = [re.fullmatch(r"wf-close(?:-s(\d+))?", phase) for phase in phases]
    numbers = [int(found.group(1) or 1) for found in closes if found]
    key = f"wf-close-s{max(numbers) + 1}" if numbers else "wf-close"
    return [f"ledger: {', '.join(phases) or 'none'}; missing: {', '.join(missing) or 'none'}", f"phase-key: {key}"]


def what_ran(ticket):
    return load("ledger-report.py").report(os.path.join(ticket.root, ticket.ledger()))


def never_cited(ticket):
    cover = load("check-rule-coverage.py")
    with working_in(ticket.root):
        files = cover._expand(RULE_FILES)
        rule_prefixes = {rid.split("-", 1)[0] for rid, _, _ in cover.prose_rules(files)}
        found = load("check-rule-citations.py").never_cited(files, ticket.spec_dir(), rule_prefixes)
    lines = []
    for origin, _, label in found:
        name, _, text = label.partition(": ")
        lines.append(f"rule never cited: {origin} in {name}: {text[:MAX_TEXT].rstrip()}")
    return lines or ["rule never cited: none"]


def coverage(ticket):
    with working_in(ticket.root):
        if not os.path.exists(rg.CONFIG_PATH):
            return []
        cover = load("check-rule-coverage.py")
        rows, stale = cover.coverage(cover._expand(RULE_FILES), cover.load_config(rg.CONFIG_PATH))
    without = [f"rule without a check: {rid} {text[:MAX_TEXT].rstrip()}" for rid, text, checks in rows if not checks]
    mappings = [f"stale rule mapping: {line[len('- '):]}" for line in stale]
    return (without or ["rule without a check: none"]) + (mappings or ["stale rule mapping: none"])


def workflow_folders():
    """[(folder, linked)] of `.claude/workflow` in each worktree that has one, each once."""
    found = {}
    for root, _, _ in tk.worktrees():
        folder = os.path.join(root, ".claude", "workflow")
        if os.path.isdir(folder):
            linked = os.path.realpath(folder) != os.path.join(os.path.realpath(root), ".claude", "workflow")
            found.setdefault(folder, linked)
    return list(found.items())


def temp_files(ticket):
    paths = [os.path.join(folder, name) for folder, _ in workflow_folders() for name in os.listdir(folder)
             if name.startswith(f"{ticket.id}-")]
    return [f"temp files: {shown(sorted(paths))}"]


def facts(ticket):
    return [*fact(["base"], lambda: [f"base: {short_ref(base_ref(ticket.root))}"]),
            *fact(["drift"], lambda: drift(ticket)),
            *fact(["diff"], lambda: diff(ticket)),
            *fact(["not in the Chunks table", "in the Chunks table, not changed"], lambda: table(ticket)),
            *fact(["ledger", "phase-key"], lambda: ledger(ticket)),
            *fact(["ran", "differs"], lambda: what_ran(ticket)),
            *fact(["rule never cited"], lambda: never_cited(ticket)),
            *fact(["rule without a check", "stale rule mapping"], lambda: coverage(ticket)),
            *fact(["temp files"], lambda: temp_files(ticket))]


def spec_in_base(ticket):
    """Whether the archive of the base has this spec, or a later version of it. An earlier one, as of a ticket
    that was reopened and closed again, does not count."""
    base = base_ref(ticket.root)
    head = rg.git_text(["rev-parse", "HEAD"], ticket.root)
    doc = tk.Doc((ticket.root, head, ""), ticket.spec_dir(), *os.path.split(ticket.doc), "")
    tk.read_history(doc, ticket.id)
    there = tk.docs_at(ticket.root, [base], doc.spec_dir, ticket.id).get(base, [])
    archived = {blob for folder, _, blob, _ in there if folder.startswith(f"{doc.spec_dir}/archive/")}
    _, blobs = tk.history(ticket.root, [base], doc.spec_dir, ticket.id)
    found = doc.archived and archived and doc.blob in archived.union(*blobs.values())
    return [f"spec in base: {'yes' if found else 'no'}"]


# --- the clean-up --------------------------------------------------------------------------

def is_known(path, ticket, pr_open):
    """Whether the clean-up deletes this file of the ticket."""
    suffix = os.path.basename(path)[len(ticket) + 1:]
    if suffix == "c4":
        return os.path.isdir(path) or os.path.islink(path)
    names = r"commit\.txt|findings\.md|guardrails.*\.json" + (r"|pr\.md" if pr_open else "")
    return re.fullmatch(names, suffix, re.DOTALL) is not None


def delete_files(ticket, pr_open):
    """(lines, whether all went well) for the ticket's files."""
    lines, good = [], True
    folders = workflow_folders()
    real = {os.path.realpath(folder) for folder, linked in folders if not linked}
    for folder, linked in folders:
        if linked and os.path.realpath(folder) in real:
            continue  # its files are seen where they are
        try:
            names = sorted(os.listdir(folder))
        except OSError as exc:
            lines.append(f"could not delete: {folder}: {exc.strerror}")
            good = False
            continue
        for name in names:
            path = os.path.join(folder, name)
            if not name.startswith(f"{ticket}-"):
                continue
            if linked or (name == f"{ticket}-pr.md" and not pr_open):
                lines.append(f"kept: {path}")
            elif not is_known(path, ticket, pr_open):
                lines.append(f"unknown: {path}")
            else:
                try:
                    if os.path.isdir(path) and not os.path.islink(path) and name == f"{ticket}-c4":
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                    lines.append(f"deleted: {path}")
                except OSError as exc:
                    lines.append(f"could not delete: {path}: {exc.strerror}")
                    good = False
    return lines, good


def last_ticket(root, head, first_parents):
    """The ticket of the newest `Workflow:` line that a branch added on its own first-parent line, or None."""
    chain = rg.git_text(["rev-list", "--first-parent", head], root).split()
    fork = next((commit for commit in chain if commit in first_parents), None)
    messages = rg.git(["log", "--first-parent", "--no-show-signature", "--no-color", "--format=%B",
                       f"{fork}..{head}" if fork else head, "--"], root).stdout.decode("utf-8", "replace")
    found = re.search(r"^Workflow: ([A-Z][A-Z0-9]*-[0-9]+) ", messages, re.M)
    return found.group(1) if found else None


def own_worktrees(ticket):
    """[(root, HEAD, branch)] of the ticket's worktrees, never the main checkout. HEAD is None for one that
    cannot be read. Which copy of the spec counts does not tell: after a merge, the main checkout and every
    newer worktree have it too. So they are those with the ticket's ID in the folder or branch name; else those
    whose branch ends with the ticket's work; else the one that the state comes from."""
    trees, lost = tk.all_worktrees()
    trees = trees[1:] + [(tree.root, None, tree.branch) for tree in lost]
    name = re.compile(rf"(?<![a-z0-9]){re.escape(ticket.id)}(?![0-9])", re.I)
    found = [tree for tree in trees if name.search(os.path.basename(tree[0])) or name.search(tree[2])]
    if not found and trees:
        first_parents = set(rg.git_text(["rev-list", "--first-parent", base_ref(ticket.root)], ticket.root).split())
        for root, head, branch in trees:
            tip = head or rg.git(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], ticket.root,
                                 check=False).stdout.decode().strip()
            if (tip and not branch.startswith("detached at ") and not tk.UNBORN.fullmatch(tip)
                    and tip not in first_parents and last_ticket(ticket.root, tip, first_parents) == ticket.id):
                found.append((root, head, branch))
    return found or [tree for tree in trees if os.path.realpath(tree[0]) == os.path.realpath(ticket.root)]


def merged(ticket):
    own = own_worktrees(ticket)
    if not own:
        return []
    base = base_ref(ticket.root)
    every = all(head and is_merged(ticket.root, head, base) for _, head, _ in own)
    return [f"worktree merged: {'yes' if every else 'no'}"]


def stale_worktrees(ticket):
    """Merged worktrees with commits of their own and nothing uncommitted. The tip of a branch without
    commits of its own is on the first-parent line of the base."""
    base = base_ref(ticket.root)
    first_parents = set(rg.git_text(["rev-list", "--first-parent", base], ticket.root).split())
    own = {root for root, _, _ in own_worktrees(ticket)}
    found = []
    for root, head, branch in tk.worktrees()[1:]:
        if (root in own or branch.startswith("detached at ")
                or tk.UNBORN.fullmatch(head) or head in first_parents or not is_merged(ticket.root, head, base)):
            continue
        if not rg.git(["ls-files", "--unmerged"], root).stdout and not rg.changed_files(root):
            found.append(f"{root} ({branch})")
    return [f"stale worktrees: {', '.join(found) or 'none'}"]


def cleanup(ticket, pr_open):
    """(lines, exit code)."""
    os.chdir(ticket.root)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"  # the merge test would fetch what a partial clone lacks
    lines, good = delete_files(ticket.id, pr_open)
    lines += [*fact(["worktree merged"], lambda: merged(ticket)),
              *fact(["stale worktrees"], lambda: stale_worktrees(ticket))]
    return lines, 0 if good else 1


# --- main ----------------------------------------------------------------------------------

def run(argv):
    """(lines, exit code)."""
    names = [arg for arg in argv if arg not in OPTIONS]
    unknown = [arg for arg in names if arg.startswith("-")]
    if unknown:
        return [f"unknown option: {', '.join(unknown)}", USAGE], 2
    cleaning = "--cleanup" in argv
    lines = tk.report([*names[:1], *(["--here"] if "--here" in argv else [])])
    values = dict(line.partition(": ")[::2] for line in lines)
    state = values.get("state")
    if cleaning and not (state == "closed" or (state == "none" and "commits" in values)):
        return lines, 1
    if not cleaning and state not in ("built", "closed"):
        return lines, 0
    root = values["worktree"] if state != "none" else tk.worktrees()[0][0]
    ticket = Ticket(values["ticket"], root, values.get("doc"))
    if not cleaning:
        return lines + (facts(ticket) if state == "built"
                        else fact(["spec in base"], lambda: spec_in_base(ticket))), 0
    try:
        return cleanup(ticket, "--pr-open" in argv)
    except Exception as exc:  # the caller needs the text, not a traceback
        return [f"could not delete: {reason(exc)}"], 1


def main(argv):
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # `git status` would write the index otherwise
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    lines, code = run(argv)
    for line in lines:
        print(line.replace("\n", "\\n"))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
