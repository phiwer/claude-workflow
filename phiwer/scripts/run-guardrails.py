#!/usr/bin/env python3
"""Deterministic guardrails for one /wf-build chunk.

Reads `.claude/guardrails.json` and the design doc's table under `## Chunks` from a commit (never
from the working tree), judges the uncommitted change in the working tree (doc untouched,
protected paths, shrink-only and grow-only paths, scope) and runs the configured check commands. The same
tree, config and check output always give the same verdict.

Usage:
    python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> \
        --attempt <k> --report <path>
    python3 run-guardrails.py --change --base <sha> [--allow <path>]... --report <path>
    python3 run-guardrails.py --all --report <path>
    python3 run-guardrails.py --preflight --doc <doc> --report <path>

Exit codes: 0 pass, 1 at least one guardrail failed, 2 no verdict (bad config, bad table,
git error, a file name that is not UTF-8, a file that cannot be read, a check that could not start or
that changed the tree, interrupted). A --report path that git shows is an argument error: 2, no report.

It never edits, reverts, stages or commits anything. A pass in chunk or change mode is recorded in the
git folder, where commit_gate.py compares it with the files at the commit. Stdlib only. The shared rules for the
skills that run it are in `phiwer/references/guardrails.md`.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import posixpath
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

CONFIG_PATH = ".claude/guardrails.json"
PROJECT_CONFIG_PATH = ".claude/workflow/project-config.json"
DEFAULT_SPEC_DIR = "docs/specs"
DEFAULT_FREE_PATHS = (DEFAULT_SPEC_DIR + "/**",)
RECORD_NAME = "phiwer-guardrails-pass.json"
DROPPED_PREFIXES = (".claude/workflow/", ".claude/worktrees/")
GIT_TIMEOUT = 60
DEFAULT_TIMEOUT_SEC = 600
DEFAULT_MAX_ATTEMPTS = 3
TAIL_LINES = 150
TAIL_CHARS = 12000
SUMMARY_MAX_LINES = 30
SUMMARY_MAX_PATH_LINES = 15
NOT_STARTED_TAIL = 20
FAILURE_ORDER = ["unexpected-commit", "doc-edited", "protected", "shrink-only", "grow-only",
                 "scope", "check"]
REWRITE_MARK = "may change existing tests"

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-docs.py")
_spec = importlib.util.spec_from_file_location("check_docs", _path)
docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(docs)


class GuardrailError(Exception):
    """The script cannot give a verdict: exit 2 with an error report."""

    def __init__(self, message, extra=None):
        super().__init__(message)
        self.message = message
        self.extra = extra or {}


class Interrupted(Exception):
    """SIGTERM or SIGINT arrived."""


def glob_match(pattern, path):
    """Match a repo-relative '/'-separated path against a guardrail glob, anchored at both ends,
    case-sensitively. '**/' is zero or more whole directories, any other '**' is any characters
    including '/', '*' is any characters except '/', '?' is one character except '/', and
    everything else is literal."""
    pattern = pattern.replace("\\", "/")
    parts = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            parts.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            parts.append(".*")
            i += 2
        elif pattern[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    return re.fullmatch("".join(parts), path, re.DOTALL) is not None


# --- git -----------------------------------------------------------------------------------

def git(args, cwd, check=True):
    """Run git with a timeout; return the CompletedProcess with bytes output."""
    try:
        result = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise GuardrailError(f"git {' '.join(args)} timed out after {GIT_TIMEOUT}s")
    except OSError as exc:
        raise GuardrailError(f"git could not be run: {exc}")
    if check and result.returncode != 0:
        err = result.stderr.decode("utf-8", "replace").strip()
        raise GuardrailError(f"git {' '.join(args)} failed: {err}")
    return result


def git_text(args, cwd):
    return git(args, cwd).stdout.decode("utf-8", "surrogateescape").strip()


def show_from_commit(root, rev, path, what):
    result = git(["show", f"{rev}:{path}"], root, check=False)
    if result.returncode != 0:
        raise GuardrailError(f"{what} {path} not found in commit {rev}")
    try:
        return result.stdout.decode("utf-8")
    except UnicodeDecodeError:
        raise GuardrailError(f"{what} {path} in commit {rev} is not UTF-8")


def changed_files(root):
    """Changed files from `git status`: {path: status}. A rename counts as the new path (status
    'R') and the old path (status 'D'); a copy as the new path only. Unmerged paths are an
    error. Paths under the dropped prefixes are left out."""
    out = git(["status", "--porcelain=v1", "-z", "--untracked-files=all"], root).stdout
    fields = out.split(b"\0")
    entries = {}
    i = 0
    while i < len(fields):
        record = fields[i]
        i += 1
        if not record:
            continue
        xy = record[:2].decode("ascii", "replace")
        path = record[3:].decode("utf-8", "surrogateescape")
        if "U" in xy or xy in ("AA", "DD"):
            raise GuardrailError(f"unmerged path in the working tree: {path}")
        if "R" in xy or "C" in xy:
            old = fields[i].decode("utf-8", "surrogateescape") if i < len(fields) else ""
            i += 1
            entries[path] = "R" if "R" in xy else "C"
            if "R" in xy and old:
                entries.setdefault(old, "D")
            continue
        if xy == "??":
            entries[path] = "??"
        elif "D" in xy:
            entries[path] = "D"
        else:
            entries[path] = "M"
    return {p: s for p, s in entries.items() if not p.startswith(DROPPED_PREFIXES)}


def judged_files(root):
    """changed_files() for a mode that names them all in its report, which has to be UTF-8."""
    files = changed_files(root)
    for path in sorted(files):
        try:
            path.encode("utf-8")
        except UnicodeEncodeError:
            shown = path.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
            raise GuardrailError(f"file name is not UTF-8: {shown} (rename it, or let git ignore it)")
    return files


def file_digest(root, path):
    full = os.path.join(root, path)
    if os.path.islink(full):
        return "link:" + os.readlink(full)
    if os.path.isfile(full):
        digest = hashlib.sha256()
        with open(full, "rb") as handle:
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
        return digest.hexdigest()
    if os.path.isdir(full):
        return "dir"
    return None


def tree_snapshot(root, shrink_only):
    """{path: digest} for every changed file not matching shrinkOnlyPaths."""
    files = changed_files(root)
    return {p: file_digest(root, p) for p in sorted(files)
            if not any(glob_match(g, p) for g in shrink_only)}


# --- config --------------------------------------------------------------------------------

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _string_list(config, key, default=()):
    value = config.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise GuardrailError(f"invalid config: {key} must be a list of strings")
    return value


def load_config(root, rev):
    text = show_from_commit(root, rev, CONFIG_PATH, "config")
    try:
        config = json.loads(text)
    except ValueError as exc:
        raise GuardrailError(f"invalid config: not valid JSON ({exc})")
    if not isinstance(config, dict):
        raise GuardrailError("invalid config: the top level must be an object")
    if not _is_int(config.get("version")) or config.get("version") != 1:
        raise GuardrailError("invalid config: version must be the integer 1")
    checks = config.get("checks")
    if not isinstance(checks, list):
        raise GuardrailError("invalid config: checks must be a list")
    seen = set()
    parsed = []
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            raise GuardrailError(f"invalid config: checks[{index}] must be an object")
        cid = check.get("id")
        if not isinstance(cid, str) or not cid:
            raise GuardrailError(f"invalid config: checks[{index}].id must be a non-empty string")
        if cid in seen:
            raise GuardrailError(f"invalid config: duplicate check id {cid}")
        seen.add(cid)
        run = check.get("run")
        if not isinstance(run, str) or not run:
            raise GuardrailError(f"invalid config: check {cid}: run must be a non-empty string")
        timeout = check.get("timeoutSec", DEFAULT_TIMEOUT_SEC)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise GuardrailError(f"invalid config: check {cid}: timeoutSec must be a number > 0")
        rules = check.get("rules", [])
        if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
            raise GuardrailError(f"invalid config: check {cid}: rules must be a list of strings")
        parsed.append({"id": cid, "run": run, "timeoutSec": timeout, "rules": rules})
    max_attempts = config.get("maxAttempts", DEFAULT_MAX_ATTEMPTS)
    if not _is_int(max_attempts) or max_attempts < 1:
        raise GuardrailError("invalid config: maxAttempts must be an integer >= 1")
    return {
        "checks": parsed,
        "maxAttempts": max_attempts,
        "protectedPaths": _string_list(config, "protectedPaths"),
        "shrinkOnlyPaths": _string_list(config, "shrinkOnlyPaths"),
        "growOnlyPaths": _string_list(config, "growOnlyPaths"),
        "ruleFiles": _string_list(config, "ruleFiles"),
        "freePaths": _string_list(config, "freePaths", DEFAULT_FREE_PATHS),
    }


# --- the record of a pass ------------------------------------------------------------------

def _inside_repo(value):
    """A path from project-config.json in its plain form, or None when it can't be used."""
    if not isinstance(value, str) or not value or os.path.isabs(value):
        return None
    path = posixpath.normpath(value.replace(os.sep, "/"))
    return None if path in (".", "..") or path.startswith("../") else path


def spec_dir(root):
    """The folder of the specs, which says nothing about what needs a pass. A worktree without a
    project-config.json of its own uses the one of the main checkout."""
    common = os.path.join(root, git_text(["rev-parse", "--git-common-dir"], root))
    data = {}
    for folder in (root, os.path.dirname(os.path.normpath(common))):
        path = os.path.join(folder, PROJECT_CONFIG_PATH)
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                pass
            break
    if not isinstance(data, dict):
        data = {}
    return _inside_repo(data.get("specDir")) or DEFAULT_SPEC_DIR


def guarded_globs(config):
    return config["protectedPaths"] + config["shrinkOnlyPaths"] + config["growOnlyPaths"]


def is_free(path, config):
    """Whether a changed file needs no pass: one under freePaths. A file that the guardrails protect
    always needs one."""
    if path == CONFIG_PATH or not any(glob_match(g, path) for g in config["freePaths"]):
        return False
    return not any(glob_match(g, path) for g in guarded_globs(config))


def _commit_digest(root, path):
    """What a commit would take of a changed file: its content and executable bit, or the commit of
    a submodule."""
    full = os.path.join(root, path)
    if os.path.isdir(full) and not os.path.islink(full):
        if os.path.exists(os.path.join(full, ".git")):
            head = git(["rev-parse", "HEAD"], full, check=False).stdout.decode("ascii", "replace")
            return ["commit", head.strip()]
        return ["dir"]
    executable = os.path.isfile(full) and bool(os.stat(full).st_mode & 0o100)
    return [file_digest(root, path), executable]


def commit_state(root, every=False):
    """A digest of HEAD and of every changed file that is not free, or with `every` of the free ones
    too. None when there is no such file. It does not depend on what is staged."""
    config = load_config(root, "HEAD")
    files = [p for p in sorted(changed_files(root)) if every or not is_free(p, config)]
    if not files:
        return None
    state = [git_text(["rev-parse", "HEAD"], root), [[p, _commit_digest(root, p)] for p in files]]
    return hashlib.sha256(json.dumps(state).encode("ascii")).hexdigest()


def record_path(root):
    return os.path.join(root, git_text(["rev-parse", "--git-path", RECORD_NAME], root))


def remove_record(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        print(f"guardrails: could not remove the earlier pass {path}: {exc}", file=sys.stderr)


def doc_ticket(text):
    """The ticket ID in the doc's frontmatter, in upper case, or None. Reads it as ticket.py does."""
    head = re.match(r"\ufeff?---\n(.*?)\n---\n", text.replace("\r\n", "\n"), re.S)
    found = re.search(r"^ticket:(.*)$", head.group(1), re.M) if head else None
    value = re.sub(r"(^|\s+)#.*$", "", found.group(1).strip()).strip("\"'") if found else ""
    return value.upper() or None


def make_record(root, report):
    """The record of a pass, or None when nothing changed. `state` covers the files that need a pass,
    and is None when there are none; `all` covers every changed file. `ask` holds the files that failed
    if neither the doc nor --allow let them change: the user is asked about them at the commit. A pass
    of chunk mode also names its ticket and chunk."""
    everything = commit_state(root, every=True)
    if everything is None:
        return None
    failures, _ = judge_paths(root, changed_files(root), None, [], "all", load_config(root, "HEAD"), set())
    ask = sorted({f["path"] for f in failures if f["kind"] in ("protected", "grow-only")})
    record = {"version": 1, "state": commit_state(root), "all": everything, "mode": report["mode"],
              "ask": ask}
    if report["mode"] == "chunk":
        doc_text = show_from_commit(root, report["base"], report["doc"], "doc")
        record.update({"ticket": doc_ticket(doc_text), "chunk": report["chunk"]})
    return record


def write_record(path, record):
    """Written beside its place and then moved, so that a record is there in full or not at all."""
    try:
        with open(path + ".tmp", "w", encoding="ascii") as handle:
            json.dump(record, handle)
        os.replace(path + ".tmp", path)
    except OSError as exc:
        print(f"guardrails: could not record the pass in {path}: {exc}", file=sys.stderr)


# --- Chunks table --------------------------------------------------------------------------

def _cells(line):
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [c.strip() for c in body.split("|")]


def _invalid_token(token):
    if not token:
        return "empty token"
    if token.startswith("/"):
        return "starts with /"
    if "\\" in token:
        return "contains a backslash"
    if re.search(r"\s", token):
        return "contains whitespace"
    if ".." in token.split("/"):
        return "contains a .. segment"
    if token == CONFIG_PATH:
        return f"names {CONFIG_PATH}, which can never be authorized"
    return None


def parse_implementation_table(text):
    """Rows of the table under `## Chunks` as [(chunk, [token, ...]), ...]. Raises GuardrailError
    on a missing table, a bad Chunk cell, a File cell without a token or an invalid token."""
    return [(chunk, tokens) for chunk, tokens, _ in _table_rows(text)]


def parse_rewrites(text):
    """{(chunk, path)} for the files whose existing lines may change or go although they match
    growOnlyPaths: literal paths in rows that carry REWRITE_MARK after the File cell."""
    return {(chunk, token) for chunk, tokens, rest in _table_rows(text)
            if REWRITE_MARK in rest.lower() for token in tokens if _is_literal(token)}


def chunks_section(text):
    """The Chunks section of a doc without its code blocks, or None. A heading in a code block is none."""
    found = next((body for name, body in docs.parts(text, "##") if name == "Chunks"), None)
    return None if found is None else docs.without_code(found)


def _table_rows(text):
    section = chunks_section(text)
    if section is None:
        raise GuardrailError("doc has no '## Chunks' section")
    lines = section.splitlines()
    index = 0
    table = None
    while index < len(lines):
        if lines[index].lstrip().startswith("|"):
            block = []
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                block.append(lines[index])
                index += 1
            header = _cells(block[0])
            if len(header) >= 2 and header[0].lower() == "chunk" and header[1].lower() == "file":
                table = block
                break
        else:
            index += 1
    if table is None:
        raise GuardrailError("no table with 'Chunk' and 'File' columns under '## Chunks'")
    rows = []
    for line in table[1:]:
        cells = _cells(line)
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c) and any(cells):
            continue  # separator row
        if len(cells) < 2:
            raise GuardrailError(f"Chunks table row has fewer than two cells: {line.strip()}")
        if not re.fullmatch(r"\d+", cells[0]):
            raise GuardrailError(f"Chunks table: Chunk cell is not one integer: '{cells[0]}'")
        tokens = re.findall(r"`([^`]*)`", cells[1])
        if not tokens:
            raise GuardrailError(f"Chunks table: chunk {int(cells[0])} has a File cell "
                                 f"without a backticked path: '{cells[1]}'")
        for token in tokens:
            reason = _invalid_token(token)
            if reason:
                raise GuardrailError(f"Chunks table: chunk {int(cells[0])}: invalid "
                                     f"token '{token}' ({reason})")
        rows.append((int(cells[0]), tokens, " | ".join(cells[2:])))
    return rows


def _is_literal(token):
    return "*" not in token and "?" not in token


# --- checks --------------------------------------------------------------------------------

_current_proc = None


def select_shell():
    configured = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if configured:
        return configured
    found = shutil.which("bash")
    return found if found else "platform"


def _kill_group(proc):
    """Kill the check's whole process group (its leader may already be gone)."""
    if proc is None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=GIT_TIMEOUT)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass


def _tail(data):
    text = data.decode("utf-8", "replace")
    lines = text.splitlines()[-TAIL_LINES:]
    return "\n".join(lines)[-TAIL_CHARS:]


def run_check(check, root, shell):
    """Run one check; returns (run_entry, failure_or_None). Raises GuardrailError when the
    command could not be started."""
    global _current_proc
    kwargs = {"cwd": root, "stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    fd, out_path = tempfile.mkstemp(prefix="guardrail-", suffix=".log")
    timed_out = False
    started = time.monotonic()
    try:
        with os.fdopen(fd, "wb") as out:
            try:
                if shell == "platform":
                    proc = subprocess.Popen(check["run"], shell=True, stdout=out, **kwargs)
                else:
                    proc = subprocess.Popen([shell, "-c", check["run"]], stdout=out, **kwargs)
            except OSError as exc:
                raise GuardrailError(f"check {check['id']} could not be started: {exc}")
            _current_proc = proc
            try:
                proc.wait(timeout=check["timeoutSec"])
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_group(proc)
                proc.wait()
            _current_proc = None
        seconds = round(time.monotonic() - started, 1)
        with open(out_path, "rb") as handle:
            output = handle.read()
    finally:
        _current_proc = None
        try:
            os.unlink(out_path)
        except OSError:
            pass
    tail = _tail(output)
    if timed_out:
        return ({"id": check["id"], "exit": None, "seconds": seconds},
                {"kind": "check", "id": check["id"], "exit": None, "timedOut": True,
                 "outputTail": tail})
    code = proc.returncode
    if code == 0:
        return {"id": check["id"], "exit": 0, "seconds": seconds}, None
    if shell != "platform" and code in (126, 127):
        last = "\n".join(tail.splitlines()[-NOT_STARTED_TAIL:])
        raise GuardrailError(f"check {check['id']} could not be started (exit {code}):\n{last}")
    return ({"id": check["id"], "exit": code, "seconds": seconds},
            {"kind": "check", "id": check["id"], "exit": code, "timedOut": False,
             "outputTail": tail})


def run_checks(config, root, shell):
    """Steps 7 and 8: run the checks in order, stop at the first failure, then verify that the
    checks did not change the tree. Returns (checks_run, failures)."""
    shrink_only = config["shrinkOnlyPaths"]
    before = tree_snapshot(root, shrink_only)
    checks_run = []
    failures = []
    for check in config["checks"]:
        entry, failure = run_check(check, root, shell)
        checks_run.append(entry)
        if failure:
            failures.append(failure)
            break
    after = tree_snapshot(root, shrink_only)
    differing = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p)
                       or (p in before) != (p in after))
    if differing:
        raise GuardrailError("check-changed-tree",
                             {"changedByChecks": differing, "checksRun": checks_run})
    failures.extend(shrink_only_failures(root, changed_files(root), shrink_only))
    return checks_run, failures


# --- path steps ----------------------------------------------------------------------------

def _count_lines(full):
    try:
        with open(full, "rb") as handle:
            return len(handle.read().decode("utf-8").splitlines())
    except (UnicodeDecodeError, OSError):
        return None


def _diff(root, path, *options):
    return git(["diff", *options, "--no-renames", "--no-ext-diff", "--no-textconv", "--no-color", "HEAD",
                "--", f":(literal){path}"], root).stdout


def _numstat(root, path):
    """(added, removed) lines of a tracked path against HEAD, or None for a binary change."""
    out = _diff(root, path, "--numstat").decode("utf-8", "surrogateescape")
    added = removed = 0
    for line in out.splitlines():
        first, second = line.split("\t", 2)[:2]
        if first == "-":
            return None
        added += int(first)
        removed += int(second)
    return added, removed


def _last_line_kept(root, path):
    """Whether git counts the last line as removed only because it had no newline and now has one."""
    lines = _diff(root, path, "-U0").split(b"\n")
    for index, line in enumerate(lines[1:], 1):
        if line.startswith(b"\\ ") and lines[index - 1].startswith(b"-"):
            kept = b"+" + lines[index - 1][1:]
            return any(new in (kept, kept + b"\r") for new in lines[index + 1:])
    return False


def grow_only_failures(root, files, grow_only, shrink_only, rewrites):
    """A new file and added lines pass. A deleted (or renamed) file, a removed or changed line and
    a binary change fail, unless the doc lets that file's existing lines change."""
    failures = []
    for path in sorted(files):
        if path in rewrites or not any(glob_match(g, path) for g in grow_only) \
                or any(glob_match(g, path) for g in shrink_only):
            continue
        # A new file gives (0, 0). One taken out of the index and written again gives its old lines.
        counts = _numstat(root, path)
        if counts and counts[1] > 0 and _last_line_kept(root, path):
            counts = (counts[0] - 1, counts[1] - 1)
        if files[path] == "D" or counts is None or counts[1] > 0:
            failures.append({"kind": "grow-only", "path": path, "deleted": files[path] == "D",
                             "removedLines": None if counts is None else counts[1]})
    return failures


def shrink_only_failures(root, files, shrink_only):
    failures = []
    for path in sorted(files):
        status = files[path]
        if not any(glob_match(g, path) for g in shrink_only):
            continue
        if status == "D":
            continue
        if status == "??":
            failures.append({"kind": "shrink-only", "path": path,
                             "addedLines": _count_lines(os.path.join(root, path))})
            continue
        counts = _numstat(root, path)
        if counts is None or counts[0] > 0:
            failures.append({"kind": "shrink-only", "path": path,
                             "addedLines": None if counts is None else counts[0]})
    return failures


def judge_paths(root, files, doc, rows, chunk, config, rewrites):
    """Steps 3-6. Returns (failures, authorized_protected)."""
    failures = []
    authorized = []
    if doc in files:
        failures.append({"kind": "doc-edited", "path": doc})
    judged = {p: s for p, s in files.items() if p != doc}
    scope_rows = [tokens for number, tokens in rows if chunk == "all" or number == chunk]
    tokens = [t for row in scope_rows for t in row]
    literals = {t for t in tokens if _is_literal(t)}
    protected = config["protectedPaths"]
    shrink_only = config["shrinkOnlyPaths"]
    for path in sorted(judged):
        is_shrink = any(glob_match(g, path) for g in shrink_only)
        if path == CONFIG_PATH:
            failures.append({"kind": "protected", "path": path})
        elif not is_shrink and any(glob_match(g, path) for g in protected):
            if path in literals:
                authorized.append(path)
            else:
                failures.append({"kind": "protected", "path": path})
    failures.extend(shrink_only_failures(root, judged, shrink_only))
    allowed = {path for number, path in rewrites if chunk == "all" or number == chunk}
    failures.extend(grow_only_failures(root, judged, config["growOnlyPaths"], shrink_only, allowed))
    for path in sorted(judged):
        if any(glob_match(g, path) for g in shrink_only):
            continue
        if not any(glob_match(t, path) for t in tokens):
            failures.append({"kind": "scope", "path": path})
    return failures, authorized


def sort_failures(failures):
    return sorted(failures, key=lambda f: (FAILURE_ORDER.index(f["kind"]), f.get("path", ""),
                                           f.get("id", "")))


# --- report and summary --------------------------------------------------------------------

def shown_by_git(root, path):
    """Whether a file at this path would be in `git status`, and so change the tree that is judged."""
    full = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    rel = os.path.relpath(full, root).replace(os.sep, "/")
    if rel.startswith(("../", ".git/") + DROPPED_PREFIXES) or os.path.isabs(rel):
        return False
    return git(["check-ignore", "-q", "--", rel], root, check=False).returncode != 0


def write_report(path, report):
    """A name that is not UTF-8, which only a check can bring in here, is written as a JSON escape."""
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8", errors="backslashreplace") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    except OSError as exc:
        print(f"guardrails: could not write report {path}: {exc}", file=sys.stderr)


def _label(mode, chunk, attempt):
    if mode == "chunk":
        return f"(chunk {chunk}, attempt {attempt})"
    return f"({mode})"


def _seconds_text(value):
    return f"{int(value)}s" if float(value).is_integer() else f"{value}s"


def summary_lines(report, report_path, label, timeouts):
    """At most SUMMARY_MAX_LINES lines; the report line is always last."""
    result = report["result"]
    head = f"guardrails: {'PASS' if result == 'pass' else 'FAIL' if result == 'fail' else 'ERROR'} {label}"
    lines = [head]
    budget = SUMMARY_MAX_LINES - 2  # header and report line
    if result == "error":
        lines.extend(report["error"].splitlines()[:budget] or [""])
        changed = [f"changed by checks: {p}" for p in report.get("changedByChecks", [])]
        room = SUMMARY_MAX_LINES - 1 - len(lines)
        if len(changed) > room:
            changed = changed[:room - 1] + [f"… and {len(changed) - (room - 1)} more"]
        lines.extend(changed)
    elif report["mode"] == "preflight":
        groups = ([f"authorized protected: chunk {e['chunk']}: {e['path']}"
                   for e in report["authorizedProtected"]]
                  + [f"existing tests may change: chunk {e['chunk']}: {e['path']}"
                     for e in report["authorizedRewrites"]]
                  + [f"warning: chunk {e['chunk']}: {e['path']} names no file in the repo root"
                     for e in report["warnings"]]
                  + [f"dirty: {p}" for p in report["dirtyFiles"]])
        if len(groups) > budget:
            lines.extend(groups[:budget - 1])
            lines.append(f"… and {len(groups) - (budget - 1)} more")
        else:
            lines.extend(groups)
    else:
        path_lines = []
        check_failure = None
        for failure in report.get("failures", []):
            kind = failure["kind"]
            if kind == "unexpected-commit":
                lines.append(f"unexpected-commit: HEAD is {failure['head']}, not the base")
            elif kind == "check":
                check_failure = failure
            elif kind == "shrink-only":
                added = failure["addedLines"]
                extra = "binary or undecodable" if added is None else f"+{added} lines"
                path_lines.append(f"shrink-only: {failure['path']} ({extra})")
            elif kind == "grow-only":
                removed = failure["removedLines"]
                extra = ("deleted" if failure["deleted"] else "binary" if removed is None
                         else f"-{removed} lines")
                path_lines.append(f"grow-only: {failure['path']} ({extra})")
            else:
                path_lines.append(f"{kind}: {failure['path']}")
        if len(path_lines) > SUMMARY_MAX_PATH_LINES:
            more = len(path_lines) - SUMMARY_MAX_PATH_LINES
            path_lines = path_lines[:SUMMARY_MAX_PATH_LINES] + [f"… and {more} more"]
        lines.extend(path_lines)
        if check_failure:
            if check_failure["timedOut"]:
                lines.append(f"check {check_failure['id']}: timed out after "
                             f"{_seconds_text(timeouts[check_failure['id']])}")
            else:
                lines.append(f"check {check_failure['id']}: exit {check_failure['exit']}")
            room = SUMMARY_MAX_LINES - 1 - len(lines)
            tail = check_failure["outputTail"].splitlines()
            if room > 0 and tail:
                lines.extend("  " + t for t in tail[-room:])
        if result == "pass":
            lines.append(f"checks passed: {len(report.get('checksRun', []))}")
    lines = lines[:SUMMARY_MAX_LINES - 1]
    lines.append(f"report: {report_path}")
    return lines


# --- modes ---------------------------------------------------------------------------------

def run_chunk_mode(args, root, doc, report):
    resolved = git(["rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}"], root,
                   check=False)
    if resolved.returncode != 0:
        raise GuardrailError(f"--base {args.base} is not a commit")
    base_full = resolved.stdout.decode("ascii", "replace").strip()
    config = load_config(root, base_full)
    doc_text = show_from_commit(root, base_full, doc, "doc")
    rows = parse_implementation_table(doc_text)
    if args.chunk != "all" and not any(number == args.chunk for number, _ in rows):
        raise GuardrailError(f"Chunks table has no rows for chunk {args.chunk}")
    shell = select_shell()
    report.update({"doc": doc, "chunk": str(args.chunk), "attempt": args.attempt,
                   "base": base_full, "shell": shell, "result": "pass", "changedFiles": [],
                   "authorizedProtected": [], "failures": [], "checksRun": []})
    head = git_text(["rev-parse", "HEAD"], root)
    if head != base_full:
        report["result"] = "fail"
        report["failures"] = [{"kind": "unexpected-commit", "head": head}]
        return config
    files = judged_files(root)
    report["changedFiles"] = sorted(files)
    failures, authorized = judge_paths(root, files, doc, rows, args.chunk, config,
                                       parse_rewrites(doc_text))
    report["authorizedProtected"] = sorted(authorized)
    if not failures:
        checks_run, failures = run_checks(config, root, shell)
        report["checksRun"] = checks_run
    report["failures"] = sort_failures(failures)
    report["result"] = "fail" if failures else "pass"
    return config


def run_change_mode(args, root, report):
    """A change without a design doc: like chunk mode, but nothing says which files belong to it, so
    there is no scope. Only --allow lets a protected file or an existing test change."""
    resolved = git(["rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}"], root, check=False)
    if resolved.returncode != 0:
        raise GuardrailError(f"--base {args.base} is not a commit")
    base_full = resolved.stdout.decode("ascii", "replace").strip()
    config = load_config(root, base_full)
    shell = select_shell()
    report.update({"base": base_full, "shell": shell, "result": "pass", "changedFiles": [],
                   "authorizedProtected": [], "failures": [], "checksRun": []})
    head = git_text(["rev-parse", "HEAD"], root)
    if head != base_full:
        report["result"] = "fail"
        report["failures"] = [{"kind": "unexpected-commit", "head": head}]
        return config
    files = judged_files(root)
    report["changedFiles"] = sorted(files)
    allow = args.allow or []
    failures, authorized = judge_paths(root, files, None, [(0, allow)], "all", config,
                                       {(0, path) for path in allow})
    failures = [f for f in failures if f["kind"] != "scope"]
    report["authorizedProtected"] = sorted(authorized)
    if not failures:
        checks_run, failures = run_checks(config, root, shell)
        report["checksRun"] = checks_run
    report["failures"] = sort_failures(failures)
    report["result"] = "fail" if failures else "pass"
    return config


def run_all_mode(root, report):
    config = load_config(root, "HEAD")
    shell = select_shell()
    report.update({"shell": shell, "result": "pass", "failures": [], "checksRun": []})
    checks_run, failures = run_checks(config, root, shell)
    report["checksRun"] = checks_run
    report["failures"] = sort_failures(failures)
    report["result"] = "fail" if failures else "pass"
    return config


def run_preflight_mode(root, doc, report):
    config = load_config(root, "HEAD")
    doc_text = show_from_commit(root, "HEAD", doc, "doc")
    rows = parse_implementation_table(doc_text)
    authorized = set()
    warnings = set()
    for number, tokens in rows:
        for token in tokens:
            if _is_literal(token) and any(glob_match(g, token) for g in config["protectedPaths"]):
                authorized.add((number, token))
            if "/" not in token and _is_literal(token) and \
                    not os.path.isfile(os.path.join(root, token)):
                warnings.add((number, token))
    report.update({
        "doc": doc, "result": "pass",
        "authorizedProtected": [{"chunk": c, "path": p} for c, p in sorted(authorized)],
        "authorizedRewrites": [
            {"chunk": c, "path": p} for c, p in sorted(parse_rewrites(doc_text))
            if any(glob_match(g, p) for g in config["growOnlyPaths"])],
        "warnings": [{"chunk": c, "path": p} for c, p in sorted(warnings)],
        "dirtyFiles": sorted(judged_files(root)),
    })
    return config


# --- main ----------------------------------------------------------------------------------

def _chunk_arg(value):
    if value == "all":
        return value
    if re.fullmatch(r"\d+", value):
        return int(value)
    raise argparse.ArgumentTypeError("must be a chunk number or 'all'")


def _positive_int(value):
    if re.fullmatch(r"\d+", value) and int(value) >= 1:
        return int(value)
    raise argparse.ArgumentTypeError("must be an integer >= 1")


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Run the deterministic guardrails for a chunk.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--chunk", type=_chunk_arg, help="chunk number, or 'all' for every chunk's rows")
    mode.add_argument("--all", action="store_true", help="run only the checks")
    mode.add_argument("--change", action="store_true",
                      help="judge the uncommitted change of a small ticket, which has no design doc")
    mode.add_argument("--preflight", action="store_true",
                      help="validate config and table, list authorized protected paths and dirty files")
    parser.add_argument("--doc", help="design doc path")
    parser.add_argument("--base", help="commit recorded before the implementer dispatch")
    parser.add_argument("--attempt", type=_positive_int, help="attempt number, copied into the report")
    parser.add_argument("--allow", action="append", metavar="PATH",
                        help="with --change: a protected file or existing test that the user lets change")
    parser.add_argument("--report", required=True, help="JSON report path")
    args = parser.parse_args(argv)
    if args.allow and not args.change:
        parser.error("--allow needs --change")
    if args.change:
        if args.base is None:
            parser.error("--change requires --base")
        if args.doc is not None or args.attempt is not None:
            parser.error("--change takes no --doc or --attempt")
    elif args.chunk is not None:
        missing = [name for name in ("doc", "base", "attempt") if getattr(args, name) is None]
        if missing:
            parser.error("--chunk requires " + ", ".join("--" + m for m in missing))
    elif args.all:
        extra = [name for name in ("doc", "base", "attempt") if getattr(args, name) is not None]
        if extra:
            parser.error("--all takes no " + ", ".join("--" + e for e in extra))
    else:
        if args.doc is None:
            parser.error("--preflight requires --doc")
        extra = [name for name in ("base", "attempt") if getattr(args, name) is not None]
        if extra:
            parser.error("--preflight takes no " + ", ".join("--" + e for e in extra))
    return args


def _on_signal(signum, frame):
    _kill_group(_current_proc)
    raise Interrupted()


def main(argv=None):
    args = parse_args(argv)
    mode = ("chunk" if args.chunk is not None else "change" if args.change else "all" if args.all
            else "preflight")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    start_dir = os.getcwd()
    report_path = os.path.join(start_dir, args.report)
    try:
        shown = shown_by_git(os.path.realpath(git_text(["rev-parse", "--show-toplevel"], start_dir)), report_path)
    except GuardrailError:
        shown = False  # the run below says what is wrong with git
    if shown:
        print(f"guardrails: ERROR --report {args.report} is a path that git shows, so the report would change the "
              "tree that it is about: use one under .claude/workflow/", file=sys.stderr)
        return 2
    try:
        if os.path.lexists(report_path):
            os.remove(report_path)
    except OSError:
        pass
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    report = {"version": 1, "mode": mode}
    label = _label(mode, args.chunk, args.attempt)
    timeouts = {}
    record = None
    try:
        try:
            root = git_text(["rev-parse", "--show-toplevel"], start_dir)
        except GuardrailError:
            raise GuardrailError("not a git repository")
        root = os.path.realpath(root)
        if mode in ("chunk", "change"):
            pass_path = record_path(root)
            remove_record(pass_path)
        doc = None
        if args.doc is not None:
            doc_abs = os.path.realpath(os.path.join(start_dir, args.doc))
            rel = os.path.relpath(doc_abs, root)
            if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
                raise GuardrailError(f"--doc {args.doc} is outside the repository")
            doc = rel.replace(os.sep, "/")
        if mode == "chunk":
            config = run_chunk_mode(args, root, doc, report)
        elif mode == "change":
            config = run_change_mode(args, root, report)
        elif mode == "all":
            config = run_all_mode(root, report)
        else:
            config = run_preflight_mode(root, doc, report)
        timeouts = {c["id"]: c["timeoutSec"] for c in config["checks"]}
        code = 0 if report["result"] == "pass" else 1
        if code == 0 and mode in ("chunk", "change"):
            try:
                record = make_record(root, report)
            except (GuardrailError, OSError) as exc:
                print(f"guardrails: could not record the pass: {exc}", file=sys.stderr)
    except Interrupted:
        report = {"version": 1, "mode": mode, "result": "error", "error": "interrupted"}
        code = 2
    except GuardrailError as exc:
        report = {"version": 1, "mode": mode, "result": "error", "error": exc.message}
        report.update(exc.extra)
        code = 2
    except OSError as exc:
        report = {"version": 1, "mode": mode, "result": "error", "error": f"a file could not be used: {exc}"}
        code = 2
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    write_report(report_path, report)
    if code == 0 and record:
        write_record(pass_path, record)
    for line in summary_lines(report, args.report, label, timeouts):
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
