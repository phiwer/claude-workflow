"""The interactive session of a phase: started in the ticket's home, sharing the terminal."""
import signal
import subprocess
import sys

from .common import FactoryError


def interactive():
    """Whether standard input and standard output are both a terminal."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def foreground(argv, home, **options):
    """Runs the session in the foreground of the terminal; Ctrl-C goes to it, not to the factory.
    `options` go to subprocess.Popen, such as where the child's standard streams go.

    The handler does nothing, and is not SIG_IGN: a child inherits an ignored signal, but a handler is
    reset to the default in it, so Ctrl-C also stops a session that does not handle it itself."""
    previous = signal.signal(signal.SIGINT, lambda signum, frame: None)
    try:
        try:
            child = subprocess.Popen(argv, cwd=home, **options)
        except OSError as exc:
            raise FactoryError(f"cannot start {argv[0]}: {exc}")
        code = child.wait()
    finally:
        signal.signal(signal.SIGINT, previous)
    return code if code >= 0 else 128 - code
