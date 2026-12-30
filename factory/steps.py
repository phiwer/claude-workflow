"""Executes one step and returns its result. Every step, LLM or not, has the same shape:
(repo, input) -> verdict + output. That is what makes each one testable on its own (evals.py).

Verdicts: pass, fail (retryable), stopped (a person has to decide), error (no verdict possible).
"""
import glob
import os
import time

from . import against_repo, approval, close, commands, contract, copies, progress, proof, reuse, rules, status
from .common import (FactoryError, changed_files, commit_paths, git, guardrails, head,
                     one_line, read_json, run_guardrails, run_process, shell_argv, tree_state,
                     utc_now, validate, write_json, write_text)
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
        "version": 1, "ticket": run.spec["id"], "doc": run.spec["doc"], "step": step["id"],
        "chunk": chunk, "attempt": attempt, "base": base, "feedback": feedback})
    started, clock = utc_now(), time.monotonic()
    what = kind(step)
    action = {"uses": _uses, "run": _shell, "prompt": _prompt}[what]
    try:
        outcome = action(run, step, chunk, attempt, base, feedback, folder)
    except FactoryError as exc:
        outcome = Outcome("error", str(exc))
    result = {
        "version": 1, "ticket": run.spec["id"], "step": step["id"], "kind": what,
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


def _progress_text(run, chunk, retry=False):
    """What the finished chunks did and, for a builder, which due checks it runs itself and which the
    factory runs after it. After a failed attempt the builder runs every due check."""
    lines = ["# Finished chunks"]
    for number, commit in sorted(run.finished.items()):
        shown = git(run.root, "show", "--no-color", "--no-show-signature", "--no-ext-diff", "--stat=200",
                    "--format=%B", commit).stdout.strip()
        lines += [f"## Chunk {number}, commit {commit[:10]}", shown, ""]
    if not run.finished:
        lines.append("None")
    if chunk:
        later = against_repo.not_due(run.spec, chunk)
        due = [c for c in against_repo.all_checks(run.root, run.spec) if c["id"] not in later]
        covers = {key for c in run.spec["chunks"] if c["number"] == chunk for key in c["covers"]}
        named = {c["check"] for c in run.spec["criteria"] if c["id"] in covers and c["check"]}
        own = [c for c in due if retry or c["id"] in named]
        rest = [c for c in due if c not in own]
        for title, checks in ((f"# Checks to run yourself for chunk {chunk}", own),
                              ("# Checks that the factory runs after you", rest)):
            lines += [title] + ([f"- {c['id']}: `{c['run']}`" for c in checks] or ["None"])
    return "\n".join(lines) + "\n"


def _rule_paths(run, chunk):
    """The paths whose rule files a worker gets: a chunk's files in the spec, otherwise the changed files."""
    if chunk:
        return [f["path"] for c in run.spec["chunks"] if c["number"] == chunk for f in c["files"]]
    out = git(run.root, "diff", "--name-only", "-z", "--no-renames", run.review_range()).stdout
    return [name for name in out.split("\0") if name]


def _prompt(run, step, chunk, attempt, base, feedback, folder):
    worker = pick_worker(run.config, step["role"], run.overrides)
    used = {k: worker[k] for k in ("name", "adapter", "model", "effort") if k in worker}
    limit = run.config.get("maxCostUsdPerRun")
    if limit and run.cost() >= limit:
        return Outcome("stopped", f"cost limit reached: ${run.cost():.2f} of ${limit}", worker=used)
    values = {"ticket": run.spec["id"], "doc": run.spec["doc"], "chunk": chunk or "",
              "attempt": attempt, "base": base, "head": head(run.root), "range": run.review_range(),
              "feedback": feedback, "diff": "", "progress": "", "rules": "", "copies": ""}
    entries = []
    if chunk and step["access"] == "write":
        # The vendor's protection refuses edits under .claude/, so the builder edits copies of the files there.
        files = [f for c in run.spec["chunks"] if c["number"] == chunk for f in c["files"]]
        try:
            entries = copies.prepare(run.root, files, folder)
        except OSError as exc:
            return Outcome("error", f"cannot make the copies of the files under .claude/: {exc}", worker=used)
        values["copies"] = copies.brief(run.root, entries)
    wanted = "".join(step.get("brief", {}).values())
    if "{diff}" in wanted:
        # The runner supplies the change, so that a worker needs no shell to see all of it.
        path = os.path.join(folder, "change.diff")
        write_text(path, git(run.root, "diff", "--no-color", "--no-ext-diff", values["range"]).stdout)
        values["diff"] = run.rel(path)
    if "{progress}" in wanted:
        path = os.path.join(folder, "progress.md")
        write_text(path, _progress_text(run, chunk, retry=bool(feedback)))
        values["progress"] = run.rel(path)
    if "{rules}" in wanted:
        values["rules"] = ", ".join(rules.applying(run.root, _rule_paths(run, chunk))) or "none"
    brief = {key: text.format(**values) for key, text in step.get("brief", {}).items()}
    prompt = build_prompt(step["prompt"], brief, step["output"])
    before = tree_state(run.root) if step["access"] == "read" else None
    try:
        answer, usage, cost = call(worker, run.root, prompt, step["output"], step["access"], folder)
    except WorkerError as exc:
        return _take_back(run, entries, Outcome("error", str(exc), worker=used, usage=exc.usage, cost=exc.cost))
    except BaseException:     # such as Ctrl-C: the copies are unfinished work too, and the interrupt goes on
        try:
            _take_back(run, entries, Outcome("error", "interrupted"))
        except FactoryError:
            pass
        raise
    if before and tree_state(run.root) != before:
        return Outcome("error", "a read-only worker changed the repo", answer, used, usage, cost)
    verdict, reason = derive_verdict(step.get("verdict", {}), answer)
    if verdict == "stopped" and answer.get("escalation"):
        reason = answer["escalation"]
    return _take_back(run, entries, Outcome(verdict, reason, answer, used, usage, cost))


def _take_back(run, entries, outcome):
    """Writes the builder's copies back after its call, whatever it answered. A pass with a file that was not
    written becomes a fail; any other outcome keeps its reason, and the files are only logged."""
    if not entries:
        return outcome
    indent = " " * 8
    try:
        written, problems = copies.take_back(run.root, entries, outcome.verdict == "pass")
    except OSError as exc:
        return Outcome("error", f"cannot write the copies of the files under .claude/ back: {exc}",
                       outcome.output, outcome.worker, outcome.usage, outcome.cost)
    if written:
        run.log(indent + "Written for the builder: " + ", ".join(written))
    if problems and outcome.verdict == "pass":
        return Outcome("fail", "; ".join(problems), outcome.output, outcome.worker, outcome.usage, outcome.cost)
    if problems:
        run.log(indent + "; ".join(problems))
    return outcome


# --- shell steps ---------------------------------------------------------------------------

def _shell(run, step, chunk, attempt, base, feedback, folder):
    env = dict(os.environ, FACTORY_TICKET=run.spec["id"], FACTORY_DOC=run.spec["doc"],
               FACTORY_CHUNK=str(chunk or ""), FACTORY_BASE=base)
    code, out, err = run_process(shell_argv(step["run"]), run.root, timeout=step.get("timeoutSec", 600), env=env)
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
    """Settles that the build starts from an approved, unchanged spec and a repo that fits it."""
    root, spec, config = run.root, run.spec, run.config
    indent = " " * 8     # under the step's numbered line; baseline indents its own lines by 2
    restored = proof.put_back(root)     # before anything looks at the tree
    if restored:
        run.log(f"{indent}Put back {len(restored)} files that a killed build had set aside")
    left = copies.left_behind(root)
    if left:
        return Outcome("error", left)
    try:
        if os.path.lexists(os.path.join(root, copies.LIST)):
            os.remove(os.path.join(root, copies.LIST))
    except OSError as exc:
        return Outcome("error", f"cannot delete {copies.LIST}: {exc}")
    run.approval = approval.verify(root, spec)
    run.finished = progress.read(root, spec, config)
    problem = _settle_tree(run)
    if problem:
        return problem

    problems, results = against_repo.compare(root, spec, config, run.finished, "HEAD"), {}
    lost = bool(against_repo.files(root, spec, run.finished, "HEAD"))
    if not problems and (run.finished or run.resume):
        run.log(indent + "the checks are not run, because the build of this version has begun")
    elif not problems:
        listed = reuse.files(root, spec["id"], config)     # before the checks, which may change files
        results, problems = against_repo.baseline(root, spec, log=lambda line: run.log(indent[2:] + line),
                                                  known=_approved_results(root, spec, listed))
        lost = bool(problems)
        if not problems:
            _record_passes(run, [c for c in against_repo.all_checks(root, spec) if results.get(c["id"]) == "pass"],
                           listed)
            for line in against_repo.verdict(spec, results):
                run.log(indent + line)
    if problems:
        text = f"the repo no longer fits {spec['doc']} as it was approved:\n" + \
            "\n".join(f"  - {p}" for p in problems)
        if lost and not run.finished:
            text += "\nIf chunks are in fact on this branch and only the progress lines of their " \
                    "commits were lost, record each of those chunks as done:\n" + \
                    "\n".join(f"  {progress.record_command(spec, c['number'], root)}" for c in spec["chunks"])
        return Outcome("error", f"{text}\nOtherwise: {progress.advice(root, spec, config)}")
    return Outcome("pass", "", {"finished": {str(n): c for n, c in run.finished.items()},
                                "baseline": results})


def _approved_results(root, spec, listed):
    """{check: result} of the results that `factory approve` saved and that still count: the full key is
    the same, and the result is the expected one, pass, or for a new check fail or not started."""
    saved, new, known = reuse.load(root), against_repo._new_checks(spec), {}
    for check in against_repo.all_checks(root, spec):
        entry = saved.get(check["id"])
        expected = ("fail", "not started") if check["id"] in new else ("pass",)
        if entry and entry["result"] in expected and entry["key"] == reuse.key(check, listed):
            known[check["id"]] = entry["result"]
    return known


def _resumes(run):
    """Whether the uncommitted work is the open chunk's, from an earlier build of this version or a
    person's fix of it: then the build checks it first. Sets run.resume."""
    root, spec, config = run.root, run.spec, run.config
    reports = close.reports(root, spec["id"], config["reportDir"]) + status._kept_reports(root, spec["id"])
    chunk = status.open_chunk(spec, run.finished)
    run.resume = False
    if chunk and status._started(root, spec, run.finished, reports):
        work, _ = status.split_changes(root, spec, config, chunk)
        listed = [f["path"] for f in chunk["files"]]
        run.resume = bool(work) and all(any(guardrails.glob_match(pattern, path) for pattern in listed)
                                        for path in work)
    return run.resume


def _settle_tree(run):
    """Commits the design output when it is all there is. Returns an Outcome when the build cannot
    start from this tree."""
    root, spec, dirty = run.root, run.spec, sorted(changed_files(run.root))
    if dirty and not _resumes(run):
        if run.finished or not all(progress.is_design_output(p, spec["id"], run.config) for p in dirty):
            return Outcome("error", "uncommitted changes that are not work on the open chunk:\n" +
                           "\n".join(f"  - {p}" for p in dirty) +
                           f"\nCommit or remove them. The ways on: {commands.factory('status', spec['id'])}",
                           {"dirtyFiles": dirty})
        commit_paths(root, dirty, f"{spec['id']} Add design doc")
        dirty = []
    for path in (spec["doc"], contract.approval_path(spec["doc"])):
        # Not in HEAD and not dirty either: git ignores it.
        if path in dirty or git(root, "cat-file", "-e", f"HEAD:{path}", check=False).returncode:
            return Outcome("error", f"{path} is not the same as in HEAD: commit or restore it first")
    if run.resume:
        chunk = status.open_chunk(spec, run.finished)
        _, design = status.split_changes(root, spec, run.config, chunk)
        if design:     # it would fail the chunk's scope check, whatever a builder does
            return Outcome("error", f"the uncommitted work on chunk {chunk['number']} is checked first, but "
                                    "that chunk does not list these files. Commit or restore them first:\n" +
                           "\n".join(f"  - {p}" for p in design), {"dirtyFiles": design})
    return None


def write_scope(run, path, chunk=None, reused=()):
    """The file that tells run-guardrails.py what the chunk may change and which checks are due;
    without a chunk: every check. The checks in `reused` are left out. Returns the path, relative to
    the repo root."""
    spec = run.spec
    later = (against_repo.not_due(spec, chunk) if chunk else set()) | set(reused)
    own = [{"id": c["name"], "run": c["run"], "timeoutSec": c["timeoutSec"]} for c in spec["checks"]
           if c["name"] not in later]
    write_json(os.path.join(run.root, path), {
        "version": 1, "doc": spec["doc"], "chunk": chunk,
        "files": [{"op": f["op"], "path": f["path"]} for c in spec["chunks"] if c["number"] == chunk
                  for f in c["files"]],
        "locked": against_repo.locked(run.root, run.config, "HEAD"),
        "skipChecks": sorted(later - {c["name"] for c in spec["checks"]}),
        "extraChecks": own})
    return path


def _reasons(found):
    return ", ".join(f"{f['kind']} {f.get('path') or f.get('id') or ''}".strip() +
                     (f" (mentions {f['name']})" if f["kind"] == "impact" else "")
                     for f in found["failures"])


def _add_leftovers(run, report, found, chunk=None):
    """Mentions of removed names are failures like the script's own, in the same report."""
    left = against_repo.leftovers(run.root, run.spec, run.config, chunk)
    if left:
        found["failures"] += left
        found["result"] = "fail"
        write_json(os.path.join(run.root, report), found)


def _record_passes(run, checks, listed):
    """The checks ran and passed on these files: both their keys count as passed in this build."""
    for check in checks:
        run.passed |= reuse.keys(check, listed)


def _reusable(run, checks, listed, narrow):
    """The checks, in the order given, that passed earlier in this build on the same files: by the full
    key, or with `narrow` by either key."""
    return [c for c in checks
            if (reuse.keys(c, listed) if narrow else {reuse.key(c, listed)}) & run.passed]


def _log_reused(run, reused):
    if reused:
        run.log(" " * 8 + "Not run again, nothing they check has changed: " + ", ".join(c["id"] for c in reused))


def _settle_passes(run, report, found, checks, listed, reused):
    """Records the checks that ran and passed, and adds the ones that were left out to checksRun, in the
    order of `checks`. Only after a report with a verdict; the caller says when to complete it."""
    ran = {entry["id"] for entry in found.get("checksRun", []) if entry["exit"] == 0}
    _record_passes(run, [c for c in checks if c["id"] in ran], listed)
    if reused:
        order = {c["id"]: index for index, c in enumerate(checks)}
        entries = found["checksRun"] + [{"id": c["id"], "exit": 0, "seconds": 0, "reused": True} for c in reused]
        found["checksRun"] = sorted(entries, key=lambda entry: order.get(entry["id"], len(order)))
        write_json(os.path.join(run.root, report), found)


def _guardrails(run, chunk, attempt, base, folder):
    doc, path = run.spec["doc"], run.rel(os.path.join(folder, "report.json"))
    later = against_repo.not_due(run.spec, chunk)
    checks = [c for c in against_repo.all_checks(run.root, run.spec) if c["id"] not in later]
    listed = reuse.files(run.root, run.spec["id"], run.config)
    reused = _reusable(run, checks, listed, narrow=True)
    _log_reused(run, reused)
    scope = write_scope(run, run.rel(os.path.join(folder, "scope.json")), chunk, [c["id"] for c in reused])
    args = ("--scope", scope, "--base", base, "--attempt", str(attempt))
    found = run_guardrails(run.root, path, *args)
    if any(f["kind"] == "doc-edited" for f in found.get("failures", [])):
        # Nobody edits the spec: drop the worker's edit and judge the rest.
        git(run.root, "checkout", "-q", "HEAD", "--", doc)
        found = run_guardrails(run.root, path, *args)
    if found["result"] == "error":
        return Outcome("error", found["error"], found)
    _settle_passes(run, path, found, checks, listed, reused if found["result"] == "pass" else [])
    if any(f["kind"] == "unexpected-commit" for f in found["failures"]):
        return Outcome("stopped", "something was committed during the chunk", found)
    if found["result"] == "pass":
        _add_leftovers(run, path, found, chunk)
    if found["result"] == "pass":
        _prove(run, path, found, chunk, base)
    return Outcome(found["result"], _reasons(found), found)


def _prove(run, report, found, chunk, base):
    """A new check that passes without the chunk's code is a failure like the script's own, in the same
    report, which also keeps the results under `proof`."""
    found["proof"] = proof.prove(run, chunk, base)
    found["failures"] += [{"kind": "unproven", "id": p["check"]} for p in found["proof"] if p["result"] == "passes"]
    found["result"] = "fail" if found["failures"] else "pass"
    write_json(os.path.join(run.root, report), found)


def _proofs(run, chunk):
    """The results of the chunk's last proof; [] without one."""
    return next((r["output"]["proof"] for r in reversed(run.results) if r["chunk"] == chunk
                 and isinstance(r["output"], dict) and "proof" in r["output"]), [])


def _checks(run, chunk, attempt, base, folder):
    path = run.rel(os.path.join(folder, "report.json"))
    checks = against_repo.all_checks(run.root, run.spec)
    listed = reuse.files(run.root, run.spec["id"], run.config)
    reused = _reusable(run, checks, listed, narrow=False)     # globs that are too narrow are found here
    _log_reused(run, reused)
    scope = write_scope(run, run.rel(os.path.join(folder, "scope.json")), reused=[c["id"] for c in reused])
    found = run_guardrails(run.root, path, "--all", "--scope", scope)
    if found["result"] == "error":
        return Outcome("error", found["error"], found)
    _settle_passes(run, path, found, checks, listed, reused)
    _add_leftovers(run, path, found)
    return Outcome(found["result"], _reasons(found), found)


def _earlier_answers(run, chunk):
    """The workers' results for a chunk whose uncommitted work this run resumed, oldest first. They are
    in the run that parked and, if that one was resumed itself, in the ones before it."""
    runs, found = os.path.dirname(run.folder), []
    for name in sorted((n for n in os.listdir(runs) if n < run.run_id), reverse=True):
        folder = os.path.join(runs, name)
        if not os.path.exists(os.path.join(folder, "run.json")):
            continue
        record = read_json(os.path.join(folder, "run.json"))
        if record.get("sha256") != run.spec["sha256"]:
            break
        paths = sorted(glob.glob(os.path.join(glob.escape(folder), "steps", "*", "result.json")))
        results = [read_json(path) for path in paths]
        if not any(r["step"] == "preflight" and r["verdict"] == "pass" for r in results):
            continue     # refused, so it did nothing to the tree
        found = [r for r in results if r["chunk"] == chunk and r["kind"] == "prompt" and r["output"]] + found
        if not record["resume"]:
            break
    return found


def _commit(run, chunk, attempt, base, folder):
    """The commit's message says which chunk of which text it finished, so the commit is the progress."""
    root, files = run.root, sorted(changed_files(run.root))
    if not files:
        return Outcome("stopped", "the worker reported success but changed no file")
    answers = _earlier_answers(run, chunk) if run.resumed_chunk == chunk else []
    answers += [r for r in run.results if r["chunk"] == chunk and r["kind"] == "prompt" and r["output"]]
    workers = sorted({f"{r['worker']['name']} ({r['worker'].get('model', 'unknown')})" for r in answers})
    message = progress.message(
        run.spec, chunk, run.run_id, workers,
        [d for r in answers for d in r["output"].get("deviations", [])],
        [g for r in answers for g in r["output"].get("docGaps", [])], _proofs(run, chunk))
    try:
        sha = commit_paths(root, files, message)
    except FactoryError:
        git(root, "reset", "-q")
        raise
    run.finished[chunk] = sha
    return Outcome("pass", sha[:10], {"commit": sha, "files": files})


BUILT_IN = {"preflight": _preflight, "guardrails": _guardrails, "commit": _commit,
            "checks": _checks}
