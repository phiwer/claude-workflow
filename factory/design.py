"""`factory design`: starts the interactive design session in the ticket's home, sharing the terminal,
and tells where the ticket stands when the session has ended."""
import os
import sys

from . import against_repo, approval, commands, contract, progress, status, ticket, workflow, workspace
from .common import FactoryError
from .session import foreground, interactive

# What reading the files that a session left behind can raise.
READ_ERRORS = (FactoryError, OSError, ValueError)


def command(config, spec_id, description, folders=()):
    """The configured argv, with {ticket} and {description} replaced as plain text, in that order. An
    argument that is exactly {folders} becomes one argument per folder, made from design.folder, or
    nothing."""
    argv = []
    folder = config["design"].get("folder")
    for part in config["design"]["command"]:
        if part == "{folders}":
            argv += [folder.replace("{folder}", path) for path in folders] if folder else []
            continue
        text = part.replace("{ticket}", spec_id.upper()).replace("{description}", description)
        argv.append(text.strip() if "{description}" in part else text)
    return argv


def run(here, spec_id, description, log, worktree=None):
    """Starts the ticket, runs the session in its home, prints the status; the session's exit code. In a
    workspace, workspace.design does the work."""
    if not interactive():
        advice = "" if workspace.is_workspace(here) else f"; in a script, use {commands.factory('start', spec_id)}"
        raise FactoryError(f"factory design needs a terminal for standard input and output{advice}")
    if workspace.is_workspace(here):
        return workspace.design(here, spec_id, description, log, worktree)
    home = ticket.start(here, spec_id, log, worktree)
    config = workflow.load_config(home)
    code = foreground(command(config, spec_id, description), home)
    try:
        print(status.describe(home, config, spec_id))
    except READ_ERRORS as exc:
        print(f"factory: {exc}", file=sys.stderr)
    validate(home, config, spec_id)
    return code


def validate(home, config, spec_id):
    """Validates an unapproved spec as `factory check` does, without its checks. Never raises."""
    try:
        doc = contract.find(home, config["specDir"], spec_id)
    except FactoryError:
        return      # no spec: the status has said so
    except READ_ERRORS as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return
    if os.path.lexists(os.path.join(home, contract.approval_path(doc))):
        return
    try:
        spec = approval.load(home, doc)
        finished = progress.read(home, spec, config)
        approval.stop_on(doc, against_repo.compare(home, spec, config, finished))
    except READ_ERRORS as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return
    print(f"{doc} is a valid build input; its checks run in factory approve")
