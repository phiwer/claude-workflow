"""The commands that messages print for a person, so that each works where it was started. The place is set
once per run by cli.main; code that prints a command asks here, and no function passes the place on."""
import contextlib
import shlex

from .common import same_path

_place = {"here": None, "repo": None}


@contextlib.contextmanager
def started_in(here, repo=None):
    """Sets the place for the code inside: `here` is the root of the checkout that the command was started in,
    or None; `repo` a name of the workspace's list, only in a workspace. Restores the place before."""
    before = dict(_place)
    _place.update(here=here, repo=repo)
    try:
        yield
    finally:
        _place.update(before)


def factory(command, spec_id, *options, repo=None):
    """`factory build OPS-15`, or with a repo `factory build --repo five-forks OPS-15`, the options between
    the repo and the ID. `repo` wins over the one of the place."""
    repo = repo or _place["repo"]
    return shlex.join(["factory", command, *(["--repo", repo] if repo else []), *options, spec_id])


def elsewhere(folder):
    """Whether the command was started in another folder than `folder`."""
    return _place["here"] is not None and not same_path(_place["here"], folder)


def git(folder, argv):
    """`argv`, which starts with `git`, with `-C <folder>` after it when the command was started elsewhere."""
    argv = list(argv)
    return [argv[0], "-C", folder, *argv[1:]] if elsewhere(folder) else argv
