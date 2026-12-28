"""A workspace: a git repo with `.factory/repos.json`, beside the code repos that it lists. `factory repo add`
adds a repo to the list and clones it beside the workspace when it is missing."""
import os
import re
import sys
import urllib.parse
import urllib.request

from . import approval, commands, contract, status, ticket, workflow
from .common import (FactoryError, changed_files, commit_paths, current_ref, git, one_line, read_json, tree_state,
                     validate, write_json)
from .session import foreground

# What reading a repo's files can raise.
READ_ERRORS = (FactoryError, OSError, ValueError)

LIST = ".factory/repos.json"
EMPTY = '{"version": 1, "repos": {}}'
NAME = re.compile(r"[A-Za-z0-9._-]+")
DRIVE = re.compile(r"[A-Za-z]:[\\/]")
SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*)://")


def is_workspace(root):
    """Whether the checkout `root` has the list of repos."""
    return os.path.isfile(os.path.join(root, LIST))


def _good_name(name):
    return bool(NAME.fullmatch(name)) and name not in (".", "..")


def load(root):
    """Name to {path, url, for, alsoCalled}, in the order of the file; the path is the folder beside the
    workspace."""
    path = os.path.join(root, LIST)
    raw = read_json(path)
    validate(raw, "repos.schema.json", path)
    parent = os.path.dirname(os.path.realpath(root))
    repos = {}
    for name, entry in raw["repos"].items():
        if not _good_name(name):
            raise FactoryError(f"{path}: {name!r} is not a name of a repo: use only letters, digits, ., _ "
                               "and -, and not . or ..")
        repos[name] = {"path": os.path.join(parent, name), "url": entry["url"], "for": entry["for"],
                       "alsoCalled": list(entry.get("alsoCalled", []))}
    return repos


# --- git URLs ------------------------------------------------------------------------------

def _clean(path):
    """A repo's path in a URL, without the slashes around it and a trailing .git."""
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-len(".git")]
    return path.rstrip("/")


def _parse(url):
    """("local", path), ("remote", host, path) or ("relative", url)."""
    scheme = SCHEME.match(url)
    if scheme and scheme.group(1).lower() == "file":
        return "local", urllib.request.url2pathname(urllib.parse.urlsplit(url).path)
    if DRIVE.match(url) or os.path.isabs(url) or url.startswith("/"):
        return "local", url
    if scheme:
        parts = urllib.parse.urlsplit(url)
        return "remote", (parts.hostname or "").lower(), _clean(parts.path)
    colon, slash = url.find(":"), url.find("/")
    if colon > 1 and (slash == -1 or colon < slash):     # host:path; after a single letter it is a drive
        return "remote", url[:colon].rsplit("@", 1)[-1].lower(), _clean(url[colon + 1:])
    return "relative", url


def same_repo(a, b):
    """Whether two git URLs name the same repo: the user, a port, the host's case, a trailing / and .git do
    not count. Local paths are compared as folders."""
    first, second = _parse(a), _parse(b)
    if first[0] != second[0]:
        return False
    if first[0] == "local":
        return ticket.same_path(first[1], second[1])
    return first[1:] == second[1:]


def _has_credentials(url):
    scheme = SCHEME.match(url)
    if not scheme or scheme.group(1).lower() not in ("http", "https"):
        return False
    try:
        parts = urllib.parse.urlsplit(url)
        return parts.username is not None or parts.password is not None
    except ValueError:
        return True     # cannot be read: may hold anything, so not repeated either


def name_of(url):
    """What follows the last /, \\ or :, after a trailing / and .git are gone."""
    text = url.rstrip("/")
    if text.endswith(".git"):
        text = text[:-len(".git")]
    return re.split(r"[/\\:]", text)[-1]


# --- the folders ---------------------------------------------------------------------------

def _not_workspace(root):
    return FactoryError(f"{root} is not a workspace. A workspace is a git repo with {LIST}; an empty one "
                        f"has {EMPTY}")


def _require_workspace(root):
    found = git(root, "rev-parse", "--show-toplevel", check=False) if os.path.isdir(root) else None
    if found is None or found.returncode != 0 or not ticket.same_path(found.stdout.strip(), root) \
            or not is_workspace(root):
        raise _not_workspace(root)


def problem(folder, url):
    """Why an existing folder cannot be used for the repo at `url`, or None when it can."""
    if not os.path.isdir(folder):
        return "is no folder"
    found = git(folder, "rev-parse", "--show-toplevel", check=False)
    if found.returncode != 0:
        return "is no git repo"
    if not ticket.same_path(found.stdout.strip(), folder):
        return f"is inside another git repo, {os.path.realpath(found.stdout.strip())}"
    origin = git(folder, "config", "remote.origin.url", check=False).stdout.strip()
    if not origin:
        return "has no origin"
    if not same_repo(origin, url):
        return f"has the origin {origin}, not {url}"
    return None


def _clone(folder, url, log):
    log(f"Cloning {url} into {folder}")
    git(os.path.dirname(folder), "clone", "-q", "--", url, folder)


def _use(name, folder, url, log):
    """Clones a missing folder; refuses one that is another repo. Never changes an existing checkout."""
    if not os.path.lexists(folder):
        _clone(folder, url, log)
        return
    reason = problem(folder, url)
    if reason:
        raise FactoryError(f"{folder} {reason}, so it cannot be {name}; nothing is added")
    log(f"{name} is already checked out in {folder}; it is used as it is")


def add(root, url, purpose, also, log):
    """`factory repo add`: puts the repo into the list, clones it when its folder is missing, and commits
    only the list. Never pushes."""
    _require_workspace(root)
    if not current_ref(root):
        raise FactoryError(f"{root} has a detached HEAD, so the commit of {LIST} would be lost; switch it to "
                           "a branch first")
    repos = load(root)
    if _has_credentials(url):
        raise FactoryError(f"the URL has a user or password in it, and {LIST} is committed; give it without "
                           "them, and let git ask for them")
    if _parse(url)[0] == "relative":
        raise FactoryError(f"{url} is a relative path; give the absolute path of the repo, or its git URL")
    name = name_of(url)
    if not _good_name(name):
        raise FactoryError(f"{url} does not end in a name of a repo: one of only letters, digits, ., _ and -, "
                           "and not . or ..")
    folder = os.path.join(os.path.dirname(os.path.realpath(root)), name)
    path = os.path.join(root, LIST)
    message = f"Add {name} to the repos"
    if name in repos:
        listed = repos[name]["url"]
        if not same_repo(url, listed):
            raise FactoryError(f"{name} is in {LIST} with another URL: {listed}")
        _use(name, folder, listed, log)
        if git(root, "status", "--porcelain", "--", LIST).stdout.strip():
            log(f"{LIST} differs from HEAD; committed as {_commit(root, name, folder, message)}")
        print(f"{name} is in the list: {folder}")
        return 0
    if purpose is None:
        if sys.stdin is None:
            raise FactoryError(f"say what {name} is for with --for <text>; without a terminal it cannot be asked")
        print(f"What is {name} for? One line: ", end="", flush=True)
        purpose = sys.stdin.readline()
    purpose = one_line(purpose)
    if not purpose:
        raise FactoryError(f"{name} needs a line on what it is for; nothing is added")
    also = [one_line(other) for other in also or []]
    if not all(also):
        raise FactoryError("--also needs a name; nothing is added")
    _use(name, folder, url, log)
    raw = read_json(path)
    entry = {"url": url, "for": purpose}
    if also:
        entry["alsoCalled"] = list(also)
    raw["repos"][name] = entry
    write_json(path, raw)
    print(f"Added {name}: {folder}, committed as {_commit(root, name, folder, message)}")
    return 0


def _commit(root, name, folder, message):
    try:
        commit = commit_paths(root, [LIST], message)
    except FactoryError as exc:
        raise FactoryError(f"{name} is in {folder} and in {LIST}, but the commit failed: {exc}\nRun the same "
                           "factory repo add again to commit it")
    return git(root, "rev-parse", "--short", commit).stdout.strip()


# --- the other commands --------------------------------------------------------------------

def choose(root, spec_id, repo, command, options):
    """The repo of the list that a command for one repo works in, and its main checkout: `repo` when it is
    given, else the only one where the ticket has a home with a spec. `command` and `options` are for the
    lines of a refusal. Raises when it cannot choose; changes nothing."""
    repos = load(root)
    if repo is not None:
        return repo, _given(root, repos, repo)
    found = []
    for name, entry in repos.items():
        if not os.path.isdir(entry["path"]):
            continue        # not checked out: does not count
        if _has_spec(root, name, entry, spec_id):
            found.append(name)
    if not found:
        names = ", ".join(repos) or "none"
        raise FactoryError(f"no repo of the workspace {root} has a home with a spec for {spec_id}. Choose one "
                           f"with --repo <name> (the list has: {names}); factory status {spec_id} shows "
                           "where the ticket stands")
    if len(found) > 1:
        lines = "".join(f"\n  {commands.factory(command, spec_id, *options, repo=name)}" for name in found)
        raise FactoryError(f"{spec_id} has a home with a spec in more than one repo of the workspace: "
                           f"{', '.join(found)}. Choose one; nothing is changed:{lines}")
    return found[0], repos[found[0]]["path"]


def _given(root, repos, repo):
    """The main checkout of the repo named by --repo, after the refusals."""
    if repo not in repos:
        raise FactoryError(f"{repo} is not a repo in {LIST} of {root}; use one of: {', '.join(repos) or 'none'}")
    entry = repos[repo]
    if not os.path.lexists(entry["path"]):
        raise FactoryError(f"{repo} is not checked out: {entry['path']} is missing. Clone it with: "
                           f"factory repo add {entry['url']}")
    reason = problem(entry["path"], entry["url"])
    if reason:
        raise FactoryError(f"{entry['path']} {reason}, so it cannot be {repo}; see {LIST} in {root}")
    return entry["path"]


def _has_spec(root, name, entry, spec_id):
    """Whether the ticket has a home with a spec in the repo. Raises when that cannot be told, since going
    on could run the command in the wrong repo."""
    def refused(reason):
        return FactoryError(f"{name}: {reason}\nThe repo is chosen by where {spec_id} has a home with a spec, "
                            f"so nothing is run; --repo <name> chooses another one")
    reason = problem(entry["path"], entry["url"])
    if reason:
        raise refused(f"{entry['path']} {reason}; see {LIST} in {root}")
    try:
        home = ticket.find(entry["path"], spec_id)
        if not home:
            return False
        config = workflow.load_config(home)
        return bool(contract.versions(home, config["specDir"], spec_id))
    except READ_ERRORS as exc:
        raise refused(exc)


def ticket_folder(spec_id):
    """The ticket's folder in the workspace: <prefix>/<id>, in lower case."""
    return f"{spec_id.split('-')[0].lower()}/{spec_id.lower()}"


def _branch(path):
    ref = current_ref(path)
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def _main_and_parent(path):
    """The main checkout of the repo at `path`, and its .worktrees folder."""
    main = ticket.checkouts(path)[0]["path"]
    return main, os.path.join(os.path.dirname(main), os.path.basename(main) + ".worktrees")


def _inside(path, folder):
    full, outer = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
    try:
        return os.path.commonpath([full, outer]) == outer
    except ValueError:      # another drive
        return False


# --- factory status ------------------------------------------------------------------------

def describe(root, target):
    """`factory status <ID>` in a workspace: a block for each repo with a home for the ticket."""
    spec_id = target.upper()
    if target.endswith(".md") or not contract.SPEC_ID.fullmatch(spec_id):
        raise FactoryError(f"{root} is a workspace, so factory status needs a ticket ID, like WF-14, "
                           f"not {target}")
    blocks = []
    for name, repo in load(root).items():
        if not os.path.isdir(repo["path"]):
            continue
        try:
            home = ticket.find(repo["path"], spec_id)
        except FactoryError as exc:
            blocks.append(f"== {name}\n{exc}")
            continue
        if not home:
            continue
        with commands.started_in(root, name):
            try:
                text = status.describe(home, workflow.load_config(home), spec_id)
            except READ_ERRORS as exc:
                text = f"{exc}\n{_where_it_stands(home)}"
        blocks.append(f"== {name}: {home}\n{text}")
    if not blocks:
        return f"No repo of this workspace has a home for {spec_id} yet"
    return "\n\n".join(blocks)


def _where_it_stands(home):
    """The branch and the uncommitted files of a home without a spec to tell about."""
    try:
        files = sorted(changed_files(home))
    except FactoryError as exc:
        return f"Branch: {_branch(home) or 'none'}\nUncommitted files: {exc}"
    listed = "".join(f"\n  {path}" for path in files) if files else " none"
    return f"Branch: {_branch(home) or 'none'}\nUncommitted files:{listed}"


# --- factory design ------------------------------------------------------------------------

def _count(files):
    return "no uncommitted files" if not files else f"{len(files)} uncommitted file{'s' if len(files) > 1 else ''}"


def _usable(root, repos, log):
    """The repos whose folders the session gets, after the question about missing ones."""
    present, missing = {}, []
    for name, repo in repos.items():
        if not os.path.lexists(repo["path"]):
            missing.append(name)
            continue
        reason = problem(repo["path"], repo["url"])
        if reason:
            log(f"warning: {repo['path']} {reason}, so {name} is left out; see {LIST} in {root}")
            continue
        present[name] = repo
    if missing:
        for name in missing:
            log(f"{name} is not checked out: {repos[name]['path']}")
        if approval._ask("Clone them now?") == "yes":
            for name in missing:
                _clone(repos[name]["path"], repos[name]["url"], log)
                present[name] = repos[name]
        else:
            log(f"Without {', '.join(missing)}")
    return {name: repo for name, repo in repos.items() if name in present}


def _before(main):
    """Branch, HEAD and the uncommitted files of a main checkout."""
    return current_ref(main), tree_state(main)


def design(root, spec_id, description, log, worktree=None):
    """`factory design` in a workspace: the session runs here, with access to every repo of the list; the
    ticket's folder is committed after it. Creates no branch or worktree. The session's exit code."""
    from . import design as designing     # design.py hands over to this module
    if worktree is not None:
        raise FactoryError(f"{root} is a workspace, where factory design creates no worktree and switches no "
                           f"checkout; the session runs factory start --repo <name> {spec_id} before it writes "
                           "a repo's spec. Leave out --worktree and --no-worktree, or design in one repo with "
                           f"factory design --repo <name> {spec_id}")
    if not current_ref(root):
        raise FactoryError(f"{root} has a detached HEAD, so the commit of the ticket's folder would be lost; "
                           "switch it to a branch first")
    repos = load(root)
    if not repos:
        raise FactoryError(f"{LIST} in {root} lists no repo; add them with factory repo add <git URL>")
    config = workflow.load_config(root)
    usable = _usable(root, repos, log)
    for name, repo in usable.items():
        files = changed_files(repo["path"])
        log(f"{name}: {_branch(repo['path']) or 'no branch'}, {_count(files)}")
    if not usable:
        log("warning: the session has no repo to read")
    folders, mains = [], {}
    for name, repo in usable.items():
        main, parent = _main_and_parent(repo["path"])
        mains[name] = main
        folders += [main, parent]
        try:
            home = ticket.find(repo["path"], spec_id)
        except FactoryError as exc:
            log(f"warning: {name}: {exc}")
            continue
        if home and not ticket.same_path(home, main) and not _inside(home, parent):
            folders.append(home)
    if folders and ("{folders}" not in config["design"]["command"] or not config["design"].get("folder")):
        log("warning: design.command has no {folders}, or design.folder is missing, so the session gets no "
            "access to the repos")
    before = {name: _before(main) for name, main in mains.items()}
    created = []
    try:
        for folder in folders:
            if not os.path.lexists(folder):
                os.makedirs(folder)
                created.append(folder)
        code = foreground(designing.command(config, spec_id, description, folders), root)
    finally:
        for folder in reversed(created):
            try:
                os.rmdir(folder)        # only when it is still empty
            except OSError:
                pass
    for name, main in mains.items():
        try:
            if _before(main) != before[name]:
                log(f"warning: the session changed the main checkout of {name}, {main}: its branch, HEAD or "
                    "uncommitted files are not the same as before")
        except READ_ERRORS as exc:
            log(f"factory: {name}: {exc}")
    _commit_folder(root, spec_id)
    try:
        print(describe(root, spec_id))
    except READ_ERRORS as exc:
        print(f"factory: {exc}", file=sys.stderr)
    for name, repo in usable.items():
        try:
            home = ticket.find(repo["path"], spec_id)
            if not home:
                continue
            home_config = workflow.load_config(home)
            contract.find(home, home_config["specDir"], spec_id)
        except READ_ERRORS:
            continue        # no home or no spec, or the status has said what is wrong
        print(f"== {name}")
        with commands.started_in(root, name):
            designing.validate(home, home_config, spec_id)
    return code


def _commit_folder(root, spec_id):
    """Commits the ticket's folder when it has uncommitted files; a failure is only told."""
    folder = ticket_folder(spec_id)
    try:
        if git(root, "status", "--porcelain", "--untracked-files=all", "--", folder).stdout.strip():
            commit_paths(root, [folder], f"{spec_id} Update the ticket's folder")
    except FactoryError as exc:
        print(f"factory: the commit of {folder} in {root} failed: {exc}", file=sys.stderr)
