#!/usr/bin/env python3
"""Deterministic guardrails for one chunk of a build.

Reads `.claude/guardrails.json` and the design doc's Implementation table from a commit (never
from the working tree), judges the uncommitted change in the working tree (doc untouched,
protected paths, shrink-only paths, scope) and runs the configured check commands. The same
tree, config and check output always give the same verdict. With `--scope`, a JSON file written
by the caller says what the chunk may change, instead of the table.

Usage:
    python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> \
        --attempt <k> --report <path>
    python3 run-guardrails.py --scope <file> --base <sha> --attempt <k> --report <path>
    python3 run-guardrails.py --all [--scope <file>] --report <path>
    python3 run-guardrails.py --preflight --doc <doc> --report <path>

Exit codes: 0 pass, 1 at least one guardrail failed, 2 no verdict (bad config, bad table or
scope file, git error, a check that could not start or that changed the tree, interrupted).

It never edits, reverts, stages or commits anything. Stdlib only. The shared rules for the
skills that run it are in `phiwer/references/guardrails.md`.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

CONFIG_PATH = ".claude/guardrails.json"
DROPPED_PREFIXES = (".claude/workflow/", ".claude/worktrees/")
GIT_TIMEOUT = 60
DEFAULT_TIMEOUT_SEC = 600
DEFAULT_MAX_ATTEMPTS = 3
TAIL_LINES = 150
TAIL_CHARS = 12000
SUMMARY_MAX_LINES = 30
SUMMARY_MAX_PATH_LINES = 15
NOT_STARTED_TAIL = 20
FAILURE_ORDER = ["unexpected-commit", "doc-edited", "protected", "shrink-only", "scope", "missing",
                 "check"]
OPS = ("create", "change", "delete")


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


def _string_list(config, key):
    value = config.get(key, [])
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
        "ruleFiles": _string_list(config, "ruleFiles"),
    }


# --- Implementation table ------------------------------------------------------------------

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
    """Rows of the Implementation table as [(chunk, [token, ...]), ...]. Raises GuardrailError
    on a missing table, a bad Chunk cell, a File cell without a token or an invalid token."""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == "## Implementation":
            start = index + 1
            break
    if start is None:
        raise GuardrailError("doc has no '## Implementation' section")
    index = start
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
        raise GuardrailError("no Implementation table with 'Chunk' and 'File' columns found")
    rows = []
    for line in table[1:]:
        cells = _cells(line)
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c) and any(cells):
            continue  # separator row
        if len(cells) < 2:
            raise GuardrailError(f"Implementation table row has fewer than two cells: {line.strip()}")
        if not re.fullmatch(r"\d+", cells[0]):
            raise GuardrailError(f"Implementation table: Chunk cell is not one integer: '{cells[0]}'")
        tokens = re.findall(r"`([^`]*)`", cells[1])
        if not tokens:
            raise GuardrailError(f"Implementation table: chunk {int(cells[0])} has a File cell "
                                 f"without a backticked path: '{cells[1]}'")
        for token in tokens:
            reason = _invalid_token(token)
            if reason:
                raise GuardrailError(f"Implementation table: chunk {int(cells[0])}: invalid "
                                     f"token '{token}' ({reason})")
        rows.append((int(cells[0]), tokens))
    return rows


def _is_literal(token):
    return "*" not in token and "?" not in token


# --- scope file ----------------------------------------------------------------------------

def load_scope(path, checks_only=False):
    """The scope file, validated. Its extra checks get `extra: True`: one that cannot start is a
    failure of the chunk, not a script error. `checks_only` (--all) reads nothing but those."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise GuardrailError(f"scope file {path} cannot be read: {exc}")

    def require(ok, message):
        if not ok:
            raise GuardrailError(f"invalid scope file {path}: {message}")

    def strings(key):
        value = data.get(key)
        require(isinstance(value, list) and all(isinstance(v, str) for v in value),
                f"{key} must be a list of strings")
        return value

    require(isinstance(data, dict), "the top level must be an object")
    require(_is_int(data.get("version")) and data["version"] == 1, "version must be the integer 1")
    extra = data.get("extraChecks")
    require(isinstance(extra, list), "extraChecks must be a list")
    for index, check in enumerate(extra):
        where = f"extraChecks[{index}]"
        require(isinstance(check, dict), f"{where} must be an object")
        for key in ("id", "run"):
            require(isinstance(check.get(key), str) and check[key],
                    f"{where}.{key} must be a non-empty string")
        timeout = check.get("timeoutSec")
        require(isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and timeout > 0,
                f"{where}.timeoutSec must be a number > 0")
    scope = {"extraChecks": [{"id": c["id"], "run": c["run"], "timeoutSec": c["timeoutSec"],
                              "extra": True} for c in extra]}
    if checks_only:
        return scope
    require(isinstance(data.get("doc"), str) and data["doc"], "doc must be a non-empty string")
    require(_is_int(data.get("chunk")), "chunk must be an integer")
    files = data.get("files")
    require(isinstance(files, list), "files must be a list")
    for index, entry in enumerate(files):
        require(isinstance(entry, dict) and entry.get("op") in OPS
                and isinstance(entry.get("path"), str) and entry["path"],
                f"files[{index}] must have an op ({', '.join(OPS)}) and a path")
    scope.update({"doc": data["doc"], "chunk": data["chunk"],
                  "files": [(f["op"], f["path"]) for f in files],
                  "locked": strings("locked"), "skipChecks": strings("skipChecks")})
    return scope


def what_happened(root, base, files):
    """{path: op} for the changed files. A file that is neither in the base nor on disk (staged,
    then deleted) has no op."""
    out = git(["ls-tree", "-r", "-z", "--name-only", "--full-tree", base], root).stdout
    in_base = set(out.decode("utf-8", "surrogateescape").split("\0"))
    happened = {}
    for path, status in files.items():
        exists = status != "D" and os.path.lexists(os.path.join(root, path))
        if path in in_base:
            happened[path] = "change" if exists else "delete"
        elif exists:
            happened[path] = "create"
    return happened


# --- checks --------------------------------------------------------------------------------

_current_proc = None


def select_shell():
    configured = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if configured:
        return configured
    return (_git_bash() if os.name == "nt" else shutil.which("bash")) or "platform"


def _git_bash():
    """The bash that Git for Windows brings along. It is normally not on PATH, and the bash that is may
    be WSL's: another system, without this one's tools and paths."""
    try:
        folder = os.path.normpath(git_text(["--exec-path"], None))
    except GuardrailError:
        return None
    while True:
        bash = os.path.join(folder, "bin", "bash.exe")
        if os.path.isfile(bash):
            return bash
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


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
    command could not be started, unless the check is an `extra` one. Any exception that ends the
    wait (Ctrl-C included) kills the command's process group."""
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
            try:
                _current_proc = proc
                proc.wait(timeout=check["timeoutSec"])
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_group(proc)
                proc.wait()
            except BaseException:
                _kill_group(proc)
                proc.wait()
                raise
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
    if shell != "platform" and code in (126, 127) and not check.get("extra"):
        last = "\n".join(tail.splitlines()[-NOT_STARTED_TAIL:])
        raise GuardrailError(f"check {check['id']} could not be started (exit {code}):\n{last}")
    return ({"id": check["id"], "exit": code, "seconds": seconds},
            {"kind": "check", "id": check["id"], "exit": code, "timedOut": False,
             "outputTail": tail})


def run_checks(config, root, shell, keep_going=False):
    """Steps 7 and 8: run the checks in order, stop at the first failure (unless keep_going), then
    verify that the checks did not change the tree. Returns (checks_run, failures)."""
    shrink_only = config["shrinkOnlyPaths"]
    before = tree_snapshot(root, shrink_only)
    checks_run = []
    failures = []
    for check in config["checks"]:
        entry, failure = run_check(check, root, shell)
        checks_run.append(entry)
        if failure:
            failures.append(failure)
            if not keep_going:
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
        out = git_text(["diff", "--numstat", "--no-renames", "HEAD", "--", path], root)
        added = 0
        binary = False
        for line in out.splitlines():
            first = line.split("\t", 1)[0]
            if first == "-":
                binary = True
            elif first.isdigit():
                added += int(first)
        if binary:
            failures.append({"kind": "shrink-only", "path": path, "addedLines": None})
        elif added > 0:
            failures.append({"kind": "shrink-only", "path": path, "addedLines": added})
    return failures


def judge_paths(root, files, doc, entries, config, locked=(), happened=None):
    """Steps 3-6. `entries` is what the chunk may change: (op, token) pairs, where op None (the
    Implementation table) allows any change. `happened` is what_happened() and is needed when
    entries have ops. Returns (failures, authorized_protected)."""
    happened = happened or {}
    failures = []
    authorized = []
    if doc in files:
        failures.append({"kind": "doc-edited", "path": doc})
    judged = {p: s for p, s in files.items() if p != doc}
    literals = {token for _, token in entries if _is_literal(token)}
    protected = config["protectedPaths"]
    shrink_only = config["shrinkOnlyPaths"]
    for path in sorted(judged):
        is_shrink = any(glob_match(g, path) for g in shrink_only)
        if path == CONFIG_PATH or any(glob_match(g, path) for g in locked):
            failures.append({"kind": "protected", "path": path})
        elif not is_shrink and any(glob_match(g, path) for g in protected):
            if path in literals:
                authorized.append(path)
            else:
                failures.append({"kind": "protected", "path": path})
    failures.extend(shrink_only_failures(root, judged, shrink_only))
    for path in sorted(judged):
        if any(glob_match(g, path) for g in shrink_only):
            continue
        if not any(op in (None, happened.get(path)) and glob_match(token, path)
                   for op, token in entries):
            failure = {"kind": "scope", "path": path}
            if path in happened:
                failure["op"] = happened[path]
            failures.append(failure)
    for op, token in entries:
        if op in ("create", "delete") and _is_literal(token) and happened.get(token) != op:
            failures.append({"kind": "missing", "path": token, "op": op})
    return failures, authorized


def sort_failures(failures):
    return sorted(failures, key=lambda f: (FAILURE_ORDER.index(f["kind"]), f.get("path", ""),
                                           f.get("id", "")))


# --- report and summary --------------------------------------------------------------------

def write_report(path, report):
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    except OSError as exc:
        print(f"guardrails: could not write report {path}: {exc}", file=sys.stderr)


def _label(mode, chunk, attempt):
    if mode == "chunk":
        return f"(chunk {chunk}, attempt {attempt})"
    return "(all)" if mode == "all" else "(preflight)"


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
        check_failures = []
        for failure in report.get("failures", []):
            kind = failure["kind"]
            if kind == "unexpected-commit":
                lines.append(f"unexpected-commit: HEAD is {failure['head']}, not the base")
            elif kind == "check":
                check_failures.append(failure)
            elif kind == "shrink-only":
                added = failure["addedLines"]
                extra = "binary or undecodable" if added is None else f"+{added} lines"
                path_lines.append(f"shrink-only: {failure['path']} ({extra})")
            else:
                op = f" ({failure['op']})" if "op" in failure else ""
                path_lines.append(f"{kind}: {failure['path']}{op}")
        if len(path_lines) > SUMMARY_MAX_PATH_LINES:
            more = len(path_lines) - SUMMARY_MAX_PATH_LINES
            path_lines = path_lines[:SUMMARY_MAX_PATH_LINES] + [f"… and {more} more"]
        lines.extend(path_lines)
        for index, failure in enumerate(check_failures):
            if failure["timedOut"]:
                lines.append(f"check {failure['id']}: timed out after "
                             f"{_seconds_text(timeouts[failure['id']])}")
            else:
                lines.append(f"check {failure['id']}: exit {failure['exit']}")
            later = len(check_failures) - index - 1  # each keeps room for its own line
            room = (SUMMARY_MAX_LINES - 1 - len(lines) - later) // (later + 1)
            tail = failure["outputTail"].splitlines()
            if room > 0 and tail:
                lines.extend("  " + t for t in tail[-room:])
        if result == "pass":
            lines.append(f"checks passed: {len(report.get('checksRun', []))}")
    lines = lines[:SUMMARY_MAX_LINES - 1]
    lines.append(f"report: {report_path}")
    return lines


# --- modes ---------------------------------------------------------------------------------

def run_chunk_mode(args, root, doc, report, scope=None):
    resolved = git(["rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}"], root,
                   check=False)
    if resolved.returncode != 0:
        raise GuardrailError(f"--base {args.base} is not a commit")
    base_full = resolved.stdout.decode("ascii", "replace").strip()
    config = load_config(root, base_full)
    if scope:
        doc, chunk, entries = scope["doc"], scope["chunk"], scope["files"]
        config["checks"] = [c for c in config["checks"] if c["id"] not in scope["skipChecks"]]
        config["checks"] += scope["extraChecks"]
    else:
        chunk = args.chunk
        rows = parse_implementation_table(show_from_commit(root, base_full, doc, "doc"))
        if chunk != "all" and not any(number == chunk for number, _ in rows):
            raise GuardrailError(f"Implementation table has no rows for chunk {chunk}")
        entries = [(None, token) for number, tokens in rows if chunk in ("all", number)
                   for token in tokens]
    shell = select_shell()
    report.update({"doc": doc, "chunk": str(chunk), "attempt": args.attempt,
                   "base": base_full, "shell": shell, "result": "pass", "changedFiles": [],
                   "authorizedProtected": [], "failures": [], "checksRun": []})
    head = git_text(["rev-parse", "HEAD"], root)
    if head != base_full:
        report["result"] = "fail"
        report["failures"] = [{"kind": "unexpected-commit", "head": head}]
        return config
    files = changed_files(root)
    report["changedFiles"] = sorted(files)
    if scope:
        failures, authorized = judge_paths(root, files, doc, entries, config, scope["locked"],
                                           what_happened(root, base_full, files))
    else:
        failures, authorized = judge_paths(root, files, doc, entries, config)
    report["authorizedProtected"] = sorted(authorized)
    if not failures:
        checks_run, failures = run_checks(config, root, shell)
        report["checksRun"] = checks_run
    report["failures"] = sort_failures(failures)
    report["result"] = "fail" if failures else "pass"
    return config


def run_all_mode(root, report, scope=None):
    """With a scope file: its extra checks too, and every check gets a result."""
    config = load_config(root, "HEAD")
    if scope:
        config["checks"] += scope["extraChecks"]
    shell = select_shell()
    report.update({"shell": shell, "result": "pass", "failures": [], "checksRun": []})
    checks_run, failures = run_checks(config, root, shell, keep_going=scope is not None)
    report["checksRun"] = checks_run
    report["failures"] = sort_failures(failures)
    report["result"] = "fail" if failures else "pass"
    return config


def run_preflight_mode(root, doc, report):
    config = load_config(root, "HEAD")
    rows = parse_implementation_table(show_from_commit(root, "HEAD", doc, "doc"))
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
        "warnings": [{"chunk": c, "path": p} for c, p in sorted(warnings)],
        "dirtyFiles": sorted(changed_files(root)),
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--chunk", type=_chunk_arg, help="chunk number, or 'all' for every chunk's rows")
    mode.add_argument("--all", action="store_true", help="run only the checks")
    mode.add_argument("--preflight", action="store_true",
                      help="validate config and table, list authorized protected paths and dirty files")
    parser.add_argument("--doc", help="design doc path")
    parser.add_argument("--scope", help="JSON file that says what the chunk may change, instead of "
                        "--doc and --chunk; with --all, only its extra checks are used")
    parser.add_argument("--base", help="commit recorded before the implementer dispatch")
    parser.add_argument("--attempt", type=_positive_int, help="attempt number, copied into the report")
    parser.add_argument("--report", required=True, help="JSON report path")
    args = parser.parse_args(argv)
    if args.scope is not None and (args.doc is not None or args.chunk is not None or args.preflight):
        parser.error("--scope takes no --doc, --chunk or --preflight")
    if args.scope is not None and not args.all:
        missing = [name for name in ("base", "attempt") if getattr(args, name) is None]
        if missing:
            parser.error("--scope requires " + ", ".join("--" + m for m in missing))
    elif args.chunk is not None:
        missing = [name for name in ("doc", "base", "attempt") if getattr(args, name) is None]
        if missing:
            parser.error("--chunk requires " + ", ".join("--" + m for m in missing))
    elif args.all:
        extra = [name for name in ("doc", "base", "attempt") if getattr(args, name) is not None]
        if extra:
            parser.error("--all takes no " + ", ".join("--" + e for e in extra))
    elif not args.preflight:
        parser.error("one of --chunk, --scope, --all or --preflight is required")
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
    sys.stdout.reconfigure(encoding="utf-8")     # on Windows a pipe gets the ANSI code page
    args = parse_args(argv)
    mode = "all" if args.all else "preflight" if args.preflight else "chunk"
    start_dir = os.getcwd()
    report_path = os.path.join(start_dir, args.report)
    try:
        if os.path.lexists(report_path):
            os.remove(report_path)
    except OSError:
        pass
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    report = {"version": 1, "mode": mode}
    label = _label(mode, "?" if args.chunk is None else args.chunk, args.attempt)
    timeouts = {}
    try:
        try:
            root = git_text(["rev-parse", "--show-toplevel"], start_dir)
        except GuardrailError:
            raise GuardrailError("not a git repository")
        root = os.path.realpath(root)
        doc = None
        if args.doc is not None:
            doc_abs = os.path.realpath(os.path.join(start_dir, args.doc))
            rel = os.path.relpath(doc_abs, root)
            if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
                raise GuardrailError(f"--doc {args.doc} is outside the repository")
            doc = rel.replace(os.sep, "/")
        scope = None
        if args.scope is not None:
            scope = load_scope(os.path.join(start_dir, args.scope), checks_only=args.all)
        if mode == "chunk":
            if scope:
                label = _label(mode, scope["chunk"], args.attempt)
            config = run_chunk_mode(args, root, doc, report, scope)
        elif mode == "all":
            config = run_all_mode(root, report, scope)
        else:
            config = run_preflight_mode(root, doc, report)
        timeouts = {c["id"]: c["timeoutSec"] for c in config["checks"]}
        code = 0 if report["result"] == "pass" else 1
    except Interrupted:
        report = {"version": 1, "mode": mode, "result": "error", "error": "interrupted"}
        code = 2
    except GuardrailError as exc:
        report = {"version": 1, "mode": mode, "result": "error", "error": exc.message}
        report.update(exc.extra)
        code = 2
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    write_report(report_path, report)
    for line in summary_lines(report, args.report, label, timeouts):
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
