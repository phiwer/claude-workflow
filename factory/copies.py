"""Files under `.claude/`: which of them the factory writes for the builder, and which a person edits.

A path is under `.claude/` when one of its folders is named `.claude`, in any mix of upper and lower case.
The factory writes an exact path whose folders of that name are all spelled `.claude`, that ends in `.md`
and that is not under one of `guardrails.DROPPED_PREFIXES`. A person edits every other one, so `problems`
reports it before the approval. Standard library only."""
import os
import re

from .common import guardrails

FOLDER = ".claude"
AGENTS = "**/.claude/agents/**"
KEY = r"[A-Za-z][A-Za-z0-9_-]*"
STATED = re.compile(r"(?<!\w)frontmatter ((?:`[^`]*`)(?:, `[^`]*`)*)")
LINE = re.compile(rf"({KEY}): \S.*")
EXAMPLE = "tools: Read, Grep"


def _folders(path):
    return path.split("/")[:-1]


def _under(path):
    return any(part.lower() == FOLDER for part in _folders(path))


def _written(path):
    """Whether the factory writes this path, which is under `.claude/`."""
    return guardrails._is_literal(path) and path.endswith(".md") and \
        all(part == FOLDER for part in _folders(path) if part.lower() == FOLDER) and \
        not path.startswith(guardrails.DROPPED_PREFIXES)


def _is_link(root, path):
    """Whether the path, or a folder on the way to it below the root, is a symbolic link."""
    parts = path.split("/")
    return any(os.path.islink(os.path.join(root, *parts[:end])) for end in range(1, len(parts) + 1))


def by_factory(chunks):
    """The sorted exact paths in these chunks that the factory writes or deletes for the builder."""
    return sorted({f["path"] for chunk in chunks for f in chunk["files"]
                   if _under(f["path"]) and _written(f["path"])})


def stated(text):
    """The frontmatter lines that the text of a chunk's file line states: {key: line}."""
    found = {}
    for match in STATED.finditer(text or ""):
        for line in re.findall(r"`([^`]*)`", match.group(1)):
            key = LINE.fullmatch(line)
            if key:
                found[key.group(1)] = line
    return found


def problems(root, spec, finished):
    """One text per file line of an open chunk that a person has to edit."""
    found = []
    for chunk in spec["chunks"]:
        if chunk["number"] in finished:
            continue
        for f in chunk["files"]:
            path = f["path"]
            if not _under(path):
                continue
            where = f"Chunks: chunk {chunk['number']} says {f['op']} `{path}`, but"
            if not guardrails._is_literal(path):
                found.append(f"{where} a glob cannot name files under .claude/: list each file")
            elif _is_link(root, path):
                found.append(f"{where} that path is or goes through a symbolic link: take it out of the "
                             f"chunk and edit it yourself")
            elif not _written(path):
                found.append(f"{where} no build changes that file: take it out of the chunk and edit it "
                             f"yourself")
            elif f["op"] == "create" and guardrails.glob_match(AGENTS, path) and "tools" not in stated(f["text"]):
                found.append(f"{where} its text does not state its tools: add, for example, frontmatter "
                             f"`{EXAMPLE}`")
    return found
