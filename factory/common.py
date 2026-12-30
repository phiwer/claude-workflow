"""Shared helpers: errors, JSON files, schema validation, git and processes. Stdlib only."""
import datetime
import importlib.metadata
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# An install has the plugin's scripts and references that it uses beside the code; a checkout has them in
# the plugin.
SCRIPTS = os.path.join(HERE, "scripts")
if not os.path.isdir(SCRIPTS):
    SCRIPTS = os.path.join(os.path.dirname(HERE), "phiwer", "scripts")
REFERENCES = os.path.join(HERE, "references")
if not os.path.isdir(REFERENCES):
    REFERENCES = os.path.join(os.path.dirname(HERE), "phiwer", "references")
GUARDRAILS_SCRIPT = os.path.join(SCRIPTS, "run-guardrails.py")


def identity():
    """What is running: "0.1.0 (a1b2c3d4e5)", "0.1.0 (checkout)", or just "0.1.0"."""
    from . import __version__
    if not os.path.isdir(os.path.join(HERE, "scripts")):
        return f"{__version__} (checkout)"
    try:
        text = importlib.metadata.distribution("phiwer-factory").read_text("direct_url.json")
        commit = json.loads(text)["vcs_info"]["commit_id"]
        if isinstance(commit, str) and commit:
            return f"{__version__} ({commit[:10]})"
    except Exception:
        pass
    return __version__


class FactoryError(Exception):
    """The runner cannot go on: bad input, bad config, or a broken environment."""


def load_script(filename):
    """Import a plugin script whose file name has hyphens."""
    name = filename[:-3].replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guardrails = load_script("run-guardrails.py")


# --- files ---------------------------------------------------------------------------------

def read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise FactoryError(f"cannot read {path}: {exc}")


def write_text(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_json(path):
    try:
        return json.loads(read_text(path))
    except ValueError as exc:
        raise FactoryError(f"{path} is not valid JSON: {exc}")


def write_json(path, data):
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def one_line(text):
    return " ".join(str(text).split())


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def stamp():
    """A sortable UTC folder name, precise enough that two runs never share one."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


# --- JSON Schema (the subset the files in schemas/ use) ------------------------------------

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is_type(value, name):
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES[name])


def schema_errors(value, schema, root=None, path=""):
    """Every violation as 'path: message'; an empty list means valid."""
    root = root or schema
    if "$ref" in schema:
        schema = root["$defs"][schema["$ref"].rsplit("/", 1)[1]]
    where = path or "(top level)"
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(value, name) for name in names):
            return [f"{where}: must be {' or '.join(names)}"]
    if "enum" in schema and not any(value == e and type(value) is type(e) for e in schema["enum"]):
        return [f"{where}: must be one of {', '.join(map(str, schema['enum']))} (is {value!r})"]
    errors = []
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{where}: must not be empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{where}: {value!r} does not match {schema['pattern']}")
    elif _is_type(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: must be at least {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: must be at most {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{where}: must be greater than {schema['exclusiveMinimum']}")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: needs at least {schema['minItems']} item(s)")
        for index, item in enumerate(value):
            errors += schema_errors(item, schema.get("items", {}), root, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: {key} is missing")
        known = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            child = f"{path}.{key}" if path else key
            if key in known:
                errors += schema_errors(item, known[key], root, child)
            elif extra is False:
                errors.append(f"{child}: unknown key")
            elif isinstance(extra, dict):
                errors += schema_errors(item, extra, root, child)
    return errors


def validate(value, schema_name, what):
    errors = schema_errors(value, read_json(os.path.join(HERE, "schemas", schema_name)))
    if errors:
        raise FactoryError(f"{what} is not valid:\n" + "\n".join(f"  - {e}" for e in errors))


# --- git -----------------------------------------------------------------------------------

def git(root, *args, check=True, stdin=None, env=None):
    """Run git; return the CompletedProcess. Commit hooks may be slow, so no short timeout."""
    result = subprocess.run(["git", *args], cwd=root, input=stdin, capture_output=True,
                            text=True, encoding="utf-8", errors="surrogateescape", env=env)
    if check and result.returncode != 0:
        raise FactoryError(f"git {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result


def head(root):
    return git(root, "rev-parse", "HEAD").stdout.strip()


def current_ref(root):
    """The full ref that is checked out, or an empty text when HEAD is detached. Never the short
    form: `--short` gives `heads/<name>` when a tag has the same name."""
    found = git(root, "symbolic-ref", "-q", "HEAD", check=False)
    return found.stdout.strip() if found.returncode == 0 else ""


def lock_path(root):
    """The lock file that a build in `root` holds while it runs."""
    return os.path.join(root, ".factory", "runs", "lock")


def default_branch(root):
    """Its name, or an empty text when there is no telling."""
    found = git(root, "symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False)
    prefix = "refs/remotes/origin/"
    if found.returncode == 0 and found.stdout.strip().startswith(prefix):
        return found.stdout.strip()[len(prefix):]
    for name in ("main", "master"):
        if git(root, "rev-parse", "-q", "--verify", f"refs/heads/{name}", check=False).returncode == 0:
            return name
    return ""


def same_path(a, b):
    """Whether two paths name the same folder, after links and, on Windows, case."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def repo_root(start):
    result = git(start, "rev-parse", "--show-toplevel", check=False)
    if result.returncode != 0:
        raise FactoryError(f"{start} is not in a git repository")
    return os.path.realpath(result.stdout.strip())


def refuse_own_repo(root):
    """Stop when git tracks the running code in the repo that would be built."""
    here = os.path.realpath(HERE)
    found = git(root, "ls-files", "--", here, check=False)
    if found.returncode == 0 and found.stdout.strip():
        raise FactoryError(
            f"this factory runs from {HERE}, inside the repo it would build, so the build could "
            "change the code that is running. Install it and use that one:\n"
            "  uv tool install git+https://github.com/phiwer/claude-workflow")


def changed_files(root):
    try:
        return guardrails.changed_files(root)
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)


def tree_state(root):
    """HEAD plus a digest of every changed file: equal before and after means nothing changed."""
    try:
        return head(root), guardrails.tree_snapshot(root, [])
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)


def commit_paths(root, paths, message):
    """Commit exactly these paths, whatever else is staged."""
    git(root, "reset", "-q")
    git(root, "--literal-pathspecs", "add", "-A", "--", *paths)
    git(root, "commit", "-q", "-F", "-", stdin=message)
    return head(root)


# --- processes -----------------------------------------------------------------------------

def shell_argv(command):
    """Runs a command the way the project's checks are run."""
    shell = guardrails.select_shell()
    if shell != "platform":
        return [shell, "-c", command]
    return ["cmd", "/c", command] if os.name == "nt" else ["sh", "-c", command]


GRACE_SEC = 5


def run_process(argv, cwd, stdin="", timeout=None, env=None):
    """Run a child in its own process group, so that a timeout or Ctrl-C ends its children too. It is
    asked to stop first: run-guardrails.py runs each check in a group of its own, which only it can end.
    Returns (exit code or None on timeout, stdout, stderr)."""
    posix = os.name == "posix"
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", env=env, start_new_session=posix)
    except OSError as exc:
        raise FactoryError(f"cannot start {argv[0]}: {exc}")

    def kill():
        guardrails._kill_group(proc)

    def stop():
        """Ends the group; returns what the child wrote."""
        try:
            if posix:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.communicate(timeout=GRACE_SEC)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            kill()     # also after a second Ctrl-C, and for children that outlive the first one
        try:
            return proc.communicate(timeout=GRACE_SEC)
        except subprocess.TimeoutExpired as exc:     # a detached child still holds the output open
            return tuple(part.decode("utf-8", "replace") if isinstance(part, bytes) else part or ""
                         for part in (exc.output, exc.stderr))

    try:
        out, err = proc.communicate(stdin, timeout=timeout)
        return proc.returncode, out, err
    except subprocess.TimeoutExpired:
        out, err = stop()
        return None, out, err
    except BaseException:
        stop()
        raise


def run_guardrails(root, report, *args):
    """Run run-guardrails.py; return its report. Its own checks carry the timeouts."""
    code, out, err = run_process([sys.executable, GUARDRAILS_SCRIPT, *args, "--report", report], root)
    path = os.path.join(root, report)
    if not os.path.exists(path):
        return {"result": "error", "error": f"no guardrail report (exit {code}): {one_line(err or out)}"}
    return read_json(path)
