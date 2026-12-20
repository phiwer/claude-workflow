"""The build's output: a build report in the Open Knowledge Format (Markdown with frontmatter),
the `Build review:` line that /wf-close reads, and the token ledger rows."""
import glob
import json
import os

from . import spec as specs
from .common import head, load_script, one_line, read_json, read_text, utc_now, write_json, write_text


def _unledgered_runs(run):
    """This run plus earlier ones of the ticket that ended before a report (parked, failed)."""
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
    path = ledger._ledger_file(f"{run.config['specDir']}/token-ledger", ticket)
    ledger._append_ledger(os.path.join(run.root, path), *rows)
    return path


def _finding(f):
    where = f["file"] + (f":{f['line']}" if f["line"] else "")
    return (f"- **{f['severity']}** `{where}` ({one_line(f['rule'])}): {one_line(f['problem'])} "
            f"Suggestion: {one_line(f['suggestion'])}")


def write(run):
    """Returns (report path, all written paths), repo-relative."""
    spec, root = run.spec, run.root
    tip = head(root)
    folders = _unledgered_runs(run)
    results = _results(folders)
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
    checked = any(r["step"] in run.check_steps and r["verdict"] == "pass" for r in run.results)
    doc_path = os.path.join(root, spec["doc"])
    text = read_text(doc_path)
    tries = specs.attempts(text)
    path = f"{run.config['reportDir']}/{spec['ticket'].lower()}-build.md"
    commits = run.review_range()
    costs = [r["costUsd"] for r in prompts if r["costUsd"] is not None]

    body = ["---", "type: Build Report", f"title: {json.dumps(spec['title'] + ': build', ensure_ascii=False)}",
            f"ticket: {spec['ticket']}", f"spec: {spec['doc']}", "result: pass", f"review: {review}",
            f"checks: {'pass' if checked else 'not-run'}", f"base: \"{commits.split('..')[0]}\"",
            f"head: \"{tip}\"", f"run: {run.run_id}", f"cost_usd: {sum(costs):.2f}",
            f"generated: {{ by: \"process:factory\", at: \"{utc_now()}\" }}",
            "---", "", f"# Build of {spec['ticket']}: {spec['title']}", "", "## Chunks", "",
            "| Chunk | Title | Attempts |", "|-------|-------|----------|"]
    body += [f"| {c['number']} | {c['title'].replace('|', chr(92) + '|')} | {tries.get(c['number'], '?')} |"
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
    write_text(os.path.join(root, path), "\n".join(body) + "\n")

    summary = (f"- Build review: {line} after 1 pass(es) on {commits}; "
               f"checks {'green' if checked else 'not run'}; guardrails: "
               f"{'PASS' if checked else 'not run'}; attempts: "
               + ", ".join(f"{n}={a}" for n, a in sorted(tries.items())) + f"; report: `{path}`")
    write_text(doc_path, specs.set_review_line(text, summary))
    ledger = _ledger(run, results)
    for folder in folders:
        data = read_json(os.path.join(folder, "run.json"))
        data["ledgered"] = True
        write_json(os.path.join(folder, "run.json"), data)
    run.ledgered = True
    return path, [path, spec["doc"]] + ([ledger] if ledger else [])
