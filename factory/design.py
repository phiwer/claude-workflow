"""`factory design`: starts the interactive design session in the ticket's home, sharing the terminal,
and tells where the ticket stands when the session has ended."""
import os
import signal
import subprocess
import sys

from . import against_repo, approval, contract, progress, status, ticket, workflow
from .common import FactoryError

# What reading the files that a session left behind can raise.
READ_ERRORS = (FactoryError, OSError, ValueError)


def interactive():
    """Whether standard input and standard output are both a terminal."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def command(config, spec_id, description):
    """The configured argv, with {ticket} and {description} replaced as plain text, in that order."""
    argv = []
    for part in config["design"]["command"]:
        text = part.replace("{ticket}", spec_id.upper()).replace("{description}", description)
        argv.append(text.strip() if "{description}" in part else text)
    return argv


def _session(argv, home):
    """Runs the session in the foreground of the terminal; Ctrl-C goes to it, not to the factory.

    The handler does nothing, and is not SIG_IGN: a child inherits an ignored signal, but a handler is
    reset to the default in it, so Ctrl-C also stops a session that does not handle it itself."""
    previous = signal.signal(signal.SIGINT, lambda signum, frame: None)
    try:
        try:
            child = subprocess.Popen(argv, cwd=home)
        except OSError as exc:
            raise FactoryError(f"cannot start {argv[0]}: {exc}")
        code = child.wait()
    finally:
        signal.signal(signal.SIGINT, previous)
    return code if code >= 0 else 128 - code


def run(here, spec_id, description, log, worktree=None):
    """Starts the ticket, runs the session in its home, prints the status; the session's exit code."""
    if not interactive():
        raise FactoryError(f"factory design needs a terminal for standard input and output; in a script, "
                           f"use factory start {spec_id}")
    home = ticket.start(here, spec_id, log, worktree)
    config = workflow.load_config(home)
    code = _session(command(config, spec_id, description), home)
    try:
        print(status.describe(home, config, spec_id, here))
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
