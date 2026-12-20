"""Executes one step and returns its result. Every step, LLM or not, has the same shape:
(repo, input) -> verdict + output. That is what makes each one testable on its own (evals.py).

Verdicts: pass, fail (retryable), stopped (a person has to decide), error (no verdict possible).
"""
import os
import time

from . import report, spec as specs
from .common import (FactoryError, changed_files, commit_paths, git, guardrails, head, one_line,
                     read_json, read_text, run_guardrails, run_process, tree_state, utc_now,
                     validate, write_json, write_text)
from .workers import WorkerError, build_prompt, call
from .workflow import kind, pick_worker


class Outcome:
    def __init__(self, verdict, reason="", output=None, worker=None, usage=None, cost=None):
        self.verdict = verdict
        self.reason = reason
        self.output = output
        self.worker = worker
        self.usage = usage
        self.cost = cost


def execute(run, step, chunk=None, attempt=1, base=None, feedback=""):
    """Run one step; write input.json and result.json into its own folder; return the result."""
    base = base or head(run.root)
    folder = run.new_step_folder(step["id"], chunk, attempt)
    write_json(os.path.join(folder, "input.json"), {
        "version": 1, "ticket": run.spec["ticket"], "doc": run.spec["doc"], "step": step["id"],
        "chunk": chunk, "attempt": attempt, "base": base, "feedback": feedback})
    started, clock = utc_now(), time.monotonic()
    what = kind(step)
    action = {"uses": _uses, "run": _shell, "prompt": _prompt}[what]
    try:
        outcome = action(run, step, chunk, attempt, base, feedback, folder)
    except FactoryError as exc:
        outcome = Outcome("error", str(exc))
    result = {
        "version": 1, "ticket": run.spec["ticket"], "step": step["id"], "kind": what,
        "chunk": chunk, "attempt": attempt, "verdict": outcome.verdict, "reason": outcome.reason,
        "base": base, "startedAt": started, "seconds": round(time.monotonic() - clock, 1),
        "worker": outcome.worker, "usage": outcome.usage, "costUsd": outcome.cost,
        "output": outcome.output}
    validate(result, "step-result.schema.json", f"result of step {step['id']}")
    write_json(os.path.join(folder, "result.json"), result)
    run.results.append(result)
    return result


def feedback_path(run, result):
    """The report a retry gets to see. Every kind of step leaves one in the guardrail format."""
    path = os.path.join(run.last_folder, "report.json")
    if not os.path.exists(path):
        write_json(path, {"version": 1, "result": "fail", "failures": [
            {"kind": "step", "id": result["step"], "reason": result["reason"],
             "output": result["output"]}]})
    return run.rel(path)


# --- LLM steps -----------------------------------------------------------------------------

def derive_verdict(rule, answer):
    """The verdict is computed from the answer's facts, never taken as a claim."""
    if "map" in rule:
        value = answer.get(rule["field"])
        return rule["map"].get(value, "error"), f"{rule['field']}: {value}"
    if "failIfAny" in rule:
        bad = rule["failIfAny"]
        hits = [i for i in answer.get(bad["list"], []) if i.get(bad["field"]) in bad["in"]]
        return ("fail" if hits else "pass"), f"{len(hits)} {'/'.join(bad['in'])} in {bad['list']}"
    return "pass", ""


def _prompt(run, step, chunk, attempt, base, feedback, folder):
    worker = pick_worker(run.config, step["role"], run.spec, run.overrides)
    used = {k: worker[k] for k in ("name", "adapter", "model", "effort") if k in worker}
    limit = run.config.get("maxCostUsdPerRun")
    if limit and run.cost() >= limit:
        return Outcome("stopped", f"cost limit reached: ${run.cost():.2f} of ${limit}", worker=used)
    values = {"ticket": run.spec["ticket"], "doc": run.spec["doc"], "chunk": chunk or "",
              "attempt": attempt, "base": base, "head": head(run.root), "range": run.review_range(),
              "feedback": feedback, "diff": ""}
    if any("{diff}" in text for text in step.get("brief", {}).values()):
        # The runner supplies the change, so that a worker needs no shell to see all of it.
        path = os.path.join(folder, "change.diff")
        write_text(path, git(run.root, "diff", "--no-color", "--no-ext-diff", values["range"]).stdout)
        values["diff"] = run.rel(path)
    brief = {key: text.format(**values) for key, text in step.get("brief", {}).items()}
    prompt = build_prompt(step["prompt"], brief, step["output"])
    before = tree_state(run.root) if step["access"] == "read" else None
    try:
        answer, usage, cost = call(worker, run.root, prompt, step["output"], step["access"], folder)
    except WorkerError as exc:
        return Outcome("error", str(exc), worker=used, usage=exc.usage, cost=exc.cost)
    if before and tree_state(run.root) != before:
        return Outcome("error", "a read-only worker changed the repo", answer, used, usage, cost)
    verdict, reason = derive_verdict(step.get("verdict", {}), answer)
    if verdict == "stopped" and answer.get("escalation"):
        reason = answer["escalation"]
    return Outcome(verdict, reason, answer, used, usage, cost)


# --- shell steps ---------------------------------------------------------------------------

def _shell(run, step, chunk, attempt, base, feedback, folder):
    env = dict(os.environ, FACTORY_TICKET=run.spec["ticket"], FACTORY_DOC=run.spec["doc"],
               FACTORY_CHUNK=str(chunk or ""), FACTORY_BASE=base)
    shell = guardrails.select_shell()
    argv = [shell, "-c", step["run"]] if shell != "platform" else \
        (["cmd", "/c", step["run"]] if os.name == "nt" else ["sh", "-c", step["run"]])
    code, out, err = run_process(argv, run.root, timeout=step.get("timeoutSec", 600), env=env)
    tail = "\n".join((out + err).splitlines()[-150:])[-12000:]
    write_json(os.path.join(folder, "report.json"), {
        "version": 1, "result": "pass" if code == 0 else "fail",
        "failures": [] if code == 0 else [{"kind": "check", "id": step["id"], "exit": code,
                                           "timedOut": code is None, "outputTail": tail}]})
    if code in (126, 127):
        return Outcome("error", f"the command could not start: {one_line(tail)[:200]}")
    reason = "timed out" if code is None else f"exit {code}"
    return Outcome("pass" if code == 0 else "fail", reason, {"exit": code, "outputTail": tail})


# --- built-in actions ----------------------------------------------------------------------

def _uses(run, step, chunk, attempt, base, feedback, folder):
    return BUILT_IN[step["uses"]](run, chunk, attempt, base, folder)


def _preflight(run, chunk, attempt, base, folder):
    """Settles what the build starts from: the branch, a clean tree and a usable guardrail config."""
    root, ticket, doc = run.root, run.spec["ticket"], run.spec["doc"]
    current = git(root, "branch", "--show-current").stdout.strip()
    if current == run.default_branch() and not run.allow_default_branch:
        return Outcome("error", f"on {current}: add --branch <name> to build on a branch, or "
                                f"--allow-default-branch")
    dirty = sorted(changed_files(root))
    if run.resume:
        if doc in dirty:
            return Outcome("error", f"{doc} has uncommitted changes: commit or restore it first")
        if not dirty:
            return Outcome("error", "--resume checks uncommitted work, but the tree is clean: "
                                    "run without --resume")
    elif dirty:
        design = {doc, f"{run.config['specDir']}/token-ledger/{ticket}.csv"}
        assets = f"{os.path.dirname(doc)}/{ticket.lower()}-assets/"
        fresh = not any(c["done"] for c in run.spec["chunks"])
        if fresh and all(p in design or p.startswith(assets) for p in dirty):
            commit_paths(root, dirty, f"{ticket} Add design doc")
        else:
            return Outcome("error", "uncommitted changes:\n" + "\n".join(f"  - {p}" for p in dirty) +
                           "\nCommit or remove them, or add --resume if they are work on the next "
                           "chunk", {"dirtyFiles": dirty})
    found = run_guardrails(root, run.rel(os.path.join(folder, "report.json")), "--preflight",
                           "--doc", doc)
    if found["result"] != "pass":
        return Outcome("error", found["error"], found)
    allowed = [f"chunk {e['chunk']}: {e['path']}" for e in found["authorizedProtected"]]
    return Outcome("pass", "the spec allows changes to protected files: " + ", ".join(allowed)
                   if allowed else "", found)


def _guardrails(run, chunk, attempt, base, folder):
    doc = run.spec["doc"]
    path = run.rel(os.path.join(folder, "report.json"))
    args = ("--doc", doc, "--chunk", str(chunk), "--base", base, "--attempt", str(attempt))
    found = run_guardrails(run.root, path, *args)
    if any(f["kind"] == "doc-edited" for f in found.get("failures", [])):
        # Only the runner edits the spec: drop the worker's edit and judge the rest.
        git(run.root, "checkout", "-q", "HEAD", "--", doc)
        found = run_guardrails(run.root, path, *args)
    if found["result"] == "error":
        return Outcome("error", found["error"], found)
    reasons = [f"{f['kind']} {f.get('path') or f.get('id') or ''}".strip()
               for f in found["failures"]]
    if any(f["kind"] == "unexpected-commit" for f in found["failures"]):
        return Outcome("stopped", "something was committed during the chunk", found)
    return Outcome(found["result"], ", ".join(reasons), found)


def _checks(run, chunk, attempt, base, folder):
    found = run_guardrails(run.root, run.rel(os.path.join(folder, "report.json")), "--all")
    if found["result"] == "error":
        return Outcome("error", found["error"], found)
    return Outcome(found["result"], ", ".join(f"{f['kind']} {f.get('id') or f.get('path')}"
                                              for f in found["failures"]), found)


def _commit(run, chunk, attempt, base, folder):
    """The chunk, its tick and its As-built lines are one commit, so the commit is the progress."""
    root, doc = run.root, run.spec["doc"]
    files = sorted(changed_files(root))
    if not files:
        return Outcome("stopped", "the worker reported success but changed no file")
    title = next(c["title"] for c in run.spec["chunks"] if c["number"] == chunk)
    path = os.path.join(root, doc)
    text = specs.tick(read_text(path), chunk, f"{attempt} resumed" if run.resumed_chunk == chunk
                      else str(attempt))
    answers = [r for r in run.results if r["chunk"] == chunk and r["kind"] == "prompt" and r["output"]]
    notes = []
    for answer in answers:
        notes += [f"- Chunk {chunk}: {one_line(d)}" for d in answer["output"].get("deviations", [])]
        notes += [f"- Chunk {chunk}, spec gap: {one_line(g)}" for g in answer["output"].get("docGaps", [])]
    write_text(path, specs.add_lines(text, "## As-built", list(dict.fromkeys(notes))))
    workers = sorted({f"{r['worker']['name']} ({r['worker'].get('model', 'unknown')})" for r in answers})
    message = f"{run.spec['ticket']} {title}\n\nFactory-Run: {run.run_id}\n" + \
        "".join(f"Factory-Worker: {w}\n" for w in workers)
    try:
        sha = commit_paths(root, files + [doc], message)
    except FactoryError:
        git(root, "reset", "-q")
        git(root, "checkout", "-q", "HEAD", "--", doc)
        raise
    return Outcome("pass", sha[:10], {"commit": sha, "files": files})


def _report(run, chunk, attempt, base, folder):
    path, paths = report.write(run)
    sha = commit_paths(run.root, paths, f"{run.spec['ticket']} Record build result\n\n"
                                        f"Factory-Run: {run.run_id}\n")
    return Outcome("pass", path, {"report": path, "commit": sha})


BUILT_IN = {"preflight": _preflight, "guardrails": _guardrails, "commit": _commit,
            "checks": _checks, "report": _report}
