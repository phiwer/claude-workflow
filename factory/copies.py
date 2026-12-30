"""Files under `.claude/`: which of them the factory writes for the builder, and which a person edits.

A path is under `.claude/` when one of its folders is named `.claude`, in any mix of upper and lower case.
The factory writes an exact path whose folders of that name are all spelled `.claude`, that ends in `.md`
and that is not under one of `guardrails.DROPPED_PREFIXES`. A person edits every other one, so `problems`
reports it before the approval. Standard library only."""
import json
import os
import re
import unicodedata

from .common import guardrails, write_json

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


# --- the builder's copies ------------------------------------------------------------------

LIST = ".factory/runs/copies.json"
COPY_FOLDER = "dot-claude"
FREE = ("name", "description", "paths", "argument-hint", "model", "effort", "color")
LINE_ENDS = re.compile(r"\r\n|\r|\n")
STARTS_KEY = re.compile(rf"({KEY}):")
REFUSED = ("Cc", "Zl", "Zp")


def _copy_path(folder, path):
    return os.path.join(folder, "files", *[COPY_FOLDER if part == FOLDER else part for part in path.split("/")])


def _rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _bytes(path):
    """The content of a file, or None when there is none."""
    if not os.path.lexists(path):
        return None
    with open(path, "rb") as handle:
        return handle.read()


def _write(path, data, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:     # an existing file keeps its mode
        handle.write(data)
    if mode is not None:
        os.chmod(path, mode)


def prepare(root, files, folder):
    """Makes the copies for a chunk's `files`. Returns the entries that `brief` and `take_back` take."""
    entries = []
    for f in files:
        path = f["path"]
        if not (_under(path) and _written(path)):
            continue
        entry = {"path": path, "op": f["op"], "stated": stated(f.get("text")), "folder": folder,
                 "copy": None, "before": None, "mode": None}
        entries.append(entry)
        if f["op"] == "delete" or _is_link(root, path):
            continue
        real = os.path.join(root, *path.split("/"))
        entry["copy"] = _copy_path(folder, path)
        entry["before"] = _bytes(real)
        if entry["before"] is None:
            os.makedirs(os.path.dirname(entry["copy"]), exist_ok=True)
        else:
            entry["mode"] = os.stat(real).st_mode & 0o7777
            _write(entry["copy"], entry["before"])
    listed = [e for e in entries if e["copy"]]
    if listed:
        _save(root, [{"path": e["path"], "copy": _rel(root, e["copy"])} for e in listed])
    return entries


def _save(root, items):
    write_json(os.path.join(root, LIST), {"version": 1, "files": items})


def brief(root, entries):
    """The text of the brief line, or an empty text."""
    return ", ".join(f"{e['path']} -> {_rel(root, e['copy'])}" for e in entries if e["copy"])


# --- reading a frontmatter -----------------------------------------------------------------

def _frontmatter(data):
    """(why it is refused or "", {key: [lines]}). Without a frontmatter there are no keys."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "it is not UTF-8", {}
    lines = [line.rstrip(" \t") for line in LINE_ENDS.split(text.lstrip("\ufeff").lstrip())]
    if lines[0] != "---":
        return "", {}
    if "---" not in lines[1:]:
        return "its frontmatter has no end", {}
    inner = lines[1:lines.index("---", 1)]
    why = ""
    if any(ch != "\t" and unicodedata.category(ch) in REFUSED for line in inner for ch in line):
        why = "its frontmatter has a control character"
    keys, current = {}, None
    for line in inner:
        if not line or line.startswith("#"):
            continue
        belongs = line[0].isspace() or line.startswith("- ") or line == "-"
        if not belongs or current is None:
            match = STARTS_KEY.match(line)
            current = match.group(1) if match and not belongs else line
        keys.setdefault(current, []).append(line)
    return why, keys


def _judge(before, new, wanted):
    """Why the new content of a file may not be written, or an empty text."""
    if new != before:
        why, keys = _frontmatter(new)
        if why:
            return why
        old = _frontmatter(before)[1] if before is not None else {}
        changed = sorted(key for key in set(old) | set(keys) if key not in FREE
                         and keys.get(key, []) != old.get(key, []) and keys.get(key) != [wanted.get(key)])
        if changed:
            return f"a person has to change {', '.join(changed)} in its frontmatter"
    else:
        keys = _frontmatter(new)[1] if new is not None else None
    if keys is None:
        return ""
    lacking = [line for key, line in wanted.items() if line not in keys.get(key, [])]
    return f"its frontmatter lacks what the spec states: {'; '.join(lacking)}" if lacking else ""


# --- writing back --------------------------------------------------------------------------

def _not_ordinary(entry):
    """Whether the copy, or a folder above it within the step folder, is a link, or the copy is no file."""
    copy, folder = entry["copy"], entry["folder"]
    parts = os.path.relpath(copy, folder).split(os.sep)
    if any(os.path.islink(os.path.join(folder, *parts[:end])) for end in range(1, len(parts) + 1)):
        return True
    return os.path.lexists(copy) and not os.path.isfile(copy)


def _put_back(real, entry):
    now = _bytes(real)
    if entry["before"] is None:
        if now is not None:
            os.remove(real)
    elif now != entry["before"]:
        _write(real, entry["before"], entry["mode"] if now is None else None)


def take_back(root, entries, done):
    """Writes the copies back. With `done` and no problem it also deletes. Returns (written, problems): the
    sorted paths that it wrote or deleted, and one text per file that was not written."""
    written, problems, refused = set(), [], []
    for entry in entries:
        path = entry["path"]
        real = os.path.join(root, *path.split("/"))
        why = ""
        if _is_link(root, path) or (entry["op"] != "delete" and entry["copy"] is None):
            why = "its path is or goes through a symbolic link"
        elif entry["op"] == "delete":
            continue
        elif _not_ordinary(entry):
            why = "its copy is not an ordinary file"
            _put_back(real, entry)
        else:
            before, copy, now = entry["before"], _bytes(entry["copy"]), _bytes(real)
            from_copy = copy is not None and copy != before
            new = copy if from_copy else (before if now is None else now)
            why = _judge(before, new, entry["stated"])
            if why:
                if not from_copy and new != before:     # nothing that a worker wrote is lost
                    _write(entry["copy"], new)
                _put_back(real, entry)
            elif from_copy and now != new:
                _write(real, new, entry["mode"] if now is None else None)
                written.add(path)
            elif now is None and before is not None:
                _put_back(real, entry)
        if why:
            problems.append(f"{path} was not written: {why}")
            refused.append({"path": path, "copy": _rel(root, entry["copy"]) if entry["copy"] else None,
                            "reason": why})
    if done and not problems:
        for entry in entries:
            real = os.path.join(root, *entry["path"].split("/"))
            if entry["op"] == "delete" and os.path.lexists(real):
                os.remove(real)
                written.add(entry["path"])
    listed = os.path.join(root, LIST)
    if refused:
        _save(root, refused)
    elif os.path.lexists(listed):
        os.remove(listed)
    return sorted(written), problems


def _open(root, item):
    """Whether an entry of copies.json still needs a person."""
    if item.get("reason"):
        return True
    copy = os.path.join(root, *item["copy"].split("/")) if item.get("copy") else None
    if copy and (os.path.islink(copy) or (os.path.lexists(copy) and not os.path.isfile(copy))):
        return True
    real = os.path.join(root, *item["path"].split("/"))
    return (_bytes(copy) if copy else None) != _bytes(real)


def left_behind(root):
    """The notice about the open entries of copies.json, or an empty text. Changes nothing."""
    path = os.path.join(root, LIST)
    if not os.path.lexists(path):
        return ""
    then = f"Take over what is needed, delete {LIST} and build again."
    try:
        with open(path, encoding="utf-8") as handle:
            items = json.load(handle)["files"]
        found = [item for item in items if _open(root, item)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return f"{LIST} cannot be read, so a build may have left copies of files under .claude/ that are not " \
               f"in the working tree ({exc}). {then}"
    if not found:
        return ""
    return f"A build left copies of files under .claude/ that are not in the working tree, in {LIST}:\n" + \
        "".join(f"  {item['path']}: its copy is {item.get('copy') or 'gone'}" +
                (f"; it was not written: {item['reason']}" if item.get("reason") else "") + "\n"
                for item in found) + then
