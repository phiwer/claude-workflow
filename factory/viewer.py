"""Opens one file for a person to read: with the command in FACTORY_VIEWER, else with the program that the
system opens .md files with. Reads the setting and the environment itself, and prints nothing."""
import os
import shlex
import shutil
import subprocess
import sys
import warnings

from . import session
from .common import FactoryError

WAIT = 3.0      # seconds: how long a viewer without a terminal is watched, only to notice one that fails at once
SETTING = "FACTORY_VIEWER"
SYSTEM = "Opened with the system's program for .md files"
OPENED = f"Opened with {SETTING}"
NO_DESKTOP = (f"No desktop here, so nothing was opened. To read it in the terminal, set {SETTING} to a program "
              "such as less")


def show(path, home):
    """Opens the absolute path `path`, and returns the text that says how. The command runs in `home`.
    Raises FactoryError when it cannot be opened."""
    setting = os.environ.get(SETTING, "")
    system = _platform()
    if setting.strip():
        argv = command(setting, path, system == "win32")
        argv[0] = shutil.which(argv[0]) or argv[0]
        code = session.foreground(argv, home) if session.interactive() else _detached(argv, home)
        _ended(argv[0], code)
        return OPENED
    if not has_desktop(system, os.environ):
        return NO_DESKTOP
    if system == "win32":
        try:
            os.startfile(path)
        except OSError as exc:
            raise FactoryError(f"cannot open {path}: {exc}")
        return SYSTEM
    name = "open" if system == "darwin" else "xdg-open"
    argv = [shutil.which(name) or name, path]
    _ended(argv[0], _detached(argv, home))
    return SYSTEM


def command(setting, path, windows):
    """The setting as arguments, split as a shell does but without comments, with `path` in place of each
    {path}, or as the last argument when none has it. On Windows a backslash is an ordinary character."""
    lexer = shlex.shlex(setting, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    if windows:
        lexer.escape = ""
    try:
        argv = list(lexer)
    except ValueError as exc:
        raise FactoryError(f"{SETTING} is not a usable command: {exc}")
    if not argv:
        raise FactoryError(f"{SETTING} is not a usable command: it names no program")
    if not any("{path}" in arg for arg in argv):
        return argv + [path]
    return [arg.replace("{path}", path) for arg in argv]


def has_desktop(platform, env):
    """Whether a window can be opened. `platform` as in sys.platform, `env` a mapping such as os.environ;
    an empty variable counts as not set."""
    if platform in ("darwin", "win32"):
        return not env.get("SSH_CONNECTION")
    return bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))


def _platform():
    return sys.platform


def _detached(argv, home):
    """Starts a program without the terminal and waits for at most WAIT seconds: its exit code, or 0 while
    it still runs."""
    try:
        child = subprocess.Popen(argv, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        raise FactoryError(f"cannot start {argv[0]}: {exc}")
    try:
        code = child.wait(timeout=WAIT)
    except subprocess.TimeoutExpired:
        with warnings.catch_warnings():     # it is meant to go on running; Python reaps it later
            warnings.simplefilter("ignore", ResourceWarning)
            del child
        return 0
    return code if code >= 0 else 128 - code


def _ended(program, code):
    if code:
        raise FactoryError(f"{program} ended with exit code {code}")
