"""The build's output: one build report per run in the Open Knowledge Format (Markdown with
frontmatter), the `Build review:` line that /wf-close reads, and the token ledger rows."""
import glob
import json
import os

from . import spec as specs
from .common import (FactoryError, commit_paths, git, head, load_script, one_line, read_json, utc_now,
                     write_json, write_text)


def _unledgered_runs(run):
    """This run plus earlier ones of the ticket whose report and ledger rows were never committed."""
    folders = []
    for path in sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(run.folder)), "*", "run.json"))):
        if not read_json(path).get("ledgered"):
            folders.append(os.path.dirname(path))
    return folders


def _results(folders):
    found = []
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(glob.escape(folder), "steps", "*", "result.json"))):
            found.append(read_json(path))
    return found


def _ledger_path(run):
    ledger = load_script("record-token-usage.py")
    return ledger._ledger_file(f"{run.config['specDir']}/token-ledger", run.spec["ticket"])


def _ledger(run, results):
    """One phase row and one row per step and model, in the format record-token-usage.py uses."""
    groups = {}
    for r in results:
        if r["usage"]:
            worker = r["worker"]
            key = (worker.get("model", ""), f"factory:{r['step']}", worker.get("effort", ""))
            groups.setdefault(key, []).append(r)
    if not groups:
        return None
    ledger = load_script("record-token-usage.py")
    user, ticket = ledger._current_user(), run.spec["ticket"]
    total = sum(sum(r["usage"].values()) for rs in groups.values() for r in rs)
    calls = sum(len(rs) for rs in groups.values())
    start = (utc_now(), ticket, "wf-build", user)
    rows = [(*start, "", 0, total, calls, total, "phase")]
    for (model, agent, effort), rs in sorted(groups.items()):
        counts = {}
        for r in rs:
            counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        outcomes = ";".join(f"{k}:{v}" for k, v in sorted(counts.items()))
        rows.append((*start, model, "", "", "", "", "subagent", agent, effort, len(rs), outcomes,
                     *(sum(r["usage"][k] for r in rs) for k in ("input", "output", "cacheRead", "cacheWrite"))))
    path = _ledger_path(run)
    ledger._append_ledger(os.path.join(run.root, path), *rows)
    return path


def _finding(f):
    where = f["file"] + (f":{f['line']}" if f["line"] else "")
    return (f"- **{f['severity']}** `{where}` ({one_line(f['rule'])}): {one_line(f['problem'])} "
            f"Suggestion: {one_line(f['suggestion'])}")


def _render(run, status, message, results, text, path):
    """(the report, the review line for the spec). `text` is the spec as committed."""
    spec, tip = run.spec, head(run.root)
    prompts = [r for r in results if r["kind"] == "prompt"]
    reviews = [r for r in run.results if r["kind"] == "prompt" and r["chunk"] is None
               and isinstance(r["output"], dict) and "findings" in r["output"]]
    findings = [f for r in reviews for f in r["output"]["findings"]]
    serious = sum(f["severity"] in ("blocker", "major") for f in findings)
    failed = [r for r in run.results if r["chunk"] is None and r["verdict"] == "error"]
    if failed or not reviews:
        review, line = "none", "NOT REVIEWED" + (f" ({one_line(failed[0]['reason'])[:120]})" if failed else "")
    elif serious:
        review, line = "violations", f"VIOLATIONS: {serious} blocker/major"
    else:
        review, line = "clean", "CLEAN"
    verdicts = {r["verdict"] for r in run.results if r["step"] in run.check_steps}
    checks = "fail" if "fail" in verdicts else "pass" if "pass" in verdicts else "not-run"
    tries = specs.attempts(text)
    commits = run.review_range()
    costs = [r["costUsd"] for r in prompts if r["costUsd"] is not None]

    body = ["---", "type: Build Report", f"title: {json.dumps(spec['title'] + ': build', ensure_ascii=False)}",
            f"ticket: {spec['ticket']}", f"spec: {spec['doc']}", f"result: {status}", f"review: {review}",
            f"checks: {checks}", f"base: \"{commits.split('..')[0]}\"",
            f"head: \"{tip}\"", f"run: {run.run_id}", f"cost_usd: {sum(costs):.2f}",
            f"generated: {{ by: \"process:factory\", at: \"{utc_now()}\" }}",
            "---", "", f"# Build of {spec['ticket']}: {spec['title']}", ""]
    if message:
        body += ["## Why it stopped", ""] + [f"> {line}".rstrip() for line in message.splitlines()] + [""]
    body += ["## Chunks", "",
             "| Chunk | Title | Attempts |", "|-------|-------|----------|"]
    body += [f"| {c['number']} | {c['title'].replace('|', chr(92) + '|')} | {tries.get(c['number'], 'not finished')} |"
             for c in spec["chunks"]]
    body += ["", "## Review", ""]
    if review == "none":
        body.append(f"{line}.")
    elif not findings:
        body.append("No findings.")
    else:
        body += ["Advisory: the factory records these and fixes none of them.", ""]
        body += [_finding(f) for f in findings]
    drift = [d for r in reviews for d in r["output"].get("docDrift", [])]
    if drift:
        body += ["", "## Spec and code differ", ""] + [f"- {one_line(d)}" for d in drift]
    body += ["", "## LLM calls", "", "| Step | Chunk | Worker | Model | Verdict | Seconds | USD |",
             "|------|-------|--------|-------|---------|---------|-----|"]
    body += [f"| {r['step']} | {r['chunk'] or ''} | {r['worker']['name']} | {r['worker'].get('model', '')} "
             f"| {r['verdict']} | {r['seconds']} | {'' if r['costUsd'] is None else format(r['costUsd'], '.2f')} |"
             for r in prompts]
    summary = (f"- Build review: {line} after 1 pass(es) on {commits}; "
               f"checks {'green' if checks == 'pass' else 'not run'}; guardrails: "
               f"{'PASS' if checks == 'pass' else 'not run'}; attempts: "
               + ", ".join(f"{n}={a}" for n, a in sorted(tries.items())) + f"; report: `{path}`")
    return "\n".join(body) + "\n", summary


def _content(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as handle:
        return handle.read()


def _restore(path, content):
    if content is not None:
        with open(path, "wb") as handle:
            handle.write(content)
    elif os.path.exists(path):
        os.remove(path)


def write(run, status, message):
    """Write and commit the report of a run that ended, with its ledger rows. Sets run.report.

    A report that cannot be committed goes to the run's folder, and every other file gets its old
    content back, so that nothing here looks like work on a chunk. That never changes how the run
    ended; it only sets run.warning."""
    root, doc, ticket = run.root, run.spec["doc"], run.spec["ticket"]
    path = f"{run.config['reportDir']}/{ticket.lower()}-{run.run_id}.md"
    tip, text, before = head(root), "", {}
    try:
        for name in (path, doc, _ledger_path(run)):
            before[name] = _content(os.path.join(root, name))
        folders = _unledgered_runs(run)
        results = _results(folders)
        # As committed: a worker may have left an edit of the spec in the tree.
        spec_text = git(root, "show", f"HEAD:{doc}").stdout
        text, line = _render(run, status, message, results, spec_text, path)
        write_text(os.path.join(root, path), text)
        paths = [path]
        if status == "passed":
            write_text(os.path.join(root, doc), specs.set_review_line(spec_text, line))
            paths.append(doc)
        ledger = _ledger(run, results)
        commit_paths(root, paths + ([ledger] if ledger else []),
                     f"{ticket} Record build result\n\nFactory-Run: {run.run_id}\n")
    except (FactoryError, OSError, KeyboardInterrupt) as exc:
        if head(root) == tip:   # else Ctrl-C came just after the commit
            git(root, "reset", "-q", check=False)
            for name, content in before.items():
                _restore(os.path.join(root, name), content)
            reason = one_line(exc)[:500] or "interrupted"
            run.warning = f"the build report could not be committed: {reason}"
            if text:
                kept = os.path.join(run.folder, os.path.basename(path))
                write_text(kept, text)
                run.report = run.rel(kept)
                run.warning += f"\nIt is in {run.report}"
            return
    run.report, run.ledgered = path, True
    for folder in folders:
        data = read_json(os.path.join(folder, "run.json"))
        data["ledgered"] = True
        write_json(os.path.join(folder, "run.json"), data)
