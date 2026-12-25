"""The build loop. Plain code decides what happens next; an LLM only answers inside a step."""
import os

from . import report, workflow
from .common import (FactoryError, identity, current_ref, default_branch, git, guardrails, head, lock_path, stamp,
                     utc_now, write_json, write_text)
from .steps import execute, feedback_path

EXIT = {"passed": 0, "parked": 1, "failed": 1, "error": 2, "interrupted": 2}


def decide(verdict, on_fail, attempt, max_attempts):
    """The whole policy: what follows a step's verdict. Pure, so it is tested exhaustively.

    next   go on with the following step
    retry  start the chunk's steps again with the failure as feedback
    park   stop; a person decides; the work stays uncommitted in the tree
    failed, error  stop the run
    """
    if verdict == "pass":
        return "next"
    if on_fail == "continue":
        return "next"
    if verdict == "fail":
        if on_fail == "retry":
            return "retry" if attempt < max_attempts else "park"
        return "failed"
    return "park" if verdict == "stopped" else "error"


class Run:
    """One run's settings and records. Nothing here outlives the run except the files it writes."""

    def __init__(self, root, spec, flow, config, overrides=None, log=print):
        self.root, self.spec, self.flow, self.config = root, spec, flow, config
        self.overrides = overrides or {}
        self.resume = False     # set by preflight: the tree holds work on the open chunk
        self.log = log
        self.finished, self.approval = {}, None     # {chunk: commit}; both set by preflight
        self.results, self.resumed_chunk, self.ledgered = [], None, False
        self.report, self.warning = "", ""     # set by report.write
        self.branch = None      # the full ref checked out when the build started; set by build
        self.check_steps = [s["id"] for s in flow["steps"] if s.get("uses") == "checks"]
        runs = os.path.join(root, ".factory", "runs")
        write_text(os.path.join(runs, ".gitignore"), "*\n")
        self.lock = lock_path(root)
        self.run_id = stamp()
        self.folder = os.path.join(runs, spec["id"], self.run_id)
        self.start = head(root)
        self.last_folder = None
        self.started = utc_now()

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, "/")

    def new_step_folder(self, step, chunk, attempt):
        name = f"{len(self.results) + 1:03d}-{step}" + (f"-c{chunk}-a{attempt}" if chunk else "")
        self.last_folder = os.path.join(self.folder, "steps", name)
        os.makedirs(self.last_folder)
        return self.last_folder

    def cost(self):
        return sum(r["costUsd"] or 0 for r in self.results)

    def review_range(self):
        """Everything on this branch that the default branch lacks; on the default branch itself,
        everything since this run started."""
        tip, name = head(self.root), default_branch(self.root)
        for ref in (f"refs/remotes/origin/{name}", f"refs/heads/{name}"):
            found = git(self.root, "merge-base", "HEAD", ref, check=False) if name else None
            if found and found.returncode == 0 and found.stdout.strip() != tip:
                return f"{found.stdout.strip()}..{tip}"
        return f"{self.start}..{tip}"

    def save(self, status, message=""):
        write_json(os.path.join(self.folder, "run.json"), {
            "version": 1, "factory": identity(), "runId": self.run_id, "ticket": self.spec["id"],
            "doc": self.spec["doc"], "sha256": self.spec["sha256"], "resume": self.resume,
            "workflow": self.flow["name"], "status": status,
            "message": message, "startedAt": self.started, "updatedAt": utc_now(),
            "costUsd": round(self.cost(), 4), "ledgered": self.ledgered})


class Halt(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _step(run, step, max_attempts=1, **kwargs):
    """Execute, log, decide. Returns (action, result); anything that ends the run raises Halt."""
    label = step["id"] + (f" chunk {kwargs['chunk']} attempt {kwargs['attempt']}/{max_attempts}"
                          if "chunk" in kwargs else "")
    reason = report.switched(run)
    if reason:
        raise Halt("parked", f"{label}: {reason}. Switch back to {report.ref_name(run.branch)} and run "
                             f"`factory build {run.spec['id']}` again")
    run.log(f"-> {label}")
    result = execute(run, step, **kwargs)
    cost = f" ${result['costUsd']:.2f}" if result["costUsd"] else ""
    reason = f" {result['reason']}" if result["reason"] else ""
    run.log(f"   {result['verdict'].upper()} ({result['seconds']}s{cost}){reason}")
    run.save("running")
    action = decide(result["verdict"], step["onFail"], kwargs.get("attempt", 1), max_attempts)
    if action in ("park", "failed", "error"):
        raise Halt({"park": "parked"}.get(action, action), f"{label}: {result['reason']}")
    return action, result


def _max_attempts(run, group):
    if "maxAttempts" in group:
        return group["maxAttempts"]
    try:
        return guardrails.load_config(run.root, "HEAD")["maxAttempts"]
    except guardrails.GuardrailError as exc:
        raise FactoryError(exc.message)


def _chunk(run, group, number, resumed):
    limit = _max_attempts(run, group)
    attempt, feedback = 1, ""
    if resumed:
        run.resumed_chunk = number
    while True:
        base = head(run.root)
        steps = group["steps"]
        if resumed and attempt == 1:
            # The tree already holds someone's work on this chunk: judge it before any worker runs.
            first = next(i for i, s in enumerate(steps) if "prompt" not in s)
            steps = steps[first:]
        for step in steps:
            action, result = _step(run, step, limit, chunk=number, attempt=attempt, base=base,
                                   feedback=feedback)
            if action == "retry":
                feedback = feedback_path(run, result)
                attempt += 1
                break
        else:
            return


def _walk(run):
    """Run the steps. Returns how the run ended and why."""
    try:
        resumed = None      # preflight, the first step, works it out
        for step in run.flow["steps"]:
            if workflow.kind(step) != "forEach":
                _step(run, step)
                continue
            if resumed is None:
                resumed = run.resume
            for chunk in run.spec["chunks"]:
                if chunk["number"] not in run.finished:
                    _chunk(run, step, chunk["number"], resumed)
                    resumed = False
    except Halt as exc:
        return exc.status, str(exc)
    except FactoryError as exc:
        return "error", str(exc)
    except KeyboardInterrupt:
        return "interrupted", "interrupted; the work so far is in the tree"
    return "passed", ""


def build(run):
    """Run the whole workflow and report on it. Returns (status, message); see EXIT for the exit
    codes."""
    try:
        handle = os.open(run.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise FactoryError(f"another build is running here. If it is not, delete {run.lock}")
    os.write(handle, str(os.getpid()).encode())
    os.close(handle)
    try:
        run.branch = current_ref(run.root)
        run.save("running")
        status, message = _walk(run)
        run.save(status, message)
        if run.results and run.results[0]["verdict"] == "pass":   # the first step is preflight
            report.write(run, status, message)
            run.save(status, message)
    finally:
        os.remove(run.lock)
    return status, message
