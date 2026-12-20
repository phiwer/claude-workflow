"""Runs one step alone on a fixture repo and grades what it did with code, never with an LLM.

A case is a folder under evals/<step>/<name>: case.json, repo/ and optionally change/ and hidden/.
"""
import contextlib
import glob
import os
import re
import shutil
import sys
import tempfile

from . import approval, workflow
from .common import (HERE, FactoryError, identity, commit_paths, git, one_line, read_json, run_guardrails,
                     run_process, shell_argv, stamp, utc_now, validate, write_json)
from .engine import Run
from .steps import execute, write_scope

CASES = os.path.join(HERE, "evals")


def find(selector, folder=CASES):
    """'all', a step id, or <step>/<case>. Returns [(case id, folder)]."""
    found = []
    for path in sorted(glob.glob(os.path.join(glob.escape(folder), "*", "*", "case.json"))):
        case = os.path.dirname(path)
        name = os.path.relpath(case, folder).replace(os.sep, "/")
        if selector in ("all", name, name.split("/")[0]):
            found.append((name, case))
    if not found:
        raise FactoryError(f"no eval case matches {selector!r} in {folder}")
    return found


@contextlib.contextmanager
def _python3_on_path():
    """The cases call python3. Windows has no such command, nor has a machine where uv brought the
    Python, so it runs the Python that runs the factory."""
    folder, path = tempfile.mkdtemp(prefix="factory-python-"), os.environ["PATH"]
    python = sys.executable.replace(os.sep, "/")
    with open(os.path.join(folder, "python3"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f'#!/bin/sh\nexec "{python}" "$@"\n')
    os.chmod(os.path.join(folder, "python3"), 0o755)
    if os.name == "nt":
        with open(os.path.join(folder, "python3.cmd"), "w", encoding="utf-8") as handle:
            handle.write(f'@"{sys.executable}" %*\n')
    os.environ["PATH"] = folder + os.pathsep + path
    try:
        yield
    finally:
        os.environ["PATH"] = path
        shutil.rmtree(folder, ignore_errors=True)


def _steps(flow):
    return {s["id"]: s for top in flow["steps"] for s in [top] + top.get("steps", []) if "forEach" not in s}


def _prepare(case_dir, case, root):
    shutil.copytree(os.path.join(case_dir, "repo"), root)
    git(root, "init", "-q", "-b", "main")
    for key, value in (("user.name", "factory-eval"), ("user.email", "eval@localhost"),
                       ("commit.gpgsign", "false"), ("core.hooksPath", os.devnull)):
        git(root, "config", key, value)
    commit_paths(root, ["."], "Fixture")
    git(root, "switch", "-q", "-c", "work")
    change = os.path.join(case_dir, "change")
    if os.path.isdir(change):
        shutil.copytree(change, root, dirs_exist_ok=True)
        if case["input"].get("change") == "committed":
            commit_paths(root, ["."], "Change under test")


def _matches(item, wanted):
    for key, expected in wanted.items():
        value = item.get(key) if isinstance(item, dict) else None
        if isinstance(expected, list):
            ok = value in expected
        elif isinstance(expected, str):
            ok = isinstance(value, str) and expected.lower() in value.lower()
        else:
            ok = value == expected
        if not ok:
            return False
    return True


def _grade(grader, result, run, case, case_dir, temp):
    """(passed, detail)"""
    kind, root = grader["type"], run.root
    if kind == "verdict":
        return result["verdict"] == grader["equals"], f"verdict is {result['verdict']}"
    if kind == "output":
        value = result["output"]
        for key in grader["path"].split("."):
            value = value.get(key) if isinstance(value, dict) else None
        if "equals" in grader:
            return value == grader["equals"], f"{grader['path']} is {value!r}"
        items = value if isinstance(value, list) else []
        if "anyMatch" in grader:
            return any(_matches(i, grader["anyMatch"]) for i in items), f"anyMatch over {len(items)} item(s)"
        hits = [i for i in items if _matches(i, grader["noneMatch"])]
        return not hits, f"{len(hits)} unwanted item(s)"
    if kind == "guardrails":
        scope = write_scope(run, ".factory/runs/grade-scope.json", case["input"]["chunk"])
        report = run_guardrails(root, ".factory/runs/grade.json", "--scope", scope,
                                "--base", result["base"], "--attempt", "1")
        kinds = [f"{f['kind']} {f.get('path') or f.get('id') or ''}" for f in report.get("failures", [])]
        return report["result"] == "pass", ", ".join(kinds) or report["result"]
    # Graded on a copy, so that hidden files never reach the worker or the other graders.
    copy = tempfile.mkdtemp(prefix="grade-", dir=temp)
    shutil.copytree(root, copy, dirs_exist_ok=True, symlinks=True)
    hidden = os.path.join(case_dir, "hidden")
    if os.path.isdir(hidden):
        shutil.copytree(hidden, copy, dirs_exist_ok=True)
    code, out, err = run_process(shell_argv(grader["run"]), copy, timeout=300)
    return code == 0, f"exit {code}" + ("" if code == 0 else f": {one_line((out + err)[-300:])}")


def _check_graders(case, name):
    needs = {"verdict": ("equals",), "output": ("path",), "command": ("run",), "guardrails": ()}
    for grader in case["graders"]:
        missing = [k for k in needs[grader["type"]] if k not in grader]
        if grader["type"] == "output" and sum(k in grader for k in ("equals", "anyMatch", "noneMatch")) != 1:
            missing.append("one of equals, anyMatch, noneMatch")
        if grader["type"] == "guardrails" and "chunk" not in case["input"]:
            missing.append("input.chunk")
        if missing:
            raise FactoryError(f"{name}: a {grader['type']} grader needs {', '.join(missing)}")


def run_trial(name, case_dir, flow, config, overrides, keep=None):
    case = read_json(os.path.join(case_dir, "case.json"))
    validate(case, "eval-case.schema.json", f"{name}/case.json")
    _check_graders(case, name)
    step = _steps(flow).get(case["step"])
    if not step:
        raise FactoryError(f"{name}: the workflow has no step {case['step']}")
    temp = tempfile.mkdtemp(prefix="factory-eval-")
    try:
        root = os.path.realpath(os.path.join(temp, "repo"))
        _prepare(case_dir, case, root)
        # No approval and no preflight: a case tests one step.
        run = Run(root, approval.load(root, case["input"]["doc"]), flow, config, overrides,
                  log=lambda _: None)
        chunk = case["input"].get("chunk")
        result = execute(run, step, chunk=chunk)
        grades = []
        for grader in case["graders"]:
            passed, detail = _grade(grader, result, run, case, case_dir, temp)
            grades.append({"grader": grader, "passed": passed, "detail": detail})
        if keep:
            shutil.copytree(run.folder, keep)
        return {"passed": all(g["passed"] for g in grades), "grades": grades,
                "verdict": result["verdict"], "reason": result["reason"], "worker": result["worker"],
                "costUsd": result["costUsd"], "seconds": result["seconds"]}
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def run_all(cases, flow, config, overrides, trials, out_dir, log=print):
    """Runs every case; returns the result document, also written to <out_dir>/<stamp>/results.json."""
    folder = os.path.join(out_dir, stamp())
    document = {"version": 1, "factory": identity(), "at": utc_now(), "cases": {}}
    for name, case_dir in cases:
        case = read_json(os.path.join(case_dir, "case.json"))
        llm = "prompt" in _steps(flow).get(case.get("step"), {})
        done = []
        for number in range(1, (trials if llm else 1) + 1):  # code gives the same answer every time
            keep = os.path.join(folder, re.sub(r"[^\w-]", "_", name), str(number))
            with _python3_on_path():
                trial = run_trial(name, case_dir, flow, config, overrides, keep)
            done.append(trial)
            log(f"{'PASS' if trial['passed'] else 'FAIL'} {name} #{number} ({trial['seconds']}s"
                + (f", ${trial['costUsd']:.2f}" if trial["costUsd"] else "") + ")")
            for grade in trial["grades"]:
                if not grade["passed"]:
                    log(f"     {grade['grader']['type']}: {grade['detail']}")
            if trial["verdict"] == "error":
                log(f"     {one_line(trial['reason'])[:300]}")
        rate = sum(t["passed"] for t in done) / len(done)
        document["cases"][name] = {"passRate": rate, "ok": rate >= case.get("minPassRate", 1),
                                   "worker": done[0]["worker"],
                                   "costUsd": round(sum(t["costUsd"] or 0 for t in done), 4),
                                   "trials": done}
        write_json(os.path.join(folder, "results.json"), document)
    return document, os.path.join(folder, "results.json")


def compare(document, baseline):
    """Lines that say how pass rate and cost moved against an earlier results.json."""
    lines = []
    for name, now in document["cases"].items():
        old = baseline.get("cases", {}).get(name)
        lines.append(f"{name}: new case" if not old else
                     f"{name}: pass rate {old['passRate']:.0%} -> {now['passRate']:.0%}, "
                     f"cost per trial ${old['costUsd'] / len(old['trials']):.2f} -> "
                     f"${now['costUsd'] / len(now['trials']):.2f}")
    return lines
