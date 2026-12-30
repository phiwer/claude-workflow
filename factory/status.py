"""Where a ticket stands and how to go on, any time after a build stopped. Reads files and git, and
changes nothing."""
import glob
import os
import posixpath
import re
import shlex
import textwrap

from . import approval, close, commands, contract, copies, progress, proof, ticket
from .common import FactoryError, changed_files, git, guardrails, lock_path, read_json, read_text

RUNS = ".factory/runs"
_FIND = object()     # ways_on: find the home itself


def describe(root, config, target):
    """The text of `factory status`, for the ticket's home or, without one, the checkout `root`. Raises
    FactoryError when there is no usable spec to tell about."""
    if target.endswith(".md") or not contract.SPEC_ID.fullmatch(target.upper()):
        name = contract.FILE_NAME.fullmatch(posixpath.basename(contract.find(root, config["specDir"], target)))
        spec_id = name.group(1).upper() if name else ""
    else:
        spec_id = target.upper()
    branch = _branch(root)
    try:
        aside = proof.notice(root)
    except FactoryError as exc:     # a manifest that cannot be read
        aside = str(exc)
    aside = "\n\n".join(text for text in (aside, copies.left_behind(root)) if text)
    newer = _newer_elsewhere(root, config, spec_id, branch) if spec_id else ""
    if newer:
        return f"{aside}\n\n{newer}" if aside else newer
    lock = lock_path(root)
    if os.path.lexists(lock):
        return f"A build is running here. If it is not, delete {lock}" + (f"\n\n{aside}" if aside else "")

    spec = approval.load(root, approval.find(root, config, target))
    reports = close.reports(root, spec["id"], config["reportDir"])
    kept = _kept_reports(root, spec["id"])
    try:
        finished, misfit = progress.read(root, spec, config), ""
    except FactoryError as exc:
        finished, misfit = None, str(exc)
    try:
        found = approval.verify(root, spec)
        state, refusal = f"approved by {found['approvedBy']} at {found['approvedAt']}", ""
    except FactoryError as exc:
        state, refusal = "this text is not approved", str(exc)

    started = _started(root, spec, finished, reports + kept)
    # Before the first build, a file that a chunk lists is not work on that chunk.
    chunk = open_chunk(spec, finished) if started and finished is not None else None
    work, design = split_changes(root, spec, config, chunk)
    home = _home(root, spec)        # once, so that the header and the commands agree
    lines = _header(root, spec, state, branch, reports + kept, finished, work, design, home)
    if aside:     # the next build puts them back first, so nothing else can be told yet
        return "\n".join(lines) + "\n\n" + aside
    return "\n".join(lines) + "\n\n" + _next(root, spec, config, branch, finished, misfit, refusal, started,
                                             work, design, reports, kept, home)


def _next(root, spec, config, branch, finished, misfit, refusal, started, work, design, reports, kept, home):
    """What comes after the header: the first case that applies."""
    spec_id = spec["id"]
    unwritten = _unwritten_version(root, spec, branch)
    if unwritten:
        behind = _stayed_behind(root, spec_id)
        return f"This branch is for version {unwritten}, which is not written yet. Write it here." + (
            "\nThese commits stayed behind, oldest first. Bring over those that it needs and that are not here "
            "yet:" + _listed(behind) if behind else "")
    if misfit:
        return misfit
    first = f"First commit these files or put them away:{_listed(work)}\n\n" if work else ""
    if refusal:
        return first + refusal
    if _passed(reports, spec, config):
        record = close.record_path(spec["doc"])
        if os.path.isfile(os.path.join(root, record)) and close._cut(read_text(os.path.join(root, record)))[1]:
            if record in changed_files(root):
                return f"The close record is complete but not committed. Next:\n  {commands.factory('close', spec_id)}"
            return f"Built and closed, see {record}"
        return f"A build of this text passed. Next:\n  {commands.factory('close', spec_id)}"
    if _passed(kept, spec, config):
        return _obstacles(design) + first + \
            ("A build of this text passed, but its report could not be committed. This goes straight to the "
             f"checks and writes a new one:\n  {_build(spec, home)}")
    if not started:
        return f"{first}Approved and not built yet. Next:\n  {_build(spec, home)}"
    return ways_on(root, spec, config, finished, home)


# --- the ways on ---------------------------------------------------------------------------

def ways_on(root, spec, config, finished, home=_FIND):
    """What a person can do after a stopped build. It goes by the state of the tree, not by the result
    of the build. `finished` is what progress.read returns; `home` is the ticket's home if the caller has
    found it already (None: it has none). Its git commands are for `root`, with -C when the command was
    started elsewhere."""
    if home is _FIND:
        home = _home(root, spec)
    chunk = open_chunk(spec, finished)
    work, design = split_changes(root, spec, config, chunk)
    build = _build(spec, home)
    put_away = " && ".join([shlex.join(commands.git(root, command)) for command in
                            progress._reset(root) + [progress._stash(spec["id"], spec["version"], work)]] + [build])
    lines = [f"The files are in {home}."] if home and commands.elsewhere(home) else []
    lines += ["Ways on. Add the options that you gave the build, such as --worker.", ""]

    again = "1. Neither the code nor the plan is wrong (a cost limit, a crashed worker, a flaky check): "
    if chunk and work:
        lines += _item(f"{again}run it again. The work is checked first.") + [
            f"     {build}", f"   Or put the unfinished work away and start chunk {chunk['number']} over:",
            f"     {put_away}"]
    elif work:
        lines += _item(f"{again}put the uncommitted files away and run it again. It goes straight to the "
                       "checks.") + [f"     {put_away}"]
    else:
        lines += _item(f"{again}run it again." + ("" if chunk else " It goes straight to the checks.")) + [
            f"     {build}"]

    if chunk:
        number = chunk["number"]
        what = f"fix it, only in the files that chunk {number} lists. The work" if work else \
            f"make the change of chunk {number} by hand, only in the files that it lists. It"
        lines += _item(f"2. The code is wrong: {what} is checked first; if it fails, a builder goes on with it.")
        lines += [f"     {f['op']} {f['path']}" for f in chunk["files"]] + [f"     {build}"]
    else:
        what = "the uncommitted files as the fix" if work else "a fix"
        lines += _item(f"2. The code is wrong: commit {what}, then build. It goes straight to the checks.") + [
            f"     {build}"]

    example = f", for example because the fix needs a file that chunk {chunk['number']} does not list" \
        if chunk else ""
    lines.append(f"3. The plan is wrong{example}: {progress.advice(root, spec, config)}")
    return (_obstacles(design) if finished or work else "") + "\n".join(lines)


def open_chunk(spec, finished):
    """The first chunk without a commit, or None."""
    return next((chunk for chunk in spec["chunks"] if chunk["number"] not in finished), None)


def split_changes(root, spec, config, chunk):
    """(the uncommitted files that are work, the uncommitted design output). Design output that the
    chunk lists, such as an asset, is work on it."""
    listed = [f["path"] for f in chunk["files"]] if chunk else []
    work, design = [], []
    for path in sorted(changed_files(root)):
        own = any(guardrails.glob_match(pattern, path) for pattern in listed)
        (design if progress.is_design_output(path, spec["id"], config) and not own else work).append(path)
    return work, design


def _obstacles(design):
    return f"First commit or restore:{_listed(design)}\n\n" if design else ""


def _item(text):
    return textwrap.wrap(text, 108, subsequent_indent="   ", break_on_hyphens=False)


def _listed(lines):
    return "".join(f"\n  {line}" for line in lines)


def _build(spec, home):
    """The build command; without a home, the command that makes one comes first."""
    command = commands.factory("build", spec["id"])
    return command if home else f"{commands.factory('start', spec['id'])} && {command}"


# --- what the repo says --------------------------------------------------------------------

def _branch(root):
    """An empty text for a detached HEAD."""
    return git(root, "branch", "--show-current").stdout.strip()


def _home(root, spec):
    """The ticket's home, or None."""
    return ticket.find(root, spec["id"])


def _state(paths, config, spec_id, reports=True):
    """(the highest version, its newest run id or an empty text) that these file names show; without
    `reports`, only the specs count."""
    specs, folder = (posixpath.normpath(config[key]) for key in ("specDir", "reportDir"))
    home, key, found = f"{specs}/{spec_id.lower().split('-')[0]}", spec_id.lower(), [(0, "")]
    for path in paths:
        parent, name = posixpath.split(path)
        spec = contract.FILE_NAME.fullmatch(name) if parent == home else None
        if spec and spec.group(1) == key:
            found.append((int(spec.group(3)), ""))
        report = re.fullmatch(rf"{re.escape(key)}-v(\d+)-({close.RUN_ID})\.md", name) \
            if reports and parent == folder else None
        if report:
            found.append((int(report.group(1)), report.group(2)))
    return max(found)


def newer_version(root, config, spec_id):
    """Which other branches have a higher version of the spec than this checkout, or an empty text.
    Builds do not count: the text of a version is the same on every branch."""
    return _newer_elsewhere(root, config, spec_id, _branch(root), reports=False)


def _newer_elsewhere(root, config, spec_id, branch, reports=True):
    """Which other branches have a higher version or, with `reports`, a newer build of the same one, or
    an empty text."""
    folders = [f"{posixpath.normpath(config['specDir'])}/{spec_id.lower().split('-')[0]}",
               posixpath.normpath(config["reportDir"])]
    here = _state([f"{folder}/{name}" for folder in folders if os.path.isdir(os.path.join(root, folder))
                   for name in os.listdir(os.path.join(root, folder))], config, spec_id, reports)
    refs = git(root, "for-each-ref", "--format=%(refname)%00%(objectname)%00%(symref)",
               "refs/heads", "refs/remotes").stdout
    states, by_commit = {}, {}
    for line in refs.splitlines():
        ref, commit, symref = line.split("\0")
        if ref == f"refs/heads/{branch}" or symref and ref.endswith("/HEAD"):
            continue
        if commit not in by_commit:
            names = git(root, "ls-tree", "-z", "--name-only", "--full-tree", commit, "--",
                        *(f"{folder}/" for folder in folders), check=False).stdout.split("\0")
            by_commit[commit] = _state(names, config, spec_id, reports)
        states[ref] = by_commit[commit]
    best = max(states.values(), default=here)
    if best <= here:
        return ""
    # The name without its first two parts: refs/heads/demo-2 gives demo-2, refs/remotes/origin/main origin/main.
    where = ", ".join(dict.fromkeys(ref.split("/", 2)[2] for ref, state in states.items() if state == best))
    what = f"Version {best[0]} of {spec_id}" if best[0] > here[0] else \
        f"A newer build of {spec_id} version {best[0]}"
    return f"{what} is on another branch: {where}\n{_go_on(root, spec_id, states, best)}"


def _go_on(root, spec_id, states, best):
    """The last line of _newer_elsewhere: with the command that gets there when the ticket has no home
    and `factory start` would choose a ref with the newer state. Full refs are compared, not names."""
    try:
        home = ticket.find(root, spec_id)
    except FactoryError:
        home = True     # the start would be refused; the plain line stays
    chosen = None if home else ticket.next_ref(root, spec_id)
    if chosen and states.get(chosen) == best:
        return f"Go on there: {commands.factory('start', spec_id)}"
    return "Go on there."


def _kept_reports(root, spec_id):
    """The reports that could not be committed; each is in its run's folder."""
    runs = f"{RUNS}/{spec_id}"
    names = os.listdir(os.path.join(root, runs)) if os.path.isdir(os.path.join(root, runs)) else []
    return [report for name in sorted(names) for report in close.reports(root, spec_id, f"{runs}/{name}")]


def _passed(reports, spec, config):
    try:
        return close._passed_report(reports, spec, config)
    except FactoryError:
        return None


def _started(root, spec, finished, reports):
    """Whether a build of this version got past preflight here."""
    if finished or any(report["number"] == spec["version"] for report in reports):
        return True
    for path in glob.glob(os.path.join(glob.escape(os.path.join(root, RUNS, spec["id"])), "*", "run.json")):
        if read_json(path).get("sha256") == spec["sha256"]:
            steps = glob.glob(os.path.join(glob.escape(os.path.dirname(path)), "steps", "*", "result.json"))
            if any(r["step"] == "preflight" and r["verdict"] == "pass" for r in map(read_json, steps)):
                return True
    return False


def _unwritten_version(root, spec, branch):
    """The version that this branch is named for, when it has no spec yet; else 0. A branch with chunks
    is the build's own, whatever its name."""
    match = re.fullmatch(rf"{re.escape(spec['id'].lower())}-v([1-9]\d*)", branch)
    if not match or int(match.group(1)) <= spec["version"] or progress._built(root, spec["id"], "HEAD"):
        return 0
    return int(match.group(1))


def _stayed_behind(root, spec_id):
    """The lines that progress.advice put into the newest commit of the records."""
    subject = f"{spec_id} Bring over the records of "
    for commit in progress.log(root, "HEAD", "--fixed-strings", f"--grep={subject}"):
        if commit["subject"].startswith(subject):
            return [line for line in commit["lines"][1:] if line.strip()]
    return []


def _stashes(root, spec_id):
    out = git(root, "stash", "list", "-z", "--no-show-signature", "--format=%gs").stdout
    messages = [re.sub(r"^On [^:]*: ", "", text) for text in out.split("\0")]
    return [f"stash@{{{index}}} {message}" for index, message in enumerate(messages)
            if re.fullmatch(rf"{re.escape(spec_id)} v\d+, unfinished", message)]


def _why(root, report):
    """The quoted reason of a report."""
    text = read_text(os.path.join(root, report["path"]))
    match = re.search(r"^## Why it stopped\n\n((?:>.*\n)+)", text, re.MULTILINE)
    return match.group(1).splitlines() if match else []


def _header(root, spec, state, branch, reports, finished, work, design, home):
    lines = [f"{spec['id']} version {spec['version']}: {spec['title']}", f"{spec['doc']}, {state}",
             f"Branch: {branch or 'none'}"]
    if home:
        lines.append(f"Home: {home}")
    own = [report for report in reports if report["number"] == spec["version"]]
    if own:
        last = max(own, key=lambda report: report["run"])
        lines.append(f"Last build: {last.get('result', 'no result')}, {last['path']}")
        lines += [f"  {line}" for line in _why(root, last)]
    if finished is not None:
        lines.append(f"Chunks: {len(finished)} of {len(spec['chunks'])} finished")
    if work:
        lines.append(f"Unfinished work: {', '.join(work)}")
    if design:
        lines.append(f"Uncommitted design output: {', '.join(design)}")
    stashes = _stashes(root, spec["id"])
    if stashes:
        lines.append(f"Stashes: {'; '.join(stashes)}")
    return lines
