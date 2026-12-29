"""`factory close`: checks the close record, starts the close session in the ticket's home when a person
has something to judge, checks the record again whatever the session did, and commits it. The session
only judges; code does everything before and after it."""
import os
import re
import shlex
import shutil
import sys

from . import against_repo, close, commands, progress, rules, ticket, workflow
from .common import (HERE, REFERENCES, SCRIPTS, FactoryError, changed_files, commit_paths, current_ref,
                     default_branch, git, read_text, write_text)
from .session import foreground, interactive

RUNS = ".factory/runs"
SHORT = 10


def run(here, target, force):
    """Steps 1 to 7 of the close; the exit code: 0 closed, 1 a person has something to do."""
    spec_id = ticket.spec_id_of(target)
    if not interactive():
        name = spec_id or target
        raise FactoryError(f"factory close needs a terminal for standard input and output; run "
                           f"{commands.factory('close', name)} in a terminal, or in a script, use "
                           f"{commands.factory('close', name, '--record-only')}")
    if not spec_id:
        raise FactoryError(f"{target} is not an ID like WF-14")
    home = ticket.require_home(here, spec_id)
    if git(home, "var", "GIT_COMMITTER_IDENT", check=False).returncode != 0:
        raise FactoryError("close commits the close record, but git cannot commit here: user.name and "
                           "user.email are missing. Set them with: git config --global user.name "
                           '"<your name>" and git config --global user.email "<your email>"')
    config = workflow.load_config(home)
    path, problems = _close(home, config, spec_id)
    if problems or force:
        spec, _, _, report, _ = close.passed_build(home, config, spec_id)
        prompt = write_prompt(home, config, spec, report)
        code = foreground(command(config, spec_id, prompt), home)
        if code != 0:
            print(f"the session exited with {code}", file=sys.stderr, flush=True)
        ticket.require_branch(home, spec_id)
        config = workflow.load_config(home)     # the session may have committed a change of it
        path, problems = _close(home, config, spec_id)
        if problems:
            close.print_problems(path, problems)
            print(f"Go on with: {commands.factory('close', spec_id)}", file=sys.stderr)
            return 1
    spec = close.passed_build(home, config, spec_id)[0]
    print(f"{path} is complete")
    _commit(home, config, spec, path)
    print("\n" + after_merge(home, spec))
    return 0


def _close(home, config, spec_id):
    try:
        return close.close(home, config, spec_id)
    except close.NoPassedBuild as exc:
        raise FactoryError(f"{exc}\nRun: {commands.factory('status', spec_id)}")


def _commit(home, config, spec, record):
    """Commits the record and the ticket's uncommitted design output, if there is any."""
    paths = [name for name in sorted(changed_files(home))
             if name == record or progress.is_design_output(name, spec["id"], config)]
    if not paths:
        return
    sha = commit_paths(home, paths, f"{spec['id']} Close version {spec['version']}\n\n"
                                    f"Factory-Close: {spec['id']} v{spec['version']}\n")
    print(f"Committed {len(paths)} file{'' if len(paths) == 1 else 's'} as {sha[:SHORT]}")


def command(config, spec_id, prompt_file):
    """The configured argv, with {ticket} and {prompt_file} replaced as plain text, in that order."""
    return [part.replace("{ticket}", spec_id.upper()).replace("{prompt_file}", prompt_file)
            for part in config["close"]["command"]]


def write_prompt(home, config, spec, report):
    """Writes prompt.md, the facts and then closer.md, and jira.md beside it. Returns the path of prompt.md
    relative to the home."""
    folder = f"{RUNS}/{spec['id']}/close"
    write_text(os.path.join(home, RUNS, ".gitignore"), "*\n")
    jira = f"{folder}/jira.md"
    timeout = sum(check["timeoutSec"] for check in against_repo.all_checks(home, spec)) + 60
    facts = [
        ("Ticket", spec["id"]),
        ("Version", spec["version"]),
        ("Spec", spec["doc"]),
        ("Close record", close.record_path(spec["doc"])),
        ("Build report", report["path"]),
        ("Home", home),
        ("Main checkout", ticket.checkouts(home)[0]["path"]),
        ("Spec directory", config["specDir"]),
        ("Report directory", config["reportDir"]),
        ("Rule files", ", ".join(rules.applying(home)) or "none"),
        ("Scripts", SCRIPTS),
        ("Jira reference", jira),
        ("Check command", f"factory close --record-only {spec['id']}"),
        ("Check timeout", int(timeout) if timeout == int(timeout) else timeout),
    ]
    text = "".join(f"{name}: {value}\n" for name, value in facts) + "\n" + \
        read_text(os.path.join(HERE, "prompts", "closer.md"))
    prompt = f"{folder}/prompt.md"
    write_text(os.path.join(home, prompt), text)
    os.makedirs(os.path.join(home, folder), exist_ok=True)
    try:
        shutil.copyfile(os.path.join(REFERENCES, "jira.md"), os.path.join(home, jira))
    except OSError as exc:
        raise FactoryError(f"cannot copy {os.path.join(REFERENCES, 'jira.md')}: {exc}")
    return prompt


def after_merge(home, spec):
    """The clean-up after the merge, as commands for the main checkout, with -C when the command was
    started elsewhere. Runs none of them."""
    spec_id, version = spec["id"], spec["version"]
    ref = current_ref(home)
    branch = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref
    main = ticket.checkouts(home)[0]["path"]
    away = commands.elsewhere(main)

    def line(*argv):
        return "  " + shlex.join(commands.git(main, ["git", *argv]))

    lines = [f"{spec_id} version {version} is closed on {branch}, ready to merge. A commit made after this "
             f"needs another", f"{commands.factory('close', spec_id)} before the merge.", "",
             "After the merge:" if away else f"After the merge, in {main}:"]
    if not ticket.same_path(home, main):
        lines.append(line("worktree", "remove", home))
    else:
        name = default_branch(home)
        lines.append(line("switch", name) if name else
                     f"  (first switch {main if away else 'this checkout'} to the branch that the ticket was "
                     "merged into)")
    lines.append(line("branch", "-d", branch))
    earlier = [name for number, (name, local) in sorted(ticket._branches(home, spec_id).items())
               if local and number < version and name != branch]
    if earlier:
        lines.append("Not merged, from earlier versions; -D also deletes the commits that stayed behind there:")
        lines += [line("branch", "-D", name) for name in earlier]
    stashes = _stashes(home, spec_id)
    if stashes:
        lines.append("Left-over stashes, when nothing in them is needed any more:")
        lines += [line("stash", "drop", f"stash@{{{index}}}") for index in reversed(stashes)]
    return "\n".join(lines)


def _stashes(home, spec_id):
    """The numbers of the ticket's stashes, lowest first."""
    out = git(home, "stash", "list", "-z", "--no-show-signature", "--format=%gs").stdout
    subjects = [re.sub(r"^On [^:]*: ", "", text) for text in out.split("\0") if text]
    return [index for index, subject in enumerate(subjects)
            if re.fullmatch(rf"{re.escape(spec_id)} v\d+, unfinished", subject)]
