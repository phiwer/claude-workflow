#!/usr/bin/env python3
"""Report the facts of a close: python3 close-check.py <TICKET-ID> [--cleanup [--pr-open]]

Prints the lines of ticket.py and, when the ticket is `built`, the facts that /wf-close judges. A fact that
fails says `not checked: <reason>`. The report writes nothing, does not use the network and exits 0.

--cleanup is for a `closed` ticket: it deletes the ticket's temp files in every worktree and says which
worktrees can go. It exits 1 in any other state, and when a file could not be deleted. It does not follow
links, and removes no worktree. An option that is not known is refused with exit code 2. Stdlib only.
"""
import contextlib
import csv
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys

MAX_TEXT = 60
RULE_FILES = ["CLAUDE.md", "AGENTS.md", ".claude/rules/*.md"]
TOKEN_TIMEOUT = 120
OPTIONS = ("--cleanup", "--pr-open")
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
    """The ticket and the worktree that its state comes from."""

    def __init__(self, ticket, root, doc):
        self.id, self.root, self.doc = ticket, root, doc

    def spec_dir(self):
        return rg.spec_dir(self.root)

    def read_doc(self):
        with open(os.path.join(self.root, self.doc), encoding="utf-8-sig", errors="replace") as handle:
            return handle.read()

    def ledger(self):
        return f"{self.spec_dir()}/token-ledger/{self.id}.csv"

    def is_own(self, path):
        """Whether a file is the ticket's spec, one of its assets or its ledger."""
        name, assets = os.path.basename(self.doc), f"{self.id.lower()}-assets"
        return path == self.ledger() or any(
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
    phases = [phase for phase in phases if phase != "ALL_PHASES_TOTAL"]
    missing = [name for name in ("wf-design", "wf-build")
               if not any(re.fullmatch(rf"{name}(-s\d+)?", phase) for phase in phases)]
    closes = [re.fullmatch(r"wf-close(?:-s(\d+))?", phase) for phase in phases]
    numbers = [int(found.group(1) or 1) for found in closes if found]
    key = f"wf-close-s{max(numbers) + 1}" if numbers else "wf-close"
    return [f"ledger: {', '.join(phases) or 'none'}; missing: {', '.join(missing) or 'none'}", f"phase-key: {key}"]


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
            *fact(["rule never cited"], lambda: never_cited(ticket)),
            *fact(["rule without a check", "stale rule mapping"], lambda: coverage(ticket)),
            *fact(["temp files"], lambda: temp_files(ticket))]


# --- the clean-up --------------------------------------------------------------------------

def is_known(path, ticket, pr_open):
    """Whether the clean-up deletes this file of the ticket."""
    suffix = os.path.basename(path)[len(ticket) + 1:]
    if suffix == "c4":
        return os.path.isdir(path) or os.path.islink(path)
    names = r"commit\.txt|findings\.md|guardrails.*\.json|agy-.*\.md" + (r"|pr\.md" if pr_open else "")
    return re.fullmatch(names, suffix, re.DOTALL) is not None


def delete_files(ticket, pr_open):
    """(lines, whether all went well) for the ticket's files, its context files excepted."""
    lines, good = [], True
    folders = workflow_folders()
    real = {os.path.realpath(folder) for folder, linked in folders if not linked}
    shared = os.path.realpath(os.path.join(rg.git_text(["rev-parse", "--git-common-dir"], None), "phiwer-workflow"))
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
            if (name == f"{ticket}-context.json" and os.path.isfile(path)
                    and (not linked or os.path.realpath(folder) == shared)):
                continue  # record-token-usage.py deletes this context file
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


def run_token_cleanup(ticket):
    """(exit code, stdout, stderr) of `record-token-usage.py --cleanup`."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "record-token-usage.py")
    result = subprocess.run([sys.executable, script, "--cleanup", "--ticket", ticket], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=TOKEN_TIMEOUT,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8:backslashreplace"})
    return (result.returncode, *(data.decode("utf-8", "replace") for data in (result.stdout, result.stderr)))


def run_token_cleanup_without(folders, ticket):
    """The same clean-up, which does not look in `folders`. The command has no option for that and would
    delete through a link, so the script is loaded here."""
    usage = load("record-token-usage.py")
    every = usage._context_dirs
    usage._context_dirs = lambda: [folder for folder in every() if folder not in folders]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        usage._cleanup(ticket)
    return 0, out.getvalue(), err.getvalue()


def delete_contexts(ticket):
    """(lines, whether all went well). record-token-usage.py exits 0 also when it fails."""
    try:
        linked = [folder for folder, is_link in workflow_folders() if is_link]
        if any(os.path.isfile(os.path.join(folder, f"{ticket}-context.json")) for folder in linked):
            code, out, err = run_token_cleanup_without(linked, ticket)
        else:
            code, out, err = run_token_cleanup(ticket)
    except Exception as exc:  # the other lines must still be printed
        return [f"could not delete: context files: {reason(exc)}"], False
    lines = [f"deleted: {line[len('token-usage: deleted '):]}" for line in out.splitlines()
             if line.startswith("token-usage: deleted ")]
    failed = [f"could not delete: {line[len('token-usage: could not delete '):]}" for line in err.splitlines()
              if line.startswith("token-usage: could not delete ")]
    if code != 0 and not failed:
        failed = [f"could not delete: context files: {reason(err)}"]
    return lines + failed, not failed


def last_ticket(root, head, first_parents):
    """The ticket of the newest `Workflow:` line that a branch added on its own first-parent line, or None."""
    chain = rg.git_text(["rev-list", "--first-parent", head], root).split()
    fork = next((commit for commit in chain if commit in first_parents), None)
    messages = rg.git(["log", "--first-parent", "--no-show-signature", "--no-color", "--format=%B",
                       f"{fork}..{head}" if fork else head, "--"], root).stdout.decode("utf-8", "replace")
    found = re.search(r"^Workflow: ([A-Z][A-Z0-9]*-[0-9]+) ", messages, re.M)
    return found.group(1) if found else None


def own_worktrees(ticket):
    """[(root, HEAD, branch)] of the ticket's worktrees, never the main checkout. Which copy of the spec
    counts does not tell: after a merge, the main checkout and every newer worktree have it too. So they are
    those with the ticket's ID in the folder or branch name; else those whose branch ends with the ticket's
    work; else the one that the state comes from."""
    trees = tk.worktrees()[1:]
    name = re.compile(rf"(?<![a-z0-9]){re.escape(ticket.id)}(?![0-9])", re.I)
    found = [tree for tree in trees if name.search(os.path.basename(tree[0])) or name.search(tree[2])]
    if not found and trees:
        first_parents = set(rg.git_text(["rev-list", "--first-parent", base_ref(ticket.root)], ticket.root).split())
        found = [(root, head, branch) for root, head, branch in trees
                 if not branch.startswith("detached at ") and not tk.UNBORN.fullmatch(head)
                 and head not in first_parents and last_ticket(root, head, first_parents) == ticket.id]
    return found or [tree for tree in trees if os.path.realpath(tree[0]) == os.path.realpath(ticket.root)]


def merged(ticket):
    own = own_worktrees(ticket)
    if not own:
        return []
    base = base_ref(ticket.root)
    return [f"worktree merged: {'yes' if all(is_ancestor(ticket.root, head, base) for _, head, _ in own) else 'no'}"]


def stale_worktrees(ticket):
    """Merged worktrees with commits of their own and nothing uncommitted. The tip of a branch without
    commits of its own is on the first-parent line of the base."""
    base = base_ref(ticket.root)
    first_parents = set(rg.git_text(["rev-list", "--first-parent", base], ticket.root).split())
    own = {root for root, _, _ in own_worktrees(ticket)}
    found = []
    for root, head, branch in tk.worktrees()[1:]:
        if (root in own or branch.startswith("detached at ")
                or tk.UNBORN.fullmatch(head) or head in first_parents or not is_ancestor(ticket.root, head, base)):
            continue
        if not rg.git(["ls-files", "--unmerged"], root).stdout and not rg.changed_files(root):
            found.append(f"{root} ({branch})")
    return [f"stale worktrees: {', '.join(found) or 'none'}"]


def cleanup(ticket, pr_open):
    """(lines, exit code)."""
    os.chdir(ticket.root)
    lines, good = delete_files(ticket.id, pr_open)
    context_lines, contexts_good = delete_contexts(ticket.id)
    lines += [*context_lines,
              *fact(["worktree merged"], lambda: merged(ticket)),
              *fact(["stale worktrees"], lambda: stale_worktrees(ticket))]
    return lines, 0 if good and contexts_good else 1


# --- main ----------------------------------------------------------------------------------

def run(argv):
    """(lines, exit code)."""
    names = [arg for arg in argv if arg not in OPTIONS]
    unknown = [arg for arg in names if arg.startswith("-")]
    if unknown:
        return [f"unknown option: {', '.join(unknown)}", USAGE], 2
    cleaning = "--cleanup" in argv
    lines = tk.report(names[:1])
    values = dict(line.partition(": ")[::2] for line in lines)
    state = values.get("state")
    if state != ("closed" if cleaning else "built"):
        return lines, 1 if cleaning else 0
    ticket = Ticket(values["ticket"], values["worktree"], values["doc"])
    if not cleaning:
        return lines + facts(ticket), 0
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
