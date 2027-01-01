#!/usr/bin/env python3
"""Refuses a `git commit` of Claude when the files have not passed the guardrails as they are now, or
when its message names a chunk and the pass was for something else.

The hook in `phiwer/hooks/hooks.json` starts it before each git command, with the hook's JSON on
standard input. It only decides: run-guardrails.py judges the files and records a pass.

Exit codes: 0 the command goes on, or the user is asked (JSON on standard output); 2 the command is
refused, and standard error says why. An error in here refuses a commit and lets the rest go on.

Stdlib only.
"""
import importlib.util
import json
import os
import re
import shlex
import sys

GUARDRAILS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run-guardrails.py")
GIT_TIMEOUT = 25  # below the hook's own timeout

REDIRECT = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|<|>>|>&|>\||>")
WRITING = ("&>>", "&>", "<>", ">>", ">&", ">|", ">")
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=", re.A)
SHELL_WORDS = {"{", "}", "!", "if", "then", "elif", "else", "fi", "while", "until", "do", "done", "time"}
EXPANSION = re.compile(r"\$[\w@*#?$!{(\[-]", re.A)
BUILT = "\uffff"  # stands in a word before each text that the shell puts there; no real text has it
COMMIT_ON_ONE_LINE = re.compile(r"\bgit\b.*\bcommit\b")

GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix",
                     "--config-env", "--attr-source"}
READING = {"status", "diff", "log", "show", "rev-parse"}
# Options of `git commit`. Git accepts the start of a long one too.
VALUE_OPTIONS = ("--message", "--file", "--author", "--date", "--template", "--cleanup", "--fixup",
                 "--squash", "--reuse-message", "--reedit-message", "--trailer", "--pathspec-from-file",
                 "--unified", "--inter-hunk-context")
WORKFLOW = r"Workflow: ([A-Z][A-Z0-9]*-[0-9]+) (?:chunk ([0-9]+)|fix)"
WORKFLOW_LINE = re.compile(WORKFLOW + r"\s*")  # what ticket.py counts
WORKFLOW_TEXT = re.compile(WORKFLOW + r"\b")
WORKFLOW_TRAILER = re.compile(r"\s*workflow\s*[:=]", re.I)  # git makes a whole line of each form
STAGED_TOO = ("--include", "--interactive", "--patch")  # these commit more than the named paths


class SplitError(Exception):
    """The command can't be split into words."""


class Refused(Exception):
    """The commit is refused; the message is for Claude."""


# --- the command ---------------------------------------------------------------------------

class Heredoc:
    """A heredoc: its end word, whether tabs are stripped, whether the end word has quotes, and, once its
    text is read, whether the shell leaves that text as typed."""

    def __init__(self, end_word, strip_tabs, quoted):
        self.end_word = end_word
        self.strip_tabs = strip_tabs
        self.quoted = quoted
        self.literal = False

    def read(self, text):
        self.literal = self.quoted or not re.search(EXPANSION.pattern + "|`", re.sub(r"\\[\\$`]", "", text), re.A)


class Part:
    """One simple command: its words, its redirections (a Heredoc, or None for another one), and whether it
    writes its output to a file."""

    def __init__(self):
        self.words = []
        self.redirects = []
        self.writes = False


def gives_typed_text(items):
    """Whether these parts are only a `cat` of a heredoc that the shell leaves as typed."""
    return len(items) == 1 and isinstance(items[0], Part) and items[0].words == ["cat"] and \
        len(items[0].redirects) == 1 and items[0].redirects[0] is not None and items[0].redirects[0].literal


class Splitter:
    """Splits a command as a shell does. `parts` gives Part objects, with "(" and ")" between them
    where a subshell starts and ends. Heredocs and redirections are left out of the words. BUILT marks
    what the shell puts into a word."""

    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.heredocs = []  # Heredoc objects, until the line ends

    def parts(self, nested=False):
        """All parts up to the end, or when nested up to the bracket that closes `$(`."""
        text = self.text
        items = []
        part = Part()
        inner = []  # the parts of each `$(…)` in the words of this part
        word = None  # list of strings while in a word
        start = 0  # where that word starts
        redirect = None  # the operator whose target comes next
        depth = 0

        def end_word():
            nonlocal word, redirect
            if word is None:
                return
            value = "".join(word)
            word = None
            heredoc = None
            if redirect is None:
                part.words.append(value)
                return
            if redirect in ("<<", "<<-"):
                quoted = re.search(r"['\"\\]", text[start:self.pos]) is not None
                heredoc = Heredoc(value.replace(BUILT, ""), redirect == "<<-", quoted)
                self.heredocs.append(heredoc)
            elif redirect in WRITING and value != "/dev/null" and \
                    not (redirect == ">&" and re.fullmatch(r"\d*-?", value)):
                part.writes = True
            part.redirects.append(heredoc)
            redirect = None

        def end_part():
            nonlocal part
            end_word()
            if redirect is not None:
                raise SplitError("a redirection without a target")
            if part.words or part.writes:
                items.append(part)
            items.extend(inner)
            inner.clear()
            part = Part()

        while self.pos < len(text):
            char = text[self.pos]
            operator = REDIRECT.match(text, self.pos)
            if text.startswith("\\\n", self.pos):
                self.pos += 2
            elif operator:
                if word is not None and "".join(word).isdigit() and operator.group()[0] != "&":
                    word = None  # the number of a stream, as in 2>&1
                end_word()
                self.pos = operator.end()
                if operator.group() in ("<", ">") and text.startswith("(", self.pos):
                    word = ["$"]  # <(…) stands for a file name
                elif redirect is not None:
                    raise SplitError("a redirection without a target")
                else:
                    redirect = operator.group()
            elif char == "\n":
                end_part()
                self.pos += 1
                self.skip_heredocs(nested or depth > 0)
            elif char in " \t\r":
                end_word()
                self.pos += 1
            elif char in ";|&":
                end_part()
                self.pos += 1
            elif char == "(":
                end_part()
                items.append("(")
                depth += 1
                self.pos += 1
            elif char == ")":
                end_part()
                self.pos += 1
                if depth:
                    depth -= 1
                    items.append(")")
                elif nested:
                    return items
            elif char == "#" and word is None:
                end = text.find("\n", self.pos)
                self.pos = len(text) if end < 0 else end
            else:
                if word is None:
                    word, start = [], self.pos
                if char == "`":
                    items += ["(", *Splitter(self.backticks()).parts(), ")"]
                    word.append(BUILT + "``")
                elif self.arithmetic():
                    word.append(BUILT + "$(())")
                elif text.startswith("$(", self.pos):
                    self.pos += 2
                    inner += ["(", *self.parts(nested=True), ")"]
                    word.append(BUILT + "$()")
                else:
                    word.append(self.piece(char))
        if nested:
            raise SplitError("an open bracket")
        end_part()
        return items

    def piece(self, char):
        """The next piece of a word outside quotes, without its quotes."""
        text = self.text
        if char == '"':
            return self.double_quotes()
        if char == "'":
            end = text.find("'", self.pos + 1)
            if end < 0:
                raise SplitError("an open quote")
            value = text[self.pos + 1:end]
            self.pos = end + 1
            return value
        if text.startswith("$'", self.pos):
            found = re.compile(r"\$'(?:[^'\\]|\\.)*'", re.S).match(text, self.pos)
            if not found:
                raise SplitError("an open quote")
            self.pos = found.end()
            return found.group()
        if char == "\\":
            if self.pos + 1 >= len(text):
                raise SplitError("a backslash at the end")
            self.pos += 2
            return text[self.pos - 1]
        return self.plain(char)

    def plain(self, char):
        """This character, marked when it starts a variable."""
        found = EXPANSION.match(self.text, self.pos)
        self.pos += 1
        return BUILT + char if found else char

    def arithmetic(self):
        """Skip `$((…))`, where << is no heredoc."""
        end = self.text.find("))", self.pos) if self.text.startswith("$((", self.pos) else -1
        if end < 0:
            return False
        self.pos = end + 2
        return True

    def double_quotes(self):
        text = self.text
        value = []
        self.pos += 1
        while self.pos < len(text):
            char = text[self.pos]
            if char == '"':
                self.pos += 1
                return "".join(value)
            if char == "\\" and self.pos + 1 < len(text):
                following = text[self.pos + 1]
                if following != "\n":
                    value.append(following if following in '$`"\\' else char + following)
                self.pos += 2
            elif char == "`":
                self.backticks()
                value.append(BUILT + "``")
            elif self.arithmetic():
                value.append(BUILT + "$(())")
            elif text.startswith("$(", self.pos):
                self.pos += 2
                value.append("$()" if gives_typed_text(self.parts(nested=True)) else BUILT + "$()")
            else:
                value.append(self.plain(char))
        raise SplitError("an open quote")

    def backticks(self):
        """Skip `…` and return the command in it."""
        found = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S).match(self.text, self.pos)
        if not found:
            raise SplitError("an open backtick")
        self.pos = found.end()
        return re.sub(r"\\([`\\$])", r"\1", found.group(1))

    def skip_heredocs(self, in_brackets):
        while self.heredocs:
            heredoc = self.heredocs.pop(0)
            end_word = heredoc.end_word
            begin = start = self.pos
            closed = None  # bash also ends a heredoc at `EOF)`
            while True:
                if start >= len(self.text):
                    if closed is None:
                        raise SplitError("an open heredoc")
                    self.pos = closed
                    heredoc.read(self.text[begin:closed])
                    break
                end = self.text.find("\n", start)
                end = len(self.text) if end < 0 else end
                line = self.text[start:end]
                line = line.lstrip("\t") if heredoc.strip_tabs else line
                if line == end_word:
                    self.pos = min(end + 1, len(self.text))
                    heredoc.read(self.text[begin:start])
                    break
                if in_brackets and closed is None and line.startswith(end_word + ")"):
                    closed = end - len(line) + len(end_word)
                start = end + 1


class Commit:
    """One `git commit`: its folder (None when unknown), the words after `commit` (None when the
    command could not be split) and whether all that runs before it is harmless."""

    def __init__(self, folder, args, harmless):
        self.folder = folder
        self.args = args
        self.harmless = harmless


def move(folder, target):
    """The folder after `cd target`, or None when only the shell knows it."""
    if target is None:
        return None
    path = os.path.expanduser(target)
    if "$" in path or "`" in path or path.startswith("~"):
        return None
    if not os.path.isabs(path):
        if folder is None:
            return None
        path = os.path.join(folder, path)
    if re.search(r"[*?\[{]", target) and not os.path.exists(path):
        return None
    return path


def after_git(words, index):
    """The `-C` folders of the git at this index, and the index of its subcommand."""
    folders = []
    index += 1
    while index < len(words) and words[index].startswith("-"):
        if words[index] == "-C" and index + 1 < len(words):
            folders.append(words[index + 1])
        index += 2 if words[index] in GIT_VALUE_OPTIONS else 1
    return folders, index


def commit_in(words):
    """(-C folders, words after `commit`) when the words hold a git commit, else None."""
    for index, word in enumerate(words):
        if word == "git":
            folders, at = after_git(words, index)
            if words[at:at + 1] == ["commit"]:
                return folders, words[at + 1:]
    return None


def plain_words(words):
    """The words from the command's name on, and whether assignments came before it."""
    index = 0
    while index < len(words) and words[index] in SHELL_WORDS:
        index += 1
    start = index
    while index < len(words) and ASSIGNMENT.match(words[index]):
        index += 1
    return words[index:], index > start


def is_harmless(part):
    """Whether the part can't change a file that the gate has judged."""
    if part.writes:
        return False
    words, assigned = plain_words(part.words)
    if not words:
        return not assigned
    if words[0] == "cd":
        return True
    if words[0] != "git":
        return False
    _, at = after_git(words, 0)
    name, args = words[at:at + 1], words[at + 1:]
    if name == ["add"]:
        options = args[:args.index("--")] if "--" in args else args
        # An ignored file is in no digest, so `git add -f` could commit it unseen. `--chmod` changes
        # only what is staged, which the digest does not see either.
        return not any(re.match(r"-[^-]*f|--f|--c", option) for option in options)
    return bool(name) and name[0] in READING and \
        not any(a == "--output" or a.startswith("--output=") for a in args)


def cd_target(args):
    while args and args[0].startswith("-") and args[0] != "-":
        args = args[1:]
    return "~" if not args else args[0] if len(args) == 1 else None


def find_commits(command, cwd):
    """The commits in a command, in order. Raises SplitError."""
    commits = []
    outer = []
    folder = previous = cwd
    harmless = True
    for item in Splitter(command).parts():
        if item == "(":
            outer.append((folder, previous))
            continue
        if item == ")":
            folder, previous = outer.pop()
            continue
        found = commit_in(item.words)
        if found:
            place = folder
            for target in found[0]:
                place = move(place, target)
            commits.append(Commit(place, found[1], harmless))
            harmless = False
            continue
        words, _ = plain_words(item.words)
        if words[:1] == ["cd"]:
            target = cd_target(words[1:])
            folder, previous = (previous if target == "-" else move(folder, target)), folder
        elif words[:1] in (["pushd"], ["popd"]):
            known = words[0] == "pushd" and len(words) == 2 and words[1][:1] not in ("+", "-")
            folder, previous = (move(folder, words[1]) if known else None), folder
        harmless = harmless and is_harmless(item)
    return commits


def looks_like_a_commit(command):
    return COMMIT_ON_ONE_LINE.search(command.replace("\\\n", " ")) is not None


def read_options(args):
    """([(option, its value or None)], the paths after `--` or None). A word that is no option is there
    as the option ""."""
    found = []
    index = 0
    while index < len(args):
        word = args[index]
        index += 1
        if word == "--":
            return found, args[index:]
        if not word.startswith("-") or word == "-":
            found.append(("", word))
        elif word.startswith("--"):
            name, equals, value = word.partition("=")
            if not equals:
                value = None
                if any(option.startswith(name) for option in VALUE_OPTIONS):
                    value = args[index] if index < len(args) else None
                    index += 1
            found.append((name, value))
        else:
            for at, letter in enumerate(word[1:], 2):
                value = word[at:] or None
                if letter in "mFCctU":  # the value is the rest of the word, or the next word
                    if value is None and index < len(args):
                        value = args[index]
                        index += 1
                    found.append(("-" + letter, value))
                    break
                found.append(("-" + letter, None))
                if letter in "Su":  # the value can only be the rest of the word
                    break
    return found, None


def is_option(name, option):
    """Whether the name is this long option, or a start of it."""
    return name.startswith("--") and option.startswith(name)


def named_paths(args):
    """The paths after `--`, or None when the commit can take more than those."""
    options, paths = read_options(args)
    for name, _ in options:
        if name in ("", "-i", "-p") or any(is_option(name, option) for option in STAGED_TOO):
            return None
    return paths or None


# --- the decision --------------------------------------------------------------------------

def load_guardrails():
    spec = importlib.util.spec_from_file_location("run_guardrails", GUARDRAILS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.GIT_TIMEOUT = GIT_TIMEOUT
    return module


def guarded_root(rg, folder):
    """The root of the repo that holds the folder, or None when it has no guardrails in HEAD."""
    if not os.path.isdir(folder):
        return None
    found = rg.git(["rev-parse", "--show-toplevel"], folder, check=False)
    if found.returncode != 0:
        return None
    root = os.path.realpath(os.fsdecode(found.stdout).rstrip("\r\n"))
    config = rg.git(["cat-file", "-e", f"HEAD:{rg.CONFIG_PATH}"], root, check=False)
    return root if config.returncode == 0 else None


def all_free(rg, root, commit):
    """Whether the commit names its paths and none of them needs a pass."""
    names = named_paths(commit.args)
    if not names:
        return False
    config = rg.load_config(root, "HEAD")
    free = spec_dir, roadmap = rg.free_paths(root)
    folder = os.path.realpath(commit.folder)
    changed = None
    for name in names:
        # What git or the shell would still expand is not known here.
        if not name or name[0] in ":~" or re.search(r"[*?\[\\{$`]", name):
            return False
        full = os.path.normpath(os.path.join(folder, name))
        path = os.path.relpath(full, root).replace(os.sep, "/")
        there = os.path.lexists(full)
        if there and (os.path.islink(full) or not os.path.isdir(full)):
            if not rg.is_free(path, free, config):
                return False
            continue
        if path != spec_dir and not path.startswith(spec_dir + "/") and (there or path != roadmap):
            return False
        if changed is None:
            changed = rg.changed_files(root)
        if not all(rg.is_free(p, free, config) for p in changed
                   if p.rstrip("/") == path or p.startswith(path + "/")):
            return False
        if not there and not any(rg.glob_match(g, path + "/x") or g.startswith(path + "/")
                                 for g in rg.guarded_globs(config)):
            # A file that is deleted or not yet made, or a folder that can't hold a protected file.
            if not rg.is_free(path, free, config):
                return False
        elif not commit.harmless:
            return False
    return True


def read_record(rg, root):
    """The record of the last pass, or None."""
    try:
        with open(rg.record_path(root), encoding="utf-8") as handle:
            record = json.load(handle)
        if record["version"] == 1 and record["state"] and all(isinstance(p, str) for p in record["ask"]):
            return record
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def refusal(rg, root, split):
    lines = ["Commit refused: these files have not passed the guardrails as they are now."]
    if rg.CONFIG_PATH in rg.changed_files(root):
        lines.append(f"{rg.CONFIG_PATH} has changed: only the user can commit that file, outside Claude, "
                     "since no run ever passes with it.")
    else:
        head = rg.git_text(["rev-parse", "HEAD"], root)
        lines.append("A chunk or a review fix: run chunk mode again, never --change. Anything else: "
                     f"python3 {shlex.quote(GUARDRAILS)} --change --base {head} "
                     "--report .claude/workflow/guardrails.json")
    lines.append('Only the spec or the roadmap? Name them: git commit -m "<message>" -- <paths>')
    if not split:
        lines.append("The command could not be split into words. Give the message with a plain -m or "
                     "with -F <file>.")
    return "\n".join(lines)


def unreadable():
    return Refused("Commit refused: the gate cannot read the whole message of this commit before it runs. "
                   "Write the message to a file, in a command of its own, and give it with -F <file>.")


def reuses_message(name, value):
    """Whether git takes the message, and so its lines, from a commit that the option names."""
    if is_option(name, "--fixup"):
        return (value or "").startswith(("amend:", "reword:"))
    return name in ("-C", "-c") or is_option(name, "--reuse-message") or is_option(name, "--reedit-message")


def message_lines(rg, root, commit, command, amends):
    """The matches of WORKFLOW_LINE in the message. With `amends`, an --amend that gives no message
    has the lines of the commit that it replaces. Raises Refused when the message can't be read."""
    texts = [command]
    kept = False  # whether the message of HEAD stays
    if commit.args is not None:
        given = False
        options, _ = read_options(commit.args)
        amend = any(is_option(name, "--amend") for name, _ in options)
        for name, value in options:
            if reuses_message(name, value) and not (amend and value == "HEAD"):
                raise unreadable()
            if name == "-m" or is_option(name, "--message"):
                given = True
                if BUILT in (value or ""):
                    raise unreadable()
                texts.append(value or "")
            elif name == "-F" or is_option(name, "--file"):
                given = True
                path = os.path.join(commit.folder, value or "")
                if value == "-" or not os.path.isfile(path):
                    raise unreadable()
                try:
                    with open(path, "rb") as handle:
                        texts.append(handle.read().decode("utf-8", "replace"))
                except OSError:
                    raise unreadable()
            elif is_option(name, "--trailer") and WORKFLOW_TRAILER.match(value or ""):
                raise unreadable()
        kept = amends and not given and amend
    lines = [WORKFLOW_LINE.fullmatch(line) for text in texts for line in text.split("\n")]
    lines = [line for line in lines if line]
    if {text.groups() for text in WORKFLOW_TEXT.finditer(command)} - {line.groups() for line in lines}:
        raise unreadable()
    if kept:
        head = rg.git_text(["log", "-1", "--no-show-signature", "--format=%B", "HEAD"], root)
        lines += [line for line in map(WORKFLOW_LINE.fullmatch, head.split("\n")) if line]
    return lines


def check_lines(lines, record):
    """Refuse a line that says something else than the pass was for. No record: nothing needs a pass."""
    for line in lines:
        says = f'Commit refused: the message says "{line.group().rstrip()}", but '
        if record is None:
            raise Refused(says + "no changed file needs a pass.\n"
                          "Is the line missing in the last commit? git reset --soft HEAD~1, run chunk mode again "
                          "and make the commit again. Did the chunk change only the spec or the roadmap? "
                          "Name them: git commit -F <file> -- <paths>")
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


def judge(rg, commit, cwd, command):
    """The paths to ask the user about; none when the commit goes on. Raises Refused."""
    if commit.folder is None:
        if guarded_root(rg, cwd):
            raise Refused("Commit refused: the folder of the commit is not known before the command runs. "
                          "Give its path in full, without a variable, a command or a glob.")
        return []
    root = guarded_root(rg, commit.folder)
    if root is None:
        return []
    if os.path.exists(os.path.join(root, rg.git_text(["rev-parse", "--git-path", "MERGE_HEAD"], root))):
        return []
    split = commit.args is not None
    if split and all_free(rg, root, commit):
        return []
    if not commit.harmless:
        raise Refused("Commit refused: something else in this command runs before the commit and can change "
                      "files, but the files are judged before the command runs. "
                      "Run the commit in a command of its own.")
    state = rg.commit_state(root)
    record = None if state is None else read_record(rg, root)
    if state is not None and (record is None or record["state"] != state):
        raise Refused(refusal(rg, root, split))
    check_lines(message_lines(rg, root, commit, command, state is not None), record)
    return record["ask"] if record else []


def decide(command, cwd):
    """The paths to ask the user about. Raises Refused, and any other error only for a commit."""
    try:
        commits = find_commits(command, cwd)
    except (SplitError, RecursionError):
        commits = [Commit(cwd, None, True)] if looks_like_a_commit(command) else []
    if not commits:
        return []
    try:
        rg = load_guardrails()
        ask = []
        for commit in commits:
            ask += [path for path in judge(rg, commit, cwd, command) if path not in ask]
        return ask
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
