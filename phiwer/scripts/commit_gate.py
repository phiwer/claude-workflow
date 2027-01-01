#!/usr/bin/env python3
"""Refuses a `git commit` of Claude when the files have not passed the guardrails as they are now, when
it leaves out a part of what passed, when it takes a file that no run judges, or when its message names a
chunk and the pass was for something else.

The hook in `phiwer/hooks/hooks.json` starts it before each git command, with the hook's JSON on
standard input. It only decides: run-guardrails.py judges the files and records a pass.

It reads a commit in one form only (FORM_TEXT), in which the shell changes no word. In a repo with
guardrails, a commit in any other form is refused. What the commit would take, git says itself.

Exit codes: 0 the command goes on, or the user is asked (JSON on standard output); 2 the command is
refused, and standard error says why. An error in here refuses a commit and lets the rest go on.

Stdlib only.
"""
import importlib.util
import itertools
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time

GUARDRAILS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-guardrails.py")
GIT_DEADLINE = 50  # seconds for all git calls together, below the hook's own timeout

# Claude Code runs the command in bash or zsh: these are the words that both leave as they are.
WORD = re.compile(r"""(?:[^\s'"\\$`*?\[\]{}~#!^;&|<>()]|'[^']*'|"(?:[^"\\$`]|\\[^\n])*")+""")
# A backslash at the end of a line is a space only next to one: `a\` with `b` on the next line is `ab`.
GAP = re.compile(r"(?:[ \t]|(?<=[ \t\n])\\\n|\\\n(?=[ \t&]))+")
AND = re.compile(r"&&(?:[ \t\n]|\\\n)*")
HEREDOC = re.compile(r"<<'([A-Za-z0-9_]+)'$", re.M)
QUOTED = re.compile(r"""'([^']*)'|"((?:[^"\\]|\\.)*)"|\\(.)""", re.S)

# The tokens of a command in which the shell fills in nothing and opens no bracket or heredoc.
PLAIN = re.compile(r"""
    (?P<gap> (?:[ \t]|\\\n)+ | \#[^\n]* )
  | (?P<redirect> (?: &>>? | \d*(?:<>|>>|>\||[<>]&|[<>]) ) (?![<>!|&(]) )
  | (?P<end> [;|&\n] )
  | (?P<word> (?: '[^']*' | "(?:[^"\\$`]|\\\n)*" | \\\n | [^\s'"\\$`;|&<>()] )+ )
""", re.X)
GIT_WORD = re.compile(r"(?<![\w.-])git(?=[ \t<>])")
COMMIT_WORD = re.compile(r"(?<=[ \t])commit(?![\w-])")
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix",
                     "--config-env", "--attr-source"}
# A name of a folder, after a word that makes git run there.
FOLDER = re.compile(r"""
    (?: (?<![\w.-])(?:cd|pushd)(?:[ \t]+-[\w-]*)*[ \t]+ | (?<![\w-])-C[ \t]+ | --(?:git-dir|work-tree)[ \t=][ \t]*
      | GIT_(?:DIR|WORK_TREE)= )
    (?P<name> (?: '[^']*' | "[^"]*" | \\. | [^\s'"\\;|&<>()`] )+ )
""", re.X)

ADD_OPTIONS = ("-A", "--all", "-u", "--update")
WORKFLOW_LINE = re.compile(r"Workflow: ([A-Z][A-Z0-9]*-[0-9]+) (?:chunk ([0-9]+)|fix)\s*")  # what ticket.py counts

FORM_TEXT = """Commit refused: the gate reads a commit only in this form, in a command of its own:
  git add -- <paths> && git commit -F <file>
Before it only cd <folder> &&, after it only -- <paths>. The message: -F <file>, -m '<text>', or -F - with <<'EOF'.
Not in this form: {}
No commit in this command? Run its git part in a command of its own."""


class NotInForm(Exception):
    """The command is no commit in the form; the message is the part that does not fit."""


class Refused(Exception):
    """The commit is refused; the message is for Claude."""


# --- the form ------------------------------------------------------------------------------

class Commit:
    """A commit in the form: its folder, the arguments of each `git add` before it, the texts of its
    message or the file that holds it, and the paths after `--`."""

    def __init__(self, folder):
        self.folder = folder
        self.adds = []
        self.texts = []
        self.file = None
        self.paths = []


def unquote(word):
    def value(found):
        single, double, escaped = found.groups()
        if double is not None:
            return re.sub(r'\\([$`"\\])|\\\n', r"\1", double)
        return single if escaped is None else escaped.strip("\n")
    return QUOTED.sub(value, word)


def split_form(text):
    """The words of each command between the `&&`. Raises NotInForm at a word that is not literal."""
    commands = [[]]
    at = 0
    while at < len(text):
        found = GAP.match(text, at)
        if found is None and text.startswith("&&", at):
            found = AND.match(text, at)
            commands.append([])
        elif found is None:
            found = WORD.match(text, at)
            if found is None or text[at] == "=":  # zsh reads =ls as the path of ls
                start = max(text.rfind(space, 0, at) for space in " \t\n") + 1
                raise NotInForm(re.match(r"\S*", text[start:]).group()[:80] or "a new line")
            commands[-1].append(unquote(found.group()))
        at = found.end()
    return commands


def cut_heredoc(command):
    """(the command without its heredoc, the text of the heredoc or None)."""
    found = HEREDOC.search(command)
    if found is None:
        return command, None
    head = command[:found.start()]
    lines = command[found.end() + 1:].split("\n")
    if head[-1:].isdigit():  # 2<<'EOF' is not for standard input
        raise NotInForm(head.split()[-1] + found.group())
    if found.group(1) not in lines:
        raise NotInForm(f"{found.group()} without a line that is only {found.group(1)}")
    end = lines.index(found.group(1))
    after = "\n".join(lines[end + 1:]).strip()
    if after:
        raise NotInForm(after.split("\n")[0][:80])
    return head, "\n".join(lines[:end])


def read_form(command, cwd):
    """The Commit in a command that has the form. Raises NotInForm."""
    head, heredoc = cut_heredoc(command)
    commands = split_form(head.strip(" \t\n"))
    commit = Commit(cwd)
    if commands[0][:1] == ["cd"]:
        first = commands.pop(0)
        commit.folder = os.path.normpath(os.path.join(cwd, *first[1:2]))  # by name, as the shell does
        if len(first) != 2 or not first[1] or first[1].startswith("-") or not os.path.isdir(commit.folder):
            raise NotInForm(" ".join(first))
    while commands and commands[0][:2] == ["git", "add"]:
        commit.adds.append(commands.pop(0)[2:])
        check_add(commit.adds[-1])
    if not commands or commands[0][:2] != ["git", "commit"]:
        raise NotInForm(" ".join(commands[0][:3]) if commands and commands[0] else "no git commit at the end")
    read_commit(commit, iter(commands[0][2:]), heredoc)
    if len(commands) > 1:
        raise NotInForm(" ".join(commands[1][:3]) or "&& at the end")
    return commit


def check_add(args):
    """Refuse an option that the form does not have: with -f or --chmod, `git add` stages what no run of
    the guardrails has seen."""
    args = args[:args.index("--")] if "--" in args else args
    for word in itertools.dropwhile(ADD_OPTIONS.__contains__, args):
        if word.startswith("-"):
            raise NotInForm(word)


def read_commit(commit, words, heredoc):
    """Read the words after `git commit` into the commit."""
    for word in words:
        if word == "--":
            commit.paths = list(words)
        elif word in ("-m", "-qm", "-F"):
            value = next(words, None)
            if value is None or commit.file is not None or (word == "-F" and commit.texts):
                raise NotInForm(word)
            if word == "-F":
                commit.file = value
            else:
                commit.texts.append(value)
        elif word != "-q":
            raise NotInForm(word)
    if commit.file is None and not commit.texts:
        raise NotInForm("git commit without a message")
    if (commit.file == "-") != (heredoc is not None):
        raise NotInForm("-F - without <<'EOF'" if heredoc is None else "a heredoc without -F -")
    if heredoc is not None:
        commit.file = None
        commit.texts = [heredoc]


# --- a commit in another form --------------------------------------------------------------

def plain_parts(command):
    """The words of each simple command, without its redirections, or None when the command is not plain."""
    parts = [[]]
    target = False  # whether the next word is the target of a redirection
    at = 0
    while at < len(command):
        found = PLAIN.match(command, at)
        if found is None:
            return None
        at = found.end()
        if found.lastgroup == "end":
            parts.append([])
        elif found.lastgroup == "word" and not target:
            parts[-1].append(unquote(found.group()))
        if found.lastgroup != "gap":
            target = found.lastgroup == "redirect"
    return parts


def holds_commit(words):
    """Whether the words hold a `git commit`, also behind another command such as env."""
    for index, word in enumerate(words):
        if word in ("git", "=git") or word.endswith("/git"):  # zsh reads =git as the path of git
            index += 1
            while index < len(words) and words[index].startswith("-"):
                index += 2 if words[index] in GIT_VALUE_OPTIONS else 1
            if words[index:index + 1] == ["commit"]:
                return True
    return False


def looks_like_a_commit(text):
    """Whether a line has the word git and later the word commit."""
    text = text.replace("\\\n", "") + "\n" + text  # in a comment, a backslash does not join two lines
    for line in re.sub(r"""['"\\]""", "", text).split("\n"):
        git = GIT_WORD.search(line)  # two searches: one pattern for both is slow on a long line
        if git and COMMIT_WORD.search(line, git.end()):
            return True
    return False


def may_commit(command):
    parts = plain_parts(command)
    return looks_like_a_commit(command) if parts is None else any(holds_commit(words) for words in parts)


def named_folders(command, cwd):
    """The folder of the session, and each folder in which the command could run git."""
    folders = [cwd]
    tried = {}  # how many of the folders each name was resolved from
    for found in FOLDER.finditer(command.replace("\\\n", "")):
        name = os.path.expanduser(unquote(found["name"]))
        bases = folders[tried.get(name, 0):]
        tried[name] = len(folders)
        for base in bases:
            path = os.path.join(base, name)
            for folder in (os.path.normpath(path), os.path.realpath(path)):  # they differ for .. after a link
                if folder not in folders and os.path.isdir(folder):
                    folders.append(folder)
    return folders


# --- the decision --------------------------------------------------------------------------

def load_guardrails():
    """run-guardrails.py as a module, with one deadline for all its git calls."""
    spec = importlib.util.spec_from_file_location("run_guardrails", GUARDRAILS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    run = module.git
    end = time.monotonic() + GIT_DEADLINE

    def git(args, cwd, check=True):
        module.GIT_TIMEOUT = max(round(end - time.monotonic(), 1), 0)
        return run(args, cwd, check)

    module.git = git
    return module


def is_judged(rg, folder):
    """Whether a commit in this folder needs a look: its repo has guardrails in HEAD, and no merge is in
    progress. The folder can also be a .git folder."""
    if not os.path.isdir(folder):
        return False
    if rg.git(["cat-file", "-e", f"HEAD:{rg.CONFIG_PATH}"], folder, check=False).returncode:
        return False
    return not os.path.exists(os.path.join(folder, rg.git_text(["rev-parse", "--git-path", "MERGE_HEAD"], folder)))


def ignore_dirty_submodules(rg, root):
    """Options that make git show a submodule only when it is on another commit. What the repo sets for
    one submodule goes before diff.ignoreSubmodules."""
    keys = ["diff.ignoreSubmodules"]
    for source in ([], ["-f", ".gitmodules"]):
        found = rg.git(["config", *source, "-z", "--name-only", "--get-regexp", r"^submodule\..*\.ignore$"], root,
                       check=False)
        keys += found.stdout.decode("utf-8", "surrogateescape").split("\0")[:-1]
    return [word for key in keys for word in ("-c", key + "=dirty")]


def dry_run(rg, root, commit):
    """[(the two letters of git, path)] for each changed file: the first letter says what the commit
    takes of it, the second what it leaves out. Git works on a copy of the index, and writes its objects
    beside it, so that the repo stays as it is."""
    index, objects = (os.path.join(commit.folder, rg.git_text(["rev-parse", "--git-path", name], commit.folder))
                      for name in ("index", "objects"))
    before = dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="commit-gate-") as folder:
        copy = os.path.join(folder, "index")
        if os.path.exists(index):
            shutil.copy2(index, copy)  # with its time, by which git sees what has changed since
        os.mkdir(os.path.join(folder, "objects"))
        quoted = '"' + os.path.abspath(objects).replace("\\", "\\\\").replace('"', '\\"') + '"'  # it may hold a colon
        others = before.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")
        os.environ.update(GIT_INDEX_FILE=copy, GIT_OBJECT_DIRECTORY=os.path.join(folder, "objects"), LC_ALL="C",
                          GIT_ALTERNATE_OBJECT_DIRECTORIES=quoted + (os.pathsep + others if others else ""))
        try:
            # A split index would put a file into the repo.
            options = ["-c", "core.hooksPath=/dev/null", "-c", "core.splitIndex=false"]
            for args in commit.adds:
                result = rg.git([*options, "add", *args], commit.folder, check=False)
                if result.returncode:
                    raise git_refusal(result)
            result = rg.git([*options, "-c", "status.renames=false", *ignore_dirty_submodules(rg, root), "commit",
                             "--dry-run", "--porcelain", "-z", "--untracked-files=all", "--", *commit.paths],
                            commit.folder, check=False)
        finally:
            os.environ.clear()
            os.environ.update(before)
    if result.returncode > 1 or re.search(rb"^(?:error|fatal):", result.stderr, re.M):
        raise git_refusal(result)
    entries = result.stdout.decode("utf-8", "surrogateescape").split("\0")
    return [(entry[:2], entry[3:]) for entry in entries if entry]


def git_refusal(result):
    return Refused("Commit refused: git cannot make this commit:\n" + result.stderr.decode("utf-8", "replace").strip())


def paths_refusal(reason, paths, advice):
    more = [f"and {len(paths) - 10} more"] if len(paths) > 10 else []
    return Refused("\n  ".join([f"Commit refused: {reason}:", *paths[:10], *more]) + "\n" + advice)


def left_out_refusal(paths):
    return paths_refusal("it would leave out changes that are part of what passed", paths,
                         "Name them in git add too. Does a file not belong in this commit? Ask the user.")


def check_temp_folders(rg, files):
    """Refuse a commit that takes a file which the runner leaves out of every run."""
    paths = sorted({path for state, path in files if state[0] not in " ?" and path.startswith(rg.DROPPED_PREFIXES)})
    if paths:
        raise paths_refusal("it would take files that no run of the guardrails judges", paths,
                            "Leave them out of git add. Staged before? git restore --staged -- <paths>\n"
                            "Only the user adds the folder to .gitignore, or commits such a file or its removal, "
                            "outside Claude.")


def read_record(rg, root):
    """The record of the last pass, or None."""
    try:
        with open(rg.record_path(root), encoding="utf-8") as handle:
            record = json.load(handle)
        if record["version"] == 1 and "state" in record and all(isinstance(p, str) for p in record["ask"]):
            return record
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def refusal(rg, root, with_line):
    lines = ["Commit refused: these files have not passed the guardrails as they are now."]
    if rg.CONFIG_PATH in rg.changed_files(root):
        lines.append(f"{rg.CONFIG_PATH} has changed: only the user can commit that file, outside Claude, "
                     "since no run ever passes with it.")
    else:
        head = rg.git_text(["rev-parse", "HEAD"], root)
        lines.append("A chunk or a review fix: run chunk mode again, never --change. Anything else: "
                     f"python3 {shlex.quote(GUARDRAILS)} --change --base {head} "
                     "--report .claude/workflow/guardrails.json")
    if not with_line:  # with a line, no file is free
        lines.append('Only files under `freePaths`? Name them: git commit -m "<message>" -- <paths>')
        lines.append("Is the spec folder or the roadmap missing there? The user adds it to `freePaths` in "
                     f"{rg.CONFIG_PATH} and commits that, in this branch too.")
    return "\n".join(lines)


def message_lines(commit):
    """The matches of WORKFLOW_LINE in the message: only a whole line counts."""
    texts = commit.texts
    if commit.file is not None:
        try:
            path = os.path.join(commit.folder, commit.file)
            if not os.path.isfile(path):
                raise OSError
            with open(path, "rb") as handle:
                texts = [handle.read().decode("utf-8", "replace")]
        except OSError:
            raise Refused(FORM_TEXT.format(f"-F {commit.file}, which is no file that the gate can read now"))
    return [line for text in texts for line in map(WORKFLOW_LINE.fullmatch, text.split("\n")) if line]


def check_lines(lines, record):
    """Refuse a line that says something else than the pass was for. No record: nothing changed."""
    for line in lines:
        says = f'Commit refused: the message says "{line.group().rstrip()}", but '
        if record is None:
            raise Refused(says + "no changed file needs a pass.\n"
                          "Is the line missing in the last commit? git reset --soft HEAD~1, run chunk mode again "
                          "and make the commit again.")
        ticket, number = line.groups()
        chunk = "all" if number is None else str(int(number))
        if record.get("mode") == "change":
            ending = "was in change mode"
        elif not record.get("ticket"):
            ending = "was for one without a ticket"
        elif (record["ticket"], record.get("chunk")) == (ticket, chunk):
            continue
        elif record.get("chunk") == "all":
            ending = f"was for all chunks of {record['ticket']}"
        else:
            ending = f"was for chunk {record.get('chunk')} of {record['ticket']}"
        raise Refused(f"{says}the last pass {ending}.\n"
                      "Run chunk mode for what the message says, never --change.")


def judge(rg, commit):
    """The paths to ask the user about; none when the commit goes on. Raises Refused."""
    if not is_judged(rg, commit.folder):
        return []
    root = os.path.realpath(os.fsdecode(rg.git(["rev-parse", "--show-toplevel"], commit.folder).stdout).rstrip("\r\n"))
    config = rg.load_config(root, "HEAD")
    files = dry_run(rg, root, commit)
    check_temp_folders(rg, files)
    lines = message_lines(commit)
    if not lines:  # with a line, no file is free
        files = [(state, path) for state, path in files if not rg.is_free(path, config)]
        if commit.paths and all(state[0] in " ?" for state, _ in files):
            return []
    state = rg.commit_state(root, every=bool(lines))
    record = None if state is None else read_record(rg, root)
    if state is not None and (record is None or record.get("all" if lines else "state") != state):
        raise Refused(refusal(rg, root, lines))
    seen = rg.changed_files(root)  # the pass is about these: no dropped prefixes, nothing that git status hides
    left_out = sorted({path for state, path in files if state[1] != " " and path in seen})
    if left_out:
        raise left_out_refusal(left_out)
    check_lines(lines, record)
    return record["ask"] if record else []


def decide(command, cwd):
    """The paths to ask the user about. Raises Refused, and any other error only for a commit."""
    commit = None
    try:
        commit = read_form(command, cwd)
    except NotInForm as exc:
        if not may_commit(command):
            return []
        misfit = str(exc)
    try:
        rg = load_guardrails()
        if commit:
            return judge(rg, commit)
        if any(is_judged(rg, folder) for folder in named_folders(command, cwd)):
            raise Refused(FORM_TEXT.format(misfit))
        return []
    except Refused:
        raise
    except Exception as exc:  # whatever goes wrong, no commit goes on unjudged
        raise Refused(f"Commit refused: the commit gate failed: {type(exc).__name__}: {exc}")


def main():
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # `git status` must not get in the way of another git
    command = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        data = json.loads(command)
        command = data["tool_input"]["command"]
        ask = decide(command, data.get("cwd") or os.getcwd())
    except Refused as exc:
        print(exc, file=sys.stderr)
        return 2
    except Exception as exc:
        if not looks_like_a_commit(str(command)):
            return 0
        print(f"Commit refused: the commit gate failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if ask:
        reason = ("The guardrails passed, but this commit changes protected files or existing tests. "
                  "Did you agree to that? " + ", ".join(ask))
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
